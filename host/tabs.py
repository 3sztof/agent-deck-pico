"""Per-tab agent state for agent-deck (host side).

A cmux workspace has tabs ("surfaces"); each can run its own agent. cmux reports a tab's state
in three places, and this module merges them into one state per tab:

1. Status pills: `sidebar.metadata.updated` events, `set_status <agent> <label> --panel=<surface>`
   (pi, OpenCode, Codex...). Labels seen: Running, Idle, "<x> needs input".
2. Program status (OSC 7501): `program_status.changed` events per surface, records with a state
   working | blocked | question | done | idle | error (omp, Claude Code). `prompt_start`,
   `transient_drop`, `dismissed`, `removed`, `clear` drop the surface's records.
3. Hook sessions: `~/.cmuxterm/<agent>-hook-sessions.json` maps agent session id -> surface,
   with a lifecycle (running | idle | needsInput). Feed items carry
   `workstream_id = cmux-feed-v1:<b64 agent>:<b64 session id>`, which this decodes to find a
   decision's tab.

Agents report "working" in two ways (docs/kb/cmux.md, 2026-11-27):
- omp sends `prompt_start` + `working` every 1-5 s while a turn runs and may go quiet at the
  end without a `done`. Such a "pulsing" tab whose `working` is older than
  settings.STALE_WORKING_S counts as finished.
- OpenCode (and the rest) send one `working` per turn and a `clear` + `idle` at its end. Their
  `working` never goes stale: a turn can be silent for minutes. A status pill or hook
  lifecycle saying idle doesn't override it either (a subagent's Stop sets "opencode Idle"
  while the parent session still works).
"""

import base64
import calendar
import glob
import json
import os
import subprocess
import time

import session_reports

HOME = os.path.expanduser("~")

# Effective tab states, most urgent first.
ASK, RUN, DONE, IDLE = "ask", "run", "done", "idle"
ERR = "err"  # the agent's run failed (optional OpenCode reporter)
LOST = "lost"  # the reporter for a busy session stopped: real state unknown
_RANK = {ASK: 0, ERR: 1, RUN: 2, DONE: 3, LOST: 4, IDLE: 5}
# omp sends each `prompt_start` within ~50 ms of its `working` report.
PULSE_S = 1.0
# A finish is stamped at the snapshot that noticed it, ~2 s (snapshot time) after the
# agent's Stop and the "already read" notification cmux creates when you're in the tab.
SEEN_SLACK_S = 5.0
# A run without a prompt counts as a task (DONE card) only from this long. Seen
# 2026-11-27: codex boot / restart = 4 s of "working" with no prompt; prompted turns as
# short as 2 s. The prompt can arrive a bit before cmux reports "working".
MIN_TASK_S = 8.0
PROMPT_SLACK_S = 30.0


def decode_workstream(ws_id):
    """'cmux-feed-v1:<b64 agent>:<b64 session>' -> (agent, session) or (None, None)."""
    try:
        _, a, s = ws_id.split(":", 2)
        return base64.b64decode(a).decode(), base64.b64decode(s).decode()
    except (ValueError, AttributeError, UnicodeDecodeError):
        return None, None


class Tab:
    __slots__ = ("sid", "wid", "agent", "agent_t", "pill", "pill_t", "ps", "ps_t", "ps_app",
                 "life", "life_t", "session", "finished_at", "seen_run", "pulse_t", "seen_t",
                 "prompt_t", "run_t", "quiet", "active", "closed_t")

    def __init__(self, sid, wid):
        self.sid, self.wid = sid, wid
        self.agent, self.agent_t = "", 0.0  # agent name and when that source said so
        self.pill, self.pill_t = "", 0.0  # status-pill label, when it was set
        self.ps, self.ps_t = "", 0.0  # most urgent program_status state, last report time
        self.ps_app = ""  # app named by cmux's program_status line (omp, claude-code)
        self.life, self.life_t = "", 0.0  # hook-session lifecycle, its updatedAt
        self.session = ""
        self.finished_at = 0.0  # when the tab last went RUN -> not RUN
        self.seen_run = False
        self.pulse_t = 0.0  # last program_status `prompt_start` (omp-style pulsing)
        self.seen_t = 0.0  # last time you looked at this tab in cmux (notification read...)
        self.prompt_t = 0.0  # last prompt you sent here (hook or cmux's prompt event)
        self.run_t = 0.0  # when the current / last run began
        self.quiet = False  # the last run wasn't a task (agent booting): no "your turn"
        self.active = False  # stays true while the run temporarily waits for input
        self.closed_t = 0.0  # when the bridge saw this tab's agent process gone

    def closed(self):
        """The agent process exited and nothing reported since (a new agent would)."""
        return bool(self.closed_t) and max(self.ps_t, self.pill_t) < self.closed_t

    def seen(self):
        """You looked at the tab in cmux since it finished. The finish is stamped when the
        bridge noticed it (up to a snapshot later than the agent's Stop), so allow a bit."""
        return bool(self.finished_at) and self.seen_t >= self.finished_at - SEEN_SLACK_S

    def pulsing(self):
        """True when the latest program_status report came with a `prompt_start` (omp)."""
        return bool(self.pulse_t) and abs(self.ps_t - self.pulse_t) < PULSE_S

    def name(self):
        """The agent in this tab now: whichever source spoke last. A tab can host several
        agents over time (seen: a `pi -p` run left a pi pill on omp's tab)."""
        if self.closed():
            return ""
        if self.ps_app and self.ps_t >= max(self.pill_t, self.life_t):
            return self.ps_app
        return self.agent


