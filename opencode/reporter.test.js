import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { Reporter } from "./reporter.js";

function info(id, parentID) {
  return { id, parentID, time: { busy: 1000, idle: 0, updated: 1000 } };
}

test("records parent/child execution boundaries, without prompt content", async () => {
  const directory = await mkdtemp(join(tmpdir(), "deck-reporter-"));
  try {
    const r = new Reporter(join(directory, "report.json"), () => 4000);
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
