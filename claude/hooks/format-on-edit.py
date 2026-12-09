#!/usr/bin/env python3
"""PostToolUse hook: formats a file right after Edit, Write or MultiEdit.

Acts only on files inside a git repository whose top level has a .pre-commit-config.yaml,
and runs only the formatters that config names and that are installed:
shfmt (shell), ruff format (Python), stylua (Lua). The file is picked by extension or
shebang, like pre-commit does. Formatters run without a shell, with the file's absolute
path, from the repository's top level so they find its config.
Not read: the config's exclude/files patterns.
Reports a changed file or a failure back to the session; never blocks, always exits 0.
"""

import json
import os
import re
import shutil
import subprocess
import sys

CONFIG = ".pre-commit-config.yaml"
TIMEOUT = 30
SHELL_SHEBANG = re.compile(r"^#!\s*(?:/usr)?(?:/local)?/bin/(?:env\s+)?(?:ba)?sh(?:\s|$)")
PYTHON_SHEBANG = re.compile(r"^#!\s*\S*/(?:env\s+)?python[0-9.]*(?:\s|$)")

# name, how the config names it, file extensions, shebang, command before the path
FORMATTERS = [
    ("shfmt", re.compile(r"\bshfmt\b"), (".sh", ".bash"), SHELL_SHEBANG, ["-w"]),
    ("ruff format", re.compile(r"\bruff[- ]format\b"), (".py", ".pyi"), PYTHON_SHEBANG, ["format"]),
    ("stylua", re.compile(r"\bstylua\b"), (".lua",), None, []),
]


def repo_root(folder):
    """Nearest folder at or above folder that has .git, or None."""
    while True:
        if os.path.exists(os.path.join(folder, ".git")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def config_text(root):
    """The pre-commit config without comment lines, or None."""
    path = os.path.join(root, CONFIG)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        return "\n".join(line.split(" #", 1)[0] for line in f if not line.lstrip().startswith("#"))


def first_line(path):
    with open(path, "rb") as f:
        return f.readline(200).decode("utf-8", errors="replace")


def formatter_for(path, config):
    """The (name, argv prefix) to run for path, or None."""
    shebang = None
    for name, named, extensions, shebang_re, args in FORMATTERS:
        if not named.search(config):
            continue
        if not path.endswith(extensions):
            if shebang_re is None or os.path.splitext(path)[1]:
                continue
            if shebang is None:
                shebang = first_line(path)
            if not shebang_re.match(shebang):
                continue
        exe = shutil.which(name.split()[0])
        if exe is None:
            return None
        return name, [exe, *args]
    return None


def target_path(data):
    """The edited file's real path, or None."""
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        return None
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    target = tool_input.get("file_path")
    if not isinstance(target, str) or not target:
        return None
    cwd = data.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        cwd = os.getcwd()
    path = os.path.realpath(os.path.join(cwd, os.path.expanduser(target)))
    return path if os.path.isfile(path) else None


def report(text):
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": text,
                }
            }
        )
    )


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, UnicodeDecodeError):
        return
    if not isinstance(data, dict):
        return
    path = target_path(data)
    if path is None:
        return
    root = repo_root(os.path.dirname(path))
    if root is None or os.path.commonpath([root, path]) != root:
        return
    config = config_text(root)
    if config is None:
        return
    chosen = formatter_for(path, config)
    if chosen is None:
        return
    name, argv = chosen
    with open(path, "rb") as f:
        before = f.read()
    try:
        result = subprocess.run(
            [*argv, path],
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        report(f"format-on-edit: {name} took over {TIMEOUT}s on {path}; left as written.")
        return
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        detail = f": {lines[0]}" if lines else ""
        report(f"format-on-edit: {name} failed on {path} (exit {result.returncode}){detail}")
        return
    with open(path, "rb") as f:
        if f.read() != before:
            report(f"formatted {path} with {name}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        report(f"format-on-edit: hook error, file left as written: {e}")
    sys.exit(0)
