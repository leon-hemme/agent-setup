"""Tests for hooks/format-on-edit.py: when it formats, how it calls the formatter, what it reports.

Fake formatters on PATH log their arguments and append a line, so no real tool is needed.
Run from this folder: python3 -m unittest
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

CONFIG_NAME = ".pre-commit-config.yaml"
HOOK = os.path.join(os.path.dirname(__file__), "..", "claude", "hooks", "format-on-edit.py")

FAKE = """#!/bin/sh
printf '%s\\n' "$PWD" "$@" > "$FAKE_LOG"
[ -n "${FAKE_FAIL:-}" ] && { echo "bad input" >&2; exit 2; }
for last; do :; done
printf 'formatted\\n' >> "$last"
"""

CONFIG = """repos:
  - repo: local
    hooks:
      - id: shfmt
        entry: shfmt -d
      - id: ruff-format
        entry: ruff format --check --diff
"""


class FormatOnEditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = os.path.realpath(self.tmp.name)
        self.repo = os.path.join(base, "repo")
        self.bin = os.path.join(base, "bin")
        self.log = os.path.join(base, "log")
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(self.bin)
        self.write(os.path.join(self.repo, CONFIG_NAME), CONFIG)
        for name in ("shfmt", "ruff", "stylua"):
            self.write(os.path.join(self.bin, name), FAKE)
            os.chmod(os.path.join(self.bin, name), 0o755)
        self.env = {
            "PATH": self.bin + os.pathsep + "/usr/bin:/bin",
            "FAKE_LOG": self.log,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def run_hook(self, payload, env=None, cwd=None):
        stdin = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(
            [sys.executable, HOOK],
            input=stdin,
            capture_output=True,
            text=True,
            env={**self.env, **(env or {})},
            cwd=cwd or self.repo,
            check=False,
        )

    def edit(self, file_path, tool="Edit", **env):
        payload = {"tool_name": tool, "tool_input": {"file_path": file_path}, "cwd": self.repo}
        return self.run_hook(payload, env=env)

    def context(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return None
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        return out["additionalContext"]

    def formatted(self):
        return os.path.exists(self.log)

    def test_formats_shell_file_and_reports(self):
        path = os.path.join(self.repo, "a.sh")
        self.write(path, "echo hi\n")
        for tool in ("Edit", "Write", "MultiEdit"):
            with self.subTest(tool=tool):
                result = self.edit(path, tool=tool)
                self.assertEqual(self.context(result), f"formatted {path} with shfmt")
        with open(self.log, encoding="utf-8") as f:
            cwd, *args = f.read().splitlines()
        self.assertEqual(cwd, self.repo)
        self.assertEqual(args, ["-w", path])

    def test_shebang_picks_formatter(self):
        script = os.path.join(self.repo, "tool")
        self.write(script, "#!/usr/bin/env python3\nx=1\n")
        self.assertEqual(self.context(self.edit(script)), f"formatted {script} with ruff format")
        with open(self.log, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines()[1:], ["format", script])

        shell = os.path.join(self.repo, "run")
        self.write(shell, "#!/bin/bash\necho hi\n")
        self.assertEqual(self.context(self.edit(shell)), f"formatted {shell} with shfmt")

    def test_other_shebang_or_extension_is_left_alone(self):
        for name, text in (("z", "#!/bin/zsh\necho\n"), ("notes.txt", "#!/bin/sh\n")):
            path = os.path.join(self.repo, name)
            self.write(path, text)
            self.assertIsNone(self.context(self.edit(path)))
        self.assertFalse(self.formatted())

    def test_relative_path_resolved_against_cwd(self):
        self.write(os.path.join(self.repo, "a.sh"), "echo\n")
        result = self.edit("a.sh")
        self.assertIn("formatted", self.context(result))

    # cwe:CWE-78: no shell, and a file name that looks like an option stays a path.
    def test_option_like_name_is_passed_as_absolute_path(self):
        path = os.path.join(self.repo, "-x.sh")
        self.write(path, "echo\n")
        self.context(self.edit("-x.sh"))
        with open(self.log, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines()[1:], ["-w", path])

    def test_shell_characters_in_name_are_not_run(self):
        path = os.path.join(self.repo, "a;touch pwned.sh")
        self.write(path, "echo\n")
        self.assertIn("formatted", self.context(self.edit(path)))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "pwned.sh")))

    # cwe:CWE-20: bad, missing or unexpected input exits 0 without output.
    def test_bad_input_is_ignored(self):
        payloads = [
            "",
            "not json",
            "[1, 2]",
            "{}",
            {"tool_name": "Edit"},
            {"tool_name": "Edit", "tool_input": "x"},
            {"tool_name": "Edit", "tool_input": {"file_path": 5}},
            {"tool_name": "Edit", "tool_input": {"file_path": ""}},
            {"tool_name": "Bash", "tool_input": {"command": "ls"}},
            {"tool_name": "Edit", "tool_input": {"file_path": "missing.sh"}, "cwd": self.repo},
            {"tool_name": "Edit", "tool_input": {"file_path": self.repo}, "cwd": self.repo},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                result = self.run_hook(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "")
        self.assertFalse(self.formatted())

    def test_invalid_utf8_input_is_ignored(self):
        result = subprocess.run(
            [sys.executable, HOOK],
            input=b"\xff\xfe",
            capture_output=True,
            env=self.env,
            check=False,
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    # cwe:CWE-22: a path that resolves outside the config's repository is skipped.
    def test_symlink_out_of_repo_is_skipped(self):
        outside = os.path.join(os.path.dirname(self.repo), "outside")
        os.makedirs(outside)
        target = os.path.join(outside, "b.sh")
        self.write(target, "echo\n")
        link = os.path.join(self.repo, "link.sh")
        os.symlink(target, link)
        self.assertIsNone(self.context(self.edit(link)))
        self.assertEqual(self.read(target), "echo\n")

    def test_dotdot_out_of_repo_is_skipped(self):
        target = os.path.join(os.path.dirname(self.repo), "c.sh")
        self.write(target, "echo\n")
        self.assertIsNone(self.context(self.edit("../c.sh")))
        self.assertFalse(self.formatted())

    def test_no_config_runs_nothing(self):
        os.remove(os.path.join(self.repo, CONFIG_NAME))
        path = os.path.join(self.repo, "a.sh")
        self.write(path, "echo\n")
        self.assertIsNone(self.context(self.edit(path)))
        self.assertFalse(self.formatted())

    def test_config_only_in_subfolder_runs_nothing(self):
        sub = os.path.join(self.repo, "sub")
        os.makedirs(sub)
        os.rename(os.path.join(self.repo, CONFIG_NAME), os.path.join(sub, CONFIG_NAME))
        path = os.path.join(sub, "a.sh")
        self.write(path, "echo\n")
        self.assertIsNone(self.context(self.edit(path)))

    def test_formatter_not_named_runs_nothing(self):
        path = os.path.join(self.repo, "a.lua")
        self.write(path, "x=1\n")
        self.assertIsNone(self.context(self.edit(path)))
        self.assertFalse(self.formatted())

    def test_commented_out_formatter_runs_nothing(self):
        self.write(os.path.join(self.repo, CONFIG_NAME), "repos:\n  # - id: stylua\n")
        path = os.path.join(self.repo, "a.lua")
        self.write(path, "x=1\n")
        self.assertIsNone(self.context(self.edit(path)))

    def test_formatter_not_installed_runs_nothing(self):
        os.remove(os.path.join(self.bin, "shfmt"))
        path = os.path.join(self.repo, "a.sh")
        self.write(path, "echo\n")
        self.assertIsNone(self.context(self.edit(path)))

    def test_unchanged_file_reports_nothing(self):
        self.write(
            os.path.join(self.bin, "shfmt"), '#!/bin/sh\nprintf "%s\\n" "$@" > "$FAKE_LOG"\n'
        )
        path = os.path.join(self.repo, "a.sh")
        self.write(path, "echo\n")
        self.assertIsNone(self.context(self.edit(path)))
        self.assertTrue(self.formatted())

    def test_failure_reports_and_exits_0(self):
        path = os.path.join(self.repo, "a.sh")
        self.write(path, "echo\n")
        note = self.context(self.edit(path, FAKE_FAIL="1"))
        self.assertEqual(note, f"format-on-edit: shfmt failed on {path} (exit 2): bad input")


if __name__ == "__main__":
    unittest.main()
