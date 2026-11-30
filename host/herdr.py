"""herdr backend for the bridge (Linux, Omarchy's agent multiplexer; docs/kb/herdr.md).

herdr serves newline JSON on a per-session Unix socket, one request per connection:
`{"id", "method", "params"}` -> `{"id", "result"}` or `{"id", "error": {code, message}}`.
The socket is $HERDR_SOCKET_PATH inside a herdr pane, else ~/.config/herdr/herdr.sock for
the default session and ~/.config/herdr/sessions/<name>/herdr.sock for a named one. 0600.

- `session.snapshot`: workspaces, tabs, panes and agents. `agent_status` is idle | working
  | blocked | done | unknown; `done` = finished and not yet seen (focusing marks it seen).
- `events.subscribe`: a stream on its own connection. Status changes only come per pane
  (`pane.agent_status_changed` needs a pane_id), so the stream resubscribes when panes come
  and go. The bridge also re-reads the snapshot every few seconds.
- `pane.focus` / `workspace.focus` for the deck's "open" button.

herdr recognizes an agent's approval prompt (`blocked`) but can't answer it, so decisions
and context come from the agents through the bridge's own socket (host/approvals.py), as on
cmux-tui. The hook and plugin send $HERDR_PANE_ID: a pane's id changes when it moves, but
herdr keeps resolving the old one, and `terminal_id` stays the same, so the bridge keys
everything by terminal id.
"""

import json
import os
import re
import socket
import threading
import time

import cmux_tui
import settings
import tabs

GLOBAL_EVENTS = ["workspace.created", "workspace.updated", "workspace.renamed",
                 "workspace.moved", "workspace.closed", "workspace.focused", "tab.created",
                 "tab.closed", "tab.renamed", "tab.moved", "tab.focused", "pane.created",
                 "pane.closed", "pane.moved", "pane.exited", "pane.agent_detected"]
LAYOUT_EVENTS = {"pane_created", "pane_closed", "pane_moved", "pane_exited",
                 "pane_agent_detected", "tab_created", "tab_closed", "workspace_created",
                 "workspace_closed"}
PANE_ID = re.compile(r"^w\d+:p\d+$")
RETRY_S = 30

log = cmux_tui.log


def config_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "herdr")


def socket_path(env=None, session=None):
    """settings.SOCKET, else the named session's socket (settings.SESSION, $HERDR_SESSION),
    else $HERDR_SOCKET_PATH (the bridge runs in a herdr pane), else the default session."""
    env = os.environ if env is None else env
    if settings.SOCKET:
        return settings.SOCKET
    name = session or settings.SESSION
    if not name and env.get("HERDR_SOCKET_PATH"):
        return env["HERDR_SOCKET_PATH"]
    name = name or env.get("HERDR_SESSION") or "default"
    if name == "default":
        return os.path.join(config_dir(env), "herdr.sock")
    return os.path.join(config_dir(env), "sessions", name, "herdr.sock")


def sessions(env=None):
    """Names of the sessions with a socket: "default" first, then the named ones."""
    base = config_dir(env)
    out = ["default"] if os.path.exists(os.path.join(base, "herdr.sock")) else []
    try:
        names = sorted(os.listdir(os.path.join(base, "sessions")))
    except OSError:
        names = []
    return out + [n for n in names
                  if os.path.exists(os.path.join(base, "sessions", n, "herdr.sock"))]


def available(env=None):
    env = os.environ if env is None else env
    return (env.get("HERDR_ENV") == "1" or bool(env.get("HERDR_SOCKET_PATH"))
            or os.path.exists(os.path.join(config_dir(env), "herdr.sock")))


class ProtocolError(RuntimeError):
    def __init__(self, method, code, message):
        super().__init__("{}: {}".format(method, message or code))
        self.code = code


def _request(f, method, params, n="1"):
    f.write((json.dumps({"id": n, "method": method, "params": params or {}}) + "\n").encode())
    f.flush()
    line = f.readline()
    if not line:
        raise ConnectionError("herdr closed the socket")
    r = json.loads(line)
    if "error" in r:
        err = r.get("error") or {}
        raise ProtocolError(method, err.get("code"), err.get("message"))
    return r.get("result") or {}


class Client:
    def __init__(self, path=None):
        self.path = path or socket_path()

    def call(self, method, params=None, mutation=False):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        try:
            s.connect(self.path)
            return _request(s.makefile("rwb"), method, params)
        finally:
            s.close()

    def ping(self):
        return self.call("ping")


