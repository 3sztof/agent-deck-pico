# Proposal

## Why

The deck shows prompts, replies, tool commands and approval buttons on your desk while you
are away. When you lock the computer, anyone passing by can still read it, and could allow a
tool call. Separately, the A button does two unrelated things (home on a tab screen, "jump"
on the overview) and the label "jump" doesn't say where to. X and Y on the overview already
pick and open a session, so the overview doesn't need a jump.

## What Changes

- The bridge watches whether the computer's screen is locked (macOS; Linux where logind
  reports it) and tells the deck. While locked it sends no workspace names, prompts, replies
  or request text: only counts (requests waiting, working, finished or failed since the lock).
- The deck shows a themed lock screen with the counts, dims the backlight and ignores every
  button. The LED keeps showing state. Unlocking brings the deck back to the screen it was on.
- While locked, the bridge refuses answers and "open" requests from the deck, even if one
  arrives.
- New bridge setting `LOCK_SYNC` (default on) to turn it off.
- **BREAKING** (muscle memory): the navigation pair cycles. A = previous screen, B = next
  screen, both wrap; hold A to go to the overview; hold B repeats next. The overview's "jump
  to the session that needs you most" on A is removed, and B's "hold: back" is replaced by A.

## Capabilities

### New Capabilities
- `screen-lock`: the computer's lock state reaches the deck, which hides content and
  ignores buttons while locked.

### Modified Capabilities
- `deck`: Overview navigation (A no longer jumps; A/B cycle screens; hold A = overview).

## Impact

- `host/bridge.py` (lock check, locked snapshot, refusing replies), `host/settings.py`
  (`LOCK_SYNC`), new small `host/screenlock.py`; tests in `host/test_bridge.py` and a new
  `host/test_screenlock.py`.
- `device/main.py` (lock mode, A/B navigation, nav labels), `device/theme.py` (lock screen),
  `device/config.py` comments, `device/deck_state.py` unchanged except maybe helpers.
- `tools/button_map.py`, `docs/using.md`, `docs/configuration.md`, `docs/how-it-works.md`,
  `docs/kb/` (lock detection findings).
- Protocol: snapshot gains `"lk": 1` and `"n"` (counts). A deck older than this change shows
  an empty overview while locked (still no content shown); the app installs matching code.
