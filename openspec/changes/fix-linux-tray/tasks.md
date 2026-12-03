# Tasks

## 1. Stable menu (both platforms)

- [x] 1.1 Add a menu structure key in `tray/agent_deck_tray/tray.py` (item kinds, nesting, actions; not text). `refresh()` calls `update_menu()` only when the key changes. Test in new `tray/tests/test_menu.py`: elapsed-time and summary changes keep the key; a new tab, an update line or a new session change it
- [x] 1.2 Record the findings in new `docs/kb/tray-linux.md` (link it from `docs/kb/README.md`): `set_menu` re-registers the item (probe, 2026-11-30), and the running app sent `LayoutUpdated` every 1 to 2 s. Verify with the `dbus-monitor` command in that file: after 1.1 a running app sends no `LayoutUpdated` while nothing structural changes

## 2. Own tray item on Linux

- [x] 2.1 New `tray/agent_deck_tray/linux_tray.py`: a StatusNotifierItem on `Gio` with `ItemIsMenu = true`, `IconPixmap` from the PIL image, `Title` and `ToolTip`, registered once and again when the watcher reappears. Test in new `tray/tests/test_linux_tray.py` with a fake bus: the exported properties, the ARGB32 pixel order, one registration per watcher
- [x] 2.2 Menu over `Dbusmenu.Server` from the same item list; text, enabled and checked changes use `property_set` in place, structure changes rebuild the root. Test in `test_linux_tray.py`: a text change leaves the item ids the same, a new row adds one
- [x] 2.3 `TrayApp` uses `linux_tray` on Linux and falls back to pystray (with a log line) when `Dbusmenu` or `Gio` can't load. Test the fallback in `test_linux_tray.py`; `make test-tray` passes
- [ ] 2.4 On Omarchy's bar: left click and right click both open the menu; Mode stays open 30 s while an agent works; `busctl --user get-property org.kde.StatusNotifierWatcher /StatusNotifierWatcher org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems` lists the item once. Screenshot into `docs/demo/`, results with the date in `docs/kb/tray-linux.md`
- [ ] 2.5 macOS: left and right click open the menu, and a submenu stays open across refreshes (manual check). Record it in `docs/kb/tray-linux.md` under a macOS note, or say it was not checked

## 3. Setup guide on GTK (Linux)

- [x] 3.1 Split `tray/agent_deck_tray/guide.py`: shared `checks()`, `BUTTONS` and the action handler; the Tk window for macOS; a GTK 3 window for Linux. Test in `tray/tests/test_setup_checks.py` that the action handler returns the same notes as before for each button
- [x] 3.2 `TrayApp.open_guide` and `agent-deck guide` check for PyGObject on Linux instead of `_tkinter`. Test the check in `test_setup_checks.py`
- [ ] 3.3 Open the guide on Omarchy, light and dark GTK theme: screenshot into `docs/demo/`, and note in `docs/kb/tray-linux.md` that uv's CPython Tk 9.0 has no Xft (`tkinter.font.families()` returned only `fixed`, 2026-11-30)
- [x] 3.4 Docs: drop `tk` from the Linux requirements in `README.md` and `tray/README.md`; `docs/setup.md` says the guide needs nothing extra on Linux

## 4. Shibumi

- [x] 4.1 Docs in `tray/README.md`: under the Shibumi bar the icon is in the "Tray Apps" drawer, and Shibumi keeps its own pinned list (pin it there). Findings in `docs/kb/tray-linux.md`
- [ ] 4.2 With the Shibumi bar active: the item shows once, left click opens the menu from the bar and from the drawer, and a pin survives an app restart. Screenshot and dated result in `docs/kb/tray-linux.md`; if something differs from the design's `[INFERENCE]`, fix it or record it

## Status (triage 2026-12-03)

Code done (menu key, own StatusNotifierItem, dbusmenu, fallback). Open: 2.4, 3.3 and 4.2 need an Omarchy/Shibumi desktop, 2.5 a manual click check on macOS. All are checks with screenshots, no planned code. Needs a Linux machine.
