"""Which multiplexer the app talks to: automatic, herdr, cmux-tui or the cmux app.

The choice is kept in <state dir>/mode.json and applied to settings.BACKEND before the bridge
is created (tray, setup guide, `agent-deck status`). Changing it restarts the app: the event
threads and the approval socket belong to one backend. `make deck` still reads
host/settings.py.
"""

import json
import sys

import bridge
import settings
from agent_deck_tray import paths

AUTO = "auto"
MODES = (AUTO, "herdr", "cmux-tui", "cmux-app")
LABELS = {AUTO: "Automatic", "herdr": "herdr", "cmux-tui": "cmux-tui",
          "cmux-app": "cmux app (macOS)"}


def available(mode):
    return mode != "cmux-app" or sys.platform == "darwin"


def _file():
    return paths.state_dir() / "mode.json"


def saved():
    try:
        mode = json.loads(_file().read_text()).get("mode")
    except (OSError, ValueError, AttributeError):
        return AUTO
    return mode if mode in MODES and available(mode) else AUTO


def save(mode):
    if mode not in MODES or not available(mode):
        raise ValueError("unknown mode {!r}; one of {}".format(mode, ", ".join(MODES)))
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": mode}))
    tmp.replace(_file())


def apply():
    """Set settings.BACKEND from the saved choice; returns the backend in use."""
    mode = saved()
    if mode != AUTO:
        settings.BACKEND = mode
    return bridge.backend()


def describe(mode=None):
    """"herdr (automatic)" or "cmux-tui"."""
    mode = mode or saved()
    used = apply()
    return "{} (automatic)".format(used) if mode == AUTO else used
