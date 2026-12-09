#!/usr/bin/env python3
"""PreToolUse hook for the qa-tester agent: runs every Bash command inside the
project's QA test container instead of on the host.

Registered only in agents/qa-tester.md, so it is active only while qa-tester runs.
Any problem blocks the command (exit code 2); nothing ever runs on the host.
The container name must match skills/qa/qa-container.
"""

import json
import os
import re
import shlex
import subprocess
import sys

# The harness's own tools that only hand the report back; they touch nothing.
HANDBACK_TOOLS = {"SubagentHandback"}


def block(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def project_root(cwd):
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def container_name(root):
    base = os.path.basename(os.path.normpath(root)).lower()
    return "qa-" + re.sub(r"[^a-z0-9_.-]", "-", base)


def running(name):
    try:
        out = subprocess.run(
            ["podman", "container", "inspect", "--format", "{{.State.Running}}", name],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def main():
    data = json.load(sys.stdin)
    if data.get("tool_name") in HANDBACK_TOOLS:
        sys.exit(0)
    if data.get("tool_name") != "Bash":
        block("qa-tester may only use the shell; it runs inside the test container.")
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        block("empty command")

    name = container_name(project_root(data.get("cwd") or os.getcwd()))
    if not running(name):
        block(
            f"no test container: {name} is not running. "
            "The main session starts it with ~/.claude/skills/qa/qa-container start. "
            "Stop and report this; don't work around it."
        )

    wrapped = f"podman exec --workdir /work {name} sh -c {shlex.quote(command)}"

    new_input = {k: v for k, v in tool_input.items() if k != "command"}
    new_input["command"] = wrapped
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "permissionDecisionReason": f"runs inside the test container {name}",
                    "updatedInput": new_input,
                }
            }
        )
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  any failure must block, never fall through to the host
        block(f"qa-container hook failed: {e}")
