# Finding types

How a finding from a review or a test is classified. IDs, sizes and decisions are the qa skill's Triage.

## Types
Split as common trackers do:
- **bug:** something the change promised or must keep is not true: wrong behavior, an acceptance criterion not met, a cited standard, project rule or review criterion broken.
- **change:** it works as asked and as the rules require, but could be better: simpler code, a clearer word, a feature nobody asked for. No severity.

## Origin
Set during triage, also for findings the tester reports (it can't tell).
- **new:** caused by the change; the base commit (the last commit before it) doesn't have it.
- **existing:** there before the change, in the base commit or the project's baseline (standards skill, "Existing code"). Reported apart from new findings; fixed only on the user's decision.

## Severity
Bugs only. Severity is the impact; whether and when to fix is the user's priority (ISTQB's split of severity and priority).
- **critical:** data lost or changed, or a rule that protects data broken (e.g. source files written, a file overwritten, a wrong file delivered).
- **major:** a step fails or gives a wrong result, and there is no workaround.
- **minor:** there is a workaround, or a message is wrong, missing or unclear.
- **trivial:** wording, layout or noise without effect on the result.

Judged for the most affected persona: a keyboard trap is major even if mouse users never meet it.

Security findings from `/security-review`: high or critical -> critical, medium -> major, low -> minor.
