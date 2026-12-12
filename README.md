# agent-setup

Instructions, skills and checks that make AI coding agents build reliably to official standards instead of guessing, and work like a careful team around that: independent reviews, and a tester that uses the program like its users do. Kept in open formats, so any agent tool can use them, with small adapters that install them for Claude Code and GitHub Copilot.

> **No guarantee:** this is my personal setup, shared as is. I can't guarantee that it works on other machines or with other tool versions. Read the instructions and scripts before installing them, and back up your agent tool folders first.

## What you get

- **Standards, not guesswork:** every change gets acceptance criteria looked up in local, versioned copies of official standards, such as WCAG, OWASP ASVS, CWE and clig.dev, cited by ID. The agent shows them and builds nothing before your OK. How it works: [Standards, not guesswork](#standards-not-guesswork).
- **Proof, not promises:** the project's linters and security checks prove the criteria; in legacy code only new findings block a change.
- **Independent reviews:** a criteria reviewer, a bug review and a security review, each in its own agent where the tool has subagents. They report and never edit.
- **A tester that never sees the code:** it uses the program in a test container, a terminal program or a website in a headless browser, and reports what fails with steps to reproduce.
- **You decide:** every finding not fixed at once gets an ID, a type and your decision.
- **One setup, any tool:** plain Markdown and scripts, installed into each tool's folder by one command, with private layers for work-only parts.

## Standards, not guesswork

Before the first change in a project, the agent proposes a standards profile (`docs/STANDARDS.md`): which standards apply, which tools prove them, and what doesn't apply and why. Nothing is changed until you agree. Then, for each change, it looks up the criteria in local copies of the standards and shows them with their IDs and how each is proven. In Claude Code, hooks enforce the profile step: they block changes until the profile is complete and ask you before every write of it. Other tools follow it as an instruction. Setting up a project: [docs/GUIDE.md](docs/GUIDE.md#setting-up-a-project).

```mermaid
flowchart TD
    R["Your request"] --> Q{"Agreed standards<br/>profile?"}
    Q -->|no| G["Changes blocked<br/>(hook)"]
    G --> P["Agent proposes the profile:<br/>what applies, proof tools,<br/>what doesn't and why"]
    P --> OK{"Your OK<br/>(the hook asks)"}
    OK -->|agreed| L
    Q -->|yes| L["Criteria from<br/>versioned copies<br/>of the standards"]
    L --> C["Each with ID<br/>and proof, e.g.<br/>wcag:2.1.1, tester"]
    C --> F["Then the<br/>change flow below"]
```

From the example, before anything is built:

> 1. The email field has a visible label tied to it (`wcag:1.3.1`, `wcag:3.3.2`; proof: qa-web-tester, accessibility tree).
> 2. The form still works by keyboard only (`wcag:2.1.1`; proof: qa-web-tester, keyboard walk).
> 3. An invalid email address shows an error next to the field, in words (`wcag:3.3.1`; proof: qa-web-tester).

This makes the results reliable: the criteria come from the same versioned source in every session and every tool, each one can be checked by its ID, and in Claude Code the profile step doesn't depend on the agent remembering it.

What it prevents:
- **Made-up criteria:** every criterion comes from a pinned copy and is cited by ID, so anyone can check it against its source.
- **Building before the scope is agreed:** no profile, no changes; no OK on the criteria, no build.
- **Silent gaps:** a proof tool that isn't installed is named, and its criteria are reported as not proven, never skipped.
- **Old problems blocking new work:** in legacy code only new findings block a change; existing ones are listed, not fixed unasked.
- **Outdated standards:** `standards update` shows every changed sentence as a one-line diff for you to review before it is committed.

## A change, from request to report

The agent takes acceptance criteria from the standards (see above) and waits for your OK, then builds, runs the proof tools, has the criteria reviewer, bug review and security review check the change, and lets the tester use the result in a test container. Findings come back to you to decide.

```mermaid
flowchart TD
    R["Your request"] --> C["Acceptance criteria<br/>from standards"]
    C --> OK{"Your OK"}
    OK --> B["Build"]
    B --> P["Proof tools<br/>linters, security checks"]
    P --> V["Reviews:<br/>criteria reviewer,<br/>bug review,<br/>security review"]
    V --> T["Tester in a<br/>test container,<br/>no source code"]
    T --> D{"You decide<br/>on each finding"}
    D -->|fix now| B
    D -->|later or accept| Done["Report"]
```

Small changes skip the reviews or the test; the agent says which ran and why. In Claude Code the reviewers and testers are their own agents; tools without subagents do each as a separate pass. The whole flow with an example: [docs/GUIDE.md](docs/GUIDE.md#a-change-step-by-step) and [docs/EXAMPLE.md](docs/EXAMPLE.md).

From the example, after the tester's run:

> Verdict: passed with issues. Criteria 1 and 2 pass; criterion 3 fails.
> - **Q-4** (minor bug, new, small): an invalid email address shows only the browser's own bubble, not an error next to the field. Recommendation: fix now, it is part of this change.

## How it is built

The shared parts name no tool. Each tool has an adapter folder whose `targets` file says where its files go; `install` links or copies the shared parts and any private layers into each tool's folder.

```mermaid
flowchart LR
    subgraph shared["Shared, any tool"]
        I["instructions.md"]
        S["skills/"]
        SC["scripts/"]
        M["mcp/servers.json"]
    end
    subgraph adapters["Adapters, one targets file each"]
        CA["claude/"]
        CO["copilot/"]
    end
    L["Private layers<br/>your personal or work parts"]
    shared --> X["install"]
    adapters --> X
    L --> X
    X -->|links or copies| CC["Claude Code<br/>~/.claude"]
    X -->|links or copies| GC["GitHub Copilot<br/>~/.copilot"]
```

## Quick start

```sh
git clone <repo-url> ~/agent-setup
~/agent-setup/install
```
It asks which tools you use, shows what it will change and asks before changing anything. Requirements (Linux or WSL 2, Podman for the tests): [docs/GUIDE.md](docs/GUIDE.md#install). Options, private layers and how to add a tool: [docs/INSTALL.md](docs/INSTALL.md). Day-to-day use: [docs/GUIDE.md](docs/GUIDE.md).

## What is in the repo

| Path | What | Used by |
|---|---|---|
| `instructions.md` | How the agent works with me | any tool; installed as the tool's personal instructions file |
| `skills/` | Skills: `ux`, `standards`, `qa`, `agents-md`, `agent-jail` (dev container without secrets), `refresh-setup` | any tool that reads Agent Skills (`SKILL.md` folders) |
| `scripts/` | `doc-check`, `link-check`, `project-check`, `setup-instructions`: plain commands with exit codes | skills, git hooks, CI |
| `mcp/servers.json` | MCP servers, one list; `mcp/generate claude` or `copilot` prints a tool's form | any tool with MCP |
| `claude/` | Claude Code only: `CLAUDE.md`, `settings.json` (permissions, sandbox, hooks), `hooks/`, `agents/`, `skills/` (`cleanup-sessions`) and `scripts/` | Claude Code |
| `copilot/` | Copilot adapter: only its `targets` file and the per-machine instructions template | GitHub Copilot |

Claude-only, with no common standard yet: subagents (criteria reviewer, testers), hooks (standards gate, formatting after edits, guards for the setup and the testers), permissions and sandbox. The `qa` skill describes roles, not agents; without subagents the agent does each review itself in a separate pass. The only MCP server, `qa-browser`, belongs to the Claude web tester agent and is defined inline there; `mcp/generate --check` keeps that copy equal to `mcp/servers.json`. A server of the same name in a session would shadow the agent's, and the tester would drive that browser instead of the container's: keep the name unique.

`instructions.md` is not called `AGENTS.md` on purpose: tools that read a repo's `AGENTS.md` would otherwise load it twice in this repo, once as the project's file and once as your personal one. The repo's own `AGENTS.md` holds only the rules for working on this repo.

## Checks

`./check` runs the tests, the MCP check, the link check, a check that shared parts name no tool's folder, and shellcheck, shfmt, ruff and gitleaks where installed. Standards: [docs/STANDARDS.md](docs/STANDARDS.md).

## License

- This repo: [0BSD](LICENSE), use it for anything, no conditions.
- The copies of standards in `skills/standards/data/` keep their own licenses, named in each source's `SOURCE.md`.
- The private layers in `layers/` are separate repos and not covered.
