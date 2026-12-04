# Design

## Context

The deck's UI (`device/main.py`, `theme.py`, `gfx.py`, `deck_state.py`, `lib/ui.py`) is
MicroPython for a Pico 2 W. It touches the hardware through `lib/hardware.py` (PicoGraphics,
buttons, LED), `picovector`, `micropython.viper` (two text blitters, a row shift),
`time.ticks_*` and `link.py` (USB serial as stdin/stdout). The app already bundles
`device/` and `lib/` for board installs.

Spike (2026-12-04, CPython 3.14, not committed): fake `picographics` (an RGB565 bytearray
the deck can `memoryview`), `pimoroni` (buttons, LED), `machine`, `micropython`
(`viper` = identity), `picovector` (no-op), `time.ticks_*`. The unmodified `main.py`
imported and `render()` drew the overview; colours and layout matched a board shot apart
from the firmware's bitmap8 font (only used for headings at scale 3+). Full render 0.7 ms,
framebuffer to image 6.5 ms.

## Goals / Non-Goals

**Goals:** the real deck UI in a window; the same snapshots and answer path as USB; no
second implementation of the screens.

**Non-Goals:** pixel-perfect bitmap8 headings, 50 fps animation, Wi-Fi, web or phone.

## Decisions

### Run the deck in a separate process

The window is its own process (like the setup guide), started from the app's bundle python
so the Dock shows "Agent Deck". It imports the deck with stand-in hardware modules on
`sys.path` ahead of `device/` and `lib/`. Reasons: the deck's modules are global singletons
(a second deck in the tray's process would share state); Tk needs its own main thread on
macOS; a crash in the deck doesn't take the tray down.

### Connect it to the bridge like a USB deck

The deck talks JSON lines over `link.py`. In the window process, `link.read_messages` /
`link.send` read and write a local socket instead of stdin/stdout. The bridge serves that
socket with the same `Service.serve(ser, inbox)` it uses for the serial port (a socket
object with `.write()` and a reader thread feeding the inbox). Two decks at once: the bridge
runs one `serve` per connected deck; the approval server's "first answer wins" already
covers the race. The socket lives in the bridge's private run directory (0700), like the
approval socket, so only this user can connect.

### Drawing and input

- Display: an RGB565 framebuffer in a `bytearray`; `update()` converts it to a Tk
  `PhotoImage` (PPM bytes, scaled 2x) at most every 33 ms.
- Text: `gfx.py`'s viper blitters only need the framebuffer as 16-bit words; a plain-Python
  fallback is used when `micropython.viper` is the identity stand-in.
- bitmap8 (headings at scale 3+): drawn with a small built-in 8 x 8 bitmap font in the
  stand-in, close enough for a preview.
- Buttons: `pimoroni.Button` stand-ins with `is_pressed` / `read()` set from key and mouse
  events (X / Y / A / B keys and the drawn buttons). The LED is a drawn dot with a glow.
- The deck's loop (`main.run`) runs on a worker thread; Tk polls the latest frame.

## Risks / Trade-offs

- [The deck code grows a MicroPython-only call] -> a CPython test imports and renders every
  `app.page` screen with the stand-ins (`host/test_virtual_deck.py`), so it fails in CI.
- [Performance of the plain-Python blitter] -> measured in the spike: full renders under 1 ms
  without the blitter's viper speed-up; to be measured with text-heavy screens.
- [Two decks race on one request] -> the bridge already answers once; the second gets
  "not pending".
- [Linux: Tk without Xft] -> the window draws only the framebuffer image and its own
  rectangles, no Tk fonts, so the missing Xft doesn't matter.

## Decided

- The virtual deck counts as "a deck is there" for approvals while its window is connected
  (user, 2026-12-04).
- Keys: q / w / a / s = X / Y / A / B (the physical layout), plus x / y / b; Escape hides
  the window (user, 2026-12-04).
