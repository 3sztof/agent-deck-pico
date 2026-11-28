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


def board(state, version):
    title = "The board runs the current deck"
    if state.get("board") == "paused":
        return Check(False, title, "Updating the board now.", "")
    if state.get("board") != "connected":
        return Check(False, title, "No board found.",
                     "Plug the Pico into USB. A brand-new board needs the Pimoroni "
                     "MicroPython firmware first: see the repo README, 'Flash the firmware'.")
    hello = state.get("hello") or {}
    if hello.get("v") == version:
        return Check(True, title, "Version {}.".format(version))
    return Check(False, title, "The board has {}, this app ships {}.".format(
        hello.get("v") or "an older deck", version),
        "Choose 'Install agent-deck on the board' in the menu.")
