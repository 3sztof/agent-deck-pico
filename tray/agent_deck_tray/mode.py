"""Which multiplexer the app talks to (automatic, the herdr app, herdr, cmux-tui or the cmux
app) and, for all but the cmux app, which session.

The choice is kept in <state dir>/mode.json and applied to settings.BACKEND / SESSION before
the bridge is created (tray, setup guide, `agent-deck status`). Changing it restarts the app:
the event threads and the approval socket belong to one backend. `make deck` reads
host/settings.py and ~/.config/agent-deck/settings.py instead.
"""

import json
import re
import sys

import bridge
import settings
from agent_deck_tray import paths

AUTO = "auto"
MODES = (AUTO, "herdr-app", "herdr", "cmux-tui", "cmux-app")
LABELS = {AUTO: "Automatic", "herdr-app": "herdr app", "herdr": "herdr (terminal)",
          "cmux-tui": "cmux-tui", "cmux-app": "cmux app (macOS)"}
SESSION_MODES = ("herdr-app", "herdr", "cmux-tui")
DEFAULT_SESSION = {"herdr-app": "default", "herdr": "default", "cmux-tui": "main"}
# What host/settings.py and your ~/.config/agent-deck/settings.py chose, before the app's
# choice is applied: Automatic means "use these".
_FILE_CHOICE = (settings.BACKEND, settings.SESSION)
# Session names end up in a socket path: no separators, no dot-dot.
_SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def available(mode):
    return mode != "cmux-app" or sys.platform == "darwin"


def valid_session(name):
    return name is None or (isinstance(name, str) and bool(_SESSION.fullmatch(name))
                            and ".." not in name)


def _file():
    return paths.state_dir() / "mode.json"


def _read():
    try:
        data = json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def saved():
    mode = _read().get("mode")
    return mode if mode in MODES and available(mode) else AUTO


def saved_session():
    """The session chosen in the app, or None (the default session)."""
    s = _read().get("session")
    return s if s and valid_session(s) else None


def save(mode, session=None):
    """Save the mode; session only applies to SESSION_MODES (None = default)."""
    if mode not in MODES or not available(mode):
        raise ValueError("unknown mode {!r}; one of {}".format(mode, ", ".join(MODES)))
    if not valid_session(session):
        raise ValueError("bad session name {!r}".format(session))
    data = {"mode": mode}
    if session and mode in SESSION_MODES:
        data["session"] = session
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(_file())


def apply():
    """Set settings.BACKEND / SESSION from the saved choice; returns the backend in use."""
    mode = saved()
    settings.BACKEND, settings.SESSION = _FILE_CHOICE
    if mode != AUTO:
        settings.BACKEND = mode
        if saved_session():
            settings.SESSION = saved_session()
    return bridge.backend()


def auto_backend():
    """What Automatic would pick right now (for the menu), without changing anything."""
    keep = settings.BACKEND, settings.SESSION
    settings.BACKEND, settings.SESSION = _FILE_CHOICE
    try:
        return bridge.backend()
    finally:
        settings.BACKEND, settings.SESSION = keep


def sessions(backend):
    """Live sessions of the herdr app, herdr or cmux-tui, for the menu."""
    if backend == "herdr-app":
        import herdr_core

        return herdr_core.sessions()
    if backend == "herdr":
        import herdr

        return herdr.sessions()
    if backend == "cmux-tui":
        import cmux_tui

        return cmux_tui.sessions()
    return []


def describe(mode=None):
    """"herdr (automatic)", "cmux-tui" or "herdr, session work"."""
    mode = mode or saved()
    used = apply()
    text = "{} (automatic)".format(used) if mode == AUTO else used
    if mode != AUTO and saved_session():
        text += ", session " + saved_session()
    return text
