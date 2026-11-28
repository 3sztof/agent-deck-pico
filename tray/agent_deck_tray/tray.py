"""The menu bar app: runs the bridge (cmux <-> board) and shows your agents.

    3 working, 1 needs you
      PICO / Restructure - NEEDS YOU (1 waiting)     click: open the tab in cmux
      OC | Deck themes - WORKING 12m
    ---
    Board: connected, up to date
    Install agent-deck on the board
    ---
    Setup guide...
    Start at login
    Open log
    Quit Agent Deck

The icon's dot follows the deck's LED: amber needs you, red failed / problem, green finished,
blue working, grey no board, none idle.

AppKit may only be touched from the main thread (pystray owns it): every menu and icon update
goes through _on_main. The bridge runs in its own threads.
"""

import logging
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
    paths,
    setup_checks,
    status,
)

log = logging.getLogger("agent-deck")


def dark_mode():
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
        import pystray

        self.pystray = pystray
        # Same process reads and writes the Keychain item: no "allow access" prompts later.
        bridge.keychain_password = keychain.get
        self.bridge = bridge.Bridge(bridge.Cmux(), context=settings.CONTEXT)
        self.service = bridge.Service(self.bridge, on_state=self._on_state)
        self.version = board.version()
        self.state = self.service.state()
        self.dark = dark_mode()
        self.key = None
        self.busy = ""  # a board install in progress: its current step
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
        while not self.stop.wait(5):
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
        self.state = state
        try:
            paths.write_status(state)
        except OSError:
            pass
        self.refresh()

    def refresh(self):
        _on_main(self._refresh_now)

    def _refresh_now(self):
        try:
            lv = "run" if self.busy else status.level(self.state)
            key = (lv, self.dark)
            if key != self.key:
                self.key = key
                self.icon.icon = icons.tray_icon(lv, self.dark)
            self.icon.title = "Agent Deck: " + status.summary(self.state)
            self.icon.update_menu()
        except Exception:
            log.exception("menu refresh failed")

    # -- menu --
    def _items(self):
        Item, sep = self.pystray.MenuItem, self.pystray.Menu.SEPARATOR
        st = self.state
        yield Item(status.summary(st), None, enabled=False)
        for row in status.rows(st)[:12]:
            yield Item("   " + row.label, self._opener(row.id))
        yield sep
        line = ("Board: " + self.busy) if self.busy else status.board_line(st, self.version)
        yield Item(line, None, enabled=False)
        verb = "Update" if status.needs_update(st, self.version) else "Install"
        yield Item("{} agent-deck on the board".format(verb), self.install_board,
                   enabled=not self.busy)
        yield sep
        yield Item("Setup guide...", lambda *_: self.open_guide())
        yield Item("Start at login", self.toggle_login,
                   checked=lambda _: autostart.login_enabled())
        yield Item("Open log", lambda *_: autostart.open_path(paths.log_file()))
        yield Item("Quit Agent Deck", self.quit)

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
