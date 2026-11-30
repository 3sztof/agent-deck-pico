"""herdr backend: snapshot mapping, pane-id moves, focus, the event stream, the hook's id.

Fixture shapes follow herdr 0.9.5 (protocol 22; docs/kb/herdr.md, 2026-11-29); ids and names
are made up.
"""

import json
import os
import socket
import threading
import time

import pytest

import agent_hook
import approvals
import bridge
import herdr
import tabs

T1, T2, T3, T4 = ("term_" + c * 14 for c in "abcd")


def pane(pid, tab, term, cwd="/tmp/widgets"):
    return {"pane_id": pid, "tab_id": tab, "workspace_id": pid.split(":")[0],
            "terminal_id": term, "cwd": cwd, "agent_status": "unknown"}


def agent(pid, term, status, name="claude", seq=None):
    a = {"pane_id": pid, "tab_id": pid.split(":")[0] + ":t1", "workspace_id": pid.split(":")[0],
         "terminal_id": term, "agent": name, "agent_status": status,
         "terminal_title_stripped": "widgets", "state_change_seq": 3}
    if seq is not None:
        a["completion_seq"] = seq
    return a


def session(agents=()):
    return {"type": "session_snapshot", "snapshot": {
        "version": "0.9.5", "protocol": 22,
        "workspaces": [
            {"workspace_id": "w1", "number": 1, "label": "widgets", "focused": True,
             "active_tab_id": "w1:t1", "agent_status": "idle"},
            {"workspace_id": "w3", "number": 2, "label": "notes", "focused": False,
             "active_tab_id": "w3:t1", "agent_status": "unknown"}],
        "tabs": [{"tab_id": "w1:t1", "workspace_id": "w1", "number": 1, "label": "1"},
                 {"tab_id": "w1:t2", "workspace_id": "w1", "number": 2, "label": "review"},
                 {"tab_id": "w3:t1", "workspace_id": "w3", "number": 1, "label": "1"}],
        "panes": [pane("w1:p1", "w1:t1", T1), pane("w1:p4", "w1:t1", T4),
                  pane("w1:p3", "w1:t2", T2), pane("w3:p1", "w3:t1", T3, "/tmp/notes")],
        "layouts": [], "agents": list(agents),
        "focused_workspace_id": "w1", "focused_tab_id": "w1:t1", "focused_pane_id": "w1:p1"}}


class FakeClient:
    path = "/nonexistent"

    def __init__(self, snap, panes=None):
        self.snap, self.panes, self.calls = snap, panes or {}, []

    def call(self, method, params=None, mutation=False):
        self.calls.append((method, params, mutation))
        if method == "session.snapshot":
            return self.snap
        if method == "pane.get":
            if params["pane_id"] not in self.panes:
                raise herdr.ProtocolError(method, "pane_not_found", "not found")
            return {"type": "pane_info", "pane": self.panes[params["pane_id"]]}
        return {"type": "ok"}


class NoServer:
    def __init__(self, pending=None, activity=None):
        self.pending, self.activity = pending or {}, activity or {}

    def snapshot(self):
        return dict(self.pending), dict(self.activity)

    def get(self, rid):
        return self.pending.get(rid)


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(herdr.settings, "SHOW_MODEL", False)
    monkeypatch.setattr(herdr.cmux_tui.session_reports, "DIRECTORY", str(tmp_path / "reports"))


def hb(snap, server=None, panes=None):
    return herdr.HerdrBridge(client=FakeClient(snap, panes), server=server or NoServer())


def screens(b):
    return {w["id"]: w for w in b.snapshot()["w"]}


def test_agent_states_map_to_deck_states():
    w = screens(hb(session([agent("w1:p1", T1, "working"),
                            agent("w1:p3", T2, "blocked", "opencode")])))
    assert (w[T1]["s"], w[T1]["a"], w[T1]["wn"]) == (tabs.RUN, "claude", "widgets")
    assert (w[T2]["s"], w[T2]["p"], w[T2]["n"]) == (tabs.ASK, "needs you", "review")
    assert T4 not in w, "a plain shell next to an agent pane stays off the deck"
    assert w["w3"]["s"] == tabs.IDLE and w["w3"]["n"] == "notes"


def test_done_is_your_turn_until_seen():
    b = hb(session([agent("w1:p1", T1, "done", seq=7)]))
    w = screens(b)[T1]
    assert (w["s"], w["sn"], w["a"]) == (tabs.DONE, 0, "claude")
    fid = w["fid"]
    assert screens(b)[T1]["fid"] == fid, "same completion, same id"
    b.client.snap = session([agent("w1:p1", T1, "idle", seq=7)])  # focused in herdr
    assert screens(b)[T1]["sn"] == 1


