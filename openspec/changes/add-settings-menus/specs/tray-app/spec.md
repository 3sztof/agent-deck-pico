# Spec Delta

## MODIFIED Requirements

### Requirement: Your settings

The app SHALL keep your settings in `~/.config/agent-deck/settings.py` (bridge) and
`config.py` (board), kept across app updates and read by `make deck` and `make deploy` too.
Settings > Board settings and Settings > Bridge settings SHALL open the settings windows;
each window SHALL also open its file directly.

#### Scenario: Board settings on install

- **WHEN** the board is installed or updated
- **THEN** your `config.py` values are appended to the board's defaults
- **AND** a file with a syntax error stops the install before anything is copied

#### Scenario: Editing the file

- **WHEN** you press Open file in a settings window, or the window can't be shown on this
  machine
- **THEN** the file opens in your text editor, created with every option listed and
  commented out if it didn't exist
