"""agent-deck: a USB status screen for coding agents running in cmux.

The host bridge (host/bridge.py, `make deck`) sends a snapshot of cmux's
workspaces, agent status and pending Feed decisions over USB serial (link.py). The deck
shows an overview plus one screen per agent tab. Default portrait buttons (NAV_BUTTONS =
"bottom"; the roles follow the pairs, so "top" swaps them):

    A       previous screen (wraps); hold: the overview
    B       next screen (wraps); hold: keep going
    with a request on screen:
      Y     HOLD to allow once / approve plan (HOLD_MS, a bar fills); tap to pick an answer
      X     deny / deny plan / move to the next answer
    without one:
      X     open the tab in cmux (the bridge focuses and flashes it); hidden when the
            host says it can't ("go": 0, cmux-tui)
      Y     scroll the agent's last reply, back to the top after the end

The deck can only answer request ids the host listed; the host only forwards safe modes
(once, deny, plan with manual edits, listed answers). While the computer is locked the host
sends only counts ("lk": 1, "n"): the deck shows a lock screen and ignores every button.
Every option is in config.py and documented in docs/configuration.md.

Frames: a full render (backdrop, screen, chrome) happens only when something changed; in
between the theme animates the background in cells the UI doesn't cover (gfx.mask) at FPS,
and the pet is redrawn at PET_FPS. The push (display.update, 19.5 ms) caps FPS at ~50.
"""

import gc
import sys
import time

import config
import gfx
import link
import theme as themes
from deck_state import (
    Completion,
    Decision,
    Hold,
    Pet,
    Replies,
    led_colour,
    most_urgent,
    next_pick,
    overview_rows,
)
from gfx import H, W
from hardware import (
    ACT_LABELS,
    NAV_LABELS,
    NAV_ON_TOP,
    act_left,
    act_right,
    display,
    led,
    nav_next,
    nav_prev,
)


def opt(name, default):
    return getattr(config, name, default)


try:  # written at deploy time (Makefile stage / the menu bar app): hash of the deployed code
    from deck_version import VERSION as DECK_VERSION
except ImportError:
    DECK_VERSION = ""


HOST_TIMEOUT_MS = opt("HOST_TIMEOUT_S", 15) * 1000
ARM_MS = opt("ARM_MS", 700)
HOLD_MS = opt("HOLD_MS", 600)
JUMP = opt("JUMP_TO_DECISION", True)
ANIMATE = opt("ANIMATE", True)
FPS = max(1, opt("FPS", 60))
FRAME_MS = 1000 // FPS
PET_MS = 1000 // max(1, opt("PET_FPS", 4))
POPUP_MS = opt("POPUP_MS", 1500)
REPLY_TIMEOUT_MS = opt("REPLY_TIMEOUT_S", 10) * 1000
# An agent finishing its turn ("your turn"): card, jump, green LED. host/settings.py
# STALE_WORKING_S decides when a silent agent (omp) counts as finished.
DONE_CARD = opt("DONE_CARD", True)
DONE_CARD_MS = opt("DONE_CARD_MS", 2500)
DONE_JUMP = opt("DONE_JUMP", True)
DONE_LED = opt("DONE_LED", True)
MEM_LOG_S = opt("MEM_LOG_S", 0)  # debugging: print free heap every N s
# The theme's pet: its own screen after the tabs (X feeds, Y plays; finished turns are
# treats), and on the overview below the rows when there's room, in the mood of the most
# urgent state.
PET_SCREEN = opt("PET_SCREEN", True)
PET_ON_OVERVIEW = opt("PET_ON_OVERVIEW", True)
DONE_FRESH_S = 60  # a tab that finished this recently still counts as new after a reconnect
SHOW_CONTEXT = opt("SHOW_CONTEXT", True)
SHOW_IDLE = opt("SHOW_IDLE_WORKSPACES", True)
BOOT_MIN_MS = opt("BOOT_MIN_MS", 1500) if opt("BOOT_SCREEN", True) else 0
LED_ON = opt("LED", True)
LED_LEVEL = opt("LED_BRIGHTNESS", 40)
BACKLIGHT = opt("BACKLIGHT", 1.0)
DIM_AFTER_MS = opt("DIM_AFTER_S", 0) * 1000
LED_WORKING = opt("LED_WORKING", True)
LED_HOST_LOST = opt("LED_HOST_LOST", True)
DONE_BREATHE_MS = opt("DONE_BREATHE_MS", 3000)  # an unseen finish breathes; 0 = steady
JUMP_IDLE_MS = opt("DONE_JUMP_IDLE_S", 30) * 1000
NAV_HOLD_MS = 500  # hold A this long for the overview, B to keep stepping
DIM_LEVEL = opt("DIM_LEVEL", 0.25)

T = themes.load(opt("THEME", "matrix_hacker"), FPS)
# The nav row (screen dots, <X Y>) sits by the nav buttons, the action chips by the others.
if NAV_ON_TOP:
    TOP, FOOT = 16, H - 26  # content starts below the nav row, ends above the action row
    NAV_Y, ACT_Y = 0, FOOT + 4
else:
    # The nav row's 12 px text ends 3 px above the edge: the crt frame covers the last rows.
    TOP, FOOT = 26, H - 18
    NAV_Y, ACT_Y = FOOT, 4
# Text sizes (gfx): 1 = 6x12 labels, chips, hints; 2 = 8x16. TEXT is the size of what you
# read: replies, prompts, requests, answers (BIG_TEXT = False: 6x12, more on a screen).
TEXT = 2 if opt("BIG_TEXT", True) else 1
LINE = gfx.height(TEXT) + 1
SMALL = gfx.height(1) + 1  # 13
STATE_TEXT = {"ask": "NEEDS YOU", "run": "WORKING", "done": "YOUR TURN", "idle": "IDLE",
              "err": "FAILED", "lost": "NO STATUS"}
KIND_VERB = {"p": "wants to run", "q": "asks", "x": "has a plan"}


def prepare_decision(raw, now):
    """Add display-only wrapped text to the request's state."""
    d = Decision(raw, now)
    d.body = gfx.wrap(raw.get("x", ""), W - 22, TEXT, 14 if d.kind != "q" else 4)
    d.ctx_lines = gfx.wrap(d.ctx, W - 22, 1, 3) if SHOW_CONTEXT and d.ctx else []
    for q in d.qs:
        q["pl"] = gfx.wrap(q.get("p", ""), W - 22, TEXT, 3)
    return d


