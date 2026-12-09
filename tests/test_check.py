"""Tests for 'check': the gitleaks scan with and without 'gitleaks dir'.

Run from this folder: python3 -m unittest
Each test runs a copy of 'check' in a temporary folder whose other checks are stubs.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Logs its arguments; STUB_OLD: no 'dir' command (gitleaks before 8.19); STUB_LEAKS: finds some.
GITLEAKS = """#!/bin/sh
echo "gitleaks $*" >>"$STUB_LOG"
if [ "$1" = dir ] && [ -n "${STUB_OLD:-}" ]; then
    echo 'Error: unknown command "dir" for "gitleaks"' >&2
    exit 1
fi
case "$*" in *--help*) exit 0 ;; esac
[ -z "${STUB_LEAKS:-}" ]
"""
PASS = "#!/bin/sh\nexit 0\n"
TEST_OK = """import unittest


class Ok(unittest.TestCase):
    def test_ok(self):
        pass
"""


class GitleaksVersions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.root = self.dir / "repo"
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "mcp").mkdir()
        (self.root / "tests").mkdir()
        shutil.copy(REPO / "check", self.root / "check")
        shutil.copy(REPO / "scripts" / "color.sh", self.root / "scripts" / "color.sh")
        (self.root / "tests" / "test_ok.py").write_text(TEST_OK)
        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        stubs = {
            self.root / "mcp" / "generate": PASS,
            self.root / "scripts" / "link-check": PASS,
            bin_dir / "gitleaks": GITLEAKS,
            bin_dir / "shellcheck": PASS,
            bin_dir / "shfmt": PASS,
            bin_dir / "ruff": PASS,
        }
        for path, text in stubs.items():
            path.write_text(text)
            path.chmod(0o755)
        self.log = self.dir / "calls.log"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "STUB_LOG": str(self.log),
            "NO_COLOR": "1",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, **env):
        return subprocess.run(
            [str(self.root / "check")],
            cwd=self.root,
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
        )

    def scans(self):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [c for c in lines if "--help" not in c]

    def test_new_gitleaks_scans_with_dir(self):
        out = self.run_check()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(self.scans(), ["gitleaks dir --redact --no-banner --log-level warn ."])
        self.assertNotIn("8.19", out.stdout)

    def test_old_gitleaks_falls_back_to_detect(self):
        out = self.run_check(STUB_OLD="1")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(
            "○ gitleaks has no 'dir' command (it came in 8.19); "
            "scanned with 'gitleaks detect --no-git' instead.",
            out.stdout,
        )
        self.assertEqual(
            self.scans(),
            ["gitleaks detect --no-git --source . --redact --no-banner --log-level warn"],
        )
        self.assertIn("✓ All checks passed.", out.stdout)

    def test_old_gitleaks_still_reports_leaks(self):
        out = self.run_check(STUB_OLD="1", STUB_LEAKS="1")
        self.assertEqual(out.returncode, 1)
        self.assertIn("✗ gitleaks found problems.", out.stdout)
        self.assertNotIn("All checks passed", out.stdout)


if __name__ == "__main__":
    unittest.main()
