"""herdr app backend (host/herdr_core.py) against a fake herdr-core: terminal.list shapes as
measured from herdr-core 0.1.22 on 2026-11-30 (docs/kb/herdr-app.md)."""

import json
import os
import socket
import threading
import time

import pytest

import agent_hook
import bridge
import herdr_core
import tabs


def term(addr, space="sp1", where="widgets / 1", state=None, app="opencode", turn=0,
         seen=None, title="", kind=None, cwd="/tmp/widgets", status_ms=None):
    labels = {"where": where}
    if space:
        labels["herdr.space"] = space
        labels["herdr.tab"] = "tb_" + addr
    if seen is not None:
        labels["herdr.seen"] = str(seen)
    t = {"address": addr, "state": "live", "cwd": "/home", "labels": labels, "turn": turn,
         "title": title, "status": None, "status_ms": status_ms,
         "foreground": {"argv": [app or "zsh"], "cwd": cwd, "name": app or "zsh", "pid": 1}}
    if state:
        t["status"] = {"app": app, "state": state, "title": title}
        if kind:
            t["status"]["kind"] = kind
    return t


class FakeClient:
    path = "/nonexistent"

    def __init__(self, terms):
        self.terms, self.calls = terms, []

    def call(self, method, params=None):
        self.calls.append((method, params))
        if method == "terminal.list":
            return {"hidden_finished": 0, "terminals": self.terms}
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
    monkeypatch.setattr(herdr_core.settings, "SHOW_MODEL", False)
    monkeypatch.setattr(herdr_core.settings, "HIDE_WORKSPACES", [])
    monkeypatch.setattr(herdr_core.cmux_tui.session_reports, "DIRECTORY",
                        str(tmp_path / "reports"))


def hb(terms, server=None, run=None):
    return herdr_core.HerdrAppBridge(client=FakeClient(terms), server=server or NoServer(),
                                     run=run or (lambda *a, **k: None))


def screens(b):
    return {w["id"]: w for w in b.snapshot()["w"]}


def test_states_map_to_deck_states():
    w = screens(hb([term("t1", state="working", title="fix the build"),
                    term("t2", "sp2", "notes / review", state="blocked", kind="permission"),
                    term("t3", "sp2", "notes / 2", state=None, app=None),
                    term("t4", "sp3", "empty / 1", state=None, app=None)]))
    assert (w["t1"]["s"], w["t1"]["a"], w["t1"]["wn"], w["t1"]["n"]) == \
        (tabs.RUN, "opencode", "widgets", "fix the build")
    assert (w["t2"]["s"], w["t2"]["n"]) == (tabs.ASK, "review")
    assert "permission" in w["t2"]["p"]
    assert "t3" not in w, "a plain shell next to an agent stays off the deck"
    assert w["sp3"]["s"] == tabs.IDLE and w["sp3"]["n"] == "empty"


def test_task_title():
    assert herdr_core.task_title(term("t1", where="ws / review"), {}, "ws") == "review"
    assert herdr_core.task_title(term("t1", title="OC | Fix the build"), {}, "ws") == \
        "Fix the build"
    assert herdr_core.task_title(term("t1", title="OC | x"), {"title": "Session"}, "ws") == \
        "Session", "the agent's own report wins over the terminal title"
    assert herdr_core.task_title(term("t1"), {}, "ws") == "ws"


def test_hidden_workers_and_finished_terminals_stay_off():
    hidden = term("t5", space=None, state="working")
    gone = dict(term("t6", state="idle"), state="finished")
    assert screens(hb([hidden, gone])) == {}


def test_your_turn_until_seen_in_the_window():
    t = term("t1", state="working", turn=3, seen=3)
    b = hb([t])
    assert screens(b)["t1"]["s"] == tabs.RUN
    b.client.terms = [term("t1", state="idle", turn=4, seen=3, status_ms=1_800_000_000_000)]
    w = screens(b)["t1"]
    assert (w["s"], w["sn"]) == (tabs.DONE, 0)
    fid = w["fid"]
    b.client.terms = [term("t1", state="idle", turn=4, seen=4, status_ms=1_800_000_000_000)]
    w = screens(b)["t1"]
    assert (w["s"], w["sn"], w["fid"]) == (tabs.DONE, 1, fid), "seen: same finish, marked seen"


def test_idle_from_before_the_bridge_is_idle():
    w = screens(hb([term("t1", state="idle", turn=5, seen=5)]))
    assert w["t1"]["s"] == tabs.IDLE


def test_error_is_failed():
    w = screens(hb([term("t1", state="error", turn=2, seen=1)]))
    assert w["t1"]["s"] == tabs.ERR


def test_several_agents_in_a_space_get_one_screen_each_in_address_order():
    w = hb([term("t10", where="widgets / 2", state="idle"),
            term("t2", where="widgets / 1", state="working")]).snapshot()["w"]
    assert [(s["id"], s["ti"], s["tn"]) for s in w] == [("t2", 0, 2), ("t10", 1, 2)]


