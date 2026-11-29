"""The bridge's local socket for agent hooks (cmux-tui backend). Standard library only: the
Claude hook (host/agent_hook.py) imports it with the system python3.

cmux-tui records approval requests but never answers them, so agents that can block on a
hook ask the bridge directly:

    hook -> {"v": 1, "t": "ask", "agent", "terminal", "session", "kind": "p"|"q"|"x",
             "tool", "text", "questions", "timeout"}
    bridge -> {"t": "answer", "a": "once"|"deny"|"manual"} or {"t": "answer", "labels": [...]}
             or {"t": "pass"} (no deck: ask in the terminal)
    hook -> {"t": "done", "ok": true|false}   after it handed the answer to its agent

    hook -> {"v": 1, "t": "activity", "agent", "terminal", "session", "prompt"|"tool"|"reply"}

One request per connection. A hook that disconnects (its agent answered in the terminal,
or it timed out) withdraws its request. The socket lives in a directory only this user can
open ($XDG_RUNTIME_DIR/agent-deck, else <tmp>/agent-deck-<uid>).
"""

import json
import os
import select
import socket
import stat
import tempfile
import threading
import time
import uuid

MAX_LINE = 256 * 1024
DEFAULT_TIMEOUT_S = 120
MAX_TIMEOUT_S = 600
DELIVERY_TIMEOUT_S = 5
KINDS = ("p", "q", "x")


def socket_path(env=None):
    env = os.environ if env is None else env
    if env.get("AGENT_DECK_SOCKET"):
        return env["AGENT_DECK_SOCKET"]
    base = env.get("XDG_RUNTIME_DIR")
    if base:
        return os.path.join(base, "agent-deck", "deck.sock")
    return os.path.join(tempfile.gettempdir(), "agent-deck-{}".format(os.getuid()), "deck.sock")


