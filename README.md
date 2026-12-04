<h1 align="center">Agent Deck</h1>

<p align="center">
  <b>Know what every coding agent is doing, without switching windows.</b><br>
  A menu bar app for the agents you run in <a href="https://herdr.dev">herdr</a> or
  <a href="https://cmux.com">cmux</a>, on macOS and Linux. It lights up when an agent needs
  you or has finished, and lets you allow, deny or answer it from a little deck: on your
  screen, or a real one on your desk.
</p>

<hr>

<p align="center">
  <sub>Free and open source. If it saves you some window switching, you can support it:</sub><br><br>
  <a href="https://github.com/sponsors/3sztof"><img src="https://img.shields.io/badge/GitHub%20Sponsors-%E2%9D%A4-db61a2?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor on GitHub"></a>
  &nbsp;
  <a href="https://buymeacoffee.com/3sztof"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-%E2%98%95-ffdd00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy me a coffee"></a>
</p>

<hr>

<p align="center">
  <img src="docs/demo/agent-deck.gif" width="286" alt="Agent Deck: the overview with the
  synthwave grid moving, a working tab, an agent's reply, allowing a request by holding Y, a
  question, a finished agent with the LED breathing green, feeding the pet, then a tour of
  six more themes">
</p>

<p align="center"><sub>The physical deck, recorded from its framebuffer on made-up data.</sub></p>

## Q&A

**What is it?** A productivity tool for people who run several coding agents at once (Claude
Code, OpenCode, Codex, Pi and others) in herdr or cmux. It watches them all and tells you,
at a glance, which one is working, which one finished, and which one is waiting for you.

**Do I need hardware?** No. The app alone gives you a status icon in the menu bar and a list
of your sessions, and **Show virtual deck** opens the deck in a small window on your screen.
The physical deck is an optional extra.

