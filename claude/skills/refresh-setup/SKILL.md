---
name: refresh-setup
description: Reload the installed instructions (global CLAUDE.md, the files it imports, rules/) into a running session after the setup changed, so they replace the versions loaded at session start. Use when the user types /refresh-setup or asks to refresh the session with the new setup, and when a "Setup refresh" note from the refresh-setup hook names changed files.
---

# Refresh the setup in a running session

Instructions are read once when a session starts; later edits or `install` runs don't reach it on their own. Reading the current files again puts the new version into the conversation.

1. **Files:** take the ones a "Setup refresh" note named. Run by the user, take all of them: `CLAUDE.md` in the Claude config folder (`$CLAUDE_CONFIG_DIR`, by default `~/.claude`), every file it imports (lines that are only `@path`, followed recursively; `~` is the home folder, other paths are relative to the importing file), and every `.md` file under its `rules/`.
2. Read each file in full with the Read tool. A file that no longer exists is dropped: its rules no longer apply.
3. From now on, the version just read replaces the one loaded at session start; where they differ, the new one wins. This includes rules about how to work, not only facts.
4. Tell the user in a few lines which files were reloaded and, per file, what changed in a short phrase where the difference is clear. Then continue with what they asked.

Not reloaded this way: skills already reload on their own; `settings.json` (hooks, permissions, sandbox) and MCP servers need a new session. Say so when the user expects one of these.
