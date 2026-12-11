# Example: one change, from request to report

A worked example of [the change flow](GUIDE.md#a-change-step-by-step) on a website with a remote test site, in Claude Code. Host names, outputs and findings are illustrative; the commands and the order are real.

## Starting point

- The project has its standards profile and a `docs/QA.md` with:
  ```
  - **Kind:** `browser`
  - **Test URL:** `https://sandbox.example.com/`
  - **Pages:** `https://sandbox.example.com/*`
  - **Blocked URLs:** `https://www.example.com/*` `https://api.example.com/*`
  - **Auth:** `sandbox.example.com` `qa-sandbox-auth`
  ```
- The Podman secret `qa-sandbox-auth` exists.
- The session runs in the project folder (in WSL on Windows).

## 1. The request

You:
> The email field in the newsletter form on the start page has no label. Fix it.

## 2. Criteria, before anything is built

Claude looks the criteria up in the standards and shows them:
> Acceptance criteria:
> 1. The email field has a visible label tied to it (`wcag:1.3.1`, `wcag:3.3.2`; proof: qa-web-tester, accessibility tree).
> 2. The form still works by keyboard only (`wcag:2.1.1`; proof: qa-web-tester, keyboard walk).
> 3. An invalid email address shows an error next to the field, in words (`wcag:3.3.1`; proof: qa-web-tester).
>
> Test level: short (a changed screen). OK?

You:
> OK

## 3. Build, checks, review

Claude changes the template, runs the project's proof tools and reports:
> eslint and the unit tests pass; no new findings. Review skipped: 4 lines changed, below the threshold, not in a risky area.

## 4. Deploy

Claude:
> The change has to be live on `https://sandbox.example.com/` before testing. Deploy it and tell me when it's live.

You deploy the branch the usual way, connect the VPN, and answer:
> It's live.

## 5. Start the test browser

Claude runs the command in your terminal (outside the sandbox) after you approve it, or gives it to you to run where it can't:
```sh
~/agent-setup/skills/qa/qa-container start
```
```
Checking the test environment of shop (browser):
✓ Podman 5.6.0, rootless
✓ WSL: the project is in the Linux filesystem
○ WSL networking: mirrored. A dev server inside WSL works; one on Windows may work too (not verified).
✓ pages the browser may open: https://sandbox.example.com/*
✓ never loaded: https://www.example.com/* https://api.example.com/*
✓ pasta is installed
✓ basic auth: secret qa-sandbox-auth for sandbox.example.com
✓ browser image localhost/qa-browser is up to date
Ready.
Browser rules prepared.
Started the browser container qa-shop (Chromium 158.0.8127.107 Arch Linux, network: pasta).
Test URL: https://sandbox.example.com/
Pages: https://sandbox.example.com/*; resources from anywhere except: https://www.example.com/* https://api.example.com/*
Basic auth: answered for sandbox.example.com only.
Screenshots and other files from the run go to qa/reports/media/.
```

You:
> Started.

## 6. The test

Claude starts the tester and says you can follow it in `qa/reports/media/`. Files appear there as the criteria finish: `newsletter-label-c1-pass.png`, `newsletter-label-c2-pass.png`, `newsletter-label-c3-fail.png`.

## 7. Report and decisions

Claude saves `qa/reports/<date>-newsletter-label.md` and shows:
> Verdict: passed with issues. Criteria 1 and 2 pass; criterion 3 fails.
>
> Decisions:
> - **Q-4** (minor bug, new, small): an invalid email address shows only the browser's own bubble, not an error next to the field. Recommendation: fix now, it is part of this change.
> - **Q-5** (minor bug, existing, small): the name field has no `autocomplete` attribute. Recommendation: fix later.
>
> Outside hosts: `fonts.example-cdn.com` loaded, `www.example.com` blocked (link in the footer).

You:
> Q-4 fix now, Q-5 later.

## 8. Fix and re-test

Claude writes a failing test for Q-4, fixes it, and asks you to deploy again. You deploy and say so; Claude re-tests criterion 3 plus a short regression:
> Re-test: criterion 3 passes; criteria 1 and 2 still pass.

## 9. Finish

You run:
```sh
~/agent-setup/skills/qa/qa-container stop
```
```
Removed the test container qa-shop and everything in it.
```

Claude reports what was tested and fixed, notes Q-5 as open in the project's known issues, and names the reports. You review the diff and commit.
