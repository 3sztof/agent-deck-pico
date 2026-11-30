"""Your own settings, kept outside the repo and the installed app.

    ~/.config/agent-deck/settings.py   overrides host/settings.py (the app and `make deck`)
    ~/.config/agent-deck/config.py     overrides device/config.py on the board (board installs
                                       from the app and `make deploy`)

$XDG_CONFIG_HOME replaces ~/.config, and $AGENT_DECK_CONFIG_DIR the whole directory (tests
point it at an empty one). Both files are Python with the same names as the files they
override; only the names you set change. Standard library only.
"""

import os
import pathlib
import sys

HOST_FILE = "settings.py"
BOARD_FILE = "config.py"


def config_dir(env=None):
    env = os.environ if env is None else env
    if env.get("AGENT_DECK_CONFIG_DIR"):
        return pathlib.Path(env["AGENT_DECK_CONFIG_DIR"])
    base = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return pathlib.Path(base) / "agent-deck"


def host_file(env=None):
    return config_dir(env) / HOST_FILE


def board_file(env=None):
    return config_dir(env) / BOARD_FILE


def apply(namespace, path=None):
    """Run the user's settings.py over namespace (host/settings.py's globals). Only UPPERCASE
    names that settings.py already defines are taken. A broken file is reported on stderr and
    ignored, so the bridge still starts with the defaults. Returns the names it changed."""
    path = pathlib.Path(path) if path else host_file()
    try:
        source = path.read_text()
    except OSError:
        return []
    scope = {}
    try:
        exec(compile(source, str(path), "exec"), scope)
    except Exception as e:  # the user's file: never stop the bridge over it
        print("agent-deck: ignoring {}: {}".format(path, e), file=sys.stderr, flush=True)
        return []
    changed = []
    for name, value in scope.items():
        if name.isupper() and name in namespace:
            namespace[name] = value
            changed.append(name)
        elif name.isupper():
            print("agent-deck: {}: unknown setting {}".format(path, name), file=sys.stderr,
                  flush=True)
    return changed


END = "# ---- end of settings"


def template(defaults_path, header):
    """The defaults file with every setting commented out, for a new user file. Stops at the
    END marker (host/settings.py loads this module after it)."""
    out = [header.rstrip("\n"), ""]
    depth = 0  # open brackets of a commented-out value that spans lines
    for line in pathlib.Path(defaults_path).read_text().splitlines():
        if line.startswith(END):
            break
        name = line.split("=", 1)[0].strip()
        start = "=" in line and name.isupper() and name.isidentifier() and not line[:1].isspace()
        if start or depth > 0:
            code = line.split("#", 1)[0]
            depth = max(0, depth + sum(code.count(c) for c in "([{")
                        - sum(code.count(c) for c in ")]}"))
            line = "# " + line
        out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"
