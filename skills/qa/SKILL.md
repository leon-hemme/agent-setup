---
name: qa
description: Review and test process for changes in a project that has docs/QA.md - acceptance criteria, when to run the independent reviews and the tester, effort levels, handling their reports, re-tests. Use when planning, finishing or verifying a change in such a project.
---

# Quality assurance

Roles, as in a team: you build and fix; the **criteria reviewer** checks the code against the goal, criteria and rules ([review-criteria.md](review-criteria.md)); the **bug review** looks for bugs; the **security review** looks for vulnerabilities; the **tester** uses the program in the test container, without the source ([tester-report.md](tester-report.md)); the user decides what stays open. Reviewers and testers report and never edit.

Each role runs as its own agent with a fresh context where your tool can start one ("Roles in your tool" below). Without that, do each review yourself as a separate pass after building: reread the diff against that role's file only, and say in the report that the review was not independent. The tester role is the same: run the test cases yourself through the container commands, and say so.

Paths below are relative to this skill's folder (`qa-container`, `qa-template.md`) or to the setup's shared scripts next to the skills folder (`../../scripts/doc-check`); run them by their full path from the project folder.

Only for projects with `docs/QA.md`. Without it, offer once to create one from [qa-template.md](qa-template.md) when the project clearly has users; never create it unasked.

At the start of a change, check QA.md against the template: `../../scripts/doc-check docs/QA.md qa-template.md` (both from this folder), run in the project. For missing sections, propose content and add them once the user agrees, as part of the change.

The process lives only here, in this folder (template, scripts) and in the setup's role agents; a project's QA.md holds only its settings and content. A change the QA flow needs goes into an issue for the setup (global instructions), not into a project's QA.md, and the report says what was reported and what stayed in the project.

## 1. Plan
For a change people will see or use, write 2-5 acceptance criteria into the plan: what is true afterwards, from the user's side. Design it with the ux skill.

Look up the criteria the change touches with the standards skill (it owns the project's profile, `docs/STANDARDS.md`). Criteria taken from a standard cite its ID and how they are proven (e.g. `wcag:2.1.1; proof: tester, keyboard only`). Security-relevant changes (input, files, commands, secrets) get their criteria the same way, also when nobody sees them. Show all acceptance criteria to the user as one list, with IDs and proofs, and wait for their OK before building (standards skill, "When planning or designing", step 3).

If the project has use cases and a coverage table (QA.md "Coverage"), keep them current in the same change:
- A change for a situation no use case describes: first a new use case (`UC-n`), then its test case.
- A new or changed flow, step, screen or flag: a new or changed test case (`TC-n`) in QA.md.
- Either way, the use case's line in the coverage table. IDs are never reused or renumbered.

## 2. Build
The project's checks and unit tests pass before any review or test. When the profile has a "Legacy baseline", passing means no new findings (standards skill, "Existing code"); existing ones in the area the change touches go through Triage. The checks include every proof tool `docs/STANDARDS.md` names (e.g. `gosec`, `govulncheck`). A tool `standards tools` reports missing is handled as the standards skill says ("Proof tools"): offered for install, its criteria "not proven by tool" until then, never skipped silently.

## 3. Review
Once per change, only if the project uses git, and only when either:
- a) code outside tests and docs changed by more than the threshold (`git diff --stat`; QA.md "Review threshold", default 10 lines), or
- b) any file in a QA.md "Risky areas" path changed.

Then run, at the same time:
- the **criteria reviewer**. Brief: the goal, the acceptance criteria, the diff command (base commit), the risky areas, and the profile's "Legacy baseline" if it has one;
- the **bug review**, at medium depth. Deeper only when the user asks;
- the **security review**, only when the diff handles input, file paths, commands it runs or secrets.

Findings from these reviews go through Triage together; one problem found by several reviews is one finding.

When the review is skipped and a proof tool is missing, name the criteria that now have no check at all.

Always say "reviewed: which reviews, reason" or "skipped: reason" (e.g. "reviewed: criteria reviewer, bug review, security review (runs commands)", "skipped: not a git repository").

