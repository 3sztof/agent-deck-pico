"""Exercise the stream subscription boundary as well as the tab event handler."""

import json
import threading
import time

import pytest

import bridge


@pytest.mark.parametrize("category,name", [
    ("notification", "notification.read"),
    ("surface", "surface.focused"),
])
def test_stream_delivers_completion_acknowledgements(monkeypatch, category, name):
    stop = threading.Event()
    b = bridge.Bridge(None, context=False)
    tab = b.tabs.tab("SURF", "WS")
    tab.finished_at = time.time() - 1

    class Socket:
        def connect(self, path):
            pass

        def sendall(self, data):
            self.request = json.loads(data)

        def makefile(self, mode):
            # A server sends only events from categories the client requested.
            if category in self.request["params"]["categories"]:
                yield json.dumps({"type": "event", "seq": 1, "category": category,
                                  "name": name, "surface_id": "SURF",
                                  "workspace_id": "WS", "payload": {}}).encode() + b"\n"
            stop.set()

    monkeypatch.setattr(bridge, "CAPABILITY", "")
    monkeypatch.setattr(bridge, "password", lambda: "")  # never the real Keychain in tests
    monkeypatch.setattr(bridge.socket, "socket", lambda *a: Socket())
    monkeypatch.setattr(bridge.time, "sleep", lambda seconds: None)
    bridge.event_stream("unused", b.enqueue_event, stop)
    assert not tab.seen(), "the reader thread must not mutate tab state"
    b.drain_events()

    assert tab.seen(), "the subscription must deliver the acknowledgement to Tabs"
    assert b.wake.is_set(), "the acknowledgement must trigger a new device snapshot"


class ReplyCmux:
    def __init__(self, result=None):
        self.calls = []
        self.result = {"delivered": True} if result is None else result

    def call(self, method, params):
        self.calls.append((method, params))
        return self.result


def question_bridge(labels, multi=False):
    b = bridge.Bridge(ReplyCmux())
    b.pending["R"] = ("q", [{"options": [{"label": s} for s in labels], "multi_select": multi}])
    return b


@pytest.mark.parametrize("labels", [
    ["café", "cafe"],
    ["x" * 40 + " first", "x" * 40 + " second"],
])
def test_question_indices_preserve_original_answers(labels):
    b = question_bridge(labels)
    assert b.reply({"rid": "R", "k": "q", "oi": [[0]]})[0]
    assert b.cmux.calls[-1][1]["selections"] == [labels[0]]


@pytest.mark.parametrize("indices", [[[-1]], [[2]], [[True]], [["0"]], [[0, 0]], [[]]])
def test_bad_question_indices_do_not_reach_cmux(indices):
    b = question_bridge(["one", "two"])
    assert not b.reply({"rid": "R", "k": "q", "oi": indices})[0]
    assert b.cmux.calls == []


def test_legacy_label_answers_are_rejected():
    b = question_bridge(["café", "cafe"])
    assert not b.reply({"rid": "R", "k": "q", "o": [["cafe"]]})[0]
    assert not b.cmux.calls


def test_multi_select_indices():
    b = question_bridge(["café", "cafe"], multi=True)
    assert b.reply({"rid": "R", "k": "q", "oi": [[0, 1]]})[0]
    assert b.cmux.calls[-1][1]["selections"] == ["café, cafe"]


@pytest.mark.parametrize("result", [{"delivered": False}, {}, {"delivered": "true"}])
def test_reply_requires_explicit_delivery_confirmation(result):
    b = bridge.Bridge(ReplyCmux(result))
    b.pending["R"] = ("p", None)
    ok, why = b.reply({"rid": "R", "k": "p", "a": "once"})
    assert not ok and why


def test_confirmed_reply_cannot_be_submitted_twice():
    b = bridge.Bridge(ReplyCmux())
    b.pending["R"] = ("p", None)
    assert b.reply({"rid": "R", "k": "p", "a": "deny"})[0]
    assert not b.reply({"rid": "R", "k": "p", "a": "deny"})[0]
    assert len(b.cmux.calls) == 1


