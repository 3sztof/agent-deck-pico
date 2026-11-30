# Spec Delta

## MODIFIED Requirements

### Requirement: Your settings

The app SHALL keep your settings in `~/.config/agent-deck/settings.py` (bridge) and
`config.py` (board), kept across app updates and read by `make deck` and `make deploy` too.
Common settings SHALL be changed from the Settings menus; opening the files directly SHALL
be under Settings > Advanced.

#### Scenario: Board settings on install

- **WHEN** the board is installed or updated
- **THEN** your `config.py` values are appended to the board's defaults
- **AND** a file with a syntax error stops the install before anything is copied

#### Scenario: An option without a menu item

- **WHEN** you need an option the menus don't cover (for example HOLD_MS)
- **THEN** Settings > Advanced > Edit board settings opens the file with every option
  listed and commented out
