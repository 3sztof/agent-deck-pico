// Answer OpenCode permission prompts and questions from agent-deck (cmux-tui backend).
// cmux-tui shows OpenCode's requests but can't answer them; this asks the bridge over its
// local socket (host/approvals.py) and replies through the plugin API. Whatever answers
// first wins: replying in OpenCode withdraws the deck's request.
import { createConnection } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

const TIMEOUT_S = 120;
const MAX_OPTIONS = 6;

export function socketPath(env = process.env) {
  if (env.AGENT_DECK_SOCKET) return env.AGENT_DECK_SOCKET;
  if (env.XDG_RUNTIME_DIR) return join(env.XDG_RUNTIME_DIR, "agent-deck", "deck.sock");
  return join(tmpdir(), `agent-deck-${process.getuid?.() ?? 0}`, "deck.sock");
}

/** Deck request for a permission prompt. */
// The cmux-tui terminal id or the herdr pane id this OpenCode runs in.
export function terminalId(env = process.env) {
  return env.CMUX_TUI_TERMINAL_ID || (env.HERDR_ENV === "1" && env.HERDR_PANE_ID) || undefined;
}

export function permissionRequest(p, terminal) {
  const resources = (p.resources ?? []).join("\n");
  const text = [p.message, resources].filter(Boolean).join("\n\n");
  return { v: 1, t: "ask", agent: "opencode", terminal, session: p.sessionID, kind: "p",
    tool: p.action, text, timeout: TIMEOUT_S };
}

/** Deck request for a form, or null when the deck can't answer it: every field must be a
 * choice from listed options (string with options, or multiselect), unconditional, and at
 * most four. Free text, numbers, booleans and links stay in OpenCode. */
export function formRequest(form, terminal) {
  const fields = (form.fields ?? []).filter(f => !f.hidden);
  if (!fields.length || fields.length > 4) return null;
  const questions = [];
  for (const f of fields) {
    const choice = (f.type === "string" && Array.isArray(f.options) && !f.when?.length)
      || (f.type === "multiselect" && !f.when?.length);
    if (!choice || !f.options?.length || f.options.length > MAX_OPTIONS) return null;
    questions.push({ header: f.title ?? form.title ?? "", prompt: f.description ?? f.title ?? "",
      multi_select: f.type === "multiselect", options: f.options.map(o => ({ label: o.label })) });
  }
  return { v: 1, t: "ask", agent: "opencode", terminal, session: form.sessionID, kind: "q",
    tool: form.title ?? "question", questions, timeout: TIMEOUT_S };
}

/** Form answer from the deck's labels (one list per field), or null if any label is not one
 * of the field's options. */
export function formAnswer(form, labels) {
  const fields = (form.fields ?? []).filter(f => !f.hidden);
  if (!Array.isArray(labels) || labels.length !== fields.length) return null;
  const answer = {};
  for (const [i, f] of fields.entries()) {
    const picked = labels[i];
    if (!Array.isArray(picked) || !picked.length) return null;
    const values = picked.map(label => f.options.find(o => o.label === label)?.value);
    if (values.some(v => v === undefined)) return null;
    if (f.type === "multiselect") answer[f.key] = values;
    else if (values.length === 1) answer[f.key] = values[0];
    else return null;
  }
  return answer;
}

/** One request to the bridge. Resolves with its answer ({t:"answer",...} or {t:"pass"}),
 * or null when there is no bridge. `handle.withdraw()` drops the request. */
export function ask(request, path = socketPath()) {
  let sock;
  const answer = new Promise(resolve => {
    let buf = "";
    sock = createConnection(path);
    sock.setEncoding("utf8");
    sock.on("connect", () => sock.write(JSON.stringify(request) + "\n"));
    sock.on("data", chunk => {
      buf += chunk;
      const i = buf.indexOf("\n");
      if (i < 0) return;
      try { resolve(JSON.parse(buf.slice(0, i))); } catch { resolve(null); }
    });
    sock.on("error", () => resolve(null));
    sock.on("close", () => resolve(null));
  });
  return {
    answer,
    done(ok) { try { sock.end(JSON.stringify({ t: "done", ok }) + "\n"); } catch {} },
    withdraw() { sock.destroy(); },
  };
}

export const DECK_TYPES = ["permission.asked", "permission.replied", "form.created",
  "form.replied", "form.cancelled"];

/** Handle one OpenCode event. `open` maps request/form ids to their bridge handles. */
export async function onDeckEvent(ctx, event, open, terminal, askFn = ask) {
  const d = event.data ?? {};
  if (event.type === "permission.replied" || event.type === "form.replied"
      || event.type === "form.cancelled") {
    const id = d.requestID ?? d.id;
    open.get(id)?.withdraw();
    open.delete(id);
    return;
  }
  let request, id, reply;
  if (event.type === "permission.asked") {
    id = d.id;
    request = permissionRequest(d, terminal);
    reply = async a => {
      if (a.a !== "once" && a.a !== "deny") return false;
      await ctx.permission.reply({ sessionID: d.sessionID, requestID: d.id,
        decision: a.a === "once" ? "once" : "reject" });
      return true;
    };
  } else if (event.type === "form.created") {
    const form = d.form;
    id = form?.id;
    request = form && formRequest(form, terminal);
    reply = async a => {
      const answer = formAnswer(form, a.labels);
      if (!answer) return false;
      await ctx.session.form.reply({ sessionID: form.sessionID, formID: form.id, answer });
      return true;
    };
  }
  if (!request || !id) return;
  const handle = askFn(request);
  open.set(id, handle);
  const a = await handle.answer;
  if (open.get(id) !== handle) return; // answered in OpenCode meanwhile
  open.delete(id);
  if (!a || a.t !== "answer") { handle.withdraw(); return; }
  let ok = false;
  try { ok = await reply(a); } catch (error) { console.error("agent-deck reply:", error); }
  handle.done(ok);
}

export async function startDeck(ctx) {
  const terminal = terminalId();
  if (!terminal) return () => {}; // not in cmux-tui or herdr: the cmux.app Feed answers instead
  const ours = new Map();
  const mine = async sessionID => {
    if (!ours.has(sessionID)) {
      const info = await ctx.session.get({ sessionID });
      ours.set(sessionID, info.location.directory === ctx.location.directory);
    }
    return ours.get(sessionID);
  };
  const controller = new AbortController();
  const open = new Map();
  const pump = (async () => {
    try {
      for await (const event of ctx.event.subscribe({ types: DECK_TYPES, signal: controller.signal })) {
        const sessionID = event.data?.sessionID ?? event.data?.form?.sessionID;
        if (sessionID && !(await mine(sessionID))) continue;
        void onDeckEvent(ctx, event, open, terminal).catch(e => console.error("agent-deck:", e));
      }
    } catch (error) {
      if (!controller.signal.aborted) console.error("agent-deck deck:", error);
    }
  })();
  return async () => {
    controller.abort();
    for (const h of open.values()) h.withdraw();
    await pump;
  };
}
