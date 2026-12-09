# Usual proof tools

Starting points for a profile's "Proof tools", per language, in the line form `standards tools` reads, in the order the standards skill gives (toolchain, then linter, then security checks). Take only what the project's checks run. Install lines name where the tool comes from and where it lands; a tool that comes with the toolchain has none.

## Go
- `go vet`: `go vet ./...` checks common mistakes. Comes with Go.
- `staticcheck`: `staticcheck ./...` checks bugs and simplifications. Install: `go install honnef.co/go/tools/cmd/staticcheck@latest` (into `~/go/bin`)
- `gosec`: `gosec ./...` proves CWE criteria in the code (e.g. `cwe:CWE-22`, `cwe:CWE-78`). Install: `go install github.com/securego/gosec/v2/cmd/gosec@latest` (into `~/go/bin`)
- `govulncheck`: `govulncheck ./...` checks dependencies for known vulnerabilities. Install: `go install golang.org/x/vuln/cmd/govulncheck@latest` (into `~/go/bin`)

In the Bash sandbox the Go build cache (`~/.cache/go-build`) is read-only: run builds and tests with `GOCACHE` set to a folder under `$TMPDIR`.

## Python
- `ruff`: `ruff check` and `ruff format --check` check lint and formatting. Install: the distribution's `ruff` package (system-wide), or, with pipx from the distribution's package (`python-pipx` or `pipx`), `pipx install ruff` (into `~/.local/bin`)

## Shell
- `shellcheck`: `shellcheck FILE...` checks quoting, injection and portability. Install: the distribution's `shellcheck` package (system-wide)
- `shfmt`: `shfmt -d FILE...` checks formatting. Install: the distribution's `shfmt` package (system-wide)

## Web (JavaScript, TypeScript, CSS)
Project-local tools land in the project's `node_modules/.bin`, which `standards tools` also looks in.
- `eslint`: `npx eslint .` checks code; with the `use-baseline` rules of `@eslint/css` (CSS) and `eslint-plugin-baseline-js` (JavaScript) it checks that web features are Baseline, and with `eslint-plugin-compat` that they work in the project's browser targets (Browserslist). Install: `npm install --save-dev eslint @eslint/css eslint-plugin-baseline-js eslint-plugin-compat` (into the project's `node_modules`)
- `playwright`: `npx playwright test` runs browser tests; with `@axe-core/playwright` they check WCAG rules on the rendered pages (`wcag:...`). Install: `npm install --save-dev @playwright/test @axe-core/playwright` (into the project's `node_modules`), then `npx playwright install chromium` (browser into `~/.cache/ms-playwright`)
- `npm audit`: `npm audit` checks dependencies for known vulnerabilities. Comes with npm.
- `semgrep`: `semgrep scan --config auto` checks code for security weaknesses (CWE and OWASP rules). Install: pipx from the distribution's package (`python-pipx` or `pipx`, system-wide), then `pipx install semgrep` (into `~/.local/bin`)

## Baseline options (legacy code)
How each tool keeps existing findings out of its results, for a profile's "Legacy baseline" (standards skill, "Existing code"). Options marked "not checked" weren't available to check against an installed version: run the command given before using them.
- `semgrep`: `semgrep scan --baseline-commit COMMIT` reports only findings the base commit doesn't have. Not checked: `semgrep scan --help | grep -A2 baseline-commit`
- `eslint`: bulk suppressions: `npx eslint --suppress-all` records the existing findings in `eslint-suppressions.json`; later runs report only new ones. Not checked: `npx eslint --help | grep -i suppress`
- `gitleaks`: `gitleaks git --report-path FILE` once, then `--baseline-path FILE` on every run.
- `ruff`: `ruff check --add-noqa` marks every existing finding with a `# noqa` comment in the code, once; this touches many files, so agree on it with the project's owners first. Otherwise compare as below.
- Tools without a baseline option (`shellcheck`, `shfmt`, `npm audit`, axe in Playwright tests): compare their output for the base commit with the change's, matching findings by rule and place, not line number. The base commit's output comes from a separate checkout (`git worktree add DIR COMMIT`; in the Bash sandbox this fails, so the user runs it) or from the project's CI run for that commit.

## Any repository
- `gitleaks`: `gitleaks git` finds committed secrets (`cwe:CWE-200`); `git` came in gitleaks 8.19, before that it is `gitleaks detect`. Install: the distribution's `gitleaks` package (system-wide)
- `pre-commit`: `pre-commit run --all-files` runs the checks in `.pre-commit-config.yaml`; after `pre-commit install` they run on each commit. Template: [pre-commit/](pre-commit/) (standards skill, "Proof tools"). Install: the distribution's `pre-commit` package (system-wide)
- `commitlint`: `npx commitlint --from HEAD~1` checks commit messages against Conventional Commits, where a project uses them. Install: `npm install --save-dev @commitlint/cli @commitlint/config-conventional` (into the project's `node_modules`)
