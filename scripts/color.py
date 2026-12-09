"""Terminal colors by role for the Python scripts; the roles come from the table in
../skills/ux/colors.md (Terminal column).

Plain when the stream isn't a terminal, NO_COLOR is set, TERM is dumb or the roles file is
missing. A role may also be attribute and color names, e.g. "bold".
"""

import os
import sys
from pathlib import Path

NAMES = {
    "bold": "1",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
}
ROLES_FILE = Path(__file__).resolve().parent.parent / "skills" / "ux" / "colors.md"


def codes(names):
    """Attribute and color names to SGR codes, e.g. "bold cyan" -> "1;36"."""
    return ";".join(NAMES[n] for n in names.split() if n in NAMES)


def load_roles():
    """Role -> SGR codes, from the roles table rows whose Terminal column names a color."""
    try:
        lines = ROLES_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    roles = {}
    for line in lines:
        cells = [c.strip() for c in line.split("|")]
        if len(cells) == 8 and codes(cells[6]):
            roles[cells[1]] = codes(cells[6])
    return roles


ROLES = load_roles()


def enabled(stream):
    return (
        ROLES is not None
        and stream.isatty()
        and not os.environ.get("NO_COLOR")
        and os.environ.get("TERM") != "dumb"
    )


def paint(role, text, stream=None):
    """TEXT in the role's color when the stream (default stdout) shows colors."""
    if not enabled(stream or sys.stdout):
        return text
    c = ROLES[role] if role in ROLES else codes(role)
    return f"\033[{c}m{text}\033[0m" if c else text