def test_idle_since_before_the_bridge_is_idle():
    w = screens(hb(session([agent("w1:p1", T1, "idle", seq=4)])))
    assert w[T1]["s"] == tabs.IDLE


def test_new_completion_after_a_run():
    b = hb(session([agent("w1:p1", T1, "working", seq=4)]))
    assert screens(b)[T1]["s"] == tabs.RUN
    b.client.snap = session([agent("w1:p1", T1, "done", seq=5)])
    w = screens(b)[T1]
    assert w["s"] == tabs.DONE and 0 <= w["fin"] <= 1


def test_focus_by_terminal_follows_moves():
    b = hb(session([agent("w1:p3", T2, "working", "opencode")]))
    assert "go" not in b.snapshot(), "herdr can open: the deck keeps the button"
    assert b.focus({"id": T2}) == (True, "")
    assert b.focus({"id": "w3"}) == (True, "")
    assert b.focus({"id": "w1:p9"}) == (False, "not on deck")
    muts = [(m, p) for m, p, mut in b.client.calls if mut]
    assert muts == [("pane.focus", {"pane_id": "w1:p3"}),
                    ("workspace.focus", {"workspace_id": "w3"})]


def server_with(req, terminal):
    srv = NoServer()
    p = approvals.Pending(dict({"agent": "claude", "terminal": terminal, "session": "s-1",
                                "tool": "Bash", "text": "$ rm build.log", "timeout": 120,
                                "kind": "p"}, **req), conn=None, now=time.time())
    srv.pending[p.rid] = p
    return srv, p


def test_decision_lands_on_its_pane_and_only_safe_modes():
    srv, p = server_with({}, "w1:p1")
    b = hb(session([agent("w1:p1", T1, "blocked")]), srv)
    d = screens(b)[T1]["d"][0]
    assert (d["r"], d["h"], d["x"]) == (p.rid, "Bash", "$ rm build.log")
    assert b.reply({"rid": p.rid, "k": "p", "a": "always"}) == (False, "mode")
    sent = []
    p.deliver = lambda answer: sent.append(answer) or True
    assert b.reply({"rid": p.rid, "k": "p", "a": "once"}) == (True, "")
    assert sent == [{"a": "once"}]


def test_hook_pane_id_from_before_a_move():
    # the hook's $HERDR_PANE_ID is the id at spawn; herdr still resolves it after a move
    srv, p = server_with({}, "w2:p1")
    srv.activity["w2:p1"] = {"a": "opencode", "at": time.time(), "u": "tidy the notes", "us": []}
    b = hb(session([agent("w1:p3", T2, "working", "opencode")]), srv,
           panes={"w2:p1": pane("w1:p3", "w1:t2", T2)})
    w = screens(b)
    assert [d["r"] for d in w[T2]["d"]] == [p.rid] and w[T2]["u"] == "tidy the notes"
    assert "?" not in w
    gets = [c for c in b.client.calls if c[0] == "pane.get"]
    screens(b)
    assert [c for c in b.client.calls if c[0] == "pane.get"] == gets, "resolved once"


def test_unknown_pane_goes_to_other_and_is_not_retried_at_once():
    srv, _ = server_with({}, "w9:p9")
    b = hb(session([agent("w1:p1", T1, "idle")]), srv)
    assert screens(b)["?"]["d"]
    screens(b)
    assert len([c for c in b.client.calls if c[0] == "pane.get"]) == 1


def test_opencode_report_binds_by_pane(tmp_path):
    d = tmp_path / "reports"
    d.mkdir()
    now = time.time()
    (d / "1.json").write_text(json.dumps({"v": 1, "updated": now, "sessions": [
        {"id": "ses_root", "parent": None, "state": "busy", "started": now - 5, "finished": 0,
         "updated": now, "terminal": "w1:p3",
         "activity": {"prompt": "tidy the notes", "tool": "bash ls", "reply": "", "at": now}}]}))
    w = screens(hb(session([agent("w1:p3", T2, "idle", "opencode")])))
    assert w[T2]["s"] == tabs.RUN and (w[T2]["u"], w[T2]["t"]) == ("tidy the notes", "bash ls")


