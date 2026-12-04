# Tray App Specification

## Purpose

The Agent Deck app is how regular users install, set up and run everything: a menu bar app
on macOS, a tray icon on Linux. It runs the bridge, shows the agents in its menu, flashes and
updates the board, connects agents and keeps settings. Code: `tray/agent_deck_tray/`.

## Requirements

### Requirement: Install without a checkout

The app SHALL install with `uv tool install git+...#subdirectory=tray` and `agent-deck
install`, bundling the bridge, the deck's code and the OpenCode plugin.

#### Scenario: First start

- **WHEN** the app starts for the first time
- **THEN** it opens the setup guide

### Requirement: Setup guide

The setup guide SHALL check each step live and offer a button where the app can fix it.

#### Scenario: cmux app

- **WHEN** the mode is the cmux app
- **THEN** the guide checks that cmux is installed, its socket is in password mode, the app
  has the password, the agents have cmux's hooks, and the board runs the current deck

#### Scenario: herdr app, herdr, cmux-tui

- **WHEN** the mode is one of these
- **THEN** the guide checks the multiplexer runs, the serial port is yours (Linux), the deck
  can answer Claude Code and OpenCode, and the board runs the current deck

### Requirement: Board install and flashing

The app SHALL put MicroPython and the deck on the board without `make`.

#### Scenario: New board

- **WHEN** you choose Flash firmware and hold BOOTSEL while plugging the board in
- **THEN** the app downloads the pinned Pimoroni UF2, checks its SHA-256, copies it to the
  RP2350 drive and then installs the deck

#### Scenario: Board without the deck

- **WHEN** a board has been connected for 10 s without saying hi
- **THEN** the menu offers "Install agent-deck on the board"

### Requirement: Mode and session

The app SHALL let you choose the multiplexer (Mode) and, except for the cmux app, its
session, and restart in that choice.

#### Scenario: Picking a herdr session

- **WHEN** you choose Mode > herdr app > Session > work
- **THEN** the app restarts and shows the agents of session "work"

### Requirement: Agent integrations

The app SHALL connect and disconnect the agent-deck Claude Code hook and OpenCode plugin,
and install cmux's hooks, from the guide or the CLI.

#### Scenario: Connect Claude Code

- **WHEN** you press Connect Claude Code
- **THEN** the app backs up `~/.claude/settings.json`, adds its hook once without touching
  other hooks, and refuses a file it can't parse

### Requirement: Your settings

The app SHALL keep your settings in `~/.config/agent-deck/settings.py` (bridge) and
`config.py` (board), kept across app updates and read by `make deck` and `make deploy` too.

#### Scenario: Board settings on install

- **WHEN** the board is installed or updated
- **THEN** your `config.py` values are appended to the board's defaults
- **AND** a file with a syntax error stops the install before anything is copied

### Requirement: Native look

On macOS the menu bar icon SHALL be a template image tinted like system icons, with the
status dot in its own colour; the setup guide SHALL show as "Agent Deck" in the Dock.

#### Scenario: Dark menu bar

- **WHEN** the menu bar is dark
- **THEN** the deck shape is light, as other menu bar icons are, and the dot keeps its colour

### Requirement: Works without a board

The app SHALL show your agents' state in its icon and menu whether or not a board is
connected, with one row per session that starts with a dot in that session's status colour.
Without a board it SHALL answer nothing; requests go to the agent's terminal or app.

#### Scenario: No board

- **WHEN** no board is connected and one agent is working while another waits for you
- **THEN** the menu bar icon's screen is amber, the summary says "1 needs you, 1 working",
  and the two session rows start with an amber and a blue dot
- **AND** the Board line says "Board: not connected (optional)"

#### Scenario: Opening a session without a board

- **WHEN** no board is connected and you click a session row
- **THEN** the app opens that session, as it does with a board

#### Scenario: A request without a board

- **WHEN** no board is connected and an agent asks for permission
- **THEN** the request is shown as needing you, and the agent asks in its own terminal or app

#### Scenario: Plugging a board in

- **WHEN** a board with the deck is plugged in while the app runs
- **THEN** the deck shows the same sessions within a few seconds, without a restart

### Requirement: Virtual deck menu item

The menu SHALL have a Show virtual deck / Hide virtual deck item that opens and closes the
virtual deck window, and the app SHALL remember whether it was open across restarts.

#### Scenario: After a restart

- **WHEN** the virtual deck was open when you quit the app and you start it again
- **THEN** the virtual deck opens again
