"""cmux-tui backend for the bridge (Linux; docs/kb/cmux.md, "Linux host with cmux-tui").

cmux-tui speaks `cmux.protocol/2` on a per-session Unix socket
($CMUX_TUI_SOCKET, else $XDG_RUNTIME_DIR/cmux-tui-<uid>/<session>.sock). No password: the
socket is 0600 in a 0700 directory. What the bridge uses:

- `session.snapshot`: workspaces, screens, panes, tabs, terminals, agents and notifications
  in one read. Tab -> pane -> screen -> workspace gives the grouping; `agents[].state`
  (working | blocked | idle | done = ended | unknown) the tab's state.
- `session.journal.subscribe` (follow): agent turns and notifications, to wake the bridge
  and to time runs (agent.turn.started / agent.turn.completed).
- No "open": `tab.focus` / `workspace.focus` move only the session's focus, not what an
  attached cmux-tui window shows (docs/kb/cmux.md). Snapshots say `"go": 0`, so the deck
  hides its "open" button, and focus() refuses.

cmux-tui records approval requests but never answers them, and it redacts prompts, tool
input and replies in its journal. Decisions and context therefore come from the agents
themselves through the bridge's local socket (host/approvals.py): the Claude Code hook
(host/agent_hook.py) and the OpenCode plugin (opencode/). The OpenCode reporter's files
carry their terminal id, so its execution state and activity map to tabs directly.
"""

import json
import os
import socket
import sys
import threading
import time
import uuid

import approvals
import models
import session_reports
import settings
import snapshots
import tabs

PROTOCOL = "cmux.protocol/2"
JOURNAL_KINDS = ["agent.*", "notification.*", "workspace.*", "tab.*"]
PERMISSION_MODES = {"once", "deny"}
PLAN_MODES = {"manual", "deny"}
MAX_TEXT = 700


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def socket_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("XDG_RUNTIME_DIR") or "/run/user/{}".format(os.getuid())
    return os.path.join(base, "cmux-tui-{}".format(os.getuid()))


def socket_path(env=None, session=None):
    """settings.SOCKET, else $CMUX_TUI_SOCKET (the bridge runs inside cmux-tui), else the
    named session's socket (settings.SESSION, $CMUX_TUI_SESSION, "main")."""
    env = os.environ if env is None else env
    if settings.SOCKET:
        return settings.SOCKET
    name = session or settings.SESSION or env.get("CMUX_TUI_SESSION")
    if not name and env.get("CMUX_TUI_SOCKET"):
        return env["CMUX_TUI_SOCKET"]
    return os.path.join(socket_dir(env), (name or "main") + ".sock")


def sessions(env=None):
    """Names of the sessions with a socket in socket_dir ("main", ...)."""
    try:
        names = os.listdir(socket_dir(env))
    except OSError:
        return []
    return sorted(n[:-5] for n in names if n.endswith(".sock"))


def available(env=None):
    return os.path.isdir(socket_dir(env)) or bool((env or os.environ).get("CMUX_TUI_SOCKET"))


class ProtocolError(RuntimeError):
    pass


class Client:
    """One request/response connection. Every session operation needs the machine and
    session ids; they are looked up once per connection."""

    def __init__(self, path=None):
        self.path = path or socket_path()
        self.lock = threading.Lock()
        self.f = None
        self.n = 0
        self.sel = None

    def _connect(self):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        s.connect(self.path)
        self.f = s.makefile("rwb")
        self.sel = None
        try:
            self.sel = selectors(self._call)
        except BaseException:
            self.f = None  # e.g. no session yet while cmux-tui starts: reconnect next time
            s.close()
            raise

    def _call(self, op, params=None, mutation=False):
        self.n += 1
        req = {"protocol": PROTOCOL, "type": "request", "id": str(self.n), "operation": op,
               "params": params or {}}
        if mutation:
            req["idempotency_key"] = uuid.uuid4().hex
        self.f.write((json.dumps(req) + "\n").encode())
        self.f.flush()
        line = self.f.readline()
        if not line:
            raise ConnectionError("cmux-tui closed the socket")
        r = json.loads(line)
        if not r.get("ok"):
            err = r.get("error") or {}
            raise ProtocolError("{}: {}".format(op, err.get("message") or err.get("code")))
        return r.get("result")

    def ping(self):
        """Connect and look up the session (raises if cmux-tui doesn't answer)."""
        with self.lock:
            self.f = None
            self._connect()
            return self.sel

    def call(self, op, params=None, mutation=False):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.f is None:
                        self._connect()
                    return self._call(op, dict(self.sel, **(params or {})), mutation)
                except (OSError, ConnectionError, ValueError, TypeError):
                    self.f = None
                    if attempt == 2 or mutation:
                        raise


