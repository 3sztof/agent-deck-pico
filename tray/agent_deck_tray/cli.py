"""agent-deck command line.

    agent-deck start        start the menu bar app in the background (or do nothing if it runs)
    agent-deck stop         quit the running menu bar app
    agent-deck status       is it running; board and cmux state as the app last saw it
    agent-deck mode [MODE] [--session NAME]
                            show or set the multiplexer: auto, herdr-app, herdr, cmux-tui,
                            cmux-app
    agent-deck guide        open the setup guide
    agent-deck settings board|bridge
                            open the board's or the bridge's settings window
    agent-deck doctor       the setup guide's checks as text (no window needed)
    agent-deck connect claude|opencode|cmux
                            let the deck answer an agent (herdr app, herdr, cmux-tui) /
                            install cmux hooks (cmux app)
    agent-deck disconnect claude|opencode
    agent-deck flash        put MicroPython on a new board (BOOTSEL), then the app installs
                            the deck
    agent-deck board        ask the running app to install the deck on the board
    agent-deck install      add Agent Deck to ~/Applications and start it at login
    agent-deck uninstall    remove those, and the Claude hook and OpenCode plugin it added
                            (keeps your settings and the Keychain password)
    agent-deck tray         run the menu bar app in the foreground (what `start` launches)
"""

import argparse
import os
import signal
import subprocess
import sys
import time

from agent_deck_tray import __version__, autostart, instance, paths