def _private_dir(path):
    """Create the socket's directory 0700, or refuse one that another user could reach."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise PermissionError("{} is not a directory owned by this user".format(path))
    if st.st_mode & 0o077:
        os.chmod(path, 0o700)


class Pending:
    """One agent request waiting for the deck."""

    def __init__(self, req, conn, now):
        self.rid = "ad" + uuid.uuid4().hex[:14]
        self.req = req
        self.conn = conn
        self.created = now
        self.timeout = req["timeout"]
        self.lock = threading.Lock()
        self.answered = False
        self.closed = threading.Event()

    def left(self, now=None):
        return int(self.timeout - ((now or time.time()) - self.created))

    def deliver(self, answer):
        """Send the answer and wait for the hook's done. True / False (hook says it failed)
        / None (no confirmation: the hook may or may not have applied it)."""
        with self.lock:
            if self.answered or self.closed.is_set():
                return False
            self.answered = True
        try:
            self.conn.settimeout(DELIVERY_TIMEOUT_S)
            self.conn.sendall((json.dumps(dict(answer, t="answer")) + "\n").encode())
            line = _readline(self.conn)
        except OSError:
            return None
        finally:
            self.closed.set()
        try:
            msg = json.loads(line) if line else {}
        except ValueError:
            return None
        if msg.get("t") != "done":
            return None
        return msg.get("ok") is True


def _readline(conn):
    buf = b""
    while b"\n" not in buf and len(buf) < MAX_LINE:
        chunk = conn.recv(65536)
        if not chunk:
            break
        buf += chunk
    return buf.split(b"\n", 1)[0] if buf else b""


def _text(value, limit):
    return value[:limit] if isinstance(value, str) else ""


def parse(line):
    """Validate one hook message; None if malformed."""
    try:
        msg = json.loads(line)
    except ValueError:
        return None
    if not isinstance(msg, dict) or msg.get("v") != 1:
        return None
    out = {"t": msg.get("t"), "agent": _text(msg.get("agent"), 40),
           "terminal": _text(msg.get("terminal"), 80), "session": _text(msg.get("session"), 200)}
    if out["t"] == "activity":
        for key in ("prompt", "tool", "reply"):
            if isinstance(msg.get(key), str):
                out[key] = msg[key][:2000]
        return out
    if out["t"] != "ask" or msg.get("kind") not in KINDS:
        return None
    out["kind"] = msg["kind"]
    out["tool"] = _text(msg.get("tool"), 200)
    out["text"] = _text(msg.get("text"), 8000)
    t = msg.get("timeout", DEFAULT_TIMEOUT_S)
    out["timeout"] = min(MAX_TIMEOUT_S, t) if type(t) in (int, float) and t > 0 \
        else DEFAULT_TIMEOUT_S
    if out["kind"] == "q":
        qs = msg.get("questions")
        if not isinstance(qs, list) or not 1 <= len(qs) <= 4:
            return None
        clean = []
        for q in qs:
            if not isinstance(q, dict) or not isinstance(q.get("options"), list):
                return None
            opts = [{"label": o["label"][:200]} for o in q["options"]
                    if isinstance(o, dict) and isinstance(o.get("label"), str) and o["label"]]
            if not opts or len(opts) != len(q["options"]):
                return None
            clean.append({"prompt": _text(q.get("prompt"), 1000),
                          "header": _text(q.get("header"), 100),
                          "multi_select": q.get("multi_select") is True, "options": opts})
        out["questions"] = clean
    return out


class Server:
    """Accepts hook connections on a background thread. Pending requests and per-terminal
    activity are read by the bridge's main thread (copies, under the lock)."""

    def __init__(self, path=None, on_change=None, ready=lambda: True):
        self.path = path or socket_path()
        self.on_change = on_change or (lambda: None)
        self.ready = ready  # False: no deck to ask, hooks get "pass" at once
        self.lock = threading.Lock()
        self.pending = {}  # rid -> Pending
        self.activity = {}  # terminal -> {a, at, u, us, t, m}
        self.sock = None

    def start(self, stop):
        _private_dir(os.path.dirname(self.path))
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        s = socket.socket(socket.AF_UNIX)
        s.bind(self.path)
        os.chmod(self.path, 0o600)
        s.listen(16)
        s.settimeout(0.5)
        self.sock = s
        threading.Thread(target=self._accept, args=(stop,), name="approvals", daemon=True).start()
        return self

    def _accept(self, stop):
        while not stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()
        try:
            self.sock.close()
            os.unlink(self.path)
        except OSError:
            pass

    def handle(self, conn, now=time.time):
        try:
            conn.settimeout(5)
            msg = parse(_readline(conn))
            if msg is None:
                return
            if msg["t"] == "activity":
                self.record_activity(msg, now())
                return
            if not self.ready():
                conn.sendall(b'{"t": "pass"}\n')
                return
            p = Pending(msg, conn, now())
            with self.lock:
                self.pending[p.rid] = p
            self.on_change()
            self._wait(p, now)
        except OSError:
            pass
        finally:
            with self.lock:
                for rid, p in list(self.pending.items()):
                    if p.conn is conn:
                        del self.pending[rid]
                        p.closed.set()
            self.on_change()
            try:
                conn.close()
            except OSError:
                pass

    @staticmethod
    def _wait(p, now):
        """Until answered, withdrawn (hook hung up) or past its timeout."""
        while not p.closed.wait(0.25):
            with p.lock:
                if p.answered:
                    continue
                if p.left(now()) <= 0:
                    try:
                        p.conn.sendall(b'{"t": "pass"}\n')
                    except OSError:
                        pass
                    p.closed.set()
                    return
                r, _, _ = select.select([p.conn], [], [], 0)
                if r:
                    try:
                        if not p.conn.recv(1, socket.MSG_PEEK):
                            p.closed.set()
                            return
                    except OSError:
                        p.closed.set()
                        return

    def record_activity(self, msg, now, prompts=3):
        if not msg["terminal"]:
            return
        with self.lock:
            a = self.activity.setdefault(msg["terminal"], {"us": []})
            a["a"], a["at"] = msg["agent"], now
            if "prompt" in msg:
                a["us"] = (a["us"] + [msg["prompt"]])[-prompts:]
                a["u"], a["t"], a["m"] = msg["prompt"], "", ""
            if "tool" in msg:
                a["t"] = msg["tool"]
            if "reply" in msg:
                a["m"], a["t"] = msg["reply"], ""
        self.on_change()

    def snapshot(self):
        with self.lock:
            return (dict(self.pending),
                    {k: dict(v, us=list(v["us"])) for k, v in self.activity.items()})

    def get(self, rid):
        with self.lock:
            return self.pending.get(rid)
