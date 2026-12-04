# Tasks

## 1. Bridge

- [x] 1.1 `Service.run`: while no board is found, publish a fresh snapshot every RESEND_S
  (or on `bridge.wake`) without writing anything. Test in `host/test_bridge.py`: with no
  port, `state()["snapshot"]` fills in and nothing is written; `make test` passes.

## 2. Menu dots

- [x] 2.1 `icons.status_dot(level, size)` and `menu.Item.colour`; `tray.py` gives every
  session row its level. Test in `tray/tests/test_status.py` (row colours) and
  `tray/tests/test_autostart.py` (the dot's colours).
- [ ] 2.2 macOS: set the row images after building the menu and in `update_menu`. Check with
  a screenshot of the open menu (or the user's, if screenshots stay black).
- [x] 2.3 Linux: dbusmenu `icon-data` in `MenuTree._apply`. Test in
  `tray/tests/test_linux_tray.py` (skips without libdbusmenu, as now); on-panel check later.

## 3. Wording and docs

- [x] 3.1 "Board: not connected (optional)"; the guide's board step optional. Tests in
  `tray/tests/test_status.py` and `tray/tests/test_setup_checks.py`.
- [x] 3.2 README: near the top, the app works without the deck and drives it when connected;
  building one is two parts, the case optional. docs/setup.md: a no-board path.
