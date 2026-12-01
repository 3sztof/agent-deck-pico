# Spec Delta

## Purpose

Change board and bridge settings from a settings window instead of editing files, while the
user's settings files stay the one place those values live.

## ADDED Requirements

### Requirement: Settings windows

The app SHALL offer a board settings window and a bridge settings window, listing every
option of the defaults files grouped by section with its help text and current value: a
checkbox for on/off options, a dropdown for options with a fixed set of values, and a text
field for the rest. BACKEND and SESSION SHALL be left to the Mode menu.

#### Scenario: Changing the theme

- **WHEN** you choose crt under Theme in the board settings window and press Save and
  install on board
- **THEN** `THEME = 'crt'` is in your board settings file
- **AND** the app installs the deck, after which the deck uses the crt theme

#### Scenario: Changing a bridge setting

- **WHEN** you add a workspace name to Hide workspaces in the bridge settings window and
  press Save and restart
- **THEN** it is in HIDE_WORKSPACES in your bridge settings file, the app restarts, and the
  workspace leaves the deck within a few seconds

#### Scenario: An invalid value

- **WHEN** you type `bright` as Backlight and save
- **THEN** the window names the option and why, and the file is left as it was

### Requirement: Safe writes

A change from the window SHALL update only the lines of the settings that changed, keeping
every other line and comment, and SHALL never leave an invalid file.

#### Scenario: A file you edited by hand

- **WHEN** your board settings file has comments and three settings, and you change one in
  the window
- **THEN** only that line changes; the comments and the other two settings are kept

#### Scenario: Back to the default

- **WHEN** you set an option back to its default value and save
- **THEN** its line in your file is commented out

#### Scenario: A file with a syntax error

- **WHEN** your settings file doesn't parse
- **THEN** saving is refused with a message naming the file and the line, and the file is
  left as it was

#### Scenario: A value set with code

- **WHEN** your file sets an option with an expression or in an `if`
- **THEN** the window shows that option as set in your file and doesn't change it
