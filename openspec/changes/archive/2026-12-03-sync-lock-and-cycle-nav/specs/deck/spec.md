# Spec Delta

## MODIFIED Requirements

### Requirement: Overview navigation

On the overview, X SHALL open the highlighted session on the computer (as X opens a session
on its own screen) and Y SHALL move the highlight through the session rows. The navigation
pair SHALL cycle through the screens (overview, sessions, pet): A to the previous, B to the
next, both wrapping; holding A SHALL go to the overview and holding B SHALL repeat next.

#### Scenario: Default highlight

- **WHEN** the overview comes on screen
- **THEN** the highlight is on the session that needs you most (a request, then an unseen
  failure, an unseen finish, a failure, a working session, a finish)

#### Scenario: Moving and opening

- **WHEN** you press Y twice, then X
- **THEN** the highlight moves down two rows (wrapping after the last), and X asks the bridge
  to open that session
- **AND** the highlighted row is always drawn, even when the list overflows

#### Scenario: After opening

- **WHEN** the bridge reports a session opened
- **THEN** the deck returns to the overview and the highlight resets

#### Scenario: Cycling

- **WHEN** you are on the overview with two sessions and the pet screen, and tap A
- **THEN** the deck shows the pet screen (the last one); a tap of B from there shows the
  overview again

#### Scenario: Holding A

- **WHEN** you are on any session screen and hold A for 500 ms
- **THEN** the deck shows the overview, and keeping A down does nothing more
