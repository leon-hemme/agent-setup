# QA

How this project is reviewed and tested. The process (steps, test levels, triage, full runs, coverage) is the global qa skill; this file holds only the project's settings and content. No process text here: it would drift from the skill.

- **Checks:** where the project's build and test command is (e.g. its AGENTS.md or CLAUDE.md).
- **Findings:** where open findings (bugs and change requests) are logged (e.g. "Known issues" in the handover doc).

## Review
- **Risky areas:** paths where a mistake can lose or damage data, e.g. `internal/store/`
- **Review threshold:** 10 lines (optional)

## Test environment
- **Kind:** `container` (a program, the default) or `browser` (a web app); the lines below are for that kind.

**Container:** a rootless Podman container, fresh for every test run and removed afterwards. It holds what a user gets, not the source: the program in `/qa/bin`, the user docs in `/qa/docs`, this file as `/qa/QA.md`, fixtures in `/qa/fixtures`, a writable `/work`, and, read-only and mounted by `qa-container`, the ux guidelines in `/qa/ux` and the finding types in `/qa/finding-types.md`. Nothing else.
- **Container:** `qa/Containerfile`, in two stages: a build stage gets the project, builds the program (and any fake services) and makes the fixtures; the test stage copies over only those results, the user docs, this file and `qa/setup`, plus the tools the tests need at run time. Downloads happen at image build.
- **User docs:** the files users get and read, e.g. `README.md`; the Containerfile copies exactly these.
- **Setup:** `qa/setup`, run inside the container at start as `/qa/setup`: copies the fixtures into `/work`, writes the test config, starts local fake services.
- **Environment:** what the container sets (home, variables, paths).
- **Network:** none, or what the tests need and why (`Network: none` or `Network: slirp4netns`; read by qa-container).
- **Not inside:** the real data the program would normally use (by kind or config key, not personal paths), so it stays that way.
- **Fixtures:** what test data exists and how it is made.
- **Not testable here:** what needs real hardware, accounts or people.

**Browser:** a rootless Podman container with Chromium, fresh for every test run and removed afterwards, from a shared image (the qa skill's `browser/` folder); the project needs no Containerfile. The app runs outside it: your dev server, or a test site. The qa-web-tester agent drives the browser.
- **Test URL:** where the tests start, e.g. `http://localhost:3000/`
- **Pages:** the URL patterns of the pages the browser may open, each in backticks, e.g. `https://sandbox.shop.example/*`. In the host `*` matches within the host (`https://*.shop.example/*`: every subdomain), in the path anything; another port needs `:*`. Resources a page loads (scripts, images, APIs) may come from anywhere, except:
- **Blocked URLs:** what the browser never loads, at least the live site and its services, e.g. `https://shop.example/*` `https://api.shop.example/*`; optionally analytics and tracking.
- Instead of these two, the strict form **Allowed URLs:** lists everything the browser may reach, pages and resources alike; nothing else is reachable. It suits a site that loads only from its own hosts.
- **Ports:** dev server ports on this machine that the browser reaches as `localhost`, e.g. `3000`. The dev server runs outside the Bash sandbox; `qa-container` makes the browser use the address it listens on (127.0.0.1 or ::1) for `localhost`.
- **Auth:** basic auth, optional: the host and the Podman secret holding `user:password`, e.g. `staging.example.com` `qa-staging-auth`. Never the values.
- **Test accounts:** where they come from (created during the run, the project's seed data); never the values.
- **Payments:** only in the provider's test mode, with its test card numbers.
- **Not testable here:** what needs real hardware, accounts or people (e.g. a screen reader pass).

## Personas
Who uses the program, e.g. first-time user, scripted use, screen reader user.

## Test cases
Per case: an ID (`TC-n`, never reused), name, steps, expected result, and whether it belongs to short runs.

## Coverage
Optional, when the project lists its use cases (`UC-n`): one row per use case with the test cases that cover it, "not testable here: reason", or "not covered yet", and its risk (high, medium, low: how likely a failure is and how much it costs; high where data is at stake). Gaps are closed in order of risk. Every test case appears at least once. `check-coverage` (next to `qa-container`) checks this at `qa-container start`.

## Use cases (`docs/USECASES.md`, optional)
For projects whose users meet many different situations. One line per situation, grouped under headings: `- **UC-n Short name:** what the person has and wants.` IDs are never reused or renumbered. A change for a situation no use case describes adds its use case first, then its test case and its coverage row (qa skill, Plan).

