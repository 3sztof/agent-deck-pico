"""cmux-tui backend: snapshot mapping, approvals over the local socket, the Claude hook.

Fixture shapes follow a cmux-tui 0.1.0 session (docs/kb/cmux.md, 2026-11-29); ids and
names are made up.
"""

import io
import json
import os
import socket
import threading
import time

import pytest

import agent_hook
import approvals
import bridge
import cmux_tui
import tabs

WS_A, WS_B = "ws_" + "a" * 32, "ws_" + "b" * 32
SCR_A, SCR_B = "screen_" + "a" * 32, "screen_" + "b" * 32
PANE_A, PANE_B = "pane_" + "a" * 32, "pane_" + "b" * 32
TAB_A, TAB_B, TAB_C = "tab_" + "a" * 32, "tab_" + "b" * 32, "tab_" + "c" * 32
TERM_A, TERM_B, TERM_C = "term_" + "a" * 32, "term_" + "b" * 32, "term_" + "c" * 32


def session(agents=(), notifications=()):
    return {
        "workspaces": [{"id": WS_A, "index": 0, "name": "widgets", "focused": True},
                       {"id": WS_B, "index": 1, "name": "notes", "focused": False}],
        "screens": [{"id": SCR_A, "workspace_id": WS_A}, {"id": SCR_B, "workspace_id": WS_B}],
        "panes": [{"id": PANE_A, "screen_id": SCR_A}, {"id": PANE_B, "screen_id": SCR_B}],
        "tabs": [{"id": TAB_A, "index": 0, "pane_id": PANE_A, "content_kind": "terminal",
                  "content_id": TERM_A, "name": None},
                 {"id": TAB_C, "index": 1, "pane_id": PANE_A, "content_kind": "terminal",
                  "content_id": TERM_C, "name": None},
                 {"id": TAB_B, "index": 0, "pane_id": PANE_B, "content_kind": "terminal",
                  "content_id": TERM_B, "name": None}],
        "terminals": [{"id": TERM_A, "title": "~/src/widgets", "cwd": "/tmp/widgets"},
                      {"id": TERM_C, "title": "shell", "cwd": "/tmp/widgets"},
                      {"id": TERM_B, "title": "~/notes", "cwd": "/tmp/notes"}],
        "agents": list(agents),
        "notifications": list(notifications),
    }


def agent(term, state, name="claude", at=1_800_000_000_000):
    return {"id": "agent_" + term[5:], "terminal_id": term, "state": state, "source": "hook",
            "updated_at_ms": str(at), "extra": {"agent": name, "agent_session_id": "s-1"}}


class FakeClient:
    path = "/nonexistent"

    def __init__(self, snap):
        self.snap = snap
        self.calls = []

    def call(self, op, params=None, mutation=False):
        self.calls.append((op, params, mutation))
        if op == "session.snapshot":
            return self.snap
        return {}


class NoServer:
    def __init__(self, pending=None, activity=None):
        self.pending, self.activity = pending or {}, activity or {}

    def snapshot(self):
        return dict(self.pending), dict(self.activity)

    def get(self, rid):
        return self.pending.get(rid)


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(cmux_tui.settings, "SHOW_MODEL", False)
    monkeypatch.setattr(cmux_tui.session_reports, "DIRECTORY", str(tmp_path / "reports"))


def tui(snap, server=None):
    return cmux_tui.TuiBridge(client=FakeClient(snap), server=server or NoServer())


def screens(b):
    return {w["id"]: w for w in b.snapshot()["w"]}


def test_agent_states_map_to_deck_states():
    snap = session([agent(TERM_A, "working"), agent(TERM_B, "blocked", "codex")])
    w = screens(tui(snap))
    assert w[TAB_A]["s"] == tabs.RUN and w[TAB_A]["a"] == "claude"
    assert w[TAB_B]["s"] == tabs.ASK and w[TAB_B]["p"] == "needs you"
    assert TAB_C not in w, "a plain shell next to an agent tab stays off the deck"
    assert w[TAB_B]["wn"] == "notes"


def test_finished_agent_is_your_turn_until_read():
    note = {"id": "notification_" + "1" * 32, "terminal_id": TERM_A, "unread": True,
            "title": "Claude finished"}
    w = screens(tui(session([agent(TERM_A, "idle")], [note])))
    assert (w[TAB_A]["s"], w[TAB_A]["sn"]) == (tabs.DONE, 0)
    w = screens(tui(session([agent(TERM_A, "idle")])))
    assert w[TAB_A]["s"] == tabs.IDLE


