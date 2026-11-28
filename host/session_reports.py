"""Optional OpenCode execution reports, resolved through cmux's session bindings.

Each session may carry `activity`: {prompt, tool, reply, at}, what the deck shows on the tab
(cmux's OpenCode plugin sends no tool use or replies to the Feed). Validated here; anything
malformed is dropped, not the whole session."""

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
                item["activity"] = _activity(item.get("activity"))
                old = sessions.get(item["id"])
                if old is None or item["updated"] > old["updated"]:
                    sessions[item["id"]] = item
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return sessions


def _activity(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("at"), (float, int)):
        return None
    out = {"at": float(raw["at"])}
    for key in ("prompt", "tool", "reply"):
        value = raw.get(key, "")
        if not isinstance(value, str):
            return None
        out[key] = value[:2000]
    return out


def activity(items):
    """Deck activity for one tab from its sessions' reports: the root's prompt (yours), the
    newest tool and reply across the tab's sessions (subagents included)."""
    acts = [(item, item["activity"]) for item in items if item.get("activity")]
    if not acts:
        return {}
    roots = [a for item, a in acts if not item.get("parent")] or [a for _, a in acts]
    prompt = max(roots, key=lambda a: a["at"])["prompt"]
    newest = max((a for _, a in acts), key=lambda a: a["at"])
    reply = next((a["reply"] for a in sorted((a for _, a in acts), key=lambda a: -a["at"])
                  if a["reply"]), "")
    return {"a": "opencode", "at": newest["at"], "u": prompt,
            "us": [prompt] if prompt else [], "t": newest["tool"], "m": reply}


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
        out[sid] = dict(latest, count=len(busy), deck=activity(items))
    return out
