# Screen lock (`host/screenlock.py`)

The bridge mirrors the computer's screen lock to the deck (`LOCK_SYNC`). It polls the lock
state, at most once per second (cached), from the serve loop.

## macOS (2026-12-03, macOS 26.7.3)

- `CGSessionCopyCurrentDictionary()` from CoreGraphics, called through `ctypes`, so it also
  works in `make deck` (no PyObjC). **2.3-3 ms** per call, measured unlocked.
- Unlocked: the dictionary has `kCGSSessionOnConsoleKey = true` and **no**
  `CGSSessionScreenIsLocked` key at all. Locked: `CGSSessionScreenIsLocked = true`. A fast
  user switch away sets `kCGSSessionOnConsoleKey = false`; we count that as locked too.
- The keys are undocumented (CoreGraphics session keys). If a macOS update drops them, the
  bridge reads "unlocked" and the deck behaves as before: no lock screen, nothing broken.
- No dictionary (bridge started over ssh, or a launchd job outside the login session) =
  unknown = unlocked; the bridge logs "screen lock state unknown" once.
- Rejected: `com.apple.screenIsLocked` distributed notifications (need an NSRunLoop and
  PyObjC, so not in `make deck`); `ioreg -n Root -d1` `IOConsoleUsers` (a subprocess per
  poll, ~20 ms).

## Linux

- logind's `LockedHint`: `loginctl show-session <id> -p LockedHint --value` -> `yes`/`no`.
  The session id is `$XDG_SESSION_ID` (set for apps the desktop starts), else the user's
  `Display` session from `loginctl show-user <uid>`, else `auto`.
- GNOME and KDE Plasma set it [INFERENCE: from their logind integration; not tested here].
  Lockers that don't tell logind (some swaylock / i3lock setups) always read `no`, so the
  deck keeps showing content there.
- No `loginctl` (no systemd): unknown = unlocked.

## Windows

Not supported by the bridge or the app at all. If it ever is: `WTSRegisterSessionNotification`
(WTS_SESSION_LOCK / UNLOCK) needs a window message loop; polling `OpenInputDesktop` failing
while locked is the usual stdlib-only (ctypes) trick.

## Deck side

A locked snapshot is `{"t":"s","lk":1,"n":[requests, working, unseen finishes, unseen
failures],"w":[]}`. The deck keeps its last unlocked state in RAM (never drawn), so unlocking
returns to the same screen. Verified on the board 2026-12-03 with
`tools/deck-device/lock_test.py` (RESULT PASS) and `make shot PAGE=Locked`. A deck older than
this change shows an empty overview on a locked snapshot: no content either.
