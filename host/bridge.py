"""agent-deck host bridge: cmux <-> Pico over USB serial.

    make deck                      # find the board (USB VID 2e8a) and run
    uv run python host/bridge.py --port /dev/cu.usbmodem101
    uv run python host/bridge.py --dump     # print snapshots, no board

What it does:
- Talks to the cmux app over its local v2 socket ($CMUX_SOCKET_PATH, default
  ~/.local/state/cmux/cmux.sock), newline-delimited JSON, one request per line.
- Subscribes to `events.stream` (including notification and surface events) on a second
  connection. Events update per-tab lifecycle/seen state and trigger a snapshot rebuild;
  queries supply workspace structure, Feed content and pending decisions.
- Sends the deck one compact ASCII snapshot per change (and every RESEND_S as a heartbeat).
- Turns button presses into Feed replies. Only request ids that are pending right now are
  accepted, and only these modes: permission once|deny, plan manual|deny (approve keeps
  manual edit approvals), question = one of the listed option labels. "always", "all",
  "bypass" and plan auto modes are never sent from the deck.

The herdr app (herdr-core), herdr and cmux-tui are separate backends: host/herdr_core.py,
host/herdr.py and host/cmux_tui.py, chosen by settings.BACKEND.

Which agents can be answered (cmux app): those with a blocking cmux Feed hook (Claude Code,
OpenCode, Gemini, Cursor, Copilot, ...). Pi, Codex and omp only report status (docs/kb/cmux.md).
Feed waits at most 120 s for an answer; after that the agent asks in its own terminal.
"""

import argparse
import calendar
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import unicodedata

import models  # model names from the agents' own session logs (settings.SHOW_MODEL)
import screenlock  # is the computer locked (settings.LOCK_SYNC)
import settings  # host/settings.py: every setting, documented there
import snapshots  # byte-budgeted USB frames
import tabs  # per-tab agent state (status pills, program status, hook sessions)

SOCK = (settings.SOCKET or os.environ.get("CMUX_SOCKET_PATH")
        or os.path.expanduser("~/.local/state/cmux/cmux.sock"))
# cmux gives processes it starts a socket capability token. When it's set, cmux rejects every
# line without it ("Access denied - only processes started inside cmux can connect", seen
# 2026-11-27 from a shell OpenCode spawned). Prefix each line, as cmux's own shell hooks do.
CAPABILITY = os.environ.get("CMUX_SOCKET_CAPABILITY", "")
# cmux socket password mode (Settings > Automation): every connection must start with the line
# `auth <password>` (cmux answers "OK: Authenticated" or "ERROR: Invalid password"; requests
# before it get `auth_required`). Checked on cmux 2026-11-27. Same sources as the cmux CLI,
# plus the macOS Keychain item the agent-deck setup stores. Never logged.
KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT = "agent-deck", "cmux-socket"


class AuthError(RuntimeError):
    """cmux refused the socket password (or asked for one we don't have). Not retried fast."""


def keychain_password():
    if sys.platform != "darwin":
        return ""
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE,
                            "-a", KEYCHAIN_ACCOUNT, "-w"], capture_output=True, text=True,
                           timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.rstrip("\n") if r.returncode == 0 else ""


def password():
    """$CMUX_SOCKET_PASSWORD, else the file in $CMUX_SOCKET_PASSWORD_FILE, else the Keychain."""
    env = os.environ
    if env.get("CMUX_SOCKET_PASSWORD"):
        return env["CMUX_SOCKET_PASSWORD"]
    path = env.get("CMUX_SOCKET_PASSWORD_FILE")
    if path:
        try:
            with open(os.path.expanduser(path)) as f:
                return f.read().strip()
        except OSError:
            pass
    return keychain_password()


def authenticate(f, pw):
    """Send the auth line on a fresh connection (file object). No password: nothing to send;
    cmux then answers requests with auth_required if it is in password mode."""
    if not pw:
        return
    f.write(("auth " + pw + "\n").encode())
    f.flush()
    reply = f.readline().decode(errors="replace").strip()
    if not reply.startswith("OK"):
        raise AuthError("cmux socket password: " + (reply or "no answer"))


def _auth_failure(err):
    """A request refused for lack of authentication -> AuthError with setup advice."""
    if isinstance(err, dict) and err.get("code") == "auth_required":
        return AuthError("cmux is in password mode and the bridge has no socket password "
                         "(see docs/setup.md, 'cmux socket access')")
    return None


def wire(line):
    """One request line for the cmux socket, with the capability envelope if we have one."""
    if CAPABILITY and not any(c.isspace() for c in CAPABILITY):
        line = "_cmux_capability_v1 {} {}".format(CAPABILITY, line)
    return (line + "\n").encode()

PICO_VID = 0x2E8A
CMUX_BUNDLE = "com.cmuxterm.app"
RESEND_S = settings.RESEND_S
HEY_S = 5  # ask a silent deck who it is this often until it answers
DEBOUNCE_S = 0.15
LOCK_SYNC = getattr(settings, "LOCK_SYNC", True)
LOCKED_WHY = "computer locked"
FEED_TIMEOUT_S = 120  # cmux Feed gives up on a decision after this (docs/feed.md)
MAX_WS = settings.MAX_SCREENS
MAX_DEC = settings.MAX_DECISIONS
HIDE = [h.lower() for h in settings.HIDE_WORKSPACES]
MAX_TEXT = 700
# notification + surface: reading a tab's notification or focusing it marks a finish seen.
EVENT_CATEGORIES = ["feed", "agent", "terminal", "workspace", "sidebar", "notification", "surface"]

