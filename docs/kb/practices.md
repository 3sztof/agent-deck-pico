# Working practices (lessons from building this repo with an agent)

How to work on this project, learned the hard way. Hardware facts live in the other files;
this one is about process.

## Measure before optimising (2026-11-22)

- Hop at ~20 fps: the guess was "the scene is too detailed". Profiling every draw call on the
  device (`tools/dev.py run`, `time.ticks_us()` per call, 20-30 repetitions) showed the pet's
  two eyes cost 5.3 ms of its 9.7 ms because `_curve` recomputed trig per call, and the
  PicoVector rasterizer (not anti-aliasing) dominated the backdrop. Fixing those two took the
  frame from ~50 to 36 ms without removing anything visible.
- Measure the real call path, not a reconstruction: `main.render()` including chrome, not just
  `page.render()`. The chrome alone was 2.9 ms.
- Check claims about rendering with a framebuffer check, not by reasoning: the "opaque page"
  change was verified by pre-filling magenta and counting leftover pixels (0). It caught a
  3-row gap the old full clear had been hiding.

## Find the root cause of memory failures with a heap map (2026-11-22)

- "MemoryError with 67 KB free" is fragmentation. `micropython.mem_info(1)` prints the block
  map; decode it on the host (one char per 16-byte block, `.` = free) and look at what sits
  inside the hole you expected to be free. That is how we found that objects allocated during
  a request settled into the released TLS reserve and pinned it (fix: reserve at the top of
  the heap, memory.md rule 7).
- Count the failure precisely before fixing: instrumenting `_restore` showed the reserve was
  lost on the 9th request, not the 1st, which pointed at gradual settling, not a size bug.

## Keep test harnesses in the repo

- Early on every experiment was a throwaway `/tmp/*.py` (50+ of them). They got lost, drifted
  from the code (`ahttp.MAX_BYTES` no longer existed), and each new check started from zero.
  `tools/dev.py` + `tools/device/` replaced them: `make shot`, `make test-fx`, `tools/dev.py
  run`. Extend those.
- Monkey-patch at the lowest layer that keeps the real logic running: the fixture shim
  replaces `ahttp._get`, not `ahttp.get`, so the TLS-reserve bookkeeping still executes.
  Patching `get` would have hidden the pinned-reserve bug.
- Set up the system under test exactly as production does, then patch. Importing the fixture
  shim before the app changed the import order and hid a real bug (TLS reserve never
  allocated on the live board). Assert the precondition too ("reserve at boot"), not only
  what can go wrong later ("reserve lost").

## Look at the screen yourself

- `make shot PAGE=...` gives the exact framebuffer. Use it before asking the user "does it look
  right?", and include the PNG when you do ask. Asking blind once led to taking a default
  answer as confirmation of a crashed screen (workflow.md).
- When the user reports a visual problem you can't see, screenshot the state first and ask
  with the image. The blanket "fix" turned out to need no change at all.

## Scope

- Don't polish what the user is happy with ("the cover is great, don't overengineer it").
  Ask once with a screenshot, then stop.
- Static data (quotes, map geometry) belongs in flash or a precomputed compact form; moving it
  freed more RAM (12.7 KB quotes, ~2 KB/frame map tuples) than any code tweak.

## Keep the knowledge findable

- Every finding goes into `docs/kb/*.md` with the number and the date, in the same commit as
  the change. Then `make kb` so `make kb-search` finds it.
- Update the skill (`.agents/skills/pico-display-micropython/SKILL.md`) when a rule changes, and
  fix numbers that a later change made stale (the skill still said ~28 KB free after the
  hidden-page change made it ~40 KB).