workspaces = []
decisions = {}
screens = [None]  # None = overview, else a workspace dict
cur = 0
dirty = True
frame = 0  # pet/decor frame (PET_FPS)
tick = 0  # background frame (FPS)
last_host = None
ever_host = False
host_note = ""
note_at = 0
NOTE_MS = 60000  # a failed reply's note stays this long (or until a press)
overflow_note = ""
can_open = True  # the host can bring a tab to the front (snapshot "go", default yes)
boot_until = None
last_input = 0  # last button press (DONE jumps wait for JUMP_IDLE_MS after it)
last_wake = 0  # last press or event worth a bright screen (dimming counts from here)
asking = set()  # tabs whose agent waits in its terminal, to wake the screen once each
pick_id = None  # overview: the highlighted row's tab id (X moves it, Y opens it)
dimmed = False
popup = None  # (text, pen, sub, until_ms)
replies = Replies()
completion = Completion()
# The drawing layer only reads these; Completion owns their mutations.
done_new = completion.new
next_hold = Hold(NAV_HOLD_MS, 300)  # B: tap next, hold repeats
prev_hold = Hold(NAV_HOLD_MS, 0)  # A: tap previous, hold the overview (once per press)
# Deny / open fire once per press: a held X would send repeated opens. Scroll (Y) keeps
# auto-repeat.
act_left.repeat_time = 0
locked = False  # the computer's screen is locked (snapshot "lk"): lock screen, no buttons
lock_n = (0, 0, 0, 0)  # while locked: requests, working, unseen finishes, unseen failures
led_rgb = None  # last colour commanded, so the loop only writes changes
hold_t0 = None  # ticks_ms when B went down on a holdable decision
hold_d = None  # the decision that hold is for (a jump to a new one cancels it)
hold_box = None  # (x, y, w) of the hold bar drawn by chrome
scroll = {}  # workspace id -> first visible line of the agent's reply
reply_box: tuple = ()  # (x, y, w, h, lines, first, rows) of the scrollable reply on screen
timer_box: tuple = ()  # (y, d) where the decision countdown + bar are drawn
heal_at = None  # glitch tears: re-render at this tick
pet = Pet(time.ticks_ms())
PET = {"id": "~pet", "wid": "~pet", "n": "pet", "wn": "pet", "s": "idle", "d": [], "pet": 1}
pet_redraw_at = None  # a feed/play reaction ends: re-render then


def apply(snap):
    """Install a host snapshot: one screen per agent tab (w["id"] = tab, w["wid"] = its
    workspace). Keeps the current screen, jumps to new decisions and to tabs that just
    finished, and tracks which finished tabs you haven't looked at yet (done_new)."""
    global workspaces, screens, cur, dirty, ever_host, overflow_note, asking, can_open
    now = time.ticks_ms()
    ever_host = True
    if lock(snap):
        return
    can_open = snap.get("go", 1) != 0
    omitted = sum(w.get("om", 0) for w in snap.get("w", ()))
    overflow_note = "more in cmux" if snap.get("more") else (
        "{} requests in cmux".format(omitted) if omitted else "")
    keep = screens[cur]["id"] if screens[cur] else None
    old = set(decisions)
    seen = set()
    shown = []
    finished_now = completion.update(snap.get("w", ()), DONE_FRESH_S)
    if finished_now:
        pet.treat(now, len(finished_now))
    for w in snap.get("w", ()):
        ds = []
        for d in w.get("d", ()):
            seen.add(d["r"])
            if d["r"] not in decisions:
                decisions[d["r"]] = prepare_decision(d, now)
            ds.append(decisions[d["r"]])
        w["d"] = ds
        w["n"] = w.get("n") or "?"
        w["wn"] = w.get("wn") or w["n"]
        w["wid"] = w.get("wid") or w["id"]
        many = w.get("tn", 1) > 1
        # Header: workspace name, then the tab title (the task) when it says something else:
        # several tabs, or a workspace named after its folder (herdr app).
        titled = many or w["n"] != w["wn"]
        w["nl"] = gfx.wrap(w["wn"], W - 16, 2, 1 if titled else 2)
        w["tl"] = gfx.fit(w["n"], W - (76 if many else 20)) if titled else ""  # "tab 1/2"
        w["ul"] = gfx.wrap(w.get("u", ""), W - 40, TEXT, 2) if SHOW_CONTEXT else []
        # working screen: latest prompts, older ones get 1 line, the newest up to 4
        us = (w.get("us") or []) if SHOW_CONTEXT else []
        w["usl"] = [gfx.wrap(u, W - 28, TEXT, 4 if i == len(us) - 1 else 1)
                    for i, u in enumerate(us) if u]
        w.pop("us", None)
        w["ml"] = gfx.wrap(w.get("m", ""), W - 20, TEXT, 60) if SHOW_CONTEXT else []
        if SHOW_IDLE or w.get("s") != "idle" or ds:
            shown.append(w)
    for rid in list(decisions):
        if rid not in seen:
            del decisions[rid]
    ids = {w["id"] for w in snap.get("w", ())}
    for tid in list(scroll):
        if tid not in ids:
            del scroll[tid]  # closed tab
    workspaces = shown
    screens = [None] + workspaces + ([PET] if PET_SCREEN else [])
    cur = 0
    for i, w in enumerate(screens):
        if w and w["id"] == keep:
            cur = i
    new = seen - old
    if JUMP and new:
        for i, w in enumerate(screens):
            if w and any(d.rid in new for d in w["d"]):
                cur = i
                wake()
                break
    elif finished_now and not current():
        on_finished(finished_now)
    now_asking = {w["id"] for w in workspaces if w["s"] == "ask"}
    if now_asking - asking:
        wake()  # an agent started waiting in its terminal: worth a bright screen
    asking = now_asking
    arm()
    led_update()
    dirty = True
    gc.collect()


def lock(snap):
    """Follow the computer's screen lock. A locked snapshot has no tabs: keep the last
    unlocked state (never drawn while locked) so unlocking returns to the same screen.
    Returns True while locked."""
    global locked, lock_n, dirty, dimmed, hold_t0, popup
    if snap.get("lk"):
        n = snap.get("n") or ()
        lock_n = tuple(int(n[i]) if i < len(n) else 0 for i in range(4))
        if not locked:
            locked, dimmed, hold_t0, popup = True, True, None, None
            prev_hold.reset()
            next_hold.reset()
            display.set_backlight(DIM_LEVEL)
        led_update()
        dirty = True
        return True
    if locked:
        locked = False
        wake()
        dirty = True
    return False


