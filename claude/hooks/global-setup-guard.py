#!/usr/bin/env python3
"""PreToolUse hook: blocks file edits in the global agent setup from sessions outside
it; those sessions file an issue for the setup instead (global instructions). The setup is the repo
plus the extra folders listed in the install's extra file; a session in any of them may
edit all of them.

Paths are resolved through symlinks, so ~/.claude/... counts as the setup too when it is
linked. The repo is found from this file's real location (claude/hooks/ in the repo), or
else from the install's saved choice (a copy install), which names the repo.
An unexpected error lets the edit through with a warning rather than blocking every edit
in every project.
"""

import json
import os
import sys

HOOK = os.path.realpath(__file__)


def is_setup(folder):
    return os.path.isfile(os.path.join(folder, "install")) and os.path.isdir(
        os.path.join(folder, "claude", "hooks")
    )


def config_file(name):
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(config, "agent-setup", name)


def extra_folders():
    """Folders from the extra file; lines install would refuse are skipped here."""
    out = []
    try:
        with open(config_file("extra"), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                path = os.path.expanduser(line)
                usable = line and not line.startswith("#") and os.path.isabs(path)
                if usable and os.path.isdir(path):
                    out.append(os.path.realpath(path))
    except OSError:
        pass
    return out


def find_repo():
    repo = os.path.dirname(os.path.dirname(os.path.dirname(HOOK)))
    if is_setup(repo):
        return repo
    try:
        with open(config_file("tools"), encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition(" ")
                if key == "repo" and is_setup(os.path.realpath(value)):
                    return os.path.realpath(value)
    except OSError:
        pass
    return None


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def main():
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(target, str) or not target:
        sys.exit(0)
    repo = find_repo()
    if repo is None:
        sys.exit(0)

    setup = [repo, *extra_folders()]
    cwd = data.get("cwd") or os.getcwd()
    path = os.path.realpath(os.path.join(cwd, os.path.expanduser(target)))
    if not any(inside(path, root) for root in setup):
        sys.exit(0)
    if any(inside(os.path.realpath(cwd), root) for root in setup):
        sys.exit(0)

    print(
        f"Blocked: {target} is part of the global agent setup, which only a session "
        f"in {repo} or its extra folders edits. Don't change it another way. Instead, draft an "
        f"issue from {os.path.join(repo, '.github', 'ISSUE_TEMPLATE', 'setup.md')} for the "
        "repo it belongs to, as the global instructions describe: show the user the text, "
        f"file it with gh after their yes, and offer to start a session in {repo}.",
        file=sys.stderr,
    )
    sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"global-setup-guard hook failed, edit not checked: {e}", file=sys.stderr)
        sys.exit(1)