def cmd_start(args):
    pid = instance.running_pid()
    if pid:
        print("Agent Deck is already running (pid {}).".format(pid))
        return 0
    subprocess.Popen(autostart.tray_command(), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(0.1)
        if instance.running_pid():
            print("Agent Deck started: look for its icon in the menu bar.")
            return 0
    print("Agent Deck did not start. Log: {}".format(paths.log_file()))
    return 1


def cmd_stop(args):
    pid = instance.running_pid()
    if not pid:
        print("Agent Deck is not running.")
        return 0
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        time.sleep(0.1)
        if not instance.running_pid():
            print("Stopped.")
            return 0
    print("Still running (pid {}).".format(pid))
    return 1


def cmd_status(args):
    pid = instance.running_pid()
    print("Agent Deck {}: {}".format(__version__, "running (pid {})".format(pid) if pid
                                     else "not running"))
    if pid:
        st = paths.read_status()
        hello = st.get("hello") or {}
        print("board: {} {}{}".format(st.get("board"), st.get("port") or "",
                                       " ({})".format(st["busy"]) if st.get("busy") else ""))
        print("board version: {}".format(hello.get("v") or "unknown"))
        print("cmux: {}".format(st.get("cmux")))
    from agent_deck_tray import mode

    print("mode: {}".format(mode.describe()))
    import userconfig

    for label, f in (("bridge settings", userconfig.host_file()),
                     ("board settings", userconfig.board_file())):
        print("{}: {}{}".format(label, f, "" if f.exists() else " (none: defaults)"))
    print("start at login: {}".format("yes" if autostart.login_enabled() else "no"))
    print("log: {}".format(paths.log_file()))
    return 0


def cmd_mode(args):
    from agent_deck_tray import mode

    if not args.mode:
        print(mode.describe())
        return 0
    try:
        mode.save(args.mode, getattr(args, "session", None))
    except ValueError as e:
        print(e)
        return 2
    print("mode: {}".format(mode.describe()))
    if instance.running_pid():
        cmd_stop(args)
        return cmd_start(args)
    return 0


def cmd_doctor(args):
    from agent_deck_tray import guide

    ok = True
    for c in guide.checks():
        ok &= c.ok
        print("{} {}".format("ok  " if c.ok else "FIX ", c.title))
        for text in (c.detail, "" if c.ok else c.fix):
            if text:
                print("     " + text)
    return 0 if ok else 1


def cmd_connect(args):
    from agent_deck_tray import integrations, setup_checks

    try:
        if args.agent == "claude":
            print("Added the agent-deck hook to {}. Restart Claude Code.".format(
                integrations.install_claude()))
        elif args.agent == "opencode":
            print("Installed the plugin in {}. Restart OpenCode.".format(
                integrations.install_opencode()))
        else:
            ok, out = integrations.install_cmux_hooks(setup_checks.CMUX_CLI)
            print(out or ("done" if ok else "failed"))
            if not ok:
                return 1
            print("Restart agents that were already running.")
    except (OSError, ValueError) as e:
        print("Could not connect {}: {}".format(args.agent, e))
        return 1
    return 0


def cmd_disconnect(args):
    from agent_deck_tray import integrations

    done = (integrations.remove_claude() if args.agent == "claude"
            else integrations.remove_opencode())
    print("Removed." if done else "Nothing to remove.")
    return 0


def cmd_flash(args):
    from agent_deck_tray import firmware

    try:
        uf2 = firmware.download()
        print("Hold BOOTSEL on the Pico while you plug it in...")
        drive = firmware.flash(uf2, progress=lambda s: print(s + "..."))
    except firmware.FlashError as e:
        print(e)
        return 1
    print("MicroPython is on the board ({}).".format(drive))
    if instance.running_pid():
        paths.send_request("install_board")
        print("Agent Deck installs the deck next (about a minute).")
    else:
        print("Start Agent Deck (`agent-deck start`) and choose Board > Install agent-deck "
              "on the board.")
    return 0


def cmd_board(args):
    if not instance.running_pid():
        print("Agent Deck is not running: `agent-deck start` first (it holds the board's "
              "port).")
        return 1
    paths.send_request("install_board")
    print("Asked Agent Deck to install the deck (about a minute; `agent-deck status`).")
    return 0


def cmd_guide(args):
    from agent_deck_tray import guide

    if not guide.available():
        print(guide.MISSING + " The same checks as text: agent-deck doctor")
        return 1
    return guide.main()


def cmd_settings(args):
    from agent_deck_tray import guide

    if not guide.available():
        from agent_deck_tray import settings_edit

        print(guide.MISSING + " Your settings file: {}".format(
            settings_edit.ensure_file(args.which)))
        return 1
    if guide.MAC:
        from agent_deck_tray import settings_window

        return settings_window.main(args.which, args.section)
    from agent_deck_tray import settings_gtk

    return settings_gtk.main(args.which)


def cmd_install(args):
    app = autostart.write_app(__version__)
    agent = autostart.enable_login()
    print("Added {}".format(app))
    print("Starts at login: {}".format(agent))
    return cmd_start(args)


def cmd_uninstall(args):
    cmd_stop(args)
    if autostart.disable_login():
        print("Removed the login item.")
    if autostart.remove_app():
        print("Removed {}".format(autostart.app_path()))
    from agent_deck_tray import integrations

    if integrations.remove_claude():
        print("Removed the agent-deck hook from {}.".format(integrations.claude_settings()))
    if integrations.remove_opencode():
        print("Removed the agent-deck OpenCode plugin.")
    print("Your settings in {} stay.".format(userconfig_dir()))
    if sys.platform != "darwin":
        return 0
    print("The socket password stays in the Keychain: remove it from the setup guide "
          "('Forget password') or with `security delete-generic-password -s agent-deck "
          "-a cmux-socket`.")
    return 0


def userconfig_dir():
    import userconfig

    return userconfig.config_dir()


def cmd_virtual(args):
    """The virtual deck window (the app's menu: Show virtual deck)."""
    from agent_deck_tray import virtual_deck

    return virtual_deck.main()


def cmd_tray(args):
    from agent_deck_tray import tray

    return tray.main()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agent-deck", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")
    for name, fn in (("start", cmd_start), ("stop", cmd_stop), ("status", cmd_status),
                     ("guide", cmd_guide), ("install", cmd_install),
                     ("uninstall", cmd_uninstall), ("tray", cmd_tray), ("doctor", cmd_doctor),
                     ("flash", cmd_flash), ("board", cmd_board), ("virtual", cmd_virtual)):
        sub.add_parser(name).set_defaults(fn=fn)
    m = sub.add_parser("mode", help="show or set the multiplexer")
    m.add_argument("mode", nargs="?", help="auto | herdr-app | herdr | cmux-tui | cmux-app")
    m.add_argument("--session", help="herdr app, herdr or cmux-tui session (default: the "
                   "default one)")
    m.set_defaults(fn=cmd_mode)
    s = sub.add_parser("settings", help="open a settings window")
    s.add_argument("which", choices=("board", "bridge"))
    s.add_argument("--section", help="scroll to this section, e.g. \"virtual deck\"")
    s.set_defaults(fn=cmd_settings)
    c = sub.add_parser("connect", help="let the deck answer an agent")
    c.add_argument("agent", choices=("claude", "opencode", "cmux"))
    c.set_defaults(fn=cmd_connect)
    d = sub.add_parser("disconnect", help="undo connect")
    d.add_argument("agent", choices=("claude", "opencode"))
    d.set_defaults(fn=cmd_disconnect)
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 0
    sys.exit(args.fn(args))


def tray_main():
    sys.exit(cmd_tray(None))
