# Tasks

## 1. Lock state on the computer

- [x] 1.1 `host/screenlock.py`: `locked() -> True | False | None` (macOS CGSession via ctypes,
  Linux `loginctl LockedHint`, else None), cached for 1 s. Verify: `host/test_screenlock.py`
  (parsers and cache with fakes), and by hand: lock the Mac, `uv run python -c` prints True.
  Record the key, macOS version and 2.3 ms cost in `docs/kb/screen-lock.md` (new, indexed in
  `docs/kb/README.md`).
- [x] 1.2 `host/settings.py`: `LOCK_SYNC = True` with a help comment (the settings window
  reads it). Verify: `make test` (settings tests).

## 2. Bridge

- [x] 2.1 `Service.serve`: when locked, send `{"t":"s","lk":1,"n":[asks,run,done,err],"w":[]}`
  built from the normal snapshot; a lock change sends at once. Verify: `host/test_bridge.py`
  test with a fake lock and fake serial: no names or text in the locked frame, counts right,
  normal frame after unlock.
- [x] 2.2 Refuse `r` and `go` while locked (`ok: false`, `m: "computer locked"`), log it.
  Verify: `host/test_bridge.py`, the fake bridge's reply/focus are never called.

## 3. Deck

- [x] 3.1 `device/main.py`: lock mode from `lk` (keep last state, counts, dim, buttons inert,
  LED from counts, restore screen on unlock); `device/theme.py`: `Theme.lock()`. Verify:
  `make check`; `host/test_device_state.py` for the LED counts helper; `make shot` of the lock
  screen in two themes (board attached), note in `docs/kb/graphics.md` if anything new.
- [x] 3.2 A/B navigation: tap A previous, hold A overview (once), tap B next, hold B repeats
  next; drop the overview jump; labels `A prev` / `next B`. Verify: `host/test_device_state.py`
  for the hold helper, `make shot` of the overview and a session screen, by hand on the board.
- [x] 3.3 Device script `tools/deck-device/lock_test.py` feeding locked/unlocked snapshots and
  presses (ends with `RESULT PASS`): nothing sent while locked, screen restored after.

## 4. Docs

- [x] 4.1 Update `docs/using.md` (button table, lock), `docs/configuration.md` (LOCK_SYNC,
  NAV_BUTTONS text), `docs/how-it-works.md` (protocol `lk`/`n`), `device/config.py` comments,
  `device/main.py` docstring, `tools/button_map.py`. Verify: `make check` and `make test`.
