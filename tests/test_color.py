"""Tests for the color helpers: color only on a terminal, never with NO_COLOR or TERM=dumb,
roles from one file, and the same text with the color codes stripped.

Run from this folder: python3 -m unittest
"""

import os
import pty
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ANSI = re.compile(r"\x1b\[[0-9;]*m")
BASE_ENV = {"PATH": os.environ["PATH"], "TERM": "xterm"}


def on_tty(cmd, env, cwd=None):
    """Runs cmd with stdout and stderr on a terminal; returns what it printed."""
    master, slave = pty.openpty()
    proc = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=slave, stderr=slave)
    os.close(slave)
    out = b""
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
    proc.wait(timeout=20)
    os.close(master)
    return out.decode(errors="replace").replace("\r\n", "\n")


class ShellHelperTest(unittest.TestCase):
    CMD = ("sh", "-c", f'color_sh="{REPO}/scripts/color.sh"; . "$color_sh"; paint error oops; echo')

    def test_terminal_gets_color(self):
        self.assertEqual(on_tty(self.CMD, BASE_ENV), "\x1b[31moops\x1b[0m\n")

    def test_no_color_and_dumb_terminal(self):
        for extra in ({"NO_COLOR": "1"}, {"TERM": "dumb"}):
            self.assertEqual(on_tty(self.CMD, {**BASE_ENV, **extra}), "oops\n", extra)

    def test_pipe_gets_no_color(self):
        r = subprocess.run(self.CMD, env=BASE_ENV, capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout, "oops\n")

    def test_keeps_the_callers_variables(self):
        names = ("name", "role", "code", "rows", "word", "n", "on", "c", "codes")
        setup = "; ".join(f"{v}=kept" for v in names)
        show = "".join(f"${v}," for v in names)
        script = f'{setup}; color_sh="{REPO}/scripts/color.sh"; . "$color_sh"; '
        script += f'paint error x >/dev/null; echo "{show}"'
        out = on_tty(["sh", "-c", script], BASE_ENV)
        self.assertEqual(out, "kept," * len(names) + "\n")


class PythonHelperTest(unittest.TestCase):
    CMD = (sys.executable, "-c", "import color; print(color.paint('success', 'ok'))")

    def env(self, **extra):
        return {**BASE_ENV, "PYTHONPATH": str(REPO / "scripts"), **extra}

    def test_terminal_gets_color(self):
        self.assertEqual(on_tty(self.CMD, self.env()), "\x1b[32mok\x1b[0m\n")

    def test_no_color_and_dumb_terminal(self):
        self.assertEqual(on_tty(self.CMD, self.env(NO_COLOR="1")), "ok\n")
        self.assertEqual(on_tty(self.CMD, self.env(TERM="dumb")), "ok\n")

    def test_pipe_gets_no_color(self):
        r = subprocess.run(self.CMD, env=self.env(), capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout, "ok\n")


class RolesFileTest(unittest.TestCase):
    """Both helpers take every role from the roles table in skills/ux/colors.md and agree."""

    def roles(self):
        lines = (REPO / "skills" / "ux" / "colors.md").read_text().splitlines()
        cells = [[c.strip() for c in ln.split("|")] for ln in lines]
        return [
            c[1]
            for c in cells
            if len(c) == 8 and c[6] in ("red", "yellow", "green", "blue", "magenta")
        ]

    def test_helpers_agree_on_every_role(self):
        roles = self.roles()
        self.assertIn("accent", roles)
        words = " ".join(roles)
        script = f'color_sh="{REPO}/scripts/color.sh"; . "$color_sh"; '
        script += f"for r in {words}; do paint $r x; echo; done"
        sh = on_tty(["sh", "-c", script], BASE_ENV)
        py = on_tty(
            [
                sys.executable,
                "-c",
                f"import color\nfor r in {roles!r}: print(color.paint(r, 'x'))",
            ],
            {**BASE_ENV, "PYTHONPATH": str(REPO / "scripts")},
        )
        self.assertEqual(sh, py)
        self.assertEqual(sh.count("\x1b["), 2 * len(roles), "every role has a color")

    def test_missing_roles_file_means_plain(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            scripts.mkdir()
            for name in ("color.sh", "color.py"):  # no skills/ux/colors.md next to them
                (scripts / name).write_bytes((REPO / "scripts" / name).read_bytes())
            sh = on_tty(
                ["sh", "-c", f'color_sh="{scripts}/color.sh"; . "$color_sh"; paint error x'],
                BASE_ENV,
            )
            py = on_tty(
                [sys.executable, "-c", "import color; print(color.paint('error', 'x'), end='')"],
                {**BASE_ENV, "PYTHONPATH": str(scripts)},
            )
            self.assertEqual((sh, py), ("x", "x"))


class ScriptOutputTest(unittest.TestCase):
    """Colored output, with its codes stripped, is the same as the plain output."""

    def same_text(self, cmd, cwd):
        colored = on_tty(cmd, BASE_ENV, cwd)
        plain = on_tty(cmd, {**BASE_ENV, "NO_COLOR": "1"}, cwd)
        self.assertIn("\x1b[", colored)
        self.assertEqual(ANSI.sub("", colored), plain)
        return plain

    def test_doc_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "tpl.md").write_text("## One\ntext\n## Two\ntext\n")
            (t / "doc.md").write_text("## One\n")
            cmd = [str(REPO / "scripts" / "doc-check"), "doc.md", "tpl.md"]
            plain = self.same_text(cmd, t)
            self.assertIn("✗ doc.md is missing these sections: Two.", plain)

    def test_doc_check_without_helper_stays_plain(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "doc-check").write_bytes((REPO / "scripts" / "doc-check").read_bytes())
            (t / "doc-check").chmod(0o755)
            (t / "tpl.md").write_text("## One\n")
            (t / "doc.md").write_text("## One\n")
            out = on_tty([str(t / "doc-check"), "doc.md", "tpl.md"], BASE_ENV, t)
            self.assertEqual(out, "✓ doc.md has every section of its template.\n")


if __name__ == "__main__":
    unittest.main()