def test_ended_agent_and_empty_workspace_show_the_workspace():
    w = screens(tui(session([agent(TERM_B, "done")])))
    assert w[WS_B]["s"] == tabs.IDLE and w[WS_B]["a"] == ""
    assert w[WS_A]["n"] == "widgets"


def test_hidden_workspaces(monkeypatch):
    monkeypatch.setattr(cmux_tui.settings, "HIDE_WORKSPACES", ["NOTE"])
    assert all(w["wid"] != WS_B for w in tui(session()).snapshot()["w"])


def test_run_time_from_the_journal():
    b = tui(session([agent(TERM_A, "working")]))
    b.enqueue({"kind": "agent.turn.started", "occurred_at_ms": str(int((time.time() - 42) * 1000)),
               "subjects": [{"kind": "terminal", "id": TERM_A}]})
    assert 41 <= screens(b)[TAB_A]["rs"] <= 44


def test_no_open_on_cmux_tui():
    """cmux-tui's focus doesn't move an attached window (docs/kb/cmux.md): the deck hides
    "open" and nothing is sent to cmux-tui."""
    b = tui(session([agent(TERM_A, "working")]))
    assert b.snapshot()["go"] == 0
    ok, why = b.focus({"id": TAB_A})
    assert not ok and "cmux-tui" in why
    assert not [op for op, p, mut in b.client.calls if mut]


def test_opencode_report_binds_by_terminal(tmp_path, monkeypatch):
    d = tmp_path / "reports"
    d.mkdir()
    now = time.time()
    (d / "1.json").write_text(json.dumps({"v": 1, "updated": now, "sessions": [
        {"id": "ses_root", "parent": None, "state": "busy", "started": now - 5, "finished": 0,
         "updated": now, "terminal": TERM_B,
         "activity": {"prompt": "tidy the notes", "tool": "bash ls", "reply": "", "at": now}},
        {"id": "ses_child", "parent": "ses_root", "state": "busy", "started": now - 2,
         "finished": 0, "updated": now, "terminal": TERM_B}]}))
    w = screens(tui(session([agent(TERM_B, "idle", "opencode")])))
    assert w[TAB_B]["s"] == tabs.RUN and w[TAB_B]["p"] == "2 active sessions"
    assert (w[TAB_B]["u"], w[TAB_B]["t"]) == ("tidy the notes", "bash ls")


def server_with(req):
    srv = NoServer()
    p = approvals.Pending(dict({"agent": "claude", "terminal": TERM_A, "session": "s-1",
                                "tool": "Bash", "text": "", "timeout": 120}, **req),
                          conn=None, now=time.time())
    srv.pending[p.rid] = p
    return srv, p


def test_pending_permission_on_its_tab_and_only_safe_modes():
    srv, p = server_with({"kind": "p", "text": "$ rm build.log"})
    b = tui(session([agent(TERM_A, "blocked")]), srv)
    w = screens(b)
    d = w[TAB_A]["d"][0]
    assert (d["r"], d["k"], d["h"], d["x"]) == (p.rid, "p", "Bash", "$ rm build.log")
    for mode in ("always", "all", "bypass"):
        assert b.reply({"rid": p.rid, "k": "p", "a": mode}) == (False, "mode")
    assert b.reply({"rid": "nope", "k": "p", "a": "once"}) == (False, "not pending")
    sent = []
    p.deliver = lambda answer: sent.append(answer) or True
    assert b.reply({"rid": p.rid, "k": "p", "a": "once"}) == (True, "")
    assert sent == [{"a": "once"}]


def test_question_reply_sends_labels_by_index():
    qs = [{"prompt": "Which db?", "header": "DB", "multi_select": False,
           "options": [{"label": "Same"}, {"label": "Same"}]}]
    srv, p = server_with({"kind": "q", "questions": qs})
    b = tui(session([agent(TERM_A, "blocked")]), srv)
    b.snapshot()
    sent = []
    p.deliver = lambda answer: sent.append(answer) or True
    assert b.reply({"rid": p.rid, "k": "q", "oi": [[0, 1]]}) == (False, "option")
    assert b.reply({"rid": p.rid, "k": "q", "oi": [[True]]}) == (False, "option")
    assert b.reply({"rid": p.rid, "k": "q", "oi": [[1]]}) == (True, "")
    assert sent == [{"labels": [["Same"]], "oi": [[1]]}]


