# Colors

Three layers: **roles** (what a color means; the same everywhere) are the base, a **scheme** (the user's preferred colors) fills them in, and **apps** only ever use roles. Changing the scheme changes the colors, never the meanings. This holds for every medium: terminal, desktop, web, docs.

## 1. Roles

The table below is the one place where roles are defined: the scripts in this setup and the [colors](colors) tool read it. Keep its columns and the role names as they are; a new meaning needs a reason and is added here first.

- **Layer:** `base` roles are enough for terminal apps; `extended` roles add what desktop, web and editors need.
- **Kind:** sets the contrast a scheme must reach (section 2): `status`, `accent` and `text` are text colors; `background` roles are what text sits on; `border` roles are lines (only `outline` has a minimum, see section 2).
- **Mark:** what shows the meaning without color. Every `status` role has one.
- **Terminal:** which of the terminal's 16 colors carries the role; `default` is the terminal's own foreground or background, `-` means terminal apps don't use the role.

| Role | Layer | Kind | Means | Mark | Terminal |
|---|---|---|---|---|---|
| error | base | status | failed, critical, danger, can't go on | ✗ | red |
| warning | base | status | needs attention, something to do, open | ◐ | yellow |
| success | base | status | done, OK, verified | ✓ | green |
| info | base | status | new, waiting, in progress, a step done with the next one pending | ● | blue |
| accent | base | accent | focus, selection, "you are here", keys to press, default answers; never a status | - | magenta |
| text | base | text | normal text | - | default |
| muted | base | text | secondary text, hints, inactive, disabled | - | default |
| background | base | background | the base everything sits on | - | default |
| surface | extended | background | raised areas: panels, popups, inputs, status bars | - | - |
| raised | extended | background | areas on a surface: tooltips, dialogs | - | - |
| selection | extended | background | selected text or items | - | - |
| current | extended | background | the current line or row | - | - |
| border | extended | border | decoration only: separators, frames that identify nothing | - | - |
| outline | extended | border | boundaries that identify a component: inputs, buttons, focus rings | - | - |
| added | extended | status | added content, e.g. in a diff | + | - |
| removed | extended | status | removed content | − | - |
| changed | extended | status | changed content | ~ | - |

**Hover** is not a role color: interactive things under the pointer or focus get a light overlay on what's below (a scheme sets its color and strength), and show their label in `text` while hovered.

The terminal colors follow the common convention (red, yellow, green, blue, magenta); cyan has none, so no role uses it.

## 2. Rules

- **One meaning per color, everywhere.** A color that means "warning" in one app never means "focus" in another.
- **Never color alone.** Every role color comes with a mark, word or shape (the Mark column). Red and green are never the only difference: they are the pair most often confused with color blindness.
- **Contrast:** `status`, `accent` and `text` roles at least 4.5:1 on every `background` role; `text` also under the hover overlay on each of them (`wcag:1.4.3`). `outline` at least 3:1 on every `background` role (`wcag:1.4.11`); `border` has no minimum, so a line that identifies a component uses `outline`, never `border`.
- **Status beats emphasis:** a status color is not used just to make something stand out; use weight, size or the accent.
- **Light and dark:** every scheme needs both, or says which one it covers; roles are checked in each.

## 3. Schemes

A scheme is one TOML file: its palette per variant (e.g. dark and light), which palette color fills each role, and optionally the terminal's 16 colors and the hover overlay. Example and format: [schemes/rose-pine.toml](schemes/rose-pine.toml).

Filling the roles from a scheme:

1. **Per status role, take the scheme's closest color by hue** (red family for error, and so on). Schemes name them differently; go by hue, not name.
2. **Accent:** the color the scheme uses for focus or selection.
3. **Text, muted, backgrounds:** from the scheme's foreground and background shades.
4. **Check:** `colors check SCHEME` computes the contrast of every role in every variant and checks that the terminal colors carry the roles in the table. A role that fails takes the next lighter (on dark) or darker (on light) shade of the same family from the scheme; only if the scheme has none, adjust its lightness.
5. **Check color blindness:** simulate protanopia, deuteranopia and tritanopia (e.g. with a color-blindness simulator) and make sure error, warning and success stay distinguishable; the marks cover the rest.
6. **If a scheme can't pass** after that, fall back to a palette designed for color blindness (Okabe-Ito) for the failing roles, and say so.

**Terminal apps** use only the terminal's 16 colors from the Terminal column, never fixed color numbers or hex, so the user's terminal colors fill the roles. Bright black and the faint attribute are too faint in many schemes; use them only for borders, if at all. Honor `NO_COLOR`.

**Desktop and web** read the roles from variables generated from the active scheme (`colors export css|json SCHEME`), never hex in each config.

A project that maps meanings to colors itself (its CLAUDE.md) keeps that mapping; don't move it onto these roles.
