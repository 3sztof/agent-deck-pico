"""The app's version, kept in three places that must agree: tray/pyproject.toml,
tray/agent_deck_tray/__init__.py (`__version__`, what the app compares with the latest
release) and tray/uv.lock. A release is the tag v<version> (tray/agent_deck_tray/updates.py).

    uv run python tools/release.py show            # the version, if all three agree
    uv run python tools/release.py check v0.2.0    # CI: the tag matches the version
    uv run python tools/release.py bump 0.2.0      # write it to all three (make release)
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){1,3}")  # what updates.strict_version accepts
FILES = {
    "tray/pyproject.toml": re.compile(r'(?m)^(version = ")([^"]*)(")'),
    "tray/agent_deck_tray/__init__.py": re.compile(r'(?m)^(__version__ = ")([^"]*)(")'),
    "tray/uv.lock": re.compile(r'(?m)^(name = "agent-deck-tray"\nversion = ")([^"]*)(")'),
}


def versions(root=ROOT):
    """{file: version} as written in each file."""
    out = {}
    for name, pat in FILES.items():
        m = pat.search((root / name).read_text())
        if not m:
            raise ValueError("no version in " + name)
        out[name] = m.group(2)
    return out


def current(root=ROOT):
    found = versions(root)
    if len(set(found.values())) != 1:
        raise ValueError("versions differ: " + ", ".join(
            "{} {}".format(k, v) for k, v in found.items()))
    return next(iter(found.values()))


def check_tag(tag, root=ROOT):
    """The release tag is v<version> and matches the files."""
    if not tag.startswith("v") or not VERSION.fullmatch(tag[1:]):
        raise ValueError("tag {!r} is not v<digits and dots>".format(tag))
    have = current(root)
    if tag[1:] != have:
        raise ValueError("tag {} but the app is version {}".format(tag, have))
    return have


def bump(version, root=ROOT):
    if not VERSION.fullmatch(version):
        raise ValueError("version {!r} is not digits and dots (0.2.0)".format(version))
    for name, pat in FILES.items():
        p = root / name
        text, n = pat.subn(lambda m: m.group(1) + version + m.group(3), p.read_text(), count=1)
        if n != 1:
            raise ValueError("no version in " + name)
        p.write_text(text)
    return current(root)


def main(argv):
    try:
        if argv[:1] == ["show"] and len(argv) == 1:
            print(current())
        elif argv[:1] == ["check"] and len(argv) == 2:
            print("tag {} matches version {}".format(argv[1], check_tag(argv[1])))
        elif argv[:1] == ["bump"] and len(argv) == 2:
            print(bump(argv[1]))
        else:
            print(__doc__)
            return 2
    except (OSError, ValueError) as e:
        print("release: {}".format(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
