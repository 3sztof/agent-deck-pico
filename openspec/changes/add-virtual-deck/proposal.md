# Proposal

## Why

People who aren't sure they want to build a deck can now see their agents in the app's menu,
but not what the deck is like: its screens, themes, pet and button flow. A window that runs
the deck itself (an always-on-top "virtual deck") lets them try the real thing first, and
gives developers a way to work on the deck's UI without a board.

## What Changes

- **Menu > Show virtual deck** opens a small window (240 x 320, shown at 2x) with the deck's
  screen, its four buttons (clickable, and keys X / Y / A / B) and the LED. It stays on top
  of other windows and can be closed and reopened from the menu.
- It runs the deck's own code (`device/main.py`, `theme.py`, `gfx.py`) on the computer,
  against a stand-in for the display, buttons and LED. Same screens, themes, pet and board
  settings (`~/.config/agent-deck/config.py`); no second copy of the UI to keep in step.
- It gets the same snapshots as a USB deck and answers through the same bridge code, with
  the same safety rules: allow needs Y held, presses are ignored for ARM_MS after a new
  request, only listed answers, and the lock sync (no content, no answers while locked).
- When a USB deck is also connected, both show the same sessions; the first answer wins.
- Not in scope: Wi-Fi, a web or phone version, animations as smooth as the board's
  (the window redraws at up to 30 fps).

## Capabilities

### New Capabilities

- `virtual-deck`: the deck running in a window on the computer, fed and answered by the
  bridge like a USB deck.

### Modified Capabilities

- `tray-app`: a menu item to show and hide the virtual deck.

## Impact

- New `tray/agent_deck_tray/virtual_deck.py` (window, fake hardware modules) and a small
  host-side "link" for it in `host/bridge.py` (a second, in-process deck connection).
- `device/gfx.py`: the text blitter's viper functions get a plain-Python path when they
  aren't running on MicroPython (the only device change).
- The app bundles `device/` already (hatch_build.py); nothing new to ship.
- Spike, 2026-12-04: the unmodified `device/main.py` imported and rendered the overview on
  CPython 3.14 with about 100 lines of stand-ins (display, buttons, LED, picovector,
  `micropython.viper`, `time.ticks_*`). Full render 0.7 ms; framebuffer to image 6.5 ms.
