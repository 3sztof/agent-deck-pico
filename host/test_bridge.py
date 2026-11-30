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
