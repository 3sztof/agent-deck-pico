"""Setup guide window (`agent-deck guide`, also from the menu). A separate process: on macOS
Tk and the menu bar icon both need the main thread.

Steps, each with a live check (setup_checks.py) and, where the app can fix it, a button:

cmux app: cmux is installed; its socket is in password mode; Agent Deck has the same password
(saved in the Keychain from a hidden field here); your agents have cmux's hooks.
herdr app / herdr / cmux-tui: the multiplexer runs; (Linux) the serial port is yours; the deck
can answer Claude Code and OpenCode (the agent-deck hook and plugin).
Both: the board runs the current deck (Flash firmware / Install the deck).

The window is Tk on macOS (TkGuide) and GTK 3 on Linux (guide_gtk.py): uv's standalone Python
has a Tk without Xft, so on Linux it only had a bitmap font (docs/kb/tray-linux.md). Both show
the same checks, buttons and notes from this module.

Board actions need the serial port, which the running app holds: the guide asks the app to do
them (paths.send_request) and shows its progress from the status file.
The password field is cleared after saving; the password is never shown or logged.
"""

import subprocess
import sys

from agent_deck_tray import board, instance, integrations, keychain, macos, paths, setup_checks

INTRO = ("Agent Deck runs the bridge between cmux and the board. cmux only lets programs "
         "started outside it use its control socket in password mode, so the first two steps "
         "set that up. You set the password in cmux; Agent Deck keeps a copy in your macOS "
         "Keychain. Any program that knows it can control cmux, so pick a new one.")
INTRO_TUI = ("Agent Deck runs the bridge between {} and the board. Its socket is private to "
             "your user, so there is no password to set up. The deck sees every agent's "
             "status; to answer Claude Code and OpenCode from the deck, connect them below.")
BUTTONS = {"flash": "Flash firmware", "install_board": "Install the deck",
           "cmux_hooks": "Install cmux hooks", "install_claude": "Connect Claude Code",
           "remove_claude": "Disconnect", "install_opencode": "Connect OpenCode",
           "remove_opencode": "Disconnect"}
MAC = sys.platform == "darwin"
REVERT = ("To undo: set Socket control mode back to 'cmux processes only' in cmux, and press "
          "'Forget password' here.")


def checks(version=None):
    """The guide's steps for the backend in use, as setup_checks.Check results."""
    from agent_deck_tray import mode

    version = version or board.version()
    backend = mode.apply()
    st = paths.read_status()
    if not instance.running_pid():
        last = [setup_checks.Check(False, "Agent Deck is running", "The app isn't running, so "
                                   "nothing talks to the board.",
                                   "Start it from your app launcher, or `agent-deck start`.")]
    elif st.get("busy"):
        last = [setup_checks.Check(False, "The board runs the current deck",
                                   "Working: {}...".format(st["busy"]))]
    else:
        last = [setup_checks.board(st, version)]
    if backend != "cmux-app":
        first = [setup_checks.multiplexer_running()]
        if not MAC:
            first.append(setup_checks.serial_access())
        return first + [setup_checks.claude_hook(), setup_checks.opencode_plugin()] + last
    return [setup_checks.cmux_installed(), setup_checks.socket_mode(),
            setup_checks.password_works(), setup_checks.cmux_hooks()] + last


def act(action):
    """What a check's button does; returns the note to show. Board actions go to the running
    app (it holds the port). Shared by the Tk (macOS) and GTK (Linux) windows."""
    try:
        if action in paths.REQUESTS:
            paths.send_request(action)
            return ("Hold BOOTSEL on the Pico while you plug it in; the app flashes it "
                    "as soon as the RP2350 drive appears." if action == "flash" else
                    "Installing the deck (about a minute); the board shows a still "
                    "frame meanwhile.")
        if action == "cmux_hooks":
            ok, out = integrations.install_cmux_hooks(setup_checks.CMUX_CLI)
            return ("cmux hooks installed. Restart agents that were already running."
                    if ok else "cmux could not install the hooks: {}".format(out))
        if action == "install_claude":
            p = integrations.install_claude()
            return "Added the agent-deck hook to {} (backup next to it). Restart " \
                   "Claude Code.".format(p)
        if action == "remove_claude":
            integrations.remove_claude()
            return "Removed the agent-deck hook from {}.".format(integrations.claude_settings())
        if action == "install_opencode":
            p = integrations.install_opencode()
            return "Installed the plugin in {}. Restart OpenCode.".format(p)
        if action == "remove_opencode":
            integrations.remove_opencode()
            return "Removed the agent-deck plugin. Restart OpenCode."
    except (OSError, ValueError) as e:
        return "That didn't work: {}".format(e)
    return ""


def save_password(pw):
    """The cmux app's socket password from the field: checked against cmux, then saved."""
    if not pw:
        return "Type the password first."
    ok, why = setup_checks.login(pw)
    if not ok:
        return "cmux did not accept it ({}). Nothing saved.".format(why)
    try:
        keychain.set(pw)
    except OSError as e:
        return "Could not save to the Keychain: {}".format(e)
    return "Saved. The bridge uses it on its next connection (within a few seconds)."