def selectors(call):
    """{machine, session} of the socket's one local session."""
    machines = call("machine.list") or []
    if not machines:
        raise ProtocolError("cmux-tui lists no machine")
    sessions = call("session.list", {"machine": machines[0]["id"]}) or []
    if not sessions:
        raise ProtocolError("cmux-tui lists no session")
    return {"machine": machines[0]["id"], "session": sessions[0]["id"]}


def journal_stream(path, on_item, stop, kinds=None):
    """Background thread: follow the session journal from its head, reconnect from the last
    cursor (stream_end reason gap), call on_item(item) for each record."""
    cursor = None
    while not stop.is_set():
        try:
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(5)
            s.connect(path)
            f = s.makefile("rwb")
            n = [0]

            def call(op, params=None, f=f, n=n):
                n[0] += 1
                f.write((json.dumps({"protocol": PROTOCOL, "type": "request", "id": str(n[0]),
                                     "operation": op, "params": params or {}}) + "\n").encode())
                f.flush()
                r = json.loads(f.readline())
                if not r.get("ok"):
                    raise ProtocolError("{}: {}".format(op, r.get("error")))
                return r["result"]

            params = dict(selectors(call), stream_id="stream_" + uuid.uuid4().hex,
                          filter={"kinds": kinds or JOURNAL_KINDS, "max_sensitivity": "metadata"})
            if cursor:
                params["cursor"] = cursor
            else:
                params["start"] = "beginning"  # turn times of agents that ran before us
            call("session.journal.subscribe", params)
            s.settimeout(None)
            on_item({"kind": "stream.connected"})
            for line in f:
                if stop.is_set():
                    return
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("type") == "stream_item":
                    cursor = msg.get("cursor") or cursor
                    on_item(msg.get("item") or {})
                elif msg.get("type") == "stream_end":
                    cursor = msg.get("cursor") or cursor
                    break
        except (OSError, ValueError, ProtocolError, KeyError, IndexError, TypeError,
                AttributeError) as e:
            if "cursor" in str(e):
                cursor = None  # expired or from an older session generation
            log("cmux-tui journal:", e)
        stop.wait(2)


def subject(item, kind):
    for s in item.get("subjects") or []:
        if s.get("kind") == kind:
            return s.get("id")
    return None


def _ms(value):
    try:
        return float(value) / 1000.0
    except (TypeError, ValueError):
        return 0.0


class Turns:
    """Per terminal: when the current turn started and the last one ended (journal times)."""

    def __init__(self):
        self.started = {}
        self.finished = {}
        self.prompted = {}

    def on_item(self, item):
        term = subject(item, "terminal")
        if not term:
            return
        t = _ms(item.get("occurred_at_ms")) or time.time()
        kind = item.get("kind")
        if kind == "agent.turn.started":
            self.started[term] = t
            self.prompted[term] = t
            self.finished.pop(term, None)
        elif kind == "agent.turn.completed":
            self.finished[term] = t