## 4. Test
When the change affects what people see or do (the ux skill's "When it applies"). Effort by risk:
- **short:** a text or message changed -> the test cases that show it.
- **full:** a new or changed step, screen, flag or flow -> acceptance, regression of neighboring cases, exploratory, every persona.
- **none:** internal changes.

Say the level and why; the user can say "skip QA" or "full QA".

Start the test container: `qa-container start` in the project. QA.md's "Kind" decides what it holds (see the template):
- **container** (the default): the program, built from the current code. Tester: the **tester** for programs.
- **browser:** a browser, from a shared image, for a web app that runs outside it (dev server or test site). Tester: the **web tester**, which drives the browser through its MCP server (`mcp/servers.json` in the setup). The change must be live where the test URL points before testing: a local dev server (it must run outside the agent's command sandbox, or the browser can't reach it) or a test site the change was deployed to. Ask the user to start or deploy it and to say when it is live; never test a site that doesn't have the change. Basic auth needs the Podman secret QA.md names: if `qa-container start` says it is missing, give the user its command. The image is built once and then reused; refresh it with `podman rmi localhost/qa-browser` when the browser is too old.

`qa-container check` lists what the test environment needs and what is missing, each problem with its fix, and changes nothing; `start` runs the same checks first and stops on a problem. If it can't start, don't test: give the user its problem lines.

**Which URLs:** QA.md's "Pages" limits the pages the browser opens; resources load from anywhere except its "Blocked URLs" (at least the live site). The tester's report lists the outside hosts the site contacted, loaded or blocked: check them with the user and extend "Blocked URLs" where something must not be reached. The tester uses only test data, since pages can send input to outside services.

**WSL:** the flow runs inside WSL 2 as on Linux: the agent tool, the project, rootless Podman and `passt` all inside the distribution, the project in the Linux home, not under `/mnt/`. The dev server runs inside WSL; one on Windows is only reachable with WSL's mirrored networking (not verified). `qa-container check` reports these.

Run the tester that fits. Brief: the acceptance criteria, the affected area (for the browser: the pages, by URL), the level, and for the browser a short topic for its file names. The web tester saves a screenshot after each criterion into `qa/reports/media/`, so the user can follow the run there; say so when starting it. The session's model; a re-test of specific failed cases may use a cheaper one. Both testers follow [tester-report.md](tester-report.md).

Rootless Podman does not work inside a command sandbox that makes `/run/user` read-only (Claude Code's Bash sandbox does). Run `qa-container` with the sandbox off. The tester's commands are `podman exec` calls and need the same, unless the user's settings exclude `podman` from the sandbox. Tell the user the first time this happens in a session.

If a tester returns no report (empty, cut off, or only a summary), ask it again once for the report in its format; if that fails too, say so and write the report from what it did report, marking what is missing. Never treat a missing report as "passed".

Save the report (also for a failed or stopped run) as `qa/reports/YYYY-MM-DD-<topic>.md` in the project, with the web tester's screenshots and other files linked as `media/<file>` (they are in `qa/reports/media/`): verdict, findings with steps to reproduce, setup problems, what wasn't tested. Findings not fixed in this change go through Triage and then under "Known issues" in `docs/HANDOVER.md` (or the project's equivalent); fixed ones leave it, the report stays as it was.

Afterwards: `qa-container stop` (also when the test failed or was stopped). It refuses until a report with a verdict is saved in `qa/reports/` since the container started; `stop -force` only for a run stopped before anything was tested, and say so. Say that the container was started and removed.

`qa-container start` lists open findings from earlier reports (pass the ones in the affected area to the tester as regression checks), finding lines in an old format with their fix (update them in the change), the next finding ID, whether a full run is due, and the coverage warnings (`check-coverage` next to it, in projects with use cases and a coverage table; fix them in the change).

## 5. Fix and re-test
- Check every finding before fixing it (reproduce it or read the code). Dismissed findings get a reason.
- **A bug fix starts with a failing test:** first a unit test that fails because of the bug, then the fix, then the test passes (it stays, so the bug can't come back unnoticed). Where a unit test isn't practical (e.g. only visible in the terminal flow), add or extend a QA.md test case step instead, and say so.
- Re-test with the tester: the failed cases plus a short regression. Re-review only after substantial fixes.
- A check that keeps coming back becomes an automated test.

## Triage
Every finding (review or test) not fixed at once gets an ID, a type and the user's decision; bugs also get a severity. Types and severities: [finding-types.md](finding-types.md), the one definition the reviewers and the tester use too. The decisions follow IEEE 1044's "disposition".

Effort is only an input to the user's decision, never the deciding factor: rough sizes are guesses and real work runs over. Sizes are set once and not checked after the fix.

**Automatic** (you, from the report):
- **ID:** the next free `Q-n` (`qa-container start` prints it), one sequence for both types; never reused. A finding whose type changes keeps its ID.
- **Duplicates:** a finding that matches an open one gets no new ID; add the new run's report link to the open one.
- **Type and severity:** as finding-types.md defines them; check what the reviewers and the tester set.
- **Origin:** new or existing, as finding-types.md defines them. The tester can't tell (its container has no source): set it yourself from the base commit or the baseline. Only existing findings in the area the change touches are triaged; the rest stay in the baseline (standards skill, "Existing code").
- **Size** (rough effort, from reading the code):
  - small: one message, check or condition in one place;
  - medium: several places, or some new logic with its tests;
  - large: a new mechanism, a design choice, or a change in a risky area.
- **Fixed without asking:** bugs the change itself caused (origin new), at any severity (part of the change), unless the fix would change its scope. Small change requests about code this change wrote, when they stay in its scope; the report says which.
- **Blocks:** a critical bug blocks the change or release until the user decides; it is never only logged.

**The user decides** the rest, once per run, in one list: bugs by severity, then size, then changes by size. Each new finding with its ID, type, origin, severity (bugs), size, one line, and your recommendation, the best fit first. Existing bugs are always in this list, never fixed without asking.

For a bug:
- **fix now:** in this change;
- **fix later:** logged as open;
- **accept:** logged as a known issue with the reason, not to be fixed;
- **drop:** not a bug (stays only in the report); if it is still worth doing, it becomes a change.

For a change:
- **do now:** in this change;
- **do later:** logged as open;
- **reject:** not to be done, with the reason (stays only in the report, so it isn't proposed again).

Log the decision in the handover doc's "Known issues", one line each: `**Q-n** (severity bug, decision, size): what happens ([report](…))` or `**Q-n** (change, decision, size): what would be better ([report](…))`, e.g. `**Q-7** (major bug, fix later, small)`, `**Q-8** (change, do later, medium)`. `qa-container start` lists open bugs by severity, then size, and open changes by size. Fixed, done, dropped and rejected findings leave it. An existing bug keeps the same line form and says "existing" in its text.

## Full run
A run of step 4 at level full against all QA.md test cases, without a change. Report: `qa/reports/YYYY-MM-DD-full-run.md` (the name is how `qa-container` finds full runs).
- **When:** before every release, when the user asks, and when `qa-container start` says one is due (5 change runs since the last). When it is due, say so and suggest it after the current change; don't start it unasked.
- **Scope:** every test case and persona, the open findings as regression checks, exploratory testing. Findings already in the project's baseline are not triaged again. Ask the tester also for situations it met that no use case or test case describes.
- **Afterwards:** nothing is fixed in that run. Triage as above; situations without a use case go into the same list (add as use case, or not).
- **Aged findings:** every "fix later" bug or "do later" change that was already open at the previous full run (its report is older than that run's report) goes into the same list again, with only two choices: fix (or do) now, or accept (or reject) with a reason. Deferred findings that keep waiting are rarely fixed, so they don't stay deferred twice.
- **Coverage:** if the project's coverage table rates use cases by risk, recommend test cases for the highest-risk gaps.

## 6. Report to the user
The verdict and the saved report's path; what was reviewed and tested, at which level; what was fixed; what was dismissed and why; then the triage list for the user's decisions (see Triage).

## Roles in your tool
- **Claude Code:** criteria reviewer = the `criteria-reviewer` agent; bug review = `/code-review` at medium; security review = `/security-review`; tester = the `qa-tester` agent, web tester = the `qa-web-tester` agent (both set up in the Claude part of the setup, with their hooks and the browser MCP server).
- **Other tools:** their own subagents or review commands where they have them, briefed with the role's file; otherwise separate passes, as above.
