"""Flash Pimoroni MicroPython onto a new board (Board > Flash firmware), as `make flash` does.

1. Download the pinned UF2 from Pimoroni's GitHub release into the app's cache and check its
   SHA-256 (a mismatch is deleted, never copied).
2. Wait for the RP2350 drive: the Pico in BOOTSEL mode (hold BOOTSEL while plugging it in).
   macOS mounts it at /Volumes/RP2350; Linux desktops at /run/media/$USER/RP2350 or
   /media/$USER/RP2350.
3. Copy the UF2 onto it. The board reboots into MicroPython by itself and the drive goes away.

Then the deck still has to be installed (Board > Install agent-deck on the board).
No UI imports; tested on its own.
"""

import getpass
import hashlib
import os
import shutil
import time
import urllib.request
from pathlib import Path

from agent_deck_tray import paths

VERSION = "v1.29.0-2"  # keep in step with the Makefile's FW_VERSION
FILE = "pico2_w-{}-pimoroni-micropython.uf2".format(VERSION)
URL = "https://github.com/pimoroni/pimoroni-pico/releases/download/{}/{}".format(VERSION, FILE)
# SHA-256 of FILE, from the release's asset digest (GitHub API), checked 2026-11-30.
SHA256 = ("fbe9ad381f4aeaa185c2dbdc9f5a96e2"  # pragma: allowlist secret
          "c568d0c971182d9e33988f34cae8fd81")  # pragma: allowlist secret
VOLUME = "RP2350"


class FlashError(RuntimeError):
    pass


def cached():
    return paths.state_dir() / "firmware" / FILE


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def download(dest=None, fetch=None):
    """The checked UF2 in the cache, downloaded when it's missing. Returns its path."""
    dest = Path(dest or cached())
    if dest.is_file() and _sha256(dest) == SHA256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    try:
        if fetch:
            fetch(URL, tmp)
        else:
            req = urllib.request.Request(URL, headers={"User-Agent": "agent-deck"})
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise FlashError("download failed: {}".format(e)) from e
    if _sha256(tmp) != SHA256:
        tmp.unlink(missing_ok=True)
        raise FlashError("the downloaded firmware has the wrong checksum; nothing was flashed")
    tmp.replace(dest)
    return dest


def mount_points(user=None):
    user = user or getpass.getuser()
    return [Path("/Volumes") / VOLUME, Path("/run/media") / user / VOLUME,
            Path("/media") / user / VOLUME]


def find_drive(candidates=None):
    """The mounted BOOTSEL drive (it has an INFO_UF2.TXT), or None."""
    for p in candidates or mount_points():
        if (p / "INFO_UF2.TXT").is_file():
            return p
    return None


def flash(uf2, wait_s=120, progress=None, candidates=None, sleep=time.sleep):
    """Wait for the BOOTSEL drive and copy uf2 onto it. Returns the drive."""
    say = progress or (lambda step: None)
    say("waiting for the board in BOOTSEL mode")
    deadline = time.monotonic() + wait_s
    drive = find_drive(candidates)
    while drive is None:
        if time.monotonic() > deadline:
            raise FlashError("no RP2350 drive appeared: unplug the board, hold BOOTSEL "
                             "while you plug it in again, then try once more")
        sleep(1)
        drive = find_drive(candidates)
    say("copying the firmware")
    try:
        with open(uf2, "rb") as src, open(drive / Path(uf2).name, "wb") as dst:
            shutil.copyfileobj(src, dst)
            dst.flush()
            try:
                os.fsync(dst.fileno())
            except OSError:
                pass  # the board reboots as soon as the last block lands
    except OSError as e:
        if find_drive(candidates):  # still mounted: a real failure
            raise FlashError("copy failed: {}".format(e)) from e
    return drive
