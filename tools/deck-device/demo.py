"""Render the README demo on the board: a scripted story on made-up data, one framebuffer
dump per scene. `tools/demo.py` runs this (via tools/dev.py run) and turns the frames into
docs/demo/*.png and docs/demo/agent-deck.gif, drawing the board, its buttons and its LED.

Each scene prints "SCENE <name> <button or -> <r> <g> <b> <hold ms>" before its SHOT block:
the button pressed to get there, the LED colour main.led_update() commanded, and how long
the GIF shows it. Nothing here is real agent data: see SAMPLE in app.py and STORY below.
"""

import sys
import time

import app
import shot

m = app.main
led_rgb = [0, 0, 0]


class LedProbe:
    def __init__(self, led):
        self.led = led

    def set_rgb(self, r, g, b):
        led_rgb[0], led_rgb[1], led_rgb[2] = r, g, b
        self.led.set_rgb(r, g, b)


m.led = LedProbe(m.led)
m.ANIMATE = False
m.DONE_BREATHE_MS = 0  # frames show the steady peak; the GIF animates the breathing itself


def tab(tid, wn, s, a, n=None, **kw):
    w = {"id": tid, "wid": "W" + tid, "wn": wn, "n": n or wn, "s": s, "a": a, "tn": 1,
         "ti": 0, "d": [], "age": "now", "u": "", "m": "", "t": "", "fin": -1, "rs": -1}
    w.update(kw)
    return w


ASK = {"r": "R1", "k": "p", "a": "claude", "h": "Bash", "left": 96,
       "x": "$ npm run build && npm test\n\nBuild the site and run the test suite",
       "c": "The navbar refactor is done. Building and testing before I commit."}
QUESTION = {"r": "R2", "k": "q", "a": "opencode", "left": 104, "c": "",
            "q": [{"h": "Theme", "p": "Which colour scheme should the dashboard use?",
                   "m": False, "o": ["dark (default)", "light", "follow the system"]}]}


def snap(*tabs):
    return {"t": "s", "w": [dict(t, d=[dict(d) for d in t["d"]]) for t in tabs]}


GARDEN = tab("A", "garden-planner", "run", "claude", mo="opus-5.5", rs=263,
             t="bash npm run build", u="refactor the navbar into a component",
             us=["refactor the navbar into a component"])
RECIPES = tab("B", "recipe-api", "run", "opencode", mo="sonnet-5", rs=41,
              t="edit src/routes/search.ts", u="add fuzzy search to /recipes",
              us=["add fuzzy search to /recipes"])
NOTES = tab("C", "notes-sync", "idle", "pi", mo="auto", age="2h ago",
            u="why do conflicts duplicate notes?",
            m="Conflicts duplicated notes because both devices kept their own copy when the "
              "server timestamps matched. Merging now prefers the newer edit and keeps the "
              "other as a revision, so nothing is lost.")


def show(name, button, hold, snapshot=None, setup=None):
    if snapshot is not None:
        m.apply(snapshot)
        for d in m.decisions.values():
            d.armed_at -= 10000
    if setup:
        setup()
    m.render()
    m.led_update(force=True)
    sys.stdout.write("SCENE {} {} {} {} {} {}\n".format(name, button, led_rgb[0], led_rgb[1],
                                                       led_rgb[2], hold))
    shot.dump(m.display)


def goto(tid):
    for i, w in enumerate(m.screens):
        if w and w["id"] == tid:
            m.cur = i


def hold_bar(frac):
    def f():
        m.render()
        m.draw_hold(frac)
    return f


app.page("Agents", snap(GARDEN, RECIPES, NOTES))
m.popup = None
m.cur = 0
show("overview", "-", 2200)
m.cur = 1
show("working", "B", 2000)
m.cur = 3
show("idle-reply", "B", 2200)

garden_ask = dict(GARDEN, s="ask", d=[ASK])
m.cur = 0
show("request", "-", 2200, snap(garden_ask, RECIPES, NOTES), lambda: goto("A"))
for i, frac in enumerate((0.33, 0.66, 1.0)):
    m.render()
    m.draw_hold(frac)
    m.led_update(force=True)
    sys.stdout.write("SCENE hold{} Y {} {} {} 260\n".format(i, *led_rgb))
    shot.dump(m.display)
m.show_popup("ALLOWED", m.T.ok, "Bash", 1500)
show("allowed", "Y", 1600)
m.popup = None

garden_run = dict(GARDEN, t="bash npm test", rs=301)
recipes_q = dict(RECIPES, s="ask", d=[QUESTION])
show("question", "-", 2200, snap(garden_run, recipes_q, NOTES), lambda: goto("B"))
d = m.current()
d.cur = 1
show("question-next", "X", 1300)
m.popup = None

garden_done = dict(GARDEN, s="done", t="", fin=3, rs=-1,
                   m="Navbar is now a component used on all 4 pages. Build and all 58 tests "
                     "pass. Committed as 'refactor: navbar component'.")
recipes_run = dict(RECIPES, t="bash npm test -- search", rs=96)
m.apply(snap(garden_done, recipes_run, NOTES))
show("done-card", "-", 2600)
m.popup = None
show("done", "-", 2400)
m.cur = 0
show("overview-done", "A", 2600)
time.sleep_ms(10)
print("DEMO END")
