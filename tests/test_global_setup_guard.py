"""Tests for claude/hooks/global-setup-guard.py: edits to the setup only from its repo.

Run from this folder: python3 -m unittest
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "claude" / "hooks" / "global-setup-guard.py"


def run(file_path, cwd, config=None):
    env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/")}
    if config:
        env["XDG_CONFIG_HOME"] = config
    data = {"tool_input": {"file_path": str(file_path)}, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.outside = tempfile.mkdtemp()

    def test_blocks_edit_from_other_project(self):
        r = run(REPO / "skills" / "qa" / "SKILL.md", self.outside)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ISSUE_TEMPLATE", r.stderr)

    def test_allows_edit_from_the_repo(self):
        r = run(REPO / "skills" / "qa" / "SKILL.md", REPO)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_blocks_old_inbox_from_other_project(self):
        r = run(REPO / "INBOX.md", self.outside)
        self.assertEqual(r.returncode, 2)

    def test_ignores_files_outside_the_setup(self):
        r = run(Path(self.outside) / "x.md", self.outside)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_blocks_through_a_link(self):
        link = Path(self.outside) / "link.md"
        link.symlink_to(REPO / "instructions.md")
        r = run(link, self.outside)
        self.assertEqual(r.returncode, 2)

    def layer(self):
        layer = Path(tempfile.mkdtemp())
        (layer / "skills").mkdir()
        config = Path(tempfile.mkdtemp())
        (config / "agent-setup").mkdir()
        (config / "agent-setup" / "extra").write_text(f"# layers\n\nrelative\n/missing\n{layer}\n")
        return layer / "skills" / "x.md", str(config)

    def test_blocks_edit_of_a_layer_from_other_project(self):
        target, config = self.layer()
        r = run(target, self.outside, config)
        self.assertEqual(r.returncode, 2)
        self.assertIn("or its extra folders", r.stderr)

    def test_allows_edit_of_a_layer_from_the_repo_and_the_layer(self):
        target, config = self.layer()
        for cwd in (REPO, target.parent.parent):
            r = run(target, cwd, config)
            self.assertEqual(r.returncode, 0, r.stderr)
        r = run(REPO / "skills" / "qa" / "SKILL.md", target.parent.parent, config)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
