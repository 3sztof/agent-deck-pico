# Spec Delta

## MODIFIED Requirements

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

#### Scenario: T3 Code

- **WHEN** the mode is T3 Code
- **THEN** the guide checks that T3 Code's server answers, that Agent Deck is signed in with
  Read only access (button: Sign in to T3 Code), and that the board runs the current deck
- **AND** it says that approvals are answered in T3 Code, not on the deck
