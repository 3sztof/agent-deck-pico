import copy
import json

import snapshots


def crowded():
    return {"t": "s", "w": [
        {"id": str(i), "wid": "ws", "wn": "Workspace", "n": "Tab " + str(i),
         "s": "ask", "fin": 0, "sn": 1, "a": "opencode",
         "u": "p" * 160, "us": ["p" * 120] * 3, "m": "r" * 400,
         "d": [{"r": str(i), "k": "p", "h": "Bash", "x": "command " * 70, "left": 100}]}
        for i in range(8)]}


def test_crowded_snapshot_preserves_status_and_fits_receiver():
    snap = crowded()
    original = copy.deepcopy(snap)
    fitted = snapshots.fit(snap)
    assert len(snapshots.encode(fitted)) <= 6144
    assert snap == original
    assert [w["id"] for w in fitted["w"]] == [str(i) for i in range(8)]
    assert all(w["s"] == "ask" and w["sn"] == 1 for w in fitted["w"])
    assert sum(len(w["d"]) + w.get("om", 0) for w in fitted["w"]) == 8
    # A retained decision is intact: don't approve an additionally truncated command.
    for w in fitted["w"]:
        for d in w["d"]:
            assert d["x"] == original["w"][int(w["id"])]["d"][0]["x"]


def test_small_snapshot_is_unchanged():
    snap = {"t": "s", "w": [crowded()["w"][0]]}
    assert snapshots.fit(snap) == snap


def test_large_questions_are_omitted_whole_with_terminal_notice():
    snap = crowded()
    snap["w"][0]["d"] = [{"r": "big", "k": "q", "q": [{"o": ["x" * 7000]}]}]
    fitted = snapshots.fit(snap)
    assert len(snapshots.encode(fitted)) <= 6144
    assert fitted["w"][0]["d"] == []
    assert fitted["w"][0]["om"] == 1
    assert fitted["w"][0]["s"] == "ask"


def test_budget_counts_json_escaping_and_newline():
    snap = {"t": "s", "w": [{"id": "1", "s": "done", "d": [], "m": '"\n\\' * 2000}]}
    assert len(snapshots.encode(snapshots.fit(snap))) <= 6144
    assert json.loads(snapshots.encode(snapshots.fit(snap)))["w"][0]["id"] == "1"
