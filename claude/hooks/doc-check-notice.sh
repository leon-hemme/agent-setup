#!/bin/sh
# SessionStart hook: adds a short note to the session's context when a project (a git repository
# or a folder with its own CLAUDE.md) lacks its standards profile (docs/STANDARDS.md), has a
# docs/QA.md with sections missing, or names proof tools that aren't installed (scripts/project-check).
# Silent when everything is there; never blocks (always exits 0).

dir=${CLAUDE_PROJECT_DIR:-$(pwd)}
cd "$dir" 2>/dev/null || exit 0
case $(pwd -P) in "$HOME" | "$HOME/.claude" | "$HOME/.claude/"*) exit 0 ;; esac
git rev-parse --show-toplevel >/dev/null 2>&1 || [ -f CLAUDE.md ] || exit 0

check=$HOME/.claude/scripts/project-check
[ -x "$check" ] || exit 0

notes=$("$check")
if [ -n "$notes" ]; then
    printf 'Project check (doc-check, standards tools):\n%s\n' "$notes"
fi
exit 0
