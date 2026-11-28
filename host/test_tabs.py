"""host/tabs.py on event sequences recorded from cmux (docs/kb/cmux.md, 2026-11-27).

    make test-host
"""

import json
import os

import tabs

SID, WID = "SURF", "WS"
T0 = 1_800_000_000.0


def ps(t, event, *states, sid=SID):
    return {"name": "program_status.changed", "surface_id": sid, "workspace_id": WID,
            "_t": T0 + t, "payload": {"event": event,
                                      "records": [{"state": s} for s in states]}}


def pill(t, label, agent="opencode"):
    return {"name": "sidebar.metadata.updated", "_t": T0 + t,
            "payload": {"command": "set_status",
                        "args": "{} {} --tab={} --panel={}".format(agent, label, WID, SID)}}


def replay(events, at):
    """Feed events (event time, as on a replay) and return the tab's state at T0 + at."""
    tb = tabs.Tabs(stale_s=20)
    for e in events:
        tb.on_event(e, now=e["_t"])
    return tb, tb.state(tb.tabs[SID], now=T0 + at)[0]


def test_opencode_silent_turn_stays_working():
    # One `working` per turn, then nothing for minutes (seen: 09:21:23 -> 09:28:14).
    _, st = replay([ps(0, "report", "working"), ps(0, "report", "working", "working")], 400)
    assert st == tabs.RUN


def test_opencode_turn_end():
    ev = [ps(0, "report", "working"), ps(400, "clear", "working"), ps(400, "report", "idle"),
          pill(400, "Idle")]
    _, st = replay(ev, 401)
    assert st == tabs.IDLE  # replayed on connect: never seen running, so plain idle


def test_opencode_subagent_stop_keeps_parent_working():
    # A subagent's Stop sets the "opencode Idle" pill while the parent still works.
    _, st = replay([ps(0, "report", "working"), pill(60, "Idle")], 90)
    assert st == tabs.RUN


def test_needs_input_pill_beats_working():
    _, st = replay([ps(0, "report", "working"), pill(30, "Pi needs input", "pi")], 31)
    assert st == tabs.ASK


def test_agent_busy_before_bridge_connects_shows_working():
    # A workspace: `working` at 09:26:15, bridge connected 10 min later.
    _, st = replay([ps(0, "report", "working")], 600)
    assert st == tabs.RUN


def omp_turn(n):
    ev = []
    for i in range(n):
        ev += [ps(i * 2, "prompt_start"), ps(i * 2 + 0.001, "report", "working")]
    return ev


def test_omp_pulsing_working():
    _, st = replay(omp_turn(10), 20)
    assert st == tabs.RUN


def test_omp_goes_quiet_counts_as_finished():
    tb, st = replay(omp_turn(10), 18)
    assert st == tabs.RUN
    tb.snapshot_states(now=T0 + 18)  # the bridge saw it running
    states = tb.snapshot_states(now=T0 + 18 + 25)
    assert states[SID][0] == tabs.DONE


def test_opencode_after_omp_on_same_tab_doesnt_go_stale():
    ev = omp_turn(5) + [ps(100, "clear"), ps(200, "report", "working")]
    _, st = replay(ev, 500)
    assert st == tabs.RUN


def note(t, name, is_read=None, sid=SID):
    p = {} if is_read is None else {"is_read": is_read}
    return {"name": name, "surface_id": sid, "workspace_id": WID, "_t": T0 + t, "payload": p}


def finish(extra):
    """A turn that runs 0..100 s; the bridge snapshots at 50 and 102 (finish noticed)."""
    tb = tabs.Tabs(stale_s=20)
    for e in [ps(0, "report", "working")]:
        tb.on_event(e, now=e["_t"])
    tb.snapshot_states(now=T0 + 50)
    for e in [ps(100, "clear", "working"), ps(100, "report", "idle")] + extra:
        tb.on_event(e, now=e["_t"])
    tb.snapshot_states(now=T0 + 102)
    return tb.tabs[SID]


def test_finish_not_seen_glows():
    t = finish([note(100, "notification.created", is_read=False)])
    assert t.finished_at and not t.seen()


def test_event_without_name_is_ignored():
    tabs.Tabs(stale_s=20).on_event({"type": "gap"})  # bridge's resume-gap marker


def run_and_stop(start, stop, extra=()):
    tb = tabs.Tabs(stale_s=20)
    tb.snapshot_states(now=T0 - 10)  # the bridge was already running
    evs = sorted([ps(start, "report", "working"), ps(stop, "report", "idle"), *extra],
                 key=lambda e: e["_t"])
    for e in evs:
        tb.on_event(e, now=e["_t"])
        tb.snapshot_states(now=e["_t"])
    tb.snapshot_states(now=T0 + stop + 2)
    return tb.snapshot_states(now=T0 + stop + 4)[SID][0]


def prompt(t, sid=SID):
    return {"name": "agent.hook.UserPromptSubmit", "category": "agent", "workspace_id": WID,
            "_t": T0 + t, "payload": {"surface_id": sid, "_source": "codex"}}


