# Web pages (WCAG basics)

- **Contrast:** text 4.5:1, large text (24 px, or 19 px bold) and UI parts (borders of inputs, icons that carry meaning) 3:1, in light and dark themes.
- **Keyboard:** every control reachable with Tab in a sensible order, usable with Enter/Space, with a clearly visible focus ring; no keyboard traps.
- **Structure:** one `h1`, headings in order, landmarks (`header`, `nav`, `main`), lists as lists, tables only for data with header cells.
- **Labels:** every input has a visible label tied to it; buttons and links say what they do ("Delete file", not "Click here"); icon-only buttons get an accessible name.
- **Images:** meaningful images have alt text; decorative ones `alt=""`.
- **Errors in forms:** next to the field, in words, and announced (`aria-live` or focus moved to the summary).
- **Motion:** respect `prefers-reduced-motion`; nothing flashes more than 3 times a second; anything moving for more than 5 s can be paused.
- **Zoom and size:** works at 200 % zoom and 320 px width without horizontal scrolling; text resizes with the user's settings (rem, not fixed px).
- **Language:** `lang` on `html`.
- **Check:** keyboard-only walk-through, a screen reader pass, browser accessibility audit (e.g. Lighthouse or axe in the dev tools).