def button(c):
    """The button label for a check, or None."""
    if c.action in BUTTONS and (not c.ok or c.action.startswith("remove_")
                                or c.action == "flash"):  # flash: the optional board step
        return BUTTONS[c.action]
    return None


def detail(c):
    return (c.detail + ("\n" + c.fix if c.fix and not c.ok else "")).strip()


ALL_SET = "All set. The icon's dot shows your agents' state."
MISSING = ("The setup guide needs Tk." if MAC else
           "The setup guide needs GTK 3 (Arch: sudo pacman -S gtk3).")


def available():
    """Can this machine show the guide? (Linux: GTK 3 through PyGObject; macOS: Tk.)"""
    import importlib.util

    if MAC:
        return importlib.util.find_spec("_tkinter") is not None
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
    except (ImportError, ValueError):
        return False
    return True


class TkGuide:
    """The guide on macOS."""

    def __init__(self):
        import tkinter as tk
        from tkinter import ttk

        from agent_deck_tray import mode

        self.ttk = ttk
        self.root = tk.Tk(className="Agent Deck")
        macos.dock_identity()  # the Dock shows "Agent Deck", not "Python 3.14"
        self.root.title("Agent Deck setup")
        self.root.geometry("640x640")
        self.version = board.version()
        self.backend = mode.apply()
        self.cmux_app = self.backend == "cmux-app"
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Agent Deck setup", font=("", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text=INTRO if self.cmux_app else INTRO_TUI.format(
                  mode.LABELS.get(self.backend, self.backend)),
                  wraplength=600, justify="left").pack(anchor="w", pady=(6, 12))
        self.rows = ttk.Frame(frame)
        self.rows.pack(fill="x")
        if self.cmux_app:
            pw = ttk.LabelFrame(frame, text="Socket password (same as in cmux)", padding=10)
            pw.pack(fill="x", pady=12)
            self.entry = ttk.Entry(pw, show="\u2022", width=32)
            self.entry.pack(side="left")
            self.entry.bind("<Return>", lambda e: self.save())
            ttk.Button(pw, text="Save", command=self.save).pack(side="left", padx=6)
            ttk.Button(pw, text="Forget password", command=self.forget).pack(side="left")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(0 if self.cmux_app else 12, 0))
        if self.cmux_app:
            ttk.Button(buttons, text="Open cmux Settings > Automation",
                       command=self.open_settings).pack(side="left")
        ttk.Button(buttons, text="Check again", command=self.check).pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=self.root.destroy).pack(side="right")
        self.note = ttk.Label(frame, text="", wraplength=600, justify="left")
        self.note.pack(anchor="w", pady=(10, 0))
        ttk.Label(frame, text=REVERT if self.cmux_app else "", wraplength=600, justify="left",
                  foreground="gray").pack(anchor="w", side="bottom")
        self.check()
        self.root.after(3000, self._tick)

    def _tick(self):
        self.check(quiet=True)
        self.root.after(3000, self._tick)

    def check(self, quiet=False):
        ttk = self.ttk
        for w in self.rows.winfo_children():
            w.destroy()
        results = checks(self.version)
        for i, c in enumerate(results, 1):
            row = ttk.Frame(self.rows)
            row.pack(fill="x", pady=4)
            ttk.Label(row, text="\u2713" if c.ok else "\u2717", width=2,
                      foreground="#2e9e5b" if c.ok else "#d64545",
                      font=("", 16, "bold")).pack(side="left", anchor="n")
            if button(c):
                ttk.Button(row, text=button(c),
                           command=lambda a=c.action: self.act(a)).pack(side="right", anchor="n")
            body = ttk.Frame(row)
            body.pack(side="left", fill="x", expand=True)
            ttk.Label(body, text="{}. {}".format(i, c.title), font=("", 13, "bold")).pack(
                anchor="w")
            if detail(c):
                ttk.Label(body, text=detail(c), wraplength=440, justify="left").pack(
                    anchor="w")
        if not quiet and all(c.ok for c in results):
            self.note.config(text=ALL_SET)

    def save(self):
        pw = self.entry.get()
        self.entry.delete(0, "end")
        self.note.config(text=save_password(pw))
        self.check(quiet=True)

    def act(self, action):
        note = act(action)
        if note:
            self.note.config(text=note)
        self.check(quiet=True)

    def forget(self):
        keychain.delete()
        self.note.config(text="Removed the password from the Keychain.")
        self.check(quiet=True)

    def open_settings(self):
        subprocess.Popen([setup_checks.CMUX_CLI, "settings", "automation"])

    def run(self):
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(500, lambda: self.root.attributes("-topmost", False))
        self.root.mainloop()


def main():
    if MAC:
        TkGuide().run()
    else:
        from agent_deck_tray import guide_gtk

        guide_gtk.GtkGuide().run()
    return 0
