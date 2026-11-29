# Agent Deck menu bar app

A macOS menu bar app, or a tray icon on Linux, that runs the bridge between your multiplexer
(the cmux app; herdr or cmux-tui on Linux) and the board for you, so you don't need a terminal
with `make deck` open. It also shows your agents in the menu, opens their tabs
in cmux, and puts the deck's code on the board.

## Install

From a checkout of this repo, with [uv](https://docs.astral.sh/uv/) installed:

```sh
make tray-install
```

That runs `uv tool install --force ./tray` (the `agent-deck` and `agent-deck-tray` commands go
to `~/.local/bin`) and `agent-deck install`, which adds `~/Applications/Agent Deck.app`
(Spotlight finds it), starts the app at login and starts it now. The package bundles the
bridge (`host/`), the deck's code (`device/`) and `lib/`, so it doesn't need the checkout to
run.

Don't run `make deck` at the same time: only one program can use the board's port.

## On Linux

`make tray-install` adds a launcher entry (`~/.local/share/applications`) and an autostart
entry (`~/.config/autostart`). The icon uses the panel's StatusNotifierItem tray (Omarchy,
Waybar, KDE) and needs the system's `libayatana-appindicator`. There is no socket password:
herdr's and cmux-tui's sockets are private to your user. You need access to the board's serial
port (Arch: group `uucp`, see [docs/setup.md](../docs/setup.md#linux-with-herdr-or-cmux-tui)).

## First run: cmux socket access

cmux only lets programs it didn't start use its control socket in **password** mode. The app
isn't started by cmux, so it needs that mode and the same password. If cmux refuses it, the
**Setup guide** opens by itself; you can also open it from the menu. It checks each step live:

1. **cmux is installed.**
2. **cmux's socket is in password mode.** The button opens cmux **Settings > Automation**: set
   **Socket control mode** to **password** and type a new password into **Socket password**.
   Use one you don't use anywhere else.
3. **Agent Deck has the socket password.** Type the same password into the guide's field and
   press **Save**. The guide tries it against cmux first and only then stores it in your macOS
   Keychain (service `agent-deck`, account `cmux-socket`). It is never shown or logged.
4. **The board runs the current deck.** Plug the board in; if the version differs, use
   **Board > Update agent-deck on the board** in the menu.

Any program that knows the socket password can do what the `cmux` CLI can, including typing
into terminals and answering agent requests. The deck itself only ever sends allow-once,
deny, plan-with-manual-edits, listed answers and "open tab". cmux's own CLI and your agents'
hooks keep working in password mode.

To undo: set Socket control mode back to **cmux processes only** in cmux and press **Forget
password** in the guide.

## The menu

| Section | What's in it |
|---|---|
| Summary | "1 needs you, 2 working", or the problem (no board, cmux refused the password) |
| One row per agent tab | its state and how long ("WORKING 12m", "YOUR TURN 30s ago"); click it to open the tab in cmux |
| Only when needed | **Update agent-deck on the board** when the board runs older code; **Update Agent Deck to x.y.z** when a newer app release exists |
| **Board** | connection, the code version on the board, Update / Reinstall agent-deck on the board |
| **Mode** | which multiplexer: Automatic (shows what it picked), herdr, cmux-tui; cmux app on macOS. Choosing one restarts the app |
| **Settings** | Setup guide, Start at login, Check for updates, Open log, the app's version |
| Quit Agent Deck | |

<p align="center"><img src="../docs/demo/menubar-icons.png" width="600" alt="The menu bar
icon on dark and light menu bars: an amber dot needs you, red failed, green finished, blue
working, no dot all quiet; a dimmed, hollow deck with a slash means no board"></p>

The icon is the deck. Its dot has the colour of the deck's LED, most urgent first. Without a
board the deck is drawn dimmed and hollow; the dot still shows your agents.

**Update / Reinstall agent-deck on the board** does what `make deploy` does: it pauses the
bridge, stops the deck, copies the files shipped with the app, restarts the board and resumes
the bridge (about a minute; the deck shows a still frame meanwhile). The deck reports its
code version, so the top-level update line appears only when the app ships different code.

## Updating the app

The app looks for a newer release of
[3sztof/agent-deck-pico](https://github.com/3sztof/agent-deck-pico/releases) once a day (the
first time a minute after start; **Settings > Check for updates** asks right away). Only the
GitHub API is contacted, and nothing installs until you choose **Update Agent Deck to
x.y.z**: that opens Terminal, runs `uv tool install --force` for that release tag and
restarts the app. While the repo is private the check uses your `gh` login; without one it
finds nothing.

Releases come from the release workflow (`.github/workflows/release.yml`): a tag
`v<version>` that matches the app's version publishes a GitHub release with the wheel, the
sdist and their SHA-256 sums. The update installs from the tag itself; the files are there
for a manual install (`uv tool install --force agent_deck_tray-<version>-py3-none-any.whl`).
How to cut one: [docs/development.md](../docs/development.md#ci-and-releases).

## Commands

```sh
agent-deck status      # running?, board, board version, cmux state, mode, log path
agent-deck mode        # the multiplexer in use; `agent-deck mode herdr|cmux-tui|cmux-app|auto` sets it
agent-deck start       # start in the background (does nothing if it runs)
agent-deck stop
agent-deck guide       # the setup guide
agent-deck install     # ~/Applications bundle + start at login, then start
agent-deck uninstall   # remove those (the Keychain password stays: see above)
```

Log: `~/Library/Application Support/agent-deck/agent-deck.log` on macOS,
`~/.local/state/agent-deck/agent-deck.log` on Linux (also **Open log** in the menu). To remove the app completely: `agent-deck uninstall`, then `uv tool uninstall
agent-deck-tray`.

## Development

```sh
cd tray && uv run --group dev pytest -q     # or `make test-tray` from the repo root
uv run agent-deck tray                      # run in the foreground from the checkout
```

`status.py`, `setup_checks.py`, `board.py`, `autostart.py` and `instance.py` have no UI imports
and are tested on their own; `tray.py` (pystray, main thread) and `guide.py` (Tk, a separate
process: on macOS both need the main thread) only display them. `hatch_build.py` bundles
`../host`, `../device` and `../lib` into the wheel without tests, and into the sdist as
`host/`, `device/` and `lib/`, so a wheel built from the sdist has the same files.