def event_stream(client, on_event, stop):
    """Background thread: subscribe to layout events and every pane's status changes;
    resubscribe when panes change. on_event(name, data) for each event."""
    while not stop.is_set():
        try:
            snap = client.call("session.snapshot").get("snapshot") or {}
            subs = [{"type": t} for t in GLOBAL_EVENTS]
            subs += [{"type": "pane.agent_status_changed", "pane_id": p["pane_id"]}
                     for p in snap.get("panes", []) if isinstance(p, dict) and p.get("pane_id")]
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(5)
            s.connect(client.path)
            try:
                f = s.makefile("rwb")
                _request(f, "events.subscribe", {"subscriptions": subs}, "events")
                s.settimeout(None)
                on_event("connected", {})
                for line in f:
                    if stop.is_set():
                        return
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(msg, dict) or not isinstance(msg.get("data") or {}, dict):
                        continue
                    data = msg.get("data") or {}
                    on_event(msg.get("event") or data.get("type"), data)
                    if data.get("type") in LAYOUT_EVENTS:
                        break  # new pane set: resubscribe
            finally:
                s.close()
            stop.wait(0.5)  # herdr closed the stream or panes changed: don't spin
        except (OSError, ValueError, ProtocolError, KeyError, TypeError, AttributeError) as e:
            log("herdr events:", e)
            stop.wait(2)