# Fixed on purpose, not settings: the deck can't send "always"/"all"/"bypass" or plan
# auto modes, so a stray button press never widens an agent's permissions.
PERMISSION_MODES = {"once", "deny"}
PLAN_MODES = {"manual", "deny"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def ascii_text(s, limit):
    """bitmap8 on the deck is ASCII only: fold accents, drop emoji and private-use glyphs."""
    s = unicodedata.normalize("NFKD", str(s or ""))
    for a, b in (("\u2192", "->"), ("\u00b7", "-"), ("\u2014", "-"), ("\u2013", "-")):
        s = s.replace(a, b)
    out = "".join(c if 32 <= ord(c) < 127 or c == "\n" else "" for c in s)
    out = "\n".join(" ".join(line.split()) for line in out.strip().splitlines())
    while "\n\n\n" in out:
        out = out.replace("\n\n\n", "\n\n")
    return out[: limit - 3] + "..." if len(out) > limit else out


class Cmux:
    """One request/response connection to the cmux socket (v2 JSON, plus v1 text lines)."""

    def __init__(self, path=SOCK):
        self.path = path
        self.lock = threading.Lock()
        self.f = None
        self.n = 0

    def _connect(self):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        s.connect(self.path)
        f = s.makefile("rwb")
        authenticate(f, password())
        self.f = f

    def call(self, method, params=None):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.f is None:
                        self._connect()
                    self.n += 1
                    req = {"id": str(self.n), "method": method, "params": params or {}}
                    self.f.write(wire(json.dumps(req)))
                    self.f.flush()
                    line = self.f.readline()
                    if not line:
                        raise ConnectionError("cmux closed the socket")
                    if line.startswith(b"ERROR"):
                        raise RuntimeError("cmux: " + line.decode(errors="replace").strip())
                    r = json.loads(line)
                    if not r.get("ok", True) or "error" in r:
                        raise _auth_failure(r.get("error")) or RuntimeError(
                            "{}: {}".format(method, r.get("error")))
                    return r.get("result", r)
                except (OSError, ConnectionError, ValueError):
                    self.f = None
                    if attempt == 2 or method.endswith(".reply"):
                        # A lost response may follow a successful mutation. Never replay it.
                        raise

    def v1(self, line):
        """Legacy text command (list_status): one short-lived connection, read until idle."""
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(0.3)
        try:
            s.connect(self.path)
            pw = password()
            if pw:
                s.settimeout(3)
                authenticate(s.makefile("rwb"), pw)
                s.settimeout(0.3)
            s.sendall(wire(line))
            buf = b""
            while True:
                try:
                    c = s.recv(65536)
                except socket.timeout:
                    break
                if not c:
                    break
                buf += c
            return buf.decode(errors="replace")
        finally:
            s.close()


def event_stream(path, on_event, stop):
    """Background thread: follow events.stream, reconnect forever, call on_event(evt)."""
    after = None
    while not stop.is_set():
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            pw = password()
            if pw:
                s.settimeout(5)
                authenticate(s.makefile("rwb"), pw)
                s.settimeout(None)
            params = {"categories": EVENT_CATEGORIES, "include_heartbeats": True}
            if after is None:
                params["after_seq"] = 0  # replay what cmux retains: request -> workspace map
            else:
                params["after_seq"] = after
            s.sendall(wire(json.dumps({"id": "ev", "method": "events.stream", "params": params})))
            f = s.makefile("rb")
            for line in f:
                if stop.is_set():
                    break
                try:
                    evt = json.loads(line)
                except ValueError:
                    continue
                if evt.get("type") == "event":
                    after = evt.get("seq", after)
                    on_event(evt)
                elif evt.get("type") == "ack" and evt.get("resume", {}).get("gap"):
                    on_event({"type": "gap"})
        except AuthError as e:
            log("event stream:", e)
            time.sleep(15)  # a wrong password won't fix itself in 2 s
            continue
        except OSError as e:
            log("event stream:", e)
        time.sleep(2)


def _tool_text(raw):
    try:
        ti = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except ValueError:
        return raw or ""
    if not isinstance(ti, dict):
        return str(ti)
    for key in ("command", "cmd"):
        if ti.get(key):
            desc = ti.get("description")
            return "$ {}{}".format(ti[key], "\n\n" + desc if desc else "")
    if ti.get("file_path") or ti.get("path"):
        p = ti.get("file_path") or ti.get("path")
        body = ti.get("new_string") or ti.get("content") or ""
        return "{}\n\n{}".format(p, body) if body else p
    if ti.get("url"):
        return ti["url"]
    return json.dumps(ti)[:MAX_TEXT]


def _plan_text(raw):
    try:
        p = json.loads(raw)
        if isinstance(p, dict):
            return p.get("plan") or json.dumps(p)
    except (TypeError, ValueError):
        pass
    return raw or ""


def _age_s(iso):
    """Seconds since a cmux UTC timestamp like 2026-11-26T14:27:11Z."""
    try:
        return max(0, time.time() - calendar.timegm(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S")))
    except (TypeError, ValueError):
        return 0


def _ago(iso):
    if not iso:
        return ""
    s = int(_age_s(iso))
    if s < 60:
        return "now"
    if s < 3600:
        return "{}m ago".format(s // 60)
    if s < 86400:
        return "{}h ago".format(s // 3600)
    return "{}d ago".format(s // 86400)


class Bridge:
    def __init__(self, cmux, context=True):
        self.cmux = cmux
        self.context = context
        self.req_ws = {}  # request_id -> workspace_id (from feed/agent hook events)
        self.req_tab = {}  # request_id -> surface id (tab)
        self.sess_ws = {}  # Feed session_id / workstream_id -> workspace_id
        self.pending = {}  # request_id -> (kind, questions) of the last snapshot
        self.shown = {}  # screen id -> workspace id of the last snapshot (deck "open" targets)
        self.tabs = tabs.Tabs(settings.STALE_WORKING_S)
        self.events = queue.Queue()
        self.wake = threading.Event()
        self._last_status_key = ""

    # -- events --
    def enqueue_event(self, evt):
        """Reader thread owns transport only; the main thread owns every state mutation."""
        self.events.put(evt)
        self.wake.set()

    def drain_events(self):
        # Bound this batch so a continuous producer cannot starve USB replies/snapshots.
        for _ in range(self.events.qsize()):
            self.on_event(self.events.get_nowait())

    def on_event(self, evt):
        p = evt.get("payload") or {}
        rid = p.get("_opencode_request_id") or p.get("request_id")
        ws = evt.get("workspace_id") or p.get("workspace_id")
        if rid and ws:
            self.req_ws[rid] = ws
        if rid and p.get("surface_id"):
            self.req_tab[rid] = p["surface_id"]
        if p.get("session_id") and ws:
            self.sess_ws[p["session_id"]] = ws
        self.tabs.on_event(evt)
        self.wake.set()

    # -- snapshot --
    def _status_text(self, wid):
        """The workspace's sidebar status line, program_status first. Also remembers which
        key it came from (self._last_status_key)."""
        txt = self.cmux.v1("list_status --tab={}".format(wid))
        best, best_key = "", ""
        for line in txt.splitlines():
            if "=" not in line or line.startswith("No status"):
                continue
            head = line.split(" icon=")[0].split(" priority=")[0]
            key, _, val = head.partition("=")
            val = val.strip()
            if key == "program_status" or not best:
                best, best_key = val, key
        self._last_status_key = best_key
        return best

    def _activity(self, by_dir):
        """Latest prompt / tool / reply per tab (surface id) and, as a fallback, per workspace,
        from the Feed history (telemetry items of every hooked agent, Pi included). One
        feed.list call (~60 ms, ~220 KB). Feed items carry a session id that maps to a tab
        (tabs.py); old items without a known session fall back to the workspace's folder.
        Items older than settings.CONTEXT_MAX_AGE_H are skipped: a folder can hold old
        sessions of another agent (a workspace in ~ matched a Pi session from Nov 6)."""
        act = {}
        max_age = settings.CONTEXT_MAX_AGE_H * 3600
        for it in self.cmux.call("feed.list").get("items", []):
            if max_age and _age_s(it.get("created_at")) > max_age:
                continue
            key = self.tabs.surface_for(it.get("workstream_id"))
            if not key:
                wid = self.sess_ws.get(it.get("workstream_id")) or by_dir.get(it.get("cwd"))
                if not wid:
                    continue
                key = "ws:" + wid
            a = act.setdefault(key, {})
            kind = it.get("kind")
            a["a"] = it.get("source") or a.get("a")
            a["at"] = it.get("created_at")
            if kind == "userPrompt":
                us = a.setdefault("us", [])
                us.append(it.get("text") or "")
                del us[:-settings.PROMPTS]  # newest last
                a["u"], a["m"], a["t"] = it.get("text"), None, None
            elif kind == "toolUse":
                a["t"] = "{} {}".format(it.get("tool_name") or "", _tool_text(it.get("tool_input"))
                                        .split("\n")[0]).strip()
            elif kind == "stop":
                a["m"], a["t"] = it.get("reason"), None
        return act

    @staticmethod
    def _merge_activity(feed, report):
        """The OpenCode reporter's prompt / tool / reply for a tab (unix `at`) against cmux's
        Feed history (ISO `at`): the newer one wins, so a Feed-reporting agent that starts
        later in the same terminal still shows its own activity."""
        if not report:
            return feed
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(report["at"]))
        if feed and feed.get("at") and feed["at"] >= iso:
            return feed
        return dict(report, at=iso)

    def _decisions(self, items, act, by_dir):
        """Pending Feed items -> {tab id or 'ws:<id>': [decision]} and the pending map."""
        decs, pending = {}, {}
        for it in items:
            rid = it.get("request_id")
            kind = {"permissionRequest": "p", "question": "q", "exitPlan": "x"}.get(it.get("kind"))
            if not rid or not kind:
                continue
            left = int(FEED_TIMEOUT_S - _age_s(it.get("created_at")))
            if left <= 0:  # the hook gave up; cmux marks it timed_out shortly
                continue
            key = self.req_tab.get(rid) or self.tabs.surface_for(it.get("workstream_id"))
            if not key:
                wid = (self.req_ws.get(rid) or self.sess_ws.get(it.get("workstream_id"))
                       or by_dir.get(it.get("cwd")) or "?")
                key = "ws:" + wid
            d = {"r": rid, "k": kind, "a": ascii_text(it.get("source"), 12), "left": left}
            a = act.get(key, {})
            if a.get("m") or a.get("u"):  # what led here: the agent's last words, else yours
                d["c"] = ascii_text(a.get("m") or "you: " + a["u"], 240)
            if kind == "p":
                d["h"] = ascii_text(it.get("tool_name") or it.get("title"), 18)
                d["x"] = ascii_text(_tool_text(it.get("tool_input")), MAX_TEXT)
                pending[rid] = ("p", None)
            elif kind == "q":
                qs = it.get("questions") or [{"prompt": it.get("question_prompt"),
                                              "multi_select": it.get("question_multi_select"),
                                              "options": it.get("question_options") or []}]
                d["q"] = [{"h": ascii_text(q.get("header"), 16),
                           "p": ascii_text(q.get("prompt"), 200),
                           "m": bool(q.get("multi_select")),
                           "o": [ascii_text(o.get("label"), 40) for o in q.get("options", [])][:6]}
                          for q in qs[:4]]
                pending[rid] = ("q", qs[:4])
            else:
                d["h"] = "Plan"
                d["x"] = ascii_text(_plan_text(it.get("plan")), MAX_TEXT)
                pending[rid] = ("x", None)
            decs.setdefault(key, []).append(d)
        return decs, pending

    def _screen(self, w, tab, title, sid, state, label, finished, a, ds, n_tabs, tab_i):
        """One deck screen: an agent tab of a workspace (or the workspace itself)."""
        agent = (tab.name() if tab else "") or a.get("a") or ""
        mdl = ""
        if settings.SHOW_MODEL and agent:
            cwd = w.get("current_directory") or w.get("root_path") or ""
            mdl = models.short(models.model(agent, cwd))
        if ds:
            state, label = tabs.ASK, "needs you"
        return {"id": sid, "wid": w["id"], "wn": ascii_text(w.get("title"), 40),
                "n": ascii_text(title, 40), "s": state, "p": ascii_text(label, 36),
                "a": ascii_text(agent, 10), "mo": ascii_text(mdl, 20), "d": ds,
                "ti": tab_i, "tn": n_tabs,
                "fin": int(time.time() - finished) if finished else -1,
                "rs": self._run_s(sid) if state == tabs.RUN else -1,
                "fid": int(finished * 1000) if finished else 0,
                "sn": 1 if tab and state == tabs.DONE and tab.seen() else 0,
                "u": ascii_text(a.get("u"), 160),
                "us": [ascii_text(u, 120) for u in a.get("us", [])],
                "m": ascii_text(a.get("m") or w.get("latest_notification_text"), 400),
                "t": ascii_text(a.get("t"), 60) if state == tabs.RUN else "",
                "age": _ago(a.get("at"))}

    def snapshot(self):
        self.drain_events()
        side = self.cmux.call("extension.sidebar.snapshot")
        items = self.cmux.call("feed.list", {"pending_only": True}).get("items", [])
        wss = [w for w in side.get("workspaces", [])
               if not any(h in (w.get("title") or "").lower() for h in HIDE)]
        by_dir = {}
        for w in wss:
            for d in [w.get("current_directory"), w.get("root_path"), w.get("project_root_path")] \
                    + list(w.get("panel_directories") or []):
                if d:
                    by_dir.setdefault(d, w["id"])
        self.tabs.load_sessions()
        self.tabs.load_reports()
        for w in wss:  # the app behind program_status records (omp, claude-code)
            line = self._status_text(w["id"])
            if line and self._last_status_key == "program_status":
                self.tabs.set_program_app(w["id"], line.split(" ")[0])
        act = self._activity(by_dir) if self.context else {}
        decs, pending = self._decisions(items, act, by_dir)
        self.drain_events()  # events received during queries, still on this owning thread
        states = self.tabs.snapshot_states()
        out = []
        for w in wss:
            wid = w["id"]
            surfaces = self.cmux.call("surface.list", {"workspace_id": wid}).get("surfaces", [])
            # Agent tabs: a tab is shown when cmux knows an agent ran in it, or it has a
            # decision. Plain shells are skipped.
            agent_tabs = []
            for s in surfaces:
                sid = s.get("id")
                t = self.tabs.tabs.get(sid)
                if (t and t.name()) or sid in decs:
                    agent_tabs.append((s, t))
            ws_decs = decs.pop("ws:" + wid, [])
            if not agent_tabs:
                st = self.cmux.call("workspace.status.get", {"workspace_id": wid})
                sig = st.get("signals") or {}
                state = tabs.RUN if sig.get("any_agent_running") else tabs.IDLE
                label = "working" if state == tabs.RUN else ""
                if sig.get("any_agent_needs_input"):
                    state, label = tabs.ASK, "needs you"
                ds = sorted(ws_decs, key=lambda d: d["left"])[:MAX_DEC]
                a = act.get("ws:" + wid, {})
                if any(self.tabs.tabs.get(s.get("id")) and self.tabs.tabs[s["id"]].closed()
                       for s in surfaces):
                    a = dict(a, a="")  # its agent quit: old Feed history mustn't name it
                out.append(self._screen(w, None, w.get("title"), wid, state, label, 0,
                                        a, ds, 1, 0))
                continue
            for i, (s, t) in enumerate(agent_tabs):
                sid = s["id"]
                state, label, finished = states.get(sid, (tabs.IDLE, "", 0))
                ds = decs.pop(sid, [])
                if i == 0:  # decisions we could only place by workspace: its first agent tab
                    ds = ws_decs + ds
                ds = sorted(ds, key=lambda d: d["left"])[:MAX_DEC]
                a = act.get(sid) or act.get("ws:" + wid, {})
                if t and t.name() and a.get("a") and a["a"] != t.name():
                    a = {}  # folder history from another agent (see _activity)
                if self.context:
                    a = self._merge_activity(a, self.tabs.activity_for(sid))
                title = s.get("title") or w.get("title")
                out.append(self._screen(w, t, title, sid, state, label, finished, a, ds,
                                        len(agent_tabs), i))
        left = [d for v in decs.values() for d in v][:MAX_DEC]
        if left:  # decisions we couldn't place at all
            out.append({"id": "?", "wid": "?", "wn": "Other", "n": "Other", "s": tabs.ASK,
                        "p": "needs you", "a": "", "mo": "", "d": left, "ti": 0, "tn": 1,
                        "fin": -1, "u": "", "us": [], "m": "", "t": "", "age": ""})
        rank = {tabs.ASK: 0, tabs.ERR: 1, tabs.DONE: 2, tabs.RUN: 3, tabs.LOST: 4}
        # Group by workspace (cmux order), workspaces with the most urgent tab first.
        first = {}
        for i, sc in enumerate(out):
            r = rank.get(sc["s"], 3)
            f = first.get(sc["wid"])
            first[sc["wid"]] = (min(f[0], r), f[1]) if f else (r, i)
        out.sort(key=lambda sc: (first[sc["wid"]], sc["ti"]))
        snap = snapshots.fit({"t": "s", "w": out[:MAX_WS]})
        shown = {d["r"] for w in snap["w"] for d in w["d"]}
        self.pending = {rid: value for rid, value in pending.items() if rid in shown}
        self.shown = {sc["id"]: sc["wid"] for sc in snap["w"] if sc["id"] != "?"}
        return snap

    def _run_s(self, sid):
        started = self.tabs.run_started(sid)
        return int(max(0, time.time() - started)) if started else -1

    # -- open a tab in cmux (deck button) --
    def focus(self, msg):
        """Bring a tab the deck shows to the front in cmux. Only ids from the last snapshot."""
        sid = msg.get("id")
        wid = self.shown.get(sid) if isinstance(sid, str) else None
        if not wid:
            return False, "not on deck"
        try:
            r = self.cmux.call("workspace.select", {"workspace_id": wid}) or {}
            if sid != wid:  # an agent tab, not a workspace-level screen
                self.cmux.call("surface.focus", {"surface_id": sid})
                self.cmux.call("surface.trigger_flash", {"surface_id": sid})
            if r.get("window_id"):
                self.cmux.call("window.focus", {"window_id": r["window_id"]})
        except (OSError, RuntimeError, ValueError) as e:
            return False, str(e)[:60]
        if sys.platform == "darwin":  # window.focus doesn't raise the app over others
            try:
                subprocess.run(["open", "-b", CMUX_BUNDLE], capture_output=True, timeout=3)
            except (OSError, subprocess.SubprocessError):
                pass
        log("open", sid[:8])
        return True, ""

    # -- replies --
    def reply(self, msg):
        rid, kind = msg.get("rid"), msg.get("k")
        known = self.pending.get(rid)
        if not known or known[0] != kind:
            return False, "not pending"
        if kind == "p":
            mode = msg.get("a")
            if mode not in PERMISSION_MODES:
                return False, "mode"
            result = self.cmux.call("feed.permission.reply", {"request_id": rid, "mode": mode})
        elif kind == "x":
            mode = msg.get("a")
            if mode not in PLAN_MODES:
                return False, "mode"
            result = self.cmux.call("feed.exit_plan.reply", {"request_id": rid, "mode": mode})
        else:
            sel = msg.get("oi")
            qs = known[1]
            if not isinstance(sel, list) or not qs or len(sel) != len(qs):
                return False, "answers"
            out = []
            for q, picked in zip(qs, sel, strict=True):
                options = q.get("options", [])[:6]
                if (not isinstance(picked, list) or not picked
                        or any(type(i) is not int or not 0 <= i < len(options) for i in picked)
                        or len(set(picked)) != len(picked)
                        or (len(picked) > 1 and not q.get("multi_select"))):
                    return False, "option"
                real = [options[i]["label"] for i in picked]
                out.append(", ".join(real))  # cmux joins multi-select answers the same way
            result = self.cmux.call("feed.question.reply", {"request_id": rid, "selections": out})
        if not isinstance(result, dict) or result.get("delivered") is not True:
            if isinstance(result, dict) and result.get("delivered") is False:
                return False, "not delivered"
            return None, "delivery not confirmed"
        self.pending.pop(rid, None)
        log("reply", kind, rid[:8], msg.get("a") or msg.get("oi"))
        return True, ""


def find_port():
    from serial.tools import list_ports

    for p in list_ports.comports():
        if p.vid == PICO_VID:
            return p.device
    return None


def serial_reader(ser, inbox, stop):
    buf = b""
    while not stop.is_set():
        try:
            chunk = ser.read(ser.in_waiting or 1)
        except Exception as e:  # unplugged
            inbox.put(("err", str(e)))
            return
        if not chunk:
            continue
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.strip()
            if line.startswith(b"{"):
                try:
                    inbox.put(("msg", json.loads(line)))
                except ValueError:
                    pass
            elif line:
                inbox.put(("log", line.decode(errors="replace")))
        if len(buf) > 65536:
            buf = b""


def refused_agent(bridge, msg):
    """Which agent refused the deck's answer (from the last snapshot), for the app's hint."""
    rid = msg.get("rid")
    for w in (getattr(bridge, "last_snapshot", None) or {}).get("w", ()):
        for d in w.get("d", ()):
            if d.get("r") == rid:
                return d.get("a") or w.get("a") or ""
    return ""


def locked_snapshot(snap):
    """What the deck gets while the computer is locked: the lock flag and counts, nothing
    that names or quotes a session. n = [requests waiting, working, unseen finishes, unseen
    failures]; an agent waiting in its terminal counts as a request."""
    ws = snap.get("w", ())
    asks = sum(len(w.get("d") or ()) or (w.get("s") == "ask") for w in ws)
    asks += sum(w.get("om", 0) for w in ws)
    n = [asks, sum(w.get("s") == "run" for w in ws)]
    n += [sum(w.get("s") == s and not w.get("sn") for w in ws) for s in ("done", "err")]
    return {"t": "s", "lk": 1, "n": n, "w": []}


def snapshot_or_none(bridge, state):
    """bridge.snapshot(), or None while cmux is unreachable or refuses us. Logs each new
    problem once (state: dict with the last message), so the bridge keeps running and
    recovers by itself when cmux comes back or the password is fixed."""
    try:
        snap = bridge.snapshot()
        bridge.last_snapshot = snap
    except Exception as e:  # a malformed backend reply must not stop the bridge
        msg = str(e) or type(e).__name__
        if msg != state.get("err"):
            log("cmux:", msg)
            state["err"] = msg
        return None
    if state.get("err"):
        log("cmux: connected again")
        state["err"] = None
    return snap


class Service:
    """The bridge loop as an object: find the board, serve it, reconnect. `make deck` runs it
    in the foreground; the menu bar app runs it in a thread, pauses it while it copies code to
    the board (the port can only have one user) and shows state() in its menu.

    state(): {"board": "connected"|"waiting"|"paused", "port", "cmux": "ok"|<error>,
    "snapshot": last snapshot sent or None, "hello": the board's last "hi" message (None
    until the deck says hi: a board without the deck never does), "connected_at"}."""

    def __init__(self, bridge, port=None, verbose=False, on_state=None):
        self.bridge = bridge
        self.port = port
        self.verbose = verbose
        self.on_state = on_state
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.idle = threading.Event()  # set while no serial port is open (safe to deploy)
        self.idle.set()
        self.health = {}
        self._virtual = 0  # virtual deck windows connected (serve_virtual)
        self._lock_unknown_logged = False
        self._state = {"board": "waiting", "port": None, "cmux": "ok", "snapshot": None,
                       "hello": None}
        if hasattr(bridge, "attach"):  # cmux-tui: hooks ask the deck only while it's there
            bridge.attach(self)

    def state(self):
        out = dict(self._state)
        if self.paused.is_set():
            out["board"] = "paused"
        return out

    def _publish(self, **kw):
        self._state.update(kw)
        if self.on_state:
            try:
                self.on_state(self.state())
            except Exception as e:  # a UI callback must never stop the bridge
                log("state callback:", e)

    def pause(self, timeout=10):
        """Release the serial port (returns once it is closed or after timeout)."""
        self.paused.set()
        self._publish()
        return self.idle.wait(timeout)

    def resume(self):
        self.paused.clear()
        self._publish()

    def run(self):
        import serial

        while not self.stop.is_set():
            if self.paused.is_set():
                time.sleep(0.2)
                continue
            port = self.port or settings.PORT or find_port()
            if not port:
                if self._state["board"] != "waiting":
                    log("no Pico on USB (VID 2e8a); waiting")
                self._publish(board="waiting", port=None)
                self.watch(3)
                continue
            try:
                ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=2)
            except Exception as e:
                log("open", port, e)
                self._publish(board="waiting", port=None)
                time.sleep(3)
                continue
            self.idle.clear()
            log("connected", port)
            self._publish(board="connected", port=port, hello=None, connected_at=time.time())
            # The deck says hi by itself only after it lost the host for HOST_TIMEOUT_S, so a
            # quick restart (the app, a mode change) never heard it: serve() asks ("hey").
            # Decks older than "hey" ignore it.
            inbox = queue.Queue()
            rstop = threading.Event()
            threading.Thread(target=serial_reader, args=(ser, inbox, rstop), daemon=True).start()
            try:
                self.serve(ser, inbox)
            except (OSError, serial.SerialException) as e:
                log("serial:", e)
            finally:
                rstop.set()
                try:
                    ser.close()
                except Exception:
                    pass
                self.idle.set()
                self._publish(board="waiting", port=None)
            time.sleep(1)

    def watch(self, seconds):
        """No board: keep the app's view of the agents current for `seconds` (a snapshot at
        once, then on each change and every RESEND_S), sending nothing anywhere."""
        end = time.time() + seconds
        last = self._state.get("snapshot")
        while not (self.stop.is_set() or self.paused.is_set()) and time.time() < end:
            snap = snapshot_or_none(self.bridge, self.health)
            if snap is None:
                self._publish(cmux=self.health.get("err") or "unreachable")
            elif snap != last or self._state["cmux"] != "ok":
                last = snap
                self._publish(cmux="ok", snapshot=snap)
            if self.bridge.wake.wait(min(RESEND_S, max(0.05, end - time.time()))):
                time.sleep(DEBOUNCE_S)
                self.bridge.wake.clear()

    def serve(self, ser, inbox, virtual=False):
        """One deck session: answer the deck, push snapshots. Returns when paused or stopped;
        raises OSError when the deck goes away. virtual: the app's virtual deck window
        (deck_socket.py): same protocol and rules, but it isn't the board, so it leaves the
        board's state (hello, the app's snapshot) alone and keeps going while the board is
        paused for an install."""
        bridge = self.bridge
        last_sent, last_t, need = None, 0.0, True
        was_locked = False
        hello = None if virtual else self._state.get("hello")  # the board's carries over
        last_hey = 0.0  # ask at once (run() also asks on connect; a booting deck can miss it)
        while not (self.stop.is_set() or (self.paused.is_set() and not virtual)):
            if hello is None and time.time() - last_hey >= HEY_S:
                last_hey = time.time()
                ser.write(b'{"t":"hey"}\n')  # a deck still booting missed the first one
            try:
                kind, val = inbox.get(timeout=0.05)
            except queue.Empty:
                kind = None
            if kind == "err":
                raise OSError(val)
            if kind == "log" and self.verbose:
                log("deck:", val[:200])
            locked = self.locked()
            if locked != was_locked:
                log("screen locked: deck shows counts only" if locked else "screen unlocked")
                was_locked, need = locked, True
            if kind == "msg":
                if val.get("t") == "hi":
                    need, hello = True, val
                    if not virtual:
                        self._publish(hello=val)
                elif val.get("t") == "go":
                    ok, why = (False, LOCKED_WHY) if locked else bridge.focus(val)
                    ser.write((json.dumps({"t": "gone", "id": val.get("id"), "ok": ok,
                                           "m": why}) + "\n").encode())
                    need = True
                elif val.get("t") == "r":
                    if locked:  # a press that raced the lock: never answer for you
                        log("refused an answer from the deck: the computer is locked")
                        ok, why = False, LOCKED_WHY
                    else:
                        try:
                            ok, why = bridge.reply(val)
                        except Exception as e:
                            ok, why = None, str(e)[:60]
                        if ok is False:  # the app tells you, with a fix when it knows one
                            self._publish(refused={"rid": val.get("rid"), "why": why,
                                                   "agent": refused_agent(bridge, val),
                                                   "at": time.time()})
                    ser.write((json.dumps({"t": "ack", "rid": val.get("rid"), "ok": ok,
                                           "m": why}) + "\n").encode())
                    need = True
            if bridge.wake.is_set():
                time.sleep(DEBOUNCE_S)
                bridge.wake.clear()
                need = True
            if need or time.time() - last_t > RESEND_S:
                snap = snapshot_or_none(bridge, self.health)
                sent = locked_snapshot(snap) if locked and snap is not None else snap
                if snap is None:  # cmux down / refused: the deck shows "host lost"
                    need, last_t = False, time.time()
                    if not virtual:
                        self._publish(cmux=self.health.get("err") or "unreachable")
                elif sent != last_sent or time.time() - last_t > RESEND_S:
                    data = snapshots.encode(sent)
                    ser.write(data)
                    if virtual:
                        pass  # the board's session (or watch()) keeps the app's view
                    elif sent != last_sent:
                        if self.verbose:
                            log("snapshot", len(data), "B,",
                                sum(len(w["d"]) for w in sent["w"]), "decisions")
                        self._publish(cmux="ok", snapshot=snap)
                    elif self._state["cmux"] != "ok":
                        self._publish(cmux="ok")
                    last_sent, last_t = sent, time.time()
                need = False

    def serve_virtual(self, stop=None):
        """Accept virtual deck windows on deck_socket.socket_path() and serve each one with
        serve(virtual=True) on its own thread. Sets state "virtual" to how many are
        connected. Returns at once; stops with self.stop (or stop)."""
        import deck_socket

        stop = stop or self.stop
        try:
            sock = deck_socket.listen()
        except OSError as e:
            log("virtual deck socket:", e)
            return False
        self._virtual = 0
        lock = threading.Lock()

        def one(conn):
            import approvals

            if not approvals.peer_ok(conn):
                conn.close()
                return
            deck = deck_socket.DeckConn(conn)
            inbox, rstop = queue.Queue(), threading.Event()
            threading.Thread(target=deck_socket.reader, args=(conn, inbox, rstop),
                             daemon=True).start()
            with lock:
                self._virtual += 1
                self._publish(virtual=self._virtual)
            log("virtual deck connected")
            try:
                self.serve(deck, inbox, virtual=True)
            except OSError as e:
                log("virtual deck:", e)
            finally:
                rstop.set()
                deck.close()
                with lock:
                    self._virtual -= 1
                    self._publish(virtual=self._virtual)

        def accept():
            while not stop.is_set():
                try:
                    conn, _ = sock.accept()
                except OSError:  # timeout (0.5 s) or closed
                    continue
                threading.Thread(target=one, args=(conn,), daemon=True).start()
            sock.close()

        threading.Thread(target=accept, name="virtual-decks", daemon=True).start()
        return True

    def deck_ready(self):
        """A deck is there to answer: the board, or a virtual deck window."""
        st = self.state()
        return st["board"] == "connected" or bool(st.get("virtual"))

    def locked(self):
        """The computer's screen is locked (settings.LOCK_SYNC; unknown counts as unlocked)."""
        if not LOCK_SYNC:
            return False
        v = screenlock.locked()
        if v is None and not self._lock_unknown_logged:
            self._lock_unknown_logged = True
            log("screen lock state unknown here: the deck keeps showing content")
        return bool(v)


BACKENDS = ("herdr-app", "herdr", "cmux-app", "cmux-tui")


CMUX_APP = "/Applications/cmux.app"


def backend(env=None, platform=None, cmux_app=None):
    """settings.BACKEND, else the multiplexer the bridge runs in, else the herdr app when its
    core runs, else on Linux herdr or cmux-tui, else on macOS the cmux app (herdr when cmux
    isn't installed). See settings.py."""
    if settings.BACKEND in BACKENDS:
        return settings.BACKEND
    import cmux_tui
    import herdr
    import herdr_core

    env = os.environ if env is None else env
    if env.get("HC_TERMINAL_SOCKET"):
        return "herdr-app"
    if env.get("CMUX_TUI_SOCKET"):
        return "cmux-tui"
    if env.get("HERDR_ENV") == "1" or env.get("HERDR_SOCKET_PATH"):
        return "herdr"
    if herdr_core.available(env):
        return "herdr-app"
    if (platform or sys.platform) != "darwin":
        if herdr.available(env):
            return "herdr"
        if cmux_tui.available(env):
            return "cmux-tui"
    elif herdr.available(env) and not (os.path.exists(CMUX_APP) if cmux_app is None
                                       else cmux_app):
        return "herdr"
    return "cmux-app"


def create(context=True):
    """The bridge for the configured multiplexer (Bridge, cmux_tui.TuiBridge,
    herdr.HerdrBridge or herdr_core.HerdrAppBridge)."""
    which = backend()
    if which == "herdr-app":
        import herdr_core

        return herdr_core.HerdrAppBridge(context=context)
    if which == "herdr":
        import herdr

        return herdr.HerdrBridge(context=context)
    if which == "cmux-tui":
        import cmux_tui

        return cmux_tui.TuiBridge(context=context)
    return Bridge(Cmux(), context=context)


def start_events(bridge, stop):
    if hasattr(bridge, "start"):  # herdr app / herdr / cmux-tui: events + approval socket
        bridge.start(stop)
        return
    threading.Thread(target=event_stream, args=(SOCK, bridge.enqueue_event, stop),
                     daemon=True).start()


def run(args):
    bridge = create(context=not args.no_context)
    log("backend", backend())
    stop = threading.Event()
    start_events(bridge, stop)
    if args.dump:
        health, last = {}, None
        while True:
            bridge.wake.wait(RESEND_S)
            time.sleep(DEBOUNCE_S)
            bridge.wake.clear()
            snap = snapshot_or_none(bridge, health)
            if snap is not None and snap != last:
                print(json.dumps(snap, indent=1 if args.pretty else None), flush=True)
                last = snap
    Service(bridge, port=args.port, verbose=args.verbose).run()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--port", help="serial port (default: settings.PORT, else first USB "
                    "device with VID 2e8a)")
    ap.add_argument("--dump", action="store_true", help="print snapshots instead of using a board")
    ap.add_argument("--pretty", action="store_true", help="with --dump: indent JSON")
    ap.add_argument("--no-context", action="store_true", default=not settings.CONTEXT,
                    help="don't send prompts/replies/tools (settings.CONTEXT = False)")
    ap.add_argument("-v", "--verbose", action="store_true", default=settings.VERBOSE,
                    help="log snapshots and device output (settings.VERBOSE)")
    try:
        run(ap.parse_args())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
