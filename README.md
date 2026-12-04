# Agent Deck

A small USB screen on your desk for the coding agents you run in [herdr](https://herdr.dev),
[cmux](https://cmux.com) or [cmux-tui](https://cmux.com/docs/tui), on macOS or Linux. It shows what every agent is doing,
lights up when one needs you or has finished, and lets you allow, deny or answer an agent's
request with its four buttons, without switching windows.

<p align="center">
  <img src="docs/demo/agent-deck.gif" width="286" alt="Agent Deck: the overview with the
  synthwave grid moving, a working tab, an agent's reply, allowing a request by holding Y, a
  question, a finished agent with the LED breathing green, feeding the pet, then a tour of
  six more themes">
</p>

<p align="center"><sub>Recorded from the board's framebuffer on made-up data (<code>make demo</code>),
background and pet moving as on the board; the buttons and the LED are drawn around it from
what the deck pressed and commanded.</sub></p>

It shows an overview plus one screen per agent tab (status, which agent, your last prompt, the
agent's last reply). A workspace with several agent tabs gets one screen per tab, headed by the
workspace name and the tab title (`tab 1/2`); the overview groups those tabs under their
workspace.

> [!TIP]
> **No hardware needed to try it.** The Agent Deck app works on its own: its menu bar icon
> lights up when an agent needs you or has finished, and its menu lists every session with a
> status dot (click one to open it). **Show virtual deck** in the menu opens the deck itself
> in a small always-on-top window (keys q w / a s are its X Y / A B buttons), so you can try
> its screens, themes and approvals first. The same app is the deck's backend, so when you
> plug a deck in later it just starts showing the same sessions. Building one takes two parts that
> snap together, a Pico 2 W and a Display Pack (below); the case is optional.

## What you need

- Optional, for the deck: a [Raspberry Pi Pico 2 W](https://www.raspberrypi.com/products/raspberry-pi-pico-2/)
  with a [Pimoroni Pico Display Pack 2.0](https://shop.pimoroni.com/products/pico-display-pack-2-0)
  (320x240 screen, four buttons, RGB LED), and a USB data cable. No soldering, no Wi-Fi.
- Your agents running in one of these:

  | Multiplexer | Agent Deck works on | Mode in the app |
  |---|---|---|
  | [herdr](https://herdr.dev), the desktop app (recommended) | macOS, Linux | `herdr app` |
  | [herdr TUI](https://herdr.dev/tui/), the terminal multiplexer | Linux, macOS | `herdr (terminal)` |
  | [cmux](https://cmux.com), the app | macOS | `cmux app` |
  | [cmux-tui](https://cmux.com/docs/tui), the terminal version of cmux | Linux, macOS | `cmux-tui` |

  What each one can do on the deck: [the feature matrix](docs/setup.md#what-works-in-each-mode).
  [T3 Code](https://t3.codes) support is planned (status and questions; approvals stay in
  T3 Code).

  macOS and Linux are the tested platforms. herdr and cmux-tui also run on Windows, but Agent
  Deck doesn't yet: its bridge talks to them over Unix sockets and checks file ownership in
  ways Windows doesn't have. Windows support is not tested and would need work.

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs the app.
- Optional: a 3D printer for the [case and desk stand](#case-and-desk-stand), plus six M3
  heat-set inserts and six M3 screws.
- Linux only: `libayatana-appindicator` (it brings GTK 3 and libdbusmenu, which the tray icon
  and the setup window use). On Arch: `sudo pacman -S libayatana-appindicator`.

## Get started

Everything after the install runs from the Agent Deck app: a menu bar icon on macOS, a tray
icon on Linux.

**1. Install the app.**

```sh
uv tool install git+https://github.com/3sztof/agent-deck-pico#subdirectory=tray
~/.local/bin/agent-deck install
```

`agent-deck install` adds Agent Deck to your apps (Spotlight, or the app launcher on Linux),
starts it at login and starts it now. If your shell can't find `agent-deck` later, run
`uv tool update-shell` and open a new terminal.

On Linux, also give yourself the serial port once, then log out and back in:
`sudo usermod -aG uucp $USER` (Arch; Debian and Ubuntu use the `dialout` group).

**2. Follow the setup guide.** It opens when the app first starts. You can open it again any
time from **Settings > Setup guide**. Each step is checked live and has a button where the app
can fix it:

| Step | herdr app, herdr, cmux-tui | cmux app |
|---|---|---|
| Talk to the multiplexer | nothing to do | set a socket password in cmux and type the same one into the guide |
| Connect your agents | **Connect Claude Code**, **Connect OpenCode** | **Install cmux hooks** |
| Put MicroPython on a new board | **Flash firmware** | **Flash firmware** |
| Put the deck on the board | **Install the deck** | **Install the deck** |

To flash a new board, press **Flash firmware**, then hold the **BOOTSEL** button on the Pico
while you plug it in. The app downloads Pimoroni MicroPython, checks its checksum, copies it
to the board and then installs the deck. All of this takes about two minutes. A board that
already runs MicroPython only needs **Install the deck**.

Restart any agent that was running before you connected it: agents load their hooks when
they start.

**3. Check the mode.** **Mode** in the menu shows which multiplexer the app uses.
**Automatic** picks the herdr app whenever it runs. Otherwise it picks, on Linux, the herdr
terminal multiplexer, then cmux-tui; on macOS the cmux app (or herdr when cmux isn't
installed). To pick by hand, choose **Mode > herdr app**, **herdr (terminal)**, **cmux-tui**
or **cmux app**. The app restarts in that mode. Every mode but the cmux app also gets a
**Session** submenu for named sessions.

From a terminal: `agent-deck mode herdr-app`, `agent-deck mode cmux-tui --session work`,
`agent-deck mode auto`.

## Everyday use

| LED | Means |
|---|---|
| Amber | a request or a question waits for you (blinks when under 20 s are left) |
| Red | a run failed |
| Green, breathing | an agent finished and waits for your next prompt |
| Dim blue | agents are working, nothing needs you |
| Red, slow blink | Agent Deck on the computer stopped |

<table>
  <tr>
    <td align="center"><img src="docs/demo/overview.png" width="200" alt="Overview"><br><sub>Overview</sub></td>
    <td align="center"><img src="docs/demo/request.png" width="200" alt="A permission request"><br><sub>A request: hold Y to allow</sub></td>
    <td align="center"><img src="docs/demo/done-card.png" width="200" alt="DONE card"><br><sub>Finished: the LED breathes green</sub></td>
  </tr>
</table>

The deck only ever sends **allow once**, **deny**, **approve a plan with manual edits** and
**one of the listed answers**: never "always", "all tools" or bypass modes. Buttons and
screens: [Using the deck](docs/using.md). Which agents you can answer in each mode:
[docs/setup.md](docs/setup.md#what-works-in-each-mode).

**Themes.** Seven looks, each with its own pet. Pick one under **Settings > Board settings >
Theme**:

<table>
  <tr>
    <td align="center"><img src="docs/demo/themes/matrix_hacker-overview.png" width="150" alt="Matrix Hacker theme: the overview with the pet"> <img src="docs/demo/themes/matrix_hacker-request.png" width="150" alt="Matrix Hacker theme: a permission request"><br><b>Matrix Hacker</b> <code>matrix_hacker</code><br><sub>hooded hacker, green Matrix rain</sub></td>
    <td align="center"><img src="docs/demo/themes/amber_terminal-overview.png" width="150" alt="Amber Terminal theme: the overview with the pet"> <img src="docs/demo/themes/amber_terminal-request.png" width="150" alt="Amber Terminal theme: a permission request"><br><b>Amber Terminal</b> <code>amber_terminal</code><br><sub>amber phosphor robot, scanlines</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/themes/synthwave_daemon-overview.png" width="150" alt="Synthwave Daemon theme: the overview with the pet"> <img src="docs/demo/themes/synthwave_daemon-request.png" width="150" alt="Synthwave Daemon theme: a permission request"><br><b>Synthwave Daemon</b> <code>synthwave_daemon</code><br><sub>horned daemon, neon sun and grid</sub></td>
    <td align="center"><img src="docs/demo/themes/glitch_ghost-overview.png" width="150" alt="Glitch Ghost theme: the overview with the pet"> <img src="docs/demo/themes/glitch_ghost-request.png" width="150" alt="Glitch Ghost theme: a permission request"><br><b>Glitch Ghost</b> <code>glitch_ghost</code><br><sub>invader ghost, RGB split, static</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/themes/pocket_mono-overview.png" width="150" alt="Pocket Mono theme: the overview with the pet"> <img src="docs/demo/themes/pocket_mono-request.png" width="150" alt="Pocket Mono theme: a permission request"><br><b>Pocket Mono</b> <code>pocket_mono</code><br><sub>handheld greens, pixel cat, clouds</sub></td>
    <td align="center"><img src="docs/demo/themes/deep_ocean-overview.png" width="150" alt="Deep Ocean theme: the overview with the pet"> <img src="docs/demo/themes/deep_ocean-request.png" width="150" alt="Deep Ocean theme: a permission request"><br><b>Deep Ocean</b> <code>deep_ocean</code><br><sub>navy water, octopus, bubbles</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/themes/paper_desk-overview.png" width="150" alt="Paper Desk theme: the overview with the pet"> <img src="docs/demo/themes/paper_desk-request.png" width="150" alt="Paper Desk theme: a permission request"><br><b>Paper Desk</b> <code>paper_desk</code><br><sub>light: ruled paper, sprout in a pot</sub></td>
  </tr>
</table>

**The pet.** The theme's pet has its own screen after your tabs: **X** feeds it, **Y** plays
with it, and every finished agent turn is a treat. Leave it hungry or bored and it says so. On
the overview it sits below the tab rows when there's room, in the mood of the most urgent
state: waving for a request, happy for your turn, typing while agents work.

**Settings.** **Settings > Board settings** and **Bridge settings** open a window with every
option, its explanation and its current value. **Save and install on board** applies board
settings (about a minute); **Save and restart** applies bridge settings (a few seconds). The
window writes your own files, `~/.config/agent-deck/config.py` and `settings.py`, which app
updates keep; **Open file** opens them in your editor. Every option:
[Configuration](docs/configuration.md).

**Updates.** The app checks GitHub once a day and shows **Update Agent Deck to x.y.z** in the
menu when there is a new release. When the board runs older code than the app ships, the menu
shows **Update agent-deck on the board**.

## Case and desk stand

<p align="center">
  <img src="case/img/assembly.png" width="420" alt="The deck in its 3D-printed case, on the
  desk stand that tilts it back 50 degrees">
</p>

A printable case for the board and a desk stand that holds it tilted back 50 degrees, with the
USB cable routed under the stand. Everything prints without supports. Download the
print-ready STLs (`agent-deck-case-<version>.zip`) from the
[latest release](https://github.com/3sztof/agent-deck-pico/releases/latest), or render them
yourself with `make case`. Parts, print settings, orientation, hardware and assembly:
[case/README.md](case/README.md).

## If something's wrong

`agent-deck doctor` runs the setup guide's checks in a terminal. `agent-deck status` shows the
mode, the board and where the log is (also **Settings > Open log**).

| You see | Do |
|---|---|
| "No board connected" | Plug the board in, using a data cable. A new board needs **Flash firmware** first |
| "Board: connected, no deck on it" | **Install agent-deck on the board** in the menu |
| "cmux refused the socket password" | **Settings > Setup guide**, then type the password from cmux again |
| "herdr-app not reachable", "herdr not reachable" or "cmux-tui not reachable" | Start the multiplexer, or pick the right **Mode** or **Session** |
| An agent doesn't show up | Restart it: agents load hooks at startup |
| A request shows on the deck but can't be answered | That agent only reports its status in this mode: answer in the terminal ([what works where](docs/setup.md#what-works-in-each-mode)) |
| The LED blinks red slowly | Agent Deck stopped: open it again, or run `agent-deck start` |
| The board hangs | Unplug it and plug it back in ([recovery](docs/kb/workflow.md#recovering-a-hung-board)) |

To remove everything: `agent-deck uninstall`, then `uv tool uninstall agent-deck-tray`.

## Documentation

| Read | For |
|---|---|
| [Using the deck](docs/using.md) | screens, buttons, states, the LED, replies |
| [Setup details](docs/setup.md) | what the setup guide does, the cmux socket password, which agents work in each mode |
| [The app](tray/README.md) | the menu, the setup guide, commands, updates |
| [Configuration](docs/configuration.md) | every setting on the board and on the computer |
| [OpenCode plugin](opencode/README.md) | what the plugin records for OpenCode tabs |
| [How it works](docs/how-it-works.md) | the bridge, the multiplexer sockets, what the deck may send |
| [Development](docs/development.md) | working from a checkout: `make deploy`, `make deck`, tests, screenshots, releases |
| [Case and stand](case/README.md) | the 3D-printed case: parts, print settings, assembly, changing the design |
| [Knowledge base](docs/kb/README.md) | measured findings: herdr app, herdr, cmux, display speed, memory, recovering a hung board |

## License

MIT, see [`LICENSE`](LICENSE). Third-party parts keep their own licenses: the Spleen pixel
fonts (BSD 2-Clause, notice in `device/glyphs.py`), Roboto (`lib/fonts/OFL.txt`), and the
Pimoroni and MicroPython reference docs in `docs/vendor/` and `examples/vendor/` (MIT, from
their upstream repos).
