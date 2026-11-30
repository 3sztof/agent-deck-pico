"""herdr app backend for the bridge: the Herdr desktop app and herdr-core (`hc`), its terminal
runtime (docs/kb/herdr-app.md). Not the older `herdr` terminal multiplexer (host/herdr.py).

herdr-core speaks JSON-RPC 2.0, one message per line, on a per-session Unix socket:
$HC_TERMINAL_SOCKET inside one of its terminals, else <state>/herdr-core/<session>/<session>.sock
(<state> = $XDG_STATE_HOME or ~/.local/state; session = settings.SESSION, $HC_SESSION, else
"default"). No password: the socket is in a 0700 directory.

- `terminal.list`: every live terminal. The window shows those with a `herdr.space` label
  (and `herdr.tab`); `where` = "<space> / <tab>". `status` is the program's own OSC 7501
  report: idle | working | done | blocked | error (`kind` permission | question when
  blocked), with `app` ("opencode") and `title`. `turn` goes up each time the status leaves
  working; the app sets `herdr.seen` to the turn you have looked at.
- `events.subscribe` (own connection): a snapshot, then `event` notifications and a
  `heartbeat` every 15 s. The bridge only uses them to wake up and re-reads terminal.list.
- "open": `herdr-app do agent.focus --terminal tN`, the window's own command. It moves focus
  inside the window but leaves the app behind others (seen 2026-11-30), so on macOS the bridge
  also brings Herdr to the front (`open -b dev.herdr.app`), as it does for cmux.

herdr-core sees an agent blocked on a request but can't answer it, so decisions and context
come from the agents through the bridge's own socket (host/approvals.py), as on cmux-tui and
herdr: the hook and plugin send $HC_TERMINAL_ID, the same address terminal.list uses.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

import cmux_tui
import settings
import tabs

GENERATION = 1
HEARTBEAT_S = 15
HERDR_BUNDLE = "dev.herdr.app"  # Herdr.app's CFBundleIdentifier (0.1.18)

log = cmux_tui.log


def state_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "herdr-core")


def socket_path(env=None, session=None):
    """settings.SOCKET, else the named session's socket (settings.SESSION), else
    $HC_TERMINAL_SOCKET (the bridge runs in a herdr app terminal), else $HC_SESSION or
    "default"."""
    env = os.environ if env is None else env
    if settings.SOCKET:
        return settings.SOCKET
    name = session or settings.SESSION
    if not name and env.get("HC_TERMINAL_SOCKET"):
        return env["HC_TERMINAL_SOCKET"]
    name = name or env.get("HC_SESSION") or "default"
    return os.path.join(state_dir(env), name, name + ".sock")


def sessions(env=None):
    base = state_dir(env)
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    return [n for n in names if os.path.exists(os.path.join(base, n, n + ".sock"))]


def available(env=None):
    env = os.environ if env is None else env
    return bool(env.get("HC_TERMINAL_SOCKET")) or os.path.exists(
        os.path.join(state_dir(env), "default", "default.sock"))


class ProtocolError(RuntimeError):
    def __init__(self, method, error):
        error = error if isinstance(error, dict) else {}
        kind = (error.get("data") or {}).get("kind") if isinstance(error.get("data"), dict) \
            else None
        super().__init__("{}: {}".format(method, error.get("message") or kind or "error"))
        self.kind = kind


def _send(f, n, method, params):
    f.write((json.dumps({"jsonrpc": "2.0", "id": n, "method": method,
                         "params": params or {}}) + "\n").encode())
    f.flush()


def _reply(f, n, method):
    while True:
        line = f.readline()
        if not line:
            raise ConnectionError("herdr-core closed the socket")
        msg = json.loads(line)
        if isinstance(msg, dict) and msg.get("id") == n:
            if "error" in msg:
                raise ProtocolError(method, msg["error"])
            return msg.get("result") or {}
        # anything else (a notification) isn't ours on a request connection


class Client:
    """One kept connection, reopened once when it breaks."""

    def __init__(self, path=None):
        self.path = path or socket_path()
        self.lock = threading.Lock()
        self.f = None
        self.n = 0

    def _connect(self):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        s.connect(self.path)
        self.f = s.makefile("rwb")
        try:
            self._call("hello", {"generation": GENERATION})
        except BaseException:
            self.f = None
            s.close()
            raise

    def _call(self, method, params=None):
        self.n += 1
        _send(self.f, self.n, method, params)
        return _reply(self.f, self.n, method)

    def call(self, method, params=None):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.f is None:
                        self._connect()
                    return self._call(method, params)
                except (OSError, ConnectionError, ValueError):
                    self.f = None
                    if attempt == 2:
                        raise

    def ping(self):
        """Connect and say hello (raises when herdr-core doesn't answer)."""
        with self.lock:
            self.f = None
            self._connect()
        return True


def event_stream(path, on_event, stop):
    """Background thread: events.subscribe on its own connection; on_event(method) for each
    notification (event, heartbeat, missed). Reconnects; a silent stream (no heartbeat for
    three periods) counts as dead."""
    last_err = None
    while not stop.is_set():
        s = socket.socket(socket.AF_UNIX)
        try:
            s.settimeout(5)
            s.connect(path)
            f = s.makefile("rwb")
            _send(f, "events", "events.subscribe", {})
            _reply(f, "events", "events.subscribe")
            s.settimeout(HEARTBEAT_S * 3)
            last_err = None
            on_event("connected")
            for line in f:
                if stop.is_set():
                    return
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict) and isinstance(msg.get("method"), str):
                    on_event(msg["method"])
        except (OSError, ValueError, ProtocolError) as e:
            if str(e) != last_err:  # once per new error, not every retry
                log("herdr app events:", e)
                last_err = str(e)
        finally:
            s.close()
        stop.wait(2)


