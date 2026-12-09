#!/usr/bin/env python3
"""PreToolUse hook for the qa-web-tester agent: keeps it to the browser and its own docs.

Registered only in agents/qa-web-tester.md, so it is active only while that agent runs.
- Browser tools (the qa-browser MCP server) are allowed; pages may only be opened at
  docs/QA.md's "Pages" (or, in its strict form, "Allowed URLs"), never at its "Blocked
  URLs". The browser enforces the same lists.
- Read is allowed only for the test plan, the shared method, the finding types, the
  ux guidelines and the tester's own output in qa/reports/media/, so it stays independent
  of the source code.
- Everything else is blocked. Any problem blocks (exit code 2).
"""

import json
import os
import re
import subprocess
import sys

HANDBACK_TOOLS = {"SubagentHandback"}
SERVER = "mcp__qa-browser__"
OPENS_PAGE = {"navigate_page", "new_page"}
HOME = os.path.expanduser("~")
READABLE = [
    os.path.join(HOME, ".claude", "skills", "qa", "tester-report.md"),
    os.path.join(HOME, ".claude", "skills", "qa", "finding-types.md"),
    os.path.join(HOME, ".claude", "skills", "ux", "SKILL.md"),
    os.path.join(HOME, ".claude", "skills", "ux", "web.md"),
]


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


def qa_patterns(root, label):
    """The backticked values of the "- **<label>:**" line in docs/QA.md."""
    try:
        with open(os.path.join(root, "docs", "QA.md"), encoding="utf-8") as f:
            for line in f:
                if re.match(rf"- \*\*{re.escape(label)}:\*\*", line, re.IGNORECASE):
                    return re.findall(r"`([^`]+)`", line)
    except OSError:
        pass
    return []


def part_regex(text, wildcard):
    return wildcard.join(re.escape(piece) for piece in text.split("*"))


def url_allowed(url, patterns):
    """A simple form of URL patterns, as `scheme://host[:port]/path`: in the host and port
    '*' matches within that part only, in the path anything; the rest literally."""
    m = re.fullmatch(r"(https?)://([^/?#]+)(.*)", url, re.IGNORECASE)
    if not m:
        return False
    scheme, host, rest = m.group(1).lower(), m.group(2).lower(), m.group(3) or "/"
    for pattern in patterns:
        p = re.fullmatch(r"([a-z]+)://([^/]+)(/.*)?", pattern, re.IGNORECASE)
        if not p or p.group(1).lower() != scheme:
            continue
        if not re.fullmatch(part_regex(p.group(2).lower(), "[^/?#:]*"), host):
            continue
        if re.fullmatch(part_regex(p.group(3) or "/", ".*"), rest):
            return True
    return False


def check_browser(tool, tool_input, root):
    action = tool[len(SERVER) :]
    if action not in OPENS_PAGE:
        return
    url = tool_input.get("url")
    if action == "navigate_page" and tool_input.get("type", "url") != "url":
        return
    if action == "new_page" and not url:
        return
    patterns = qa_patterns(root, "Pages") or qa_patterns(root, "Allowed URLs")
    blocked = qa_patterns(root, "Blocked URLs")
    if not isinstance(url, str) or not url_allowed(url, patterns) or url_allowed(url, blocked):
        block(
            f"{url!r} is outside the pages docs/QA.md allows ({', '.join(patterns) or 'none'}) "
            f"or among its blocked URLs ({', '.join(blocked) or 'none'}). "
            "Test only there; report it if the test needs another URL."
        )


def check_read(tool_input, root):
    path = tool_input.get("file_path")
    if not isinstance(path, str):
        block("Read needs a file path.")
    readable = [os.path.realpath(p) for p in READABLE]
    readable.append(os.path.realpath(os.path.join(root, "docs", "QA.md")))
    media = os.path.realpath(os.path.join(root, "qa", "reports", "media"))
    real = os.path.realpath(path)
    if real.startswith(media + os.sep):
        return
    if real not in readable:
        block(
            "qa-web-tester may read only docs/QA.md, the shared method, the finding types, "
            "the ux guidelines and its own files in qa/reports/media/; learn the app by using it."
        )


def main():
    data = json.load(sys.stdin)
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}
    root = project_root(data.get("cwd") or os.getcwd())
    if tool in HANDBACK_TOOLS:
        return
    if tool.startswith(SERVER):
        check_browser(tool, tool_input, root)
        return
    if tool == "Read":
        check_read(tool_input, root)
        return
    block(f"qa-web-tester may only use the browser and read its docs; {tool} is blocked.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  any failure must block
        block(f"qa-web-tester guard failed: {e}")
