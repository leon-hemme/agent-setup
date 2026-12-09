---
name: cleanup-sessions
description: End archived or idle Claude Code sessions and their MCP servers to free memory. Use when the user asks to clean up sessions or end archived sessions.
---

# Clean up Claude sessions

Archiving a session in the VS Code panel does not end its process. This skill ends the ones the user picks, using `../../scripts/claude-sessions-cleanup.sh` (from this skill's folder). The script cannot tell whether a session is archived, so nothing is ended without the user's choice.

1. Run `../../scripts/claude-sessions-cleanup.sh --list`.
2. If there is no session other than the one marked "this session", say so and stop.
3. Otherwise ask the user with AskUserQuestion (multiSelect), one option per session. Label: PID and title. Description: last activity, age, memory, then the first prompt and, if it differs, the last prompt. Say in the question that sessions with recent activity are probably still in use. AskUserQuestion allows at most 4 options: if there are more sessions, first show all of them as a short list in the chat, then ask with the 4 least recently active ones and say that the rest can be named via "Other".
4. End only the chosen ones: `../../scripts/claude-sessions-cleanup.sh PID...`.
5. Report per session what the script printed, plus free memory from `free -h`. If the script printed a `kill -9` command, show it to the user; do not run it yourself.
