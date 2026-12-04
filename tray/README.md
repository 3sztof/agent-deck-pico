# Agent Deck menu bar app

A macOS menu bar app, or a tray icon on Linux, that runs the bridge between your multiplexer
(the herdr app, herdr, the cmux app or cmux-tui) and the deck: the board, the virtual deck
window, or none at all. It shows your agents in the menu, opens
their tabs, flashes and updates the board, connects your agents, and keeps your settings.

## Install

```sh
uv tool install git+https://github.com/3sztof/agent-deck-pico#subdirectory=tray
~/.local/bin/agent-deck install
```

`uv tool install` puts the `agent-deck` and `agent-deck-tray` commands in `~/.local/bin`
(`uv tool update-shell` adds that to your PATH). `agent-deck install` adds the app to your apps
(`~/Applications/Agent Deck.app` on macOS, Spotlight finds it; a launcher entry in
`~/.local/share/applications` on Linux), starts it at login and starts it now. The package
bundles the bridge (`host/`), the deck's code (`device/`, `lib/`) and the OpenCode plugin, so
it doesn't need a checkout. From a checkout, `make tray-install` does the same.

Only one program can use the board's port: don't run `make deck` while the app runs.

On Linux the icon uses the panel's StatusNotifierItem tray (Omarchy, Waybar, KDE, GNOME with
the AppIndicator extension). Left or right click opens the menu. It needs the system's
`libayatana-appindicator`, which brings GTK 3 and libdbusmenu; the setup guide is a GTK window
that follows your desktop's font and light or dark theme (Arch: `sudo pacman -S
libayatana-appindicator`). You need access to the board's serial port (Arch: group `uucp`,
see [docs/setup.md](../docs/setup.md#the-herdr-app-herdr-and-cmux-tui)).

## The setup guide

The guide opens on the first start, when cmux refuses the app's password, and from
**Settings > Setup guide**. It checks each step every few seconds. A step the app can fix has
a button:

| Mode | Steps |
|---|---|
| cmux app | cmux is installed; its socket is in password mode (button: open cmux's settings); Agent Deck has the password (type it, **Save**); your agents report to cmux (**Install cmux hooks**) |
| herdr app, herdr, cmux-tui | the multiplexer runs; the serial port is yours (Linux); the deck can answer Claude Code (**Connect Claude Code**) and OpenCode (**Connect OpenCode**) |
| all | the board runs the current deck (**Flash firmware** for a new board, **Install the deck**) |

What each button changes: [docs/setup.md](../docs/setup.md). The board buttons hand the job to
the running app, which holds the board's port, and the guide shows its progress.
`agent-deck doctor` prints the same checks in a terminal.

The cmux socket password: any program that knows it can do what the `cmux` CLI can,
including typing into terminals and answering agent requests. The deck itself only ever sends
allow-once, deny, plan-with-manual-edits, listed answers and "open tab". cmux's own CLI and
your agents' hooks keep working in password mode. To undo: set Socket control mode back to
**cmux processes only** in cmux and press **Forget password** in the guide.

## The menu

| Section | What's in it |
|---|---|
| Summary | "1 needs you, 2 working", or the problem (cmux refused the password) |
| One row per agent tab | a status dot, its state and how long ("WORKING 12m", "YOUR TURN 30s ago"); click it to open the tab (greyed out on cmux-tui, which can't switch an attached window) |
| **Show virtual deck** | the deck in a window, with its shortcut |
| Only when needed | **Install agent-deck on the board** for a board without the deck; **Update agent-deck on the board** when the board runs older code; **Update Agent Deck to x.y.z** when a newer app release exists |
| **Board** | connection, the code version on the board, Install / Update / Reinstall agent-deck on the board, Flash firmware (new board) |
| **Mode** | which multiplexer: Automatic (shows what it picked), herdr app, herdr (terminal), cmux-tui; cmux app on macOS. With any but the cmux app chosen: **Session**, the live sessions. Choosing one restarts the app |
| **Settings** | Setup guide, Board settings, Bridge settings, Virtual deck keys, Start at login, Check for updates, Open log, the app's version |
| Quit Agent Deck | |

**Omarchy with the Shibumi bar:** Shibumi keeps its own list of pinned tray icons, separate
from Omarchy's bar. The first time, Agent Deck is in Shibumi's "Tray Apps" drawer; pin it
there to keep it on the bar.

<p align="center"><img src="../docs/demo/menubar-icons.png" width="600" alt="The menu bar
icon on dark and light menu bars: the deck's face, its screen amber when an agent needs you,
red failed, green finished, blue working, plain when all is quiet; a dimmed, hollow deck with
a slash means no board"></p>

The icon is the deck's face: screen, four buttons and the LED. Its screen fills with the most
urgent colour (amber needs you, red failed, green finished, blue working). Without a board the
deck is drawn dimmed and hollow; the colour still shows your agents. Every session row in the
menu starts with a dot in the same colours.

**Show virtual deck** (or ⌃⌥⌘D) opens the deck in a small window; **Settings > Virtual deck
keys...** changes its shortcut and button keys ([Using the deck](../docs/using.md#the-virtual-deck)).

**Install / Update / Reinstall agent-deck on the board** does what `make deploy` does: it
pauses the bridge, stops the deck, copies the files shipped with the app plus your board
settings, restarts the board and resumes the bridge (about a minute; the deck shows a still
frame meanwhile). The deck reports its code version, so the top-level update line appears
only when the app ships different code. Your board settings don't count as code: after
changing them, use **Reinstall**.

**Flash firmware (new board)** downloads the pinned Pimoroni MicroPython, checks its SHA-256,
waits for the `RP2350` drive (hold BOOTSEL while plugging the board in), copies it and then
installs the deck.

**Board settings** and **Bridge settings** open a settings window (`agent-deck settings
board|bridge` from a terminal): every option of `device/config.py` / `host/settings.py`, grouped
by section, with the file's comments as help. Saving changes only the lines of the options you
changed in `~/.config/agent-deck/config.py` / `settings.py`, keeps your comments, and comments
a line out when you set it back to the default. A file that doesn't load is refused, and an
option your file sets with code is shown but not changed. **Save and install on board** asks
the app to install the deck; **Save and restart** asks it to restart. **Open file** opens the
file in your text editor, created with every option commented out. Without Tk (macOS) or
GTK 3 (Linux) the menu items open the file directly ([Configuration](../docs/configuration.md)).

## Updating the app

The app looks for a newer release of
[3sztof/agent-deck-pico](https://github.com/3sztof/agent-deck-pico/releases) once a day (the
first time a minute after start; **Settings > Check for updates** asks right away). Only the
GitHub API is contacted, and nothing installs until you choose **Update Agent Deck to
x.y.z**: that opens Terminal, runs `uv tool install --force` for that release tag and
restarts the app. Your settings, the Claude hook and the OpenCode plugin stay; the app
refreshes the installed hook and plugin to the new version when it starts. The check needs no
GitHub login.

Releases come from the release workflow (`.github/workflows/release.yml`): a tag
`v<version>` that matches the app's version publishes a GitHub release with the wheel, the
sdist and their SHA-256 sums. The update installs from the tag itself; the files are there
for a manual install (`uv tool install --force agent_deck_tray-<version>-py3-none-any.whl`).
How to cut one: [docs/development.md](../docs/development.md#ci-and-releases).

## Commands

```sh
agent-deck status        # running?, board, board version, cmux state, mode, settings files, log
agent-deck doctor        # the setup guide's checks as text
agent-deck mode          # the multiplexer in use
agent-deck mode herdr-app --session work   # set it: auto | herdr-app | herdr | cmux-tui | cmux-app
agent-deck connect claude|opencode|cmux   # what the guide's Connect / Install hooks buttons do
agent-deck disconnect claude|opencode
agent-deck flash         # MicroPython on a new board (BOOTSEL), then the app installs the deck
agent-deck board         # ask the running app to install the deck on the board
agent-deck start         # start in the background (does nothing if it runs)
agent-deck stop
agent-deck guide         # the setup guide
agent-deck install       # app entry + start at login, then start
agent-deck uninstall     # remove those, the Claude hook and the OpenCode plugin it added
```

Log: `~/Library/Application Support/agent-deck/agent-deck.log` on macOS,
`~/.local/state/agent-deck/agent-deck.log` on Linux (also **Open log** in the menu). To remove the app completely: `agent-deck uninstall`, then `uv tool uninstall
agent-deck-tray`. Your settings in `~/.config/agent-deck/` and the Keychain password stay
(the guide's **Forget password** removes the password).

## Development

```sh
cd tray && uv run --group dev pytest -q     # or `make test-tray` from the repo root
uv run agent-deck tray                      # run in the foreground from the checkout
```

`status.py`, `setup_checks.py`, `board.py`, `firmware.py`, `integrations.py`, `autostart.py` and
`instance.py` have no UI imports and are tested on their own, and so is `menu.py` (the menu as
data). `tray.py` builds the menu; `linux_tray.py` shows it on Linux (its own tray item) and
pystray on macOS. The setup guide (`guide.py`: Tk on macOS, `guide_gtk.py` on Linux) is a
separate process, because on macOS Tk and the menu bar icon both need the main thread. Both
only display what the tested modules return. `hatch_build.py` bundles
`../host`, `../device`, `../lib` and `../opencode` into the wheel without tests, and into the
sdist as `host/`, `device/`, `lib/` and `opencode/`, so a wheel built from the sdist has the
same files.
