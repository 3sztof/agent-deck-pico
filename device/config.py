# agent-deck device settings. Deployed to the board as /config.py by
# `make deploy`. No secrets: committed. Every option is optional; the
# value shown is the default. Full guide: docs/configuration.md.

# ---- look ---------------------------------------------------------------------------------
# matrix_hacker    : hooded hacker at a laptop, green Matrix rain with colour glyphs
# amber_terminal   : amber phosphor terminal robot, scanlines, C64-style boot
# synthwave_daemon : horned daemon, neon sun and grid (cyan/magenta)
# glitch_ghost     : invader ghost with RGB split, static, torn scanlines
# pocket_mono      : handheld console greens, a pixel cat, drifting clouds
# deep_ocean       : navy and teal water, an octopus, rising bubbles
# paper_desk       : light theme: ruled paper, ink-blue text, a sprout in a pot
# The first names (hoodie, crt, daemon, glitch) still work.
THEME = "matrix_hacker"

# Animate the background (rain, grid, glitches) and the pet. False = redraw only on changes
# (countdowns still tick once a second).
ANIMATE = True
# Background frames per second. Only cells the UI doesn't cover are redrawn, so a frame
# costs ~1-3 ms plus the 19.5 ms push: ~45-50 fps is the real ceiling (measured).
FPS = 60
PET_FPS = 4  # pet animation (walk, blink, decor); the pixel-art look is meant to be choppy

# Boot screen with the theme's loading log, shown for at least this long (ms) or until the
# host answers. BOOT_SCREEN = False goes straight to the "waiting for host" screen.
BOOT_SCREEN = True
BOOT_MIN_MS = 1500

# Text you read (replies, prompts, requests, answers) in the 8x16 font (~30 characters per
# line). False = 6x12 (~38 per line): more fits on a screen, harder to read from a distance.
# Labels, chips and hints are always 6x12.
BIG_TEXT = True

# ---- content ------------------------------------------------------------------------------
# Show what led to a decision (the agent's last message) and, per workspace, your last
# prompt and the agent's last reply. Needs the bridge's CONTEXT too (host/settings.py).
SHOW_CONTEXT = True

# List idle workspaces (no agent running, nothing to answer). False = only busy ones.
SHOW_IDLE_WORKSPACES = True

# The theme's pet gets its own screen after the tabs: X feeds it, Y plays with it, and every
# finished agent turn is a treat. It lives in RAM: a restart starts a fresh pet.
PET_SCREEN = True
# Show the pet on the overview below the tab rows when there's room, in the mood of the
# most urgent state (waving for a request, happy for your turn, typing while agents work).
PET_ON_OVERVIEW = True

# ---- behaviour ----------------------------------------------------------------------------
# When a new decision arrives, jump to that workspace's screen.
JUMP_TO_DECISION = True

# A decision that just came on screen ignores the action buttons for this many ms, so a
# press meant for the previous screen can't answer it by accident.
ARM_MS = 700

# Seconds without a message from the host before the deck shows "host lost". The bridge
# sends one every 3 s.
HOST_TIMEOUT_S = 15

# Allow / approve need the right action button (Y) HELD this long (a bar under the
# button fills). Deny stays a tap.
# 0 = a tap allows too. Question answers are always a tap.
HOLD_MS = 600

# The big ALLOWED / DENIED / SENT card stays up this long after an answer.
POPUP_MS = 1500

# An agent finished its turn and waits for you ("YOUR TURN"): show a DONE card for
# DONE_CARD_MS, jump to that tab, and glow the LED green until you press any button.
# A decision on screen always wins: no card or jump over it. omp sends no "stopped" event;
# the bridge calls it done after host/settings.py STALE_WORKING_S of silence.
DONE_CARD = True
DONE_CARD_MS = 2500
DONE_JUMP = True
DONE_LED = True
# A finish only jumps from the overview, or when no button was pressed for this long, so it
# doesn't pull you off a screen you are reading.
DONE_JUMP_IDLE_S = 30

# ---- hardware -----------------------------------------------------------------------------
BACKLIGHT = 1.0  # 0.0 - 1.0
# Dim the screen after this many seconds without a press or anything needing you (0 = never,
# the default: full brightness all the time). Never dims while a request or an agent waiting
# in its terminal is on the deck; a press, a new request, a finish or a new wait wakes it.
DIM_AFTER_S = 0
DIM_LEVEL = 0.25

# RGB LED, most urgent colour wins:
#   amber       a request is waiting, or an agent waits in its terminal (blinks < 20 s left)
#   red         a run failed and you haven't looked yet
#   green       an agent finished and you haven't looked yet (DONE_LED), breathing slowly
#   dim blue    agents are working, nothing needs you (LED_WORKING)
#   red, slow blink  the bridge is gone (LED_HOST_LOST; only after it was connected once)
#   off         all quiet
# LED_BRIGHTNESS 0-255 (it's bright).
LED = True
LED_BRIGHTNESS = 40
LED_WORKING = True
LED_HOST_LOST = True
# An unseen finish breathes (dims and brightens) with this period, ms. 0 = steady green.
DONE_BREATHE_MS = 3000

# Shared with lib/hardware.py:
# Physical mounting; see hardware.ORIENTATIONS. "portrait" (verified): X/Y on top, A/B below.
MOUNT = "portrait"
# Which pair navigates: "top" (X/Y in portrait) or "bottom". Left = previous screen (hold:
# the overview), right = next (hold: keep going). The other pair answers requests, opens the
# tab in cmux and scrolls.
NAV_BUTTONS = "bottom"
# 16 = RGB565 (150 KB framebuffer; fine here: no Wi-Fi/TLS), 8 = RGB332 (75 KB, banding).
COLOR_DEPTH = 16
# Display SPI at 75 MHz (19.5 ms per frame) instead of 24 MHz. False if the picture glitches.
FAST_SPI = True
# Pet used by the shared boot splash (lib/boot.py) before the deck starts.
PET_SKIN = "robot"  # robot | cat | dragon | sprout | ghost | ember

# ---- debugging ----------------------------------------------------------------------------
# Every this many seconds print "mem <free> largest <bytes>" (free heap and the largest block
# that can still be allocated); a VERBOSE bridge logs it. 0 = off. Each sample stalls the
# loop briefly (a garbage collection per probe), so leave it off in daily use.
MEM_LOG_S = 0