def test_a_refused_answer_carries_the_agents_reason():
    # OpenCode rejected an answer from the deck; the deck said only "not delivered"
    # (2026-12-04). The hook's reason now reaches the log and the deck.
    srv, p = server_with({"kind": "x", "text": "1. rename"})
    b = tui(session([agent(TERM_A, "blocked")]), srv)
    b.snapshot()

    def refuse(answer):
        p.why = "Invalid option for form field: q0"
        return False
    p.deliver = refuse
    assert b.reply({"rid": p.rid, "k": "x", "a": "manual"}) == (
        False, "Invalid option for form field: q0")


def test_unconfirmed_delivery_is_unknown():
    srv, p = server_with({"kind": "x", "text": "1. rename"})
    b = tui(session([agent(TERM_A, "blocked")]), srv)
    b.snapshot()
    p.deliver = lambda answer: None
    assert b.reply({"rid": p.rid, "k": "x", "a": "manual"}) == (None, "delivery not confirmed")


def test_backend_selection(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge.settings, "BACKEND", None)
    assert bridge.backend({"CMUX_TUI_SOCKET": "/x.sock"}) == "cmux-tui"
    monkeypatch.setattr(bridge.sys, "platform", "linux")
    env = {"XDG_RUNTIME_DIR": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
           "XDG_STATE_HOME": str(tmp_path / "state")}
    assert bridge.backend(env) == "cmux-app"
    (tmp_path / "cmux-tui-{}".format(os.getuid())).mkdir()
    assert bridge.backend(env) == "cmux-tui"
    monkeypatch.setattr(bridge.settings, "BACKEND", "cmux-app")
    assert bridge.backend({"CMUX_TUI_SOCKET": "/x.sock"}) == "cmux-app"


def test_socket_path(monkeypatch):
    monkeypatch.setattr(cmux_tui.settings, "SOCKET", None)
    monkeypatch.setattr(cmux_tui.settings, "SESSION", None)
    env = {"XDG_RUNTIME_DIR": "/run/user/7"}
    uid = os.getuid()
    assert cmux_tui.socket_path(env) == "/run/user/7/cmux-tui-{}/main.sock".format(uid)
    assert cmux_tui.socket_path(dict(env, CMUX_TUI_SOCKET="/s/x.sock")) == "/s/x.sock"
    monkeypatch.setattr(cmux_tui.settings, "SESSION", "agents")
    assert cmux_tui.socket_path(dict(env, CMUX_TUI_SOCKET="/s/x.sock")).endswith("/agents.sock")


# -- the approval socket and the Claude hook, end to end over a real Unix socket --

@pytest.fixture
def live(tmp_path, monkeypatch):
    path = str(tmp_path / "rt" / "deck.sock")
    monkeypatch.setenv("AGENT_DECK_SOCKET", path)
    monkeypatch.setenv("CMUX_TUI_TERMINAL_ID", TERM_A)
    stop = threading.Event()
    srv = approvals.Server(path=path).start(stop)
    yield srv
    stop.set()


def run_hook(event):
    out = io.StringIO()
    t = threading.Thread(target=agent_hook.main, args=(io.StringIO(json.dumps(event)), out))
    t.start()
    return t, out


def wait_pending(srv, n=1):
    for _ in range(100):
        pending, _ = srv.snapshot()
        if len(pending) >= n:
            return pending
        time.sleep(0.02)
    raise AssertionError("no request reached the bridge")


def test_socket_dir_is_private(live):
    assert os.stat(os.path.dirname(live.path)).st_mode & 0o777 == 0o700
    assert os.stat(live.path).st_mode & 0o777 == 0o600


def test_hook_permission_round_trip(live):
    t, out = run_hook({"hook_event_name": "PermissionRequest", "session_id": "s-1",
                       "tool_name": "Bash", "tool_input": {"command": "rm build.log"}})
    (p,) = wait_pending(live).values()
    assert (p.req["kind"], p.req["text"], p.req["terminal"]) == ("p", "$ rm build.log", TERM_A)
    assert p.deliver({"a": "once"}) is True
    t.join(5)
    assert json.loads(out.getvalue())["hookSpecificOutput"]["decision"] == {"behavior": "allow"}


