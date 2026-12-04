// Answer OpenCode permission prompts and questions from agent-deck (herdr app, herdr, cmux-tui).
// Those multiplexers show OpenCode's requests but can't answer them; this asks the bridge over its
// local socket (host/approvals.py) and replies through the plugin API. Whatever answers
// first wins: replying in OpenCode withdraws the deck's request.
import { lstatSync } from "node:fs";
import { createConnection } from "node:net";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

const TIMEOUT_S = 120;
const MAX_OPTIONS = 6;

export function socketPath(env = process.env) {
  if (env.AGENT_DECK_SOCKET) return env.AGENT_DECK_SOCKET;
  if (env.XDG_RUNTIME_DIR) return join(env.XDG_RUNTIME_DIR, "agent-deck", "deck.sock");
  const state = env.XDG_STATE_HOME || join(homedir(), ".local", "state");
  return join(state, "agent-deck", "run", "deck.sock");
}

/** The socket's directory is ours and closed to others (as host/approvals.py checks): a
 * directory another user planted could hold a socket that answers for the deck. */
export function privateDirOk(dir, uid = process.getuid?.()) {
  try {
    const st = lstatSync(dir);
    return st.isDirectory() && (uid === undefined || st.uid === uid) && (st.mode & 0o077) === 0;
  } catch { return false; }
}

/** Deck request for a permission prompt. */
// The herdr app terminal (t1), the cmux-tui terminal id or the herdr pane id this OpenCode
// runs in.
export function terminalId(env = process.env) {
  return env.HC_TERMINAL_ID || env.CMUX_TUI_TERMINAL_ID
    || (env.HERDR_ENV === "1" && env.HERDR_PANE_ID) || undefined;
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

/** Form answer from the deck's picks: option indices per field (`oi`, exact even when two
 * options share a label), else labels. null if any pick is not one of the field's options. */
export function formAnswer(form, labels, indices) {
  const fields = (form.fields ?? []).filter(f => !f.hidden);
  const picks = Array.isArray(indices) ? indices : labels;
  if (!Array.isArray(picks) || picks.length !== fields.length) return null;
  const answer = {};
  for (const [i, f] of fields.entries()) {
    const picked = picks[i];
    if (!Array.isArray(picked) || !picked.length || new Set(picked).size !== picked.length) return null;
    const values = picked.map(p => (picks === indices
      ? (Number.isInteger(p) && p >= 0 && p < MAX_OPTIONS ? f.options[p] : undefined)
      : f.options.find(o => o.label === p))?.value);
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
    if (!privateDirOk(dirname(path))) { resolve(null); return; }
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
    done(ok, why) {
      const msg = { t: "done", ok };
      if (!ok && why) msg.m = String(why).slice(0, 120);
      try { sock?.end(JSON.stringify(msg) + "\n"); } catch {}
    },
    withdraw() { sock?.destroy(); },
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
    // OpenCode 2.4.4 gives plugins no way to answer a form (no ctx.session.form; checked
    // 2026-12-04, docs/kb/herdr-app.md): then the question stays in OpenCode.
    if (typeof ctx.session?.form?.reply !== "function") return;
    const form = d.form;
    id = form?.id;
    request = form && formRequest(form, terminal);
    reply = async a => {
      const answer = formAnswer(form, a.labels, a.oi);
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
  let ok = false, why = "";
  try {
    ok = await reply(a);
    if (!ok) why = "answer doesn't match the question";
  } catch (error) {
    console.error("agent-deck reply:", error);
    why = error?.message || error?._tag || String(error); // e.g. OpenCode's "Invalid option for form field: q0"
  }
  handle.done(ok, why);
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
        try { // one bad event must not end the deck for this OpenCode
          const sessionID = event.data?.sessionID ?? event.data?.form?.sessionID;
          if (sessionID && !(await mine(sessionID))) continue;
          void onDeckEvent(ctx, event, open, terminal).catch(e => console.error("agent-deck:", e));
        } catch (error) {
          console.error("agent-deck event:", error);
        }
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
