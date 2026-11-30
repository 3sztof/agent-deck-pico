# Design

## Context

Settings live in two user files read by `host/userconfig.py`: `settings.py` is executed over
`host/settings.py`'s globals (bridge), `config.py` is appended to the board's `config.py` at
install (`host/deviceset.py`). Both are Python so developers can write any value. The tray's
menus are pystray menus: items, checkboxes, radio items and submenus; no text fields (macOS
NSMenu and Linux AppIndicator both). Linux panels differ in how they render radio items.

## Goals / Non-Goals

**Goals:**
- No hand-edited file needed for the settings people actually change.
- Hand edits and menu edits coexist in the same file.

**Non-Goals:**
- A settings window (Tk). The setup guide already needs Tk on Linux; a settings window
  could come later on the same table of options.
- Every option in a menu: timings, FPS and colour depth stay in the file.

## Decisions

- **One table of menu-able options** (name, label, kind, choices or steps, which file,
  needs a board install or a bridge restart), shared by the menus, `agent-deck set/get` and
  the docs. Alternative: hand-written menu items per option, which drift from the CLI.
- **Edit one assignment in place.** Parse the user file with `ast`; if the name is assigned
  at top level, replace that line's value (keeping a trailing comment); else append
  `NAME = value`. Values are written with `repr()` of a validated Python literal only.
  Refuse to write when the file doesn't parse. Alternative: rewrite the whole file from the
  current values, which loses comments and ordering.
- **Validation from the defaults.** A value must match the type of the default in
  `device/config.py` / `host/settings.py`, and for choices, be one of them (themes from
  `device/theme.py`'s list, mounts from `lib/hardware.py` ORIENTATIONS).
- **Board changes don't install by themselves.** A board install takes about a minute and
  pauses the bridge; the menu offers it ("Reinstall to apply") instead of doing it on every
  click, so several changes cost one install.

## Risks / Trade-offs

- [Linux panels render radio items as plain items] → The checked mark still shows via the
  label ("Theme: hoodie"); test on Waybar/KDE once.
- [A user file with logic (if/for)] → Only top-level plain assignments are edited; anything
  else for that name makes the menu item read-only with a note "set in your file".

## Open Questions

- The exact list of menu options can be trimmed during implementation without changing the
  approach; the table in the code is the source of truth.
