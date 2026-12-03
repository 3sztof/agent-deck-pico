"""Is the computer's screen locked? Standard library only (`make deck` has no PyObjC).

locked() -> True | False | None (None = can't tell; callers treat that as unlocked).

- macOS: CGSessionCopyCurrentDictionary() (CoreGraphics, via ctypes). Locked when
  CGSSessionScreenIsLocked is true or the session is not on the console (fast user switch).
  ~2 ms per call (docs/kb/screen-lock.md).
- Linux: logind's LockedHint (`loginctl show-session`), which GNOME, KDE and other desktops
  that tell logind about their lock screen set. Others always say "no".
- Anything else (Windows is not supported): None.

Results are cached for CACHE_S so the bridge's serve loop can ask every pass.
"""

import ctypes
import ctypes.util
import os
import subprocess
import sys
import time

CACHE_S = 1.0
_cache = (0.0, None)


def _cf_bool(cf, d, name):
    """The boolean under key `name` in CFDictionary d, or None when the key is absent."""
    key = cf.CFStringCreateWithCString(None, name, 0x08000100)  # kCFStringEncodingUTF8
    try:
        v = cf.CFDictionaryGetValue(d, key)
        return None if not v else bool(cf.CFBooleanGetValue(v))
    finally:
        cf.CFRelease(key)


def _libs():
    cg = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
    cf.CFStringCreateWithCString.restype = ctypes.c_void_p
    cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFDictionaryGetValue.restype = ctypes.c_void_p
    cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    return cg, cf


_mac = None


def mac_locked():
    global _mac
    try:
        if _mac is None:
            _mac = _libs()
        cg, cf = _mac
        d = cg.CGSessionCopyCurrentDictionary()
    except (OSError, AttributeError):
        return None
    if not d:  # no window-server session (ssh, a launchd job outside the login session)
        return None
    try:
        if _cf_bool(cf, d, b"CGSSessionScreenIsLocked"):
            return True
        return _cf_bool(cf, d, b"kCGSSessionOnConsoleKey") is False
    finally:
        cf.CFRelease(d)


def _loginctl(*args):
    try:
        r = subprocess.run(["loginctl", *args], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def linux_locked(env=None):
    env = os.environ if env is None else env
    # An app started by the desktop has XDG_SESSION_ID; else ask logind for the user's
    # graphical session ("Display"), then fall back to the caller's session ("auto").
    sid = env.get("XDG_SESSION_ID") or _loginctl("show-user", str(os.getuid()), "-p",
                                                 "Display", "--value") or "auto"
    v = _loginctl("show-session", sid, "-p", "LockedHint", "--value")
    return {"yes": True, "no": False}.get(v or "")


def read(platform=None):
    platform = platform or sys.platform
    if platform == "darwin":
        return mac_locked()
    if platform.startswith("linux"):
        return linux_locked()
    return None


def locked(now=None):
    """Cached read(): at most one real check per CACHE_S."""
    global _cache
    now = time.monotonic() if now is None else now
    if now - _cache[0] >= CACHE_S:
        _cache = (now, read())
    return _cache[1]
