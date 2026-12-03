# screen-lock Specification

## Purpose

Keeps what the deck shows and what it can do in step with the computer's screen lock, so a
locked computer doesn't leave agent content readable or approvable on the desk.

## Requirements

### Requirement: Locked snapshots carry no content

While the computer's screen is locked, the bridge SHALL send the deck only a lock flag and
counts: requests waiting, sessions working, and sessions that finished or failed. It SHALL
send no workspace or tab names, prompts, replies, tool commands, request text or answers.

#### Scenario: Locking with a request waiting

- **WHEN** you lock the computer while a permission request and two working sessions are on
  the deck
- **THEN** within RESEND_S (3 s) the deck receives a snapshot with the lock flag, 1 request
  and 2 working, and nothing else that names or quotes a session

#### Scenario: Unlocking

- **WHEN** you unlock the computer
- **THEN** the next snapshot is a normal one, within RESEND_S

### Requirement: The deck's lock screen

On a locked snapshot the deck SHALL show a lock screen in its theme with the counts, set the
backlight to DIM_LEVEL, and keep the LED showing the most urgent state. After unlocking it
SHALL return to the screen it was on, at BACKLIGHT.

#### Scenario: Lock screen

- **WHEN** a locked snapshot arrives with 1 request waiting
- **THEN** the deck shows the lock screen saying 1 request is waiting, the backlight dims and
  the LED is amber

#### Scenario: Back to work

- **WHEN** you were on a session's screen before locking and you unlock
- **THEN** the deck shows that session's screen again

### Requirement: No answers while locked

While locked, the deck SHALL ignore every button, and the bridge SHALL refuse any answer or
"open" request from the deck. Requests stay waiting and follow the usual timeouts.

#### Scenario: Pressing allow on a locked deck

- **WHEN** the computer is locked and you hold the allow button
- **THEN** nothing is sent, and the request is still waiting after you unlock

#### Scenario: An answer arriving after the lock

- **WHEN** the deck sends an answer that reaches the bridge after the screen locked
- **THEN** the bridge does not deliver it and acks it as failed ("computer locked")

### Requirement: Turning lock sync off

The bridge SHALL sync the lock by default, and SHALL skip it when LOCK_SYNC is False in the
bridge settings, or when it can't tell the lock state (it then treats the screen as
unlocked).

#### Scenario: Lock sync off

- **WHEN** LOCK_SYNC = False and you lock the computer
- **THEN** the deck keeps showing content as before

#### Scenario: Unknown lock state

- **WHEN** the bridge runs where it can't read the lock state (no logind session on Linux)
- **THEN** it logs that once and sends normal snapshots
