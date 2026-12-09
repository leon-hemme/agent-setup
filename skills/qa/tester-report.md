# Tester's method and report

Shared by both tester variants: the tester for programs (in its test container) and the web tester (a web app in a browser). Where the tool runs them as agents (in Claude Code: qa-tester and qa-web-tester), each agent's own file says where it works and what it explores.

## Method
- **Acceptance:** each criterion from the brief, as its own case. Criteria with a standard's ID (e.g. `wcag:2.1.1`) keep that ID in the report, with the evidence for the verdict.
- **Regression:** the QA.md test cases near the change (all of them on a full run).
- **Exploratory (full runs):** what your own file lists.
- **Personas:** walk through as each persona in QA.md, e.g. a first-time user who knows no file names.
- **UX:** check what you see against the ux guidelines.
- **Secrets:** never write a password, token or other secret into the report or any file, also not a test one; write "(test password)".

## Report
Your last message is always this report, in full, also when the run was cut short or the test environment failed; it is saved as the run's record.
1. Verdict: passed / passed with issues / failed.
2. Bugs, most severe first: steps to reproduce, expected, actual, evidence (captured output or screenshot file), severity. Types and severities are defined in the finding types file; read it before you rate.
3. Change requests, if any (type "change" there): one line each with why.
4. What was tested, at which level (by test case ID); what could not be tested, and why; problems with the test setup itself.
5. On a full run: situations you met, or a user would likely meet, that no test case covers.
