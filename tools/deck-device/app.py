"""Import agent-deck's main.py without starting its loop: `import app; m = app.main`.

main.py only calls run() under `if __name__ == "__main__"`, so a plain import builds the
display and state. app.page(name) loads a canned snapshot (or the one passed) and selects a
screen, for `make shot PAGE=...`:

    Agents (overview)  Ask (permission)  Question  Multi (2 questions, multi-select)
    Plan  Busy (working, with context)  Done (finished: your turn)  Failed  Idle  Boot  NoHost
    Service  Pet (the pet's screen)  Few (overview with two tabs: room for the pet)
    Locked (the computer is locked: counts only)

Theme override for one shot: --setup "app.page('Agents', theme_name='deep_ocean')".
"""

import json
import time

import main
import theme as themes

SAMPLE = {"t": "s", "w": [
    {"id": "W1", "wid": "WS1", "wn": "PICO", "ti": 0, "tn": 2,
     "n": "PICO: Restructure the monorepo", "s": "ask", "p": "claude - Running",
     "a": "claude", "mo": "opus-5.5", "age": "now", "u": "restructure the repo as a monorepo",
     "m": "", "t": "",
     "d": [{"r": "R1", "k": "p", "a": "claude", "h": "Bash", "left": 96,
            "x": "$ git push origin main\n\nPush the monorepo restructure",
            "c": "All checks pass and the restructure is committed. Pushing so the workshop "
                 "repo has the new layout."}]},
    {"id": "W7", "wid": "WS1", "wn": "PICO", "ti": 1, "tn": 2, "n": "OC | Knowledge base screen",
     "s": "done", "p": "omp - Idle", "a": "omp", "mo": "opus-5.5", "age": "1m ago", "fin": -1,
     "u": "add the tab header to the deck", "t": "",
     "m": "Each agent tab now has its own screen with the workspace name above the tab "
          "title. make shot PAGE=Agents shows the grouped overview.", "d": []},
    {"id": "W2", "n": "music-recs", "s": "ask", "p": "", "a": "claude", "age": "1m ago",
     "u": "", "m": "", "t": "",
     "d": [{"r": "R2", "k": "q", "a": "claude", "left": 71,
            "c": "Both work on this board; RGB565 needs 75 KB more RAM.",
            "q": [{"h": "Colours", "p": "Which colour depth should the deck use?", "m": False,
                   "o": ["RGB565 (smooth)", "RGB332 (less RAM)"]}]}]},
    {"id": "W5", "n": "deck themes", "s": "ask", "p": "", "a": "opencode", "age": "now",
     "u": "", "m": "", "t": "",
     "d": [{"r": "R5", "k": "q", "a": "opencode", "left": 104, "c": "",
            "q": [{"h": "Theme", "p": "Default theme?", "m": False,
                   "o": ["matrix hacker", "amber terminal", "deep ocean", "paper desk"]},
                  {"h": "Extras", "p": "Which effects should stay on?", "m": True,
                   "o": ["matrix rain", "scanlines", "glitch tears", "LED"]}]}]},
    {"id": "W3", "n": "Garden planner", "s": "run", "p": "claude - Running", "a": "claude",
     "age": "now", "u": "", "m": "", "t": "",
     "d": [{"r": "R3", "k": "x", "a": "claude", "h": "Plan", "left": 110, "c": "",
            "x": "1. Move src/ to device/\n2. Shared lib/ for hardware, ui, pet\n"
                 "3. agent-deck app + host bridge\n4. Themes in config"}]},
    {"id": "W4", "n": "Metrics DB", "s": "run", "p": "pi - Running", "a": "pi", "mo": "auto",
     "age": "2m ago", "rs": 263, "t": "bash psql -c 'select count(*) from events'",
     "u": "why is the events table growing so fast?",
     "us": ["connect to the staging db and list the biggest tables",
            "what's in the events table, roughly?",
            "why is the events table growing so fast? check the retention settings and the "
            "ingest job"],
     "m": "Checking row counts per day first. The table has no retention job, so every "
          "event since March is still there.", "d": []},
    {"id": "W8", "n": "OC | Sync upstream fork", "s": "err", "p": "execution failed",
     "a": "opencode", "age": "now", "fin": 40, "u": "rebase on upstream and run the tests",
     "m": "The rebase stopped on a conflict in src/provider.ts.", "t": "", "d": []},
    {"id": "W6", "n": "music-recs (2)", "s": "idle", "p": "", "a": "pi", "age": "3h ago",
     "u": "find me new bands like Riverside and Khruangbin",
     "m": "Recommendations are written to data/recommendations.md - 42 artists across your "
          "four taste axes, every one checked against your library.\n\nIf you only try "
          "five:\n1. Riverside - Second Life Syndrome. Polish melancholic prog, your prog "
          "spine and Polish thread dead center.\n2. Thank You Scientist - Stranger Heads "
          "Prevail. Horn-driven frantic prog; prog and jazz axes in one band.\n3. Swans - "
          "The Seer. The ritualistic experimental deep end past Einsturzende Neubauten.\n"
          "4. Hiatus Kaiyote - Choose Your Weapon. Future-soul and funk, your Khruangbin "
          "side levelled up.\n5. Cult of Luna - Vertikal. Industrial post-metal, the "
          "bridge out from Russian Circles.\n\nThe file also has 37 more, grouped by axis, "
          "with one album to start with for each.", "t": "", "d": []},
]}