def test_hook_question_and_plan_answers():
    q = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [
        {"question": "Extras?", "header": "X", "multiSelect": True,
         "options": [{"label": "Auth"}, {"label": "Logs"}]}]}}
    out = agent_hook.decision(q, {"t": "answer", "labels": [["Auth", "Logs"]]})
    assert out["hookSpecificOutput"]["decision"]["updatedInput"]["answers"] == \
        {"Extras?": "Auth, Logs"}
    assert agent_hook.decision(q, {"t": "answer", "labels": [["Other"]]}) is None
    plan = {"tool_name": "ExitPlanMode", "tool_input": {"plan": "1. go"}}
    d = agent_hook.decision(plan, {"t": "answer", "a": "manual"})["hookSpecificOutput"]
    assert d["decision"]["updatedPermissions"][0]["mode"] == "default"
    assert agent_hook.decision(plan, {"t": "answer", "a": "auto"}) is None
    perm = {"tool_name": "Bash", "tool_input": {}}
    assert agent_hook.decision(perm, {"t": "answer", "a": "always"}) is None
    assert agent_hook.decision(perm, {"t": "pass"}) is None


def test_hook_hangup_withdraws_request(live):
    s = socket.socket(socket.AF_UNIX)
    s.connect(live.path)
    s.sendall(json.dumps({"v": 1, "t": "ask", "kind": "p", "terminal": TERM_A}).encode() + b"\n")
    wait_pending(live)
    s.close()
    for _ in range(100):
        if not live.snapshot()[0]:
            break
        time.sleep(0.02)
    assert not live.snapshot()[0]


def test_no_deck_means_pass(live):
    live.ready = lambda: False
    t, out = run_hook({"hook_event_name": "PermissionRequest", "session_id": "s-1",
                       "tool_name": "Bash", "tool_input": {"command": "ls"}})
    t.join(5)
    assert out.getvalue() == "" and not live.snapshot()[0]


def test_hook_activity(live):
    for ev in ({"hook_event_name": "UserPromptSubmit", "prompt": "rename the widget"},
               {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                "tool_input": {"command": "make test\nmake check"}},
               {"hook_event_name": "Stop", "last_assistant_message": "Renamed it."}):
        t, _ = run_hook(dict(ev, session_id="s-1"))
        t.join(5)
    for _ in range(100):
        a = live.snapshot()[1].get(TERM_A, {})
        if a.get("m"):
            break
        time.sleep(0.02)
    assert (a["u"], a["m"], a["t"], a["a"]) == ("rename the widget", "Renamed it.", "", "claude")


def test_hook_outside_cmux_tui_does_nothing(monkeypatch):
    monkeypatch.delenv("CMUX_TUI_TERMINAL_ID", raising=False)
    monkeypatch.delenv("HERDR_ENV", raising=False)
    out = io.StringIO()
    agent_hook.main(io.StringIO(json.dumps({"hook_event_name": "PermissionRequest"})), out)
    assert out.getvalue() == ""


def test_parse_rejects_malformed():
    assert approvals.parse(b"not json") is None
    assert approvals.parse(json.dumps({"v": 1, "t": "ask", "kind": "z"})) is None
    bad_q = {"v": 1, "t": "ask", "kind": "q", "questions": [{"options": [{"label": 3}]}]}
    assert approvals.parse(json.dumps(bad_q)) is None
    ok = approvals.parse(json.dumps({"v": 1, "t": "ask", "kind": "p", "timeout": 10 ** 6}))
    assert ok["timeout"] == approvals.MAX_TIMEOUT_S


# -- review fixes (2026-11-29) --

def test_socket_fallback_is_not_shared_tmp(monkeypatch):
    p = approvals.socket_path({"XDG_STATE_HOME": "/st"})
    assert p == "/st/agent-deck/run/deck.sock"


def test_server_refuses_open_directory_without_chmod(tmp_path):
    d = tmp_path / "open"
    d.mkdir(mode=0o755)
    d.chmod(0o755)
    with pytest.raises(PermissionError):
        approvals.Server(path=str(d / "deck.sock")).start(threading.Event())
    assert d.stat().st_mode & 0o777 == 0o755, "never chmods a directory it didn't create"


