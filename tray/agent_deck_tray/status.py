"""What the menu shows, from the bridge's state (bridge.Service.state()). No UI imports, so it
is tested on its own.

Priorities follow the deck's LED (device/deck_state.led_colour): a request or an agent waiting
in its terminal, then a failed run, a finished one, working, idle. A problem with cmux or a
missing board wins over all of them: the icon can't vouch for anything then.
"""

from dataclasses import dataclass

STATE_TEXT = {"ask": "NEEDS YOU", "err": "FAILED", "done": "YOUR TURN", "run": "WORKING",
              "lost": "NO STATUS", "idle": "idle"}
_RANK = {"ask": 0, "err": 1, "done": 2, "run": 3, "lost": 4, "idle": 5}


@dataclass
class Row:
    id: str
    label: str
    state: str


def tabs(state):
    snap = state.get("snapshot") or {}
    return [w for w in snap.get("w", ()) if w.get("id") != "?"] + \
        [w for w in snap.get("w", ()) if w.get("id") == "?"]


def tab_state(w):
    return "ask" if w.get("d") else w.get("s", "idle")


def level(state):
    """Icon colour key: problem | noboard | ask | err | done | run | idle."""
    if state.get("cmux") not in (None, "ok"):
        return "problem"
    if state.get("board") == "waiting" and not state.get("snapshot"):
        return "noboard"
    states = [tab_state(w) for w in tabs(state)]
    for s in ("ask", "err", "done", "run"):
        if s in states:
            return s
    return "idle"


def _dur(s):
    if s < 60:
        return "{}s".format(s)
    if s < 3600:
        return "{}m".format(s // 60)
    return "{}h{:02d}".format(s // 3600, s % 3600 // 60)


def rows(state):
    out = []
    for w in sorted(tabs(state), key=lambda w: _RANK.get(tab_state(w), 9)):
        s = tab_state(w)
        name = w.get("wn") or w.get("n") or "?"
        if w.get("tn", 1) > 1 and w.get("n") and w.get("n") != name:
            name = "{} / {}".format(name, w["n"])
        text = STATE_TEXT.get(s, s)
        if s == "ask" and w.get("d"):
            text += " ({} waiting)".format(len(w["d"]))
        elif s == "run" and w.get("rs", -1) >= 0:
            text += " " + _dur(w["rs"])
        elif s in ("done", "err") and w.get("fin", -1) >= 0:
            text += " {} ago".format(_dur(w["fin"]))
        out.append(Row(w.get("id", "?"), "{} - {}".format(name, text), s))
    return out


def summary(state):
    lv = level(state)
    if lv == "problem":
        err = str(state.get("cmux"))
        if "password" in err.lower():
            return "cmux refused the socket password: open Setup guide"
        return "{} not reachable: {}".format(state.get("backend") or "cmux", err[:60])
    if lv == "noboard":  # no snapshot yet: the bridge is reading the agents
        return "Looking for your agents..."
    counts = {}
    for w in tabs(state):
        counts[tab_state(w)] = counts.get(tab_state(w), 0) + 1
    parts = []
    for key, word in (("ask", "needs you"), ("err", "failed"), ("done", "your turn"),
                      ("run", "working")):
        if counts.get(key):
            parts.append("{} {}".format(counts[key], word))
    return ", ".join(parts) or "All quiet"


def icon_parts(state):
    """(dot level, board connected) for the icon: the dot is the agents' state (or a cmux
    problem); a missing board shows as a hollow, dimmed deck instead of hiding agent state."""
    lv = level(state)
    if lv == "noboard":
        lv = "idle"
    return lv, state.get("board") in ("connected", "paused")


def refused_hint(refused):
    """A notification for an answer the agent refused (bridge state "refused"), with what to
    do about it when the reason is one we know. None when there is nothing to say."""
    if not refused:
        return None
    why = str(refused.get("why") or "")
    agent = refused.get("agent") or "the agent"
    low = why.lower()
    if "is not an object" in low or "is not a function" in low or "undefined" in low:
        fix = ("The Agent Deck plugin doesn't match this {} version: update Agent Deck, or "
               "answer in {} for now.").format(agent, agent)
    elif "invalid option" in low or "doesn't match" in low:
        fix = "The question changed in {}: answer it there.".format(agent)
    elif "not pending" in low:
        fix = "It was already answered or withdrawn."
    else:
        fix = "Answer it in {}.".format(agent)
    return "{} refused the deck's answer ({}). {}".format(agent, why or "no reason given", fix)


NO_DECK_AFTER_S = 10  # the deck says hi within ~2 s of a connection; bare MicroPython never


def no_deck(state, now=None):
    """Connected for a while and the board never said hi: no deck on it (a new board)."""
    import time

    if state.get("board") != "connected" or state.get("hello"):
        return False
    since = state.get("connected_at")
    return bool(since) and (now or time.time()) - since > NO_DECK_AFTER_S


def needs_update(state, version):
    hello = state.get("hello")
    return bool(hello) and hello.get("v") != version


def board_line(state, version):
    b = state.get("board")
    if b == "paused":
        return "Board: updating..."
    if b != "connected":
        return "Board: not connected (optional)"
    if no_deck(state):
        return "Board: connected, no deck on it"
    if needs_update(state, version):
        return "Board: connected, update available"
    if state.get("hello"):
        return "Board: connected, up to date"
    return "Board: connected"


def board_attention(state, version):
    """The one board line worth a top-level menu item, else None (the rest is in Board >)."""
    if state.get("board") == "paused":
        return "Board: updating..."
    if no_deck(state):
        return "Install agent-deck on the board"
    if state.get("board") == "connected" and needs_update(state, version):
        return "Update agent-deck on the board"
    return None
