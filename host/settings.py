# agent-deck host bridge settings (host/bridge.py, `make deck`, the menu bar app).
# These are the defaults; don't edit them for your own setup: put your values in
# ~/.config/agent-deck/settings.py (the end of this file loads it). Command-line flags
# override both: `bridge.py --help`. No secrets here; committed.

# ---- connection ---------------------------------------------------------------------------
# Which multiplexer: "herdr-app" (the Herdr desktop app, herdr-core), "herdr" (the herdr
# terminal multiplexer), "cmux-app" (the macOS cmux app) or "cmux-tui". None = the one the
# bridge runs in ($HC_TERMINAL_SOCKET, $CMUX_TUI_SOCKET, $HERDR_ENV), else the herdr app when
# its core runs, else on Linux herdr, then cmux-tui, else the cmux app.
BACKEND = None

# cmux socket. None = cmux-app: $CMUX_SOCKET_PATH, else ~/.local/state/cmux/cmux.sock;
# herdr app, herdr, cmux-tui: the socket of SESSION.
SOCKET = None

# Session to show: herdr app ($HC_SESSION), herdr (`herdr --session NAME`) or cmux-tui
# (`cmux --session NAME`). None = the one the bridge runs in, else $HC_SESSION /
# $HERDR_SESSION / $CMUX_TUI_SESSION, else the default session ("default", cmux-tui "main").
SESSION = None

# Serial port of the board. None = first USB device with the Raspberry Pi vendor id (2e8a).
# Also settable with `make deck PORT=/dev/cu.usbmodem101`.
PORT = None

# ---- content ------------------------------------------------------------------------------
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

# While the computer's screen is locked, send the deck only counts (requests waiting,
# working, finished, failed): no names, prompts or replies. The deck shows a lock screen and
# ignores its buttons, and the bridge refuses answers. macOS, and Linux desktops that report
# their lock to logind (GNOME, KDE). False = the deck keeps showing everything.
LOCK_SYNC = True

# ---- virtual deck -------------------------------------------------------------------------
# The deck in a window (menu: Show virtual deck). Keys that press its buttons while it has
# focus, one letter each, in the deck's layout: X Y on top, A B below.
VIRTUAL_KEYS = "qwas"

# A shortcut, anywhere on the computer, that shows the virtual deck and gives it focus (and
# hides it when it already has focus). Modifiers ctrl, alt (option), shift, cmd joined with
# "+", then a letter or digit. "" = none. macOS's own shortcuts (alt+cmd+d hides the Dock)
# are refused. macOS; on Linux bind your desktop's own shortcut to `agent-deck virtual`.
VIRTUAL_SHORTCUT = "ctrl+alt+cmd+d"

# Keep the window above other windows. False (the default): it comes up with the shortcut and
# goes behind other windows like any app.
VIRTUAL_ON_TOP = False

# Size: 1 = the deck's screen at its own 240 x 320, 2 = twice that.
VIRTUAL_SCALE = 1

# ---- limits -------------------------------------------------------------------------------
# At most this many screens: one per agent tab, plus workspaces without one (the deck has a
# ~6 KB line buffer; context is trimmed and excess decisions stay in cmux).
MAX_SCREENS = 8

# Decisions shown per tab (the deck answers the first unanswered one).
MAX_DECISIONS = 3

# Seconds between snapshots when nothing changes. The deck shows "host lost" after its
# HOST_TIMEOUT_S (15) without one, so keep this well below that.
RESEND_S = 3.0

# ---- debugging ----------------------------------------------------------------------------
# Log every snapshot and the deck's own output to stderr.
VERBOSE = False

# ---- end of settings ----
# Your own values go in ~/.config/agent-deck/settings.py (same names; the menu bar app's
# Settings > Bridge settings writes it). They win over everything above.
import userconfig  # noqa: E402

userconfig.apply(globals())
