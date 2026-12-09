# Working with the agent setup

How to install this setup and work with it day to day: standards, reviews and tests, including browser tests of websites. The process itself lives in the skills under [skills/](../skills/); this page is the user's side of it. It describes the full flow as it runs in Claude Code; tools without subagents or hooks follow the same steps, with the differences named where they matter.

## What it does

- **Standards:** every change gets acceptance criteria from official standards (WCAG, ARIA patterns, OWASP ASVS, CWE, clig.dev, POSIX, XDG), cited by ID, and the agent shows them before building. Each project names its standards in `docs/STANDARDS.md`; until that file exists, a hook blocks changes in the project (Claude Code only; other tools follow the skill's rule without a hook).
- **Proof tools:** the project's linters and security checks prove the criteria. In legacy code only new findings block a change; existing ones are listed for a decision.
- **Reviews:** an independent criteria review plus a bug and a security review, for larger changes and risky areas. In Claude Code they run as a reviewer agent and the built-in `/code-review` and `/security-review`; without subagents the agent does each as a separate pass.
- **Tests:** a tester uses the program the way its users do, in a container: a terminal program, or a website in a headless browser. In Claude Code it is its own agent that never sees the source code and never edits anything.

## Install

### Linux
Arch- and Debian-based distributions both work. Besides your agent tool's Linux version, install git, Python 3, and Podman (rootless) with `passt` (it provides pasta, Podman's network for the test containers):
```sh
sudo pacman -S git python podman passt        # Arch-based
sudo apt install git python3 podman passt     # Debian-based
```
Then see [INSTALL.md](INSTALL.md#install). After `git pull`, run `~/agent-setup/install` again: it links new files and removes links to deleted ones. To work on this repo itself, `./check` also needs PyYAML (`python-yaml` or `python3-yaml`) and the proof tools in [STANDARDS.md](STANDARDS.md#proof-tools).

### Windows: WSL 2 only
The hooks and scripts need Linux, so on Windows everything runs inside a WSL 2 distribution. Windows without WSL is not supported.
1. In the distribution: install the packages listed under [Linux](#linux).
2. Clone this repo into the Linux home (not under `/mnt/`) and run `~/agent-setup/install`, or `install --copy` where links aren't wanted. It asks which tools you use and renames any file in the way to `<name>.bak-<date>` first.
3. Start the agent inside WSL:
   - **Claude desktop app:** start a new session, open the environment selector under the prompt box, pick the distribution under "WSL", and choose the project folder by its Linux path. The app's terminal panel may not be available in WSL sessions: run the commands the agent gives you in a WSL terminal.
   - **VS Code:** connect the window to WSL and open the project by its Linux path. Copilot should then read `~/.copilot` in the WSL home (not documented, not yet tested).
4. Projects live in the Linux home too. A dev server on Windows is only reachable from the test browser with WSL's mirrored networking; one inside WSL, or a remote test site, always is.

Company machines may switch WSL sessions off, and the company's rules on AI tools apply to its code.

## Setting up a project

Once per project. The agent proposes each file; you confirm it.
1. **Standards profile** (`docs/STANDARDS.md`): which standards apply, the proof tools, what doesn't apply and why. In Claude Code every write of this file asks you first; your confirmation is the agreement. If the project's repo must not get these files, list them in `.git/info/exclude`: that keeps them local without touching the repo.
2. **QA settings** (`docs/QA.md`): the test environment, personas and test cases. For a website (`Kind: browser`):
   ```
   - **Kind:** `browser`
   - **Test URL:** `https://sandbox.example.com/`
   - **Pages:** `https://sandbox.example.com/*`
   - **Blocked URLs:** `https://www.example.com/*` `https://api.example.com/*`
   - **Auth:** `sandbox.example.com` `qa-sandbox-auth`
   - **Test accounts:** where they come from; never the values.
   - **Payments:** only in the provider's test mode.
   ```
   For a dev server on this machine, add ``- **Ports:** `3000` `` and use `http://localhost:3000/` in the URLs.
3. **Basic auth password**, if the test site has one: store it as a Podman secret with the content `user:password`, best straight from your password manager's command line, so it never lands in a file:
   ```sh
   <password manager command> | podman secret create qa-sandbox-auth -
   ```
   - **Where it is kept:** Podman's default `file` driver stores it in `~/.local/share/containers/storage/secrets/`, readable only by your user, but not encrypted: root, anyone with your account, and backups of your home can read it. The `pass` driver (`--driver pass`) keeps it GPG-encrypted in the `pass` password store; see `man podman-secret-create`.
   - **During a test:** `qa-container start` reads the secret and pipes it into the container, where it sits in a file in memory, readable only by your user, until the container is removed. It never appears in a command line, an image or a report, and the tester never sees it. Chromium sends it only to the host in `Auth:`.
   - If you created it from a file, delete the file afterwards.
4. **Check:** `~/agent-setup/skills/qa/qa-container check` in the project lists what is ready and what is missing, each problem with its fix. Repeat until it says "Ready."
5. **First test run:** only the home page and a few typical pages, to see which outside hosts the site contacts. Then decide on the blocked URLs.

### Which URLs the test browser reaches

- **Pages:** pages open only there: typed URLs, link clicks, form results, redirects, new tabs. Anything else shows "blocked".
- **Everything a page loads** (scripts, styles, images, fonts, API calls, embedded frames) comes from anywhere, except:
- **Blocked URLs:** never loaded, page or resource. Put at least the live site and its services there; analytics and tracking too if test visits must not count.
- **Patterns:** `https://sandbox.example.com/*` covers every path on that host, over https, on the standard port. `https://*.example.com/*` covers every subdomain but not `example.com` itself. Another port needs `:*`.
- **Strict form:** `Allowed URLs:` instead of the two lines allows those URLs only, pages and resources alike. It suits a site that loads nothing from other hosts.
- **Basic auth** is answered only for the host in `Auth:`; the tester never sees that password.
- **A payment page on the provider's own site** (not embedded) needs its test host in `Pages:`, or checkout tests stop there.

## A change, step by step

| Step | You | Agent |
|---|---|---|
| 1 | Describe the change, e.g. "The email field in the newsletter form needs a label." | Reads the standards profile and QA.md; says what is missing, such as uninstalled proof tools. |
| 2 | Answer "OK", or add, drop or change criteria. | Shows the acceptance criteria with IDs and proofs, and the test level. Builds nothing before your OK. |
| 3 | | Builds the change and runs the proof tools. |
| 4 | | For larger changes and risky areas: runs the reviews. |
| 5 | Deploy the change where the test URL points (or start the dev server outside the agent's sandbox), connect the VPN if needed, and say when it is live. | Waits; never tests a site without the change. |
| 6 | Run `qa-container start` in a terminal (it needs the agent's sandbox off). | Gives you the command, then starts the tester with the criteria and pages. |
| 7 | Optional: watch `qa/reports/media/` fill up, one screenshot per finished criterion. | Saves the tester's report in `qa/reports/`. |
| 8 | Decide on each finding: fix now, fix later, accept, or drop (bugs); do now, do later, or reject (changes). | Lists the new findings with type, severity, size and a recommendation. Bugs this change caused are fixed without asking. |
| 9 | After fixes: deploy again and say so. | Re-tests the failed cases plus a short regression. |
| 10 | Run `qa-container stop`, then commit. | Reports what was tested, what is open, and where the report is. |

### Steering
- "skip QA" or "full QA": changes the test level.
- "only test criterion 2": a quick re-test.
- "full run": all test cases without a change, e.g. before a release. The agent suggests one when it is due.
- "add `https://…/*` to Blocked URLs": after reading the outside hosts in a report.

## Commands

All run in the project folder, outside the agent's command sandbox. The paths point into the repo, so they work for every tool and install mode.
- `~/agent-setup/skills/qa/qa-container check`: what the test environment needs and what is missing; changes nothing.
- `~/agent-setup/skills/qa/qa-container start`: checks, builds the test image if needed and starts a fresh test container.
- `~/agent-setup/skills/qa/qa-container stop`: removes the container once the run's report is saved; `stop -force` for a run stopped before anything was tested.
- `~/agent-setup/skills/standards/standards find WORD...` and `show ID`: look up a standard's text.
- `~/agent-setup/skills/standards/standards tools`: proof tools the project names that are not installed, with install lines.

## Habits

- **Test data only:** pages can send what the tester types to outside services.
- **Outside hosts:** each web test report lists them, loaded or blocked; add what must not be reached to `Blocked URLs:`.
- **When the setup itself is wrong:** the session in that project drafts an issue for the setup repo it belongs to and files it with `gh` (GitHub CLI) after your yes; a session in this repo works through the open issues.

## Limits

- Tests run headless: a screen reader pass stays a check by hand.
- Test sites whose certificate comes from an internal certificate authority are not supported yet: every page would show a certificate error.
- Rootless Podman can't run inside Claude Code's Bash sandbox, so `qa-container` commands are yours to run.
- macOS, Docker instead of Podman, and Windows without WSL are not supported.
