"""What goes on the board for agent-deck: lib/ merged with device/, plus
deck_version.py. Shared by `make stage` / `make deploy` and the menu bar app, so both put the
same files on the board and report the same version.

VERSION is a short hash of the code (every file except config.py): changing a setting is not
a code update. The deck sends it in its "hi" message; the app compares it with its own copy.
"""

import hashlib
import pathlib
import shutil

SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {"config.example.py", "deck_version.py", ".DS_Store"}
UNVERSIONED = {"config.py"}


def _walk(root):
    root = pathlib.Path(root)
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_dir() or set(rel.parts) & SKIP_DIRS or p.name in SKIP_FILES:
            continue
        yield rel.as_posix(), p


def files(lib, device):
    """[(relative path on the board, source path)]; lib/ and device/ must not overlap."""
    a, b = dict(_walk(lib)), dict(_walk(device))
    clash = sorted(set(a) & set(b))
    if clash:
        raise ValueError("lib/ and device/ both have: " + ", ".join(clash))
    return sorted({**a, **b}.items())


def version(lib, device):
    h = hashlib.sha256()
    for rel, path in files(lib, device):
        if rel in UNVERSIONED:
            continue
        h.update(rel.encode() + b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:12]


def stage(lib, device, out, overrides=None):
    """Copy the board's files into out/ (emptied first) and write deck_version.py.

    overrides: your board settings (default: ~/.config/agent-deck/config.py when it exists),
    appended to the staged config.py so your values win over the defaults. It must be valid
    Python; a broken file raises ValueError before anything is copied to the board."""
    out = pathlib.Path(out)
    if overrides is None:
        import userconfig

        overrides = userconfig.board_file()
    overrides = pathlib.Path(overrides) if overrides else None
    extra = overrides.read_text() if overrides and overrides.is_file() else ""
    if extra:
        try:
            compile(extra, str(overrides), "exec")
        except SyntaxError as e:
            raise ValueError("{} line {}: {}".format(overrides, e.lineno, e.msg)) from e
    if out.exists():
        shutil.rmtree(out)
    for rel, path in files(lib, device):
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    if extra:
        with open(out / "config.py", "a") as f:
            f.write("\n# ---- yours: {} ----\n{}\n".format(overrides.name, extra))
    v = version(lib, device)
    (out / "deck_version.py").write_text('VERSION = "{}"\n'.format(v))
    return v


if __name__ == "__main__":  # Makefile: python deviceset.py <lib> <device> <out>
    import sys

    print(stage(*sys.argv[1:4]))
