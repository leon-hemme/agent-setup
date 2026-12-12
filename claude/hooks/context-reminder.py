#!/usr/bin/env python3
"""UserPromptSubmit hook: once the session's context passes a threshold, adds a note to the
context asking Claude to offer a new session at the next topic break.

The context size is the input of Claude's last reply (cache tokens included), read from the
session transcript. The note comes once at the threshold (CONTEXT_REMINDER_TOKENS, default
150000) and again every STEP tokens after it; a small state file per session remembers the last
one. After a compaction the size drops and the note can come again. Never blocks (always exits 0).
"""

import json
import os
import sys
import time

DEFAULT_THRESHOLD = 150_000
STEP = 100_000
TAIL_BYTES = 2_000_000
STATE_MAX_AGE = 30 * 86400


def threshold():
    try:
        value = int(os.environ.get("CONTEXT_REMINDER_TOKENS", ""))
        return value if value > 0 else DEFAULT_THRESHOLD
    except ValueError:
        return DEFAULT_THRESHOLD


def context_tokens(path):
    """Input tokens of the last main-thread assistant reply, or None."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - TAIL_BYTES))
        lines = f.read().splitlines()
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") != "assistant" or entry.get("isSidechain"):
            continue
        usage = (entry.get("message") or {}).get("usage") or {}
        keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        total = sum(usage.get(k) or 0 for k in keys)
        if total:
            return total
    return None


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "agent-setup", "context-reminder")


def prune(folder):
    now = time.time()
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(path) > STATE_MAX_AGE:
                os.remove(path)
        except OSError:
            pass


def main():
    data = json.load(sys.stdin)
    session = os.path.basename(str(data.get("session_id") or ""))
    transcript = data.get("transcript_path")
    if not session or not transcript:
        return
    tokens = context_tokens(transcript)
    first = threshold()
    if tokens is None or tokens < first:
        level = 0
    else:
        level = 1 + (tokens - first) // STEP

    folder = state_dir()
    os.makedirs(folder, exist_ok=True)
    state = os.path.join(folder, session)
    try:
        with open(state, encoding="utf-8") as f:
            last = int(f.read().strip() or 0)
    except (OSError, ValueError):
        last = 0

    if level != last:
        with open(state, "w", encoding="utf-8") as f:
            f.write(str(level))
    if level > last:
        print(
            f"Context reminder: this session's context is about {tokens // 1000}k tokens "
            f"(reminder from {first // 1000}k). At the next topic break, tell the user and offer "
            "to continue in a new session with a short brief; don't interrupt a task in progress."
        )
    prune(folder)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"context-reminder: {e}", file=sys.stderr)
    sys.exit(0)
