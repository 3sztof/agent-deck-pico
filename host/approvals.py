"""The bridge's local socket for agent hooks (cmux-tui backend). Standard library only: the
Claude hook (host/agent_hook.py) imports it with the system python3.

cmux-tui records approval requests but never answers them, so agents that can block on a
hook ask the bridge directly:

    hook -> {"v": 1, "t": "ask", "agent", "terminal", "session", "kind": "p"|"q"|"x",
             "tool", "text", "questions", "timeout"}
    bridge -> {"t": "answer", "a": "once"|"deny"|"manual"} or {"t": "answer", "labels": [...]}
             or {"t": "pass"} (no deck: ask in the terminal)
    hook -> {"t": "done", "ok": true|false, ["m": why]}   after it handed the answer to its
            agent; m says why it couldn't (the agent's own error), for the log and the deck

    hook -> {"v": 1, "t": "activity", "agent", "terminal", "session", "prompt"|"tool"|"reply"}

One request per connection. A hook that disconnects (its agent answered in the terminal,
or it timed out) withdraws its request. The socket lives in a directory only this user can
open ($XDG_RUNTIME_DIR/agent-deck, else ~/.local/state/agent-deck/run; never a shared /tmp
path another user could create first). Clients check the directory and, over the socket,
that the bridge runs as the same user (peer_ok) before sending anything.
"""

import json
import os
import select
import socket
import stat
import struct
import threading
import time
import uuid

MAX_LINE = 256 * 1024
DEFAULT_TIMEOUT_S = 120
MAX_TIMEOUT_S = 600
MAX_CONNECTIONS = 32
DELIVERY_TIMEOUT_S = 5
# How long the deck may be away (a board update pauses the bridge ~60 s, a replug takes a few
# seconds) before a waiting request goes back to the agent's terminal.
AWAY_GRACE_S = 20
KINDS = ("p", "q", "x")


def socket_path(env=None):
    env = os.environ if env is None else env
    if env.get("AGENT_DECK_SOCKET"):
        return env["AGENT_DECK_SOCKET"]
    base = env.get("XDG_RUNTIME_DIR")
    if base:
        return os.path.join(base, "agent-deck", "deck.sock")
    state = env.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(state, "agent-deck", "run", "deck.sock")


def private_dir_ok(path):
    """The directory is a real directory owned by this user that nobody else can open."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077


def _private_dir(path):
    """Create the socket's directory 0700, or refuse one that another user could reach
    (no chmod: it may be a directory we didn't create)."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if not private_dir_ok(path):
        raise PermissionError("{} must be a directory only this user can open (0700)".format(path))


def peer_ok(sock):
    """The process at the other end of a Unix socket runs as this user (Linux SO_PEERCRED;
    elsewhere the private directory has to do)."""
    cred = getattr(socket, "SO_PEERCRED", None)
    if cred is None:
        return True
    try:
        _pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, cred, 12))
    except OSError:
        return False
    return uid == os.getuid()


def _alive(path):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(1)
    try:
        s.connect(path)
        return True
    except OSError:
        return False
    finally:
        s.close()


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
        self.why = ""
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
        self.why = _text(msg.get("m"), 120)  # why the hook couldn't apply it, if it says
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
            opts = [{"label": o["label"]} for o in q["options"]  # exact: answers match by label
                    if isinstance(o, dict) and isinstance(o.get("label"), str)
                    and 0 < len(o["label"]) <= 200]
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

    def __init__(self, path=None, on_change=None, ready=lambda: True, log=None):
        self.path = path or socket_path()
        self.on_change = on_change or (lambda: None)
        self.log = log or (lambda *a: None)
        self.ready = ready  # False: no deck to ask, hooks get "pass" at once
        self.lock = threading.Lock()
        self.pending = {}  # rid -> Pending
        self.activity = {}  # terminal -> {a, at, u, us, t, m}
        self.sock = None
        self.inode = None
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def start(self, stop):
        _private_dir(os.path.dirname(self.path))
        if _alive(self.path):
            raise OSError("another bridge already serves {}".format(self.path))
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        s = socket.socket(socket.AF_UNIX)
        s.bind(self.path)
        os.chmod(self.path, 0o600)
        self.inode = os.stat(self.path).st_ino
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
            if not self.slots.acquire(blocking=False):
                conn.close()  # too many at once: that hook asks in its terminal
                continue
            threading.Thread(target=self._handle_slot, args=(conn,), daemon=True).start()
        try:
            self.sock.close()
            if os.stat(self.path).st_ino == self.inode:  # still ours, not a newer bridge's
                os.unlink(self.path)
        except OSError:
            pass

    def _handle_slot(self, conn):
        try:
            self.handle(conn)
        finally:
            self.slots.release()

    def handle(self, conn, now=time.time):
        try:
            conn.settimeout(5)
            if not peer_ok(conn):
                return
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
            self.log("request", p.rid, msg["agent"], msg["kind"], "session", msg["session"][:24],
                     "terminal", msg["terminal"][:24])
            self.on_change()
            self.log("request", p.rid, self._wait(p, now))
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

    def _wait(self, p, now):
        """Until answered, withdrawn (hook hung up), past its timeout or the deck is gone for
        AWAY_GRACE_S. Returns why it ended, for the log."""
        away = None
        while not p.closed.wait(0.25):
            with p.lock:
                if p.answered:
                    continue
                t = now()
                away = None if self.ready() else (away or t)
                why = ("timed out" if p.left(t) <= 0 else
                       "deck gone" if away and t - away >= AWAY_GRACE_S else None)
                if why:
                    try:
                        p.conn.sendall(b'{"t": "pass"}\n')
                    except OSError:
                        pass
                    p.closed.set()
                    return "passed to the terminal: " + why
                try:
                    r, _, _ = select.select([p.conn], [], [], 0)
                    if r and not p.conn.recv(1, socket.MSG_PEEK):
                        p.closed.set()
                        return "withdrawn (answered in the terminal, or the agent went away)"
                except (OSError, ValueError):  # ValueError: the socket was closed under us
                    p.closed.set()
                    return "withdrawn (connection error)"
        return "answered on the deck" if p.answered else "closed"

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
