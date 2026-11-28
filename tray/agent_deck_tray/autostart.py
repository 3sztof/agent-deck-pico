"""Start at login (a per-user LaunchAgent) and an app bundle in ~/Applications, so Spotlight
and Launchpad find Agent Deck. macOS only; nothing needs admin rights.

The bundle's launcher runs `agent-deck start`, which starts the tray in the background and
exits: if the bundle's own process became the tray, macOS would treat it as a hung app.
"""

import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

LABEL = "io.github.3sztof.agent-deck"
NAME = "Agent Deck"


def _sibling(name):
    p = Path(sys.executable).parent / name
    if p.is_file():
        return str(p)
    return shutil.which(name)


def tray_command():
    exe = _sibling("agent-deck-tray")
    return [exe] if exe else [sys.executable, "-m", "agent_deck_tray", "tray"]


def start_command():
    exe = _sibling("agent-deck")
    return [exe, "start"] if exe else [sys.executable, "-m", "agent_deck_tray", "start"]


def agent_path():
    return Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")


def app_path():
    return Path.home() / "Applications" / (NAME + ".app")


def launch_agent_plist(cmd):
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": cmd,
        "RunAtLoad": True,
        "ProcessType": "Interactive",
        "LimitLoadToSessionType": "Aqua",  # GUI login session only
        # LaunchAgents get a bare PATH: keep Homebrew and ~/.local/bin (uv, cmux) reachable.
        "EnvironmentVariables": {"PATH": ":".join([
            str(Path.home() / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin",
            "/Applications/cmux.app/Contents/Resources/bin", "/usr/bin", "/bin", "/usr/sbin",
            "/sbin"])},
    })


def login_enabled():
    return agent_path().exists()


def enable_login():
    p = agent_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(launch_agent_plist(tray_command()))
    return p


def disable_login():
    p = agent_path()
    if p.exists():
        p.unlink()
        return True
    return False


def info_plist(version):
    return plistlib.dumps({
        "CFBundleName": NAME,
        "CFBundleDisplayName": NAME,
        "CFBundleIdentifier": LABEL,
        "CFBundleExecutable": "agent-deck",
        "CFBundleIconFile": "AgentDeck.icns",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "LSUIElement": True,  # menu bar only: no Dock icon
        "NSHighResolutionCapable": True,
    })


def write_app(version, path=None, cmd=None):
    path = path or app_path()
    contents = path / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(parents=True, exist_ok=True)
    (contents / "Info.plist").write_bytes(info_plist(version))
    launcher = contents / "MacOS" / "agent-deck"
    launcher.write_text("#!/bin/sh\nexec " + " ".join(shlex.quote(a) for a in
                                                     (cmd or start_command())) + "\n")
    launcher.chmod(0o755)
    try:
        from agent_deck_tray.icons import app_icon

        app_icon(1024).save(contents / "Resources" / "AgentDeck.icns")
    except Exception:
        pass  # the bundle still works, with a generic icon
    return path


def remove_app():
    p = app_path()
    if p.exists():
        shutil.rmtree(p)
        return True
    return False


def open_path(path):
    subprocess.Popen(["open", str(path)])