class Tabs:
    def __init__(self, stale_s):
        self.stale_s = stale_s
        self.tabs = {}  # surface id -> Tab
        self.session_tab = {}  # agent session id -> surface id
        self.last_state = {}  # surface id -> effective state at the last snapshot
        self.primed = False  # a snapshot ran: later RUN starts are seen as they happen
        self.reports = {}  # surface -> aggregate execution state of its sessions
        self.report_lost = set()

    def tab(self, sid, wid):
        t = self.tabs.get(sid)
        if t is None:
            t = self.tabs[sid] = Tab(sid, wid)
        if wid:
            t.wid = wid
        return t

    # -- events (bridge event thread) --
    def on_event(self, evt, now=None):
        # Event time, not arrival time: the stream replays retained history on connect, and
        # an old "working" stamped now would look fresh.
        now = now or _event_time(evt) or time.time()
        self._apply_event(evt, now)
        p = evt.get("payload") or {}
        if evt.get("name") == "program_status.changed" and not p.get("records") and \
                p.get("event") in ("prompt_start", "clear", "transient_drop", "removed",
                                  "dismissed"):
            return  # transient record churn, not an execution boundary
        if self.primed:
            for t in self.tabs.values():
                self._track(t, now)

    def _apply_event(self, evt, now):
        name = evt.get("name") or ""
        p = evt.get("payload") or {}
        if name == "program_status.changed":
            sid = evt.get("surface_id")
            if not sid:
                return
            t = self.tab(sid, evt.get("workspace_id"))
            states = [r.get("state") for r in p.get("records") or [] if r.get("state")]
            if p.get("event") == "prompt_start":
                t.pulse_t = now
            if p.get("event") in ("prompt_start", "transient_drop", "dismissed", "removed",
                                  "clear") and not states:
                t.ps = ""
            elif states:
                order = ("blocked", "question", "error", "working", "done", "idle")
                t.ps = min(states, key=lambda s: order.index(s) if s in order else 9)
                t.ps_t = now
        elif name == "sidebar.metadata.updated" and p.get("command") == "set_status":
            args = p.get("args") or ""
            sid = _flag(args, "--panel")
            if not sid:
                return
            t = self.tab(sid, _flag(args, "--tab"))
            words = args.split(" --", 1)[0].split(" ", 1)
            t.agent, t.agent_t = words[0], now
            t.pill, t.pill_t = (words[1] if len(words) > 1 else ""), now
        elif name.startswith("notification.") or name == "surface.focused":
            self._on_seen(evt, name, p, now)
        elif name == "workspace.prompt.submitted":
            self._on_prompt(evt.get("surface_id"), evt.get("workspace_id"), now)
        elif evt.get("category") == "agent" and not p.get("surface_id"):
            if name == "agent.hook.UserPromptSubmit":  # codex: often no surface, only workspace
                self._on_prompt(None, evt.get("workspace_id") or p.get("workspace_id"), now)
        elif evt.get("category") == "agent" and p.get("surface_id"):
            sid = p["surface_id"]
            t = self.tab(sid, evt.get("workspace_id") or p.get("workspace_id"))
            if name == "agent.hook.UserPromptSubmit":
                t.prompt_t = now
            if p.get("_source"):
                t.agent, t.agent_t = p["_source"], now
            _, sess = decode_workstream(p.get("session_id") or "")
            if sess:
                t.session = sess
                self.session_tab[sess] = sid

    def _on_prompt(self, sid, wid, now):
        """You sent a prompt: to one tab, or (no surface given) somewhere in the workspace."""
        if sid:
            self.tab(sid, wid).prompt_t = now
        elif wid:
            for t in self.tabs.values():
                if t.wid == wid:
                    t.prompt_t = now

    def _on_seen(self, evt, name, p, now):
        """You looked at a tab in cmux: its notification was read / cleared / removed, it
        was created already read (you were in the tab), or the tab got focus."""
        if name == "notification.created" and not p.get("is_read"):
            return
        if name not in ("notification.read", "notification.cleared", "notification.removed",
                        "notification.created", "surface.focused"):
            return
        sid, wid = evt.get("surface_id"), evt.get("workspace_id")
        if sid:
            self.tab(sid, wid).seen_t = now
        elif wid and name == "notification.cleared":  # cleared for the whole workspace
            for t in self.tabs.values():
                if t.wid == wid:
                    t.seen_t = now

    def load_sessions(self, alive=None, now=None):
        """Hook-session files: session -> surface, agent and lifecycle per surface. A tab
        whose newest session's process is gone counts as closed: cmux sends nothing when
        you quit an agent (seen 2026-11-27: codex quit, its session still said running)."""
        newest = {}  # surface -> (updatedAt, pid, pid start)
        for f in glob.glob(os.path.join(HOME, ".cmuxterm", "*-hook-sessions.json")):
            agent = os.path.basename(f).split("-hook-sessions")[0]
            try:
                with open(f) as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            for sess, v in (data.get("sessions") or {}).items():
                sid = v.get("surfaceId")
                if not sid:
                    continue
                t = self.tab(sid, v.get("workspaceId"))
                up = float(v.get("updatedAt") or 0)
                if up >= t.life_t:  # newest session on this surface wins
                    t.life, t.life_t = (v.get("agentLifecycle") or v.get("runtimeStatus")
                                        or ""), up
                    if up >= t.agent_t:
                        t.agent, t.agent_t = agent, up
                    t.session = sess
                self.session_tab[sess] = sid
                if up >= newest.get(sid, (-1,))[0]:
                    newest[sid] = (up, v.get("pid"), v.get("pidStartSeconds"))
        procs = [(p, s) for _, p, s in newest.values() if isinstance(p, int) and p > 0]
        live = (alive or processes_alive)(procs)
        now = now or time.time()
        for sid, (_, pid, start) in newest.items():
            t = self.tabs[sid]
            if (pid, start) in live or not isinstance(pid, int) or pid <= 0:
                t.closed_t = 0.0
            elif not t.closed_t:
                t.closed_t = now

    def load_reports(self, directory=session_reports.DIRECTORY, now=None):
        now = now or time.time()
        reports = session_reports.by_surface(session_reports.read(directory, now), self.session_tab)
        self.report_lost.update(set(self.reports) - set(reports))
        self.report_lost.difference_update(reports)
        self.reports = reports
        for sid in reports:
            t = self.tab(sid, None)
            if not t.agent:
                t.agent = "opencode"

    def activity_for(self, sid):
        """Prompt / tool / reply for a tab from the OpenCode reporter ({} without one).
        Same keys as bridge._activity: a (agent), at (unix s), u, us, t, m."""
        report = self.reports.get(sid)
        return dict(report["deck"]) if report and report.get("deck") else {}

    def set_program_app(self, wid, app):
        """cmux's v1 status line `program_status=<app> · <label>` names the app behind a
        workspace's program_status records; give it to that workspace's reporting tabs."""
        for t in self.tabs.values():
            if t.wid == wid and t.ps_t:
                t.ps_app = app

    def surface_for(self, workstream_id):
        _, sess = decode_workstream(workstream_id or "")
        return self.session_tab.get(sess) if sess else None

    # -- state --
    def state(self, t, now=None):
        """Effective state of one tab and a short label, from its NEWEST signal: program
        status (omp, Claude, OpenCode), status pill (pi, OpenCode) or hook-session lifecycle.
        A live program_status `working` wins over newer idle pills / lifecycles."""
        now = now or time.time()
        if t.closed():
            return IDLE, "closed"
        report = self.reports.get(t.sid)
        # A new agent in the same terminal supersedes OpenCode's old session bindings.
        if t.agent and t.agent != "opencode" and (
                not report or t.agent_t > report["updated"]):
            report = None
            self.report_lost.discard(t.sid)
        if report:
            if report["state"] == "busy":
                return (ASK, "needs you") if self._asks(t) else (
                    RUN, "{} active sessions".format(report["count"]))
            if report["state"] == "failed":
                return ERR, "execution failed"
            if report["state"] == "succeeded":
                return DONE, "your turn"
            return IDLE, "interrupted"
        if t.sid in self.report_lost:
            return LOST, "status unavailable"
        newest = max(t.ps_t, t.pill_t, t.life_t)
        if not newest:
            return IDLE, ""
        ps = t.ps
        if ps == "working" and t.pulsing() and now - t.ps_t > self.stale_s:
            ps = "done"  # omp: no refresh for a while = the turn ended
        if ps == "working" and t.ps_t != newest and not self._asks(t):
            return RUN, "working"
        if t.ps_t == newest:
            if ps in ("blocked", "question"):
                return ASK, "needs you"
            if ps == "working":
                return RUN, "working"
            return (DONE, "your turn") if t.seen_run else (IDLE, "idle")
        if t.pill_t == newest:
            pill = t.pill.lower()
            if _pill_asks(pill):
                return ASK, "needs you"
            if pill.startswith(("running", "working", "thinking")):
                return RUN, "working"
            return (DONE, "your turn") if t.seen_run else (IDLE, "idle")
        if t.life == "needsInput":
            return ASK, "needs you"
        if t.life == "running":
            return RUN, "working"
        return (DONE, "your turn") if t.seen_run else (IDLE, "idle")

    @staticmethod
    def _asks(t):
        """A newer pill or lifecycle than program_status says the agent needs you."""
        if t.pill_t > t.ps_t and _pill_asks(t.pill.lower()):
            return True
        return t.life_t > t.ps_t and t.life == "needsInput"

    def run_started(self, sid):
        """Unix time the tab's current run began, 0 if unknown (it was already running when
        the bridge started)."""
        report = self.reports.get(sid)
        if report and report["state"] == "busy":
            return report["started"]
        t = self.tabs.get(sid)
        return t.run_t if t else 0.0

    def snapshot_states(self, now=None):
        """{surface: (state, label, finished_at)}; tracks RUN -> DONE transitions. A run
        only ends in "your turn" when it was a task: you sent a prompt for it, or it ran
        MIN_TASK_S. Agents booting (codex: idle -> working -> idle in ~4 s) aren't."""
        now = now or time.time()
        out = {}
        for sid, t in self.tabs.items():
            st, label = self._track(t, now)
            out[sid] = (st, label, t.finished_at)
        self.primed = True
        return out

    def _track(self, t, now):
        """Record transitions on events, not just periodic USB snapshots."""
        st, label = self.state(t, now)
        report = self.reports.get(t.sid)
        if report and st == DONE:
            t.active, t.quiet, t.seen_run = False, False, True
            t.finished_at = report["finished"]
        elif report and st == IDLE:
            t.active, t.quiet, t.seen_run = False, True, False
            t.finished_at = 0.0
        if st == RUN:
            if not t.active:
                t.run_t = now if self.primed else 0.0
                t.quiet = False
                t.finished_at = 0.0
            t.active = t.seen_run = True
        elif t.active and st in (DONE, IDLE):
            t.active = False
            if t.prompt_t >= t.run_t - PROMPT_SLACK_S or now - t.run_t >= MIN_TASK_S:
                t.finished_at = now
                st, label = DONE, "your turn"
            else:
                t.quiet = True
        if t.quiet and st == DONE:
            st, label = IDLE, "idle"
        self.last_state[t.sid] = st
        return st, label


