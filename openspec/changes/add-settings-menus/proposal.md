# Proposal

## Why

The app's only way to change a setting today is **Settings > Edit bridge settings / Edit
board settings**, which opens a Python file in a text editor. That's fine for developers and
wrong for everyone else: a typo can stop a board install, and you have to know the names. The
common settings should be menus.

## What Changes

- **Settings > Board** submenu with the board settings people change: theme, big text,
  animation, brightness, dim after, LED on/off and brightness, done card, jump to new
  requests, mount (portrait/landscape) and which buttons navigate. Radio items and checkboxes
  only, no free text. Choosing one writes your board settings file and offers to reinstall
  the deck (the change needs a board install).
- **Settings > Bridge** submenu with: show prompts and replies (CONTEXT), show the model,
  hide workspaces (a list of the current workspaces as checkboxes), and verbose logging.
  Choosing one writes your bridge settings file and restarts the bridge (no board install).
- The same settings from the CLI: `agent-deck set THEME crt`, `agent-deck get`, for scripts
  and for Linux panels whose menus are limited.
- **Edit bridge settings... / Edit board settings...** move under **Settings > Advanced**,
  for the options without a menu item (timings in ms, FPS, colour depth).
- Values set from menus and values typed in the file stay one source of truth: the menus
  read and write the same `~/.config/agent-deck/*.py` files, keeping your comments and other
  lines.

## Capabilities

### New Capabilities

- `settings-menus`: changing board and bridge settings from the app's menus and CLI,
  writing the user's settings files safely.

### Modified Capabilities

- `tray-app`: the "Your settings" requirement changes from "edit a file" to menus first,
  files as the advanced path.

## Impact

- `tray/agent_deck_tray/tray.py` (menus), new `tray/agent_deck_tray/settings_edit.py` (read
  and update one assignment in a settings file without touching the rest), `cli.py`.
- `host/userconfig.py`: a writer next to the reader, sharing its validation.
- No device code change: the board reads the same `config.py` names as today.
- Docs: docs/configuration.md says which options have a menu item.
