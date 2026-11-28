import { randomUUID } from "node:crypto";
import { mkdir, rename, rm, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { join } from "node:path";

export const TYPES = [
  "session.execution.started",
  "session.execution.succeeded",
  "session.execution.failed",
  "session.execution.interrupted",
];

export class Reporter {
  constructor(path, now = Date.now) {
    this.path = path;
    this.now = now;
    this.sessions = new Map();
    this.writes = Promise.resolve();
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
    });
  }

  write() {
    const body = JSON.stringify({
      v: 1, updated: this.now() / 1000, sessions: [...this.sessions.values()],
    });
    // Serialize heartbeat/event writes. Rename publishes only complete JSON to the bridge.
    this.writes = this.writes.catch(() => {}).then(async () => {
      await writeFile(this.path + ".tmp", body, { mode: 0o600 });
      await rename(this.path + ".tmp", this.path);
    });
    return this.writes;
  }
}

export async function startReporter(ctx, directory = join(homedir(), ".cmuxterm", "agent-deck")) {
  await mkdir(directory, { recursive: true });
  const reporter = new Reporter(join(directory, `${process.pid}-${randomUUID()}.json`));
  const controller = new AbortController();
  let healthy = true;
  const pump = (async () => {
    try {
      for await (const event of ctx.event.subscribe({ types: TYPES, signal: controller.signal })) {
        const info = await ctx.session.get({ sessionID: event.data.sessionID });
        if (info.location.directory !== ctx.location.directory) continue;
        const state = event.type.endsWith(".started") ? "busy" : event.type.split(".").at(-1);
        reporter.record(info, state, event.created);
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
