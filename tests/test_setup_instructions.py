"""Tests for scripts/setup-instructions: tools, files and imports listed, usage and errors.

Run from this folder: python3 -m unittest
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "setup-instructions"


class SetupInstructionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        (self.repo / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, self.repo / "scripts")
        self.targets(
            "tool", "name  Some Tool\nhome  ~/.tool TOOL_HOME\ninstructions MAIN.md rules/\n"
        )
        self.home = self.tmp / "home"
        self.tool = self.home / ".tool"
        self.write(
            "MAIN.md", "@sub/a.md\n@~/shared.md\n\n```\n@fenced.md\n```\ntext @not-an-import.md\n"
        )
        self.write("sub/a.md", "@../MAIN.md\n")
        (self.home / "shared.md").write_text("x\n")
        self.write("rules/b.md", "x\n")
        self.write("rules/skip.txt", "x\n")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.home)}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def targets(self, tool, text):
        (self.repo / tool).mkdir(exist_ok=True)
        (self.repo / tool / "targets").write_text(text)

    def write(self, name, text):
        path = self.tool / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_script(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(self.repo / "scripts" / "setup-instructions"), *args],
            env={**self.env, **(env or {})},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_lists_tools(self):
        r = self.run_script()
        self.assertEqual((r.returncode, r.stdout), (0, "tool\tSome Tool\n"))

    def test_files_with_imports_and_rules(self):
        r = self.run_script("tool")
        self.assertEqual(r.returncode, 0, r.stderr)
        expected = [
            self.tool / "MAIN.md",
            self.tool / "rules/b.md",
            self.tool / "sub/a.md",
            self.home / "shared.md",
        ]
        self.assertEqual(r.stdout.splitlines(), [str(p) for p in expected])
        self.assertEqual(r.stderr, "")

    def test_home_option_and_variable(self):
        other = self.tmp / "other"
        other.mkdir()
        self.assertEqual(
            self.run_script("--home", str(other), "tool").stdout, f"{other / 'MAIN.md'}\n"
        )
        r = self.run_script("tool", env={"TOOL_HOME": str(other)})
        self.assertEqual(r.stdout, f"{other / 'MAIN.md'}\n")

    def test_end_of_options(self):
        self.assertEqual(self.run_script("--", "tool").returncode, 0)
        r = self.run_script("tool", "--home", "x", "extra")
        self.assertEqual(r.returncode, 2)

    def test_help_leads_with_example(self):
        for flag in ("-h", "--help"):
            r = self.run_script(flag)
            self.assertEqual(r.returncode, 0)
            self.assertIn("Examples:", r.stdout)
            self.assertIn("setup-instructions claude", r.stdout)

    def test_unknown_tool_lists_known(self):
        for name in ("nope", "../tool", "scripts"):
            r = self.run_script(name)
            self.assertEqual(r.returncode, 2, name)
            self.assertEqual(r.stdout, "")
            self.assertIn("Known: tool", r.stderr)

    def test_entry_outside_home_refused(self):
        for entry in ("../../etc/passwd", "/etc/passwd", "~/x.md"):
            self.targets("tool", f"home ~/.tool\ninstructions {entry}\n")
            r = self.run_script("tool")
            self.assertEqual(r.returncode, 1, entry)
            self.assertIn("outside the home folder", r.stderr)
            self.assertEqual(r.stdout, "")

    def test_missing_instructions_line(self):
        self.targets("tool", "home ~/.tool\n")
        r = self.run_script("tool")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no 'home' or 'instructions' line", r.stderr)

    def test_real_targets_have_instructions(self):
        repo = SCRIPT.parent.parent
        for targets in repo.glob("*/targets"):
            self.assertIn("\ninstructions ", targets.read_text(), targets)


if __name__ == "__main__":
    unittest.main()