def test_event_reader_only_enqueues():
    b = bridge.Bridge(None)
    event = {"name": "surface.focused", "surface_id": "S", "workspace_id": "W"}
    t = threading.Thread(target=b.enqueue_event, args=(event,))
    t.start()
    t.join()
    assert b.tabs.tabs == {}
    b.drain_events()
    assert b.tabs.tabs["S"].seen_t > 0


def test_open_only_targets_tabs_on_the_deck(monkeypatch):
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: None)
    b = bridge.Bridge(ReplyCmux({"window_id": "WIN"}))
    b.shown = {"SURF": "WS", "WS2": "WS2"}
    assert b.focus({"id": "OTHER"}) == (False, "not on deck")
    assert b.focus({"id": ["SURF"]}) == (False, "not on deck")
    assert b.cmux.calls == []
    assert b.focus({"id": "SURF"})[0]
    assert [m for m, _ in b.cmux.calls] == ["workspace.select", "surface.focus",
                                           "surface.trigger_flash", "window.focus"]
    b.cmux.calls.clear()
    assert b.focus({"id": "WS2"})[0]  # workspace-level screen: no tab to focus
    assert [m for m, _ in b.cmux.calls] == ["workspace.select", "window.focus"]


def test_open_reports_cmux_errors():
    class Failing:
        def call(self, method, params):
            raise RuntimeError("workspace.select: not found")

    b = bridge.Bridge(Failing())
    b.shown = {"SURF": "WS"}
    ok, why = b.focus({"id": "SURF"})
    assert not ok and "not found" in why


class AuthSocket:
    """A fake cmux socket in password mode: the first line must be `auth <password>`."""

    def __init__(self, password="pw", reply_ok=True):  # pragma: allowlist secret
        self.password, self.reply_ok = password, reply_ok
        self.lines, self.out = [], []

    def connect(self, path):
        pass

    def settimeout(self, t):
        pass

    def sendall(self, data):
        self.write(data)

    def close(self):
        pass

    def makefile(self, mode):
        return self

    def write(self, data):
        for line in data.decode().splitlines():
            self.lines.append(line)
            if line.startswith("auth "):
                ok = line == "auth " + self.password
                self.out.append(b"OK: Authenticated\n" if ok else b"ERROR: Invalid password\n")
            elif self.lines[0] == "auth " + self.password:
                self.out.append(b'{"id":"1","ok":true,"result":{"pong":true}}\n')
            else:
                self.out.append(b'{"id":"1","ok":false,"error":{"code":"auth_required"}}\n')

    def flush(self):
        pass

    def readline(self):
        return self.out.pop(0) if self.out else b""


def test_call_authenticates_first_and_never_logs_the_password(monkeypatch, capsys):
    sock = AuthSocket()
    monkeypatch.setattr(bridge.socket, "socket", lambda *a: sock)
    monkeypatch.setattr(bridge, "password", lambda: "pw")
    c = bridge.Cmux("unused")
    assert c.call("system.ping") == {"pong": True}
    assert sock.lines[0] == "auth pw" and '"system.ping"' in sock.lines[1]
    assert "pw" not in capsys.readouterr().err


def test_wrong_password_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(bridge.socket, "socket", lambda *a: AuthSocket())
    monkeypatch.setattr(bridge, "password", lambda: "wrong")
    with pytest.raises(bridge.AuthError) as e:
        bridge.Cmux("unused").call("system.ping")
    assert "wrong" not in str(e.value) and "Invalid password" in str(e.value)


def test_no_password_sends_no_auth_line(monkeypatch):
    sock = AuthSocket()
    monkeypatch.setattr(bridge.socket, "socket", lambda *a: sock)
    monkeypatch.setattr(bridge, "password", lambda: "")
    with pytest.raises(bridge.AuthError):
        bridge.Cmux("unused").call("system.ping")
    assert not any(line.startswith("auth") for line in sock.lines)