**What's the physical deck?** A [Raspberry Pi Pico 2 W](https://www.raspberrypi.com/products/raspberry-pi-pico-2/)
with a [Pimoroni Pico Display Pack 2.0](https://shop.pimoroni.com/products/pico-display-pack-2-0)
on top: two parts that plug together, no soldering. It sits on your desk on a USB cable, with
a screen, four buttons and an RGB LED. A 3D-printed case is optional.

**Can it approve things for my agents?** Only what you choose, one request at a time: allow
once (hold a button), deny, approve a plan with manual edits, or pick a listed answer. Never
"always", "all tools" or bypass modes. Nothing is answered while your computer is locked.

**What does it cost?** Nothing; it's MIT-licensed. The deck's two parts cost about as much as
a takeaway lunch.

## Quickstart

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and your agents running
in [herdr](https://herdr.dev) or [cmux](https://cmux.com).

```sh
uv tool install git+https://github.com/3sztof/agent-deck-pico#subdirectory=tray
~/.local/bin/agent-deck install
```

That's it: Agent Deck starts now and at login, and its setup guide opens. Follow it to
connect your agents (one button each). Then:

- **Watch** the icon in the menu bar: its screen turns amber when an agent needs you, green
  when one finished, blue while they work. Click it for every session, each with a status
  dot; click a session to jump to it.
- **Answer** from the virtual deck: **Show virtual deck** in the menu, or **⌃⌥⌘D** anywhere
  (change the keys in **Settings > Virtual deck keys...**).
- **Add a physical deck** whenever you like: plug the Pico in and press **Flash firmware** in
  the setup guide (hold the board's BOOTSEL button while plugging it in). The app installs
  everything; the deck shows the same sessions.

<sub>Linux: also install `libayatana-appindicator` (Arch: `sudo pacman -S
libayatana-appindicator`), and for a physical deck give yourself the serial port once:
`sudo usermod -aG uucp $USER` (Debian and Ubuntu: `dialout`), then log out and in.</sub>

## Three ways to use it

<table>
  <tr>
    <td align="center"><img src="docs/demo/menubar-icons.png" height="150" alt="The menu bar icon in each state, on dark and light menu bars"><br><b>Menu bar</b><br><sub>The icon's screen shows the most urgent state; the menu lists every session with a status dot.</sub></td>
    <td align="center"><img src="docs/demo/virtual-deck.png" height="150" alt="The virtual deck window: a dark deck with a permission request on screen, keycaps Q W A S under its buttons"><br><b>Virtual deck</b><br><sub>The deck in a small window. Keys <kbd>Q</kbd> <kbd>W</kbd> / <kbd>A</kbd> <kbd>S</kbd> press its X Y / A B buttons.</sub></td>
    <td align="center"><img src="case/img/assembly.png" height="150" alt="The physical deck in its 3D-printed case on the desk stand"><br><b>Physical deck</b><br><sub>A Pico 2 W and a Pimoroni Display Pack on your desk, with an LED you notice from across the room.</sub></td>
  </tr>
</table>

All three show the same sessions at the same time; the first answer wins.

## Everyday use

<table>
  <tr>
    <td align="center"><img src="docs/demo/overview.png" width="200" alt="Overview"><br><sub>Overview: every session, most urgent first</sub></td>
    <td align="center"><img src="docs/demo/request.png" width="200" alt="A permission request"><br><sub>A request: hold Y to allow, tap X to deny</sub></td>
    <td align="center"><img src="docs/demo/done-card.png" width="200" alt="DONE card"><br><sub>Finished: your turn</sub></td>
  </tr>
</table>

| Colour | Means |
|---|---|
| Amber | a request or a question waits for you (the LED blinks under 20 s left) |
| Red | a run failed |
| Green | an agent finished and waits for your next prompt |
| Blue | agents are working, nothing needs you |

**Buttons.** On the deck (and the virtual deck): **A / B** step through the screens (hold A
for the overview), **X / Y** answer, open the session on your computer, or scroll. Details:
[Using the deck](docs/using.md).

**Themes.** Seven looks, each with its own pet that you feed with X and play with with Y;
every finished agent turn is a treat. Pick one in **Settings > Board settings > Theme**:

<table>
  <tr>
    <td align="center"><img src="docs/demo/themes/matrix_hacker-overview.png" width="120" alt="Matrix Hacker theme"><br><sub><b>Matrix Hacker</b></sub></td>
    <td align="center"><img src="docs/demo/themes/amber_terminal-overview.png" width="120" alt="Amber Terminal theme"><br><sub><b>Amber Terminal</b></sub></td>
    <td align="center"><img src="docs/demo/themes/synthwave_daemon-overview.png" width="120" alt="Synthwave Daemon theme"><br><sub><b>Synthwave Daemon</b></sub></td>
    <td align="center"><img src="docs/demo/themes/glitch_ghost-overview.png" width="120" alt="Glitch Ghost theme"><br><sub><b>Glitch Ghost</b></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/themes/pocket_mono-overview.png" width="120" alt="Pocket Mono theme"><br><sub><b>Pocket Mono</b></sub></td>
    <td align="center"><img src="docs/demo/themes/deep_ocean-overview.png" width="120" alt="Deep Ocean theme"><br><sub><b>Deep Ocean</b></sub></td>
    <td align="center"><img src="docs/demo/themes/paper_desk-overview.png" width="120" alt="Paper Desk theme"><br><sub><b>Paper Desk</b></sub></td>
    <td></td>
  </tr>
</table>

**Privacy.** Lock your computer and the deck shows only counts (no names, prompts or
replies) and ignores its buttons.

**Settings and updates.** **Settings > Board settings** and **Bridge settings** open a window
with every option and its explanation ([all options](docs/configuration.md)). The app checks
GitHub once a day and offers **Update Agent Deck** in the menu, and **Update agent-deck on
the board** when the board needs it.

## Works with

| Multiplexer | Platforms | Mode in the app |
|---|---|---|
| [herdr](https://herdr.dev), the desktop app (recommended) | macOS, Linux | `herdr app` |
| [herdr TUI](https://herdr.dev/tui/), the terminal multiplexer | Linux, macOS | `herdr (terminal)` |
| [cmux](https://cmux.com), the app | macOS | `cmux app` |
| [cmux-tui](https://cmux.com/docs/tui), the terminal version | Linux, macOS | `cmux-tui` |

**Mode > Automatic** picks the one you use. Which agents can be answered in each mode: [the
feature matrix](docs/setup.md#what-works-in-each-mode). [T3 Code](https://t3.codes) support is
planned. Windows isn't supported yet.

## Case and desk stand

A printable case and a stand that holds the deck tilted back 50 degrees, with the cable routed
underneath; everything prints without supports. Print-ready STLs
(`agent-deck-case-<version>.zip`) are on the
[latest release](https://github.com/3sztof/agent-deck-pico/releases/latest). Parts, print
settings and assembly: [case/README.md](case/README.md).

## If something's wrong

`agent-deck doctor` runs the setup guide's checks in a terminal; `agent-deck status` shows the
mode, the board and the log (also **Settings > Open log**).

| You see | Do |
|---|---|
| "Board: connected, no deck on it" | **Install agent-deck on the board** in the menu |
| "cmux refused the socket password" | **Settings > Setup guide**, then type the password from cmux again |
| "herdr-app not reachable" (or herdr, cmux-tui) | Start the multiplexer, or pick the right **Mode** or **Session** |
| An agent doesn't show up | Restart it: agents load their hooks when they start |
| A request can't be answered | That agent only reports its status in this mode: answer where it runs ([what works where](docs/setup.md#what-works-in-each-mode)) |
| The deck's LED blinks red slowly | Agent Deck stopped: open it again, or run `agent-deck start` |
| The board hangs | Unplug it and plug it back in ([recovery](docs/kb/workflow.md#recovering-a-hung-board)) |

To remove everything: `agent-deck uninstall`, then `uv tool uninstall agent-deck-tray`.

## Documentation

| Read | For |
|---|---|
| [Using the deck](docs/using.md) | screens, buttons, states, the virtual deck, the lock screen |
| [Setup details](docs/setup.md) | the setup guide, the board, the cmux socket password, what works in each mode |
| [The app](tray/README.md) | the menu, commands, updates |
| [Configuration](docs/configuration.md) | every setting on the board and on the computer |
| [OpenCode plugin](opencode/README.md) | what the plugin records for OpenCode sessions |
| [How it works](docs/how-it-works.md) | the bridge, the multiplexer sockets, what the deck may send |
| [Development](docs/development.md) | working from a checkout: `make deploy`, tests, screenshots, releases |
| [Knowledge base](docs/kb/README.md) | measured findings: herdr, cmux, display speed, memory, recovery |

## Support

If Agent Deck saves you a few context switches a day, you can support its development:
[GitHub Sponsors](https://github.com/sponsors/3sztof) or
[Buy me a coffee](https://buymeacoffee.com/3sztof). Thank you!

## License

MIT, see [`LICENSE`](LICENSE). Third-party parts keep their own licenses: the Spleen pixel
fonts (BSD 2-Clause, notice in `device/glyphs.py`), Roboto (`lib/fonts/OFL.txt`), and the
Pimoroni and MicroPython reference docs in `docs/vendor/` and `examples/vendor/` (MIT, from
their upstream repos).
