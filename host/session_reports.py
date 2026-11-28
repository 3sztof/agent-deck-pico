"""Optional OpenCode execution reports, resolved through cmux's session bindings."""

import glob
import json
import os

DIRECTORY = os.path.expanduser("~/.cmuxterm/agent-deck")
LEASE_S = 30


def read(directory, now):
    sessions = {}
    for path in glob.glob(os.path.join(directory, "*.json")):
        try:
            with open(path) as f:
                report = json.load(f)
            if report.get("v") != 1 or not 0 <= now - report["updated"] <= LEASE_S:
                continue
            for item in report["sessions"]:
                if (item.get("state") not in ("busy", "succeeded", "failed", "interrupted")
                        or not isinstance(item.get("id"), str)
                        or not all(isinstance(item.get(k), (float, int))
                                   for k in ("updated", "started", "finished"))):
                    continue
                old = sessions.get(item["id"])
                if old is None or item["updated"] > old["updated"]:
                    sessions[item["id"]] = item
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return sessions


def by_surface(sessions, bindings):
    grouped = {}
    for session, item in sessions.items():
        parent, seen = session, set()
        while parent and parent not in seen and parent not in bindings:
            seen.add(parent)
            parent = sessions.get(parent, {}).get("parent")
        sid = bindings.get(parent) if parent else None
        if not sid:
            continue  # no folder-based guesses: another terminal may share the directory
        bindings[session] = sid
        grouped.setdefault(sid, []).append(item)
    out = {}
    for sid, items in grouped.items():
        busy = [item for item in items if item["state"] == "busy"]
        latest = max(busy or items, key=lambda item: item["updated"])
        out[sid] = dict(latest, count=len(busy))
    return out
