---
name: ux
description: User experience guidelines, including accessibility, for anything people see, read or do - UIs, TUIs, terminal output, messages, prompts, errors, colors, themes, desktop configs, web pages and user docs. Use before designing such a change (also a proposal), while making it, and to review or test it. Not for internal code, refactors, tests, build files or developer-only docs.
---

# UX

Everything people see, read or do, accessibility included. WCAG applies to terminal and desktop apps through WCAG2ICT; rules it covers name the criterion (`wcag:...`, text via the standards skill). The rest follows the common guides (sources at the end).

## When it applies
- **Applies:** new or changed screens, output, messages, prompts, errors, keys, flags people type, colors, user docs, and proposals that would change them.
- **Skip:** internal code with no visible effect, refactors, tests, build and CI files, developer docs (code maps, design notes).
- Check only the points the change touches.
- A project's own rules (its CLAUDE.md, AGENTS.md or UX doc) win over this skill.

## Before designing
- Who uses it, and how: first time, from a script, with a screen reader.
- Which states exist (empty, waiting, error, partly done, done), and what each shows.
- How it is reached and left by keyboard, and what the default is.
- Which existing parts it must match: words, keys, marks, colors, layout.
- What can go wrong, what the person then sees, and what they can do.

## Always
- **Nothing surprising.** Every effect is said, including automatic ones (e.g. "removed the unfinished file x"). Success is brief; state changes are named; the current state is easy to see.
- **Consistent by default:** the same word, key, color, mark, spacing and size for the same thing everywhere. When changing one element, check its siblings. Deviate only with a reason, and say it. (`wcag:3.2.4`)
- **Meaning never by color alone:** always a word, mark or shape too. Colors keep one meaning each. (`wcag:1.4.1`)
- **Readable:** text at least 4.5:1 contrast against the background it actually sits on (3:1 only for large text or decoration), including dimmed, hover and selected states. Compute it, don't judge by eye (formula below). Show status with marks or icons rather than making text faint. (`wcag:1.4.3`, `wcag:1.4.11`)
- **Plain words:** no internal terms the user can't know.
- **Counts:** "1 file", "3 files", never "file(s)". Verbs agree ("1 file is", "3 files are"). Headings use the plural.
- **Errors:** what failed, why if known, and as the last line what to do. (`wcag:3.3.1`, `wcag:3.3.3`)

## Interactive UIs (TUI, desktop, web)
- **Visibility of system status** ([Nielsen #1](https://www.nngroup.com/articles/ten-usability-heuristics/)): every interaction gets feedback right away. Show it where the interaction happened (icon, text, value), or as a brief message if the result can't be seen there.
- Everything works by keyboard, and every view can be left by keyboard; keys are shown where they're used; prompts say their default (Enter = the proposal). End of input or Esc never counts as yes. (`wcag:2.1.1`, `wcag:2.1.2`)
- Clickable or focusable things get a visible hover/focus state; non-interactive things get none, so a highlight always means "does something". (`wcag:2.4.7`)
- Hover/focus is a light overlay on the existing background, with the label in the normal text color, so it works on every state color.
- Long content scrolls or pages; nothing important sits outside the visible area without a hint.
- **Every wait shows a spinner or animation**, with what it waits for and, for longer waits, the elapsed time or progress ("3 of 10"). A static "loading…" text is not enough.

## Terminal output and CLIs
- Every app action has a command; every question can be answered with a flag or skipped (scripts, screen readers).
- Waits in a terminal show a spinner too (with what it waits for and the elapsed time); output that isn't a terminal gets no `\r` redraws, spinners or animation: print the message once and lines that stay (e.g. every 10 %).
- Honor `NO_COLOR` and `TERM=dumb`; respect the terminal's own colors (adaptive light/dark).
- Screen readers read the terminal as a stream of lines: offer line-based output (a status command, `--plain`) next to full-screen views; tables stay simple, borders optional.
- Machine-readable output (`--json`) where it helps, without hurting the human output.

## Diagrams in docs
- A flow, a decision or a structure that takes more than a few sentences to follow gets a Mermaid diagram in the Markdown: it stays text, diffs well, and GitHub and GitLab render it.
- The text before it tells the same in words, so nothing is only in the diagram. (`wcag:1.1.1`)
- Flows read top to bottom: paths merge forward instead of looping back; leave out a loop the text already covers.
- Short labels, at most about 18 characters per line (Mermaid wraps longer ones itself); details go into the text.
- Meaning in words (edge labels such as "yes", a word like "(hook)"), never by color or shape alone; no custom colors, so the viewer's theme applies. (`wcag:1.4.1`)
- Render it and look at it before calling it done: `mmdc -i FILE.md -o NAME.png` (mermaid-cli) writes one image per diagram in the file. Where a sandbox keeps its browser from starting, give the user the command and read the images afterwards.

## How to check
- **Contrast:** relative luminance L = 0.2126 R + 0.7152 G + 0.0722 B, each channel c (0-1) linearized as c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)^2.4; ratio = (L1+0.05)/(L2+0.05). For ANSI 256 colors, convert the index to RGB first. Check both light and dark palettes. For a whole scheme, `colors check SCHEME` (in this skill's folder) does this for every role.
- **No color alone:** render without color (`NO_COLOR=1`, or the UI library's ASCII profile) and check that every status still has its word or mark.
- **Non-terminal output:** run with output piped (`| cat`) and look for `\r` and spinner characters.
- **Tests:** where the project has a test suite, add a check there (contrast of the palette, no "(s)", screens without color) so it stays true.
- **By hand, now and then:** a screen reader (Orca on Linux, VoiceOver on macOS, NVDA on Windows) and a color-blindness simulator. Say when something could not be checked (e.g. hover can't be triggered by scripted cursor moves).

## Reporting
Report problems and anything you could not check, each with where and why it matters. Don't list what passed.

## More, only when relevant
- Colors (roles, rules, schemes, the `colors` tool): [colors.md](colors.md). Read it before choosing or changing any color.
- Web pages: [web.md](web.md)

## Sources
- Standards skill: WCAG2ICT, clig.dev, POSIX utility syntax, XDG base directories, with their IDs (`standards find WORD`)
- [Command Line Interface Guidelines](https://clig.dev/)
- [GitHub Primer: CLI accessibility](https://primer.style/accessibility/foundations/cli-accessibility/)
- [PatternFly CLI handbook](https://www.patternfly.org/developer-resources/cli-handbook/)
- [Accessibility of Command Line Interfaces (CHI 2021)](https://dl.acm.org/doi/fullHtml/10.1145/3411764.3445544)
- [NO_COLOR](https://no-color.org/)
- [Nielsen's 10 usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/)
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
