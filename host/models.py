"""Model names for agent-deck, read from each agent's own session log (host side).

cmux only reports the agent ("claude", "pi"), not the model. The agents record it themselves,
per working directory:

    omp       ~/.omp/agent/sessions/-<cwd relative to ~, / -> ->/*.jsonl  "model_change" "model"
    pi        ~/.pi/agent/sessions/--<abs cwd, / -> ->--/*.jsonl         "provider" + "modelId"
    claude    ~/.claude/projects/<abs cwd, / and . -> ->/*.jsonl         "model" per message
    opencode  ~/.local/share/opencode/opencode.db (SQLite, opened read-only): latest assistant
              message of a session in that directory, data.modelID

These are private formats, not a cmux API: if one changes, model() returns "" and the deck
simply shows no model. Logs: only the tail of the newest one is read (TAIL bytes), cached per
file and mtime. OpenCode: one indexed query (~2 ms), cached per db mtime.
"""

import json
import os
import re
import sqlite3

HOME = os.path.expanduser("~")
TAIL = 64 * 1024
_cache = {}  # path -> (mtime, model)


def _dirs(agent, cwd):
    rel = os.path.relpath(cwd, HOME) if cwd.startswith(HOME) else cwd.lstrip("/")
    if agent == "omp":
        return [os.path.join(HOME, ".omp/agent/sessions", "-" + rel.replace("/", "-"))]
    if agent == "pi":
        return [os.path.join(HOME, ".pi/agent/sessions", "--" + cwd.strip("/").replace("/", "-")
                             + "--")]
    if agent == "claude":
        return [os.path.join(HOME, ".claude/projects", re.sub(r"[/.]", "-", cwd))]
    return []


def _newest(d):
    try:
        files = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".jsonl")]
    except OSError:
        return None
    return max(files, key=os.path.getmtime) if files else None


def _tail_lines(path):
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - TAIL))
        data = f.read()
    lines = data.split(b"\n")
    if size > TAIL:
        lines = lines[1:]  # first one is cut
    return reversed(lines)


def _parse(agent, path):
    for raw in _tail_lines(path):
        if b"model" not in raw:
            continue
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if agent == "omp" and e.get("type") == "model_change" and e.get("model"):
            return e["model"]
        if agent == "pi" and e.get("type") == "model_change" and e.get("modelId"):
            return "{}/{}".format(e["provider"], e["modelId"]) if e.get("provider") \
                else e["modelId"]
        if agent == "claude":
            m = (e.get("message") or {}).get("model") or e.get("model")
            if m and not m.startswith("<"):  # "<synthetic>" = cmux/CLI-injected turns
                return m
    if agent in ("omp", "pi"):  # model_change can be far back (pi: only at the start)
        last = ""
        with open(path, "rb") as f:
            for raw in f:
                if b'"model_change"' not in raw:
                    continue
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                if agent == "omp":
                    last = e.get("model") or last
                elif e.get("modelId"):
                    last = "{}/{}".format(e["provider"], e["modelId"]) if e.get("provider") \
                        else e["modelId"]
        return last
    return ""


OPENCODE_DB = os.path.join(HOME, ".local/share/opencode/opencode.db")
_SQL = ("select json_extract(m.data, '$.modelID') from message m join session s "
        "on s.id = m.session_id where s.directory = ? "
        "and json_extract(m.data, '$.role') = 'assistant' order by m.time_created desc limit 1")


def _opencode(cwd):
    try:
        mtime = max(os.path.getmtime(p) for p in (OPENCODE_DB, OPENCODE_DB + "-wal")
                    if os.path.exists(p))
    except ValueError:
        return ""
    key = ("opencode", cwd)
    hit = _cache.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    m = ""
    try:
        db = sqlite3.connect("file:{}?mode=ro".format(OPENCODE_DB), uri=True, timeout=0.2)
        try:
            row = db.execute(_SQL, (cwd,)).fetchone()
            m = row[0] if row and row[0] else ""
        finally:
            db.close()
    except sqlite3.Error:
        pass
    _cache[key] = (mtime, m)
    return m


def model(agent, cwd):
    """Short model name for an agent working in cwd, or "" if unknown."""
    if not agent or not cwd:
        return ""
    if agent == "opencode":
        return _opencode(cwd)
    for d in _dirs(agent, cwd):
        path = _newest(d)
        if not path:
            continue
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        hit = _cache.get(path)
        if hit and hit[0] == mtime:
            return hit[1]
        try:
            m = _parse(agent, path)
        except OSError:
            m = ""
        _cache[path] = (mtime, m)
        return m
    return ""


def short(m):
    """'local/claude-opus-5.5' -> 'opus-5.5', 'claude-sonnet-4-5-20250929' -> 'sonnet-4-5'."""
    m = m.rsplit("/", 1)[-1]
    if m.startswith("claude-"):
        m = m[7:]
    m = re.sub(r"-\d{8}$", "", m)
    return m