SCREENS = {"Agents": None, "Ask": "W1", "Question": "W2", "Multi": "W5", "Plan": "W3",
           "Busy": "W4", "Done": "W7", "Idle": "W6", "Failed": "W8"}

# herdr app: spaces are named after their folder, the task is the agent's session title
# (host/herdr_core.py task_title). page('HerdrAgents', HERDR) / page('HerdrBusy', HERDR).
HERDR = {"t": "s", "w": [
    {"id": "t1", "wid": "sp1", "wn": "garden-planner", "n": "Raised bed layout", "s": "run",
     "p": "working", "a": "opencode", "rs": 312, "ti": 0, "tn": 1,
     "t": "bash make test", "u": "lay out the raised beds for spring",
     "us": ["lay out the raised beds for spring"], "m": "", "d": []},
    {"id": "t2", "wid": "sp2", "wn": "metrics-db", "n": "Events table retention", "s": "done",
     "p": "your turn", "a": "claude", "fin": 90, "ti": 0, "tn": 1, "u": "", "m": "Done.",
     "d": []},
    {"id": "t3", "wid": "sp3", "wn": "music-recs", "n": "Bands like Khruangbin", "s": "idle",
     "p": "idle", "a": "opencode", "ti": 0, "tn": 1, "u": "", "m": "", "d": []},
]}
SCREENS.update({"HerdrAgents": None, "HerdrBusy": "t1"})

# Two busy tabs: the overview has room for the pet below its rows. page('Agents', FEW)
FEW = {"t": "s", "w": [HERDR["w"][0], HERDR["w"][1]]}


def theme(name):
    main.T = themes.load(name)
    return main.T


def page(name, snap=None, theme_name=None, frame=0):
    if theme_name:
        theme(theme_name)
    main.frame = frame
    main.boot_until = None
    main.last_host = time.ticks_ms()
    main.apply(json.loads(json.dumps(snap or SAMPLE)))  # apply() edits the snapshot in place
    for d in main.decisions.values():
        d.armed_at -= 10000
    if name == "Locked":
        main.apply({"t": "s", "lk": 1, "n": [2, 1, 1, 0], "w": []})
        return main.screens[main.cur]
    if name in ("Boot", "NoHost", "Service"):
        if name == "NoHost":
            main.last_host = None
        if name == "Boot":
            main.boot_until = time.ticks_add(time.ticks_ms(), main.BOOT_MIN_MS // 2)
            main.last_host = None
        return main.screens[0]
    if name == "Pet":
        main.pet.treats, main.pet.food, main.pet.fun = 12, 70, 45
        main.cur = len(main.screens) - 1
        return main.screens[main.cur]
    want = SCREENS[name]
    for i, w in enumerate(main.screens):
        if (w["id"] if w else None) == want:
            main.cur = i
    return main.screens[main.cur]
