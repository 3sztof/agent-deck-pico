"""Setup guide window (`agent-deck guide`, also from the menu). A separate process: on macOS
Tk and the menu bar icon both need the main thread.

Steps, each with a live check (setup_checks.py):
1. cmux is installed.
2. cmux's socket is in password mode (Settings > Automation).
3. Agent Deck has the same password (saved in the Keychain from a hidden field here).
4. The board is connected and runs the current deck (state written by the running app).

The password field is cleared after saving; the password is never shown or logged.
"""

import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from agent_deck_tray import board, keychain, paths, setup_checks

INTRO = ("Agent Deck runs the bridge between cmux and the board. cmux only lets programs "
         "started outside it use its control socket in password mode, so the first two steps "
         "set that up. You set the password in cmux; Agent Deck keeps a copy in your macOS "
         "Keychain. Any program that knows it can control cmux, so pick a new one.")
INTRO_TUI = ("Agent Deck runs the bridge between your terminal multiplexer (herdr or "
             "cmux-tui) and the board. Its socket is private to your user, so there is no "
             "password to set up.")
MAC = sys.platform == "darwin"
REVERT = ("To undo: set Socket control mode back to 'cmux processes only' in cmux, and press "
          "'Forget password' here.")


class Guide:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Agent Deck setup")
        self.root.geometry("620x560")
        self.version = board.version()
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Agent Deck setup", font=("", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text=INTRO if MAC else INTRO_TUI, wraplength=580,
                  justify="left").pack(anchor="w", pady=(6, 12))
        self.rows = ttk.Frame(frame)
        self.rows.pack(fill="x")
        if MAC:
            pw = ttk.LabelFrame(frame, text="Socket password (same as in cmux)", padding=10)
            pw.pack(fill="x", pady=12)
            self.entry = ttk.Entry(pw, show="\u2022", width=32)
            self.entry.pack(side="left")
            self.entry.bind("<Return>", lambda e: self.save())
            ttk.Button(pw, text="Save", command=self.save).pack(side="left", padx=6)
            ttk.Button(pw, text="Forget password", command=self.forget).pack(side="left")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(0 if MAC else 12, 0))
        if MAC:
            ttk.Button(buttons, text="Open cmux Settings > Automation",
                       command=self.open_settings).pack(side="left")
        ttk.Button(buttons, text="Check again", command=self.check).pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=self.root.destroy).pack(side="right")
        self.note = ttk.Label(frame, text="", wraplength=580, justify="left")
        self.note.pack(anchor="w", pady=(10, 0))
        ttk.Label(frame, text=REVERT if MAC else "", wraplength=580, justify="left",
                  foreground="gray").pack(anchor="w", side="bottom")
        self.check()
        self.root.after(3000, self._tick)

    def _tick(self):
        self.check(quiet=True)
        self.root.after(3000, self._tick)

    def checks(self):
        if not MAC:
            return [setup_checks.multiplexer_running(), setup_checks.serial_access(),
                    setup_checks.board(paths.read_status(), self.version)]
        return [setup_checks.cmux_installed(), setup_checks.socket_mode(),
                setup_checks.password_works(),
                setup_checks.board(paths.read_status(), self.version)]

    def check(self, quiet=False):
        for w in self.rows.winfo_children():
            w.destroy()
        results = self.checks()
        for i, c in enumerate(results, 1):
            row = ttk.Frame(self.rows)
            row.pack(fill="x", pady=4)
            mark = "\u2713" if c.ok else "\u2717"
            ttk.Label(row, text=mark, width=2,
                      foreground="#2e9e5b" if c.ok else "#d64545",
                      font=("", 16, "bold")).pack(side="left", anchor="n")
            body = ttk.Frame(row)
            body.pack(side="left", fill="x", expand=True)
            ttk.Label(body, text="{}. {}".format(i, c.title), font=("", 13, "bold")).pack(
                anchor="w")
            text = c.detail + ("\n" + c.fix if c.fix and not c.ok else "")
            if text.strip():
                ttk.Label(body, text=text.strip(), wraplength=540, justify="left").pack(
                    anchor="w")
        if not quiet and all(c.ok for c in results):
            self.note.config(text="All set. The menu bar icon's dot shows your agents' state.")

    def save(self):
        pw = self.entry.get()
        self.entry.delete(0, "end")
        if not pw:
            self.note.config(text="Type the password first.")
            return
        ok, why = setup_checks.login(pw)
        if not ok:
            self.note.config(text="cmux did not accept it ({}). Nothing saved.".format(why))
            return
        try:
            keychain.set(pw)
        except OSError as e:
            self.note.config(text="Could not save to the Keychain: {}".format(e))
            return
        self.note.config(text="Saved. The bridge uses it on its next connection (within a "
                              "few seconds).")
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
    from agent_deck_tray import mode

    mode.apply()
    Guide().run()
    return 0
