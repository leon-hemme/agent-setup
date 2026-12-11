"""Tests for hooks/refresh-setup.py: when it adds the note, what it names, and that it never blocks.

Run from this folder: python3 -m unittest
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "claude", "hooks", "refresh-setup.py")


class RefreshSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = os.path.join(self.tmp.name, "config")
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(self.config)
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.config, XDG_STATE_HOME=self.state)
        self.write("CLAUDE.md", "@AGENTS.md\n\n```\n@fenced.md\n```\n")
        self.write("AGENTS.md", "@sub/local.md\n# rules\n")
        self.write("sub/local.md", "local\n")
        self.write("fenced.md", "not imported\n")
        self.write("settings.json", "{}\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.config, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_hook(self, event="UserPromptSubmit", session="s1", raw=None):
        data = (
            raw
            if raw is not None
            else json.dumps({"session_id": session, "hook_event_name": event})
        )
        result = subprocess.run(
            [sys.executable, HOOK],
            check=False,
            input=data,
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(result.returncode, 0)
        return result.stdout

    def test_silent_without_change(self):
        self.assertEqual(self.run_hook("SessionStart"), "")
        self.assertEqual(self.run_hook(), "")

    def test_note_names_changed_import_once(self):
        self.run_hook("SessionStart")
        self.write("sub/local.md", "changed\n")
        out = self.run_hook()
        self.assertIn("sub/local.md", out)
        self.assertIn("refresh-setup skill", out)
        self.assertNotIn("AGENTS.md", out)
        self.assertNotIn("changed\n", out.replace("changed since", ""))
        self.assertEqual(self.run_hook(), "")

    def test_fenced_import_not_tracked(self):
        self.run_hook("SessionStart")
        self.write("fenced.md", "changed\n")
        self.assertEqual(self.run_hook(), "")

    def test_new_import_and_rules(self):
        self.run_hook("SessionStart")
        self.write("AGENTS.md", "@sub/local.md\n@extra.md\n")
        self.write("extra.md", "x\n")
        self.write("rules/a.md", "x\n")
        out = self.run_hook()
        for name in ("AGENTS.md", "extra.md", "rules/a.md"):
            self.assertIn(name, out)

    def test_removed_file_named(self):
        self.run_hook("SessionStart")
        os.remove(os.path.join(self.config, "sub", "local.md"))
        self.assertIn("sub/local.md", self.run_hook())

    def test_settings_change_says_new_session(self):
        self.run_hook("SessionStart")
        self.write("settings.json", '{"a": 1}\n')
        out = self.run_hook()
        self.assertIn("settings.json", out)
        self.assertIn("new session", out)
        self.assertNotIn("instruction files", out)

    def test_session_start_resets_baseline(self):
        self.run_hook("SessionStart")
        self.write("AGENTS.md", "changed\n")
        self.run_hook("SessionStart")
        self.assertEqual(self.run_hook(), "")

    def test_first_prompt_without_baseline_is_silent(self):
        self.assertEqual(self.run_hook(), "")
        self.write("AGENTS.md", "changed\n")
        self.assertIn("AGENTS.md", self.run_hook())

    def test_sessions_are_separate(self):
        self.run_hook("SessionStart", "s1")
        self.write("AGENTS.md", "changed\n")
        self.run_hook("SessionStart", "s2")
        self.assertEqual(self.run_hook(session="s2"), "")
        self.assertIn("AGENTS.md", self.run_hook(session="s1"))

    def test_session_id_stays_in_state_folder(self):
        self.run_hook("SessionStart", "../../escape")
        self.assertEqual(
            os.listdir(os.path.join(self.state, "agent-setup", "refresh-setup")), ["escape"]
        )
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "escape")))

    def test_bad_input_never_blocks(self):
        for raw in (
            "",
            "not json",
            "[]",
            json.dumps({"session_id": "..", "hook_event_name": "SessionStart"}),
        ):
            self.assertEqual(self.run_hook(raw=raw), "")
        self.assertEqual(self.run_hook("Stop"), "")

    def test_unwritable_state_never_blocks(self):
        with open(self.state, "w", encoding="utf-8") as f:
            f.write("a file, not a folder")
        self.assertEqual(self.run_hook("SessionStart"), "")


if __name__ == "__main__":
    unittest.main()
