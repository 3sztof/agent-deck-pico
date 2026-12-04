# Using the deck

<table>
  <tr>
    <td align="center"><img src="demo/overview.png" width="200" alt="Overview"><br><sub>Overview</sub></td>
    <td align="center"><img src="demo/working.png" width="200" alt="A working tab"><br><sub>Working: your prompt, the tool now</sub></td>
    <td align="center"><img src="demo/idle-reply.png" width="200" alt="An idle tab"><br><sub>Idle: the agent's last reply</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="demo/request.png" width="200" alt="A permission request"><br><sub>Request: hold Y to allow</sub></td>
    <td align="center"><img src="demo/question.png" width="200" alt="A question"><br><sub>Question: X next, Y pick</sub></td>
    <td align="center"><img src="demo/done-card.png" width="200" alt="DONE card"><br><sub>Finished: DONE card, LED breathes green</sub></td>
  </tr>
</table>

The deck has an **overview** and one **tab screen** per agent tab. The overview lists the tabs that are doing something, most urgent workspace first, each with its state, agent, model and either the current tool or how long ago it changed ("for 4m" while working, "2m ago" once done). Idle tabs fold into one line at the bottom ("3 idle: ..."); they still get a screen.

## Buttons (portrait, `NAV_BUTTONS = "bottom"`)

<p align="center"><img src="demo/buttons.png" width="720" alt="The deck with
callouts: X deny or next option, or open the tab in cmux; Y hold to allow or approve, tap to
pick an answer, or scroll the reply; A previous screen, hold for the overview; B next screen,
hold to keep going"></p>

| Button | Overview | Tab screen, nothing to answer | Tab screen with a request |
|---|---|---|---|
| **A** | previous screen (wraps to the pet) | previous screen; **hold**: the overview | previous screen; **hold**: the overview |
| **B** | next screen (hold: keep going) | next screen (wraps to the overview) | next screen |
| **X** | open the highlighted session on your computer | open this tab on your computer | deny / deny plan / move to the next answer |
| **Y** | highlight the next session (wraps) | scroll the agent's last reply (wraps to the top) | **hold** 0.6 s: allow once / approve plan; tap: pick or tick an answer |

On the **pet screen** (after the last tab; `PET_SCREEN`) X feeds the pet and Y plays with it.
Food and fun drop slowly (food by 1 every 2 minutes, fun every 1.5 minutes); every agent turn
that finishes is a treat (+10 food, +5 fun). A hungry pet waves its eyes amber and won't play
until fed; a bored one falls asleep. The pet lives in the board's RAM, so a restart starts a
fresh one. On the overview it sits below the rows when there's room (`PET_ON_OVERVIEW`).

"Needs you most" means, in order: a request or an agent waiting in its terminal, an unseen failure, an unseen finish, a failure, a working tab, a finish. The hints on screen follow the buttons: `A prev` and `next B` by the bottom pair, the action chips by the top pair. `NAV_BUTTONS = "top"` swaps the pairs.

On the overview a highlight starts on the session that needs you most; Y moves it down the rows and X opens that session.

**Open** (X) brings the session to the front on your computer: in cmux it selects the workspace, focuses the tab, flashes it and raises cmux; in the herdr app it focuses the agent and raises Herdr. The deck shows OPENED and goes back to the overview, or NOT OPENED with the reason. Use it for agents the deck can't answer (Codex, pi, "answer in the terminal") and to read a finished turn in full. The bridge only opens sessions from its last snapshot; cmux-tui can't open one, so the deck hides the button there.

## States

| Chip | Meaning | LED |
|---|---|---|
| NEEDS YOU | a request on the deck, or the agent waits for you in its terminal | amber (blinks under 20 s left) |
| FAILED | the run failed (OpenCode, needs the optional reporter) | red until you look |
| YOUR TURN | the agent finished a task and waits for your next prompt | green, breathing slowly, until you look |
| WORKING | the agent is running | dim blue |
| NO STATUS | the OpenCode reporter for a busy session stopped; the real state is unknown | - |
| IDLE | nothing running | off |

The LED shows the most urgent colour across all tabs. With the bridge gone (after it had connected once) it blinks red slowly. "Until you look" means any button press, or looking at the tab in cmux (reading or dismissing its notification, or being in the tab when it finishes).

