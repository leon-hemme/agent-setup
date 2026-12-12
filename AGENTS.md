# Working on agent-setup

Layout: [README.md](README.md). Install and how to add a tool: [docs/INSTALL.md](docs/INSTALL.md). Standards: [docs/STANDARDS.md](docs/STANDARDS.md).

- Every feature works in every tool the setup installs for: its shared part (skill, script) works everywhere, and only what a tool needs on top (hooks, settings) goes into the tool's folder. Where a tool lacks a mechanism, its `targets` file says so in a comment.
- `instructions.md`, `skills/`, `scripts/` and `mcp/` are shared by every tool: they name no tool's install folder (`~/.claude`, `~/.copilot`). Skills reach their own files and the shared scripts by relative path. Tool-specific parts go into the tool's folder.
- A change to a format that projects hold (template sections, finding lines, profile entries) also adds a check that reports the old form with its fix (`doc-check`, `qa-container start` or the skill's own script), and scripts keep reading the old form.
- Technical content only: no names, real hostnames, home paths or remote URLs. Work-specific content never goes into this repo. Exceptions: `.gitmodules` names the owner's private layers in `layers/` (submodules), whose content stays in their own repos; `LICENSE` names the copyright holder.
- `./check` passes before every commit. After adding files that a `targets` file links, run `./install` again (the user runs it; agent sandboxes can't write the tool folders).
- A change to the change flow (`skills/qa`) or to the repo layout (top-level folders, adapters, `install`) updates the diagrams in `README.md`; `tests/test_diagrams.py` checks their paths and flow terms.
- Comments are short labels; explain reasons in the conversation, not in the file.
