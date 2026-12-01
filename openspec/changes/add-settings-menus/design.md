# Design

## Context

Settings live in two user files read by `host/userconfig.py`: `settings.py` is executed over
`host/settings.py`'s globals (bridge), `config.py` is appended to the board's `config.py` at
install (`host/deviceset.py`). Both are Python so developers can write any value. The tray's
menus (pystray, linux_tray.py) have no text fields, and the setup guide already is a
separate window process: Tk on macOS, GTK 3 on Linux (uv's standalone Tk has no Xft there,
docs/kb/tray-linux.md).

## Goals / Non-Goals

**Goals:**
- No hand-edited file needed to change any plain setting.
- Hand edits and window edits coexist in the same file.
- A new option in `device/config.py` or `host/settings.py` shows up in the window without
  touching the window's code.

**Non-Goals:**
- A CLI `get/set` (the plan before this one had it; nobody asked for it).
- An "unsaved changes" prompt on close.

## Decisions

- **The window is built from the defaults files.** `settings_edit.options()` reads
  `device/config.py` / `host/settings.py` with `ast`: each top-level `NAME = literal` up to
  the END marker is an option, its default the literal, its help the comment block above it
  (plus a trailing comment), its group the last `# ---- section ----` header. Alternative: a
  hand-written table of options, which drifts from the files.
- **The control follows the default's type**: bool a checkbox; a known list of choices a
  dropdown (themes from `device/theme.py` THEMES, mounts from `lib/hardware.py`
  ORIENTATIONS, pets from `lib/pet.py` SKINS, read with `ast`; NAV_BUTTONS and COLOR_DEPTH
  fixed); int, float, str, None (empty = None) and list of str (comma-separated) a text
  field. Numbers must be 0 or more; BACKLIGHT and DIM_LEVEL 0-1, LED_BRIGHTNESS 0-255.
- **Edit one assignment in place.** Parse the user file with `ast`. Set a value: replace a
  plain top-level assignment of the name (keeping its trailing comment); else uncomment the
  template's `# NAME = ...` line; else append. Set the default: comment the assignment out.
  Values are written with `repr()` of a validated literal. The result must parse, or
  nothing is written; writes go through a temporary file. A missing file is created from
  the template (every option commented out), as Open file does.
- **Read-only when the file uses code.** A name assigned more than once, inside a block, or
  to something other than a literal shows its value as "set in your file" and can't be
  changed from the window.
- **Applying.** Board: the window asks the running app to install (the existing
  `install_board` request; the app holds the serial port). Bridge: a new `restart` request
  makes the app restart itself (as a Mode change does). Without a running app the window
  says how to apply.
- **One model, two toolkits.** `settings_edit.py` has everything but widgets (options,
  current values, parsing the fields, saving, notes); `settings_window.py` (Tk) and
  `settings_gtk.py` only lay it out.

## Risks / Trade-offs

- [A comment block shared by several options (DONE_CARD, DONE_CARD_MS...)] → It is the help
  of the first; the others show only their own trailing comment.
- [The GTK window is written without a Linux machine at hand] → Same model as the Tk window
  and tested model code; open it once on Linux before archiving (tasks).
