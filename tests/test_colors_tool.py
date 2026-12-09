"""Tests for skills/ux/colors: the roles table, scheme checks, exports and errors.

Run from this folder: python3 -m unittest
"""

import json
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "skills" / "ux" / "colors"
ROSE_PINE = REPO / "skills" / "ux" / "schemes" / "rose-pine.toml"

loader = SourceFileLoader("colors_tool", str(TOOL))
colors = module_from_spec(spec_from_loader("colors_tool", loader))
loader.exec_module(colors)

PASSING = """\
name = "Test"

[variants.dark]
dark = true

[variants.dark.palette]
bg = "#000000"
fg = "#ffffff"
red = "#ff5555"
yellow = "#ffff55"
green = "#55ff55"
blue = "#8888ff"
violet = "#cc88ff"
gray = "#999999"
line = "#777777"

[roles]
background = "bg"
text = "fg"
muted = "gray"
error = "red"
warning = "yellow"
success = "green"
info = "blue"
accent = "violet"
border = "line"

[terminal]
red = "red"
yellow = "yellow"
green = "green"
blue = "blue"
magenta = "violet"
"""


def run(*args):
    return subprocess.run(
        [sys.executable, str(TOOL), *args], capture_output=True, text=True, check=False
    )


class ToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scheme(self, text):
        path = self.dir / "s.toml"
        path.write_text(text)
        return str(path)

    # --- roles table

    def test_roles_table_is_complete(self):
        roles = colors.read_roles()
        self.assertEqual(colors.table_problems(roles), [])
        for name in ("error", "warning", "success", "info", "accent", "text", "background"):
            self.assertEqual(roles[name]["layer"], "base", name)
        self.assertEqual(roles["accent"]["terminal"], "magenta")
        self.assertEqual(roles["warning"]["terminal"], "yellow")

    def test_status_role_without_mark_is_a_problem(self):
        roles = colors.read_roles()
        roles["error"]["mark"] = "-"
        self.assertIn(
            "role error: a status role needs a mark, so color is never alone.",
            colors.table_problems(roles),
        )

    # --- help and usage

    def test_help(self):
        for flag in ("-h", "--help"):
            r = run(flag)
            self.assertEqual(r.returncode, 0)
            self.assertIn("usage: colors check SCHEME", r.stdout)
            self.assertIn("exit status", r.stdout)

    def test_no_arguments_prints_short_help(self):
        r = run()
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage: colors check SCHEME", r.stderr)
        self.assertIn("Run 'colors --help' for more.", r.stderr)
        self.assertNotIn("exit status", r.stderr)

    # --- check

    def test_rose_pine_passes(self):
        r = run("check", str(ROSE_PINE))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "✓ Rosé Pine (main, moon, dawn): every role passes.\n")

    def test_text_role_below_minimum_fails(self):
        r = run("check", self.scheme(PASSING.replace('red = "#ff5555"', 'red = "#550000"')))
        self.assertEqual(r.returncode, 1)
        self.assertIn("✗ dark: error (red #550000) needs 4.5:1, has 1.", r.stdout)
        self.assertIn("1 problem in Test (dark).", r.stdout)

    def test_ratio_shown_rounded_down(self):
        r = run("check", self.scheme(PASSING.replace('gray = "#999999"', 'gray = "#747474"')))
        self.assertIn("dark: muted (gray #747474) needs 4.5:1, has 4.4:1", r.stdout)

    def test_passing_scheme(self):
        r = run("check", self.scheme(PASSING))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "✓ Test (dark): every role passes.\n")

    def test_border_is_decoration_without_minimum(self):
        r = run("check", self.scheme(PASSING.replace('line = "#777777"', 'line = "#444444"')))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_outline_needs_three_to_one(self):
        text = PASSING.replace('line = "#777777"', 'line = "#444444"')
        text = text.replace('border = "line"', 'border = "line"\noutline = "line"')
        r = run("check", self.scheme(text))
        self.assertEqual(r.returncode, 1)
        self.assertIn("dark: outline (line #444444) needs 3:1", r.stdout)
        self.assertNotIn("border", r.stdout)

    def test_hover_overlay_is_checked_for_text(self):
        text = PASSING + '\n[hover]\ncolor = "fg"\nalpha = 0.6\n'
        r = run("check", self.scheme(text))
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "dark: text (fg #ffffff) needs 4.5:1, has 2.8:1 on hover on background", r.stdout
        )

    def test_hover_overlay_is_not_checked_for_other_roles(self):
        # muted #999999 on the hovered background #333333 is 4.4:1, but only text takes hover
        text = PASSING + '\n[hover]\ncolor = "fg"\nalpha = 0.2\n'
        r = run("check", self.scheme(text))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_terminal_color_must_carry_its_role(self):
        r = run("check", self.scheme(PASSING.replace('magenta = "violet"', 'magenta = "blue"')))
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "dark: terminal magenta is #8888ff, but the accent role (#cc88ff) needs it; "
            'set [terminal] magenta = "violet"',
            r.stdout,
        )

    # --- broken scheme files

    def assert_broken(self, text, *parts):
        r = run("check", self.scheme(text))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        for part in parts:
            self.assertIn(part, r.stderr)

    def test_unknown_palette_color(self):
        self.assert_broken(
            PASSING.replace('error = "red"', 'error = "crimson"'),
            "[roles] error = 'crimson' is not a color in [variants.dark.palette]; use one of",
        )

    def test_invalid_hex(self):
        self.assert_broken(
            PASSING.replace('red = "#ff5555"', 'red = "#ff55"'),
            "[variants.dark.palette] red = '#ff55' is not a color; write it as \"#rrggbb\".",
        )

    def test_missing_base_role(self):
        self.assert_broken(
            PASSING.replace('info = "blue"\n', ""), "[roles] lacks base roles info; add them."
        )

    def test_unknown_role(self):
        self.assert_broken(
            PASSING.replace('info = "blue"', 'info = "blue"\nfocus = "violet"'),
            "[roles] focus is not a role in colors.md",
        )

    def test_invalid_toml(self):
        self.assert_broken("name = ", "s.toml: not valid TOML")

    def test_export_of_broken_scheme_prints_nothing(self):
        path = self.scheme(PASSING.replace('red = "#ff5555"', 'red = "red"'))
        r = run("export", "css", path)
        self.assertEqual((r.returncode, r.stdout), (2, ""))

    # --- export

    def test_export_css(self):
        r = run("export", "css", str(ROSE_PINE), "--variant", "dawn")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--color-warning: #86530e;", r.stdout)
        self.assertIn("--color-background: #faf4ed;", r.stdout)

    def test_export_json_is_formatted(self):
        r = run("export", "json", str(ROSE_PINE))
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["variant"], "main")
        self.assertEqual(data["roles"]["accent"], "#c4a7e7")
        self.assertEqual(data["terminal"]["cyan"], "#ebbcba")
        self.assertIn('\n  "roles": {', r.stdout)

    def test_export_terminal(self):
        r = run("export", "terminal", str(ROSE_PINE), "--variant", "moon")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 16)
        self.assertEqual(lines[1], "red #f197b1")

    def test_unknown_variant(self):
        r = run("export", "css", str(ROSE_PINE), "--variant", "night")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no variant 'night'", r.stderr)
        self.assertIn("use main, moon, dawn.", r.stderr)


if __name__ == "__main__":
    unittest.main()