def on_finished(tids):
    """An agent finished its turn: card + optional jump, unless a decision is on screen."""
    global cur
    w = next((x for x in workspaces if x["id"] == tids[0]), None)
    if w is None:
        return
    # Don't pull you off a screen you are reading: jump from the overview, or after a while
    # without a press.
    idle = time.ticks_diff(time.ticks_ms(), last_input) >= JUMP_IDLE_MS
    if DONE_JUMP and (screens[cur] is None or idle):
        for i, x in enumerate(screens):
            if x and x["id"] == w["id"]:
                cur = i
    if DONE_CARD:
        # One line each: workspace, distinct tab title, agent.
        lines = [w["wn"]]
        if w["n"] != w["wn"]:
            lines.append(w["n"])
        failed = w.get("s") == "err"
        lines.append("{}: {}".format(w.get("a") or "agent", "run failed" if failed
                                     else "your turn"))
        sub = "\n".join(gfx.fit(s, W - 44, 2) for s in lines)
        show_popup("FAILED" if failed else "DONE", T.err if failed else T.done, sub,
                   DONE_CARD_MS)
    wake()


def seen_done():
    """You looked (any button): finished tabs stop glowing."""
    if done_new:
        completion.mark_seen()
        led_update()


def led_update(force=False):
    """Amber: a request (blinks under 20 s left) or an agent waiting in its terminal. Red: a
    run failed and you haven't looked. Green, breathing: an unseen finish. Dim blue: working.
    Slow red blink: no bridge. Called every loop; only writes changes."""
    global led_rgb
    now = time.ticks_ms()
    rgb = (0, 0, 0)
    if LED_ON and locked:  # only the counts are current; the tabs are from before the lock
        asks, run, done, err = lock_n
        rgb = led_colour(now, LED_LEVEL, host_ok(), None, asks > 0, err > 0,
                         done > 0 and DONE_LED, run > 0, LED_WORKING, LED_HOST_LOST and ever_host,
                         DONE_BREATHE_MS)
    elif LED_ON:
        left = [d.left_s(now) for d in decisions.values() if not d.sent]
        unseen = [w for w in workspaces if w["id"] in done_new] if DONE_LED else []
        rgb = led_colour(now, LED_LEVEL, host_ok() or boot_until is not None,
                         min(left) if left else None,
                         any(w["s"] == "ask" for w in workspaces),
                         any(w["s"] == "err" for w in unseen),
                         any(w["s"] != "err" for w in unseen),
                         any(w["s"] == "run" for w in workspaces), LED_WORKING,
                         LED_HOST_LOST and ever_host, DONE_BREATHE_MS)
    if force or rgb != led_rgb:
        led_rgb = rgb
        led.set_rgb(*rgb)


def host_ok():
    return last_host is not None and time.ticks_diff(time.ticks_ms(), last_host) < HOST_TIMEOUT_MS


def current():
    w = screens[cur]
    if not w:
        return None
    for d in w["d"]:
        if not d.sent:
            return d
    return None


armed_rid = None  # the request the ARM_MS delay last started for


def arm():
    """A request just came on screen: ignore the action buttons for ARM_MS. Only when it is
    a different request than before: a snapshot (every RESEND_S, more often while agents
    work) re-armed the one on screen, and presses in that window were lost (2026-12-04)."""
    global armed_rid
    d = current()
    if d and not d.sent and d.rid != armed_rid:
        d.armed_at = time.ticks_ms()
    armed_rid = d.rid if d else None


def wake():
    global last_wake, dimmed
    last_wake = time.ticks_ms()
    if dimmed and not locked:
        dimmed = False
        display.set_backlight(BACKLIGHT)


def show_popup(text, pen, sub="", ms=None):
    global popup, dirty
    popup = (text, pen, sub, time.ticks_add(time.ticks_ms(), ms or POPUP_MS))
    dirty = True


def armed(d):
    return time.ticks_diff(time.ticks_ms(), d.armed_at) >= ARM_MS


def holdable(d):
    """Allow / approve need B held; picking a question answer is a tap."""
    return d is not None and d.kind in ("p", "x") and HOLD_MS > 0


def send_decision(d, right):
    if d.kind == "x":
        msg = {"t": "r", "rid": d.rid, "k": "x", "a": "manual" if right else "deny"}
        verb = "approved" if right else "denied"
    else:
        msg = {"t": "r", "rid": d.rid, "k": "p", "a": "once" if right else "deny"}
        verb = "allowed" if right else "denied"
    submit(d, msg, verb, d.head or d.agent)


def submit(d, msg, verb, sub):
    if not replies.start(d, verb, sub, time.ticks_ms(), REPLY_TIMEOUT_MS):
        return
    link.send(msg)
    show_popup("SENDING", T.info, sub, REPLY_TIMEOUT_MS)


def note(text):
    """A one-line problem under the screen (a failed reply); it clears after NOTE_MS or at
    the next press."""
    global host_note, note_at, dirty
    host_note, note_at, dirty = text, time.ticks_ms(), True


def check_reply_timeout(now):
    global host_note, dirty
    if replies.expire(now, decisions):
        note("reply unconfirmed: check the agent")
        show_popup("UNKNOWN", T.warn, "check the agent in its terminal")
    if host_note and time.ticks_diff(now, note_at) > NOTE_MS:
        host_note, dirty = "", True


def press(right):
    """A tap of the left (X) or right (Y) action button. Holds for allow are in run()."""
    global dirty
    d = current()
    if d is None:
        if screens[cur] is None:  # overview: X opens the highlighted row (as X opens a tab
            if right:              # on its own screen), Y highlights the next row
                move_pick()
            else:
                open_tab(picked())
            return
        if screens[cur].get("pet"):
            pet_press(right)
            return
        if right:
            scroll_reply()
        else:
            open_tab()
        return
    if d.sent or replies.pending or not host_ok() or not armed(d):
        return
    dirty = True
    if d.kind == "q":
        question(d, right)
    elif not right or not holdable(d):
        send_decision(d, right)


def question(d, right):
    if not d.choose(right):
        return
    ans = [[d.qs[i]["o"][k] for k in sorted(p)] for i, p in enumerate(d.picks)]
    submit(d, {"t": "r", "rid": d.rid, "k": "q", "oi": [sorted(p) for p in d.picks]},
           "sent", ", ".join(", ".join(a) for a in ans))


