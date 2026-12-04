# Proposal

## Why

Trying Agent Deck today means buying a Pico 2 W and a Display Pack first. The app already
knows every agent's state, but it shows nothing until a board is plugged in: the bridge only
builds snapshots while it serves a board. The app alone could be a useful status menu for
your agents, and a way to try Agent Deck before building one.

## What Changes

- The bridge reads agent state without a board: the menu bar icon, the summary and the
  session rows stay current, and clicking a row still opens that session.
- Each session row starts with a coloured dot in the menu bar icon's colours: amber (needs
  you), red (failed), green (your turn), blue (working), grey (idle or no status). macOS
  draws it as the menu item's image; Linux sends it to the panel as the item's icon.
- Without a board nothing is answered from the app. Requests are answered in the agent's
  terminal or app, as they are when the deck is away (no change to the safety rules).
- No board is not a problem state: the Board line says "not connected (optional)", and the
  setup guide treats the board as an optional last step.
- The README says near the top that the app works on its own and also drives the deck when
  one is connected, and that building one needs two parts (the case is optional).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tray-app`: a new requirement that the app shows agent state without a board, with a status
  dot per session.

## Impact

- `host/bridge.py` `Service.run`: keep building snapshots (for the app's state) while no
  board is connected.
- `tray/agent_deck_tray/menu.py` (an optional colour per item), `tray.py` (rows get their
  colour), `macos.py` (item images), `linux_tray.py` (`icon-data`), `icons.py` (the dot),
  `status.py` and `setup_checks.py` (wording), tests in `tray/tests/`.
- README, docs/setup.md.
- No device change. Approvals work as today when no deck is connected (cmux-tui and the
  herdr backends already pass requests back to the terminal when the deck isn't there).
