"""Tests for hooks/standards-gate.py: which shell commands count as read-only.

Run from this folder: python3 -m unittest
"""

import importlib.util
import os
import unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "claude", "hooks", "standards-gate.py")
spec = importlib.util.spec_from_file_location("standards_gate", HOOK)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

READ_ONLY = [
    "cat f",
    "head -n 5 f | grep x",
    "grep -n 'a$|(b)' f",
    'grep -rn "x(" .',
    "ls -la > /dev/null 2>&1",
    "cat f 2>/dev/null",
    "cd sub && ls",
    "wc -l a b; pwd",
    "echo 'a # b'",
    "git status",
    "git --no-pager log -n 3",
    "git -P diff HEAD~1",
    "git show HEAD:f",
    "git ls-files",
    "git blame f",
    "go doc fmt",
    "standards find wcag contrast",
    "standards show 1.4.3",
    "standards tools",
    "doc-check docs/QA.md t.md",
    "realpath .; stat f",
    "~/.claude/scripts/doc-check docs/STANDARDS.md t.md",
    "~/.claude/skills/standards/standards find contrast",
]

WRITES = [
    # shell syntax
    "echo hi > x",
    "echo hi >> x",
    "echo hi >& out",
    "echo hi >&out",
    "echo hi <> newfile",
    "echo hi | tee x",
    "echo $(rm x)",
    "echo `rm x`",
    'echo "$(rm x)"',
    "cat <(touch x)",
    "diff f >(touch x)",
    "ls # note\nrm -rf x",
    "cat a#; rm -rf x",
    "{ rm x; }",
    "(rm x)",
    # variables and paths
    "X=rm; $X f",
    "X='touch ./cat'; $X",
    "GIT_EXTERNAL_DIFF=x git diff",
    "GIT_CONFIG_PARAMETERS=\"'core.fsmonitor'='x'\" git status",
    "export GIT_PAGER=x; git log",
    "./test",
    "scripts/cat f",
    "/usr/bin/rm x",
    # commands not on the list
    "rm x",
    "sed -i s/a/b/ f",
    'sed -n "w out.txt" f',
    "awk -f prog.awk f",
    "sort -o out f",
    "sort --out=x f",
    "sort --compress-program=x f",
    "uniq - out",
    "tree -R -H . -L 1",
    "rg --hostname-bin=x y",
    "file -C -m x",
    "find . -delete",
    "command rm x",
    "less f",
    "make",
    # git
    "git commit -m x",
    "git -c core.fsmonitor=x status",
    "git -C sub checkout main",
    "git --namespace status checkout -- .",
    "git --git-dir status checkout main",
    "git diff --output=x",
    "git log --output x",
    "git grep -O x y",
    # go
    "go test ./...",
    "go env -w GOFLAGS=x",
    "go env --w GOFLAGS=x",
    "go list -export -toolexec=x .",
    "go -C doc generate",
    # standards script
    "standards update wcag2ict",
    "standards rebuild cwe",
    "~/.claude/skills/standards/standards update cwe",
    "~/bin/cat f",
]


class CommandProblem(unittest.TestCase):
    def test_read_only_commands_pass(self):
        for command in READ_ONLY:
            with self.subTest(command=command):
                self.assertIsNone(gate.command_problem(command))

    def test_writing_commands_are_blocked(self):
        for command in WRITES:
            with self.subTest(command=command):
                self.assertIsNotNone(gate.command_problem(command))

    def test_reason_names_the_problem(self):
        self.assertIn("rm", gate.command_problem("rm x"))
        self.assertIn(">", gate.command_problem("echo hi > x"))
        self.assertIn("git checkout", gate.command_problem("git checkout main"))
        self.assertIn("standards update", gate.command_problem("standards update cwe"))


class ProjectRoot(unittest.TestCase):
    def test_claude_home_is_not_a_project(self):
        memory = os.path.join(gate.CLAUDE_HOME, "projects", "x", "memory")
        self.assertIsNone(gate.project_root(memory))
        self.assertIsNone(gate.project_root(gate.CLAUDE_HOME))


if __name__ == "__main__":
    unittest.main()