def scroll_reply():
    """Move the agent's reply down by most of a page; from the end, back to the top."""
    global dirty
    w = screens[cur]
    if not w or len(reply_box) < 7:
        return
    rows, total = reply_box[6], len(w["ml"])
    if total <= rows:
        return
    first = scroll.get(w["id"], 0)
    first = 0 if first >= total - rows else min(total - rows, first + max(1, rows - 2))
    scroll[w["id"]] = first
    dirty = True


def openable(w):
    return can_open and w is not None and w["id"] != "?" and not w.get("pet") and host_ok()


def open_tab(w=None):
    """Ask the bridge to bring this tab (default: the one on screen) to the front."""
    w = w or screens[cur]
    if openable(w):
        link.send({"t": "go", "id": w["id"]})


def picked():
    """The overview's highlighted tab: the one you moved to, else the one that needs you
    most, else the first row."""
    global pick_id
    by_id = {w["id"]: w for w in workspaces}
    if pick_id in by_id:
        return by_id[pick_id]
    i = most_urgent(workspaces, done_new)
    rows = overview_rows(workspaces)
    if i is None and rows:
        i = rows[0]
    return workspaces[i] if i is not None else None


def move_pick():
    global pick_id, dirty
    rows = overview_rows(workspaces)
    w = picked()
    i = next_pick(rows, workspaces.index(w) if w else None)
    pick_id = workspaces[i]["id"] if i is not None else None
    dirty = True


def home():
    """Back to the overview, its highlight on what needs you most again."""
    global cur, dirty, pick_id
    cur, pick_id = 0, None
    arm()
    dirty = True


