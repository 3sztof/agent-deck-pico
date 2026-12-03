# Design

## Context

The bridge (`host/bridge.py`, `Service.serve`) pushes a snapshot on every change and every
RESEND_S (3 s). The bridge runs as `make deck` (plain CPython from the checkout, no PyObjC)
or inside the menu bar app (PyObjC available on macOS). Navigation today: `nav_prev` (A)
= `home()` (tab -> overview; overview -> the picked session), `nav_next` (B) = `Hold`: tap
next, hold back with repeat.

## Goals / Non-Goals

**Goals:** hide content and disable answers on the deck within one RESEND_S of a lock; make
A/B plain cycling with hold A = overview.

**Non-Goals:** detecting display sleep without a lock, screen savers without a lock, idle
time; locking the computer from the deck; any Wi-Fi work.

## Decisions

### Reading the lock state: poll, no notifications

- **macOS:** `CGSessionCopyCurrentDictionary()` via `ctypes` (CoreGraphics + CoreFoundation),
  key `CGSSessionScreenIsLocked` (present and true while locked), and
  `kCGSSessionOnConsoleKey` false (fast user switch) also counts as locked. Measured on
  macOS 26.7 on 2026-12-03: 2.3 ms per call, returns a dict when unlocked with the lock key
  absent. Works in both flows because it needs only the standard library.
- **Linux:** `loginctl show-session <XDG_SESSION_ID|auto> -p LockedHint --value`
  ("yes"/"no"). Desktops that don't set LockedHint report "no": lock sync silently does
  nothing there, which is the safe default for an unknown state (normal behaviour).
- **Alternatives:** `com.apple.screenIsLocked` distributed notifications need an NSRunLoop
  and PyObjC (not in `make deck`); `ioreg IOConsoleUsers` costs a subprocess per poll.
  Polling every serve-loop pass is too often; poll at most once per second, cached.
- Lives in a new `host/screenlock.py` (`locked() -> bool | None`, None = unknown), so it can
  be tested with a fake.

### Where the lock is enforced: the bridge

The bridge replaces the snapshot with `{"t":"s","lk":1,"n":[asks, working, done, failed],
"w":[]}` while locked, so content never leaves the computer. Counts come from the normal
snapshot before it is dropped. "done/failed" counts tabs in those states (the deck can't
track "since the lock" without ids; tab state is good enough and leaks nothing).

The bridge also refuses `r` and `go` from the deck while locked (ack `ok: false`,
`m: "computer locked"`), covering a deck press that raced the lock. Pending approvals keep
waiting in `approvals.py`: the deck is still connected, so AWAY_GRACE_S doesn't fire, and
the agent's own timeout applies as usual.

A lock or unlock sets `need`, so the change goes out on the next loop pass, not after
RESEND_S.

### The deck: a mode, not a screen

`apply()` sees `lk`: it stores the counts, sets `locked = True` and keeps `workspaces`,
`decisions` and `cur` unchanged (they hold the last unlocked state; a locked snapshot has
no `w` so it must not wipe them, otherwise unlocking would lose the screen you were on).
Their text stays in RAM only, never on screen. On unlock the next normal snapshot rebuilds everything and `cur` is restored by tab
id as today.

While locked: `render()` draws `T.lock(frame, counts)` (new theme method, modelled on
`nohost`: sleeping pet, title, a panel with "locked" and the counts); buttons are read (to
keep edge state) but do nothing; no wake; backlight DIM_LEVEL; LED uses the counts
(asks -> amber, failed -> red, done -> green, working -> blue) through the existing
`led_colour`. DONE cards and jumps don't fire on a locked snapshot because it has no tabs.

### A/B navigation

- A (`nav_prev`) gets its own `Hold(500, 0)`-like handling: tap -> `go(-1)`, hold 500 ms ->
  overview once (no repeat). `Hold` already returns "hold" then repeats every repeat_ms; a
  large repeat_ms or a one-shot flag avoids the repeat. B: tap -> `go(1)`, hold -> `go(1)`
  repeating (today hold = back).
- `home()` loses the overview "jump" branch; `picked()` stays (X/Y use it).
- Chrome labels: `A prev` (or `< A`) left, `next B` right; drop "home"/"jump".

## Risks / Trade-offs

- [The macOS key is undocumented (CGS private dictionary keys)] -> unknown/None falls back to
  unlocked; kb note with the date and macOS version; tested by hand on lock.
- [A locked deck can't deny a dangerous request from across the room] -> chosen by the user;
  the terminal still gets the request after the agent's timeout as before.
- [Linux desktops without LockedHint] -> documented as unsupported; normal behaviour.
- [Old deck code + new bridge] -> a locked snapshot has `w: []`, so an old deck shows an
  empty overview: no content leak.
- [Cycling with many sessions is slower than jump] -> hold A reaches the overview; X/Y on
  the overview open sessions directly.

## Open Questions

- None blocking. Whether to add a deck-side `LOCK_SCREEN = False` (keep content but still
  block buttons) can wait for a request.
