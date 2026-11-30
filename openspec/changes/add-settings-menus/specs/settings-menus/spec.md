# Spec Delta

## Purpose

Change the common board and bridge settings from the app's menus and CLI instead of editing
files, while the user's settings files stay the one place those values live.

## ADDED Requirements

### Requirement: Board settings menu

The app SHALL offer the common board settings as menu items: radio items for choices
(theme, mount, navigation buttons, brightness and dim-after steps) and checkboxes for on/off
settings. The menu SHALL show the current value.

#### Scenario: Changing the theme

- **WHEN** you choose Settings > Board > Theme > crt
- **THEN** `THEME = "crt"` is in your board settings file
- **AND** the app offers "Reinstall agent-deck on the board to apply", and after the install
  the deck uses the crt theme

### Requirement: Bridge settings menu

The app SHALL offer the common bridge settings as menu items, and apply a change by
restarting the bridge, without a board install.

#### Scenario: Hiding a workspace

- **WHEN** you tick a workspace under Settings > Bridge > Hide workspaces
- **THEN** its name is added to HIDE_WORKSPACES in your bridge settings file and it leaves
  the deck within a few seconds

### Requirement: Safe writes

A change from a menu or the CLI SHALL update only that setting's line in the user's file,
keeping every other line and comment, and SHALL never leave an invalid file.

#### Scenario: A file you edited by hand

- **WHEN** your board settings file has comments and three settings, and you change one
  from the menu
- **THEN** only that line changes; the comments and the other two settings are kept

#### Scenario: A file with a syntax error

- **WHEN** your settings file doesn't parse
- **THEN** the menu change is refused with a message naming the file and the line, and the
  file is left as it was

### Requirement: Same settings from the CLI

The app SHALL provide `agent-deck get [NAME]` and `agent-deck set NAME VALUE` for the same
settings the menus cover, validating the value the same way.

#### Scenario: Setting an unknown value

- **WHEN** you run `agent-deck set THEME neon`
- **THEN** it exits with an error listing the valid themes and changes nothing
