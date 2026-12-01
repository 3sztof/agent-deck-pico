"""Where the app keeps its files (macOS conventions; Linux XDG as a fallback)."""

import json
import logging
import os
import pathlib
import sys

APP = "agent-deck"
MAX_LOG = 2_000_000


def state_dir():
    if sys.platform == "darwin":
        d = pathlib.Path.home() / "Library" / "Application Support" / APP
    else:
        d = pathlib.Path(os.environ.get("XDG_STATE_HOME") or pathlib.Path.home() / ".local"
                         / "state") / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_file():
    return state_dir() / "agent-deck.log"


def lock_file():
    return state_dir() / "tray.lock"


def stage_dir():
    return state_dir() / "board"


def status_file():
    """Board/cmux status for the setup guide (a separate process). No agent text in it."""
    return state_dir() / "status.json"


def write_status(state):
    keep = {k: state.get(k) for k in ("board", "port", "cmux", "hello", "busy",
                                         "connected_at")}
    tmp = status_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(keep))
    tmp.replace(status_file())


def read_status():
    try:
        return json.loads(status_file().read_text())
    except (OSError, ValueError):
        return {"board": "waiting", "cmux": "app not running", "hello": None}


def setup_logging():
    """Everything (the bridge's own log lines on stderr, and logging) goes to agent-deck.log.
    A GUI app has no terminal, so stderr is redirected there; the file is rotated once at
    MAX_LOG on start."""
    path = log_file()
    try:
        if path.stat().st_size > MAX_LOG:
            path.replace(path.with_suffix(".log.1"))
    except OSError:
        pass
    sys.stderr = open(path, "a", buffering=1)  # noqa: SIM115 - lives as long as the app
    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")


# The setup guide and the settings windows (separate processes) ask the running app to do
# what needs the board's serial port or the bridge: one small file, picked up within a second.
REQUESTS = ("install_board", "flash", "restart")


def request_file():
    return state_dir() / "request.json"


def send_request(action):
    if action not in REQUESTS:
        raise ValueError(action)
    tmp = request_file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"action": action}))
    tmp.replace(request_file())


def take_request():
    """The pending action, removing the request; None when there is none."""
    try:
        data = json.loads(request_file().read_text())
        request_file().unlink()
    except (OSError, ValueError):
        return None
    action = data.get("action") if isinstance(data, dict) else None
    return action if action in REQUESTS else None
