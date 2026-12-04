"""The settings windows' model: no widgets, so it is tested on its own (settings_window.py is
the Tk window on macOS, settings_gtk.py the GTK 3 one on Linux).

The options come from the defaults files themselves, device/config.py (board) and
host/settings.py (bridge): each top-level `NAME = literal` before the end marker is an
option, the comment block above it is its help, the last `# ---- name ----` line its section.
A new option in those files shows up in the window without touching this module.

Your values live in ~/.config/agent-deck/config.py and settings.py (host/userconfig.py).
Saving changes only the lines of the options you changed: a plain assignment is replaced,
else the template's commented-out line is uncommented, else the line is appended; back to
the default comments it out. A file that doesn't parse is refused, and an option your file
sets with code (an expression, an `if`, twice) is shown but not changed.
"""

import ast
import os
import pathlib
import re

import userconfig  # bundled host/userconfig.py (bridgepath put it on sys.path)
from agent_deck_tray import bridgepath

WHICH = ("board", "bridge")
TITLES = {"board": "Board settings", "bridge": "Bridge settings"}
HEADERS = {
    "bridge": "# Your Agent Deck bridge settings. Uncomment a line and change it; this file "
              "wins\n# over the defaults below. Restart Agent Deck afterwards (Quit, then "
              "open it again).\n# Mode and Session in the menu win over BACKEND and SESSION "
              "here.",
    "board": "# Your board settings. Uncomment a line and change it, then Board > "
             "Reinstall\n# agent-deck on the board. App updates keep this file.",
}
SKIP = {"bridge": {"BACKEND", "SESSION"}}  # the Mode menu sets these
RANGES = {"BACKLIGHT": (0, 1), "DIM_LEVEL": (0, 1), "LED_BRIGHTNESS": (0, 255),
          "FPS": (1, None), "PET_FPS": (1, None), "MAX_SCREENS": (1, None),
          "MAX_DECISIONS": (1, None), "RESEND_S": (0.5, None)}
WORDS = {"MS": "(ms)", "S": "(s)", "H": "(h)", "FPS": "FPS", "LED": "LED", "SPI": "SPI"}
SECTION = re.compile(r"^# ---- (.+?) -*$")


def _shortcut(text):
    from agent_deck_tray import hotkey

    text = text.lower().replace(" ", "")
    if text and not hotkey.parse(text):
        raise ValueError("like ctrl+alt+cmd+d: one or more of ctrl, alt, shift, cmd, then a "
                         "letter or digit (empty = no shortcut)")
    if text and hotkey.system_use(text):
        raise ValueError("macOS uses {}: it {}".format(text, hotkey.system_use(text)))
    return text


def _keys(text):
    text = text.lower().replace(" ", "")
    if len(text) != 4 or len(set(text)) != 4 or not all(c.isalnum() for c in text):
        raise ValueError("four different letters or digits, for X Y A B (like qwas)")
    return text


CHECKS = {"VIRTUAL_SHORTCUT": _shortcut, "VIRTUAL_KEYS": _keys}  # the text means something


class SaveError(ValueError):
    pass


class Option:
    def __init__(self, name, default, help="", section="", choices=None):
        self.name, self.default, self.help, self.section = name, default, help, section
        self.choices = choices

    @property
    def kind(self):
        if isinstance(self.default, bool):
            return "bool"
        return "choice" if self.choices else "text"

    @property
    def label(self):
        words = self.name.split("_")
        out = [WORDS.get(w, w.lower()) for w in words]
        if out[0] == out[0].lower():
            out[0] = out[0].capitalize()
        return " ".join(out)

    def __repr__(self):
        return "Option({!r}, {!r})".format(self.name, self.default)


def defaults_file(which):
    return (bridgepath.DEVICE / "config.py") if which == "board" else \
        (bridgepath.HOST / "settings.py")


def user_file(which):
    return userconfig.board_file() if which == "board" else userconfig.host_file()