def test_hide_workspaces(monkeypatch):
    monkeypatch.setattr(herdr_core.settings, "HIDE_WORKSPACES", ["WIDG"])
    assert screens(hb([term("t1", state="working")])) == {}


def test_decision_from_the_hook_lands_on_its_terminal():
    class P:
        created, answered = 1.0, False
        req = {"kind": "p", "agent": "claude", "terminal": "t1", "tool": "Bash",
               "text": "$ ls"}

        def left(self, now):
            return 60

    w = screens(hb([term("t1", state="blocked", app="claude")], NoServer({"r1": P()})))
    assert w["t1"]["s"] == tabs.ASK and w["t1"]["d"][0]["r"] == "r1"


def test_open_uses_the_window_command(monkeypatch):
    calls = []

    class R:
        returncode, stdout, stderr = 0, '{"ok":true}', ""

    def run(args, **kw):
        calls.append(args)
        return R()
    monkeypatch.setattr(herdr_core, "herdr_app_cli", lambda: "/x/herdr-app")
    monkeypatch.setattr(herdr_core.sys, "platform", "linux")
    b = hb([term("t1", state="idle"), term("t9", "sp9", "quiet / 1")], run=run)
    b.snapshot()
    assert b.focus({"id": "t1"}) == (True, "")
    assert calls[-1] == ["/x/herdr-app", "do", "agent.focus", "--terminal", "t1"]
    assert b.focus({"id": "sp9"}) == (True, "")
    assert calls[-1] == ["/x/herdr-app", "do", "space.select", "--id", "sp9"]
    monkeypatch.setattr(herdr_core.sys, "platform", "darwin")
    assert b.focus({"id": "t1"}) == (True, "")
    assert calls[-2:] == [["/x/herdr-app", "do", "agent.focus", "--terminal", "t1"],
                          ["open", "-b", "dev.herdr.app"]], "macOS: bring Herdr to the front"
    assert b.focus({"id": "nope"}) == (False, "not on deck")
    R.stdout = '{"error":"no terminal t1"}'
    assert b.focus({"id": "t1"}) == (False, "no terminal t1")


def test_socket_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(herdr_core.settings, "SOCKET", None)
    monkeypatch.setattr(herdr_core.settings, "SESSION", None)
    env = {"XDG_STATE_HOME": str(tmp_path)}
    assert herdr_core.socket_path(env) == str(tmp_path / "herdr-core/default/default.sock")
    assert herdr_core.socket_path(dict(env, HC_TERMINAL_SOCKET="/in.sock")) == "/in.sock"
    assert herdr_core.socket_path(dict(env, HC_SESSION="work")) == \
        str(tmp_path / "herdr-core/work/work.sock")
    assert not herdr_core.available(env)
    (tmp_path / "herdr-core/default").mkdir(parents=True)
    (tmp_path / "herdr-core/default/default.sock").touch()
    (tmp_path / "herdr-core/stale").mkdir()
    assert herdr_core.available(env) and herdr_core.sessions(env) == ["default"]


def test_automatic_prefers_the_herdr_app(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge.settings, "BACKEND", None)
    env = {"XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "c"),
           "XDG_RUNTIME_DIR": str(tmp_path)}
    assert bridge.backend(env, "darwin", cmux_app=True) == "cmux-app"
    assert bridge.backend(dict(env, HC_TERMINAL_SOCKET="/x.sock"), "darwin",
                          cmux_app=True) == "herdr-app", "the bridge runs inside it"
    (tmp_path / "state/herdr-core/default").mkdir(parents=True)
    (tmp_path / "state/herdr-core/default/default.sock").touch()
    assert bridge.backend(env, "darwin", cmux_app=True) == "herdr-app"
    assert bridge.backend(env, "linux") == "herdr-app"
    assert bridge.backend(dict(env, CMUX_TUI_SOCKET="/t"), "linux") == "cmux-tui"


def test_hook_and_plugin_terminal_id():
    assert agent_hook.terminal({"HC_TERMINAL_ID": "t3"}) == "t3"
    assert agent_hook.terminal({"HC_TERMINAL_ID": "t3", "HERDR_ENV": "1",
                                "HERDR_PANE_ID": "w1:p2"}) == "t3"


# -- a fake herdr-core socket: JSON-RPC lines, hello first, events.subscribe streams --

class FakeCore:
    def __init__(self, path, terms):
        self.path, self.terms, self.streams, self.methods = path, terms, [], []
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen(8)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        f = conn.makefile("rwb")
        for line in f:
            req = json.loads(line)
            self.methods.append(req["method"])
            if req["method"] == "events.subscribe":
                result = {"channel": None, "seq": 1, "terminals": self.terms}
            elif req["method"] == "terminal.list":
                result = {"hidden_finished": 0, "terminals": self.terms}
            elif req["method"] == "hello":
                result = {"generation": 1, "framed": False}
            else:
                f.write((json.dumps({"jsonrpc": "2.0", "id": req["id"], "error": {
                    "code": -32601, "message": "method_not_found"}}) + "\n").encode())
                f.flush()
                continue
            f.write((json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result})
                     + "\n").encode())
            f.flush()
            if req["method"] == "events.subscribe":
                self.streams.append(f)
                return

    def emit(self, method, params):
        f = self.streams[-1]
        f.write((json.dumps({"jsonrpc": "2.0", "method": method, "params": params})
                 + "\n").encode())
        f.flush()