def herdr_app_cli():
    """The window's CLI. Apps started at login get a short PATH: also look in ~/.local/bin."""
    return shutil.which("herdr-app") or next(
        (p for p in (os.path.expanduser("~/.local/bin/herdr-app"),) if os.path.exists(p)), None)


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _where(t):
    """(space name, tab name) from the `where` label ("agent-deck-pico / 1")."""
    where = (t.get("labels") or {}).get("where") or ""
    space, _, tab = where.rpartition(" / ")
    return (space or where).strip(), tab.strip()


def task_title(t, status, space):
    """What the agent works on: a tab you named, else the session title the agent reports
    (OpenCode: its session name), else the terminal title without OpenCode's "OC | " prefix,
    else the space name."""
    tab = _where(t)[1]
    if tab and not tab.isdigit():
        return tab
    title = status.get("title") or t.get("title") or ""
    for prefix in ("OC | ", "OC| "):
        if title.startswith(prefix):
            title = title[len(prefix):]
    return title.strip() or space


class HerdrAppBridge(cmux_tui.TuiBridge):
    """Same interface as bridge.Bridge; decisions, replies and activity as on cmux-tui
    (TuiBridge), keyed by herdr-core terminal address (t1)."""

    CAN_FOCUS = True

    def __init__(self, client=None, context=True, server=None, run=subprocess.run):
        super().__init__(client=client or Client(), context=context, server=server)
        self.run = run
        self.finished = {}  # terminal -> (turn, when it finished) seen while the bridge ran
        self.owner = {}  # OpenCode session id -> terminal, from herdr-core's status records
        self._sessions = {}  # the reporter's sessions (parents of subagents), per snapshot

    # -- which terminal a session runs in --
    # OpenCode V2 runs one shared server for all its terminals (`opencode serve --service`);
    # the agent-deck plugin runs in that server and inherits the HC_TERMINAL_ID of whichever
    # terminal started it, so every session it reports says the same terminal (seen
    # 2026-11-30: 15 sessions, all "t1"). herdr-core knows better: each terminal's `records`
    # are keyed by the session ids its OpenCode reports. Sessions are placed by those.
    def _learn_owners(self, terms):
        for t in terms:
            for sid in t.get("records") or {}:
                if isinstance(sid, str) and sid.startswith("ses_"):
                    self.owner[sid] = t["address"]

    def _owner(self, session, sessions):
        """The terminal of a session or of its nearest ancestor herdr-core knows, else None."""
        seen = set()
        while session and session not in seen:
            if session in self.owner:
                return self.owner[session]
            seen.add(session)
            session = (sessions.get(session) or {}).get("parent")
        return None

    def _place(self, req):
        """OpenCode requests go where herdr-core saw their session, never by the plugin's
        terminal alone (see _learn_owners). Unknown: None, the deck's "Other" screen."""
        if req.get("agent") != "opencode":
            return req["terminal"]
        return self._owner(req.get("session"), self._sessions)

    def _reports(self, now):
        """OpenCode reporter files -> {terminal: report}, each session placed by herdr-core's
        records (its own or an ancestor's), not by the terminal the plugin wrote."""
        sessions = cmux_tui.session_reports.read(cmux_tui.session_reports.DIRECTORY, now)
        self._sessions = sessions
        bindings = {}
        for sid in sessions:
            owner = self._owner(sid, sessions)
            if owner:
                bindings[sid] = owner
        return cmux_tui.session_reports.by_surface(sessions, bindings)

    def start(self, stop):
        threading.Thread(target=event_stream,
                         args=(self.client.path, lambda m: self.wake.set(), stop),
                         name="herdr app events", daemon=True).start()
        try:
            self.server.start(stop)
        except OSError as e:
            log("approval socket:", e)

    def drain(self):
        pass

    # -- snapshot --
    def _app_state(self, t, report, now):
        """(state, label, finished_at, run_started, seen) for one agent terminal."""
        term = t["address"]
        st = (t.get("status") or {}).get("state")
        at = _int(t.get("status_ms")) / 1000.0 or now
        turn = _int(t.get("turn"))
        unseen = turn > _int((t.get("labels") or {}).get("herdr.seen"))
        if report and report["state"] == "busy" and st != "blocked":
            return tabs.RUN, "{} active sessions".format(report["count"]), 0, report["started"], \
                False
        if st == "blocked":
            kind = (t.get("status") or {}).get("kind")
            return tabs.ASK, "needs you" + (" ({})".format(kind) if kind else ""), 0, 0, False
        if st == "working":
            self.runs.setdefault(term, at)
            return tabs.RUN, "working", 0, self.runs[term], False
        ran = self.runs.pop(term, None)
        if st == "error" or (report and report["state"] == "failed"):
            return tabs.ERR, "failed", at, 0, not unseen
        old = self.finished.get(term)
        if unseen or ran or (old and old[0] == turn):
            if not old or old[0] != turn:
                self.finished[term] = old = (turn, at)
            return tabs.DONE, "your turn", old[1], 0, not unseen
        return tabs.IDLE, "idle" if st else "", 0, 0, False

    def snapshot(self):
        now = time.time()
        listing = self.client.call("terminal.list") or {}
        terms = [t for t in listing.get("terminals") or []
                 if isinstance(t, dict) and isinstance(t.get("address"), str)
                 and t.get("state", "live") == "live"
                 and (t.get("labels") or {}).get("herdr.space")]
        self._learn_owners(terms)
        pending, live = self.server.snapshot()
        self._sessions = {}  # _reports fills it; _place needs it for subagent sessions
        self.reports = (self._reports(now) if os.path.isdir(cmux_tui.session_reports.DIRECTORY)
                        else {})
        hide = [h.lower() for h in settings.HIDE_WORKSPACES]
        decs, self.pending = self._decisions(pending, live, now)

        spaces = {}  # space id -> [terminal], in address order (t2 before t10)
        for t in sorted(terms, key=lambda t: (len(t["address"]), t["address"])):
            spaces.setdefault(t["labels"]["herdr.space"], []).append(t)
        out = []
        for sid, ts in spaces.items():
            name = _where(ts[0])[0] or "space"
            if any(h in name.lower() for h in hide):
                continue
            agents = [t for t in ts if t.get("status") or t["address"] in self.reports
                      or t["address"] in decs]
            if not agents:
                cwd = (ts[0].get("foreground") or {}).get("cwd") or ts[0].get("cwd")
                out.append(self._screen(sid, ("space", sid), name, name, {"cwd": cwd}, None,
                                        (tabs.IDLE, "", 0, 0), {}, [], 1, 0, False))
                continue
            for i, t in enumerate(agents):
                term = t["address"]
                status = t.get("status") or {}
                report = self.reports.get(term)
                st, label, fin, started, seen = self._app_state(t, report, now)
                ds = decs.pop(term, [])
                if ds:
                    st, label = tabs.ASK, "needs you"
                app = status.get("app") or (t.get("foreground") or {}).get("name")
                norm = {"state": "idle" if status.get("state") == "done" else status.get("state"),
                        "extra": {"agent": app}}
                act = self._activity(term, norm, report, live) if self.context else {}
                title = task_title(t, status, name)
                cwd = (t.get("foreground") or {}).get("cwd") or t.get("cwd")
                out.append(self._screen(sid, ("terminal", term), name, title, {"cwd": cwd},
                                        norm if app else None, (st, label, fin, started), act,
                                        ds, len(agents), i, st == tabs.DONE and seen))
        return self._finish(out, decs)

    # -- open a terminal in the window --
    def focus(self, msg):
        sid = msg.get("id")
        target = self.shown.get(sid) if isinstance(sid, str) else None
        if not target:
            return False, "not on deck"
        kind, rid = target
        cli = herdr_app_cli()
        if not cli:
            return False, "herdr-app not found"
        args = (["agent.focus", "--terminal", rid] if kind == "terminal"
                else ["space.select", "--id", rid])
        try:
            r = self.run([cli, "do", *args], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError) as e:
            return False, str(e)[:60]
        out = (r.stdout or "") + (r.stderr or "")
        if r.returncode != 0 or '"error"' in out:
            try:
                why = json.loads(out).get("error")
            except (ValueError, AttributeError):
                why = out.strip()
            return False, str(why or "herdr-app failed")[:60]
        if sys.platform == "darwin":  # agent.focus doesn't raise the window over other apps
            try:
                self.run(["open", "-b", HERDR_BUNDLE], capture_output=True, timeout=3)
            except (OSError, subprocess.SubprocessError):
                pass
        return True, ""
