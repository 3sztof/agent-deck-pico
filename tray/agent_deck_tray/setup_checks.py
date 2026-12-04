"""The setup guide's steps as checks: each returns Check(ok, title, detail, fix). The window
(guide.py) only shows them; this module holds the logic and is tested on its own.

None of these show the socket password: they report whether cmux accepted it.
"""

import json
import os
import socket
import subprocess
from dataclasses import dataclass

CMUX_APP = "/Applications/cmux.app"
CMUX_CLI = CMUX_APP + "/Contents/Resources/bin/cmux"


@dataclass
class Check:
    ok: bool
    title: str
    detail: str = ""
    fix: str = ""
    action: str = ""  # a button in the setup guide that fixes it (guide.ACTIONS)


def _run(args, timeout=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, r.stdout + r.stderr


def cmux_installed(exists=os.path.exists):
    if exists(CMUX_APP):
        return Check(True, "cmux is installed")
    return Check(False, "cmux is installed", "cmux.app is not in /Applications.",
                 "Install cmux from https://cmux.com, start it once, then check again.")


def socket_mode(run=_run):
    """cmux must accept programs started outside it: Socket control mode = password."""
    code, out = run([CMUX_CLI, "socket-status", "--json"])
    mode = ""
    if code == 0:
        try:
            mode = json.loads(out).get("effective_mode", "")
        except ValueError:
            pass
    if mode == "password":
        return Check(True, "cmux socket is in password mode")
    detail = "Socket control mode is {}.".format(mode or "unknown (is cmux running?)")
    return Check(False, "cmux socket is in password mode", detail,
                 "In cmux open Settings > Automation, set Socket control mode to 'password' "
                 "and type a new password into Socket password. Use one you don't use "
                 "anywhere else.")


def login(pw, path=None):
    """Try `auth <pw>` on the cmux socket: (accepted, cmux's reply without the password)."""
    import bridge

    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    try:
        s.connect(path or bridge.SOCK)
        bridge.authenticate(s.makefile("rwb"), pw)
        return True, ""
    except bridge.AuthError as e:
        return False, str(e).replace(pw, "***") if pw else str(e)
    except OSError as e:
        return False, "cmux socket not reachable: {}".format(e)
    finally:
        s.close()


def password_works(password=None, login=login):
    if password is None:
        from agent_deck_tray import keychain

        password = keychain.get
    pw = password()
    title = "Agent Deck has the socket password"
    if not pw:
        return Check(False, title, "No password saved in the Keychain yet.",
                     "Type the same password you set in cmux below and press Save.")
    ok, why = login(pw)
    if ok:
        return Check(True, title, "cmux accepted it.")
    return Check(False, title, why.replace(pw, "***"),
                 "The saved password doesn't match cmux's. Type the one from cmux Settings "
                 "> Automation below and press Save.")


def tui_running(path=None, connect=None):
    """cmux-tui (Linux): the session socket the bridge uses answers."""
    import cmux_tui

    path = path or cmux_tui.socket_path()
    title = "cmux-tui is running"
    try:
        (connect or (lambda p: cmux_tui.Client(p).ping()))(path)
    except (OSError, RuntimeError, ValueError, KeyError, IndexError) as e:
        return Check(False, title, "{}: {}".format(path, e),
                     "Start cmux (`cmux`, or `cmux server start --session main`). For another "
                     "session choose it in the menu: Mode > Session.")
    return Check(True, title, path)


def herdr_running(path=None, connect=None):
    """herdr: the session socket the bridge uses answers."""
    import herdr

    path = path or herdr.socket_path()
    title = "herdr is running"
    try:
        (connect or (lambda p: herdr.Client(p).ping()))(path)
    except (OSError, RuntimeError, ValueError) as e:
        return Check(False, title, "{}: {}".format(path, e),
                     "Start herdr (`herdr`, or `herdr server`). For another "
                     "session choose it in the menu: Mode > Session.")
    return Check(True, title, path)


def herdr_app_running(path=None, connect=None):
    """The herdr app: its core (herdr-core) answers on the session socket."""
    import herdr_core

    path = path or herdr_core.socket_path()
    title = "The herdr app is running"
    try:
        (connect or (lambda p: herdr_core.Client(p).ping()))(path)
    except (OSError, RuntimeError, ValueError) as e:
        return Check(False, title, "{}: {}".format(path, e),
                     "Open Herdr (its core starts with it). For another session choose it in "
                     "the menu: Mode > Session.")
    return Check(True, title, path)


def multiplexer_running():
    """The check for the backend the bridge will use (herdr app, herdr or cmux-tui)."""
    import bridge

    which = bridge.backend()
    if which == "herdr-app":
        return herdr_app_running()
    return herdr_running() if which == "herdr" else tui_running()


def pico_ports(sysfs="/sys/class/tty"):
    """/dev/ttyACM* devices with the Raspberry Pi USB vendor id (2e8a), like the bridge."""
    import glob

    out = []
    for tty in sorted(glob.glob(os.path.join(sysfs, "ttyACM*"))):
        try:
            with open(os.path.join(tty, "device", "..", "idVendor")) as f:
                if f.read().strip().lower() == "2e8a":
                    out.append("/dev/" + os.path.basename(tty))
        except OSError:
            continue
    return out


def serial_access(ports=None, access=os.access):
    """Linux: the board's tty is root:uucp 0660 on Arch; the user needs that group."""
    title = "Agent Deck may open the board's serial port"
    ports = pico_ports() if ports is None else ports
    if not ports:
        return Check(False, title, "No Pico (USB vendor 2e8a) on /dev/ttyACM*.",
                     "Plug the Pico into USB.")
    if any(access(p, os.R_OK | os.W_OK) for p in ports):
        return Check(True, title)
    return Check(False, title, "You can't open {}.".format(", ".join(ports)),
                 "Add yourself to the port's group (Arch: `sudo usermod -aG uucp $USER`), "
                 "then log out and in again.")


def board(state, version):
    from agent_deck_tray import status

    title = "The board runs the current deck"
    if state.get("board") == "paused":
        return Check(False, title, "Updating the board now.", "")
    if state.get("board") != "connected":
        # Optional: the app shows your agents without one (use-without-board).
        return Check(True, "The board (optional)",
                     "No board connected: the menu bar shows your agents on its own. To add "
                     "the deck, plug a Pico into USB; a brand-new board needs MicroPython "
                     "first (Flash firmware).", action="flash")
    hello = state.get("hello") or {}
    if not hello and not status.no_deck(state):
        return Check(False, title, "Connected; waiting for the deck to answer.")
    if hello.get("v") == version:
        return Check(True, title, "Version {}.".format(version))
    if not hello:
        return Check(False, title, "The board runs no deck yet (or a stopped one).",
                     "Press Install the deck (or Board > Install agent-deck on the board in "
                     "the menu).", action="install_board")
    return Check(False, title, "The board has {}, this app ships {}.".format(
        hello.get("v"), version),
        "Press Install the deck (or Board > Update agent-deck on the board in the menu).",
        action="install_board")


def cmux_hooks(found=None):
    """cmux app: agents on PATH have cmux's hooks (Claude Code and Pi get them from cmux's
    wrappers, nothing to install)."""
    from agent_deck_tray import integrations

    title = "Your agents report to cmux"
    found = integrations.cmux_hooks() if found is None else found
    missing = [a for a, ok in found if not ok]
    if not missing:
        names = ", ".join(a for a, _ in found)
        return Check(True, title, "Hooks installed: {}. Claude Code and Pi need none.".format(
            names) if names else "Claude Code and Pi need no hooks; no other agents found.")
    return Check(False, title, "No cmux hooks yet for: {}.".format(", ".join(missing)),
                 "Press Install cmux hooks, then restart those agents (they load hooks at "
                 "start).", action="cmux_hooks")


def claude_hook(installed=None, on_path=None):
    """herdr app / herdr / cmux-tui: the agent-deck hook lets the deck answer Claude Code."""
    from agent_deck_tray import integrations

    title = "The deck can answer Claude Code"
    installed = integrations.claude_installed() if installed is None else installed
    if installed:
        return Check(True, title, "agent-deck hook in {}.".format(
            integrations.claude_settings()), action="remove_claude")
    on_path = bool(integrations.which("claude")) if on_path is None else on_path
    if not on_path:
        return Check(True, title, "Claude Code not found: nothing to do.")
    return Check(False, title, "Claude Code shows its status, but requests are answered in "
                 "the terminal.", "Press Connect Claude Code, then restart Claude. Your "
                 "settings.json is backed up first.", action="install_claude")


def opencode_plugin(installed=None, on_path=None, elsewhere=None):
    """herdr app / herdr / cmux-tui: the agent-deck plugin lets the deck answer OpenCode."""
    from agent_deck_tray import integrations

    title = "The deck can answer OpenCode"
    installed = integrations.opencode_installed() if installed is None else installed
    elsewhere = integrations.opencode_also_configured() if elsewhere is None else elsewhere
    if installed and elsewhere:
        return Check(False, title, "The plugin is loaded twice: from {} and from {}.".format(
            integrations.opencode_plugin_dir(), ", ".join(elsewhere)),
            "Remove the agent-deck entry from opencode.json's plugins.")
    if installed or elsewhere:
        return Check(True, title, "agent-deck plugin in {}.".format(
            integrations.opencode_plugin_dir() if installed else ", ".join(elsewhere)),
            action="remove_opencode" if installed else "")
    on_path = bool(integrations.which("opencode")) if on_path is None else on_path
    if not on_path:
        return Check(True, title, "OpenCode not found: nothing to do.")
    return Check(False, title, "OpenCode shows its status, but requests are answered in "
                 "the terminal.", "Press Connect OpenCode, then restart OpenCode.",
                 action="install_opencode")