def _wait(cond):
    for _ in range(200):
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_client_says_hello_and_lists(tmp_path):
    core = FakeCore(str(tmp_path / "c.sock"), [term("t1", state="working")])
    c = herdr_core.Client(core.path)
    assert c.ping()
    assert c.call("terminal.list")["terminals"][0]["address"] == "t1"
    assert core.methods == ["hello", "terminal.list"], "hello once, then the kept connection"
    with pytest.raises(herdr_core.ProtocolError, match="method_not_found"):
        c.call("nope")


def test_event_stream_wakes_on_events_and_heartbeats(tmp_path):
    core = FakeCore(str(tmp_path / "e.sock"), [])
    got, stop = [], threading.Event()
    threading.Thread(target=herdr_core.event_stream, args=(core.path, got.append, stop),
                     daemon=True).start()
    assert _wait(lambda: core.streams)
    core.emit("event", {"seq": 2, "kind": "status", "terminal": "t1"})
    core.emit("heartbeat", {"seq": 2})
    assert _wait(lambda: len(got) >= 3)
    stop.set()
    assert got[:3] == ["connected", "event", "heartbeat"]


def test_end_to_end_with_the_fake_core(tmp_path):
    core = FakeCore(str(tmp_path / "x.sock"), [term("t1", state="working", app="claude")])
    b = herdr_core.HerdrAppBridge(client=herdr_core.Client(core.path), server=NoServer())
    w = {s["id"]: s for s in b.snapshot()["w"]}
    assert w["t1"]["s"] == tabs.RUN and w["t1"]["a"] == "claude"
    assert os.path.exists(core.path)


# -- OpenCode's shared server: every session the plugin reports says the same terminal --

def _report(tmp_path, sessions, now):
    d = tmp_path / "reports"
    d.mkdir(exist_ok=True)
    (d / "server.json").write_text(json.dumps({"v": 1, "updated": now, "sessions": sessions}))


def _ses(sid, state="busy", parent=None, terminal="t1", now=0.0, prompt=""):
    s = {"id": sid, "parent": parent, "state": state, "started": now, "finished": 0,
         "updated": now, "terminal": terminal}
    if prompt:
        s["activity"] = {"prompt": prompt, "tool": "", "reply": "", "at": now}
    return s


def _rec(t, *sids):
    t["records"] = {s: {"app": "opencode", "state": "working"} for s in sids}
    return t


def test_reports_are_placed_by_herdr_records_not_the_plugin_terminal(tmp_path):
    now = time.time()
    # Both sessions claim t1 (the shared server started there); herdr knows ses_b is in t5.
    _report(tmp_path, [_ses("ses_a", now=now, prompt="fix the build"),
                       _ses("ses_b", now=now, prompt="write the notes"),
                       _ses("ses_c", parent="ses_b", now=now)], now)
    w = screens(hb([_rec(term("t1", state="working"), "ses_a"),
                    _rec(term("t5", "sp5", "notes / 1", state="working"), "ses_b")]))
    assert w["t1"]["u"] == "fix the build"
    assert w["t5"]["u"] == "write the notes", "not on t1, where the plugin said"
    assert w["t5"]["p"] == "2 active sessions", "its subagent counts with it"


def test_a_session_herdr_has_not_seen_is_not_guessed(tmp_path):
    now = time.time()
    _report(tmp_path, [_ses("ses_x", now=now, prompt="mystery")], now)
    w = screens(hb([_rec(term("t1", state="idle"), "ses_a")]))
    assert w["t1"]["u"] == "", "no folder or plugin-terminal guesses"


def test_opencode_requests_go_to_the_terminal_herdr_saw(tmp_path):
    class P:
        def __init__(self, session, agent="opencode", terminal="t1"):
            self.created, self.answered = 1.0, False
            self.req = {"kind": "p", "agent": agent, "terminal": terminal, "session": session,
                        "tool": "bash", "text": "rm -rf build"}

        def left(self, now):
            return 60

    b = hb([_rec(term("t1", state="working"), "ses_a"),
            _rec(term("t5", "sp5", "notes / 1", state="blocked"), "ses_b")],
           NoServer({"r1": P("ses_b"), "r2": P("ses_zzz"), "r3": P("cl", "claude", "t1")}))
    w = screens(b)
    assert [d["r"] for d in w["t5"]["d"]] == ["r1"], "OpenCode: by herdr's records"
    assert [d["r"] for d in w["t1"]["d"]] == ["r3"], "Claude: its hook's terminal is right"
    assert [d["r"] for d in w["?"]["d"]] == ["r2"], "unknown session: Other, never a guess"
