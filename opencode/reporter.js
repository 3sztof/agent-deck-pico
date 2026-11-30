import { randomUUID } from "node:crypto";
import { mkdir, rename, rm, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { join } from "node:path";
import { terminalId } from "./deck.js";

export const TYPES = [
  "session.execution.started",
  "session.execution.succeeded",
  "session.execution.failed",
  "session.execution.interrupted",
];
// What the deck shows on a tab: your prompt, the tool running now, the agent's last reply.
export const ACTIVITY_TYPES = [
  "session.inbox.enqueued", // a prompt you sent (item.type "user")
  "session.tool.input.started", // the tool's name (keyed by call id; .called has no name)
  "session.tool.called", // the input of the tool that is running
  "session.text.ended", // a finished block of the assistant's reply
];
const MAX_PROMPT = 400;
const MAX_REPLY = 1200;
const MAX_TOOL = 120;

const clip = (text, max) => {
  const t = String(text ?? "").replace(/\s+\n/g, "\n").trim();
  return t.length > max ? t.slice(0, max - 3) + "..." : t;
};

/** One line describing a tool call: its command, file or URL, else just the name. */
export function toolPreview(name, input) {
  const i = input && typeof input === "object" ? input : {};
  const detail = i.command ?? i.cmd ?? i.filePath ?? i.file_path ?? i.path ?? i.url ?? i.pattern ?? "";
  const first = String(detail).split("\n")[0].trim();
  return clip(first ? `${name} ${first}` : String(name ?? ""), MAX_TOOL);
}

export class Reporter {
  constructor(path, now = Date.now, terminal = terminalId()) {
    this.path = path;
    this.terminal = terminal ?? null; // herdr app terminal / cmux-tui terminal / herdr pane, binds root sessions
    this.now = now;
    this.sessions = new Map();
    this.activity = new Map(); // session id -> {prompt, tool, reply, at}
    this.writes = Promise.resolve();
  }

  // Activity: newest event wins; a prompt starts a new turn (old tool and reply cleared).
  _act(id, at, change) {
    const old = this.activity.get(id) ?? { prompt: "", tool: "", reply: "", at: 0 };
    const t = at / 1000;
    if (t < old.at) return;
    this.activity.set(id, { ...old, ...change, at: t });
  }

  prompt(id, text, at) {
    this._act(id, at, { prompt: clip(text, MAX_PROMPT), tool: "", reply: "" });
  }

  tool(id, name, input, at) {
    this._act(id, at, { tool: toolPreview(name, input) });
  }

  reply(id, text, at) {
    if (String(text ?? "").trim()) this._act(id, at, { reply: clip(text, MAX_REPLY), tool: "" });
  }

  record(info, state, at) {
    const updated = at / 1000;
    const old = this.sessions.get(info.id);
    if (old && updated <= old.updated) return;
    const started = state === "busy"
      ? (old?.state === "busy" ? old.started : updated)
      : (old?.started ?? (info.time.busy ?? at) / 1000);
    this.sessions.set(info.id, {
      id: info.id,
      parent: info.parentID ?? null,
      state,
      started,
      finished: state === "busy" ? 0 : updated,
      updated,
      ...(this.terminal ? { terminal: this.terminal } : {}),
    });
  }

  write() {
    const sessions = [...this.sessions.values()].map(s =>
      this.activity.has(s.id) ? { ...s, activity: this.activity.get(s.id) } : s);
    const body = JSON.stringify({ v: 1, updated: this.now() / 1000, sessions });
    // Serialize heartbeat/event writes. Rename publishes only complete JSON to the bridge.
    this.writes = this.writes.catch(() => {}).then(async () => {
      await writeFile(this.path + ".tmp", body, { mode: 0o600 });
      await rename(this.path + ".tmp", this.path);
    });
    return this.writes;
  }
}

export async function startReporter(ctx, directory = join(homedir(), ".cmuxterm", "agent-deck")) {
  await mkdir(directory, { recursive: true, mode: 0o700 });
  const reporter = new Reporter(join(directory, `${process.pid}-${randomUUID()}.json`));
  const controller = new AbortController();
  let healthy = true;
  const ours = new Map(); // session id -> belongs to this plugin's directory
  const toolNames = new Map(); // tool call id -> tool name, until the call happens
  const mine = async (sessionID) => {
    if (!ours.has(sessionID)) {
      const info = await ctx.session.get({ sessionID });
      ours.set(sessionID, info.location.directory === ctx.location.directory);
    }
    return ours.get(sessionID);
  };
  const pump = (async () => {
    try {
      const types = [...TYPES, ...ACTIVITY_TYPES];
      for await (const event of ctx.event.subscribe({ types, signal: controller.signal })) {
        const d = event.data;
        if (!(await mine(d.sessionID))) continue;
        if (event.type === "session.inbox.enqueued") {
          if (d.item?.type !== "user") continue;
          reporter.prompt(d.sessionID, d.item.payload?.text, event.created);
        } else if (event.type === "session.tool.input.started") {
          toolNames.set(d.id, d.name);
          if (toolNames.size > 200) toolNames.delete(toolNames.keys().next().value);
          continue;
        } else if (event.type === "session.tool.called") {
          reporter.tool(d.sessionID, toolNames.get(d.id) ?? "tool", d.input, event.created);
          toolNames.delete(d.id);
        } else if (event.type === "session.text.ended") {
          reporter.reply(d.sessionID, d.text, event.created);
        } else {
          const info = await ctx.session.get({ sessionID: d.sessionID });
          const state = event.type.endsWith(".started") ? "busy" : event.type.split(".").at(-1);
          reporter.record(info, state, event.created);
        }
        await reporter.write();
      }
    } catch (error) {
      if (!controller.signal.aborted) console.error("agent-deck reporter:", error);
    } finally {
      healthy = false; // stopped stream must not renew an obsolete busy state indefinitely
    }
  })();
  // Seed existing sessions for plugin reloads and installation during an active run.
  try {
    let cursor;
    do {
      const page = await ctx.session.list(cursor
        ? { cursor, limit: 100 }
        : { directory: ctx.location.directory, limit: 100 });
      for (const info of page.data) {
        const busy = info.time.busy ?? 0;
        const idle = info.time.idle ?? 0;
        if (!busy) continue;
        reporter.record(info, busy > idle ? "busy" : (info.outcome ?? "interrupted"),
          Math.max(busy, idle));
      }
      cursor = page.cursor.next;
    } while (cursor && !controller.signal.aborted);
    await reporter.write();
  } catch (error) {
    console.error("agent-deck reporter seed:", error);
  }
  const timer = setInterval(() => {
    if (healthy) void reporter.write().catch(error => console.error("agent-deck reporter:", error));
  }, 5000);
  timer.unref?.();
  return async () => {
    clearInterval(timer);
    controller.abort();
    await pump;
    await reporter.writes.catch(() => {});
    await rm(reporter.path, { force: true });
    await rm(reporter.path + ".tmp", { force: true });
  };
}
