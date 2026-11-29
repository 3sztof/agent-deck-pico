"""The menu bar app: runs the bridge (cmux <-> board) and shows your agents.

Top level: a summary, one row per agent tab (click: open it in cmux), and only what needs
doing (a board update, an app update). Board and Settings are submenus.

The icon's dot follows the deck's LED: amber needs you, red failed / problem, green finished,
blue working, none idle. A dimmed, hollow deck means no board is connected.

AppKit may only be touched from the main thread (pystray owns it): every menu and icon update
goes through _on_main. The bridge runs in its own threads.
"""

import logging
import os
import subprocess
import sys
import threading
import time
import traceback

import bridge  # bundled host/bridge.py (agent_deck_tray/__init__ puts it on sys.path)
import settings
from agent_deck_tray import (
    __version__,
    autostart,
    board,
    icons,
    keychain,
    mode,
    paths,
    setup_checks,
    status,
    updates,
)

log = logging.getLogger("agent-deck")


def dark_mode():
    if sys.platform != "darwin":
        return True  # Waybar / most Linux panels are dark; the icon reads on both
    try:
        r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                           capture_output=True, text=True, timeout=3)
        return "Dark" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return True


def _on_main(fn):
    try:
        from PyObjCTools import AppHelper

        AppHelper.callAfter(fn)
    except ImportError:
        fn()


