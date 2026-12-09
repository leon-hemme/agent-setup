#!/usr/bin/env python3
"""PreToolUse hook: blocks changes in a project that has no agreed standards profile.

A project is the git repository a path is in, or else the nearest folder with its own
CLAUDE.md. Its profile is docs/STANDARDS.md, complete per the standards template (checked
with ~/.claude/scripts/doc-check). Until then:
- file edits: only docs/STANDARDS.md itself and the project's CLAUDE.md (for the link line);
- shell commands run in the project: only a few read-only commands, by plain name, joined by
  ; && || | and without other shell syntax (redirects except to /dev/null, variables,
  substitutions, comments, groups). Whether a command writes can't be told reliably, so
  anything else is blocked. This guards against accidents; it is not a security boundary.
Writing or editing docs/STANDARDS.md always asks the user ("ask"), also once the profile
exists: the confirmation is the user's agreement to the profile.
Paths outside any project are not affected. An unexpected error lets the call through with a
warning rather than blocking every call in every project.
"""

import json
import os
import re
import shlex
import subprocess
import sys

HOME = os.path.realpath(os.path.expanduser("~"))
CLAUDE_HOME = os.path.join(HOME, ".claude")
DOC_CHECK = os.path.join(HOME, ".claude", "scripts", "doc-check")
TEMPLATE = os.path.join(HOME, ".claude", "skills", "standards", "standards-template.md")

READ_ONLY = frozenset({
    "ls", "cat", "head", "tail", "wc", "grep", "pwd", "echo", "realpath", "stat", "cd", "git",
    "go", "standards", "doc-check",
})  # fmt: skip
TOOL_PATHS = {
    os.path.expanduser("~/.claude/scripts/doc-check"): "doc-check",
    os.path.expanduser("~/.claude/skills/standards/standards"): "standards",
}
GIT_READ = frozenset({"status", "log", "diff", "show", "ls-files", "blame"})
GIT_GLOBAL = frozenset({"--no-pager", "-P"})
STANDARDS_READ = frozenset({"list", "find", "show", "tools"})
SEPARATORS = frozenset({";", "&&", "||", "|", "|&", "&"})
SPECIAL = frozenset("#$`<>(){}")
NULL_REDIRECT = re.compile(r"(?<!\S)(?:[012]?>>?|&>>?)\s*/dev/null(?!\S)|(?<!\S)[12]>&[12](?!\S)")


def project_root(folder):
    """Git top level at or above folder, else the nearest folder with a CLAUDE.md, else None.

    ~ and ~/.claude are never projects: their CLAUDE.md files are the user-level instructions.
    """
    nearest_claude = None
    while True:
        if folder in (HOME, CLAUDE_HOME) or folder == os.path.dirname(folder):
            return nearest_claude
        if os.path.exists(os.path.join(folder, ".git")):
            return folder
        if nearest_claude is None and os.path.isfile(os.path.join(folder, "CLAUDE.md")):
            nearest_claude = folder
        folder = os.path.dirname(folder)


def profile_state(root):
    """None if the profile is complete, else "doesn't exist" or "is incomplete"."""
    result = subprocess.run(
        [DOC_CHECK, "docs/STANDARDS.md", TEMPLATE],
        check=False,
        cwd=root,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return None
    return "doesn't exist" if result.returncode == 3 else "is incomplete"


def syntax_problem(command):
    """The first shell syntax outside the allowed subset, or None.

    Single quotes make everything literal; double quotes still expand $ and `.
    """
    quote = None
    i = 0
    while i < len(command):
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif c == "\\":
            i += 2
            continue
        elif quote == '"':
            if c == '"':
                quote = None
            elif c in "$`":
                return f"shell syntax '{c}' isn't allowed, also in double quotes"
        elif c in "'\"":
            quote = c
        elif c in SPECIAL:
            return (
                f"shell syntax '{c}' isn't allowed; only plain commands joined by ; && || | "
                "and redirects to /dev/null"
            )
        i += 1
    if quote:
        return "the command can't be parsed (a quote isn't closed)"
    return None


def git_problem(args):
    """Why a git command may write or run commands, or None if it is read-only."""
    while args and args[0] in GIT_GLOBAL:
        args = args[1:]
    sub = args[0] if args else ""
    if sub.startswith("-"):
        return f"git options before the git command ('{sub}') aren't allowed"
    if sub not in GIT_READ:
        return f"'git {sub}' may change files"
    for arg in args[1:]:
        name = arg.split("=", 1)[0]
        if len(name) >= 4 and "--output".startswith(name):
            return "'git --output' writes a file"
    return None


def segment_problem(words):
    """Why a simple command (its words) may write, or None if it is known read-only."""
    if not words:
        return None
    first, args = words[0], words[1:]
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", first):
        return "variable assignments aren't allowed"
    name = TOOL_PATHS.get(os.path.expanduser(first), first)
    if "/" in name:
        return f"'{first}': only commands by plain name are allowed, not paths"
    if name not in READ_ONLY:
        return f"'{name}' is not a known read-only command"
    sub = args[0] if args else ""
    if name == "git":
        return git_problem(args)
    if name == "go" and sub != "doc":
        return f"'go {sub}' may change files"
    if name == "standards" and sub not in STANDARDS_READ:
        return f"'standards {sub}' may change files"
    return None


def command_problem(command):
    """Why a shell command may write, or None if every part of it is known read-only."""
    command = NULL_REDIRECT.sub(" ", command)
    problem = syntax_problem(command)
    if problem:
        return problem
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return "the command can't be parsed"
    words = []
    for tok in tokens:
        if tok and set(tok) <= set(";&|"):
            if tok not in SEPARATORS:
                return f"'{tok}' can't be parsed"
            problem = segment_problem(words)
            if problem:
                return problem
            words = []
        else:
            words.append(tok)
    return segment_problem(words)


def block(root, state, what):
    print(
        f"Blocked: {root}/docs/STANDARDS.md {state}, so the project has no agreed standards "
        f"profile and {what}. Propose the profile to the user first (standards skill, "
        "'Project profile'); once they agree, write docs/STANDARDS.md and the link line in "
        "CLAUDE.md with the Write/Edit tools (both allowed now), then continue.",
        file=sys.stderr,
    )
    sys.exit(2)


def main():
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()

    command = tool_input.get("command")
    if data.get("tool_name") == "Bash" or isinstance(command, str):
        if not isinstance(command, str) or not command.strip():
            sys.exit(0)
        root = project_root(os.path.realpath(cwd))
        if root is None:
            sys.exit(0)
        problem = command_problem(command)
        if problem is None:
            sys.exit(0)
        state = profile_state(root)
        if state is None:
            sys.exit(0)
        block(root, state, f"only read-only commands run in it ({problem})")

    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(target, str) or not target:
        sys.exit(0)
    path = os.path.realpath(os.path.join(cwd, os.path.expanduser(target)))
    root = project_root(os.path.dirname(path))
    if root is None:
        sys.exit(0)
    if path == os.path.join(root, "docs", "STANDARDS.md"):
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "ask",
                        "permissionDecisionReason": (
                            "The standards profile decides which standards this project follows; "
                            "only you can agree to it or change it. Check the content before allowing."
                        ),
                    }
                }
            )
        )
        sys.exit(0)
    if path == os.path.join(root, "CLAUDE.md"):
        sys.exit(0)
    state = profile_state(root)
    if state is not None:
        block(root, state, "no file in it can be changed yet")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"standards-gate hook failed, call not checked: {e}", file=sys.stderr)
        sys.exit(1)
