import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { ask, formAnswer, formRequest, onDeckEvent, permissionRequest, socketPath, terminalId } from "./deck.js";

const FORM = {
  id: "frm_1", sessionID: "ses_1", title: "Setup",
  fields: [
    { key: "db", type: "string", title: "Database", options: [
      { value: "pg", label: "Postgres" }, { value: "lite", label: "SQLite" }] },
    { key: "extras", type: "multiselect", title: "Extras", options: [
      { value: "a", label: "Auth" }, { value: "l", label: "Logs" }] },
  ],
};

test("socket path: env override, runtime dir, else tmp", () => {
  assert.equal(socketPath({ AGENT_DECK_SOCKET: "/x/s" }), "/x/s");
  assert.equal(socketPath({ XDG_RUNTIME_DIR: "/run/user/7" }), "/run/user/7/agent-deck/deck.sock");
});

test("permission request names the action and resources", () => {
  const r = permissionRequest({ id: "per_1", sessionID: "ses_1", action: "bash",
    resources: ["rm build.log"] }, "term_1");
  assert.equal(r.kind, "p");
  assert.equal(r.tool, "bash");
  assert.equal(r.text, "rm build.log");
  assert.equal(r.terminal, "term_1");
});

test("forms: only listed-choice fields reach the deck", () => {
  const r = formRequest(FORM, "term_1");
  assert.equal(r.kind, "q");
  assert.deepEqual(r.questions.map(q => q.multi_select), [false, true]);
  assert.deepEqual(r.questions[0].options, [{ label: "Postgres" }, { label: "SQLite" }]);
  assert.equal(formRequest({ ...FORM, fields: [{ key: "name", type: "string" }] }, "t"), null);
  assert.equal(formRequest({ ...FORM, fields: [{ key: "ok", type: "boolean" }] }, "t"), null);
});

test("form answers map labels back to values, never free text", () => {
  assert.deepEqual(formAnswer(FORM, [["SQLite"], ["Auth", "Logs"]]),
    { db: "lite", extras: ["a", "l"] });
  assert.equal(formAnswer(FORM, [["MySQL"], ["Auth"]]), null);
  assert.equal(formAnswer(FORM, [["Postgres", "SQLite"], ["Auth"]]), null);
  assert.equal(formAnswer(FORM, [["Postgres"]]), null);
});

test("deck answer replies once; deny rejects; never always", async () => {
  for (const [a, decision] of [["once", "once"], ["deny", "reject"], ["always", null]]) {
    const calls = [];
    let doneWith;
    const ctx = { permission: { reply: async x => calls.push(x) } };
    const handle = { answer: Promise.resolve({ t: "answer", a }), done: ok => { doneWith = ok; },
      withdraw: () => {} };
    await onDeckEvent(ctx, { type: "permission.asked",
      data: { id: "per_1", sessionID: "ses_1", action: "bash", resources: [] } },
    new Map(), "term_1", () => handle);
    assert.deepEqual(calls.map(c => c.decision), decision ? [decision] : []);
    assert.equal(doneWith, Boolean(decision));
  }
});

test("answered in OpenCode first: the deck's request is withdrawn", async () => {
  let resolve, withdrawn = false;
  const handle = { answer: new Promise(r => { resolve = r; }), done: () => assert.fail("done"),
    withdraw: () => { withdrawn = true; } };
  const ctx = { permission: { reply: async () => assert.fail("must not reply") } };
  const open = new Map();
  const waiting = onDeckEvent(ctx, { type: "permission.asked",
    data: { id: "per_1", sessionID: "ses_1", action: "bash", resources: [] } },
  open, "t", () => handle);
  await onDeckEvent(ctx, { type: "permission.replied",
    data: { sessionID: "ses_1", requestID: "per_1", reply: "once" } }, open, "t");
  assert.ok(withdrawn);
  resolve({ t: "answer", a: "once" });
  await waiting;
});