class HerdrBridge(cmux_tui.TuiBridge):
    """Same interface as bridge.Bridge; decisions, replies and activity as on cmux-tui
    (TuiBridge), keyed by herdr terminal id."""

    CAN_FOCUS = True  # pane.focus switches the attached herdr window (docs/kb/herdr.md)

    def __init__(self, client=None, context=True, server=None):
        super().__init__(client=client or Client(), context=context, server=server)
        self.resolved = {}  # pane id a hook sent -> terminal id (herdr keeps old ids valid)
        self.missed = {}  # pane id -> when pane.get last failed
        self.completed = {}  # terminal -> (completion_seq, when the bridge saw it)

    def start(self, stop):
        threading.Thread(target=event_stream, args=(self.client, self.on_event, stop),
                         name="herdr events", daemon=True).start()
        try:
            self.server.start(stop)
        except OSError as e:
            log("approval socket:", e)

    def on_event(self, name, data):
        self.wake.set()

    def drain(self):
        pass

    # -- ids --
    def _terminal(self, key, panes, now):
        """Terminal id for a key from a hook or report: a pane id (maybe from before a move),
        else the key itself."""
        if key in panes:
            return panes[key]
        if key in self.resolved:
            return self.resolved[key]
        if not PANE_ID.match(key or "") or now - self.missed.get(key, -RETRY_S) < RETRY_S:
            return key
        try:
            pane = self.client.call("pane.get", {"pane_id": key}).get("pane") or {}
        except (OSError, ValueError, RuntimeError):
            pane = {}
        if pane.get("terminal_id"):
            self.resolved[key] = pane["terminal_id"]
            return pane["terminal_id"]
        self.missed[key] = now
        return key

    def _rekey(self, d, panes, now, merge=False):
        out = {}
        for k, v in d.items():
            t = self._terminal(k, panes, now)
            if merge:
                out.setdefault(t, []).extend(v)
            elif t not in out or (v or {}).get("at", 0) >= (out[t] or {}).get("at", 0):
                out[t] = v
        return out

    # -- snapshot --
    def _herdr_state(self, a, report, now):
        """(state, label, finished_at, run_started) for one agent pane."""
        term = a["terminal_id"]
        st = a.get("agent_status")
        seq = a.get("completion_seq")
        old = self.completed.get(term)
        if seq is not None and (old is None or old[0] != seq):
            # first sight: it finished before the bridge started; time it from now if unseen
            self.completed[term] = (seq, now if old or st == "done" else 0)
        if report and report["state"] == "busy" and st != "blocked":
            return tabs.RUN, "{} active sessions".format(report["count"]), 0, report["started"]
        if st == "blocked":
            return tabs.ASK, "needs you", 0, 0
        if st == "working":
            return tabs.RUN, "working", 0, self.runs.setdefault(term, now)
        self.runs.pop(term, None)
        if report and report["state"] == "failed":
            return tabs.ERR, "execution failed", report["finished"], 0
        finished = (self.completed.get(term) or (0, 0))[1] or (report or {}).get("finished") or 0
        if st in ("done", "idle") and finished:
            return tabs.DONE, "your turn", finished, 0
        return tabs.IDLE, "idle" if st == "idle" else "", 0, 0

    def snapshot(self):
        now = time.time()
        snap = self.client.call("session.snapshot").get("snapshot") or {}
        pending, live = self.server.snapshot()
        snap = {k: [x for x in snap.get(k) or [] if isinstance(x, dict) and x.get(idk)]
                for k, idk in (("workspaces", "workspace_id"), ("tabs", "tab_id"),
                               ("panes", "terminal_id"), ("agents", "terminal_id"))}
        panes = {p["pane_id"]: p["terminal_id"] for p in snap["panes"] if p.get("pane_id")}
        reports = self._reports(now) if os.path.isdir(cmux_tui.session_reports.DIRECTORY) else {}
        self.reports = self._rekey(reports, panes, now)
        raw_live, live = live, self._rekey(live, panes, now)
        hide = [h.lower() for h in settings.HIDE_WORKSPACES]

        agents = {a["terminal_id"]: a for a in snap.get("agents", []) if a.get("terminal_id")}
        tab_order = {t["tab_id"]: (t.get("number", 0), t) for t in snap.get("tabs", [])}
        by_ws = {}
        for p in snap.get("panes", []):
            by_ws.setdefault(p.get("workspace_id"), []).append(p)
        decs, self.pending = self._decisions(pending, dict(raw_live, **live), now)
        decs = self._rekey(decs, panes, now, merge=True)
        out = []
        for w in sorted(snap.get("workspaces", []), key=lambda w: w.get("number", 0)):
            wid = w["workspace_id"]
            name = w.get("label") or "workspace {}".format(w.get("number", 0))
            if any(h in name.lower() for h in hide):
                continue
            ws_panes = sorted(by_ws.get(wid, []),
                              key=lambda p: (tab_order.get(p.get("tab_id"), (0,))[0]))
            agent_panes = [p for p in ws_panes
                           if p["terminal_id"] in agents or p["terminal_id"] in self.reports
                           or p["terminal_id"] in decs]
            if not agent_panes:
                cwd = (ws_panes[0] if ws_panes else {}).get("cwd")
                out.append(self._screen(wid, ("ws", wid), name, name, {"cwd": cwd}, None,
                                        (tabs.IDLE, "", 0, 0), {}, [], 1, 0, False))
                continue
            for i, p in enumerate(agent_panes):
                term = p["terminal_id"]
                a = agents.get(term) or {"terminal_id": term, "agent_status": "idle"}
                report = self.reports.get(term)
                state = self._herdr_state(a, report, now)
                ds = decs.pop(term, [])
                if ds:
                    state = (tabs.ASK, "needs you", 0, 0)
                norm = {"state": "idle" if a.get("agent_status") == "done"
                        else a.get("agent_status"), "extra": {"agent": a.get("agent")}}
                act = self._activity(term, norm, report, live) if self.context else {}
                tab = (tab_order.get(p.get("tab_id")) or (0, {}))[1]
                label = tab.get("label") or ""
                title = (label if label and not label.isdigit() else
                         a.get("title") or a.get("terminal_title_stripped") or name)
                sc = self._screen(wid, ("pane", term), name, title,
                                  {"cwd": p.get("foreground_cwd") or p.get("cwd")},
                                  norm if a.get("agent") else None, state, act, ds,
                                  len(agent_panes), i,
                                  state[0] == tabs.DONE and a.get("agent_status") != "done")
                out.append(sc)
        return self._finish(out, decs)

    # -- open a pane --
    def focus(self, msg):
        sid = msg.get("id")
        target = self.shown.get(sid) if isinstance(sid, str) else None
        if not target:
            return False, "not on deck"
        kind, rid = target
        try:
            if kind == "pane":
                snap = self.client.call("session.snapshot").get("snapshot") or {}
                pane = next((p["pane_id"] for p in snap.get("panes", [])
                             if p.get("terminal_id") == rid), None)
                if not pane:
                    return False, "pane closed"
                self.client.call("pane.focus", {"pane_id": pane}, mutation=True)
            else:
                self.client.call("workspace.focus", {"workspace_id": rid}, mutation=True)
        except (OSError, RuntimeError, ValueError) as e:
            return False, str(e)[:60]
        return True, ""
