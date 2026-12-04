"""The menu bar app: runs the bridge (cmux <-> board) and shows your agents.

Top level: a summary, one row per agent tab (click: open it in cmux), and only what needs
doing (a board install or update, an app update). Board, Mode and Settings are submenus.

The icon's dot follows the deck's LED: amber needs you, red failed / problem, green finished,
blue working, none idle. A dimmed, hollow deck means no board is connected.

The menu is built as menu.Item rows; the icon object (linux_tray.Icon on Linux, PystrayIcon on
macOS) rebuilds it only when its structure changes, so an open menu stays open. AppKit and
GLib may only be touched from their main thread: the icon objects move every update there.
The bridge runs in its own threads.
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
    firmware,
    icons,
    integrations,
    keychain,
    macos,
    menu,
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


class PystrayIcon:
    """pystray behind the same small interface as linux_tray.Icon: macOS, and Linux when
    linux_tray can't load. The menu is rebuilt only when its structure changes; on macOS
    text and checkmarks change in the open NSMenu (macos.update_menu)."""

    def __init__(self, title, image_fn):
        if sys.platform.startswith("linux"):  # SNI tray, not the X11 fallback (no Wayland)
            os.environ.setdefault("PYSTRAY_BACKEND", "appindicator")
        import pystray

        self.pystray = pystray
        self.image_fn = image_fn
        self.items = []
        self.structure = None
        self.icon = pystray.Icon("agent-deck", icon=image_fn(44), title=title,
                                 menu=pystray.Menu(lambda: menu.to_pystray(self.items,
                                                                           pystray)))

    def run(self, setup):
        def ready(icon):
            icon.visible = True
            setup(self)
        self.icon.run(setup=ready)

    def stop(self):
        _on_main(self.icon.stop)

    def set_icon(self, level=None, connected=True):
        def now():
            self.icon.icon = self.image_fn(44)
            # macOS: replace pystray's flat PNG with a template image that matches the
            # other menu bar icons (pystray's setter above runs first, on this thread)
            macos.set_status_image(self.icon, level, connected)
        _on_main(now)

    def set_title(self, title):
        _on_main(lambda: setattr(self.icon, "title", title))

    def set_menu(self, items):
        def now():
            key = menu.structure(items)
            self.items = items
            if key != self.structure or not macos.update_menu(self.icon, items):
                self.structure = key
                self.icon.update_menu()
                macos.set_menu_dots(self.icon, items)  # pystray has no item images
        _on_main(now)

    def notify(self, message, title="Agent Deck"):
        _on_main(lambda: self.icon.notify(message, title))


def make_icon(title, image_fn):
    if sys.platform.startswith("linux"):
        from agent_deck_tray import linux_tray

        cls = linux_tray.load()
        if cls:
            try:
                return cls(title, image_fn)
            except Exception as e:
                log.warning("own tray item failed (%s): using pystray", e)
    return PystrayIcon(title, image_fn)


class TrayApp:
    def __init__(self):
        self.backend = mode.apply()
        self.mode_text = mode.describe()
        self.auto_backend = mode.auto_backend()
        self.sessions = []
        log.info("mode: %s", self.mode_text)
        # Same process reads and writes the Keychain item: no "allow access" prompts later.
        if sys.platform == "darwin":
            bridge.keychain_password = keychain.get
        self.bridge = bridge.create(context=settings.CONTEXT)
        self.service = bridge.Service(self.bridge, on_state=self._on_state)
        self.can_open = getattr(self.bridge, "CAN_FOCUS", True)
        self.version = board.version()
        self.state = dict(self.service.state(), backend=self.backend)
        self.dark = dark_mode()
        self.key = ("noboard", False, self.dark)
        self.busy = ""  # a board install in progress: its current step
        self.virtual = None  # the virtual deck window's process (toggle_virtual)
        self.release = updates.check(paths.state_dir() / "updates.json",
                                     fetch=lambda repo: None)  # cached answer, no request
        self.stop = threading.Event()
        self._refresh_lock = threading.Lock()
        autostart.link_python()  # the guide and settings show as "Agent Deck" in the Dock
        self.icon = make_icon("Agent Deck", self._image)
        self.icon.set_menu(self._items())

    def _image(self, size):
        lv, connected, dark = self.key
        return icons.tray_icon(lv, dark, size=size, board=connected)

    # -- lifecycle --
    def run(self):
        def setup(icon):
            bridge.start_events(self.bridge, self.stop)
            self.service.serve_virtual(self.stop)  # the virtual deck window connects here
            self._register_shortcut()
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
        try:
            integrations.refresh()  # after an app update: the installed hook and plugin
        except OSError as e:
            log.warning("could not refresh the agent integrations: %s", e)
        tick = 0
        while not self.stop.wait(1):  # requests from the setup guide each second
            self._take_request()
            tick += 1
            if tick % 5:
                continue
            # first look at GitHub a minute after start (not during login), then hourly;
            # updates.check itself asks at most once a day
            if time.monotonic() - last_update_check > 3600 and \
                    time.monotonic() > first_check + 56:
                last_update_check = time.monotonic()
                self._check_updates()
            self.dark = dark_mode()
            if self.backend in mode.SESSION_MODES and mode.saved() != mode.AUTO:
                try:
                    self.sessions = mode.sessions(self.backend)
                except Exception as e:
                    log.debug("sessions: %s", e)
            v = getattr(self, "virtual", None)
            if v is not None and v.poll() is not None and not self.stop.is_set():
                # closed from its own window (Escape, the close button): stays closed
                self.virtual = None
                (paths.state_dir() / "virtual-deck").unlink(missing_ok=True)
            self.refresh()  # elapsed times in the menu
            if not checked and time.monotonic() > first_check:
                checked = True
                if (paths.state_dir() / "virtual-deck").exists():
                    self.show_virtual()  # it was open when the app last quit
                self._first_run_guide()

    def _first_run_guide(self):
        """Open the guide once at start when something needs setting up: cmux refuses the
        bridge, or the very first start (no board yet, agents not connected)."""
        first = not (paths.state_dir() / "guide-shown").exists()
        if self.state.get("cmux") not in (None, "ok") or first:
            log.info("opening the setup guide (%s)", "first start" if first else "cmux refused")
            (paths.state_dir() / "guide-shown").touch()
            self.open_guide()

    def _take_request(self):
        """What the setup guide or a settings window asked for (they can't use the serial
        port or the bridge themselves)."""
        action = paths.take_request()
        if action == "install_board":
            self.install_board()
        elif action == "flash":
            self.flash_firmware()
        elif action == "restart" and not self.busy:
            log.info("bridge settings changed: restarting")
            self.restart()

    def _register_shortcut(self):
        from agent_deck_tray import hotkey

        spec = getattr(settings, "VIRTUAL_SHORTCUT", "")
        if not spec:
            return
        if hotkey.system_use(spec):
            log.warning("virtual deck shortcut %r is macOS's own: not set", spec)
            self.notify("The virtual deck's shortcut {} is macOS's own (it {}). Pick another "
                        "in Settings > Virtual deck keys.".format(hotkey.label(spec),
                                                                 hotkey.system_use(spec)))
        elif hotkey.register(spec, lambda: _on_main(self.summon_virtual)):
            log.info("virtual deck shortcut: %s", hotkey.label(spec))
        elif sys.platform == "darwin":
            log.warning("virtual deck shortcut %r not set (taken, or not understood)", spec)
            self.notify("The virtual deck's shortcut {} couldn't be set: it may be taken. "
                        "Pick another in Settings > Bridge settings.".format(spec))

    def quit(self, *_):
        self.stop.set()
        self.service.stop.set()
        if self.virtual_open():  # it reopens at the next start (the flag stays)
            self.virtual.terminate()
        self.icon.stop()

    # -- state --
    def _on_state(self, state):
        refused = state.get("refused")
        if refused and refused is not (getattr(self, "state", None) or {}).get("refused"):
            hint = status.refused_hint(refused)
            if hint:
                self.notify(hint)
        self.state = state = dict(state, backend=self.backend, busy=getattr(self, "busy", ""))
        try:
            paths.write_status(state)
        except OSError:
            pass
        self.refresh()

    def refresh(self):
        """Icon, title and menu from the current state. Any thread; the icon object moves
        the changes to the UI thread."""
        with self._refresh_lock:
            try:
                lv, connected = status.icon_parts(self.state)
                if self.busy:
                    lv, connected = "run", True
                key = (lv, connected, self.dark)
                if key != self.key:
                    self.key = key
                    self.icon.set_icon(lv, connected)
                self.icon.set_title("Agent Deck: " + status.summary(self.state))
                self.icon.set_menu(self._items())
            except Exception:
                log.exception("menu refresh failed")

    # -- menu --
    def _items(self):
        """The menu as menu.Item rows (menu.py): rebuilt only when its structure changes."""
        Item, SEP = menu.Item, menu.SEP
        st = self.state
        items = [Item(status.summary(st), enabled=False)]
        for i, row in enumerate(status.rows(st)[:12]):
            items.append(Item(row.label, self._opener(i) if self.can_open else None,
                              enabled=self.can_open, colour=row.state))
        # Only what needs doing gets a top-level line.
        items.append(SEP)
        from agent_deck_tray import hotkey

        spec = getattr(settings, "VIRTUAL_SHORTCUT", "")
        keys = "" if hotkey.system_use(spec) else hotkey.label(spec)
        items.append(Item(("Hide virtual deck" if self.virtual_open() else "Show virtual deck")
                          + ("   " + keys if keys else ""), self.toggle_virtual, key="virtual"))
        attention = ("Board: " + self.busy) if self.busy else status.board_attention(
            st, self.version)
        newer = updates.available(self.release, __version__)
        items.append(SEP)
        if attention:
            items.append(Item(attention, self.install_board, enabled=not self.busy,
                              key="attention"))
        if newer:
            items.append(Item("Update Agent Deck to {}".format(newer), self.update_app,
                              key="update"))
        items.append(SEP)
        line = ("Board: " + self.busy) if self.busy else status.board_line(st, self.version)
        verb = ("Update" if status.needs_update(st, self.version) else
                "Reinstall" if st.get("hello") else "Install")
        items.append(Item("Board", submenu=[
            Item(line, enabled=False),
            Item("Board code: {}".format((st.get("hello") or {}).get("v") or "unknown"),
                 enabled=False),
            Item("{} agent-deck on the board".format(verb), self.install_board,
                 enabled=not self.busy and st.get("board") == "connected"),
            Item("Flash firmware (new board)...", self.flash_firmware, enabled=not self.busy),
        ]))
        items.append(Item("Mode: " + self.mode_text, submenu=self._mode_items()))
        items.append(Item("Settings", submenu=[
            Item("Setup guide...", self.open_guide),
            Item("Board settings...", lambda: self.open_settings("board")),
            Item("Bridge settings...", lambda: self.open_settings("bridge")),
            Item("Virtual deck keys...", lambda: self.open_settings("bridge", "virtual deck")),
            Item("Start at login", self.toggle_login, checked=autostart.login_enabled()),
            Item("Check for updates", self.check_updates_now),
            Item("Open log", lambda: autostart.open_path(paths.log_file())),
            Item("Agent Deck {}".format(__version__), enabled=False),
        ]))
        items.append(Item("Quit Agent Deck", self.quit))
        return menu.clean(items)

    def _mode_items(self):
        Item = menu.Item
        saved, session = mode.saved(), mode.saved_session()
        items = []
        for m in mode.MODES:
            if not mode.available(m):
                continue
            label = mode.LABELS[m]
            if m == mode.AUTO:
                label = "Automatic (now {})".format(self.auto_backend)
            items.append(Item(label, self._mode_setter(m), radio=True, checked=saved == m,
                              key=m))
        if self.backend in mode.SESSION_MODES and saved != mode.AUTO:
            default = mode.DEFAULT_SESSION[self.backend]
            names = [n for n in self.sessions if n != default]
            if session and session not in names:
                names.append(session)
            items.append(menu.SEP)
            items.append(Item("Session", submenu=[
                Item("{} (default)".format(default), self._mode_setter(self.backend, None),
                     radio=True, checked=not session, key=""),
                *[Item(n, self._mode_setter(self.backend, n), radio=True,
                       checked=session == n, key=n) for n in names]]))
        return items

    def _mode_setter(self, m, session=None):
        def choose():
            if m == mode.saved() and session == mode.saved_session():
                return
            mode.save(m, session)
            log.info("mode changed to %s (session %s): restarting", m, session or "default")
            self.restart()
        return choose

    def open_settings(self, which, section=None):
        """The settings window (a separate process, like the guide), scrolled to section;
        the file in a text editor when the window can't be shown here."""
        from agent_deck_tray import guide

        if guide.available():
            extra = ["--section", section] if section else []
            cmd, env = autostart.window_command("settings", which, *extra)
            subprocess.Popen(cmd, env=env, start_new_session=True)
            return
        from agent_deck_tray import settings_edit

        try:
            autostart.open_path(settings_edit.ensure_file(which), edit=True)
        except OSError as e:
            self.notify("Could not open your {} settings: {}".format(which, e))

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

    def _opener(self, index):
        """Opens the tab shown in row `index` when clicked (rows reorder as agents change
        state; the menu keeps its items, so the row looks its tab up then)."""
        def open_tab():
            rows = status.rows(self.state)
            if index >= len(rows):
                return
            tab_id = rows[index].id

            def go():
                ok, why = self.bridge.focus({"id": tab_id})
                if not ok:
                    self.notify("Could not open the tab: " + why)
            threading.Thread(target=go, daemon=True).start()
        return open_tab

    def notify(self, message):
        log.info("notification: %s", message)
        self._notify_now(message)

    def _notify_now(self, message):
        try:
            self.icon.notify(message, "Agent Deck")
        except Exception as e:
            log.debug("notification failed: %s", e)

    def toggle_login(self, *_):
        if autostart.login_enabled():
            autostart.disable_login()
        else:
            autostart.enable_login()
        self.refresh()

    # -- virtual deck --
    def virtual_open(self):
        p = getattr(self, "virtual", None)
        return p is not None and p.poll() is None

    def toggle_virtual(self):
        """Menu: show or hide the virtual deck window (its own process, like the guide); the
        choice is remembered for the next start."""
        flag = paths.state_dir() / "virtual-deck"
        if self.virtual_open():
            self.virtual.terminate()
            self.virtual = None
            flag.unlink(missing_ok=True)
        else:
            self.show_virtual()
            flag.touch()
        self.refresh()

    def summon_virtual(self):
        """The shortcut (settings.VIRTUAL_SHORTCUT): open the window, or bring it to the
        front with focus; when it already has focus, send it behind (the window decides)."""
        if not self.virtual_open():
            self.show_virtual()
            (paths.state_dir() / "virtual-deck").touch()
            self.refresh()
            return
        try:
            self.virtual.stdin.write(b"toggle\n")
            self.virtual.stdin.flush()
        except (OSError, ValueError):
            pass

    def show_virtual(self):
        from agent_deck_tray import guide

        if not guide.available():
            self.notify(guide.MISSING)
            return
        cmd, env = autostart.window_command("virtual")
        # stdin: the shortcut's "toggle" lines; the window quits when the app goes away
        self.virtual = subprocess.Popen(cmd, env=env, start_new_session=True,
                                        stdin=subprocess.PIPE)
        log.info("virtual deck shown")

    def open_guide(self):
        from agent_deck_tray import guide

        if not guide.available():
            self.notify(guide.MISSING + " In a terminal: agent-deck doctor")
            return
        cmd, env = autostart.window_command("guide")
        subprocess.Popen(cmd, env=env, start_new_session=True)

    # -- firmware --
    def flash_firmware(self, *_):
        if self.busy:
            return
        threading.Thread(target=self._flash, name="flash", daemon=True).start()

    def _flash(self):
        def step(name):
            self.busy = name
            self._on_state(self.service.state())

        try:
            step("downloading MicroPython")
            uf2 = firmware.download()
            self.notify("Hold BOOTSEL on the Pico while you plug it in.")
            firmware.flash(uf2, progress=step)
            log.info("flashed %s", uf2.name)
            self.busy = ""
            self.notify("MicroPython is on the board. Installing the deck next.")
            time.sleep(5)  # the board reboots into MicroPython and shows up on USB
            self._install(wait_for_board=60)
            return
        except Exception as e:
            log.error("flash failed: %s", e)
            self.notify("Flash failed: {}".format(e))
        self.busy = ""
        self._on_state(self.service.state())

    # -- board install --
    def install_board(self, *_):
        if self.busy:
            return
        threading.Thread(target=self._install, name="install", daemon=True).start()

    def _install(self, wait_for_board=0):
        def step(name):
            self.busy = name
            self._on_state(self.service.state())

        try:
            step("staging files")
            v = board.stage(paths.stage_dir())
            port = self.state.get("port") or self.service.port or bridge.find_port()
            deadline = time.monotonic() + wait_for_board
            while not port and time.monotonic() < deadline:
                step("waiting for the board on USB")
                time.sleep(1)
                port = bridge.find_port()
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
            self._on_state(self.service.state())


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
