"""Tests for 'standards tools': which proof tools of a project's profile are missing.

Run from this folder: python3 -m unittest
"""

import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent / ".." / "skills" / "standards" / "standards"

PROFILE = """# Standards

## Applies
- **Security:** CWE

## Proof tools
Intro text that is not a tool.
- `present`: `present ./...` proves cwe:CWE-22. Install: `go install example.com/present@latest`
- `present vet`: `present vet ./...`; comes with present
- `offpath`: `offpath ./...`. Install: `go install example.com/offpath@latest`
- `absent`: `absent ./...` proves cwe:CWE-78. Install: `go install example.com/absent@latest`
- `prose`: `prose x`. Install: the distribution's `prose` package (system-wide)
- `nohint`: `nohint`; comes with nothing
- ` `: a blank name is skipped
- By hand: a screen reader pass.

## Not applicable
- `notatool`: this line is in another section.
"""


def executable(path, marker):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class Tools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.project = root / "project"
        (self.project / "docs").mkdir(parents=True)
        self.home = root / "home"
        self.bin = root / "bin"
        self.marker = root / "a-tool-ran"
        executable(self.bin / "present", self.marker)
        executable(self.home / "go" / "bin" / "offpath", self.marker)
        executable(self.project / "tools" / "local", self.marker)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tools(self, profile=PROFILE, *args, cwd=None):
        if isinstance(profile, str):
            (self.project / "docs" / "STANDARDS.md").write_text(profile)
        elif isinstance(profile, bytes):
            (self.project / "docs" / "STANDARDS.md").write_bytes(profile)
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home)}
        env["GIT_CEILING_DIRECTORIES"] = self.tmp.name
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "tools", *args],
            cwd=cwd or self.project,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_reports_missing_tools_with_install_lines(self):
        r = self.run_tools()
        self.assertEqual(r.returncode, 1, r.stderr)
        first = r.stdout.splitlines()[0]
        self.assertEqual(first, "3 proof tools are missing on this machine: absent, prose, nohint.")
        self.assertIn(
            "absent: not found; install: `go install example.com/absent@latest`", r.stdout
        )
        self.assertIn(
            "prose: not found; install: the distribution's `prose` package (system-wide)",
            r.stdout,
        )
        self.assertIn("nohint: not found; docs/STANDARDS.md has no install line", r.stdout)
        self.assertNotIn("present", r.stdout)
        self.assertNotIn("notatool", r.stdout)
        self.assertEqual(r.stderr, "")

    def test_names_tools_found_off_path(self):
        r = self.run_tools()
        self.assertIn(
            f"offpath: found at {self.home}/go/bin/offpath, which isn't on PATH", r.stdout
        )

    def test_never_runs_a_tool(self):
        self.run_tools()
        self.assertFalse(self.marker.exists())

    def test_one_present(self):
        r = self.run_tools("## Proof tools\n- `present`: `present`. Install: `x`\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "The 1 proof tool in docs/STANDARDS.md is installed.")

    def test_all_present_crlf_at_end_of_file(self):
        profile = b"# S\r\n\r\n## Proof tools \r\n- `present`: x\r\n- `present vet`: y\r\n"
        r = self.run_tools(profile)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "All 2 proof tools in docs/STANDARDS.md are installed.")

    def test_path_names_resolve_from_the_project(self):
        profile = "## Proof tools\n- `tools/local`: x\n- `~/go/bin/offpath`: y\n"
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        r = self.run_tools(profile, cwd=self.project / "docs")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_no_tool_lines(self):
        r = self.run_tools("## Proof tools\nOnly by hand: a screen reader pass.\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("lists no proof tools", r.stdout)

    def test_no_profile(self):
        r = self.run_tools(None)
        self.assertEqual(r.returncode, 3)
        self.assertIn("no docs/STANDARDS.md", r.stderr)

    def test_unreadable_profile(self):
        r = self.run_tools(b"## Proof tools\n- `x\xff`: y\n")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(r.stdout, "")
        self.assertIn("can't read docs/STANDARDS.md", r.stderr)

    def test_extra_arguments(self):
        r = self.run_tools(PROFILE, "x")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
