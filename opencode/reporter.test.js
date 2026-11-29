import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { Reporter, toolPreview } from "./reporter.js";

function info(id, parentID) {
  return { id, parentID, time: { busy: 1000, idle: 0, updated: 1000 } };
}

test("records parent/child execution boundaries", async () => {
  const directory = await mkdtemp(join(tmpdir(), "deck-reporter-"));
  try {
    const r = new Reporter(join(directory, "report.json"), () => 4000, null);
    r.record(info("parent"), "busy", 1000);
    r.record(info("child", "parent"), "busy", 2000);
    r.record(info("parent"), "succeeded", 3000);
    await r.write();
    const result = JSON.parse(await readFile(r.path, "utf8"));
    assert.equal(result.updated, 4);
    assert.equal(result.sessions.find(s => s.id === "child").state, "busy");
    assert.equal(result.sessions.find(s => s.id === "child").parent, "parent");
    assert.equal(result.sessions.find(s => s.id === "parent").finished, 3);
    assert.deepEqual(Object.keys(result.sessions[0]).sort(),
      ["finished", "id", "parent", "started", "state", "updated"]);
    const { mode } = await import("node:fs/promises").then(fs => fs.stat(r.path));
    assert.equal(mode & 0o777, 0o600, "only the user may read the report");
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("older seed or replay cannot overwrite a newer completion", () => {
  const r = new Reporter("unused");
  r.record(info("A"), "succeeded", 3000);
  r.record(info("A"), "busy", 1000);
  assert.equal(r.sessions.get("A").state, "succeeded");
});

test("a second execution gets its own start and finish", () => {
  const r = new Reporter("unused");
  r.record(info("A"), "busy", 1000);
  r.record(info("A"), "succeeded", 2000);
  r.record(info("A"), "busy", 3000);
  r.record(info("A"), "succeeded", 4000);
  assert.equal(r.sessions.get("A").started, 3);
  assert.equal(r.sessions.get("A").finished, 4);
});

test("simultaneous writes serialize and leave valid latest JSON", async () => {
  const directory = await mkdtemp(join(tmpdir(), "deck-reporter-"));
  try {
    const r = new Reporter(join(directory, "report.json"), () => 10000);
    r.record(info("A"), "busy", 1000);
    const a = r.write();
    r.record(info("A"), "succeeded", 3000);
    await Promise.all([a, r.write()]);
    assert.equal(JSON.parse(await readFile(r.path, "utf8")).sessions[0].state, "succeeded");
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});


test("activity: prompt, current tool, reply; a new prompt starts over", () => {
  const r = new Reporter("unused");
  r.prompt("A", "add the tab header to the deck", 1000);
  r.tool("A", "bash", { command: "make test", description: "run tests" }, 2000);
  assert.deepEqual(r.activity.get("A"),
    { prompt: "add the tab header to the deck", tool: "bash make test", reply: "", at: 2 });
  r.reply("A", "Done: the header shows the workspace.", 3000);
  assert.equal(r.activity.get("A").tool, "", "a reply ends the tool step");
  assert.equal(r.activity.get("A").reply, "Done: the header shows the workspace.");
  r.prompt("A", "now the overview", 4000);
  assert.deepEqual(r.activity.get("A"), { prompt: "now the overview", tool: "", reply: "", at: 4 });
});

test("activity text is capped and only written for sessions with activity", async () => {
  const directory = await mkdtemp(join(tmpdir(), "deck-reporter-"));
  try {
    const r = new Reporter(join(directory, "report.json"), () => 9000);
    r.record(info("A"), "busy", 1000);
    r.record(info("B"), "busy", 1000);
    r.prompt("A", "x".repeat(5000), 2000);
    r.reply("A", "y".repeat(5000), 3000);
    await r.write();
    const out = JSON.parse(await readFile(r.path, "utf8"));
    const a = out.sessions.find(s => s.id === "A");
    assert.ok(a.activity.prompt.length <= 400 && a.activity.reply.length <= 1200);
    assert.equal(out.sessions.find(s => s.id === "B").activity, undefined);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("older activity never replaces newer", () => {
  const r = new Reporter("unused");
  r.reply("A", "new", 5000);
  r.prompt("A", "old prompt", 1000);
  assert.equal(r.activity.get("A").reply, "new");
});

test("tool preview: commands, paths, urls, else the name", () => {
  assert.equal(toolPreview("bash", { command: "git status\ngit diff" }), "bash git status");
  assert.equal(toolPreview("edit", { filePath: "/repo/device/main.py", oldString: "a" }),
    "edit /repo/device/main.py");
  assert.equal(toolPreview("webfetch", { url: "https://opencode.ai/docs" }),
    "webfetch https://opencode.ai/docs");
  assert.equal(toolPreview("todowrite", { todos: [1, 2] }), "todowrite");
  assert.ok(toolPreview("bash", { command: "z".repeat(500) }).length <= 120);
});
