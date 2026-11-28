"""Pre-commit PII check: block personal or private details that secret scanners don't know about.

Runs on the staged files pre-commit passes in. Fails on:
- absolute home-directory paths (/Users/<name>/, /home/<name>/): they leak the account name
- email addresses, except the allowed ones below (commit identity, placeholders)
- words listed in .pii-denylist (one per line, case-insensitive; that file is gitignored, so
  the list of private names itself is never committed). Put workspace names, work aliases,
  employer names, internal hostnames there.

A line can opt out with the marker `pii: allow` in a comment, for a reviewed false positive.

    uv run python tools/pii_check.py FILE...      # what pre-commit runs
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DENYLIST = ROOT / ".pii-denylist"
ALLOWED_EMAILS = {
    "krzysztof.wilczynski@protonmail.com",  # the commit identity (matches the signing key)
    "3sztof@protonmail.com",
    "noreply@github.com",
}
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "users.noreply.github.com"}
HOME_PATH = re.compile(r"(/Users/|/home/)(?!runner/|vscode/|USER\b|<|\$|\{)[A-Za-z0-9._-]+")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
OPT_OUT = "pii: allow"
BINARY_SUFFIXES = {".af", ".png", ".jpg", ".jpeg", ".gif", ".uf2", ".bin", ".mpy", ".icns",
                   ".ico", ".zip", ".whl"}


def denylist():
    try:
        words = DENYLIST.read_text().splitlines()
    except OSError:
        return []
    return [w.strip() for w in words if w.strip() and not w.strip().startswith("#")]


def scan_text(text, deny):
    """[(line number, reason)] for one file's text."""
    pats = [(w, re.compile(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", re.I))
            for w in deny]
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if OPT_OUT in line:
            continue
        m = HOME_PATH.search(line)
        if m:
            hits.append((n, "home directory path " + m.group(0)))
        for e in EMAIL.findall(line):
            domain = e.rsplit("@", 1)[1].lower()
            if e.lower() not in ALLOWED_EMAILS and domain not in ALLOWED_EMAIL_DOMAINS:
                hits.append((n, "email address " + e))
        for word, pat in pats:
            if pat.search(line):
                hits.append((n, "denylisted word ({} chars, see .pii-denylist)".format(
                    len(word))))
    return hits


def main(paths):
    deny = denylist()
    bad = 0
    for name in paths:
        p = pathlib.Path(name)
        if p.suffix.lower() in BINARY_SUFFIXES or p.name == ".pii-denylist":
            continue
        try:
            text = p.read_text(errors="replace")
        except (OSError, UnicodeDecodeError):
            continue
        for n, why in scan_text(text, deny):
            print("{}:{}: {}".format(name, n, why))
            bad += 1
    if bad:
        print("\npii-check: {} finding(s). Remove them, or add `{}` to a reviewed line."
              .format(bad, OPT_OUT))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
