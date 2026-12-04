"""Stand-in for Pimoroni's Button and RGBLED on CPython (the virtual deck). The window sets
`down` on a button from its keys and mouse; the deck reads it as it reads the board's pins.
Button.read() follows the firmware's semantics as the deck uses them: True once per press,
and again every repeat_time ms while held (0: once per press)."""

import time

BUTTONS = {}  # pin -> Button, for the window
LED = []  # the deck's RGBLED (one), for the window


class Button:
    def __init__(self, pin, invert=True, repeat_time=200, hold_time=1000):
        self.pin = pin
        self.repeat_time = repeat_time
        self.hold_time = hold_time
        self.down = False
        self._seen = False  # this press was reported
        self._next = 0
        BUTTONS[pin] = self

    @property
    def is_pressed(self):
        return self.down

    def raw(self):
        return self.down

    def read(self):
        now = time.monotonic() * 1000
        if not self.down:
            self._seen = False
            return False
        if not self._seen:
            self._seen = True
            self._next = now + self.hold_time if self.repeat_time else float("inf")
            return True
        if self.repeat_time and now >= self._next:
            self._next = now + self.repeat_time
            return True
        return False


class RGBLED:
    def __init__(self, r, g, b, invert=True, gamma=1):
        self.rgb = (0, 0, 0)
        LED[:] = [self]

    def set_rgb(self, r, g, b):
        self.rgb = (int(r), int(g), int(b))