test("an OpenCode without a plugin form API keeps questions to itself", async () => {
  // OpenCode 2.4.4: no ctx.session.form, so the deck must not offer an answer it can't send
  // (it failed with "not delivered", 2026-12-04).
  const form = { id: "frm_1", sessionID: "s", title: "Q", fields: [
    { key: "q0", type: "string", options: [{ value: "A", label: "A" }], custom: true }] };
  let asked = false;
  const askFn = () => { asked = true; return { answer: Promise.resolve(null), done() {}, withdraw() {} }; };
  await onDeckEvent({ session: {} }, { type: "form.created", data: { form } }, new Map(), "t", askFn);
  assert.equal(asked, false);
});

test("a refused form reply tells the bridge why", async () => {
  const form = { id: "frm_1", sessionID: "s", title: "Q", fields: [
    { key: "q0", type: "string", options: [{ value: "A", label: "A" }], custom: true }] };
  const ctx = { session: { form: { reply: async () => {
    throw Object.assign(new Error("Invalid option for form field: q0"), { _tag: "FormInvalidAnswerError" });
  } } } };
  let done;
  const askFn = () => ({ answer: Promise.resolve({ t: "answer", labels: [["A"]], oi: [[0]] }),
    done: (ok, why) => { done = [ok, why]; }, withdraw() {} });
  const orig = console.error;
  console.error = () => {};
  try { await onDeckEvent(ctx, { type: "form.created", data: { form } }, new Map(), "t", askFn); }
  finally { console.error = orig; }
  assert.deepEqual(done, [false, "Invalid option for form field: q0"]);
});

test("ask() round trip over a Unix socket", async () => {
  const dir = await mkdtemp(join(tmpdir(), "deck-sock-"));
  const path = join(dir, "deck.sock");
  const got = [];
  const server = createServer(c => {
    c.setEncoding("utf8");
    c.on("data", d => {
      for (const line of d.split("\n").filter(Boolean)) {
        const m = JSON.parse(line);
        got.push(m.t);
        if (m.t === "ask") c.write(JSON.stringify({ t: "answer", a: "once" }) + "\n");
      }
    });
  });
  await new Promise(r => server.listen(path, r));
  try {
    const h = ask({ v: 1, t: "ask", kind: "p" }, path);
    assert.deepEqual(await h.answer, { t: "answer", a: "once" });
    h.done(true);
    await new Promise(r => setTimeout(r, 50));
    assert.deepEqual(got, ["ask", "done"]);
    assert.equal(await ask({}, join(dir, "missing.sock")).answer, null);
  } finally {
    server.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test("terminal id: cmux-tui terminal, else herdr pane inside herdr", () => {
  assert.equal(terminalId({ CMUX_TUI_TERMINAL_ID: "term_1", HERDR_ENV: "1", HERDR_PANE_ID: "w1:p2" }), "term_1");
  assert.equal(terminalId({ HERDR_ENV: "1", HERDR_PANE_ID: "w1:p2" }), "w1:p2");
  assert.equal(terminalId({ HERDR_PANE_ID: "w1:p2" }), undefined);
  assert.equal(terminalId({}), undefined);
  assert.equal(terminalId({ HC_TERMINAL_ID: "t3", HERDR_ENV: "1", HERDR_PANE_ID: "w1:p2" }), "t3");
});

test("form answers by option index when labels repeat", () => {
  const form = { id: "f", fields: [{ key: "k", type: "string", options: [
    { label: "Same", value: "first" }, { label: "Same", value: "second" }] }] };
  assert.deepEqual(formAnswer(form, [["Same"]], [[1]]), { k: "second" });
  assert.equal(formAnswer(form, [["Same"]], [[7]]), null);
  assert.equal(formAnswer(form, [["Same"]], [[0, 0]]), null);
  assert.deepEqual(formAnswer(form, [["Same"]]), { k: "first" });
});

test("no request through a directory others can open", async () => {
  const { mkdir, chmod } = await import("node:fs/promises");
  const dir = await mkdtemp(join(tmpdir(), "ad-open-"));
  await chmod(dir, 0o777);
  assert.equal(await ask({ t: "ask" }, join(dir, "deck.sock")).answer, null);
  await rm(dir, { recursive: true });
});
