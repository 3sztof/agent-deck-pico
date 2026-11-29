"""Self-update from GitHub releases, like Phonnect: at most one check a day, the only request
is GitHub's public API, and nothing installs without your click.

A release is a tag `v<version>` on github.com/3sztof/agent-deck-pico, published by
.github/workflows/release.yml (`make release`). Until the first one there is nothing to find,
and the menu shows no update. Updating runs
`uv tool install --force "git+https://github.com/...@v<version>#subdirectory=tray"` in a
Terminal window, so you see what happens, and restarts the app afterwards.

The private repo needs an authenticated GitHub request; without `gh` signed in (or once the
repo is public, without anything) the check just finds nothing.
"""

import json
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request

REPO = "3sztof/agent-deck-pico"
CHECK_EVERY = 24 * 3600
# Release versions as published: digits and dots only. Anything else is rejected, because the
# version ends up in a command line.
_VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){1,3}")


def strict_version(text):
    if not isinstance(text, str):
        return None
    t = text.strip()
    t = t[1:] if t[:1] in ("v", "V") else t
    return t if _VERSION.fullmatch(t) else None


def _parts(v):
    return tuple(int(p) for p in v.split("."))


def is_newer(latest, current):
    latest, current = strict_version(latest), strict_version(current)
    if not latest or not current:
        return False
    a, b = _parts(latest), _parts(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _token():
    """gh's token for the private repo, if gh is signed in. Never logged."""
    try:
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def latest_release(repo, timeout=10):
    """Version of the repo's latest release ("0.2.0"), or None (none yet, offline, private)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "agent-deck"}
    token = _token()
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        "https://api.github.com/repos/{}/releases/latest".format(repo), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return strict_version(json.load(resp).get("tag_name"))
    except (OSError, ValueError, AttributeError):
        return None


def check(cache, fetch=latest_release, now=time.time, force=False):
    """{"latest", "checked_at"}: asks GitHub only when the cached answer is a day old."""
    try:
        old = json.loads(cache.read_text())
        old = {"latest": strict_version(old.get("latest")),
               "checked_at": float(old.get("checked_at", 0))}
    except (OSError, ValueError, TypeError, AttributeError):
        old = {"latest": None, "checked_at": 0.0}
    if not force and old["checked_at"] and now() - old["checked_at"] < CHECK_EVERY:
        return old
    found = fetch(REPO)
    result = {"latest": found or old["latest"], "checked_at": now()}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result) + "\n")
    except OSError:
        pass
    return result


def available(result, current):
    """The newer version, or None."""
    latest = result.get("latest") if result else None
    return latest if is_newer(latest, current) else None


def update_command(version):
    v = strict_version(version)
    if v is None:
        raise ValueError("not a release version: {!r}".format(version))
    spec = "git+https://github.com/{}@v{}#subdirectory=tray".format(REPO, v)
    return ["uv", "tool", "install", "--force", spec]


def start_update(version):
    """Open Terminal: install the release, then restart the app."""
    cmd = shlex.join(update_command(version))
    script = "{} && agent-deck stop; agent-deck start; sleep 3".format(cmd)
    if sys.platform != "darwin":
        term = shutil.which("xdg-terminal-exec")
        argv = [term, "sh", "-c", script] if term else ["sh", "-c", script]
        subprocess.Popen(argv, start_new_session=True)
        return
    command = script.replace("\\", "\\\\").replace('"', '\\"')
    subprocess.Popen(["osascript", "-e", 'tell application "Terminal" to do script "{}"'
                      .format(command), "-e", 'tell application "Terminal" to activate'])