def processes_alive(procs):
    """{(pid, start)} of the given (pid, unix start seconds) pairs still running. The start
    time guards against a reused pid; `ps` reports it to the second, in local time."""
    if not procs:
        return set()
    pids = ",".join(str(p) for p, _ in procs)
    try:
        out = subprocess.run(["ps", "-o", "pid=,lstart=", "-p", pids], capture_output=True,
                             text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return set(procs)  # can't tell: don't hide agents
    started = {}
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            try:
                started[int(parts[0])] = time.mktime(time.strptime(parts[1].strip(),
                                                                   "%a %b %d %H:%M:%S %Y"))
            except ValueError:
                started[int(parts[0])] = None
    return {(p, s) for p, s in procs if p in started and (
        started[p] is None or not isinstance(s, (int, float)) or abs(started[p] - s) <= 2)}


def _event_time(evt):
    """occurred_at '2026-11-27T09:05:13.421Z' -> unix seconds (float), 0 if missing."""
    ts = evt.get("occurred_at") or ""
    try:
        base = calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0.0
    frac = ts[19:].rstrip("Z")
    return base + (float(frac) if frac.startswith(".") and frac[1:].isdigit() else 0.0)


def _pill_asks(pill):
    return "needs" in pill or "input" in pill or "permission" in pill


def worst(states):
    return min(states, key=lambda s: _RANK.get(s, 9)) if states else IDLE


def _flag(args, name):
    i = args.find(name + "=")
    if i < 0:
        return ""
    return args[i + len(name) + 1:].split(" ", 1)[0]