def dur(s):
    if s < 60:
        return "{}s".format(s)
    if s < 3600:
        return "{}m".format(s // 60)
    return "{}h{:02d}".format(s // 3600, s % 3600 // 60)


def when(w):
    """How long it has been working, or since it finished; else the last activity."""
    if w["s"] == "run" and w.get("rs", -1) >= 0:
        return "for " + dur(w["rs"])
    if w["s"] in ("done", "err") and w.get("fin", -1) >= 0:
        return dur(w["fin"]) + " ago"
    return w.get("age") or ""


def go(step):
    global cur, dirty
    cur = (cur + step) % len(screens)
    arm()
    dirty = True


# ---- drawing -----------------------------------------------------------------------------


def chrome(labels):
    global hold_box
    hold_box = None
    # Top row: one mark per screen, grouped by workspace (a gap between workspaces),
    # coloured by state: amber needs you, the done colour = your turn, dim = working.
    xs = []
    x, prev = 0, None
    for i, w in enumerate(screens):
        wid = w["wid"] if w else None
        if i and wid != prev:
            x += 4
        xs.append(x)
        x += 9
        prev = wid
    x0 = W // 2 - (xs[-1] if xs else 0) // 2
    for i, w in enumerate(screens):
        p = T.fg if i == cur else T.line
        if w and w["d"]:
            p = T.warn
        elif w and w["id"] in done_new:
            p = T.err if w["s"] == "err" else T.done
        elif w and w["s"] == "run" and i != cur:
            p = T.dim
        s = 4 if i == cur else 2
        gfx.rect(x0 + xs[i] - s // 2, NAV_Y + 8 - s // 2, s + 1, s + 1, p)
    gfx.text(NAV_LABELS[0] + " prev", 4, NAV_Y + 2, T.dim, bg=T.bg)
    gfx.right("next " + NAV_LABELS[1], NAV_Y + 2, T.dim, 1, 4, bg=T.bg)
    al, ar = labels
    if al:
        gfx.chip(" {} {} ".format(ACT_LABELS[0], al[0]), 4, ACT_Y, T.bg, al[1], 2)
    if ar:
        s = " {} {} ".format(ar[0], ACT_LABELS[1])
        x = W - 4 - gfx.width(s, 2) - 6
        gfx.chip(s, x, ACT_Y, T.bg, ar[1], 2)
        if len(ar) > 2 and ar[2]:  # holdable: a bar under the chip fills while held
            hold_box = (x, ACT_Y + 18, gfx.width(s, 2) + 6)
            gfx.rect(hold_box[0], hold_box[1], hold_box[2], 2, T.line)


def draw_hold(frac):
    if hold_box:
        x, y, w = hold_box
        gfx.rect(x, y, w, 2, T.line)
        gfx.rect(x, y, int(w * frac), 2, T.ok)


def state_chip(w, x, y):
    s = w["s"]
    return gfx.chip(STATE_TEXT.get(s, s.upper()), x, y, T.bg, T.state_pen(s))


def agent_chip(name, x, y):
    if not name:
        return 0
    return gfx.chip(name, x, y, T.bg, T.agent_pen(name))


def draw_overview():
    """All agent tabs, grouped by workspace: a workspace line, then one row per tab."""
    asks = sum(1 for w in workspaces if w["d"] or w["s"] == "ask")
    fails = sum(1 for w in workspaces if w["s"] == "err" and not w["d"])
    turns = sum(1 for w in workspaces if w["s"] == "done")
    runs = sum(1 for w in workspaces if w["s"] == "run")
    if asks:
        head, pen = "{} NEED YOU".format(asks), T.warn
    elif fails:
        head, pen = "{} FAILED".format(fails), T.err
    elif turns:
        head, pen = "{} YOUR TURN".format(turns), T.done
    elif runs:
        head, pen = "{} WORKING".format(runs), T.ok
    else:
        head, pen = "ALL QUIET", T.dim
    gfx.centre(head, TOP + 3, pen, 3, bg=T.bg)
    n_ws = len({w["wid"] for w in workspaces})
    stats = "{} workspaces  {} agents  {} asks".format(n_ws, len(workspaces), len(decisions))
    gfx.centre(gfx.fit(stats, W - 12), TOP + 30, T.dim, bg=T.bg)
    y = TOP + 47
    quiet = not (asks or fails or turns or runs)
    # Idle tabs fold into one line at the end; they stay reachable with next.
    idle = [w for w in workspaces if w["s"] == "idle" and not w["d"]]
    busy = [w for w in workspaces if not (w["s"] == "idle" and not w["d"])]
    sel = picked()
    if sel in busy:  # the highlighted row must be on screen: start the list early enough
        fit = max(1, (FOOT - (64 if not (asks or fails or turns or runs) else 4)
                      - (16 if idle else 0) - 14 - (TOP + 47)) // 39)
        k = busy.index(sel)
        if k >= fit:
            busy = busy[k - fit + 1:]
    # Room below the rows for the "+N more" line (14) and the idle line (16).
    bottom = FOOT - (64 if quiet else 4) - (16 if idle else 0) - 14
    prev, shown = None, 0
    for w in busy:
        many = w.get("tn", 1) > 1
        if many and w["wid"] != prev:  # workspace line above its tab rows
            if y + 14 + 36 > bottom:
                break
            gfx.text(gfx.fit(w["wn"], W - 16), 6, y + 1, T.fg, bg=T.bg)
            y += 14
        prev = w["wid"]
        h = 36
        if y + h > bottom:
            break
        new = w["id"] in done_new
        edge = T.warn if w["d"] else (T.state_pen(w["s"]) if new else None)
        ix = 12 if many else 4
        if w is sel:
            edge = T.fg  # the highlight: Y opens this one
        T.panel(ix, y, W - ix - 4, h, edge)
        if w is sel:
            gfx.text(">", ix - 8 if ix > 8 else W - 10, y + 13, T.fg, bg=T.bg)
        gfx.rect(ix, y, 3, h, T.state_pen("ask" if w["d"] else w["s"]))
        gfx.text(gfx.fit(w["n"], W - ix - 14, 2), ix + 8, y + 3, T.text, 2)  # the task
        x = ix + 8
        x += state_chip(w, x, y + 20) + 4
        x += agent_chip(w.get("a", ""), x, y + 20) + 4
        sub = "{} waiting".format(len(w["d"])) if w["d"] else (w.get("t") or when(w))
        if not many and w["n"] != w["wn"]:  # the row shows the task: say where it runs
            sub = w["wn"] + ("  " + sub if sub else "")
        if sub and x < W - 30:
            gfx.text(gfx.fit(sub, W - x - 8), x, y + 21, T.warn if w["d"] else T.dim)
        y += h + 3
        shown += 1
    if len(busy) > shown:
        gfx.text("+{} more  (next {})".format(len(busy) - shown, NAV_LABELS[1]), 12, y, T.dim,
                 bg=T.bg)
        y += 14
    if idle:
        if sel in idle:  # highlighted idle tab: name it first, in the highlight colour
            rest = [w["n"] for w in idle if w is not sel]
            text = "> {}  ({} idle{})".format(sel["n"], len(idle),
                                             ": " + ", ".join(rest) if rest else "")
            gfx.text(gfx.fit(text, W - 16), 8, y + 2, T.fg, bg=T.bg)
        else:
            names = ", ".join(w["n"] for w in idle)
            gfx.text(gfx.fit("{} idle: {}".format(len(idle), names), W - 16), 8, y + 2, T.dim,
                     bg=T.bg)
        y += 16
    if quiet:
        T.pet("sleep" if not workspaces else "idle", W // 2, FOOT - 34, 3, frame, "ui",
              y, FOOT)
    elif PET_ON_OVERVIEW and FOOT - y >= 64:  # room below the rows: the pet shares the mood
        mood = "ask" if asks else "err" if fails else "ok" if turns else "work"
        T.pet(mood, W // 2, (y + FOOT) // 2, 3, frame, "ui", y, FOOT)
    if not workspaces:
        return ("", "")
    more = len(workspaces) > 1
    return (("open", T.info) if openable(sel) else "", ("next", T.dim) if more else "")


def model_tag(w, x, y):
    """Model name after the agent chip, in the agent's colour on no fill. Width + gap."""
    m = w.get("mo")
    if not m:
        return 0
    gfx.text(m, x, y + 1, T.agent_pen(w.get("a", "")), bg=T.bg)
    return gfx.width(m) + 6


def draw_workspace(w):
    """One agent tab: workspace name, then (with several tabs) the tab title and its
    position, the state + agent + model line, the status label, then the body."""
    global reply_box
    reply_box = ()
    y = TOP + 2
    for line in w["nl"]:
        gfx.text(line, 8, y, T.text, 2, bg=T.bg)
        y += 17
    if w["tl"]:
        gfx.text(">" + w["tl"], 8, y, T.info, bg=T.bg)
        gfx.text(">", 8, y, T.fg)
        if w.get("tn", 1) > 1:
            gfx.right("tab {}/{}".format(w.get("ti", 0) + 1, w["tn"]), y, T.dim, 1, 8, bg=T.bg)
        y += 15
    x = 8
    x += state_chip(w, x, y) + 4
    x += agent_chip(w.get("a", ""), x, y) + 4
    x += model_tag(w, x, y)
    ago = when(w)
    if ago and x + gfx.width(ago) < W - 6:
        gfx.text(ago, x, y + 1, T.dim, bg=T.bg)
    y += 18
    if w.get("p") and w["s"] != "done":
        gfx.text(gfx.fit(w["p"], W - 16), 8, y, T.dim, bg=T.bg)
        y += 14
    d = current()
    if d:
        return draw_decision(w, d, y + 2)
    if w["s"] == "run":
        return draw_working(w, y)
    banner = {"done": ("YOUR TURN: it waits for you", T.done),
              "err": ("RUN FAILED: check the terminal", T.err),
              "lost": ("NO STATUS: reporter stopped", T.dim)}.get(w["s"])
    if banner:
        T.panel(4, y, W - 8, 20, banner[1])
        gfx.centre(banner[0], y + 4, banner[1])
        y += 24
    return draw_idle(w, y)


def draw_working(w, y):
    """Agent busy: your latest prompts (newest at the bottom, brightest) and what it's
    running now. The pet works below."""
    if w.get("t"):
        T.panel(4, y, W - 8, LINE + 4)
        gfx.text("now", 10, y + 3 + (LINE - SMALL) // 2, T.ok)
        gfx.text(gfx.fit(w["t"], W - 50, TEXT), 34, y + 3, T.info, TEXT)
        y += LINE + 8
    us = w.get("usl") or []
    if us:
        n = sum(len(lines) for lines in us)
        T.panel(4, y, W - 8, 20 + LINE * n + 3 * (len(us) - 1))
        gfx.text("you asked", 10, y + 4, T.fg)
        yy = y + 18
        for i, lines in enumerate(us):
            pen = T.text if i == len(us) - 1 else T.dim
            gfx.text(">", 10, yy, T.fg if i == len(us) - 1 else T.line, TEXT)
            for line in lines:
                gfx.text(line, 20, yy, pen, TEXT)
                yy += LINE
            yy += 3
        y = yy + 2
    if FOOT - y > 40:
        s = 4 if FOOT - y > 90 else 3
        T.pet("work", W // 2, (y + FOOT) // 2, s, frame, "ui", y, FOOT)
    return (("open", T.info) if openable(w) else "", "")


def draw_idle(w, y):
    """Agent idle or waiting in its terminal: its last reply, scrollable with A / B."""
    global reply_box
    if w["ul"]:  # what you last asked this agent
        T.panel(4, y, W - 8, 6 + LINE * len(w["ul"]))
        gfx.text("you", 10, y + 3 + (LINE - SMALL) // 2, T.fg)
        yy = y + 3
        for line in w["ul"]:
            gfx.text(line, 34, yy, T.text, TEXT)
            yy += LINE
        y += 10 + LINE * len(w["ul"])
    mood = {"ask": "ask", "err": "err"}.get(w["s"], "idle")
    pet_h = 0 if w["ml"] and len(w["ml"]) * LINE > FOOT - y - 90 else 70
    labels = (("open", T.info) if openable(w) else "", "")
    if w["ml"]:  # the agent's last reply, scrollable with A / B
        rows = min(len(w["ml"]), (FOOT - y - 26 - pet_h) // LINE)
        if rows > 0:
            total = len(w["ml"])
            first = min(scroll.get(w["id"], 0), max(0, total - rows))
            h = 21 + LINE * rows
            T.panel(4, y, W - 8, h)
            agent_chip(w.get("a") or "agent", 10, y + 3)
            if total > rows:
                s = "{}-{}/{}".format(first + 1, first + rows, total)
                gfx.right(s, y + 4, T.dim, 1, 10)
                bh = h - 22  # scrollbar
                gfx.rect(W - 7, y + 19, 2, bh, T.line)
                gfx.rect(W - 7, y + 19 + bh * first // total, 2, max(4, bh * rows // total),
                         T.fg)
                labels = (labels[0], ("more" if first + rows < total else "top", T.dim))
            yy = y + 19
            for line in w["ml"][first:first + rows]:
                gfx.text(line, 10, yy, T.text, TEXT)
                yy += LINE
            reply_box = (4, y, W - 8, h, total, first, rows)
            y += h + 4
    if FOOT - y > 40:
        s = 4 if FOOT - y > 90 else 3
        T.pet(mood, W // 2, (y + FOOT) // 2, s, frame, "ui", y, FOOT)
    if w["s"] == "ask":
        gfx.centre("answer in the terminal", FOOT - 14, T.warn, bg=T.bg)
    return labels


def pet_press(right):
    """Pet screen: X feeds, Y plays. The reaction shows until pet_redraw_at."""
    global dirty, pet_redraw_at
    now = time.ticks_ms()
    if right:
        pet.play(now)
    else:
        pet.feed(now)
    pet_redraw_at = pet.react_until
    dirty = True


def draw_pet():
    """The pet's own screen: the theme's pet big, how it's doing, food and fun, treats."""
    now = time.ticks_ms()
    busy = any(w["s"] == "run" for w in workspaces)
    y = TOP + 4
    gfx.centre("YOUR PET", y, T.fg, 2, bg=T.bg)
    y += 22
    T.pet(pet.mood(now, busy), W // 2, y + 56, 6, frame, "ui", y, y + 112)
    y += 116
    gfx.centre(gfx.fit(pet.status(now, busy), W - 12, 2), y, T.text, 2, bg=T.bg)
    y += 24
    for label, v, pen in (("food", pet.food, T.ok), ("fun", pet.fun, T.info)):
        gfx.text(label, 12, y, T.dim, bg=T.bg)
        gfx.bar(52, y + 1, W - 64, 10, v / 100, pen, T.line)
        y += 18
    T.panel(4, y + 4, W - 8, 34)
    gfx.text("treats: {} finished turns".format(pet.treats), 10, y + 9, T.text)
    gfx.text("together for " + dur(pet.age_s(now)), 10, y + 23, T.dim)
    return (("feed", T.ok), ("play", T.info))


def draw_timer(d, now, y):
    """Countdown seconds + bar. Redrawn alone once a second (no full render)."""
    left = d.left_s(now)
    edge = T.err if left < 20 else T.warn
    gfx.rect(W - 44, y, 34, 13, T.panel_pen)
    gfx.right("{}s".format(left), y + 1, edge, 1, 10)
    gfx.bar(10, y + 16, W - 20, 3, left / d.total, edge, T.line, 20, 1)
    return edge


def draw_decision(w, d, y):
    global timer_box
    now = time.ticks_ms()
    edge = T.err if d.left_s(now) < 20 else T.warn
    T.panel(4, y, W - 8, FOOT - y - 4, edge)
    yy = y + 5
    x = 10 + agent_chip(d.agent or "agent", 10, yy) + 4
    gfx.text(KIND_VERB.get(d.kind, ""), x, yy + 1, T.text)
    draw_timer(d, now, yy)
    timer_box = (yy, d, edge)
    yy += 24
    if d.kind == "q":
        return draw_question(d, yy)
    if d.head:
        pen = T.plan if d.kind == "x" else T.info
        gfx.text(gfx.fit(d.head, W - 24, 2), 10, yy, pen, 2)
        yy += 19
    limit = FOOT - 18 - (6 + SMALL * len(d.ctx_lines) if d.ctx_lines else 0)
    for line in d.body:
        if yy > limit - LINE:
            gfx.text("...", 12, yy, T.dim, TEXT)
            yy += LINE
            break
        gfx.text(line, 12, yy, T.text, TEXT)
        yy += LINE
    context(d, yy)
    more(w)
    verb = "approve" if d.kind == "x" else "allow"
    if HOLD_MS:
        verb = "hold " + verb
    return (("deny", T.err), (verb, T.ok, HOLD_MS > 0))


def context(d, yy):
    if not d.ctx_lines:
        return yy
    yy += 2
    gfx.rect(10, yy, W - 20, 1, T.line)
    yy += 4
    for line in d.ctx_lines:
        if yy > FOOT - 18 - SMALL:
            break
        gfx.text(line, 12, yy, T.dim)
        yy += SMALL
    return yy


def more(w):
    extra = sum(1 for x in w["d"] if not x.sent) - 1
    if extra > 0:
        gfx.text("+{} more waiting".format(extra), 10, FOOT - 18, T.dim)


def draw_question(d, yy):
    """Selection box: one bordered row per option with a checkbox (multi) or radio dot
    (single), the highlighted row filled. Multi-select ends with a SEND row. Rows scroll
    when there are more than fit."""
    if not d.qs:
        return ("", "")
    q = d.qs[d.qi]
    multi = q.get("m")
    hdr = q.get("h") or "question"
    if len(d.qs) > 1:
        hdr = "{} {}/{}".format(hdr, d.qi + 1, len(d.qs))
    gfx.chip(hdr, 10, yy, T.bg, T.info)
    hint = "pick any" if multi else "pick one"
    gfx.text(hint, W - 12 - gfx.width(hint), yy + 1, T.dim)
    yy += 18
    for line in q["pl"]:
        gfx.text(line, 12, yy, T.text, TEXT)
        yy += LINE
    yy += 4
    opts = q.get("o") or []
    picks = d.picks[d.qi]
    n = len(opts) + (1 if multi else 0)
    row = LINE + 4
    room = max(2, (FOOT - 22 - yy - (SMALL + 2 if d.ctx_lines else 0)) // row)
    first = 0 if n <= room else max(0, min(d.cur - room // 2, n - room))
    bx, bw = 8, W - 16
    gfx.box(bx, yy - 2, bw, row * min(n, room) + 2, T.line)
    for i in range(first, min(n, first + room)):
        on = i == d.cur
        y = yy + (i - first) * row
        done_row = multi and i == len(opts)
        if on:
            gfx.rect(bx + 1, y - 1, bw - 2, row - 1, T.info)
        fg = T.bg if on else (T.ok if done_row or i in picks else T.text)
        if done_row:
            n_on = len(picks)
            label = "SEND ({})".format(n_on) if n_on else "SEND (tick one first)"
            gfx.centre(gfx.fit(label, bw - 8, TEXT), y + 1, fg if n_on else
                       (T.bg if on else T.dim), TEXT)
            continue
        cx, cy = bx + 6, y + (row - 11) // 2
        if multi:  # checkbox
            gfx.box(cx, cy, 9, 9, fg)
            if i in picks:
                gfx.rect(cx + 2, cy + 2, 5, 5, T.bg if on else T.ok)
        else:  # radio dot
            gfx.rect(cx + 2, cy, 5, 9, fg)
            gfx.rect(cx, cy + 2, 9, 5, fg)
            gfx.rect(cx + 2, cy + 2, 5, 5, T.bg if not on else T.info)
            if on:
                gfx.rect(cx + 3, cy + 3, 3, 3, T.bg)
        gfx.text(gfx.fit(opts[i], bw - 30, TEXT), cx + 16, y + 1, fg, TEXT)
    if n > room:  # scroll marks
        if first:
            gfx.text("^", W - 16, yy - 1, T.dim)
        if first + room < n:
            gfx.text("v", W - 16, yy + row * room - 13, T.dim)
    context(d, yy + row * min(n, room) + 2)
    last = d.qi + 1 == len(d.qs)
    if multi:
        if d.cur == len(opts):
            pick = "send" if last else "next"
        else:
            pick = "untick" if d.cur in picks else "tick"
    else:
        pick = "send" if last else "pick"
    return (("next", T.dim), (pick, T.ok))


def draw_popup():
    """Big result card over the screen: DENIED / ALLOWED / APPROVED / SENT."""
    text, pen, sub, _ = popup
    gfx.rect(10, 52, W - 20, H - 104, T.bg)
    gfx.rect(10, 52, W - 20, 6, pen)
    gfx.rect(10, H - 58, W - 20, 6, pen)
    gfx.box(10, 52, W - 20, H - 104, pen)
    gfx.box(12, 54, W - 24, H - 108, pen)
    scale = 5 if gfx.width(text, 5) <= W - 36 else 4
    gfx.centre(text, H // 2 - 4 * scale - 6, pen, scale)
    mood = "err" if pen == T.err else "ok"
    T.pet(mood, W // 2, 108, 3, frame, "popup", 62, 130)
    if sub:
        for i, line in enumerate(gfx.wrap(sub, W - 44, 2, 3)):
            gfx.centre(line, H // 2 + 4 * scale + 4 + i * 17, T.text, 2)


def render():
    """Full redraw. The UI is drawn with marking on, so the animation steps skip it."""
    global dirty, timer_box
    now = time.ticks_ms()
    gfx.clear_mask()
    T.pet_args = None
    T.cur_box = None
    timer_box = ()
    if boot_until is not None:
        span = max(1, BOOT_MIN_MS)
        t0 = time.ticks_add(boot_until, -span)
        frac = 1.0 if host_ok() else min(0.9, time.ticks_diff(now, t0) / span)
        T.boot(frac, frame, "handshake ok" if host_ok() else None)
    elif not host_ok():
        T.nohost(frame, ever_host)
    elif locked:
        T.lock(frame, lock_n)
    else:
        T.backdrop("ui")
        gfx.mark(True)
        w = screens[cur]
        labels = draw_overview() if w is None else draw_pet() if w.get("pet") else \
            draw_workspace(w)
        chrome(labels)
        if host_note or overflow_note:
            gfx.centre(gfx.fit(host_note or overflow_note, W - 12), FOOT - 30,
                   T.err if host_note else T.warn, bg=T.bg)
        if popup:
            draw_popup()
            gfx.block(0, 0, W, H)  # popup: hold the animation still
        gfx.mark(False)
        T.post("ui")
    display.update()
    dirty = False


def handle(msg):
    global host_note, dirty, cur, pick_id
    t = msg.get("t")
    if t == "s":
        apply(msg)
    elif t == "hey":  # the host (re)connected and asks who we are
        link.send({"t": "hi", "app": "agent-deck", "v": DECK_VERSION})
    elif t == "gone":
        if msg.get("ok"):
            # the tab is on your computer now: the deck goes back to the overview
            cur, pick_id = 0, None
            show_popup("OPENED", T.info, "on your computer", 900)
        else:
            show_popup("NOT OPENED", T.err, str(msg.get("m") or "check cmux"))
    elif t == "ack":
        result = replies.ack(msg.get("rid"), msg.get("ok"), decisions, time.ticks_ms())
        if result is None:
            return
        verb, sub = result
        note("" if msg.get("ok") else ("reply failed: " + str(msg.get("m", ""))))
        if msg.get("ok") is True:
            show_popup(verb.upper(), T.err if verb == "denied" else T.ok, sub)
        elif msg.get("ok") is False:
            show_popup("FAILED", T.err, str(msg.get("m", "check cmux")))
        else:
            show_popup("UNKNOWN", T.warn, "check the agent in cmux")
        dirty = True


def service(msg="updating the deck"):
    """Themed service-mode screen, for host tools: mpremote exec "import main; main.service()"
    (main.py doesn't start its loop on import)."""
    gfx.clear_mask()
    T.service(frame, msg)
    display.update()


def screen_kind():
    if boot_until is not None or not host_ok() or locked:
        return "full"
    return "ui"


def run():
    global last_host, dirty, frame, tick, boot_until, dimmed, popup, hold_t0, hold_d, heal_at
    global last_input, pet_redraw_at, host_note
    display.set_backlight(BACKLIGHT)
    led_update(force=True)
    start = time.ticks_ms()
    boot_until = time.ticks_add(start, BOOT_MIN_MS) if BOOT_MIN_MS else None
    wake()
    was_ok = False
    last_hi = None
    next_frame = start
    next_pet = start
    last_sec = -1
    last_mem = -1
    next_led = start
    b_was = False
    while True:
        now = time.ticks_ms()
        for msg in link.read_messages():
            last_host = now
            handle(msg)
        check_reply_timeout(now)
        ok = host_ok()
        if boot_until is not None and time.ticks_diff(now, boot_until) >= 0 and (
                ok or time.ticks_diff(now, start) > HOST_TIMEOUT_MS):
            boot_until = None
            dirty = True
        if ok != was_ok:
            was_ok = ok
            dirty = True
        if not ok and (last_hi is None or time.ticks_diff(now, last_hi) > 2000):
            link.send({"t": "hi", "app": "agent-deck", "v": DECK_VERSION})
            last_hi = now
        if popup and time.ticks_diff(now, popup[3]) >= 0:
            popup = None
            dirty = True

        # -- buttons --
        pressed = False
        d = current()
        b_down = act_right.is_pressed
        if hold_t0 is not None and d is not hold_d:
            # The request on screen changed mid-hold (a new one arrived and the deck jumped,
            # or the host dropped it): the hold was for something else. Start over.
            hold_t0 = None
            dirty = True
        if locked:
            # Computer locked: every button is inert. Read them so their edge state stays
            # current and a press held across the unlock doesn't fire afterwards.
            for btn in (act_left, act_right, nav_prev, nav_next):
                btn.read()
            prev_hold.reset()
            next_hold.reset()
        elif holdable(d) and not d.sent and not replies.pending and ok and not popup:
            # Allow needs B held HOLD_MS from a fresh press after the decision armed.
            if b_down and not b_was and armed(d):
                hold_t0, hold_d = now, d
            if not b_down:
                if hold_t0 is not None:
                    hold_t0 = None
                    draw_hold(0)
                    display.update()
            elif hold_t0 is not None:
                held = time.ticks_diff(now, hold_t0)
                if held >= HOLD_MS:
                    hold_t0 = None
                    send_decision(d, True)
                    dirty = True
                else:
                    draw_hold(held / HOLD_MS)
            act_right.read()  # keep its edge state current; the tap path is unused here
            if b_down:
                pressed = True
        elif act_right.read():
            press(True)
            pressed = True
        b_was = b_down
        if not locked:
            step = next_hold.update(nav_next.is_pressed, now)
            if step:
                go(1)
            back = prev_hold.update(nav_prev.is_pressed, now)
            if back == "tap":
                go(-1)
            elif back == "hold":
                home()
            if nav_next.is_pressed or nav_prev.is_pressed:
                pressed = True
            if act_left.read():
                press(False)
                pressed = True
        if pressed:
            last_input = now
            wake()
            seen_done()
            if host_note and time.ticks_diff(now, note_at) > 1500:  # read: clear it
                host_note, dirty = "", True
        elif DIM_AFTER_MS and not locked and not dimmed and not decisions and not asking and \
                time.ticks_diff(now, last_wake) > DIM_AFTER_MS:
            dimmed = True
            display.set_backlight(DIM_LEVEL)
        if time.ticks_diff(now, next_led) >= 0:
            # blink phases need ~100 ms; breathing needs ~40 ms steps to look smooth
            next_led = time.ticks_add(now, 40 if done_new and DONE_BREATHE_MS else 100)
            led_update()

        sec = time.time()
        if sec != last_sec:  # countdowns tick even with ANIMATE off
            last_sec = sec
            if sec % 20 == 0 and screens[cur] and screens[cur].get("pet"):
                dirty = True  # food and fun drop by the minute
            if boot_until is not None:
                dirty = True
            elif timer_box and not popup and current() is timer_box[1]:
                ty, td, tedge = timer_box
                gfx.mark(False)
                if (T.err if td.left_s(now) < 20 else T.warn) != tedge:
                    dirty = True  # crossed the 20 s mark: panel border changes colour
                else:
                    draw_timer(td, now, ty)
                    display.update()
        if pet_redraw_at is not None and time.ticks_diff(now, pet_redraw_at) >= 0:
            pet_redraw_at = None
            dirty = True
        if MEM_LOG_S and sec != last_mem and sec % MEM_LOG_S == 0:  # VERBOSE bridges log it
            last_mem = sec
            gc.collect()
            print("mem", gc.mem_free(), "largest", gfx.largest_free())
        if heal_at is not None and tick >= heal_at:
            heal_at = None
            dirty = True

        if dirty:
            render()
            next_frame = time.ticks_add(time.ticks_ms(), FRAME_MS)
        elif ANIMATE and time.ticks_diff(now, next_frame) >= 0:
            next_frame = time.ticks_add(next_frame, FRAME_MS)
            if time.ticks_diff(now, next_frame) > FRAME_MS:  # fell behind: don't burst
                next_frame = time.ticks_add(now, FRAME_MS)
            tick += 1
            kind = screen_kind()
            drew = 0 if popup else T.step(kind, tick)
            if drew == 2:
                heal_at = tick + 3
            if time.ticks_diff(now, next_pet) >= 0:
                next_pet = time.ticks_add(now, PET_MS)
                frame += 1
                if not popup:
                    T.redraw_pet(frame)
                    T.blink(frame % 2 == 0)
                drew = 1
            if drew:
                display.update()
        else:
            time.sleep_ms(2)


def show_error(exc):
    import io

    buf = io.StringIO()
    sys.print_exception(exc, buf)
    display.set_pen(T.err)
    display.clear()
    display.set_pen(gfx.WHITE)
    display.set_font("bitmap8")
    display.text(buf.getvalue(), 4, 4, W - 8, 1)
    display.update()


if __name__ == "__main__":
    try:
        run()
    except Exception as e:
        show_error(e)
        raise