def test_password_sources(monkeypatch, tmp_path):
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD", raising=False)
    monkeypatch.delenv("CMUX_SOCKET_PASSWORD_FILE", raising=False)
    monkeypatch.setattr(bridge, "keychain_password", lambda: "from-keychain")
    assert bridge.password() == "from-keychain"
    f = tmp_path / "pw"
    f.write_text("from-file\n")
    monkeypatch.setenv("CMUX_SOCKET_PASSWORD_FILE", str(f))
    assert bridge.password() == "from-file"
    monkeypatch.setenv("CMUX_SOCKET_PASSWORD", "from-env")
    assert bridge.password() == "from-env"


def test_snapshot_failures_are_logged_once_and_recover(monkeypatch, capsys):
    b = bridge.Bridge(None)
    calls = iter([bridge.AuthError("cmux socket password: ERROR: Invalid password")] * 2
                 + [{"t": "s", "w": []}])

    def snap():
        v = next(calls)
        if isinstance(v, Exception):
            raise v
        return v

    monkeypatch.setattr(b, "snapshot", snap)
    state = {}
    assert bridge.snapshot_or_none(b, state) is None
    assert bridge.snapshot_or_none(b, state) is None
    assert bridge.snapshot_or_none(b, state) == {"t": "s", "w": []}
    err = capsys.readouterr().err
    assert err.count("Invalid password") == 1 and "connected again" in err


class FakeSerial:
    def __init__(self, incoming=()):
        self.incoming = list(incoming)
        self.written = []

    def write(self, data):
        self.written.append(data)

    def close(self):
        pass


def test_service_serves_one_board_session_and_publishes_state(monkeypatch):
    snap = {"t": "s", "w": [{"id": "A", "s": "run", "d": []}]}
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: snap)
    seen = []
    svc = bridge.Service(b, on_state=seen.append)
    ser = FakeSerial()
    inbox = bridge.queue.Queue()
    inbox.put(("msg", {"t": "hi"}))
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    assert any(b"\"t\":\"s\"" in w for w in ser.written)
    assert seen[-1]["snapshot"] == snap and seen[-1]["cmux"] == "ok"


def test_service_asks_a_silent_deck_who_it_is(monkeypatch):
    # The deck only says hi by itself after losing the host for HOST_TIMEOUT_S: an app
    # restart within that never learned the board's version (setup guide stuck on
    # "waiting for the deck to answer", 2026-11-30).
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: {"t": "s", "w": []})
    monkeypatch.setattr(bridge, "HEY_S", 3600)
    svc = bridge.Service(b)
    ser = FakeSerial()
    inbox = bridge.queue.Queue()
    inbox.put(("msg", {"t": "hi", "v": "abc"}))
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    assert ser.written[0] == b'{"t":"hey"}\n', "ask first thing"
    assert svc.state()["hello"] == {"t": "hi", "v": "abc"}
    n = ser.written.count(b'{"t":"hey"}\n')
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    assert ser.written.count(b'{"t":"hey"}\n') == n, "no more asking once it said hi"


LOCK_SNAP = {"t": "s", "w": [
    {"id": "A", "n": "secret-task", "wn": "acme-api", "s": "run", "u": "fix the login",
     "d": [{"r": "R1", "k": "p", "h": "rm -rf build", "x": "rm -rf build"}]},
    {"id": "B", "n": "notes", "s": "run", "m": "all done", "d": []},
    {"id": "C", "n": "docs", "s": "done", "d": []},
    {"id": "E", "n": "seen", "s": "done", "sn": 1, "d": []},
    {"id": "D", "n": "ci", "s": "ask", "d": []}]}


def test_locked_snapshot_has_counts_and_no_content():
    out = bridge.locked_snapshot(LOCK_SNAP)
    assert out == {"t": "s", "lk": 1, "n": [2, 2, 1, 0], "w": []}
    text = json.dumps(out)
    for leak in ("secret", "acme", "login", "rm -rf", "notes", "R1"):
        assert leak not in text


def _locked_service(monkeypatch, states):
    """A Service over a fake bridge whose lock state follows `states` per loop pass."""
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: LOCK_SNAP)
    calls = []
    monkeypatch.setattr(b, "reply", lambda v: calls.append(("r", v)) or (True, ""))
    monkeypatch.setattr(b, "focus", lambda v: calls.append(("go", v)) or (True, ""))
    it = iter(states)
    last = [states[-1]]

    def locked():
        last[0] = next(it, last[0])
        return last[0]

    monkeypatch.setattr(bridge.screenlock, "locked", locked)
    monkeypatch.setattr(bridge, "HEY_S", 3600)
    return bridge.Service(b), calls


