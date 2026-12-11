#!/usr/bin/env python3
"""SessionStart and UserPromptSubmit hook: notices when the installed instructions change during
a session and asks Claude to run the refresh-setup skill.

The instructions are CLAUDE.md in the Claude config folder, the files it imports (@ lines,
followed recursively) and rules/. SessionStart saves a fingerprint of them (one state file per
session); each prompt compares against it. A change adds a note naming the changed files, once
per change. settings.json is tracked too: its changes need a new session, and the note says so.
Never blocks (always exits 0).
"""

import hashlib
import json
import os
import re
import sys
import time

STATE_MAX_AGE = 30 * 86400
MAX_DEPTH = 5
IMPORT = re.compile(r"^@(\S+)\s*$")


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def digest(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def imports(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return []
    found, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        match = None if fenced else IMPORT.match(line.strip())
        if match:
            target = os.path.expanduser(match.group(1))
            found.append(os.path.normpath(os.path.join(os.path.dirname(path), target)))
    return found


def instruction_files(base):
    """Paths of CLAUDE.md, its imports and rules/*, in a stable order."""
    files, queue = [], [(os.path.join(base, "CLAUDE.md"), 0)]
    while queue:
        path, depth = queue.pop(0)
        if path in files:
            continue
        files.append(path)
        if depth < MAX_DEPTH:
            queue.extend((p, depth + 1) for p in imports(path))
    rules = os.path.join(base, "rules")
    for root, dirs, names in os.walk(rules, followlinks=True):
        dirs.sort()
        files.extend(os.path.join(root, n) for n in sorted(names) if n.endswith(".md"))
    return files


def fingerprint(base):
    """Map of tracked path -> sha256 (None when missing); settings.json under its own key."""
    prints = {path: digest(path) for path in instruction_files(base)}
    prints["settings"] = digest(os.path.join(base, "settings.json"))
    return prints


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "agent-setup", "refresh-setup")


def prune(folder):
    now = time.time()
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(path) > STATE_MAX_AGE:
                os.remove(path)
        except OSError:
            pass


def note(old, new):
    changed = [
        p for p in sorted(set(old) | set(new)) if p != "settings" and old.get(p) != new.get(p)
    ]
    lines = []
    if changed:
        home = os.path.expanduser("~")
        shown = ", ".join(
            "~" + p[len(home) :] if p.startswith(home + os.sep) else p for p in changed
        )
        lines.append(
            f"Setup refresh: these instruction files changed since this session loaded them: {shown}. "
            "Before the user's request, run the refresh-setup skill for them."
        )
    if old.get("settings") != new.get("settings"):
        lines.append(
            "Setup refresh: settings.json changed since this session started. Hook, permission and "
            "sandbox changes may only apply in a new session; tell the user in one line."
        )
    return "\n".join(lines)


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        return
    session = os.path.basename(str(data.get("session_id") or ""))
    event = data.get("hook_event_name")
    if session in ("", ".", "..") or event not in ("SessionStart", "UserPromptSubmit"):
        return

    folder = state_dir()
    os.makedirs(folder, exist_ok=True)
    state = os.path.join(folder, session)
    current = fingerprint(config_dir())
    old = None
    if event == "UserPromptSubmit":
        try:
            with open(state, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
        if not isinstance(old, dict):
            old = None

    if old != current:
        with open(state, "w", encoding="utf-8") as f:
            json.dump(current, f)
    if old is not None:
        message = note(old, current)
        if message:
            print(message)
    prune(folder)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"refresh-setup: {e}", file=sys.stderr)
    sys.exit(0)
