# Standards

Which standards this repo follows while it is designed, built, reviewed and tested (standards skill). Plans, code reviews and test reports cite their IDs; `standards list` shows the sources.

## Applies
- **CLI (`install`, `check`, `mcp/generate`, the scripts and skill tools):** clig.dev, POSIX Utility Syntax Guidelines.
- **Files:** XDG Base Directory Specification, for where scripts read and write their own data. The agent tools' folders (`~/.claude`, `~/.copilot`) are fixed by those tools.
- **Accessibility (terminal output):** `wcag:1.4.1` (color never alone).
- **Security (all scripts):** CWE: `cwe:CWE-78` and `cwe:CWE-77` (scripts run commands), `cwe:CWE-22` (paths from arguments and configs), `cwe:CWE-20` (input from files, arguments and hook JSON), `cwe:CWE-200` (no secrets in files, logs or output), `cwe:CWE-367` and `cwe:CWE-732` (install writes links and files into the home folder).

## Proof tools
- `gitleaks`: `gitleaks git --redact` finds secrets (`cwe:CWE-200`); `git` and `dir` came in gitleaks 8.19, and with an older one `./check` scans with `gitleaks detect --no-git`. Install: `sudo pacman -S gitleaks` or `sudo apt install gitleaks` (system-wide)
- `shellcheck`: `shellcheck FILE...` checks shell scripts (`cwe:CWE-78`). Install: `sudo pacman -S shellcheck` or `sudo apt install shellcheck` (system-wide)
- `shfmt`: `shfmt -d FILE...` checks shell formatting. Install: `sudo pacman -S shfmt` or `sudo apt install shfmt` (system-wide)
- `ruff`: `ruff check` and `ruff format --check` check Python. Install: `sudo pacman -S ruff` (system-wide); where the distribution has no `ruff` package, `sudo apt install pipx` and then `pipx install ruff` (into `~/.local/bin`)
- Tests: `python3 -m unittest` in `tests/`. `./check` runs them plus the MCP check, link-check and the linters above.
- Install: tried into a temporary HOME for each tool and mode; the Copilot adapter is checked against GitHub's docs only, not in Copilot.

## Not applicable
- The rest of WCAG: no interface besides plain terminal text.
- Web sources (ARIA APG, ASVS): the qa browser container tests other projects' sites; this repo serves no web app.
- The qa process (no `docs/QA.md`): the scripts are covered by unit tests and temp-HOME installs.
