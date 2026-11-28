"""Fit complete USB frames to the device's fixed receive buffer."""

import copy
import json

MAX_BYTES = 6144  # device/link.py MAX_LINE; include the newline in our budget


def encode(snap):
    return (json.dumps(snap, separators=(",", ":")) + "\n").encode()


def fit(snap):
    """Keep tab identity/state first, whole decisions next, optional context last.

    Decisions that don't fit remain in cmux and are counted in each screen's `om`.
    Never shorten a command or question further just to make an approval fit.
    """
    snap = copy.deepcopy(snap)
    if len(encode(snap)) <= MAX_BYTES:
        return snap
    optional = []
    for w in snap["w"]:
        for key in ("us", "m", "u", "t", "mo", "age"):
            if w.get(key):
                optional.append((len(json.dumps(w[key])), w, key))
        for d in w["d"]:
            if d.get("c"):
                optional.append((len(json.dumps(d["c"])), d, "c"))
    for _, obj, key in sorted(optional, key=lambda item: item[0], reverse=True):
        del obj[key]
        if len(encode(snap)) <= MAX_BYTES:
            return snap
    pending = []
    for w in snap["w"]:
        pending.append((w, w["d"]))
        w["d"] = []
        w["om"] = len(pending[-1][1])
    # Non-default MAX_SCREENS can overflow even with no context or decisions.
    while len(encode(snap)) > MAX_BYTES and snap["w"]:
        snap["w"].pop()
        snap["more"] = snap.get("more", 0) + 1
    for w, ds in pending[:len(snap["w"])]:
        for d in ds:
            w["d"].append(d)
            w["om"] -= 1
            if len(encode(snap)) > MAX_BYTES:
                w["d"].pop()
                w["om"] += 1
    return snap
