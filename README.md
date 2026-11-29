# agent-deck

A small USB screen on your desk for the coding agents running in [cmux](https://cmux.com) on
your Mac, or in [herdr](https://herdr.dev) or cmux-tui on Linux. It shows what every agent is doing, lights up when one needs you or has finished, and
lets you allow, deny or answer an agent's request with its four buttons, without switching
windows.

<p align="center">
  <img src="docs/demo/agent-deck.gif" width="286" alt="agent-deck: overview, a working tab, an
  agent's reply, allowing a request by holding Y, a question, then a finished agent with the LED
  breathing green">
</p>

<p align="center"><sub>Recorded from the board's framebuffer on made-up data (<code>make demo</code>);
the buttons and the LED are drawn around it from what the deck pressed and commanded.</sub></p>

It shows an overview plus one screen per agent tab (status, which agent, your last prompt, the
agent's last reply). A workspace with several agent tabs gets one screen per tab, headed by the
workspace name and the tab title (`tab 1/2`); the overview groups those tabs under their
workspace.

## What you need

- A [Raspberry Pi Pico 2 W](https://www.raspberrypi.com/products/raspberry-pi-pico-2/) with a
  [Pimoroni Pico Display Pack 2.0](https://shop.pimoroni.com/products/pico-display-pack-2-0)
  (320x240 screen, four buttons, RGB LED), and a USB cable. No Wi-Fi is used.
- A Mac with [cmux](https://cmux.com) and your agents running in cmux terminals, or Linux
  with [herdr](https://herdr.dev) (Omarchy's agent multiplexer) or cmux-tui. Linux setup:
  [docs/setup.md](docs/setup.md#linux-with-herdr-or-cmux-tui); what each one supports:
  [docs/setup.md](docs/setup.md#what-works-in-each-mode).
- [uv](https://docs.astral.sh/uv/) for the host tools; Node.js only to run the optional
  OpenCode reporter's tests.

Quick start: `make setup`, flash the firmware, `make deploy`, `make cmux-setup`, then
`make tray-install` for the menu bar app (a tray icon on Linux). Step by step: [docs/setup.md](docs/setup.md).

## At a glance

<table>
  <tr>
    <td align="center"><img src="docs/demo/overview.png" width="200" alt="Overview"><br><sub>Overview</sub></td>
    <td align="center"><img src="docs/demo/request.png" width="200" alt="A permission request"><br><sub>A request: hold Y to allow</sub></td>
    <td align="center"><img src="docs/demo/done-card.png" width="200" alt="DONE card"><br><sub>Finished: the LED breathes green</sub></td>
  </tr>
</table>

| LED | Means |
|---|---|
| Amber | a request or a question waits for you (blinks when under 20 s are left) |
| Red | a run failed |
| Green, breathing | an agent finished and waits for your next prompt |
| Dim blue | agents are working, nothing needs you |
| Red, slow blink | the bridge on the computer is gone |

The deck only ever sends **allow once**, **deny**, **approve a plan with manual edits** and
**one of the listed answers**: never "always", "all tools" or bypass modes.

## Documentation

| Read | For |
|---|---|
| [Using the deck](docs/using.md) | screens, buttons, states, the LED, replies |
| [Setup](docs/setup.md) | firmware, deploy, cmux hooks, socket password, which agents work |
| [Menu bar app](tray/README.md) | install, the setup guide, the menu, updates |
| [OpenCode reporter](opencode/README.md) | what OpenCode tabs need to show subagents, tools and replies |
| [Configuration](docs/configuration.md) | every setting on the board and on the Mac |
| [How it works](docs/how-it-works.md) | the bridge, the cmux socket, what the deck may send |
| [Development](docs/development.md) | tests, screenshots, the demo, the devcontainer, commit scans, file map |
| [Knowledge base](docs/kb/README.md) | measured findings: cmux, display speed, memory, recovering a hung board |

## License

MIT, see [`LICENSE`](LICENSE). Third-party parts keep their own licenses: the Spleen pixel
fonts (BSD 2-Clause, notice in `device/glyphs.py`), Roboto (`lib/fonts/OFL.txt`), and the
Pimoroni and MicroPython reference docs in `docs/vendor/` and `examples/vendor/` (MIT, from
their upstream repos).
