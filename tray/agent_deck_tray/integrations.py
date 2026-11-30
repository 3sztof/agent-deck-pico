"""Connect agents to the deck from the app, without a checkout of the repo.

- cmux app: `cmux hooks setup --yes` installs cmux's own hooks for every agent on your PATH
  (what `make cmux-setup` does).
- herdr app / herdr / cmux-tui: the agent-deck Claude Code hook and OpenCode plugin answer
  requests from the deck (none of them can). The app ships both. Installing copies them to
  <state dir>/integrations/ (refreshed on every app start, so an app update updates them) and:
    Claude Code: merges a hooks block into ~/.claude/settings.json (a backup next to it first;
      other hooks and settings stay as they are);
    OpenCode: copies the plugin to ~/.config/opencode/plugins/agent-deck/, which OpenCode
      loads by itself; opencode.json is never edited.
  Removing undoes exactly that.

No UI imports: the setup guide and the CLI call these.
"""

import json
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from agent_deck_tray import bridgepath, paths

HOOK_MARK = "agent_hook.py"
HOOK_EVENTS = (("PermissionRequest", "*", 120), ("UserPromptSubmit", None, 5),
               ("PreToolUse", "*", 5), ("Stop", None, 5))
PLUGIN_NAME = "agent-deck"
PLUGIN_SKIP = (".test.js",)
# Files `cmux hooks <agent> install` writes, to tell what is installed (Makefile cmux-check).
CMUX_HOOK_FILES = {
    "opencode": ("opencode", "~/.config/opencode/plugins/cmux-feed.js"),
    "gemini": ("gemini", "~/.gemini/settings.json"),
    "cursor": ("cursor-agent", "~/.cursor/hooks.json"),
    "copilot": ("copilot", "~/.copilot/hooks/cmux.json"),
    "codex": ("codex", "~/.codex/hooks.json"),
    "omp": ("omp", "~/.omp/agent/extensions/cmux-omp-session.ts"),
}


# -- where things are --
def _home():
    return Path(os.path.expanduser("~"))


def own_dir():
    return paths.state_dir() / "integrations"


def claude_settings():
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else _home() / ".claude") / "settings.json"


def opencode_dir():
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else _home() / ".config") / "opencode"


def opencode_plugin_dir():
    return opencode_dir() / "plugins" / PLUGIN_NAME


_PATH = None


def login_path():
    """PATH of your login shell: a LaunchAgent or desktop autostart gets a short one, and
    agents often live in ~/.local/bin, ~/.opencode/bin and the like."""
    global _PATH
    if _PATH is None:
        shell = os.environ.get("SHELL") or "/bin/sh"
        mark = "__agent_deck_path__"
        try:
            r = subprocess.run([shell, "-lic", "printf '{0}%s{0}' \"$PATH\"".format(mark)],
                               capture_output=True, text=True, timeout=8,
                               stdin=subprocess.DEVNULL)
            got = r.stdout.split(mark)
            _PATH = got[1] if len(got) >= 3 else ""
        except (OSError, subprocess.SubprocessError):
            _PATH = ""
        _PATH = os.pathsep.join(p for p in [_PATH, os.environ.get("PATH", "")] if p)
    return _PATH


def which(name):
    return shutil.which(name, path=login_path())


