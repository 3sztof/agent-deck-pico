import json

import tabs

NOW = 1_800_000_000.0


def record(sid, state, at, parent=None):
    return {"id": sid, "parent": parent, "state": state, "updated": at,
            "started": NOW, "finished": at if state != "busy" else 0}


def load(tmp_path, records, tb=None, updated=NOW + 10):
    (tmp_path / "report.json").write_text(json.dumps(
        {"v": 1, "updated": updated, "sessions": records}))
    tb = tb or tabs.Tabs(20)
    tb.session_tab["root"] = "SURF"
    tb.tab("SURF", "WS")
    tb.load_reports(str(tmp_path), now=NOW + 10)
    return tb


def test_busy_child_keeps_idle_parent_tab_running(tmp_path):
    tb = load(tmp_path, [record("root", "succeeded", NOW + 5),
                         record("child", "busy", NOW + 6, "root")])
    assert tb.snapshot_states(now=NOW + 10)["SURF"][0] == tabs.RUN
    assert tb.surface_for("cmux-feed-v1:b3BlbmNvZGU=:Y2hpbGQ=") == "SURF"


def test_explicit_short_execution_completes_without_poll_observing_run(tmp_path):
    tb = load(tmp_path, [record("root", "succeeded", NOW + 1)])
    state, _, finished = tb.snapshot_states(now=NOW + 10)["SURF"]
    assert state == tabs.DONE and finished == NOW + 1


def test_stale_report_is_unknown_not_a_false_completion(tmp_path):
    tb = load(tmp_path, [record("root", "busy", NOW + 1)])
    tb.snapshot_states(now=NOW + 10)
    tb.load_reports(str(tmp_path), now=NOW + 100)
    state, label, finished = tb.snapshot_states(now=NOW + 100)["SURF"]
    assert state == tabs.LOST and "unavailable" in label and not finished


def test_unbound_child_does_not_guess_a_workspace(tmp_path):
    tb = load(tmp_path, [record("orphan", "busy", NOW + 1, "missing")])
    assert tb.snapshot_states(now=NOW + 10)["SURF"][0] == tabs.IDLE


def test_failed_execution_is_not_done(tmp_path):
    tb = load(tmp_path, [record("root", "failed", NOW + 5)])
    assert tb.snapshot_states(now=NOW + 10)["SURF"][0] == tabs.ERR


def test_newest_report_wins_across_plugin_reload_files(tmp_path):
    (tmp_path / "old.json").write_text(json.dumps(
        {"v": 1, "updated": NOW + 10, "sessions": [record("root", "busy", NOW + 1)]}))
    tb = load(tmp_path, [record("root", "succeeded", NOW + 9)])
    assert tb.snapshot_states(now=NOW + 10)["SURF"][0] == tabs.DONE


def test_busy_report_gives_run_start(tmp_path):
    tb = load(tmp_path, [record("root", "busy", NOW + 1)])
    assert tb.run_started("SURF") == NOW
