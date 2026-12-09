"""Tests that the Mermaid diagrams in the docs match the repo.

Run from this folder: python3 -m unittest
"""

import re
import unittest
from pathlib import Path

REPO = (Path(__file__).parent / "..").resolve()
DOCS = [REPO / "README.md", *sorted((REPO / "docs").glob("*.md"))]
QA_SKILL = REPO / "skills" / "qa" / "SKILL.md"

# Roles and steps of the change flow; each must be in the README diagram and in the qa skill.
FLOW_TERMS = [
    "acceptance criteria",
    "proof tools",
    "criteria reviewer",
    "bug review",
    "security review",
    "tester",
    "test container",
]

BLOCK = re.compile(r"^```mermaid\n(.*?)^```", re.MULTILINE | re.DOTALL)
LABEL = re.compile(r'"([^"]*)"')
PATH = re.compile(r"(?<![\w~/.])([\w.-]+/(?:[\w.-]+/?)*|[\w-]+\.(?:md|json|toml|py))(?![\w/])")


def blocks(path):
    return BLOCK.findall(path.read_text())


def labels(block):
    return [re.sub(r"<br\s*/?>", " ", label) for label in LABEL.findall(block)]


def text(block):
    return " ".join(labels(block)).lower()


class DiagramTest(unittest.TestCase):
    def test_paths_in_diagrams_exist(self):
        for doc in DOCS:
            for block in blocks(doc):
                for label in labels(block):
                    for path in PATH.findall(label):
                        with self.subTest(doc=doc.name, path=path):
                            self.assertTrue(
                                (REPO / path).exists(),
                                f"{doc.name}: a diagram names {path}, which the repo doesn't have; "
                                "fix the diagram or the path.",
                            )

    def test_change_flow_matches_qa_skill(self):
        flow = [b for b in blocks(REPO / "README.md") if "acceptance criteria" in text(b)]
        self.assertEqual(len(flow), 1, "README.md needs one Mermaid diagram of the change flow.")
        skill = " ".join(QA_SKILL.read_text().lower().split())
        for term in FLOW_TERMS:
            with self.subTest(term=term):
                self.assertIn(
                    term, text(flow[0]), f"The change flow diagram in README.md lacks '{term}'."
                )
                self.assertIn(
                    term,
                    skill,
                    f"skills/qa/SKILL.md no longer says '{term}'; update the README diagram "
                    "and FLOW_TERMS to its new words.",
                )

    def test_path_pattern(self):
        found = PATH.findall("Shared skills/ and mcp/servers.json, ~/.claude, instructions.md")
        self.assertEqual(found, ["skills/", "mcp/servers.json", "instructions.md"])


if __name__ == "__main__":
    unittest.main()