def frames(ser):
    return [json.loads(w) for w in ser.written if w.startswith(b'{"t":"s"')]


def test_service_sends_counts_only_and_refuses_answers_while_locked(monkeypatch):
    svc, calls = _locked_service(monkeypatch, [True])
    ser, inbox = FakeSerial(), bridge.queue.Queue()
    inbox.put(("msg", {"t": "r", "rid": "R1", "k": "p", "a": "once"}))
    inbox.put(("msg", {"t": "go", "id": "A"}))
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    assert calls == [], "nothing reaches the agent while locked"
    sent = [json.loads(w) for w in ser.written]
    assert {"t": "ack", "rid": "R1", "ok": False, "m": "computer locked"} in sent
    assert any(m.get("t") == "gone" and m["ok"] is False for m in sent)
    assert frames(ser) and all(f.get("lk") == 1 and f["w"] == [] for f in frames(ser))
    assert svc.state()["snapshot"] == LOCK_SNAP, "the app's menu still sees the real state"


def test_service_unlock_sends_a_normal_snapshot_at_once(monkeypatch):
    svc, calls = _locked_service(monkeypatch, [True, True, False])
    ser, inbox = FakeSerial(), bridge.queue.Queue()
    for _ in range(3):
        inbox.put(("log", "tick"))
    inbox.put(("msg", {"t": "r", "rid": "R1", "k": "p", "a": "once"}))
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    fs = frames(ser)
    assert fs[0].get("lk") == 1 and "lk" not in fs[-1] and fs[-1]["w"]
    assert calls == [("r", {"t": "r", "rid": "R1", "k": "p", "a": "once"})]


def test_service_lock_sync_off_ignores_the_lock(monkeypatch):
    svc, calls = _locked_service(monkeypatch, [True])
    monkeypatch.setattr(bridge, "LOCK_SYNC", False)
    ser, inbox = FakeSerial(), bridge.queue.Queue()
    inbox.put(("err", "unplugged"))
    with pytest.raises(OSError):
        svc.serve(ser, inbox)
    assert all("lk" not in f for f in frames(ser))


def test_service_without_a_board_keeps_the_apps_view_current(monkeypatch):
    # The app works without a deck: the menu shows the agents (use-without-board).
    snaps = [{"t": "s", "w": [{"id": "A", "s": "run", "d": []}]},
             {"t": "s", "w": [{"id": "A", "s": "done", "d": []}]}]
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: snaps.pop(0) if len(snaps) > 1 else snaps[0])
    monkeypatch.setattr(bridge, "RESEND_S", 0.05)
    seen = []
    svc = bridge.Service(b, on_state=lambda s: seen.append(s.get("snapshot")))
    svc.watch(0.3)
    states = [s["w"][0]["s"] for s in seen if s]
    assert states[0] == "run" and states[-1] == "done"
    assert svc.state()["cmux"] == "ok"


