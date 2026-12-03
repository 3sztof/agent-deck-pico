# Deck Specification

## Purpose

The deck is the board: a Pico 2 W with a 320x240 screen, four buttons and an RGB LED. It
shows every agent session the bridge sends, says which one needs you, and sends back only a
small, safe set of answers. Code: `device/` (main.py, deck_state.py, theme.py) on `lib/`.

## Requirements

### Requirement: Overview and one screen per session

The deck SHALL show an overview of all sessions plus one screen per agent session (an agent
tab, pane or terminal), headed by its workspace name and the task it works on.

#### Scenario: Several sessions

- **WHEN** the bridge sends three sessions, one waiting for an answer, one working, one idle
- **THEN** the overview lists the waiting and working ones as rows, most urgent first, and
  folds the idle one into an "idle" line
- **AND** each session has its own screen, reachable with the next button (B)

#### Scenario: Task shown instead of the folder

- **WHEN** a session's task title differs from its workspace name (a herdr space named after
  its folder)
- **THEN** the overview row and the session screen show the task, with the workspace name
  below or above it

### Requirement: Only safe answers

The deck SHALL only send allow once, deny, approve a plan keeping manual approvals, or one of
the listed answers. It SHALL never send "always", "all tools" or a bypass mode.

#### Scenario: Allowing a request

- **WHEN** a permission request is on screen and you hold Y for HOLD_MS (600 ms)
- **THEN** the deck sends allow once for that request id only
- **AND** a tap of Y does not allow; X denies with a tap

#### Scenario: A press meant for the previous screen

- **WHEN** a new request comes on screen
- **THEN** the action buttons ignore presses for ARM_MS (700 ms)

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

### Requirement: LED and brightness

The LED SHALL show the most urgent state: amber for a waiting request (blinking under 20 s
left), red for an unseen failure, breathing green for an unseen finish, dim blue while agents
work, a slow red blink when the bridge is gone. The screen SHALL stay at full brightness
unless DIM_AFTER_S is set.

#### Scenario: Default brightness

- **WHEN** no board settings are changed
- **THEN** the backlight is 1.0 and the screen never dims

### Requirement: Telling the bridge who it is

The deck SHALL answer the bridge's `{"t":"hey"}` with `{"t":"hi","v":<code version>}`, and
say hi by itself while it has no host.

#### Scenario: Quick app restart

- **WHEN** the app restarts within HOST_TIMEOUT_S (15 s)
- **THEN** the app learns the board's code version within a few seconds anyway

### Requirement: Themes

The deck SHALL offer seven themes, each with its own pet, named for what they show
(`matrix_hacker`, `amber_terminal`, `synthwave_daemon`, `glitch_ghost`, `pocket_mono`,
`deep_ocean`, `paper_desk`). The first names (`hoodie`, `crt`, `daemon`, `glitch`) SHALL still
select their theme.

#### Scenario: An old theme name

- **WHEN** your board settings say `THEME = "daemon"`
- **THEN** the deck shows the Synthwave Daemon theme, and the settings window shows
  `synthwave_daemon`

### Requirement: The pet

The pet SHALL have its own screen after the tabs (X feeds, Y plays, finished agent turns are
treats), and SHALL show on the overview below the rows when there is room, in the mood of the
most urgent state. The pet screen SHALL never answer or open anything.

#### Scenario: The pet on the overview

- **WHEN** a request is waiting and the overview has room below its rows
- **THEN** the pet shows there in its asking mood

#### Scenario: Feeding the pet

- **WHEN** you press X on the pet screen
- **THEN** its food goes up, it looks happy for about a second and says "yum!"; nothing is
  sent to the bridge
