# agent-deck host bridge settings (host/bridge.py, `make deck`, the menu bar app).
# These are the defaults; don't edit them for your own setup: put your values in
# ~/.config/agent-deck/settings.py (the end of this file loads it). Command-line flags
# override both: `bridge.py --help`. No secrets here; committed.

# Which multiplexer: "cmux-app" (the macOS app), "cmux-tui" or "herdr" (Linux terminal
# multiplexers; herdr is Omarchy's). None = the one the bridge runs in ($CMUX_TUI_SOCKET,
# $HERDR_ENV), else on Linux herdr when ~/.config/herdr/herdr.sock exists, else cmux-tui when
# $XDG_RUNTIME_DIR/cmux-tui-<uid> exists, else the app.
BACKEND = None

# cmux socket. None = cmux-app: $CMUX_SOCKET_PATH, else ~/.local/state/cmux/cmux.sock;
# cmux-tui, herdr: the socket of SESSION.
SOCKET = None

# cmux-tui or herdr session to show (`cmux --session NAME`, `herdr --session NAME`).
# None = the one the bridge runs in, else $CMUX_TUI_SESSION / $HERDR_SESSION, else cmux-tui's
# "main" / herdr's default session.
SESSION = None

# Serial port of the board. None = first USB device with the Raspberry Pi vendor id (2e8a).
# Also settable with `make deck PORT=/dev/cu.usbmodem101`.
PORT = None

# Send the agent's last message, your last prompt and the current tool to the deck, so a
# decision shows what led to it. False = only titles, status and the decision itself.
CONTEXT = True

# Ignore Feed activity older than this (hours) when showing context. A folder can hold old
# sessions of other agents; without this the deck showed a 3-week-old reply. 0 = no limit.
CONTEXT_MAX_AGE_H = 6

# How many of your latest prompts per workspace to send; the deck shows them while the
# agent works (and its last reply when it's idle).
PROMPTS = 3

# A tab whose agent keeps re-sending "working" (omp: prompt_start + working every 1-5 s) and
# then goes quiet this long counts as finished ("your turn"); omp never sends done/idle.
# Agents that report "working" once per turn (OpenCode...) stay working until they say idle.
STALE_WORKING_S = 20

# Show the model (e.g. "opus-5.5") next to the agent. cmux doesn't report it; the bridge
# reads it from the agent's own session log (omp, pi, Claude Code: host/models.py). If an
# agent changes its log format the model just disappears from the deck.
SHOW_MODEL = True

# Workspaces to leave off the deck: exact titles or substrings (case-insensitive).
HIDE_WORKSPACES = []

# At most this many screens: one per agent tab, plus workspaces without one (the deck has a
# ~6 KB line buffer; context is trimmed and excess decisions stay in cmux).
MAX_SCREENS = 8

# Decisions shown per tab (the deck answers the first unanswered one).
MAX_DECISIONS = 3

# Seconds between snapshots when nothing changes. The deck shows "host lost" after its
# HOST_TIMEOUT_S (15) without one, so keep this well below that.
RESEND_S = 3.0

# Log every snapshot and the deck's own output to stderr.
VERBOSE = False

# ---- end of settings ----
# Your own values go in ~/.config/agent-deck/settings.py (same names; the menu bar app's
# Settings > Edit bridge settings creates it). They win over everything above.
import userconfig  # noqa: E402

userconfig.apply(globals())
