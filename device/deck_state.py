"""Device completion, selection and reply state. No display or USB dependencies."""

import time


class Decision:
    """One Feed request, retained across snapshots."""

    def __init__(self, d, now):
        self.rid = d["r"]
        self.kind = d.get("k", "p")
        self.agent = d.get("a", "")
        self.head = d.get("h", "")
        self.deadline = time.ticks_add(now, int(d.get("left", 120)) * 1000)
        self.total = max(1, int(d.get("left", 120)))
        self.ctx = d.get("c", "")
        self.qs = d.get("q") or []
        self.qi = self.cur = 0
        self.picks = [[] for _ in self.qs]
        self.sent = None
        self.armed_at = now

    def left_s(self, now):
        return max(0, time.ticks_diff(self.deadline, now) // 1000)

    def choose(self, right):
        """Apply a question button; return True once all answers are ready to send."""
        if not self.qs or self.sent:
            return False
        q = self.qs[self.qi]
        opts = q.get("o") or []
        n = len(opts) + (1 if q.get("m") else 0)
        if not right:
            self.cur = (self.cur + 1) % max(1, n)
            return False
        if q.get("m") and self.cur < len(opts):
            p = self.picks[self.qi]
            if self.cur in p:
                p.remove(self.cur)
            else:
                p.append(self.cur)
            return False
        if not q.get("m"):
            if not opts:
                return False
            self.picks[self.qi] = [self.cur]
        elif not self.picks[self.qi]:
            return False
        if self.qi + 1 < len(self.qs):
            self.qi += 1
            self.cur = 0
            return False
        return True


class Completion:
    def __init__(self):
        self.previous = {}
        self.new = set()
        self.seen = set()
        self.finished = {}  # completion identity, for turns entirely between snapshots

    def update(self, tabs, fresh_s=60):
        finished = []
        ids = set()
        for w in tabs:
            tid = w["id"]
            ids.add(tid)
            if w.get("s") in ("done", "err"):  # a finished or failed run waits for you
                fid = w.get("fid", 0)
                if fid and fid != self.finished.get(tid):
                    self.new.discard(tid)
                    self.seen.discard(tid)
                    self.finished[tid] = fid
                fresh = 0 <= w.get("fin", -1) <= fresh_s
                if w.get("sn"):
                    self.new.discard(tid)
                    self.seen.add(tid)
                elif self.previous.get(tid) == "run" or (fresh and tid not in self.seen):
                    if tid not in self.new:
                        finished.append(tid)
                    self.new.add(tid)
            else:
                self.new.discard(tid)
                self.seen.discard(tid)
                self.finished.pop(tid, None)
            self.previous[tid] = w.get("s")
        for tid in list(self.previous):
            if tid not in ids:
                del self.previous[tid]
                self.new.discard(tid)
                self.seen.discard(tid)
                self.finished.pop(tid, None)
        return finished

    def mark_seen(self):
        self.seen.update(self.new)
        self.new.clear()


class Replies:
    def __init__(self):
        self.pending = None  # rid, success label, subtitle, deadline

    def start(self, d, verb, sub, now, timeout):
        if self.pending or d.sent:
            return False
        self.pending = (d.rid, verb, sub, time.ticks_add(now, timeout))
        d.sent = "sending"
        return True

    def ack(self, rid, ok, decisions, now):
        if not self.pending or rid != self.pending[0]:
            return None
        _, verb, sub, _ = self.pending
        self.pending = None
        d = decisions.get(rid)
        if d:
            if ok is True:
                d.sent = verb
            elif ok is False:
                d.sent = None
                d.qi = d.cur = 0
                d.picks = [[] for _ in d.qs]
                d.armed_at = now
            else:
                d.sent = "unknown"
        return verb, sub

    def expire(self, now, decisions):
        if not self.pending or time.ticks_diff(now, self.pending[3]) < 0:
            return False
        d = decisions.get(self.pending[0])
        if d:
            d.sent = "unknown"
        self.pending = None
        return True


class Hold:
    """One button with two meanings: a tap fires on release, a hold fires after hold_ms
    and then every repeat_ms while still down (repeat_ms 0: once per press). A release
    after a hold is not a tap."""

    def __init__(self, hold_ms, repeat_ms):
        self.hold_ms, self.repeat_ms = hold_ms, repeat_ms
        self.t0 = self.next = None
        self.held = self.skip = False

    def update(self, down, now):
        if self.skip:  # after reset(): ignore the press in progress until it's released
            self.skip = down
            return None
        if down:
            if self.t0 is None:
                self.t0, self.next, self.held = now, time.ticks_add(now, self.hold_ms), False
            elif self.next is not None and time.ticks_diff(now, self.next) >= 0:
                self.held = True
                self.next = time.ticks_add(now, self.repeat_ms) if self.repeat_ms else None
                return "hold"
            return None
        if self.t0 is None:
            return None
        tap = not self.held
        self.t0 = self.next = None
        return "tap" if tap else None

    def reset(self):
        """Forget a press in progress: it does nothing, even if still held later."""
        self.t0 = self.next = None
        self.skip = True


def most_urgent(tabs, unseen):
    """Index of the tab that needs you most: a request, then an unseen failure, an unseen
    finish, a failure, a working tab, a finish. None when everything is idle."""
    best, rank = None, 9
    for i, w in enumerate(tabs):
        s, new = w.get("s"), w["id"] in unseen
        if w.get("d") or s == "ask":
            r = 0
        elif s == "err":
            r = 1 if new else 3
        elif s == "done":
            r = 2 if new else 5
        elif s == "run":
            r = 4
        else:
            continue
        if r < rank:
            best, rank = i, r
    return best


def overview_rows(tabs):
    """The overview's rows, in the order it draws them: tabs that need something first
    (requests, waits, failures, finishes, work), idle ones after. Indices into tabs."""
    busy = [i for i, w in enumerate(tabs) if w.get("d") or w.get("s") != "idle"]
    idle = [i for i, w in enumerate(tabs) if not (w.get("d") or w.get("s") != "idle")]
    return busy + idle


def next_pick(rows, pick, step=1):
    """The highlighted row after a press: the next row, wrapping. pick is an index into
    tabs (None: start at the first row)."""
    if not rows:
        return None
    if pick not in rows:
        return rows[0]
    return rows[(rows.index(pick) + step) % len(rows)]


def breath(now, period_ms, floor=0.12):
    """Brightness factor floor..1 for a gentle "breathing" glow: a raised cosine, peak at
    t = 0, smooth at both ends. The LED never goes fully dark, so it reads as a glow."""
    x = (now % period_ms) / period_ms  # 0..1
    c = 1 - 2 * x if x < 0.5 else 2 * x - 1  # 1 -> 0 -> 1, triangle
    c = c * c * (3 - 2 * c)  # smoothstep: eases in and out, no float trig per frame
    return floor + (1 - floor) * c


def led_colour(now, level, host, decision_left, asks, err_new, done_new, running,
               working=True, lost=True, breathe_ms=0):
    """RGB for the LED, most urgent first. decision_left: seconds left on the most urgent
    waiting request (None = none). breathe_ms > 0: an unseen finish breathes with that
    period instead of glowing steadily."""
    k = level
    if not host:
        return (k, 0, 0) if lost and now % 2000 < 1000 else (0, 0, 0)
    if decision_left is not None or asks:
        if decision_left is not None and decision_left < 20 and now % 1000 >= 500:
            return (0, 0, 0)  # under 20 s left: blink
        return (k, k * 3 // 4, 0)
    if err_new:
        return (k, 0, 0)
    if done_new:
        if breathe_ms > 0:
            k = int(k * breath(now, breathe_ms) + 0.5)
        return (0, k, k // 4)
    if running and working:
        return (0, 0, k // 4)
    return (0, 0, 0)


class Pet:
    """The pet screen's needs, 0..100: food and fun drop slowly; X feeds, Y plays, and every
    finished agent turn is a treat. Kept in RAM only: a restart starts a fresh pet."""

    FOOD_MS = 120000  # food drops by 1 every 2 min
    FUN_MS = 90000  # fun by 1 every 1.5 min
    REACT_MS = 1400  # how long a reaction (bounce, "yum") lasts

    def __init__(self, now):
        self.born = self.t_food = self.t_fun = now
        self.food = self.fun = 80
        self.treats = 0
        self.react = None
        self.react_until = now

    def tick(self, now):
        n = time.ticks_diff(now, self.t_food) // self.FOOD_MS
        if n > 0:
            self.food = max(0, self.food - n)
            self.t_food = time.ticks_add(self.t_food, n * self.FOOD_MS)
        n = time.ticks_diff(now, self.t_fun) // self.FUN_MS
        if n > 0:
            self.fun = max(0, self.fun - n)
            self.t_fun = time.ticks_add(self.t_fun, n * self.FUN_MS)

    def _react(self, what, now):
        self.react = what
        self.react_until = time.ticks_add(now, self.REACT_MS)

    def feed(self, now):
        self.tick(now)
        if self.food >= 100:
            self._react("full", now)
        else:
            self.food = min(100, self.food + 25)
            self._react("fed", now)

    def play(self, now):
        self.tick(now)
        if self.food < 10:
            self._react("hungry", now)
        else:
            self.fun = min(100, self.fun + 20)
            self.food = max(0, self.food - 3)
            self._react("play", now)

    def treat(self, now, n=1):
        """n agent turns just finished."""
        self.tick(now)
        self.treats += n
        self.food = min(100, self.food + 10 * n)
        self.fun = min(100, self.fun + 5 * n)

    def reacting(self, now):
        if self.react and time.ticks_diff(self.react_until, now) > 0:
            return self.react
        return None

    def age_s(self, now):
        return max(0, time.ticks_diff(now, self.born) // 1000)

    def mood(self, now, busy):
        """The theme pet's mood: idle, work, ask (hungry), sleep (bored), ok (happy)."""
        self.tick(now)
        r = self.reacting(now)
        if r:
            return {"fed": "ok", "play": "ok", "full": "idle", "hungry": "ask"}[r]
        if self.food < 20:
            return "ask"
        if self.fun < 20:
            return "sleep"
        return "work" if busy else "idle"

    def status(self, now, busy):
        r = self.reacting(now)
        if r:
            return {"fed": "yum!", "play": "wheee!", "full": "I'm full",
                    "hungry": "too hungry to play"}[r]
        if self.food < 20:
            return "hungry: feed me"
        if self.fun < 20:
            return "bored: play with me"
        if busy:
            return "helping your agents"
        return "happy" if self.food >= 60 and self.fun >= 60 else "doing fine"
