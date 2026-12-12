"""Tests for 'install': tools from targets files, link and copy installs, prompts.

Run from this folder: python3 -m unittest
Each test works on a copy of the repo and a temporary HOME.
"""

import json
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ANSI = re.compile(r"\x1b\[[0-9;]*m")
_JUNK = shutil.ignore_patterns("__pycache__", ".claude", ".cc-writes", "*.bak-*")


def SKIP(folder, names):
    """Only the repo's own files: no tests, inbox, dot files or sandbox placeholders."""
    if Path(folder) == REPO:
        return {n for n in names if n.startswith(".") or n in ("tests", "INBOX.md", "layers")}
    return _JUNK(folder, names)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        shutil.copytree(REPO, self.repo, ignore=SKIP, symlinks=True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
        }

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_install(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(self.repo / "install"), *args],
            env={**self.env, **(env or {})},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )

    def run_tty(self, *answers, args=(), env=None):
        """Runs install on a terminal, typing each answer after a prompt ends with ': '.

        Returns the terminal output without color codes; self.raw keeps it with them.
        """
        master, slave = pty.openpty()
        proc = subprocess.Popen(
            [sys.executable, str(self.repo / "install"), *args],
            env={**self.env, **(env or {})},
            stdin=slave,
            stderr=slave,
            stdout=subprocess.PIPE,
            text=True,
        )
        os.close(slave)
        out = b""
        answers = list(answers)
        deadline = time.time() + 20
        while time.time() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
                if out.endswith((b": ", b"] ")) and answers:
                    answer = answers.pop(0)
                    if answer == "^C":
                        proc.send_signal(signal.SIGINT)
                    else:
                        os.write(master, b"\x04" if answer is None else answer.encode() + b"\n")
            elif proc.poll() is not None:
                break
        stdout = proc.communicate(timeout=20)[0]
        os.close(master)
        self.raw = out.decode(errors="replace")
        return proc.returncode, ANSI.sub("", self.raw), stdout

    # --- usage

    def test_help(self):
        r = self.run_install("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("usage: install", r.stdout)

    def test_worktree_is_refused(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
            subprocess.run([*git, "-C", str(self.repo), *cmd], env=self.env, check=True)
        worktree = self.tmp / "worktree"
        subprocess.run(
            [*git, "-C", str(self.repo), "worktree", "add", "-q", str(worktree)],
            env=self.env,
            check=True,
        )
        done = subprocess.run(
            [sys.executable, str(worktree / "install"), "claude"],
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("this is a git worktree; nothing was changed", done.stderr)
        self.assertIn(f"cd {self.repo} && ./install", done.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_unknown_tool_is_refused(self):
        for name in ("../x", "nope"):
            r = self.run_install("--no-input", name)
            self.assertEqual(r.returncode, 2, name)
            self.assertIn("unknown tool", r.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_no_tools_without_terminal(self):
        r = self.run_install()
        self.assertEqual(r.returncode, 2)
        self.assertIn("Name them", r.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_wrong_option(self):
        r = self.run_install("--nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage:", r.stderr)

    # --- link and copy

    def test_link_install(self):
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        claude = self.home / ".claude"
        self.assertTrue((claude / "CLAUDE.md").is_symlink())
        self.assertEqual(
            (claude / "AGENTS.md").read_text(),
            (self.repo / "instructions.md").read_text(),
        )
        self.assertTrue((claude / "skills" / "qa" / "SKILL.md").is_file())
        self.assertTrue((claude / "local.md").is_file())
        self.assertFalse((claude / "local.md").is_symlink())
        r = self.run_install()
        self.assertIn("already up to date", r.stdout)

    def test_copy_matches_link(self):
        self.run_install("claude")
        linked = self.home / ".claude"
        other = self.tmp / "home2"
        other.mkdir()
        r = self.run_install("--copy", "claude", env={"HOME": str(other)})
        self.assertEqual(r.returncode, 0, r.stderr)
        copied = other / ".claude"
        for root, _, files in os.walk(linked, followlinks=True):
            for f in files:
                rel = Path(root, f).relative_to(linked)
                self.assertFalse((copied / rel).is_symlink(), rel)
                self.assertEqual((copied / rel).read_bytes(), (linked / rel).read_bytes(), rel)

    def test_file_in_the_way_needs_yes_and_is_kept(self):
        claude = self.home / ".claude"
        claude.mkdir()
        (claude / "CLAUDE.md").write_text("mine\n")
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yes", r.stderr)
        self.assertEqual((claude / "CLAUDE.md").read_text(), "mine\n")
        r = self.run_install("--yes", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        backups = list(claude.glob("CLAUDE.md.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "mine\n")

    def test_foreign_link_is_replaced(self):
        claude = self.home / ".claude"
        claude.mkdir()
        (claude / "settings.json").symlink_to("/nonexistent/settings.json")
        r = self.run_install("--yes", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(
            os.path.realpath(claude / "settings.json"),
            str((self.repo / "claude" / "settings.json").resolve()),
        )

    def test_local_file_is_never_overwritten(self):
        self.run_install("claude")
        (self.home / ".claude" / "local.md").write_text("work notes\n")
        self.run_install("--copy", "claude")
        self.assertEqual((self.home / ".claude" / "local.md").read_text(), "work notes\n")

    def test_removed_file_link_is_pruned(self):
        self.run_install("claude")
        (self.repo / "scripts" / "link-check").unlink()
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.home / ".claude" / "scripts" / "link-check").is_symlink())
        self.assertIn("no longer has", r.stdout)

    # --- extra folders

    def extra(self, *lines):
        """A private folder with one skill, listed in the extra file (or the given lines)."""
        work = self.home / "work-setup"
        (work / "skills" / "work-skill").mkdir(parents=True, exist_ok=True)
        (work / "skills" / "work-skill" / "SKILL.md").write_text("work\n")
        config = self.tmp / "config" / "agent-setup"
        config.mkdir(parents=True, exist_ok=True)
        (config / "extra").write_text("".join(f"{x}\n" for x in lines or ["~/work-setup"]))
        return work

    def test_extra_folder_is_linked(self):
        work = self.extra("# private skills", "", "~/work-setup")
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        link = self.home / ".claude" / "skills" / "work-skill"
        self.assertEqual(os.path.realpath(link), str((work / "skills" / "work-skill").resolve()))
        self.assertTrue((self.home / ".claude" / "skills" / "qa").is_symlink())
        self.assertIn("add 1 link into ~/work-setup: skills/work-skill", r.stdout)
        r = self.run_install()
        self.assertIn("already up to date", r.stdout)

    def test_extra_folder_is_copied(self):
        self.extra()
        r = self.run_install("--copy", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        skill = self.home / ".claude" / "skills" / "work-skill" / "SKILL.md"
        self.assertFalse(skill.is_symlink())
        self.assertEqual(skill.read_text(), "work\n")

    def test_extra_name_clash_keeps_the_repo_entry(self):
        work = self.extra()
        (work / "skills" / "qa").mkdir()
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        qa = self.home / ".claude" / "skills" / "qa"
        self.assertEqual(os.path.realpath(qa), str((self.repo / "skills" / "qa").resolve()))
        self.assertIn("◐ skip ~/work-setup/skills/qa:", r.stdout)
        self.assertIn("has qa too, so that one stays", r.stdout)

    def test_extra_name_clash_across_rules_keeps_the_repo_entry(self):
        work = self.extra()
        (work / "skills" / "cleanup-sessions").mkdir()
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        link = self.home / ".claude" / "skills" / "cleanup-sessions"
        want = self.repo / "claude" / "skills" / "cleanup-sessions"
        self.assertEqual(os.path.realpath(link), str(want.resolve()))
        self.assertIn("◐ skip ~/work-setup/skills/cleanup-sessions:", r.stdout)

    def test_removed_extra_file_link_is_pruned(self):
        work = self.extra()
        self.run_install("claude")
        shutil.rmtree(work / "skills" / "work-skill")
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.home / ".claude" / "skills" / "work-skill").is_symlink())

    def test_skill_moved_to_extra_folder_is_relinked(self):
        moved = self.repo / "skills" / "work-skill"
        moved.mkdir()
        (moved / "SKILL.md").write_text("work\n")
        self.run_install("claude")
        shutil.rmtree(moved)
        work = self.extra()
        r = self.run_install("--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("◐ replace link skills/work-skill\n", r.stderr)
        self.assertIn(f"now:  {self.repo}/skills/work-skill (missing)\n", r.stderr)
        self.assertIn("after: ~/work-setup/skills/work-skill\n", r.stderr)
        link = self.home / ".claude" / "skills" / "work-skill"
        self.assertEqual(os.path.realpath(link), str((work / "skills" / "work-skill").resolve()))

    def test_extra_rules_reach_both_tools(self):
        work = self.extra()
        (work / "rules").mkdir()
        rule = work / "rules" / "work.instructions.md"
        rule.write_text('---\napplyTo: "**"\n---\nwork rule\n')
        r = self.run_install("claude", "copilot")
        self.assertEqual(r.returncode, 0, r.stderr)
        for link in (
            self.home / ".claude" / "rules" / rule.name,
            self.home / ".copilot" / "instructions" / rule.name,
        ):
            self.assertEqual(os.path.realpath(link), str(rule.resolve()))
        self.assertTrue(
            (self.home / ".copilot" / "instructions" / "local.instructions.md").is_file()
        )

    def test_no_rules_folder_without_layer_rules(self):
        self.assertFalse((self.repo / "rules").exists())
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.home / ".claude" / "rules").exists())

    # --- merged settings

    def layer_settings(self, data):
        work = self.extra()
        (work / "claude").mkdir(exist_ok=True)
        (work / "claude" / "settings.json").write_text(json.dumps(data))
        return work

    def settings(self):
        return self.home / ".claude" / "settings.json"

    def state_copy(self):
        return self.tmp / "state" / "agent-setup" / "merged" / ".claude" / "settings.json"

    def test_settings_stay_linked_without_layer_settings(self):
        self.extra()
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.settings().is_symlink())

    def test_layer_settings_are_merged(self):
        base = json.loads((self.repo / "claude" / "settings.json").read_text())
        hook = {"matcher": "mcp__x__open", "hooks": [{"type": "command", "command": "x"}]}
        self.layer_settings(
            {
                "model": "other",
                "permissions": {"allow": ["mcp__x__list"], "deny": base["permissions"]["deny"][:1]},
                "hooks": {"PreToolUse": [hook]},
            }
        )
        r = self.run_install("claude", env={"XDG_STATE_HOME": str(self.tmp / "state")})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.settings().is_symlink())
        got = json.loads(self.settings().read_text())
        self.assertEqual(got["model"], base["model"])
        self.assertEqual(got["permissions"]["allow"], ["mcp__x__list"])
        self.assertEqual(got["permissions"]["deny"], base["permissions"]["deny"])
        self.assertEqual(got["hooks"]["PreToolUse"], [*base["hooks"]["PreToolUse"], hook])
        self.assertIn(
            "merged from: claude/settings.json ~/work-setup/claude/settings.json", r.stdout
        )
        self.assertIn("◐ skip 'model' from ~/work-setup/claude/settings.json:", r.stdout)
        self.assertEqual(self.state_copy().read_text(), self.settings().read_text())
        r = self.run_install(env={"XDG_STATE_HOME": str(self.tmp / "state")})
        self.assertNotIn("write", r.stdout)
        self.assertIn("◐ skip 'model'", r.stdout)

    def test_changed_merged_settings_are_kept_and_shown(self):
        env = {"XDG_STATE_HOME": str(self.tmp / "state")}
        work = self.layer_settings({"permissions": {"allow": ["a"]}})
        self.run_install("claude", env=env)
        self.settings().write_text(self.settings().read_text().replace('"a"', '"by-hand"'))
        r = self.run_install("--diff", env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn('+      "by-hand"', r.stdout)
        (work / "claude" / "settings.json").write_text('{"permissions": {"allow": ["b"]}}')
        r = self.run_install(env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("changed since the last install", r.stderr)
        r = self.run_install("--yes", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        backups = list(self.settings().parent.glob("settings.json.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertIn("by-hand", backups[0].read_text())
        self.assertIn('"b"', self.settings().read_text())

    def test_wrong_layer_settings_stop_before_any_change(self):
        for text, message in (("{nope", "is not valid JSON"), ("[]", "must hold a JSON object")):
            work = self.layer_settings({})
            (work / "claude" / "settings.json").write_text(text)
            r = self.run_install("claude")
            self.assertEqual(r.returncode, 1, text)
            self.assertIn(f"~/work-setup/claude/settings.json {message}", r.stderr)
            self.assertFalse((self.home / ".claude").exists(), text)

    def test_settings_go_back_to_a_link_when_the_layer_drops_them(self):
        env = {"XDG_STATE_HOME": str(self.tmp / "state")}
        work = self.layer_settings({"permissions": {"allow": ["a"]}})
        self.run_install("claude", env=env)
        (work / "claude" / "settings.json").unlink()
        r = self.run_install(env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.settings().is_symlink())
        self.assertEqual(list(self.settings().parent.glob("settings.json.bak-*")), [])
        self.assertFalse(self.state_copy().exists())

    def test_layer_settings_are_merged_in_a_copy_install(self):
        self.layer_settings({"permissions": {"allow": ["a"]}})
        r = self.run_install("--copy", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('"a"', self.settings().read_text())
        state = self.home / ".local" / "state" / "agent-setup" / "merged" / ".claude"
        self.assertTrue((state / "settings.json").is_file())

    # --- MCP servers

    FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
log = Path(os.environ["HOME"]) / "claude-calls"
with log.open("a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
config = Path(os.environ["HOME"]) / ".claude.json"
data = json.loads(config.read_text()) if config.exists() else {}
name, spec = sys.argv[5], json.loads(sys.argv[6])
if name in data.setdefault("mcpServers", {}):
    sys.exit("MCP server " + name + " already exists in user config")
data["mcpServers"][name] = {**spec, "args": spec.get("args", [])}
config.write_text(json.dumps(data))
"""

    def layer_mcp(self, servers):
        work = self.extra()
        (work / "mcp").mkdir(exist_ok=True)
        (work / "mcp" / "servers.json").write_text(json.dumps({"mcpServers": servers}))
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        fake = bin_dir / "claude"
        fake.write_text(self.FAKE_CLAUDE)
        fake.chmod(0o755)
        self.env["PATH"] = f"{bin_dir}:/usr/bin:/bin"
        return work

    def calls(self):
        log = self.home / "claude-calls"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def test_layer_mcp_server_is_added_once(self):
        spec = {"type": "stdio", "command": "sh", "args": ["-c", "exec {skills}/x/run"]}
        self.layer_mcp({"browser": spec})
        r = self.run_install("--dry-run", "claude")
        self.assertIn("add MCP server browser from ~/work-setup/mcp/servers.json", r.stdout)
        self.assertEqual(self.calls(), [])
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        (call,) = self.calls()
        self.assertEqual(call[:5], ["mcp", "add-json", "--scope", "user", "browser"])
        skills = str(self.home / ".claude" / "skills")
        self.assertEqual(json.loads(call[5])["args"], ["-c", f"exec {skills}/x/run"])
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("already up to date", r.stdout)

    def test_differing_mcp_server_is_kept_and_named(self):
        self.layer_mcp({"browser": {"command": "new"}})
        (self.home / ".claude.json").write_text('{"mcpServers": {"browser": {"command": "old"}}}')
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertIn("◐ keep MCP server browser as Claude Code has it", r.stdout)
        self.assertIn("claude mcp remove --scope user browser, then install", r.stdout)

    def test_mcp_server_named_like_the_repos_is_skipped(self):
        self.layer_mcp({"qa-browser": {"command": "x"}})
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertIn("◐ skip MCP server qa-browser from ~/work-setup/mcp/servers.json", r.stdout)

    def test_wrong_mcp_server_stops_before_any_change(self):
        for servers in ({"-x": {"command": "x"}}, {"a b": {}}, {"ok": "text"}):
            self.layer_mcp(servers)
            r = self.run_install("claude")
            self.assertEqual(r.returncode, 1, servers)
            self.assertIn("~/work-setup/mcp/servers.json: server", r.stderr)
            self.assertFalse((self.home / ".claude").exists(), servers)
            self.assertEqual(self.calls(), [])

    def test_mcp_servers_are_only_for_claude(self):
        self.layer_mcp({"browser": {"command": "x"}})
        r = self.run_install("copilot")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [])

    # --- status

    def run_git(self, cwd, *args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
            cwd=cwd,
            env={**self.env, "GIT_CONFIG_NOSYSTEM": "1"},
            check=True,
            capture_output=True,
        )

    def make_repo(self, path, remote=True):
        """path as a git repo with one commit, pushed to a bare remote when remote is true."""
        path.mkdir(parents=True, exist_ok=True)
        (path / ".gitignore").write_text("__pycache__/\n")
        self.run_git(path, "init", "-q", "-b", "main")
        self.run_git(path, "add", "-A")
        self.run_git(path, "commit", "-q", "--allow-empty", "-m", "start")
        if remote:
            bare = self.tmp / f"{path.name}.git"
            self.run_git(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare))
            self.run_git(path, "remote", "add", "origin", str(bare))
            self.run_git(path, "push", "-q", "-u", "origin", "main")

    def test_status_in_sync(self):
        self.make_repo(self.repo)
        r = self.run_install("--status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"✓ \S*repo\s+main, in sync")
        self.assertIn("only updates what git knows", r.stderr)

    def test_status_names_what_to_do(self):
        self.make_repo(self.repo)
        (self.repo / "new.md").write_text("x\n")
        work = self.extra()
        self.make_repo(work, remote=False)
        r = self.run_install("--status", env={"NO_COLOR": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("main, 1 uncommitted file", r.stdout)
        self.assertRegex(r.stdout, r"◐ ~/work-setup +main, no remote, so not backed up")
        self.assertIn("  add a remote to ~/work-setup", r.stdout)
        self.run_git(self.repo, "add", "-A")
        self.run_git(self.repo, "commit", "-q", "-m", "x")
        r = self.run_install("--status")
        self.assertIn("main, 1 commit to push", r.stdout)
        self.assertIn(f"git -C {self.repo} push", r.stdout)

    def test_status_without_git(self):
        r = self.run_install("--status")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a git repository", r.stdout)

    def test_status_takes_no_other_options(self):
        r = self.run_install("--status", "--dry-run")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--status takes no other options", r.stderr)

    # --- add

    def extra_lines(self):
        extra = self.tmp / "config" / "agent-setup" / "extra"
        return extra.read_text().splitlines() if extra.exists() else []

    def test_add_folder(self):
        work = self.extra()
        (self.tmp / "config" / "agent-setup" / "extra").unlink()
        r = self.run_install("--add", str(work), "claude")
        self.assertEqual(r.returncode, 1)
        self.assertIn("run again with --yes", r.stderr)
        self.assertEqual(self.extra_lines(), [])
        r = self.run_install("--dry-run", "--add", str(work), "claude")
        self.assertIn("add ~/work-setup to", r.stdout)
        self.assertIn("work-skill", os.listdir(work / "skills"))
        self.assertEqual(self.extra_lines(), [])
        r = self.run_install("--yes", "--add", str(work), "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.extra_lines(), ["~/work-setup"])
        self.assertTrue((self.home / ".claude" / "skills" / "work-skill").is_symlink())
        r = self.run_install("--yes", "--add", "~/work-setup")
        self.assertIn("~/work-setup is already in", r.stderr)
        self.assertEqual(self.extra_lines(), ["~/work-setup"])

    def test_add_clones_a_url_next_to_the_repo(self):
        source = self.tmp / "src" / "personal"
        (source / "skills" / "mine").mkdir(parents=True)
        (source / "skills" / "mine" / "SKILL.md").write_text("mine\n")
        self.make_repo(source, remote=False)
        url = f"file://{source}"
        env = {"HOME": str(self.tmp)}
        r = self.run_install("--yes", "--add", url, "claude", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.tmp / "personal" / "skills" / "mine" / "SKILL.md").is_file())
        self.assertEqual(self.extra_lines(), ["~/personal"])
        self.assertTrue((self.tmp / ".claude" / "skills" / "mine").is_symlink())
        r = self.run_install("--yes", "--add", url, env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "~/personal already exists. If it is that repo, run: install --add ~/personal", r.stderr
        )

    def test_wrong_add_stops_before_any_change(self):
        cases = (
            ("-x:y", "is neither a folder nor a git URL"),
            ("nothing-here", "is neither a folder nor a git URL"),
            (str(self.repo), "is this repo itself"),
            ("https://user:secret@host.example/x/..", "can't tell the repo's name"),
        )
        for source, message in cases:
            r = self.run_install("--yes", f"--add={source}", "claude")
            self.assertEqual(r.returncode, 1, source)
            self.assertIn(message, r.stderr)
            self.assertNotIn("secret", r.stderr)
            self.assertFalse((self.home / ".claude").exists(), source)
        r = self.run_install(
            "--yes", "--add", "file:///nowhere/x.git", "claude", env={"HOME": str(self.tmp)}
        )
        self.assertEqual(r.returncode, 1)
        self.assertIn("git couldn't clone file:///nowhere/x.git; nothing was added", r.stderr)
        self.assertEqual(self.extra_lines(), [])

    # --- layers inside the repo

    def layer(self):
        layer = self.repo / "layers" / "personal"
        (layer / "skills" / "mine").mkdir(parents=True)
        (layer / "skills" / "mine" / "SKILL.md").write_text("mine\n")
        return layer

    def test_layer_in_the_repo_is_installed(self):
        layer = self.layer()
        (self.repo / "layers" / "empty").mkdir()
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        link = self.home / ".claude" / "skills" / "mine"
        self.assertEqual(os.path.realpath(link), str((layer / "skills" / "mine").resolve()))
        self.assertFalse((self.home / ".claude" / "skills" / "empty").exists())
        (layer / "skills" / "qa").mkdir()
        r = self.run_install()
        self.assertIn(f"◐ skip {self.repo}/layers/personal/skills/qa:", r.stdout)

    def test_detached_layer_is_switched_to_its_branch(self):
        layer = self.layer()
        self.make_repo(layer)
        self.run_git(layer, "commit", "-q", "--allow-empty", "-m", "two")
        self.run_git(layer, "checkout", "-q", "--detach", "HEAD~1")
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("switch", r.stderr)
        self.assertIn("from a detached HEAD to its branch main", r.stderr)
        head = subprocess.run(
            ["git", "-C", str(layer), "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(head.stdout.strip(), "main")

    def test_detached_layer_with_changes_is_left_alone(self):
        layer = self.layer()
        self.make_repo(layer)
        self.run_git(layer, "checkout", "-q", "--detach")
        (layer / "new.md").write_text("x\n")
        r = self.run_install("claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("on a detached HEAD: it has uncommitted changes", r.stderr)
        head = subprocess.run(
            ["git", "-C", str(layer), "symbolic-ref", "-q", "HEAD"],
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(head.returncode, 0)

    # --- sandbox tools

    def path_with(self, *commands):
        bin_dir = Path(tempfile.mkdtemp(dir=self.tmp))
        for name in ("git", *commands):
            tool = bin_dir / name
            tool.write_text("#!/bin/sh\nexit 0\n")
            tool.chmod(0o755)
        return {"PATH": str(bin_dir)}

    def test_missing_sandbox_tools_are_named(self):
        r = self.run_install("--dry-run", "claude", env=self.path_with("socat"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(
            "◐ Claude Code's sandbox is on in settings.json, but bubblewrap is missing", r.stderr
        )
        self.assertIn("Install: sudo apt install bubblewrap (Debian, Ubuntu)", r.stderr)
        r = self.run_install("claude", env=self.path_with())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bubblewrap and socat are missing", r.stderr)
        self.assertIn("sudo pacman -S bubblewrap socat", r.stderr)

    def test_no_sandbox_note_with_the_tools_or_for_copilot(self):
        r = self.run_install("--dry-run", "claude", env=self.path_with("bwrap", "socat"))
        self.assertNotIn("sandbox", r.stderr)
        r = self.run_install("--dry-run", "copilot", env=self.path_with())
        self.assertNotIn("sandbox", r.stderr)

    def test_wrong_extra_lines_stop_before_any_change(self):
        cases = (
            ("work-setup", "is not a full path"),
            ("~/missing", "is not a folder"),
            ("~/work-setup/skills/work-skill/SKILL.md", "is not a folder"),
            (str(self.repo), "is this repo itself"),
            (f"{self.repo}/../repo", "is this repo itself"),
        )
        for line, message in cases:
            self.extra(line)
            r = self.run_install("claude")
            self.assertEqual(r.returncode, 1, line)
            self.assertIn(f"extra line 1: {line} {message}", r.stderr)
            self.assertFalse((self.home / ".claude").exists(), line)

    def test_copilot_home_variable(self):
        target = self.tmp / "copilot-home"
        r = self.run_install("copilot", env={"COPILOT_HOME": str(self.home / "elsewhere")})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.home / "elsewhere" / "copilot-instructions.md").is_file())
        self.assertFalse(target.exists())

    def test_target_outside_home_is_refused(self):
        (self.repo / "evil").mkdir()
        (self.repo / "evil" / "targets").write_text("home ~/.evil\nlink instructions.md ../../x\n")
        r = self.run_install("evil")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("outside the home folder", r.stderr)
        self.assertFalse((self.home / ".evil").exists())

    def test_instructions_outside_home_is_refused(self):
        (self.repo / "evil").mkdir()
        (self.repo / "evil" / "targets").write_text("home ~/.evil\ninstructions ../x.md\n")
        r = self.run_install("evil")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("instructions ../x.md is outside the home folder", r.stderr)

    # --- saved choice

    def test_choice_is_saved_under_xdg_config_home(self):
        self.run_install("--copy", "claude")
        saved = (self.tmp / "config" / "agent-setup" / "tools").read_text()
        self.assertIn("tool claude", saved)
        self.assertIn("mode copy", saved)

    def test_choice_without_xdg_config_home(self):
        env = dict(self.env)
        del env["XDG_CONFIG_HOME"]
        self.env = env
        self.run_install("claude")
        self.assertTrue((self.home / ".config" / "agent-setup" / "tools").is_file())

    def git_repo(self):
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "t"], check=True)

    def change_installed(self):
        self.run_install("--copy", "claude")
        installed = self.home / ".claude" / "AGENTS.md"
        installed.write_text(installed.read_text() + "- extra\n")

    def test_diff_and_sync_back(self):
        self.git_repo()
        self.change_installed()
        r = self.run_install("--diff")
        self.assertEqual(r.returncode, 1)
        self.assertIn("+- extra", r.stdout)
        r = self.run_install("--sync-back")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.repo / "instructions.md").read_text().endswith("- extra\n"))
        self.assertEqual(self.run_install("--diff").returncode, 0)

    def test_sync_back_keeps_uncommitted_changes_without_yes(self):
        self.git_repo()
        self.change_installed()
        repo_file = self.repo / "instructions.md"
        repo_file.write_text(repo_file.read_text() + "- uncommitted\n")
        r = self.run_install("--sync-back")
        self.assertEqual(r.returncode, 1)
        self.assertIn("uncommitted changes", r.stderr)
        self.assertIn("- uncommitted", repo_file.read_text())

    def test_sync_back_prompt_defaults_to_no_on_uncommitted_changes(self):
        self.git_repo()
        self.change_installed()
        repo_file = self.repo / "instructions.md"
        repo_file.write_text(repo_file.read_text() + "- uncommitted\n")
        code, err, _ = self.run_tty("", args=("--sync-back",))
        self.assertEqual(code, 1)
        self.assertIn("Proceed? [y/N]", err)
        self.assertIn("Cancelled; nothing was changed.", err)
        self.assertIn("- uncommitted", repo_file.read_text())

    def test_dry_run_changes_nothing(self):
        r = self.run_install("--dry-run", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Would do (dry run, nothing is changed):", r.stdout)
        self.assertRegex(r.stdout, r"add \d+ links into \S+: AGENTS.md, CLAUDE.md, .* and \d+ more")
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse((self.tmp / "config").exists())

    # --- prompts

    def test_prompt_enter_picks_found_tools_and_confirms(self):
        (self.home / ".claude").mkdir()
        code, err, out = self.run_tty("", "")
        self.assertEqual(code, 0, err)
        self.assertIn("1) Claude Code", err)
        self.assertIn("found (~/.claude)", err)
        self.assertIn("(Enter: 1, the found one):", err)
        self.assertIn("Proceed? [Y/n]", err)
        self.assertIn("Installed for Claude Code.", out)
        self.assertFalse((self.home / ".copilot").exists())

    def test_prompt_colors_default_and_found(self):
        (self.home / ".claude").mkdir()
        code, err, _ = self.run_tty("", "")
        self.assertEqual(code, 0, err)
        self.assertIn("[\x1b[35mY\x1b[0m/n]", self.raw)
        self.assertIn("Enter: \x1b[35m1\x1b[0m, the found one", self.raw)
        self.assertIn("\x1b[32m✓ found (~/.claude)\x1b[0m", self.raw)

    def test_prompt_no_color(self):
        (self.home / ".claude").mkdir()
        for env in ({"NO_COLOR": "1"}, {"TERM": "dumb"}):
            code, err, _ = self.run_tty("", "", env=env)
            self.assertEqual(code, 0, err)
            self.assertNotIn("\x1b[", self.raw, env)
            self.assertIn("Proceed? [Y/n]", self.raw)
            shutil.rmtree(self.home / ".claude")
            shutil.rmtree(self.tmp / "config")
            (self.home / ".claude").mkdir()

    def test_piped_output_has_no_color(self):
        r = self.run_install("--dry-run", "claude", "nosuchtool")
        self.assertNotIn("\x1b[", r.stdout + r.stderr)

    def test_prompt_without_found_tool_has_no_default(self):
        code, err, _ = self.run_tty("", None)
        self.assertEqual(code, 1)
        self.assertIn("(Enter: pick at least one):", err)
        self.assertIn("there is no default", err)

    def test_prompt_range_picks_both(self):
        code, err, out = self.run_tty("1-2", "y")
        self.assertEqual(code, 0, err)
        self.assertIn("Installed for Claude Code and GitHub Copilot", out)

    def test_prompt_end_of_input_cancels(self):
        code, err, _ = self.run_tty(None)
        self.assertEqual(code, 1)
        self.assertIn("Cancelled; nothing was changed.", err)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_prompt_end_of_input_at_confirm_cancels(self):
        code, err, _ = self.run_tty("1", None)
        self.assertEqual(code, 1)
        self.assertIn("Cancelled; nothing was changed.", err)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_prompt_wrong_input_asks_again_and_n_cancels(self):
        code, err, _ = self.run_tty("7", "1-2", "x", "n")
        self.assertEqual(code, 1)
        self.assertIn("7 isn't on the list", err)
        self.assertIn("Type y or n (Enter: y).", err)
        self.assertIn("Cancelled; nothing was changed.", err)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_ctrl_c_at_a_prompt_changes_nothing(self):
        code, err, _ = self.run_tty("^C")
        self.assertEqual(code, 130)
        self.assertIn("Interrupted; nothing was changed.", err)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_no_input_never_prompts(self):
        (self.home / ".claude").mkdir()
        code, err, _ = self.run_tty(args=("--no-input",))
        self.assertEqual(code, 2)
        self.assertNotIn("Your choice", err)


if __name__ == "__main__":
    unittest.main()
