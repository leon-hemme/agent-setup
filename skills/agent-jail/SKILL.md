---
name: agent-jail
description: Set up or change a project so coding agents (Claude Code, Copilot CLI, VS Code agent mode) work in a jail cell (a container) that never holds a real secret; a warden container adds API keys, basic auth and git tokens to outgoing requests, an SSH agent container holds SSH keys, and the cell reaches only allowlisted hosts. Use when a project needs secrets (API keys, tokens, passwords, SSH keys) and agents work on it, when adding an API or secret to such a project, or when a key may have leaked.
---

# agent-jail

The guarantee comes from where secrets live, not from agent settings: the `cell` (where agents and code run) never has a real secret in its env, files, sockets or processes. The `warden` holds them and adds them to requests on the way out. Agent deny rules and the guard hook are only a second line.

The template is in [template/](template/). How people set it up: [template/README.md](template/README.md); rotation, new APIs, moving a project in, new colleagues, leaks and updates: [template/MAINTAIN.md](template/MAINTAIN.md). Read the matching file before helping with any of these.

## Rules for the agent
- Never ask for a secret's value, never read the person's secrets files or age key, never put a real value in chat, files or commands. Testing uses dummy values only.
- The sandbox definition (`compose.yaml`, `warden.yaml`, `.env`, the secrets file) lives in the person's config folder outside every project. Never put it in a project, and never mount it into `cell`.
- Inside the `cell` you have no secrets by design. When something needs one, propose a warden entry (route, placeholder or SSH key) for the person to add; don't look for the value.
- Changes to `warden.yaml` widen what the `cell` can reach or use: show the diff and why, the person applies it.
- Don't change files the host may run (`.git/config`, `.git/hooks/`, `.vscode/`, `.devcontainer/`, `.envrc`); the guard hook blocks most of it.
- On a suspected leak, the first step is always rotating the secret at its provider (see [template/MAINTAIN.md](template/MAINTAIN.md#if-a-secret-leaks)); everything else comes after.

## Choosing the mechanism for a secret
Route, placeholder, SSH key, or none yet: see "Add an API" in [template/MAINTAIN.md](template/MAINTAIN.md#add-an-api).
