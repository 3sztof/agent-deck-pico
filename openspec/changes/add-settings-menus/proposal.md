# Proposal

## Why

The app's only way to change a setting today is **Settings > Edit bridge settings / Edit
board settings**, which opens a Python file in a text editor. That's fine for developers and
wrong for everyone else: a typo can stop a board install, and you have to know the names.
Settings should be a window with a control per option.

## What Changes

- **Settings > Board settings...** and **Settings > Bridge settings...** open a settings
  window: every option of `device/config.py` / `host/settings.py`, grouped by the file's
  sections, with its help text from the file's comments. A checkbox for on/off options, a
  dropdown for choices (theme, mount, pet, navigation buttons, colour depth), a text field
  for numbers, text and lists.
- **Board window:** Save, and Save and install on the board (the change needs a board
  install, about a minute). **Bridge window:** Save and restart (the app restarts the
  bridge in a few seconds; no board install).
- **Open file** in each window keeps the text-file route for options and edits the window
  doesn't cover (values set with code). When the window can't be shown (no Tk on macOS, no
  GTK 3 on Linux), the menu items open the file as before.
- Values set in the window and values typed in the file stay one source of truth: the
  window reads and writes the same `~/.config/agent-deck/*.py` files, changing only the
  lines of the settings you changed and keeping your comments and other lines.
- `agent-deck settings board|bridge` opens the same window from a terminal.
- BACKEND and SESSION are not in the window: **Mode** and **Mode > Session** set them.

## Capabilities

### New Capabilities

- `settings-menus`: changing board and bridge settings from a settings window, writing the
  user's settings files safely.

### Modified Capabilities

- `tray-app`: the "Your settings" requirement changes from "edit a file" to a settings
  window first, the file as the advanced path.

## Impact

- New `tray/agent_deck_tray/settings_edit.py` (the options from the defaults files; read
  and update one assignment in a settings file without touching the rest),
  `settings_window.py` (Tk, macOS) and `settings_gtk.py` (GTK 3, Linux); `tray.py` (menu
  items, a `restart` request), `paths.py`, `cli.py`.
- `host/settings.py`: section headers, so the bridge window can group its options.
- No device code change: the board reads the same `config.py` names as today.
- Docs: README, tray/README.md and docs/configuration.md point to the windows first.
