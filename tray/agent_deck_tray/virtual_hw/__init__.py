"""CPython stand-ins for the board's firmware modules, so the deck's own code (device/,
lib/) runs in the app's virtual deck window (add-virtual-deck): `picographics` (an RGB565
framebuffer), `pimoroni` (buttons and the LED), and the small `machine`, `micropython`,
`picovector` and `time.ticks_*` pieces installed by install().
"""

import sys
import time
import types


class _Anything:
    """picovector: the deck draws with it only on lib/ screens the deck doesn't show
    (rounded panels, rings); every call does nothing."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name == "measure_text":
            return lambda *a, **k: (0, 0, 0, 0)
        return lambda *a, **k: self


def install():
    """Make the stand-ins importable under the firmware's names. Call before importing the
    deck (main.py)."""
    import pathlib

    here = pathlib.Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))  # picographics.py, pimoroni.py
    machine = types.ModuleType("machine")
    machine.freq = lambda *a: 150_000_000
    machine.reset = lambda: None
    mp = types.ModuleType("micropython")
    mp.viper = mp.native = lambda f: f
    mp.const = lambda x: x
    pv = types.ModuleType("picovector")
    pv.ANTIALIAS_FAST = pv.HALIGN_LEFT = 0
    pv.PicoVector = pv.Polygon = pv.Transform = _Anything
    for m in (machine, mp, pv):
        sys.modules.setdefault(m.__name__, m)
    # viper's pointer types are MicroPython builtins; Python < 3.14 evaluates the annotations
    # that use them (`fb: ptr16`) when the def runs, so they must exist here too.
    import builtins

    for name in ("ptr8", "ptr16", "ptr32"):
        if not hasattr(builtins, name):
            setattr(builtins, name, object)
    # MicroPython's time extras, wrapping like the board's (30-bit ticks)
    period = 1 << 30
    t0 = time.monotonic()
    if not hasattr(time, "ticks_ms"):
        time.ticks_ms = lambda: int((time.monotonic() - t0) * 1000) % period
        time.ticks_us = lambda: int((time.monotonic() - t0) * 1e6) % period
        time.ticks_add = lambda a, b: (a + b) % period
        time.ticks_diff = lambda a, b: ((a - b + period // 2) % period) - period // 2
        time.sleep_ms = lambda ms: time.sleep(ms / 1000)
    if not hasattr(sys, "print_exception"):
        import traceback

        sys.print_exception = lambda e, f=sys.stderr: traceback.print_exception(e, file=f)
