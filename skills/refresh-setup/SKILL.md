---
name: refresh-setup
description: Reload the installed instructions (the tool's global instructions file, the files it imports, its rules folder) into a running session after the setup changed, so they replace the versions loaded at session start. Use when the user types /refresh-setup or asks to refresh the session with the new setup, and when a "Setup refresh" note names changed files.
---

# Refresh the setup in a running session

Instructions are read once when a session starts; later edits or `install` runs don't reach it on their own. Reading the current files again puts the new version into the conversation.

1. **Files:** take the ones a "Setup refresh" note named. Otherwise run `../../scripts/setup-instructions` (from this skill's folder) to see the tools, pick the one you run in, and run `../../scripts/setup-instructions TOOL`: it prints that tool's instruction files, one per line, imports included.
2. Read each file in full. A file that doesn't exist is dropped: its rules no longer apply.
3. From now on, the version just read replaces the one loaded at session start; where they differ, the new one wins. This includes rules about how to work, not only facts.
4. Tell the user in a few lines which files were reloaded and, per file, what changed in a short phrase where the difference is clear. Then continue with what they asked.

Not reloaded this way: skills may reload on their own, depending on the tool; settings (hooks, permissions, sandbox) and MCP servers need a new session. Say so when the user expects one of these.