def test_backend_selection(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge.settings, "BACKEND", None)
    cfg = tmp_path / "cfg"
    env = {"XDG_RUNTIME_DIR": str(tmp_path), "XDG_CONFIG_HOME": str(cfg),
           "XDG_STATE_HOME": str(tmp_path / "state")}
    assert bridge.backend(dict(env, HERDR_ENV="1"), "darwin") == "herdr"
    assert bridge.backend(dict(env, HERDR_ENV="1", CMUX_TUI_SOCKET="/x"), "linux") == "cmux-tui"
    (tmp_path / "cmux-tui-{}".format(os.getuid())).mkdir()
    assert bridge.backend(env, "linux") == "cmux-tui"
    (cfg / "herdr").mkdir(parents=True)
    (cfg / "herdr" / "herdr.sock").touch()
    assert bridge.backend(env, "linux") == "herdr", "herdr wins outside any multiplexer"
    assert bridge.backend(env, "darwin", cmux_app=True) == "cmux-app"
    assert bridge.backend(env, "darwin", cmux_app=False) == "herdr", "herdr-only Mac"
    monkeypatch.setattr(bridge.settings, "BACKEND", "cmux-tui")
    assert bridge.backend(env, "linux") == "cmux-tui"


def test_socket_path(monkeypatch):
    monkeypatch.setattr(herdr.settings, "SOCKET", None)
    monkeypatch.setattr(herdr.settings, "SESSION", None)
    env = {"XDG_CONFIG_HOME": "/cfg"}
    assert herdr.socket_path(env) == "/cfg/herdr/herdr.sock"
    assert herdr.socket_path(dict(env, HERDR_SESSION="lab")) == "/cfg/herdr/sessions/lab/herdr.sock"
    assert herdr.socket_path(dict(env, HERDR_SOCKET_PATH="/s/h.sock")) == "/s/h.sock"
    monkeypatch.setattr(herdr.settings, "SESSION", "lab")
    assert herdr.socket_path(dict(env, HERDR_SOCKET_PATH="/s/h.sock")).endswith("lab/herdr.sock")


def test_hook_terminal_id():
    assert agent_hook.terminal({"HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p2"}) == "w1:p2"
    assert agent_hook.terminal({"HERDR_PANE_ID": "w1:p2"}) == ""
    assert agent_hook.terminal({"CMUX_TUI_TERMINAL_ID": T1, "HERDR_ENV": "1",
                                "HERDR_PANE_ID": "w1:p2"}) == T1


# -- a fake herdr socket: one request per connection, events.subscribe streams --

class FakeHerdr:
    def __init__(self, path, snap):
        self.path, self.snap, self.subs, self.streams = path, snap, [], []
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
            f = conn.makefile("rwb")
            req = json.loads(f.readline())
            if req["method"] == "events.subscribe":
                self.subs.append(req["params"]["subscriptions"])
                f.write(b'{"id":"events","result":{"type":"subscription_started"}}\n')
                f.flush()
                self.streams.append((conn, f))
                continue
            f.write((json.dumps({"id": req["id"], "result": self.snap}) + "\n").encode())
            f.flush()
            conn.close()

    def emit(self, event, data):
        conn, f = self.streams[-1]
        f.write((json.dumps({"event": event, "data": data}) + "\n").encode())
        f.flush()


def test_event_stream_subscribes_per_pane_and_resubscribes(tmp_path):
    fake = FakeHerdr(str(tmp_path / "h.sock"), session([agent("w1:p1", T1, "idle")]))
    got, stop = [], threading.Event()
    t = threading.Thread(target=herdr.event_stream,
                         args=(herdr.Client(fake.path), lambda n, d: got.append(n), stop),
                         daemon=True)
    t.start()
    for _ in range(100):
        if fake.streams:
            break
        time.sleep(0.02)
    per_pane = sorted(s["pane_id"] for s in fake.subs[0] if "pane_id" in s)
    assert per_pane == ["w1:p1", "w1:p3", "w1:p4", "w3:p1"]
    fake.emit("pane.agent_status_changed", {"pane_id": "w1:p1", "agent_status": "working"})
    fake.emit("pane_created", {"type": "pane_created", "pane": {}})
    for _ in range(100):
        if len(fake.subs) > 1:
            break
        time.sleep(0.02)
    stop.set()
    assert got[:3] == ["connected", "pane.agent_status_changed", "pane_created"]
    assert len(fake.subs) == 2, "a new pane renews the subscription"


def test_sessions_lists_live_sockets(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path)}
    assert herdr.sessions(env) == []
    base = tmp_path / "herdr"
    (base / "sessions" / "work").mkdir(parents=True)
    (base / "sessions" / "work" / "herdr.sock").touch()
    (base / "sessions" / "stale").mkdir()
    (base / "herdr.sock").touch()
    assert herdr.sessions(env) == ["default", "work"]
