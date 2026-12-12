# Install and maintain

How `install` sets up the tools, keeps private folders and repos in sync, and how to add a tool. Day-to-day use: [GUIDE.md](GUIDE.md).

## Install

```sh
git clone <repo-url> ~/agent-setup
~/agent-setup/install
```
The first run asks which tools you use (Enter picks the ones found on this machine), shows what it will change and asks `Proceed? [Y/n]` before changing anything; `install --dry-run` only shows it. Your choice is saved in `~/.config/agent-setup/tools` (or under `$XDG_CONFIG_HOME`), so after a `git pull` a plain `install` updates the same tools. `install --help` lists the options; every question can also be answered with an argument, e.g. `install --yes claude copilot`.

- **Linked (default):** the tool folders link into the repo, so edits in the repo apply at once.
- **Copied** (`install --copy`): for machines without links. Run `install` again after each `git pull`.
- **Main checkout only:** `install` refuses to run from a git worktree (e.g. an agent session's), because links into it would break when it is removed and its `layers/` folders are empty. It names the main checkout to run it from.
- **Files in the way** are never lost: a real file is renamed to `<name>.bak-<date>` first; a link that points elsewhere is replaced. Links to files the repo no longer has are removed.
- **Per machine:** the install creates a file for this machine's own instructions, which is never in the repo: `~/.claude/local.md` (Claude Code), `~/.copilot/instructions/local.instructions.md` (Copilot). Work-specific content goes there.
- **Private folders:** skills, hooks or scripts that don't belong in this repo (e.g. work-only ones) can live in a repo of their own with the same layout (`skills/`, `scripts/`, `claude/hooks/`, ...). A private repo can also sit in this repo's `layers/` as a git submodule (e.g. `layers/personal`): `git clone --recurse-submodules` brings it along, and `install` installs every non-empty folder in `layers/` without an `extra` line. A plain clone leaves the folder empty, and `install` skips it. A fresh submodule is on a detached HEAD; `install` switches it to its branch when it has no uncommitted changes, so commits there land on a branch. Otherwise, add it with `install --add <folder or git URL>`: a URL is cloned next to this repo (e.g. `~/agent-setup-personal`), and the folder is listed in `~/.config/agent-setup/extra` (one path per line; you can also edit that file). `install` then installs its entries like this repo's. Its hooks and scripts run as you: add only repos you trust. A name this repo already has stays this repo's; `install` says which one it skipped.
  - **Instructions:** files in its `rules/` are added to the agent's instructions in every project: Claude Code reads them from `~/.claude/rules/`, Copilot from `~/.copilot/instructions/`. Name each `<name>.instructions.md` (Copilot reads only that form) and start it with `applyTo: "**"` frontmatter, which Copilot needs and Claude Code ignores. This repo has no `rules/` of its own.
  - **Settings (Claude Code):** its `claude/settings.json` (hooks, permissions, ...) is merged with this repo's into `~/.claude/settings.json`, which Claude Code reads from one file only: objects key by key, lists combined. A value both set differently keeps this repo's; `install` names the skipped key. While a folder has such a file, `~/.claude/settings.json` is a written file instead of a link: edits in the repos take effect after the next `install`, and a change made in the written file itself is kept as `settings.json.bak-<date>` on the next run (`install --diff` shows it). A hook script goes into the folder's `claude/hooks/` and is called as `"$HOME/.claude/hooks/<name>"`, like this repo's.
  - **MCP servers (Claude Code):** each server in its `mcp/servers.json` (same form as this repo's) that Claude Code doesn't have yet is added with `claude mcp add-json --scope user`. `install` never changes or removes a server Claude Code already has; one that differs is named, with the command to replace it. A name this repo's `mcp/servers.json` has is skipped. Copilot's MCP file isn't written yet.

On Linux and WSL, Claude Code's sandbox (on in `claude/settings.json`) needs `bubblewrap` and `socat`; without them shell commands run unsandboxed, and `install` says so. Install: `sudo apt install bubblewrap socat` or `sudo pacman -S bubblewrap socat` (system-wide).

On Windows, everything runs inside WSL 2 (the hooks and scripts need Linux): clone into the Linux home, not under `/mnt/`; the steps are in [GUIDE.md](GUIDE.md#windows-wsl-2-only). Copilot in VS Code reads its user files on the machine where the agent runs; with a WSL window that should be the WSL home (not documented, not yet tested).

## Keep the repos in sync

`install --status` lists this repo and each private folder with uncommitted files and commits to push or pull, and ends with the commands to run. It runs `git fetch` first, which only updates what git knows about each remote; it never commits, pulls or pushes.

## Sync edits back

Linked: nothing to do; commit in the repo. Copied: `install --diff` shows what changed in the tool folders, `install --sync-back` copies those files into the repo; review with `git diff`, then commit. Sync-back asks first, and its default turns to no (`[y/N]`) when a repo file it would overwrite has uncommitted changes.

## Tools

| Tool | Folder | Status |
|---|---|---|
| Claude Code | `~/.claude` | tested |
| GitHub Copilot (VS Code and CLI) | `~/.copilot`, or `$COPILOT_HOME` | not tested yet: paths from GitHub's and VS Code's docs, linked in `copilot/targets` |

## Adding a tool

Only for a tool you use and can test: agent tools change their paths often, and an adapter nobody tests breaks silently (the tool just ignores the files).

1. Create a folder named after the tool (lowercase, e.g. `codex/`) with a `targets` file:
   ```
   name  OpenAI Codex
   docs  https://...                      the page each path comes from
   home  ~/.codex CODEX_HOME              the tool's folder, and the variable that moves it
   found codex ~/.codex                   a command or folder that shows it is installed
   instructions AGENTS.md rules/          what it loads as instructions (folder/: its .md files)
   link  instructions.md AGENTS.md        repo file -> path in the tool's folder
   link  skills/*        ~/.agents/skills/  each entry of a folder; ~/ is relative to home
   seed  codex/local.md  local.md         copied once if missing, never overwritten
   merge codex/config.json config.json    JSON merged with the same file in extra folders
   ```
   Link `skills/*` and `scripts/*` into sibling folders (`<x>/skills/`, `<x>/scripts/`): skills reach the shared scripts at `../../scripts/`.
   The `instructions` line is what `scripts/setup-instructions` lists for the refresh-setup skill and hooks.
2. If the tool can't import a second file into its instructions, say in its `targets` comment how per-machine instructions work for it.
3. Run `./install <tool>`, then check in the tool that it follows a rule from `instructions.md` and lists the skills. Add the tool to the table above.

`install` offers every folder with a `targets` file. Targets must stay inside your home folder; the install refuses anything else.
