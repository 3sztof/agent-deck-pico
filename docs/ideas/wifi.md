# Draft: a Wi-Fi mode for the deck

Status: **deferred** (2026-12-09). Not planned or built; nothing in `device/` or `lib/` turns
the radio on. Step 1 of the spike is measured (`docs/kb/networking.md`); the rest of this page
is ideas. It becomes an OpenSpec change only once the conditions below are met.

## Why it waits

The deck ran out of heap over USB alone: after ~3 days a 3 KB allocation failed in
`link.read_messages` because the heap had fragmented (`docs/kb/memory.md`, 2026-12-08). The
radio would take ~12 KB of that same heap and add allocations per message. Until the USB deck
is shown to hold steady for days, a Wi-Fi failure would be indistinguishable from that one,
and it could make the current features less reliable.

## Resume when

1. A 24-48 h USB soak (`MEM_LOG_S`) shows the largest free block holding steady, recorded in
   `docs/kb/memory.md`.
2. The goal is decided: an untethered deck in another room, or several decks on one bridge.
3. Step 2 (`uv run python tools/wifi_spike.py`, then a 2 h soak with an AP reboot and the Mac
   sleeping) stays within budget: at most ~1 ms more per frame (step 1 measured +1 ms) and no
   new MemoryError.

Then turn this into an OpenSpec change (openspec-propose) and delete this page.

## Why

The deck works only on a USB cable to the computer running the bridge. Wi-Fi would let it
sit on another desk or in another room, run from a battery, and let several decks follow one
bridge.

## Where things stand

- USB CDC, one JSON object per line both ways (`device/link.py`), a fixed 6144-byte receive
  buffer; the bridge budgets snapshots to fit (`host/snapshots.py`).
- The deck's loop is synchronous (`device/main.py` `run()`): network code must be
  non-blocking and polled, like `link.read_messages()` polls stdin.
- Today USB is the trust boundary: only someone at the computer can talk to the deck. Over
  Wi-Fi the deck becomes a remote approval channel.

## Transport options

| Design | For | Against |
|---|---|---|
| **A. Deck connects to the tray app (TCP, JSON lines)** | Same protocol as USB; one long-lived socket | Deck must find the Mac; macOS firewall prompt for a listener; bind to the LAN only |
| B. Bridge connects to the deck (deck listens) | Mac finds `agent-deck.local` via Bonjour, no firewall prompt | Board exposes a port on the LAN; more device code |
| C. WebSocket / HTTP long-poll | Browser friendly | Extra framing on the device for nothing |
| D. UDP | No connection state | 6 KB snapshots fragment; we'd rebuild ordering and acks |
| E. MQTT | Fan-out to many decks | A broker to install; allocation per message |
| F. BLE (the CYW43439 has it) | No Wi-Fi credentials | Small MTU, pairing story of its own |

Leaning: **A**. `link.py` keeps its framing; it polls either stdin or a non-blocking socket.
On the host, `Service.serve()` already works on "something with `.write()`" plus an inbox,
so a socket reader that fills the same inbox is most of the bridge work. USB stays the
default and the fallback (the REPL and `mpremote` must keep working).

## Setup and discovery

- The app writes `/wifi.json` (SSID, password, bridge address, pairing key) over USB during
  a board install. It is never in the repo, never in the staged files, and not part of
  `deck_version` (`host/deviceset.py` skip lists, `.gitignore`). The app keeps its copy in
  the Keychain (as `keychain.py` does for the cmux password).
- Finding the bridge: a UDP beacon from the app every few seconds (MicroPython has an mDNS
  responder at most, no lookup), else an address typed in the settings window.

## Security (the part that decides the design)

- Threat: anyone on the same network (office, café, a hacked IoT gadget) can sniff, inject
  and replay.
- Pairing only over USB: a 32-byte random key from the app.
- Every message signed (HMAC-SHA256 with the key), a session nonce from each side at
  connect, strictly increasing counters: no forged or replayed answers. The existing guards
  (only listed request ids, only safe modes, no automatic retry) stay on top.
- HMAC alone leaves prompts and replies readable on the network. Hiding them needs TLS
  (pinned self-signed cert from the app): measured ~21 KB of buffers per session and 30-40
  KB during the handshake, against ~115 KB free at RGB565. Might fit if done at boot on a
  clean heap; else `COLOR_DEPTH = 8` (frees 75 KB, gradients band).
- Lock sync carries over: a locked computer sends counts only, whatever the transport.
- Unpaired or failed auth: the deck shows "unpaired" and never sends answers.

## RAM, power, behaviour

- Unknown: what the CYW43 driver and lwIP cost on the GC heap, whether frame time changes
  with the radio on, whether this firmware has `hashlib.sha256`, `cryptolib`, `ssl` with
  `cadata`.
- `wlan.connect()` returns at once; poll `status()` per frame. Avoid `getaddrinfo` (blocks):
  use the beacon's IP. Connect non-blocking.
- Reconnect with backoff; the deck shows "host lost" after HOST_TIMEOUT_S as today and says
  hi again on reconnect.
- Battery (LiPo SHIM): guess 100-150 mA with Wi-Fi and backlight; `DIM_AFTER_S` matters
  more. Battery sensing shares GP29 with the radio.

## Other uses

- Several decks on one bridge: the same snapshot to each; the first answer wins.
- Board updates from the app over Wi-Fi: last, risky (a bad push needs USB to recover).
- Not Pico Wi-Fi features at all, so out of scope: a web page mirroring the deck, phone
  notifications. Those belong in the app.

## Measure first (board attached, bridge stopped)

1. Free heap and largest block at boot with the full deck, before and after Wi-Fi on +
   connected + one TCP socket (RGB565).
2. The same with one pinned TLS session open.
3. `tools/deck-device/bench.py` frame times, radio idle and with a snapshot every 3 s.
4. Feature checks: `hashlib.sha256`, `cryptolib`, `ssl` with `cadata`, `.local` name.
5. 2 h soak with AP reboots and Mac sleep, heap via `MEM_LOG_S`.
6. Latency snapshot -> screen and press -> ack, Wi-Fi vs USB.
7. Current draw, Wi-Fi on/off and power-save modes.

Results go into `docs/kb/networking.md` with dates (1, 3 and 4 done 2026-12-04).

## Possible order

1. Spike: device scripts for 1, 3, 4. No user-facing change. **Done** (`7b18dab`).
2. Wi-Fi link: TCP + HMAC + USB pairing, design A, off unless `/wifi.json` exists.
3. Hiding content: pinned TLS if 2 fits, else decide RGB332 vs. something lighter.
4. Several decks, battery, then updates over Wi-Fi.

## Questions for you

- Is a second room / untethered deck the main goal, or several decks?
- Is signing without encryption acceptable for a first version on a home network?
- Is RGB332 acceptable if TLS needs the RAM?