class TrayApp:
    def __init__(self):
        if sys.platform.startswith("linux"):  # SNI tray, not the X11 fallback (no Wayland)
            os.environ.setdefault("PYSTRAY_BACKEND", "appindicator")
        import pystray

        self.pystray = pystray
        self.backend = mode.apply()
        log.info("mode: %s", mode.describe())
        # Same process reads and writes the Keychain item: no "allow access" prompts later.
        if sys.platform == "darwin":
            bridge.keychain_password = keychain.get
        self.bridge = bridge.create(context=settings.CONTEXT)
        self.service = bridge.Service(self.bridge, on_state=self._on_state)
        self.can_open = getattr(self.bridge, "CAN_FOCUS", True)
        self.version = board.version()
        self.state = dict(self.service.state(), backend=self.backend)
        self.dark = dark_mode()
        self.key = None
        self.busy = ""  # a board install in progress: its current step
        self.release = updates.check(paths.state_dir() / "updates.json",
                                     fetch=lambda repo: None)  # cached answer, no request
        self.stop = threading.Event()
        self.icon = pystray.Icon("agent-deck", icon=icons.tray_icon("noboard", self.dark),
                                 title="Agent Deck", menu=pystray.Menu(self._items))

    # -- lifecycle --
    def run(self):
        def setup(icon):
            icon.visible = True
            bridge.start_events(self.bridge, self.stop)
            threading.Thread(target=self._bridge_loop, name="bridge", daemon=True).start()
            threading.Thread(target=self._housekeeping, name="housekeeping",
                             daemon=True).start()

        log.info("Agent Deck %s started (Python %s)", __version__, sys.version.split()[0])
        self.icon.run(setup=setup)
        self.stop.set()
        self.service.stop.set()
        log.info("Agent Deck stopped")

    def _bridge_loop(self):
        while not self.stop.is_set():
            try:
                self.service.run()
            except Exception:
                log.error("bridge crashed, restarting in 5 s\n%s", traceback.format_exc())
                time.sleep(5)

    def _housekeeping(self):
        first_check = time.monotonic() + 4
        checked = False
        last_update_check = 0.0
        while not self.stop.wait(5):
            # first look at GitHub a minute after start (not during login), then hourly;
            # updates.check itself asks at most once a day
            if time.monotonic() - last_update_check > 3600 and \
                    time.monotonic() > first_check + 56:
                last_update_check = time.monotonic()
                self._check_updates()
            dark = dark_mode()
            if dark != self.dark:
                self.dark = dark
                self.refresh()
            else:
                self.refresh()  # elapsed times in the menu
            if not checked and time.monotonic() > first_check:
                checked = True
                self._first_run_guide()

    def _first_run_guide(self):
        """Open the guide once at start when the app can't reach cmux on its own."""
        if self.state.get("cmux") not in (None, "ok"):
            log.info("cmux refused the bridge: opening the setup guide")
            self.open_guide()

    def quit(self, *_):
        self.stop.set()
        self.service.stop.set()
        _on_main(self.icon.stop)

    # -- state --
    def _on_state(self, state):
        self.state = state = dict(state, backend=self.backend)
        try:
            paths.write_status(state)
        except OSError:
            pass
        self.refresh()

    def refresh(self):
        _on_main(self._refresh_now)

    def _refresh_now(self):
        try:
            lv, connected = status.icon_parts(self.state)
            if self.busy:
                lv, connected = "run", True
            key = (lv, connected, self.dark)
            if key != self.key:
                self.key = key
                self.icon.icon = icons.tray_icon(lv, self.dark, board=connected)
            self.icon.title = "Agent Deck: " + status.summary(self.state)
            self.icon.update_menu()
        except Exception:
            log.exception("menu refresh failed")

    # -- menu --
    def _items(self):
        Item, Menu, sep = self.pystray.MenuItem, self.pystray.Menu, self.pystray.Menu.SEPARATOR
        st = self.state
        yield Item(status.summary(st), None, enabled=False)
        for row in status.rows(st)[:12]:
            yield Item("   " + row.label, self._opener(row.id) if self.can_open else None,
                       enabled=self.can_open)
        # Only what needs doing gets a top-level line.
        attention = ("Board: " + self.busy) if self.busy else status.board_attention(
            st, self.version)
        newer = updates.available(self.release, __version__)
        if attention or newer:
            yield sep
        if attention:
            yield Item(attention, self.install_board, enabled=not self.busy)
        if newer:
            yield Item("Update Agent Deck to {}".format(newer), self.update_app)
        yield sep
        line = ("Board: " + self.busy) if self.busy else status.board_line(st, self.version)
        verb = "Update" if status.needs_update(st, self.version) else "Reinstall"
        yield Item("Board", Menu(
            Item(line, None, enabled=False),
            Item("Board code: {}".format((st.get("hello") or {}).get("v") or "unknown"),
                 None, enabled=False),
            Item("{} agent-deck on the board".format(verb), self.install_board,
                 enabled=not self.busy and st.get("board") == "connected"),
        ))
        yield Item("Mode: " + mode.describe(), Menu(*self._mode_items()))
        yield Item("Settings", Menu(
            Item("Setup guide...", lambda *_: self.open_guide()),
            Item("Start at login", self.toggle_login,
                 checked=lambda _: autostart.login_enabled()),
            Item("Check for updates", self.check_updates_now),
            Item("Open log", lambda *_: autostart.open_path(paths.log_file())),
            Item("Agent Deck {}".format(__version__), None, enabled=False),
        ))
        yield Item("Quit Agent Deck", self.quit)

    def _mode_items(self):
        Item = self.pystray.MenuItem
        for m in mode.MODES:
            if not mode.available(m):
                continue
            label = mode.LABELS[m]
            if m == mode.AUTO:
                label = "Automatic (now {})".format(self._auto_backend())
            yield Item(label, self._mode_setter(m), radio=True,
                       checked=lambda _, m=m: mode.saved() == m)

    @staticmethod
    def _auto_backend():
        saved = settings.BACKEND
        settings.BACKEND = None
        try:
            return bridge.backend()
        finally:
            settings.BACKEND = saved

    def _mode_setter(self, m):
        def choose(*_):
            if m == mode.saved():
                return
            mode.save(m)
            log.info("mode changed to %s: restarting", m)
            self.restart()
        return choose

    def restart(self):
        """Start a new copy once this one has let go of the lock and the port."""
        cmd = autostart.tray_command()
        subprocess.Popen([sys.executable, "-c",
                          "import subprocess,sys,time\n"
                          "from agent_deck_tray import instance\n"
                          "for _ in range(100):\n"
                          "    if not instance.running_pid(): break\n"
                          "    time.sleep(0.1)\n"
                          "subprocess.Popen(sys.argv[1:], start_new_session=True)\n"] + cmd,
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.quit()

    # -- app updates (GitHub releases) --
    def _check_updates(self, force=False):
        before = updates.available(self.release, __version__)
        self.release = updates.check(paths.state_dir() / "updates.json", force=force)
        if updates.available(self.release, __version__) != before:
            self.refresh()

    def check_updates_now(self, *_):
        def work():
            self._check_updates(force=True)
            newer = updates.available(self.release, __version__)
            if newer:
                self.notify("Agent Deck {} is available: choose it in the menu.".format(newer))
            elif self.release.get("latest"):
                self.notify("Agent Deck {} is the latest.".format(__version__))
            else:
                self.notify("No release found on GitHub yet.")
        threading.Thread(target=work, daemon=True).start()

    def update_app(self, *_):
        newer = updates.available(self.release, __version__)
        if not newer:
            return
        try:
            updates.start_update(newer)  # the click is the confirmation; Terminal shows it
        except (OSError, ValueError) as e:
            self.notify("Could not start the update: {}".format(e))

    def _opener(self, tab_id):
        def open_tab(*_):
            def go():
                ok, why = self.bridge.focus({"id": tab_id})
                if not ok:
                    self.notify("Could not open the tab: " + why)
            threading.Thread(target=go, daemon=True).start()
        return open_tab

    def notify(self, message):
        log.info("notification: %s", message)
        _on_main(lambda: self._notify_now(message))

    def _notify_now(self, message):
        try:
            self.icon.notify(message, "Agent Deck")
        except Exception:
            pass

    def toggle_login(self, *_):
        if autostart.login_enabled():
            autostart.disable_login()
        else:
            autostart.enable_login()
        self.refresh()

    def open_guide(self):
        subprocess.Popen([sys.executable, "-m", "agent_deck_tray", "guide"],
                         start_new_session=True)

    # -- board install --
    def install_board(self, *_):
        if self.busy:
            return
        threading.Thread(target=self._install, name="install", daemon=True).start()

    def _install(self):
        def step(name):
            self.busy = name
            self.refresh()

        try:
            step("staging files")
            v = board.stage(paths.stage_dir())
            port = self.state.get("port") or self.service.port or bridge.find_port()
            step("pausing the bridge")
            if not self.service.pause(timeout=10):
                raise board.InstallError("the bridge did not release the serial port")
            board.install(paths.stage_dir(), port, progress=step)
            log.info("board updated to %s on %s", v, port)
            self.notify("agent-deck {} is on the board".format(v))
        except Exception as e:
            log.error("board install failed: %s", e)
            self.notify("Board install failed: {}".format(e))
        finally:
            self.busy = ""
            self.service.resume()
            self.refresh()


def main():
    paths.setup_logging()
    from agent_deck_tray import instance

    lock = instance.Lock()
    if not lock.acquire():
        log.info("already running (pid %s)", instance.running_pid())
        return 0
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

        NSApplication.sharedApplication().setActivationPolicy_(
            NSApplicationActivationPolicyAccessory)  # no Dock icon
    except Exception:
        pass
    app = TrayApp()
    import signal

    signal.signal(signal.SIGTERM, lambda *_: app.quit())  # `agent-deck stop`, logout
    try:
        app.run()
    finally:
        lock.release()
    return 0


__all__ = ("main", "TrayApp", "setup_checks")
