# Tasks

## 1. Writing settings safely

- [ ] 1.1 `tray/agent_deck_tray/settings_edit.py`: read the current value of a setting (user file, else default) and set one top-level assignment in place, keeping other lines and comments; refuses an unparsable file. Tests in `tray/tests/test_settings_edit.py` (replace, append, keep comments, refuse broken file, refuse non-literal)
- [ ] 1.2 The options table (name, label, kind, choices, file, apply: board install or bridge restart) with validation against the defaults; tests that every entry names a real setting with a matching default type

## 2. CLI

- [ ] 2.1 `agent-deck get [NAME]` and `agent-deck set NAME VALUE` on the table; tests in `tray/tests/test_settings_edit.py` for a valid set, an invalid value, an unknown name

## 3. Menus

- [ ] 3.1 Settings > Board and Settings > Bridge submenus from the table, showing current values; Settings > Advanced holds the two Edit items. Check on macOS by opening the menu; record in docs/kb/workflow.md
- [ ] 3.2 Board change: write, then a "Reinstall agent-deck on the board to apply" item until the next install; bridge change: write and restart the bridge. Check both on the board (`make shot` after a theme change)
- [ ] 3.3 Hide workspaces: checkboxes for the workspaces in the last snapshot plus the ones already hidden; check it hides one on the deck

## 4. Docs

- [ ] 4.1 docs/configuration.md: which options have a menu item and where; README "Settings" paragraph points to the menus first
