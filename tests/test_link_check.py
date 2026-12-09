"""Tests for 'link-check': relative links and #anchors in Markdown files.

Run from this folder: python3 -m unittest
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).parent / ".." / "scripts" / "link-check").resolve()

TARGET = """# Target

## Install steps
## Look and behavior
## Install steps
<a id="custom"></a>
"""


def run(cwd, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True, check=False
    )


class LinkCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "target.md").write_text(TARGET)
        (self.root / "folder").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text, name="README.md"):
        (self.root / name).write_text(text)

    def test_working_links(self):
        self.write(
            "# Top\n"
            "[a](docs/target.md) [b](docs/target.md#install-steps) [c](docs/target.md#install-steps-1)\n"
            "[d](docs/target.md#look-and-behavior) [e](docs/target.md#custom) [f](folder)\n"
            "[g](https://example.com/missing) [h](mailto:x@example.com) [i](#top)\n"
            "![img](docs/target.md)\n"
        )
        result = run(self.root, "README.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 file checked, all links work.", result.stdout)

    def test_broken_links(self):
        self.write(
            "# Top\n"
            "[a](missing.md)\n"
            "[b](docs/target.md#nope)\n"
            "[c](#elsewhere)\n"
            "[d](../outside.md)\n"
        )
        result = run(self.root, "README.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("README.md:2: missing.md: no such file or folder", result.stderr)
        self.assertIn("README.md:3: docs/target.md#nope: no heading for #nope", result.stderr)
        self.assertIn("README.md:4: #elsewhere: no heading for #elsewhere", result.stderr)
        self.assertIn("README.md:5: ../outside.md: points outside the repository", result.stderr)
        self.assertTrue(result.stderr.strip().splitlines()[-1].endswith("they point to"))
        self.assertIn("4 problems", result.stderr)

    def test_code_is_ignored(self):
        self.write("# Top\n`[a](missing.md)`\n```\n[b](missing.md)\n```\n")
        self.assertEqual(run(self.root, "README.md").returncode, 0)

    def test_whole_repository_by_default(self):
        self.write("[a](missing.md)\n")
        (self.root / ".gitignore").write_text("ignored.md\n")
        (self.root / "ignored.md").write_text("[b](missing.md)\n")
        result = run(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("README.md:1", result.stderr)
        self.assertNotIn("ignored.md", result.stderr)

    def test_unreadable_file(self):
        result = run(self.root, "nope.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nope.md: can't read", result.stderr)

    def test_outside_a_repository(self):
        with tempfile.TemporaryDirectory() as plain:
            result = run(plain)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not in a git repository", result.stderr)

    def test_help(self):
        result = run(self.root, "--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("exit status", result.stdout)


if __name__ == "__main__":
    unittest.main()
