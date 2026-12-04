"""A global keyboard shortcut on macOS (settings.VIRTUAL_SHORTCUT): Carbon's
RegisterEventHotKey through ctypes. It needs no Accessibility permission, and only the
registered key reaches us, never other typing. Checked on macOS 26.7, 2026-12-04.

    parse("alt+cmd+d") -> (keycode, modifiers) or None
    register(spec, callback) -> True when the shortcut is live
"""

import ctypes
import sys

# Carbon modifier bits (Events.h)
MODS = {"cmd": 0x0100, "command": 0x0100, "shift": 0x0200, "alt": 0x0800, "option": 0x0800,
        "opt": 0x0800, "ctrl": 0x1000, "control": 0x1000}
# ANSI virtual key codes (Events.h kVK_ANSI_*)
KEYS = dict(zip("asdfhgzxcv", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), strict=True))
KEYS.update(dict(zip("bqweryt", (11, 12, 13, 14, 15, 16, 17), strict=True)))
KEYS.update({"1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28,
             "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45,
             "m": 46})

_keep = []  # the handler and hotkey refs must outlive the call


def parse(spec):
    """'alt+cmd+d' -> (keycode, modifier bits); None if empty or not understood. A shortcut
    needs at least one modifier (a bare letter would steal typing)."""
    parts = [p.strip().lower() for p in str(spec or "").split("+") if p.strip()]
    if len(parts) < 2 or parts[-1] not in KEYS or not all(p in MODS for p in parts[:-1]):
        return None
    mods = 0
    for p in parts[:-1]:
        mods |= MODS[p]
    return KEYS[parts[-1]], mods


def label(spec):
    """'alt+cmd+d' -> '⌥⌘D' (macOS order: ctrl, option, shift, cmd)."""
    parsed = parse(spec)
    if not parsed:
        return ""
    _, mods = parsed
    out = "".join(sym for bit, sym in ((0x1000, "\u2303"), (0x0800, "\u2325"), (0x0200, "\u21e7"),
                                       (0x0100, "\u2318")) if mods & bit)
    return out + str(spec).split("+")[-1].strip().upper()


def register(spec, callback):
    """Call callback() (on the main thread's event loop) when the shortcut is pressed.
    False when it can't: not macOS, a bad spec, or the combination is taken."""
    parsed = parse(spec)
    if sys.platform != "darwin" or not parsed:
        return False
    try:
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    except OSError:
        return False

    class HotKeyID(ctypes.Structure):
        _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

    class TypeSpec(ctypes.Structure):
        _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]

    handler_t = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p,
                                 ctypes.c_void_p)

    @handler_t
    def on_hotkey(_call, _event, _data):
        try:
            callback()
        except Exception:  # never let an exception cross into Carbon
            pass
        return 0

    carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
    carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, handler_t, ctypes.c_uint32,
                                           ctypes.POINTER(TypeSpec), ctypes.c_void_p,
                                           ctypes.c_void_p]
    carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, HotKeyID,
                                           ctypes.c_void_p, ctypes.c_uint32,
                                           ctypes.POINTER(ctypes.c_void_p)]
    target = carbon.GetApplicationEventTarget()
    # kEventClassKeyboard 'keyb', kEventHotKeyPressed 5
    if carbon.InstallEventHandler(target, on_hotkey, 1, ctypes.byref(TypeSpec(0x6B657962, 5)),
                                  None, None) != 0:
        return False
    ref = ctypes.c_void_p()
    key, mods = parsed
    if carbon.RegisterEventHotKey(key, mods, HotKeyID(0x41444B31, 1), target, 0,
                                  ctypes.byref(ref)) != 0:
        return False
    _keep.extend((on_hotkey, ref, carbon))
    return True