def _dict(path, name):
    """The dict `name = {...}` in a source file, without running it: {key: value source}."""
    try:
        tree = ast.parse(pathlib.Path(path).read_text())
    except (OSError, SyntaxError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return {k.value: v.value if isinstance(v, ast.Constant) else None
                    for k, v in zip(node.value.keys, node.value.values, strict=True)
                    if isinstance(k, ast.Constant)}
    return None


def _keys(path, name):
    d = _dict(path, name)
    return list(d) if d is not None else None


def aliases(which):
    """Old names of choices that still work on the board: {option: {old: new}}."""
    if which != "board":
        return {}
    themes = _dict(bridgepath.DEVICE / "theme.py", "ALIASES") or {}
    return {"THEME": themes} if themes else {}


def choices(which):
    if which != "board":
        return {}
    return {k: v for k, v in {
        "THEME": _keys(bridgepath.DEVICE / "theme.py", "THEMES"),
        "MOUNT": _keys(bridgepath.LIB / "hardware.py", "ORIENTATIONS"),
        "PET_SKIN": _keys(bridgepath.LIB / "pet.py", "SKINS"),
        "NAV_BUTTONS": ["top", "bottom"],
        "COLOR_DEPTH": [16, 8],
    }.items() if v}


def _help(lines):
    """A comment block as text: wrapped lines joined, list-like lines kept on their own."""
    out = []
    for raw in lines:
        text = raw[1:]
        text = text[1:] if text.startswith(" ") else text
        own = text.startswith("  ") or re.match(r"^\w+\s+:", text) or (
            out and out[-1].endswith(":"))
        if out and not own:
            out[-1] += " " + text.strip()
        else:
            out.append(text.rstrip())
    return "\n".join(o.strip() for o in out)


def options(which, path=None):
    """The options of the board's or the bridge's defaults file, in file order."""
    src = pathlib.Path(path or defaults_file(which)).read_text()
    lines = src.splitlines()
    end = next((i for i, ln in enumerate(lines) if ln.startswith(userconfig.END)), len(lines))
    tree = ast.parse("\n".join(lines[:end]))
    pick = choices(which)
    out = []
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id.isupper()):
            continue
        name = node.targets[0].id
        if name in SKIP.get(which, ()):
            continue
        try:
            default = ast.literal_eval(node.value)
        except ValueError:
            continue
        i = node.lineno - 2
        block = []
        while i >= 0 and lines[i].startswith("#") and not SECTION.match(lines[i]):
            block.insert(0, lines[i])
            i -= 1
        help_text = _help(block)
        tail = lines[node.end_lineno - 1][node.end_col_offset:].strip()
        if tail.startswith("#"):
            tail = tail.lstrip("# ")
            help_text = (help_text + "\n" + tail).strip() if help_text else \
                tail[:1].upper() + tail[1:]
        section = ""
        for ln in lines[:node.lineno]:
            m = SECTION.match(ln)
            if m:
                section = m.group(1).strip()
        out.append(Option(name, default, help_text, section, pick.get(name)))
    return out


def _parse(path):
    try:
        source = pathlib.Path(path).read_text()
    except FileNotFoundError:
        return "", ast.parse("")
    try:
        return source, ast.parse(source)
    except SyntaxError as e:
        raise SaveError("{} line {}: {}".format(_short(path), e.lineno, e.msg)) from None


