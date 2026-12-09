---
name: agents-md
description: Migrate a project's agent instructions to one shared AGENTS.md that Claude Code, GitHub Copilot, Cursor and other tools read, with thin per-tool files that import or point to it. Use when a project has no AGENTS.md and the user accepts the offered migration, or asks for one; also in team repos where others still use CLAUDE.md or .cursor/rules.
---

# Shared AGENTS.md

One file holds the project's rules for every agent tool; each tool's own file keeps only what is specific to that tool. Nothing is lost and nobody's tool stops reading the rules.

Tool behavior changes often. Before relying on a line under "How the tools read it", check the linked page or the installed version (`--help`, the tool's docs), and say what couldn't be checked.

## Target layout

- **`AGENTS.md`** (repo root): every rule that is not tool-specific: build, test and check commands, conventions, where docs live (plain links), project rules.
- **`CLAUDE.md`**: `@AGENTS.md` as the first line, then only Claude-only content (hooks, subagents, Claude settings). Keep this file even when it has nothing else: it works for every Claude Code version and setting, and on Windows, where a symlink doesn't.
- **Copilot**: no file of its own needed. `.github/copilot-instructions.md` keeps only Copilot-only rules, or is removed when nothing is left. Path-scoped `.github/instructions/*.instructions.md` stay.
- **Cursor**: `.cursor/rules` files scoped by globs or by description stay. Rules that always apply move to `AGENTS.md` once Cursor is confirmed to read it (step 5).
- **Subfolders** with their own instructions get the same pair: `AGENTS.md` plus a `CLAUDE.md` holding `@AGENTS.md`.
- **Personal files** stay personal and untouched: `CLAUDE.local.md`, user-level instructions.

## How the tools read it

- **Claude Code** ([memory docs](https://code.claude.com/docs/en/memory)): reads `AGENTS.md` on its own (from v2.1.277) only when there is no `CLAUDE.md` in the working folder or above, hence the import. `@path` resolves relative to the importing file, nests up to four levels, and is skipped inside code spans and blocks. A symlink `CLAUDE.md -> AGENTS.md` also works, but Claude's edit tools won't write through it and Windows needs Developer Mode or `core.symlinks`.
- **GitHub Copilot** ([repository instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [VS Code reference](https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference), [CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)): VS Code, the CLI and the cloud agent read `AGENTS.md`, nested ones too; the nearest one wins on github.com. There is no precedence between `copilot-instructions.md` and `AGENTS.md`, so the same rule in both is duplicated or conflicts. Only the CLI expands `@file` references; in VS Code a link doesn't load the linked file. The CLI and the cloud agent also read `CLAUDE.md`. Code review reads "agent instructions"; whether that includes `AGENTS.md` is not documented.
- **Cursor**: not verified (its docs couldn't be read). agents.md lists Cursor as reading `AGENTS.md`. Check the current Cursor docs or ask a Cursor user before removing any `.cursor/rules` file.
- **Others** (Codex, Gemini CLI, Windsurf and more): [agents.md](https://agents.md) lists them. Check a tool before relying on it.

## Steps

1. **List** every instruction file in the repo:
   `git ls-files | grep -iE '(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|\.cursorrules$|\.cursor/rules/|\.claude/rules/|copilot-instructions\.md$|\.instructions\.md$'`
2. **Sort** each rule: shared (goes to `AGENTS.md`), tool-only (stays in its tool's file), duplicate (keep one), conflict (the user decides).
3. **Show the plan** before writing anything: per file, which rules move where and what is removed. In a team repo, say who is affected (people using Cursor, Copilot, an older Claude Code) and that the change should go through review. Wait for the user's OK.
4. **Move** in one change (a branch or pull request in a team repo): write `AGENTS.md`, reduce each tool's file to its own part, add the `CLAUDE.md` import. Move text as it is; rewording is a separate change. The pull request description lists what moved where.
5. **Verify** per tool that the shared rules still load: Claude Code `/context` (memory files); Copilot CLI `/instructions`, VS Code the chat's references; Cursor by asking a Cursor user, until then its always-apply rules stay where they are. Say which tools were checked and which were not.
6. **Report** what changed per file, what stayed and why, and what is still open (e.g. "`.cursor/rules/x.mdc` kept until Cursor is confirmed").

## Rules

- Never delete or empty a tool's file before its rules are in `AGENTS.md` and that tool is confirmed to read them.
- One copy of each rule. A pointer file never repeats the rules it points to.
- No secrets, personal paths or machine-specific settings in `AGENTS.md`; they go into personal files.