When an agent finishes, its tab shows YOUR TURN and a DONE card pops up (FAILED for a failed run). The deck jumps to that tab only if you're on the overview or haven't pressed a button for `DONE_JUMP_IDLE_S` (30 s), so it doesn't pull you off a screen you're reading. A request on screen is never covered by the card or the jump.

## The virtual deck

**Show virtual deck** in the app's menu (or **⌃⌥⌘D** anywhere) opens the deck in a small
window: the same screens, theme, pet and board settings as the board, drawn by the deck's own
code. The keycap under each button says which key presses it: **Q W** are **X Y** on top,
**A S** are **A B** below (hold a key to hold the button); the buttons are clickable too.
Escape closes it. ⌃⌥⌘D brings it to the front with focus, and sends it away again when it
already has focus, so it doesn't need to stay on top of your work.

It gets the same sessions and answers the same way as a USB deck: hold Y to allow, nothing
while your computer is locked, and while it's open, requests wait for an answer there as they
do for the board. With a board plugged in too, both show the same requests; the first answer
wins. The app remembers whether it was open.

**Settings > Virtual deck keys...** changes them: the shortcut (`VIRTUAL_SHORTCUT`, e.g.
`ctrl+shift+k`, empty for none), the four button keys (`VIRTUAL_KEYS`, for X Y A B, e.g.
`ijkl`), whether it stays on top (`VIRTUAL_ON_TOP`) and its size (`VIRTUAL_SCALE`, 2 = twice
as big). **Save and restart** applies them in a few seconds; the keycaps under the buttons
follow. On Linux, bind a desktop shortcut to `agent-deck virtual` instead.

## When you lock your computer

While your computer's screen is locked the deck shows a lock screen: the pet asleep and only
counts (requests waiting, your turn, failed, working). The bridge sends it no names, prompts,
replies or commands. The screen dims, the LED keeps showing the most urgent state, and every
button does nothing: unlock the computer to answer. The bridge also refuses an answer that
reaches it after the lock. Requests keep waiting as usual and go back to the agent's terminal
when it gives up on them. Unlocking brings the deck back to the screen it was on.

This works on macOS and on Linux desktops that report their lock screen to logind (GNOME,
KDE Plasma and most others; check with `loginctl show-session $XDG_SESSION_ID -p LockedHint`
while locked). Elsewhere the deck keeps showing everything, as before. Turn it off with
`LOCK_SYNC = False` in the bridge settings.

The screen stays at full brightness. To dim it after a while without a press, set `DIM_AFTER_S` (for example `300`, 5 min) in your board settings ([Configuration](configuration.md)); it never dims while a request or a waiting agent is on the deck, and a new request, a finish or a new wait wakes it.

## How the bridge decides

omp sends no "finished" event, so the bridge counts an omp tab as done after `STALE_WORKING_S` (20 s) without a fresh "working" report. OpenCode reports "working" once per turn and stays WORKING until it reports idle. A subagent still running after the main turn ends isn't visible through cmux alone; load the optional reporter in [`opencode/`](../opencode/README.md) to keep such tabs WORKING (it also provides FAILED and NO STATUS). The reporter is also how OpenCode tabs show your prompt, the running tool and the agent's reply: cmux's OpenCode plugin doesn't send tools or replies to the Feed. Quitting an agent removes its tab from the deck: cmux reports nothing on exit, so the bridge checks whether the agent's process is still running.

## Replies

An answer first shows SENDING. Only cmux's explicit delivery confirmation produces
ALLOWED / DENIED / SENT. A rejection shows FAILED; an ambiguous result or a 10-second
acknowledgement timeout shows UNKNOWN and asks you to check cmux. Unknown replies are not
automatically retried. Delivery confirms cmux accepted the reply, not that the agent acted on it.

USB snapshots are capped at 6,144 bytes. The bridge removes optional context first, then
leaves whole excess decisions in cmux; the deck shows how many requests remain there.
Question replies use option indices, not the ASCII display labels. Deploy the device and
restart the bridge together when upgrading from the older label-based protocol.

The screenshots and the GIF are in `docs/demo/`; `make demo` re-records them from your board ([Development](development.md)).

Next: [Setup](setup.md) · [Configuration](configuration.md)
