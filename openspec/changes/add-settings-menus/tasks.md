# Tasks

## 1. The model

- [x] 1.1 `tray/agent_deck_tray/settings_edit.py`: options from the defaults files (name, default, help, section, choices), the user file's current values (read-only when set with code), and updating assignments in place (replace, uncomment the template line, append, comment out at the default; refuse a broken file). Tests in `tray/tests/test_settings_edit.py`
- [x] 1.2 Parsing the window's fields (bool, choice, int, float, str, None, list of str; ranges) with tests; every choice default is in its choices
- [x] 1.3 `host/settings.py`: section headers

## 2. Windows

- [x] 2.1 `settings_window.py` (Tk, macOS): scrollable sections, Save, Save and install / Save and restart, Open file. Check on macOS with a screenshot
- [ ] 2.2 `settings_gtk.py` (GTK 3, Linux), the same layout. Open it once on Linux
- [x] 2.3 `agent-deck settings board|bridge`; Settings > Board settings... / Bridge settings... in the menu, falling back to the file when the window can't load
- [x] 2.4 The `restart` request: the app restarts itself; test in `tray/tests/`

## 3. Docs

- [x] 3.1 README, tray/README.md, docs/configuration.md point to the windows first; docs/kb entry for what was checked
