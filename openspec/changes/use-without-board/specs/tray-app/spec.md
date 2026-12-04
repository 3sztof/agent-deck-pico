# Spec Delta

## ADDED Requirements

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
