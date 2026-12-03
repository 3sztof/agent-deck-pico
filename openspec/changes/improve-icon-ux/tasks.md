# Tasks

## 1. Check in place

- [ ] 1.1 macOS menu bar, light and dark, idle / working / needs you / no board: screenshots into docs/demo/, findings with the date in docs/kb/workflow.md
- [x] 1.2 Setup guide open: does the Dock and Cmd-Tab show "Agent Deck" with the icon? Screenshot; record the result
- [ ] 1.3 Launchpad, Spotlight and Finder after `make tray-install`: the new icon without logout? Record; if not, what clears it
- [ ] 1.4 One Linux panel (Waybar or KDE), light and dark: tray icon and launcher entry; screenshots and findings

## 2. Fix what 1.x found

- [x] 2.1 If 1.2 shows "Python": run the guide from the app bundle's executable (a second bundle executable or `open -a "Agent Deck" --args guide`); verify with the 1.2 check again
- [ ] 2.2 If 1.4 shows the tray icon unreadable on a light panel: draw it for the panel's theme (or a symbolic icon); verify with the 1.4 check again
- [ ] 2.3 Sizes of the dot and the no-board look from 1.1; tests in `tray/tests/test_autostart.py` keep the template black-only and the sizes macOS wants

## 3. One icon source

- [ ] 3.1 `tools/icon_sheet.py` draws docs/demo/menubar-icons.png from `icons.tray_template` / `tray_dot` / `app_icon`; regenerate the sheet and the README image; `make test-tray` passes

## Status (triage 2026-12-03)

Not started. Section 1 is manual checks (menu bar light/dark, Dock name, Launchpad, a Linux panel); section 2 depends on what they find. 3.1 is partly there: tools/icon_sheet.py already draws from `icons.tray_icon`, not yet from `tray_template` / `tray_dot` / `app_icon`. Low risk, can start on macOS any time.