class TuiBridge:
    """Same interface as bridge.Bridge: snapshot(), focus(msg), reply(msg), wake,
    plus start(stop) for the journal thread and the approval socket."""

    CAN_FOCUS = False  # cmux-tui 0.1.0: focus doesn't reach an attached window

    def __init__(self, client=None, context=True, server=None):
        self.client = client or Client()
        self.context = context
        self.wake = threading.Event()
        self.turns = Turns()
        self.server = server or approvals.Server(on_change=self.wake.set, ready=lambda: False,
                                                 log=log)
        self.pending = {}  # rid -> (kind, questions) of the last snapshot
        self.shown = {}  # screen id -> (kind, id) of the last snapshot
        self.runs = {}  # terminal -> when the bridge first saw it working
        self.seen_done = {}  # terminal -> finish time we last showed
        self.reports = {}
        self._items = []
        self._items_lock = threading.Lock()

    def start(self, stop):
        threading.Thread(target=journal_stream, args=(self.client.path, self.enqueue, stop),
                         name="cmux-tui journal", daemon=True).start()
        try:
            self.server.start(stop)
        except OSError as e:
            log("approval socket:", e)

    def attach(self, service):
        """Ask the deck only while a board is connected; otherwise hooks fall back to the
        agent's own prompt at once."""
        self.server.ready = lambda: service.state()["board"] == "connected"

    def enqueue(self, item):
        with self._items_lock:
            self._items.append(item)
        self.wake.set()

    def drain(self):
        with self._items_lock:
            items, self._items = self._items, []
        for it in items:
            self.turns.on_item(it)

    # -- snapshot --
    def _reports(self, now):
        """OpenCode reporter files with a terminal id -> {terminal: report}."""
        sessions = session_reports.read(session_reports.DIRECTORY, now)
        bindings = {sid: item["terminal"] for sid, item in sessions.items()
                    if isinstance(item.get("terminal"), str) and item["terminal"]
                    and not item.get("parent")}
        return session_reports.by_surface(sessions, bindings)

    def _state(self, agent, report, unread, now):
        """(state, label, finished_at, run_started) for one agent tab."""
        term = agent["terminal_id"]
        st = agent.get("state")
        if report and report["state"] == "busy" and st != "blocked":
            return tabs.RUN, "{} active sessions".format(report["count"]), 0, report["started"]
        if st == "blocked":
            return tabs.ASK, "needs you", 0, 0
        if st == "working":
            started = self.turns.started.get(term) or self.runs.setdefault(term, now)
            return tabs.RUN, "working", 0, started
        self.runs.pop(term, None)
        if report and report["state"] == "failed":
            return tabs.ERR, "execution failed", report["finished"], 0
        finished = self.turns.finished.get(term) or (report or {}).get("finished") or 0
        if st == "idle" and (unread or finished):
            return tabs.DONE, "your turn", finished or _ms(agent.get("updated_at_ms")), 0
        return tabs.IDLE, "idle" if st == "idle" else "", 0, 0

    def snapshot(self):
        self.drain()
        now = time.time()
        raw = self.client.call("session.snapshot") or {}
        snap = {k: [x for x in raw.get(k) or [] if isinstance(x, dict) and x.get("id")]
                for k in ("workspaces", "screens", "panes", "tabs", "terminals")}
        snap["agents"] = [a for a in raw.get("agents") or [] if isinstance(a, dict)]
        snap["notifications"] = [n for n in raw.get("notifications") or [] if isinstance(n, dict)]
        pending, live = self.server.snapshot()
        self.reports = self._reports(now) if os.path.isdir(session_reports.DIRECTORY) else {}
        hide = [h.lower() for h in settings.HIDE_WORKSPACES]

        screens = {s["id"]: s for s in snap.get("screens", [])}
        panes = {p["id"]: p for p in snap.get("panes", [])}
        terms = {t["id"]: t for t in snap.get("terminals", [])}
        agents = {}
        for a in snap.get("agents", []):  # newest report per terminal wins
            old = agents.get(a.get("terminal_id"))
            if old is None or _ms(a.get("updated_at_ms")) >= _ms(old.get("updated_at_ms")):
                agents[a.get("terminal_id")] = a
        unread = {n.get("terminal_id") for n in snap.get("notifications", [])
                  if n.get("unread")}
        by_ws = {}
        for tab in sorted(snap.get("tabs", []), key=lambda t: t.get("index", 0)):
            if tab.get("content_kind") != "terminal":
                continue
            pane = panes.get(tab.get("pane_id")) or {}
            screen = screens.get(pane.get("screen_id")) or {}
            by_ws.setdefault(screen.get("workspace_id"), []).append(tab)

        decs, self.pending = self._decisions(pending, live, now)
        out = []
        for w in sorted(snap.get("workspaces", []), key=lambda w: w.get("index", 0)):
            name = w.get("name") or "workspace {}".format(w.get("index", 0) + 1)
            if any(h in name.lower() for h in hide):
                continue
            agent_tabs = []
            for tab in by_ws.get(w["id"], []):
                term = tab.get("content_id")
                a = agents.get(term)
                report = self.reports.get(term)
                if (a and a.get("state") != "done") or report or term in decs:
                    agent_tabs.append((tab, terms.get(term) or {}, a, report))
            if not agent_tabs:
                ws_term = next((terms.get(t.get("content_id")) for t in by_ws.get(w["id"], [])),
                               None) or {}
                out.append(self._screen(w["id"], ("ws", w["id"]), name, name, ws_term, None,
                                        (tabs.IDLE, "", 0, 0), {}, [], 1, 0, False))
                continue
            for i, (tab, term, a, report) in enumerate(agent_tabs):
                tid = term.get("id") or tab.get("content_id")
                state = self._state(a or {"terminal_id": tid, "state": "idle"}, report,
                                    tid in unread, now)
                ds = decs.pop(tid, [])
                if ds:
                    state = (tabs.ASK, "needs you", 0, 0)
                act = self._activity(tid, a, report, live) if self.context else {}
                title = tab.get("name") or term.get("title") or name
                out.append(self._screen(w["id"], ("tab", tab["id"]), name, title, term, a,
                                        state, act, ds, len(agent_tabs), i,
                                        state[0] == tabs.DONE and tid not in unread))
        return self._finish(out, decs)

    def _finish(self, out, decs):
        """Add an "Other" screen for decisions without a tab, order, fit, remember targets."""
        left = [d for v in decs.values() for d in v][:settings.MAX_DECISIONS]
        if left:
            out.append({"id": "?", "wid": "?", "wn": "Other", "n": "Other", "s": tabs.ASK,
                        "p": "needs you", "a": "", "mo": "", "d": left, "ti": 0, "tn": 1,
                        "fin": -1, "u": "", "us": [], "m": "", "t": "", "age": ""})
        rank = {tabs.ASK: 0, tabs.ERR: 1, tabs.DONE: 2, tabs.RUN: 3, tabs.LOST: 4}
        first = {}
        for i, sc in enumerate(out):
            r = rank.get(sc["s"], 3)
            f = first.get(sc["wid"])
            first[sc["wid"]] = (min(f[0], r), f[1]) if f else (r, i)
        out.sort(key=lambda sc: (first[sc["wid"]], sc["ti"]))
        targets = {sc["id"]: sc.pop("_go") for sc in out if "_go" in sc}
        snap = {"t": "s", "w": out[:settings.MAX_SCREENS]}
        if not self.CAN_FOCUS:
            snap["go"] = 0  # the deck hides "open"
        result = snapshots.fit(snap)
        shown = {d["r"] for w in result["w"] for d in w["d"]}
        self.pending = {rid: v for rid, v in self.pending.items() if rid in shown}
        self.shown = {sc["id"]: targets[sc["id"]] for sc in result["w"] if sc["id"] in targets}
        return result

    def _activity(self, term, agent, report, live):
        """Prompt / tool / reply for a tab: the hook's (Claude) or the OpenCode reporter's,
        whichever is newer."""
        a = live.get(term) or {}
        rep = report.get("deck") if report else None
        if rep and (not a or rep.get("at", 0) >= a.get("at", 0)):
            a = rep
        name = ((agent or {}).get("extra") or {}).get("agent")
        if a and name and a.get("a") and a["a"] != name:
            return {}  # left over from another agent in this terminal
        return a

    def _place(self, req):
        """The terminal a request belongs to: the one its hook or plugin reported."""
        return req["terminal"]

    def _decisions(self, pending, live, now):
        decs, known = {}, {}
        for rid, p in sorted(pending.items(), key=lambda kv: kv[1].created):
            req = p.req
            left = p.left(now)
            if left <= 0 or p.answered:
                continue
            where = self._place(req)
            d = {"r": rid, "k": req["kind"], "a": snap_text(req["agent"], 12), "left": left}
            act = live.get(where) or {}
            if act.get("m") or act.get("u"):
                d["c"] = snap_text(act.get("m") or "you: " + act["u"], 240)
            if req["kind"] == "p":
                d["h"] = snap_text(req["tool"], 18)
                d["x"] = snap_text(req["text"], MAX_TEXT)
                known[rid] = ("p", None)
            elif req["kind"] == "x":
                d["h"] = "Plan"
                d["x"] = snap_text(req["text"], MAX_TEXT)
                known[rid] = ("x", None)
            else:
                qs = req["questions"]
                d["q"] = [{"h": snap_text(q["header"], 16), "p": snap_text(q["prompt"], 200),
                           "m": q["multi_select"],
                           "o": [snap_text(o["label"], 40) for o in q["options"]][:6]}
                          for q in qs]
                known[rid] = ("q", qs)
            decs.setdefault(where or "?", []).append(d)
        for v in decs.values():
            v.sort(key=lambda d: d["left"])
            del v[settings.MAX_DECISIONS:]
        return decs, known

    def _screen(self, wid, go, wname, title, term, agent, state, a, ds, n_tabs, tab_i, seen):
        st, label, finished, started = state
        name = ((agent or {}).get("extra") or {}).get("agent") or a.get("a") or ""
        if agent and agent.get("state") == "done":
            name = ""
        mdl = ""
        if settings.SHOW_MODEL and name and term.get("cwd"):
            mdl = models.short(models.model(name, term["cwd"]))
        now = time.time()
        at = a.get("at")
        sid = go[1]
        return {"id": sid, "wid": wid, "wn": snap_text(wname, 40), "n": snap_text(title, 40),
                "s": st, "p": snap_text(label, 36), "a": snap_text(name, 10),
                "mo": snap_text(mdl, 20), "d": ds, "ti": tab_i, "tn": n_tabs,
                "fin": int(now - finished) if finished else -1,
                "rs": int(max(0, now - started)) if st == tabs.RUN and started else -1,
                "fid": int(finished * 1000) if finished else 0,
                "sn": 1 if seen else 0,
                "u": snap_text(a.get("u"), 160),
                "us": [snap_text(u, 120) for u in a.get("us", [])][-settings.PROMPTS:],
                "m": snap_text(a.get("m"), 400),
                "t": snap_text(a.get("t"), 60) if st == tabs.RUN else "",
                "age": _ago(now - at) if at else "", "_go": go}

    # -- open a tab --
    def focus(self, msg):
        return False, "cmux-tui can't switch your window"

    # -- replies --
    def reply(self, msg):
        rid, kind = msg.get("rid"), msg.get("k")
        known = self.pending.get(rid)
        if not known or known[0] != kind:
            return False, "not pending"
        p = self.server.get(rid)
        if p is None:
            return False, "not pending"
        if kind in ("p", "x"):
            mode = msg.get("a")
            if mode not in (PERMISSION_MODES if kind == "p" else PLAN_MODES):
                return False, "mode"
            answer = {"a": mode}
        else:
            qs = known[1]
            sel = msg.get("oi")
            if not isinstance(sel, list) or not qs or len(sel) != len(qs):
                return False, "answers"
            labels = []
            for q, picked in zip(qs, sel, strict=True):
                options = q["options"][:6]
                if (not isinstance(picked, list) or not picked
                        or any(type(i) is not int or not 0 <= i < len(options) for i in picked)
                        or len(set(picked)) != len(picked)
                        or (len(picked) > 1 and not q["multi_select"])):
                    return False, "option"
                labels.append([options[i]["label"] for i in picked])
            answer = {"labels": labels, "oi": sel}
        ok = p.deliver(answer)
        self.pending.pop(rid, None)
        self.wake.set()
        if ok is None:
            return None, "delivery not confirmed"
        if not ok:
            why = getattr(p, "why", "")
            log("request {} not delivered: {}".format(rid, why or "the hook gave no reason"))
            return False, snap_text(why, 60) if why else "not delivered"
        return True, ""


def snap_text(s, limit):
    from bridge import ascii_text

    return ascii_text(s, limit)


def _ago(s):
    s = int(s)
    if s < 60:
        return "now"
    if s < 3600:
        return "{}m ago".format(s // 60)
    if s < 86400:
        return "{}h ago".format(s // 3600)
    return "{}d ago".format(s // 86400)
