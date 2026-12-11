"""Tests for hooks/context-reminder.py: when it adds the note, and that it never blocks.

Run from this folder: python3 -m unittest
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "claude", "hooks", "context-reminder.py")


def assistant(tokens, sidechain=False):
    usage = {"input_tokens": 2, "cache_read_input_tokens": tokens - 2}
    return {"type": "assistant", "isSidechain": sidechain, "message": {"usage": usage}}


class ContextReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = os.path.join(self.tmp.name, "session.jsonl")
        self.env = dict(os.environ, XDG_STATE_HOME=os.path.join(self.tmp.name, "state"))
        self.env.pop("CONTEXT_REMINDER_TOKENS", None)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, *entries):
        with open(self.transcript, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(e) + "\n" for e in entries)

    def run_hook(self, session="s1"):
        data = {"session_id": session, "transcript_path": self.transcript}
        result = subprocess.run(
            [sys.executable, HOOK],
            check=False,
            input=json.dumps(data),
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(result.returncode, 0)
        return result.stdout

    def test_silent_below_threshold(self):
        self.write({"type": "user"}, assistant(100_000))
        self.assertEqual(self.run_hook(), "")

    def test_note_once_at_threshold(self):
        self.write(assistant(160_000))
        self.assertIn("about 160k tokens", self.run_hook())
        self.write(assistant(170_000))
        self.assertEqual(self.run_hook(), "")

    def test_note_again_after_step(self):
        self.write(assistant(160_000))
        self.run_hook()
        self.write(assistant(255_000))
        self.assertIn("about 255k tokens", self.run_hook())

    def test_note_again_after_compaction(self):
        self.write(assistant(160_000))
        self.run_hook()
        self.write(assistant(40_000))
        self.assertEqual(self.run_hook(), "")
        self.write(assistant(155_000))
        self.assertIn("about 155k", self.run_hook())

    def test_sessions_are_separate(self):
        self.write(assistant(160_000))
        self.run_hook("s1")
        self.assertIn("Context reminder", self.run_hook("s2"))

    def test_sidechain_ignored(self):
        self.write(assistant(50_000), assistant(200_000, sidechain=True))
        self.assertEqual(self.run_hook(), "")

    def test_threshold_from_env(self):
        self.env["CONTEXT_REMINDER_TOKENS"] = "50000"
        self.write(assistant(60_000))
        self.assertIn("reminder from 50k", self.run_hook())

    def test_missing_transcript_never_blocks(self):
        self.assertEqual(self.run_hook(), "")


if __name__ == "__main__":
    unittest.main()
