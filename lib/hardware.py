# Pico Display Pack 2.0 on Pico 2 W: 320x240 ST7789 (SPI0, CS=17 DC=16 SCK=18 MOSI=19,
# backlight PWM=20), buttons A/B/X/Y = GP12/13/14/15 (active low), RGB LED = GP6/7/8.
#
# Physical mounting lives in ONE place: ORIENTATIONS below. If you tilt the device, change
# MOUNT and everything (screen rotation + which button is "top-left") follows.
# Code refers to buttons by screen position: top_left, top_right, bottom_left, bottom_right.
import machine
from picographics import DISPLAY_PICO_DISPLAY_2, PEN_RGB332, PEN_RGB565, PicoGraphics
from pimoroni import RGBLED, Button

PIN_A = 12
PIN_B = 13
PIN_X = 14
PIN_Y = 15

# rotate: PicoGraphics rotation. Buttons: printed label at each screen corner, as seen by the
# user in that orientation. Only "portrait" is verified on the device; others are inferred
# from the board layout (A,B on one long edge, X,Y on the other) - check before relying.
ORIENTATIONS = {
    "landscape": {"rotate": 0, "tl": "A", "bl": "B", "tr": "X", "br": "Y"},
    "portrait": {"rotate": 90, "tl": "X", "tr": "Y", "bl": "A", "br": "B"},  # verified
    "landscape_flipped": {"rotate": 180, "tl": "Y", "bl": "X", "tr": "B", "br": "A"},
    "portrait_flipped": {"rotate": 270, "tl": "B", "tr": "A", "bl": "Y", "br": "X"},
}

try:
    from config import MOUNT
except ImportError:
    MOUNT = "portrait"
try:
    from config import COLOR_DEPTH
except ImportError:
    COLOR_DEPTH = 16
_o = ORIENTATIONS[MOUNT]

# Display SPI clock. The ST7789 driver asks for 75 MHz, but the SPI divider works from
# clk_peri, which MicroPython leaves at 48 MHz -> the link actually runs at 24 MHz and a full
# frame takes 61 ms. Running clk_peri from the 150 MHz system clock gives the full 75 MHz:
# 19.5 ms per frame (measured; picture verified clean). Must happen before PicoGraphics(),
# which initialises SPI. config FAST_SPI = False restores the stock 24 MHz.
try:
    from config import FAST_SPI
except ImportError:
    FAST_SPI = True
if FAST_SPI:
    machine.freq(150_000_000, 150_000_000)

# 16-bit RGB565: 65K colours, 150 KB framebuffer; ~120 KB heap left during HTTPS (measured).
# 8-bit RGB332: 256 colours (gradients band), 75 KB. Fall back to 8 if RAM gets tight.
_pen = PEN_RGB565 if COLOR_DEPTH == 16 else PEN_RGB332
display = PicoGraphics(display=DISPLAY_PICO_DISPLAY_2, pen_type=_pen, rotate=_o["rotate"])
WIDTH, HEIGHT = display.get_bounds()

led = RGBLED(6, 7, 8)
led.set_rgb(0, 0, 0)

_pins = {"A": PIN_A, "B": PIN_B, "X": PIN_X, "Y": PIN_Y}
LABELS = {k: _o[k] for k in ("tl", "tr", "bl", "br")}  # printed label at each corner

# Roles: one pair switches pages (nav), the other drives the current page (action).
# config NAV_BUTTONS = "top" (default) or "bottom".
try:
    from config import NAV_BUTTONS
except ImportError:
    NAV_BUTTONS = "top"
_nav, _act = (("tl", "tr"), ("bl", "br")) if NAV_BUTTONS == "top" else (("bl", "br"), ("tl", "tr"))
NAV_ON_TOP = NAV_BUTTONS == "top"
nav_prev, nav_next = Button(_pins[_o[_nav[0]]]), Button(_pins[_o[_nav[1]]])
act_left, act_right = Button(_pins[_o[_act[0]]]), Button(_pins[_o[_act[1]]])
NAV_LABELS = (LABELS[_nav[0]], LABELS[_nav[1]])  # e.g. ("X", "Y")
ACT_LABELS = (LABELS[_act[0]], LABELS[_act[1]])  # e.g. ("A", "B")
