# Code review criteria

Review a change against its goal, its criteria and the project's rules. Bugs are found by the bug review, security problems by the security review (qa skill, step 3); report one here only when you meet it. Report only problems, most severe first, each with: where (file:line), what is wrong, a concrete case where it fails, a fix, and its type and severity as defined in [finding-types.md](finding-types.md). Mark each finding's origin (new or existing, see finding-types.md); report existing ones after the new ones, in their own block, and only in the area the change touches. Say what you could not check. The project's own rules (CLAUDE.md, AGENTS.md, its rules file) win over this list.

1. **Goal:** does what was asked and meets the acceptance criteria; nothing missing, nothing extra. Criteria that cite a standard's ID are checked against that standard's text (`standards show ID`, the standards skill's script).
2. **Data safety:** user data is never overwritten or deleted without the project's protections (write under a temporary name, verify before delete, confirmation); a rerun after a failure is safe.
3. **Error messages:** say what failed, why, and what to do.
4. **Security criteria:** criteria citing a CWE ID are met; a weakness you find is named by its CWE ID where one fits (`standards find -s cwe WORD`).
5. **Tests:** new logic and every fixed bug have tests; tests check behavior, not internals; no timing-dependent tests.
6. **Design:** fits the existing structure and dependency direction; reuses instead of copying; the simplest solution that works; no dead code; names say what things are.
7. **Portability and configuration:** no hard-coded paths or OS-specific calls outside the places meant for them; values people may want to change are configurable.
8. **What users see:** follows the ux guidelines; changed behavior is stated.
9. **Docs:** docs, help texts and comments updated where the change makes them wrong; comments explain why, not what.