def _assignments(tree):
    """name -> the plain top-level Assign node, or None when the file sets it with code."""
    plain, seen = {}, {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                isinstance(node.targets[0], ast.Name):
            try:
                ast.literal_eval(node.value)
                plain.setdefault(node.targets[0].id, node)
            except ValueError:
                pass
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            seen[node.id] = seen.get(node.id, 0) + 1
    return {name: (plain.get(name) if n == 1 else None) for name, n in seen.items()}


def current(which, path=None):
    """Your file's values: name -> (value, editable). Only names your file sets; a value set
    with code is (None, False). Raises SaveError when the file doesn't parse."""
    _, tree = _parse(path or user_file(which))
    out = {}
    for name, node in _assignments(tree).items():
        out[name] = (ast.literal_eval(node.value), True) if node else (None, False)
    return out


# -- the fields --
def to_text(opt, value):
    """A value as the window's text field shows it."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def parse(opt, value):
    """The window's field (a bool, a choice, or text) as a value for opt; ValueError with a
    sentence for the window when it doesn't fit."""
    d = opt.default
    if opt.kind == "bool":
        return bool(value)
    if opt.kind == "choice":
        for c in opt.choices:
            if str(c) == str(value):
                return c
        raise ValueError("pick one of " + ", ".join(str(c) for c in opt.choices))
    text = str(value).strip()
    if opt.name in CHECKS:
        return CHECKS[opt.name](text)
    if isinstance(d, list):
        return [p.strip() for p in text.split(",") if p.strip()]
    if d is None or isinstance(d, str):
        return text or (None if d is None else "")
    try:
        v = int(text) if isinstance(d, int) else float(text)
    except ValueError:
        raise ValueError("must be a {}number".format("whole " if isinstance(d, int) else ""))\
            from None
    lo, hi = RANGES.get(opt.name, (0, None))
    if v < lo or (hi is not None and v > hi):
        raise ValueError("must be from {} to {}".format(lo, hi) if hi is not None else
                         "must be {} or more".format(lo))
    return v


# -- saving --
def _short(path):
    home = os.path.expanduser("~")
    p = str(path)
    return "~" + p[len(home):] if p.startswith(home + os.sep) else p


def short_path(which):
    return _short(user_file(which))


def template(which):
    return userconfig.template(defaults_file(which), HEADERS[which])


def ensure_file(which):
    """Create your file from the template (every option commented out) if it's missing."""
    path = user_file(which)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(template(which))
    return path


def _set(lines, tree, name, value, default):
    """Edit lines (a list, in place) so the file sets name to value."""
    node = _assignments(tree).get(name)
    if value == default and type(value) is type(default):
        if node:
            for i in range(node.lineno - 1, node.end_lineno):
                lines[i] = "# " + lines[i]
        return
    new = "{} = {!r}".format(name, value)
    if node:
        tail = lines[node.end_lineno - 1][node.end_col_offset:]
        tail = tail if tail.strip().startswith("#") else ""
        lines[node.lineno - 1:node.end_lineno] = [new + tail]
        return
    pat = re.compile(r"^#\s?{}\s*=".format(name))
    for i, ln in enumerate(lines):
        if pat.match(ln):
            code = re.sub(r"^#\s?", "", ln)
            try:
                one = ast.parse(code).body[0]
            except (SyntaxError, IndexError):
                break  # a commented value spanning lines: append instead
            lines[i] = new + code[one.end_col_offset:]  # keeps a trailing comment
            return
    if lines and lines[-1].strip():
        lines.append("")
    lines.append(new)


def save(which, changes, path=None, opts=None):
    """Write {name: value} to your file, each value already parsed. Only those lines change;
    nothing is written unless the result parses and reads back as those values."""
    path = pathlib.Path(path or user_file(which))
    opts = {o.name: o for o in (opts or options(which))}
    if not changes:
        return []
    source, tree = _parse(path)
    if not path.exists():
        source = template(which)
        tree = ast.parse(source)
    have = current(which, path)
    for name in changes:
        if name not in opts:
            raise SaveError("unknown setting {}".format(name))
        if name in have and not have[name][1]:
            raise SaveError("{} is set with code in {}: change it there".format(
                name, _short(path)))
    lines = source.splitlines()
    for name, value in changes.items():
        _set(lines, tree, name, value, opts[name].default)
        tree = ast.parse("\n".join(lines))  # line numbers moved
    out = "\n".join(lines) + "\n"
    scope = {}
    try:
        exec(compile(out, str(path), "exec"), scope)  # noqa: S102 - the user's own file
    except Exception as e:
        raise SaveError("the result would not load ({}): nothing saved".format(e)) from None
    for name, value in changes.items():
        if scope.get(name, opts[name].default) != value:
            raise SaveError("{} would not read back as {!r}: nothing saved".format(name, value))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(out)
    tmp.replace(path)
    return list(changes)


# -- applying: the running app holds the board's port and runs the bridge --
INTROS = {
    "board": "Settings for the deck on the board. They take effect when the deck is "
             "installed on the board (about a minute).",
    "bridge": "Settings for the bridge on this computer. They take effect when Agent Deck "
              "restarts (a few seconds). Mode and session are in the menu's Mode submenu.",
}
APPLY = {"board": ("Save and install on board", "install_board"),
         "bridge": ("Save and restart", "restart")}
APPLIED = {"board": "Installing the deck on the board (about a minute; the board shows a "
                    "still frame meanwhile).",
           "bridge": "Restarting Agent Deck: the bridge uses them in a few seconds."}
NOT_RUNNING = {"board": "Agent Deck isn't running: start it, then use Board > Reinstall "
                        "agent-deck on the board.",
               "bridge": "Agent Deck isn't running: it uses them when you start it."}


def apply(which):
    """Ask the running app to apply the saved settings; returns the note to show."""
    from agent_deck_tray import instance, paths

    if not instance.running_pid():
        return NOT_RUNNING[which]
    paths.send_request(APPLY[which][1])
    return APPLIED[which]


class Form:
    """One window's state: the options, what your file sets, and turning the fields into the
    changes to save. Shared by the Tk and GTK windows."""

    def __init__(self, which):
        self.which = which
        self.options = options(which)
        self.aliases = aliases(which)
        self.reload()

    def reload(self):
        try:
            self.user, self.error = current(self.which), ""
        except SaveError as e:
            self.user, self.error = {}, str(e)

    def value(self, opt):
        """What the window shows. An old name (THEME = 'crt') shows as its new one; the
        next save writes the new name."""
        v, ok = self.user.get(opt.name, (opt.default, True))
        if not ok:
            return opt.default
        return self.aliases.get(opt.name, {}).get(v, v)

    def saved(self, opt):
        v, ok = self.user.get(opt.name, (opt.default, True))
        return v if ok else opt.default

    def editable(self, opt):
        return not self.error and self.user.get(opt.name, (None, True))[1]

    def note(self, opt):
        """The grey line under an option."""
        bits = [opt.name]
        if opt.name in self.user and not self.editable(opt):
            bits.append("set in your file with code: Open file to change it")
        else:
            bits.append("default " + (to_text(opt, opt.default) or "none"))
        return " \u00b7 ".join(bits)

    def changes(self, fields):
        """fields: name -> the widget's value. Returns ({name: value} that differ, [errors])."""
        out, errors = {}, []
        for opt in self.options:
            if opt.name not in fields or not self.editable(opt):
                continue
            try:
                v = parse(opt, fields[opt.name])
            except ValueError as e:
                errors.append("{}: {}".format(opt.label, e))
                continue
            if v != self.saved(opt) or type(v) is not type(self.saved(opt)):
                out[opt.name] = v
        return out, errors

    def save(self, fields):
        """Returns (saved, message)."""
        changes, errors = self.changes(fields)
        if errors:
            return False, "Not saved. " + "; ".join(errors) + "."
        if not changes:
            return True, "No changes."
        try:
            save(self.which, changes, opts=self.options)
        except (SaveError, OSError) as e:
            return False, "Not saved: {}".format(e)
        self.reload()
        return True, "Saved {} to {}.".format(", ".join(sorted(changes)), short_path(self.which))