def ws_prompt(t):
    return {"name": "workspace.prompt.submitted", "workspace_id": WID, "_t": T0 + t,
            "payload": {}}


def test_agent_booting_is_not_done():
    # codex start: idle -> working -> idle in ~4 s, no prompt (10:20:37 / 10:23:20)
    assert run_and_stop(0, 4) == tabs.IDLE


def test_short_prompted_turn_is_done():
    assert run_and_stop(0, 3, [prompt(0)]) == tabs.DONE


def test_workspace_prompt_without_surface_counts():
    # codex: UserPromptSubmit / workspace.prompt.submitted often carry no surface
    tb = tabs.Tabs(stale_s=20)
    tb.tab(SID, WID)
    tb.snapshot_states(now=T0 - 10)
    for e in [ws_prompt(0), ps(0.2, "report", "working"), ps(3, "report", "idle")]:
        tb.on_event(e, now=e["_t"])
        tb.snapshot_states(now=e["_t"])
    assert tb.snapshot_states(now=T0 + 5)[SID][0] == tabs.DONE


def test_long_unprompted_run_is_done():
    assert run_and_stop(0, 60) == tabs.DONE


def test_finish_while_in_the_tab_is_seen():
    # You're in the tab: cmux creates the notification already read.
    assert finish([note(100, "notification.created", is_read=True)]).seen()


def test_reading_the_notification_later_is_seen():
    t = finish([note(100, "notification.created", is_read=False), note(130, "notification.read")])
    assert t.seen()


def sessions_file(tmp_path, monkeypatch, pid=4242, start=1000, up=T0):
    d = tmp_path / ".cmuxterm"
    d.mkdir(exist_ok=True)
    (d / "codex-hook-sessions.json").write_text(json.dumps({"sessions": {"s1": {
        "surfaceId": SID, "workspaceId": WID, "agentLifecycle": "running",
        "updatedAt": up, "pid": pid, "pidStartSeconds": start}}}))
    monkeypatch.setattr(tabs, "HOME", str(tmp_path))


def test_quit_agent_leaves_the_deck(tmp_path, monkeypatch):
    # Seen 2026-11-27: codex quit in a workspace; cmux kept "running" and the deck said YOUR TURN.
    sessions_file(tmp_path, monkeypatch)
    tb = tabs.Tabs(stale_s=20)
    tb.on_event(ps(-5, "report", "idle"), now=T0 - 5)
    tb.load_sessions(alive=lambda procs: set(procs), now=T0)
    assert tb.tabs[SID].name() == "codex"
    tb.load_sessions(alive=lambda procs: set(), now=T0 + 10)
    t = tb.tabs[SID]
    assert t.name() == "" and tb.state(t, now=T0 + 11) == (tabs.IDLE, "closed")


def test_new_agent_in_the_same_tab_reopens_it(tmp_path, monkeypatch):
    sessions_file(tmp_path, monkeypatch)
    tb = tabs.Tabs(stale_s=20)
    tb.load_sessions(alive=lambda procs: set(), now=T0)
    tb.on_event(pill(20, "Running", "pi"), now=T0 + 20)
    assert tb.tabs[SID].name() == "pi"


def test_reused_pid_is_not_alive():
    me = os.getpid()
    assert tabs.processes_alive([(me, 1.0)]) == set()  # same pid, other start time
    assert tabs.processes_alive([(me, None)]) == {(me, None)}


def test_focus_before_the_turn_doesnt_count():
    t = finish([note(10, "surface.focused"), note(100, "notification.created", is_read=False)])
    assert not t.seen()


def test_short_task_between_snapshots_is_not_lost():
    tb = tabs.Tabs(stale_s=20)
    tb.snapshot_states(now=T0 - 1)
    for e in [prompt(0), ps(0.1, "report", "working"), ps(1, "report", "idle")]:
        tb.on_event(e, now=e["_t"])
    assert tb.snapshot_states(now=T0 + 3)[SID][0] == tabs.DONE
    assert tb.tabs[SID].finished_at == T0 + 1


def test_omp_pulse_does_not_create_a_new_turn():
    tb = tabs.Tabs(stale_s=20)
    tb.snapshot_states(now=T0 - 1)
    for e in omp_turn(10):
        tb.on_event(e, now=e["_t"])
    assert tb.tabs[SID].finished_at == 0
    assert tb.tabs[SID].run_t < T0 + 1
    assert tb.snapshot_states(now=T0 + 19)[SID][0] == tabs.RUN


def test_waiting_for_input_does_not_reset_run_start():
    tb = tabs.Tabs(stale_s=20)
    tb.snapshot_states(now=T0 - 1)
    for e in [ps(0, "report", "working"), ps(5, "report", "question"),
              ps(10, "report", "working"), ps(12, "report", "idle")]:
        tb.on_event(e, now=e["_t"])
    assert tb.snapshot_states(now=T0 + 14)[SID][0] == tabs.DONE