def test_virtual_deck_gets_snapshots_and_answers_over_its_socket(monkeypatch, tmp_path):
    # add-virtual-deck: the app's window is a deck on a local socket, same protocol and
    # rules as USB; it counts as a deck for approvals while connected.
    import socket as socket_mod

    import deck_socket

    monkeypatch.setenv("AGENT_DECK_SOCKET", str(tmp_path / "rt" / "deck-approvals.sock"))
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: LOCK_SNAP)
    replies = []
    monkeypatch.setattr(b, "reply", lambda v: replies.append(v) or (True, ""))
    monkeypatch.setattr(bridge, "HEY_S", 3600)
    svc = bridge.Service(b)
    assert not svc.deck_ready()
    stop = bridge.threading.Event()
    assert svc.serve_virtual(stop)
    conn = None
    for _ in range(50):
        conn = deck_socket.connect()
        if conn:
            break
        bridge.time.sleep(0.02)
    assert conn, "the window can connect"
    f = conn.makefile("rwb")
    first = json.loads(f.readline())
    assert first == {"t": "hey"}
    snap = json.loads(f.readline())
    assert snap["t"] == "s" and snap["w"][0]["id"] == "A"
    for _ in range(50):
        if svc.deck_ready():
            break
        bridge.time.sleep(0.02)
    assert svc.deck_ready() and svc.state()["virtual"] == 1
    assert svc.state()["board"] == "waiting", "the window is not the board"
    f.write(b'{"t":"r","rid":"R1","k":"p","a":"once"}\n')
    f.flush()
    acks = []
    for _ in range(20):
        msg = json.loads(f.readline())
        if msg.get("t") == "ack":
            acks.append(msg)
            break
    assert acks == [{"t": "ack", "rid": "R1", "ok": True, "m": ""}]
    assert replies[0]["rid"] == "R1"
    conn.shutdown(socket_mod.SHUT_RDWR)
    conn.close()
    for _ in range(100):
        if not svc.deck_ready():
            break
        bridge.time.sleep(0.02)
    assert not svc.deck_ready(), "closing the window drops it"
    stop.set()


def test_virtual_deck_follows_the_lock_and_shares_requests_with_the_board(monkeypatch):
    # Both decks run serve(): a locked computer sends the virtual deck counts only and
    # refuses its answers, and a request answered on one deck is gone for the other.
    b = bridge.Bridge(None)
    monkeypatch.setattr(b, "snapshot", lambda: LOCK_SNAP)
    answered = set()

    def reply(v):
        if v["rid"] in answered:
            return False, "not pending"
        answered.add(v["rid"])
        return True, ""
    monkeypatch.setattr(b, "reply", reply)
    monkeypatch.setattr(bridge, "HEY_S", 3600)
    svc = bridge.Service(b)
    answer = {"t": "r", "rid": "R1", "k": "p", "a": "once"}

    def session(locked, virtual):
        monkeypatch.setattr(bridge.screenlock, "locked", lambda: locked)
        ser, inbox = FakeSerial(), bridge.queue.Queue()
        inbox.put(("msg", answer))
        inbox.put(("err", "gone"))
        with pytest.raises(OSError):
            svc.serve(ser, inbox, virtual=virtual)
        return [json.loads(w) for w in ser.written]

    sent = session(locked=True, virtual=True)
    assert {"t": "ack", "rid": "R1", "ok": False, "m": "computer locked"} in sent
    assert all(m.get("lk") == 1 for m in sent if m.get("t") == "s")
    assert not answered
    assert svc.state()["snapshot"] is None, "the virtual deck leaves the app's view alone"
    assert {"t": "ack", "rid": "R1", "ok": True, "m": ""} in session(False, virtual=False)
    assert {"t": "ack", "rid": "R1", "ok": False, "m": "not pending"} in session(False, True)


def test_service_pause_closes_the_port_and_resume_reopens(monkeypatch):
    b = bridge.Bridge(None)
    svc = bridge.Service(b)
    svc.pause()
    assert svc.paused.is_set() and svc.state()["board"] == "paused"
    svc.resume()
    assert not svc.paused.is_set()


def test_reporter_activity_fills_in_what_cmux_feed_lacks():
    b = bridge.Bridge(None)
    feed = {"SURF": {"a": "opencode", "at": "2026-11-28T10:00:00Z", "u": "old prompt",
                     "us": ["old prompt"], "m": None, "t": None}}
    rep = {"a": "opencode", "at": bridge.calendar.timegm((2026, 11, 28, 11, 0, 0)),
           "u": "new prompt", "us": ["new prompt"], "m": "", "t": "bash make test"}
    out = b._merge_activity(feed.get("SURF"), rep)
    assert out["u"] == "new prompt" and out["t"] == "bash make test"
    assert out["at"] == "2026-11-28T11:00:00Z"
    older = dict(rep, at=bridge.calendar.timegm((2026, 11, 28, 9, 0, 0)))
    assert b._merge_activity(feed["SURF"], older)["u"] == "old prompt", "the newer source wins"
    assert b._merge_activity(None, rep)["t"] == "bash make test"
    assert b._merge_activity(feed["SURF"], {}) is feed["SURF"]