def test_hook_skips_a_directory_others_can_open(tmp_path, monkeypatch):
    d = tmp_path / "planted"
    d.mkdir()
    d.chmod(0o777)
    monkeypatch.setenv("AGENT_DECK_SOCKET", str(d / "deck.sock"))
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(d / "deck.sock"))
    s.listen(1)
    assert agent_hook._send({"t": "ask"}, wait=True) is None
    s.settimeout(0.2)
    with pytest.raises(OSError):
        s.accept()
    s.close()


def test_peer_is_this_user():
    a, b = socket.socketpair()
    assert approvals.peer_ok(a)
    a.close()
    b.close()


def test_second_bridge_refuses_and_keeps_the_first_socket(live):
    with pytest.raises(OSError, match="another bridge"):
        approvals.Server(path=live.path).start(threading.Event())
    assert os.path.exists(live.path)


def test_deck_gone_releases_pending(live, monkeypatch):
    monkeypatch.setattr(approvals, "AWAY_GRACE_S", 0.5)
    up = [True]
    live.ready = lambda: up[0]
    t, out = run_hook({"hook_event_name": "PermissionRequest", "session_id": "s-1",
                       "tool_name": "Bash", "tool_input": {"command": "ls"}})
    wait_pending(live)
    up[0] = False
    t.join(3)
    assert not t.is_alive() and out.getvalue() == ""


def test_a_short_deck_outage_keeps_the_request(live, monkeypatch):
    # A board update pauses the bridge for about a minute and a replug for a few seconds;
    # a request on the deck stays there through a short one (2026-11-30: a question vanished
    # from the deck and had to be answered in the terminal).
    monkeypatch.setattr(approvals, "AWAY_GRACE_S", 5)
    up = [True]
    live.ready = lambda: up[0]
    t, _ = run_hook({"hook_event_name": "PermissionRequest", "session_id": "s-1",
                     "tool_name": "Bash", "tool_input": {"command": "ls"}})
    wait_pending(live)
    up[0] = False
    time.sleep(1)
    up[0] = True
    time.sleep(0.5)
    assert t.is_alive() and live.snapshot()[0], "still on the deck"
    for p in live.snapshot()[0].values():
        p.conn.close()
    t.join(3)


def test_long_labels_are_rejected_not_cut():
    q = {"v": 1, "t": "ask", "kind": "q",
         "questions": [{"options": [{"label": "x" * 201}, {"label": "ok"}]}]}
    assert approvals.parse(json.dumps(q)) is None


def test_hook_rejects_several_labels_for_single_select():
    q = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [
        {"question": "DB?", "multiSelect": False, "options": [{"label": "A"}, {"label": "B"}]}]}}
    assert agent_hook.decision(q, {"t": "answer", "labels": [["A", "B"]]}) is None
    assert agent_hook.decision(q, {"t": "answer", "labels": ["A"]}) is None


def test_client_recovers_when_session_list_is_empty_at_first(tmp_path):
    path = str(tmp_path / "c.sock")
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(path)
    srv.listen(4)
    sessions = [[], [{"id": "s1"}]]

    def serve():
        for _ in range(2):
            conn, _ = srv.accept()
            f = conn.makefile("rwb")
            for line in f:
                req = json.loads(line)
                op = req["operation"]
                res = ([{"id": "m1"}] if op == "machine.list" else
                       sessions.pop(0) if op == "session.list" else {"workspaces": []})
                f.write((json.dumps({"id": req["id"], "ok": True, "result": res}) + "\n").encode())
                f.flush()
            conn.close()
    threading.Thread(target=serve, daemon=True).start()
    c = cmux_tui.Client(path)
    with pytest.raises(cmux_tui.ProtocolError):
        c.call("session.snapshot")
    assert c.f is None
    assert c.call("session.snapshot") == {"workspaces": []}
    srv.close()


def test_sessions_lists_sockets(tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert cmux_tui.sessions(env) == []
    d = tmp_path / "cmux-tui-{}".format(os.getuid())
    d.mkdir()
    (d / "main.sock").touch()
    (d / "work.sock").touch()
    (d / "notes.txt").touch()
    assert cmux_tui.sessions(env) == ["main", "work"]
