# virtual-deck Specification

## Purpose

Runs the deck's own screens in a window on the computer, so you can use and try Agent Deck
without building one, with the same answers and safety rules as the USB deck.

## Requirements

### Requirement: The deck in a window

The app SHALL offer a small window that shows the deck's screen with its four buttons, a
keycap under each naming the key that presses it, and the LED, drawn by the deck's own code
and board settings. A global shortcut SHALL bring it to the front with focus.

#### Scenario: Opening it

- **WHEN** you choose Show virtual deck in the menu
- **THEN** a window opens with the deck's overview in your board settings' theme, and the
  menu item becomes Hide virtual deck

#### Scenario: The shortcut

- **WHEN** the virtual deck is behind other windows and you press Control-Option-Command-D
- **THEN** it comes to the front with keyboard focus; pressing it again while it has focus
  sends it away

#### Scenario: Keys and clicks

- **WHEN** the window has focus and you press w (or Y), or click its Y button
- **THEN** the deck reacts as to the board's Y button; q, w, a and s are X, Y, A and B as
  laid out on the deck (X Y on top, A B below), and holding a key holds the button

### Requirement: Requests wait for the virtual deck

While the virtual deck is open, requests SHALL wait for an answer there as they do for a
USB deck, and go back to the agent's terminal when it is closed (after AWAY_GRACE_S).

#### Scenario: No board, window open

- **WHEN** no board is connected, the virtual deck is open and an agent asks for permission
- **THEN** the request is on the virtual deck and the agent waits for its answer

### Requirement: Same answers, same rules

The virtual deck SHALL receive the same snapshots as a USB deck and send answers through the
bridge with the same rules: allow only by holding Y for HOLD_MS, no presses for ARM_MS after
a new request, only listed answers, nothing while the computer is locked.

#### Scenario: Allowing a request

- **WHEN** a permission request is on the virtual deck and you hold Y for 600 ms
- **THEN** the bridge allows it once, and a tap of Y alone does not

#### Scenario: Both decks

- **WHEN** a USB deck and the virtual deck show the same request and you deny it on one
- **THEN** both show it as answered, and the other's later press does nothing

### Requirement: Without a board

The virtual deck SHALL work with no board connected.

#### Scenario: No hardware

- **WHEN** no board is plugged in and you open the virtual deck
- **THEN** it shows your sessions within a few seconds, as a USB deck would
