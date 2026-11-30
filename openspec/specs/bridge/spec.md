# Bridge Specification

## Purpose

The bridge runs on the computer: it reads agent state from a multiplexer, sends the deck
compact snapshots over USB serial, and turns the deck's button presses into answers. Code:
`host/` (bridge.py, herdr_core.py, herdr.py, cmux_tui.py, approvals.py, agent_hook.py) and
`opencode/`. It runs inside the app or as `make deck`.

## Requirements

### Requirement: Backends

The bridge SHALL support four multiplexers: the herdr app (herdr-core), herdr (terminal),
the cmux app (macOS) and cmux-tui.

#### Scenario: Automatic choice

- **WHEN** no backend is set
- **THEN** it uses the one it runs in, else the herdr app when herdr-core's default socket
  exists, else on Linux herdr then cmux-tui, else on macOS the cmux app (herdr when the cmux
  app isn't installed)

#### Scenario: Chosen by hand

- **WHEN** BACKEND is set in settings, or a mode is chosen in the app
- **THEN** that backend is used; the app's choice wins over the settings file

### Requirement: Answers only for the right session

The bridge SHALL deliver an answer only to the request it was shown for, and only with the
modes the deck may send.

#### Scenario: OpenCode's shared server

- **WHEN** the OpenCode plugin reports every session with the terminal that started the
  shared `opencode serve` (all "t1")
- **THEN** on the herdr app the bridge places sessions and requests by herdr-core's
  per-terminal status records instead
- **AND** a request it can't place goes to the "Other" screen, never to a guessed terminal

### Requirement: Requests survive short outages

A request waiting on the deck SHALL stay there through up to AWAY_GRACE_S (20 s) without the
board, then go back to the agent's terminal.

#### Scenario: Board update

- **WHEN** the board disconnects for a few seconds while a question is on the deck
- **THEN** the question is still on the deck when the board comes back
- **AND** the app log records how each request ended (answered, withdrawn, passed back)

### Requirement: Opening a session

The bridge SHALL bring a session to the front on the computer when the deck asks, where the
multiplexer allows it.

#### Scenario: herdr app on macOS

- **WHEN** the deck asks to open a herdr app terminal
- **THEN** the bridge runs `herdr-app do agent.focus --terminal <t>` and brings Herdr to the
  front

#### Scenario: cmux-tui

- **WHEN** the backend is cmux-tui
- **THEN** snapshots say `"go": 0` and the deck hides "open", because cmux-tui can't switch
  an attached window
