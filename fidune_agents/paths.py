"""Where the runner reads its data files from (review A-F3, 2026-12-27).

Each data file lives once, in the clone: `spec/` (the frozen schema revisions, the component schemas, the review
gates, the floor's pending list, the report and template schemas) and `templates/`. The ports and the docs point
there. A wheel (`pip install <clone>`) ships the ones the runner reads as package data, `fidune_agents/_spec/` and
`fidune_agents/_templates/`, mapped from those same folders (pyproject.toml `[tool.setuptools.package-dir]`), so there
is no second copy to keep equal. Inside a clone those two folders do not exist and the clone's own are read.

    SPEC, TEMPLATES   the folder to read from (installed: the packaged one; in a clone: spec/, templates/)
    in_clone()        the clone's root, or None when the package runs installed
    need_clone(cmd)   the clone's root for a command that works only there (the generators, the rule registry, the
                      catalogue list, the default suite, the skill's sums); otherwise one line on stderr and exit 2

tests/test_installed.py builds the wheel, installs it into a new venv and runs the creator's commands with it.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_PARENT = HERE.parent


def _data(name: str) -> Path:
    packaged = HERE / f"_{name}"
    return packaged if packaged.is_dir() else _PARENT / name


SPEC = _data("spec")
TEMPLATES = _data("templates")


def in_clone() -> Path | None:
    if (HERE / "_spec").is_dir():
        return None
    if (_PARENT / "tools").is_dir() and (_PARENT / "spec" / "FORMAT.md").is_file():
        return _PARENT
    return None


def need_clone(command: str) -> Path:
    root = in_clone()
    if root is None:
        print(f"{command}: run it in a clone of fidune-agents (it reads the clone's spec/, tools/ and tests/, which "
              "are not installed with the package)", file=sys.stderr)
        raise SystemExit(2)
    return root
