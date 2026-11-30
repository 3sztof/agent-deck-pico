#!/usr/bin/env python3
"""Claude Code hook for agent-deck on the herdr app, herdr and cmux-tui: approvals and context
from the deck.

The herdr app, herdr and cmux-tui show Claude's requests but can't answer them. This hook asks
the bridge (host/approvals.py) and returns the deck's answer to Claude. Standard library only.

    PermissionRequest  -> blocks until the deck answers, Claude's own dialog otherwise
    UserPromptSubmit, PreToolUse, Stop -> the deck's "you asked" / "now" / last reply

Install: `make claude-hook` prints the settings block for ~/.claude/settings.json.
Answers the deck can give: allow once, deny, approve a plan keeping manual approvals, and
pick listed options. Never "always allow" or a permission-mode change beyond that.
Any failure (no bridge, no deck, timeout) prints nothing: Claude asks in the terminal.
"""

import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import approvals  # noqa: E402

TIMEOUT_S = 110  # below the hook's configured timeout (make claude-hook: 120 s)


def _send(msg, wait):
    path = approvals.socket_path()
    if not approvals.private_dir_ok(os.path.dirname(path)):
        return None  # missing, or a directory another user could have planted
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    try:
        s.connect(path)
        if not approvals.peer_ok(s):
            s.close()
            return None
        s.sendall((json.dumps(dict(msg, v=1)) + "\n").encode())
        if not wait:
            return None
        s.settimeout(TIMEOUT_S + 10)
        line = approvals._readline(s)
        answer = json.loads(line) if line else {}
        return s, answer
    except (OSError, ValueError):
        s.close()
        return None


def terminal(env=None):
    """Where this agent runs: the herdr app terminal (t1), the cmux-tui terminal id or the
    herdr pane id."""
    env = os.environ if env is None else env
    return env.get("HC_TERMINAL_ID") or env.get("CMUX_TUI_TERMINAL_ID") or (
        env.get("HERDR_PANE_ID", "") if env.get("HERDR_ENV") == "1" else "")


def _base(event, agent="claude"):
    return {"agent": agent, "terminal": terminal(),
            "session": str(event.get("session_id") or "")}


def tool_text(name, ti):
    ti = ti if isinstance(ti, dict) else {}
    for key in ("command", "cmd"):
        if ti.get(key):
            desc = ti.get("description")
            return "$ {}{}".format(ti[key], "\n\n" + desc if desc else "")
    path = ti.get("file_path") or ti.get("path") or ti.get("notebook_path")
    if path:
        body = ti.get("new_string") or ti.get("content") or ""
        return "{}\n\n{}".format(path, body) if body else path
    if ti.get("url"):
        return ti["url"]
    return json.dumps(ti)[:2000]


def ask_request(event):
    """The approval request for a PermissionRequest event."""
    name = event.get("tool_name") or ""
    ti = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    req = dict(_base(event), t="ask", tool=name, timeout=TIMEOUT_S)
    if name == "AskUserQuestion":
        qs = ti.get("questions") or []
        req.update(kind="q", questions=[
            {"prompt": q.get("question") or "", "header": q.get("header") or "",
             "multi_select": bool(q.get("multiSelect")),
             "options": [{"label": o.get("label")} for o in q.get("options") or []]}
            for q in qs if isinstance(q, dict)])
    elif name == "ExitPlanMode":
        req.update(kind="x", text=ti.get("plan") or "")
    else:
        req.update(kind="p", text=tool_text(name, ti))
    return req


def decision(event, answer):
    """Claude's hook output for the deck's answer, or None (let Claude ask)."""
    name = event.get("tool_name") or ""
    ti = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    if answer.get("t") != "answer":
        return None
    if name == "AskUserQuestion":
        labels = answer.get("labels")
        qs = ti.get("questions") or []
        if not isinstance(labels, list) or len(labels) != len(qs):
            return None
        answers = {}
        for q, picked in zip(qs, labels, strict=True):
            if not isinstance(q, dict) or not isinstance(picked, list) or not picked:
                return None
            allowed = {o.get("label") for o in q.get("options") or [] if isinstance(o, dict)}
            if any(p not in allowed for p in picked) or (len(picked) > 1
                                                         and not q.get("multiSelect")):
                return None
            answers[q.get("question")] = ", ".join(picked)  # Claude's multi-select format
        d = {"behavior": "allow", "updatedInput": dict(ti, answers=answers)}
    elif name == "ExitPlanMode":
        if answer.get("a") == "manual":
            d = {"behavior": "allow", "updatedInput": ti,
                 "updatedPermissions": [{"type": "setMode", "mode": "default",
                                         "destination": "session"}]}
        elif answer.get("a") == "deny":
            d = {"behavior": "deny", "message": "Plan rejected on agent-deck."}
        else:
            return None
    elif answer.get("a") == "once":
        d = {"behavior": "allow"}
    elif answer.get("a") == "deny":
        d = {"behavior": "deny", "message": "Denied on agent-deck."}
    else:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}}


def activity(event):
    name = event.get("hook_event_name")
    msg = dict(_base(event), t="activity")
    if name == "UserPromptSubmit" and isinstance(event.get("prompt"), str):
        msg["prompt"] = event["prompt"]
    elif name == "PreToolUse" and event.get("tool_name"):
        line = tool_text(event["tool_name"], event.get("tool_input")).split("\n")[0]
        msg["tool"] = "{} {}".format(event["tool_name"], line).strip()[:120]
    elif name == "Stop" and isinstance(event.get("last_assistant_message"), str):
        msg["reply"] = event["last_assistant_message"]
    else:
        return None
    return msg


def main(stdin=sys.stdin, stdout=sys.stdout):
    try:
        event = json.load(stdin)
    except ValueError:
        return 0
    if not isinstance(event, dict) or not terminal():
        return 0  # not in the herdr app, herdr or cmux-tui: the deck can't place it
    if event.get("hook_event_name") != "PermissionRequest":
        msg = activity(event)
        if msg:
            _send(msg, wait=False)
        return 0
    got = _send(ask_request(event), wait=True)
    if not got:
        return 0
    s, answer = got
    out = decision(event, answer)
    try:
        if out is not None:
            stdout.write(json.dumps(out) + "\n")
            stdout.flush()
        if answer.get("t") == "answer":
            s.sendall((json.dumps({"t": "done", "ok": out is not None}) + "\n").encode())
    except OSError:
        pass
    finally:
        s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