# -- the files the app ships --
def _copy_tree(src, dest, skip=()):
    tmp = dest.with_name(dest.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for p in sorted(Path(src).iterdir()):
        if p.is_file() and not p.name.endswith(skip) and p.name != "README.md":
            shutil.copyfile(p, tmp / p.name)
    if dest.exists():
        shutil.rmtree(dest)
    tmp.replace(dest)


def hook_script():
    return own_dir() / "claude" / HOOK_MARK


def _copy_hook():
    d = own_dir() / "claude"
    d.mkdir(parents=True, exist_ok=True)
    for name in (HOOK_MARK, "approvals.py"):  # the hook imports approvals, stdlib only
        shutil.copyfile(bridgepath.HOST / name, d / name)
    return d / HOOK_MARK


def hook_command():
    return "python3 " + shlex.quote(str(hook_script()))


# -- Claude Code --
def _read_json(path):
    try:
        text = path.read_text()
    except FileNotFoundError:
        return {}
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError("{} is not a JSON object".format(path))
    return data


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name("{}.agent-deck-{}.bak".format(path.name,
                                                          time.strftime("%Y%m%d-%H%M%S")))
        shutil.copy2(path, backup)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    if path.exists():
        shutil.copymode(path, tmp)
    tmp.replace(path)


def _is_ours(entry):
    return isinstance(entry, dict) and any(
        HOOK_MARK in str(h.get("command", "")) for h in entry.get("hooks") or ()
        if isinstance(h, dict))


def _strip(hooks):
    """hooks without our entries; events left empty are dropped."""
    out = {}
    for event, entries in hooks.items():
        kept = [e for e in entries if not _is_ours(e)] if isinstance(entries, list) else entries
        if kept != []:
            out[event] = kept
    return out


def claude_installed(path=None):
    try:
        data = _read_json(path or claude_settings())
    except (OSError, ValueError):
        return False
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    return any(_is_ours(e) for entries in hooks.values() if isinstance(entries, list)
               for e in entries)


def install_claude(path=None):
    """Copy the hook and add it to Claude's settings. Returns the settings path."""
    path = path or claude_settings()
    data = _read_json(path)  # raises on a file we can't parse: never overwrite it
    _copy_hook()
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    hooks = _strip(hooks)
    cmd = hook_command()
    for event, matcher, timeout in HOOK_EVENTS:
        entry = {"hooks": [{"type": "command", "command": cmd, "timeout": timeout}]}
        if matcher:
            entry = {"matcher": matcher, **entry}
        hooks.setdefault(event, []).append(entry)
    data["hooks"] = hooks
    _write_json(path, data)
    return path


def remove_claude(path=None):
    path = path or claude_settings()
    if not claude_installed(path):
        return False
    data = _read_json(path)
    hooks = _strip(data.get("hooks") or {})
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)
    _write_json(path, data)
    return True


# -- OpenCode --
def opencode_installed():
    return (opencode_plugin_dir() / "index.js").is_file()


def opencode_also_configured():
    """Config entries that load the plugin from somewhere else (a checkout): loading it twice
    reports every session twice."""
    found = []
    for name in ("opencode.json", "opencode.jsonc"):
        try:
            text = (opencode_dir() / name).read_text()
        except OSError:
            continue
        if "agent-deck-pico/opencode" in text or "opencode-agent-deck" in text:
            found.append(str(opencode_dir() / name))
    return found


def install_opencode():
    _copy_tree(bridgepath.OPENCODE, opencode_plugin_dir(), skip=PLUGIN_SKIP)
    return opencode_plugin_dir()


def remove_opencode():
    d = opencode_plugin_dir()
    if d.is_dir() and (d / "package.json").is_file():
        try:
            name = json.loads((d / "package.json").read_text()).get("name")
        except (OSError, ValueError):
            name = None
        if name == "opencode-agent-deck":  # never remove a folder we didn't put there
            shutil.rmtree(d)
            return True
    return False


def refresh():
    """After an app update: bring installed copies up to the shipped version."""
    if hook_script().exists():
        _copy_hook()
    if opencode_installed():
        try:
            install_opencode()
        except OSError:
            pass


# -- cmux app hooks --
def cmux_hooks(exists=os.path.exists, find=None):
    """[(agent, installed)] for agents on PATH whose cmux hooks write a file."""
    find = find or which
    out = []
    for agent, (binary, f) in CMUX_HOOK_FILES.items():
        if find(binary):
            out.append((agent, exists(os.path.expanduser(f))))
    return out


def install_cmux_hooks(cli, run=subprocess.run):
    """`cmux hooks setup --yes` with your login PATH: (ok, last line of cmux's output)."""
    env = dict(os.environ, PATH=login_path())
    try:
        r = run([cli, "hooks", "setup", "--yes"], capture_output=True, text=True, timeout=120,
                env=env)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    lines = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, lines[-1] if lines else ""
