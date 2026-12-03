"""Start at login and an app entry, so the launcher finds Agent Deck. Nothing needs admin rights.

macOS: a per-user LaunchAgent and an app bundle in ~/Applications (Spotlight, Launchpad).
Linux: an XDG autostart entry (~/.config/autostart) and a desktop entry in
~/.local/share/applications (app launchers such as Walker, rofi, GNOME).

The bundle's launcher runs `agent-deck start`, which starts the tray in the background and
exits: if the bundle's own process became the tray, macOS would treat it as a hung app.
"""

import os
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


def bundle_python(app=None):
    """macOS: the Python inside Agent Deck.app (a link written by write_app), or None. A
    window started from it shows in the Dock as "Agent Deck": macOS names a process after
    the bundle its executable is in, and renaming a plain Python at runtime doesn't hold
    (docs/kb/workflow.md, 2026-12-03)."""
    p = (app or app_path()) / "Contents" / "MacOS" / "python"
    # Only the same interpreter this app runs on: after an update to another Python the
    # link points at the old one, whose compiled modules wouldn't match (`agent-deck install`
    # rewrites it).
    if not MAC or not p.exists() or os.path.realpath(p) != os.path.realpath(sys.executable):
        return None
    return p


def link_python(app=None):
    """Point the bundle's python link at this interpreter, when the bundle exists (the
    tray calls this at start, so updates and older installs get it without a reinstall)."""
    contents = (app or app_path()) / "Contents" / "MacOS"
    if not MAC or not contents.is_dir():
        return False
    py, real = contents / "python", os.path.realpath(sys.executable)
    if py.is_symlink() and os.readlink(py) == real:
        return True
    try:
        py.unlink(missing_ok=True)
        py.symlink_to(real)
    except OSError:
        return False
    return True


def window_command(*args):
    """argv and env for a window process (the setup guide, the settings windows)."""
    py = bundle_python()
    if py is None:
        return [sys.executable, "-m", "agent_deck_tray", *args], None
    # The link loses the venv (pyvenv.cfg sits next to the real executable), so pass the
    # app's packages explicitly.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    return [str(py), "-m", "agent_deck_tray", *args], env


def tray_command():
    exe = _sibling("agent-deck-tray")
    return [exe] if exe else [sys.executable, "-m", "agent_deck_tray", "tray"]


def start_command():
    exe = _sibling("agent-deck")
    return [exe, "start"] if exe else [sys.executable, "-m", "agent_deck_tray", "start"]


MAC = sys.platform == "darwin"


def _xdg(var, default):
    return Path(os.environ.get(var) or Path.home() / default)


def agent_path():
    if not MAC:
        return _xdg("XDG_CONFIG_HOME", ".config") / "autostart" / (LABEL + ".desktop")
    return Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")


def app_path():
    if not MAC:
        return _xdg("XDG_DATA_HOME", ".local/share") / "applications" / (LABEL + ".desktop")
    return Path.home() / "Applications" / (NAME + ".app")


def desktop_entry(cmd, autostart=False, icon=None):
    """A freedesktop.org desktop entry that runs cmd."""
    def quote(a):
        if not any(c in a for c in " \t\n\"'\\><~|&;$*?#()`"):
            return a
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`") \
            .replace("$", "\\$") + '"'
    lines = ["[Desktop Entry]", "Type=Application", "Name=" + NAME,
             "Comment=USB status deck for your coding agents",
             "Exec=" + " ".join(quote(a).replace("%", "%%") for a in cmd),
             "Terminal=false", "Categories=Utility;Development;"]
    if icon:
        lines.append("Icon=" + str(icon))
    if autostart:
        lines += ["X-GNOME-Autostart-enabled=true", "NoDisplay=true"]
    return "\n".join(lines) + "\n"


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
    if MAC:
        p.write_bytes(launch_agent_plist(tray_command()))
    else:
        p.write_text(desktop_entry(tray_command(), autostart=True))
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


def icon_png():
    """Linux: the app icon for launchers, in the user's icon theme folder."""
    return _xdg("XDG_DATA_HOME", ".local/share") / "icons" / "hicolor" / "512x512" / "apps" / (
        LABEL + ".png")


LSREGISTER = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/"
              "LaunchServices.framework/Support/lsregister")


def write_app(version, path=None, cmd=None, register=True):
    if not MAC:
        path = path or app_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        icon = None
        try:
            from agent_deck_tray.icons import app_icon

            icon = icon_png()
            icon.parent.mkdir(parents=True, exist_ok=True)
            app_icon(512).save(icon)
        except Exception:
            icon = None  # the entry still works, with the launcher's default icon
        path.write_text(desktop_entry(cmd or start_command(), icon=icon))
        return path
    path = path or app_path()
    contents = path / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(parents=True, exist_ok=True)
    (contents / "Info.plist").write_bytes(info_plist(version))
    launcher = contents / "MacOS" / "agent-deck"
    launcher.write_text("#!/bin/sh\nexec " + " ".join(shlex.quote(a) for a in
                                                     (cmd or start_command())) + "\n")
    launcher.chmod(0o755)
    link_python(path)  # windows start from here: bundle_python()
    try:
        from agent_deck_tray.icons import write_icns

        write_icns(contents / "Resources" / "AgentDeck.icns")
    except Exception:
        pass  # the bundle still works, with a generic icon
    if register:  # Finder and Spotlight cache bundle icons: make them read the new one
        os.utime(path)
        try:
            subprocess.run([LSREGISTER, "-f", str(path)], capture_output=True, timeout=10,
                           check=False)
        except (OSError, subprocess.SubprocessError):
            pass
    return path


def remove_app():
    if not MAC:
        icon_png().unlink(missing_ok=True)
    p = app_path()
    if p.is_dir():
        shutil.rmtree(p)
        return True
    if p.exists():
        p.unlink()
        return True
    return False


def open_path(path, edit=False):
    """Open path with its default app; edit=True: in the default text editor (macOS `open -t`,
    so a .py file doesn't open in an IDE that runs it)."""
    if MAC:
        subprocess.Popen(["open", "-t", str(path)] if edit else ["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
