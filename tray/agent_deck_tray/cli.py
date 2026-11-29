"""agent-deck command line.

    agent-deck start        start the menu bar app in the background (or do nothing if it runs)
    agent-deck stop         quit the running menu bar app
    agent-deck status       is it running; board and cmux state as the app last saw it
    agent-deck mode [MODE]  show or set the multiplexer: auto, herdr, cmux-tui, cmux-app
    agent-deck guide        open the setup guide
    agent-deck install      add Agent Deck to ~/Applications and start it at login
    agent-deck uninstall    remove those again (keeps the Keychain password; see the guide)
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
        print("board: {} {}".format(st.get("board"), st.get("port") or ""))
        print("board version: {}".format(hello.get("v") or "unknown"))
        print("cmux: {}".format(st.get("cmux")))
    from agent_deck_tray import mode

    print("mode: {}".format(mode.describe()))
    print("start at login: {}".format("yes" if autostart.login_enabled() else "no"))
    print("log: {}".format(paths.log_file()))
    return 0


def cmd_mode(args):
    from agent_deck_tray import mode

    if not args.mode:
        print(mode.describe())
        return 0
    try:
        mode.save(args.mode)
    except ValueError as e:
        print(e)
        return 2
    print("mode: {}".format(mode.describe()))
    if instance.running_pid():
        cmd_stop(args)
        return cmd_start(args)
    return 0


def cmd_guide(args):
    from agent_deck_tray import guide

    return guide.main()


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
    if sys.platform != "darwin":
        return 0
    print("The socket password stays in the Keychain: remove it from the setup guide "
          "('Forget password') or with `security delete-generic-password -s agent-deck "
          "-a cmux-socket`.")
    return 0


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
                     ("uninstall", cmd_uninstall), ("tray", cmd_tray)):
        sub.add_parser(name).set_defaults(fn=fn)
    m = sub.add_parser("mode", help="show or set the multiplexer")
    m.add_argument("mode", nargs="?", help="auto | herdr | cmux-tui | cmux-app")
    m.set_defaults(fn=cmd_mode)
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 0
    sys.exit(args.fn(args))


def tray_main():
    sys.exit(cmd_tray(None))
