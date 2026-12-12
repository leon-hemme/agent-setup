# Standards

Which standards this project follows while it is designed, built, reviewed and tested (standards skill). Plans, code reviews and test reports cite their IDs; `standards list` shows the sources.

## Applies
- **Accessibility:** e.g. WCAG 2.2 AA (for software applied via WCAG2ICT)
- **CLI:** e.g. clig.dev, POSIX Utility Syntax Guidelines
- **Web UI:** e.g. WAI-ARIA Authoring Practices patterns
- **Files:** e.g. XDG Base Directory Specification
- **Security:** e.g. CWE, the IDs that apply with what they cover, such as `cwe:CWE-22` (paths from input) and `cwe:CWE-78` (runs commands); for web apps and APIs also OWASP ASVS 5.0, level 1
- An area the project needs whose sources are still drafts (`standards list`): named here as "draft, not built", e.g. **Desktop:** freedesktop Desktop Entry Specification (draft, not built)

## Project rules
Optional: rule sets the project defines itself, such as the style and process rules of a platform its output goes to (standards skill, "Project rules"). They win over the sources above. One line per set with its ID prefix, the doc that holds the rules and what they cover, e.g.:
- `wiki:`: `docs/wiki-rules.md`, the wiki's editing guidelines. Saved copies of the original pages: `.sources/wiki/` (gitignored).

## Proof tools
The project's checks that prove them, one line per tool in this form, so `standards tools` can check they are installed (usual ones: the standards skill's `proof-tools.md`):
- `govulncheck`: `govulncheck ./...` checks dependencies for known vulnerabilities. Install: `go install golang.org/x/vuln/cmd/govulncheck@latest` (into `~/go/bin`)

A tool that comes with the toolchain has no install line (e.g. `go vet`). What is checked by hand (e.g. a screen reader pass) goes on a line without a tool name in backticks.

## Legacy baseline
Optional: for projects with existing violations that the proof tools report (standards skill, "Existing code"). Per tool, how its existing findings are kept out of its results (options in the standards skill's `proof-tools.md`), e.g.:
- `gitleaks`: baseline file `qa/baseline/gitleaks.json`, made once with `gitleaks git --report-path qa/baseline/gitleaks.json`, used with `--baseline-path qa/baseline/gitleaks.json`.
- `shellcheck`: no baseline option; its output for the base commit is compared with the change's.
- **Existing violations:** where the list of known ones lives, e.g. the tools' baseline files plus a file for what only reviews or tests found.

## Not applicable
Criteria that don't apply, each with the reason, e.g. `wcag:1.2.x`: no audio or video.
