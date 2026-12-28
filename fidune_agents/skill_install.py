"""`fidune-agents skill install`: copy the Fidune Studio skill this package ships into Claude Code's skills folder.

The wheel carries the skill under `fidune_agents/skill_data/` in the repository's own layout (`skills/fidune-studio/...`
and the two `spec/` files `SHA256SUMS` lists; pyproject.toml `package-dir`), so the same check as Fidune's builder
(`skill_files.builder_door`: every file listed, every byte matching, nothing unlisted) runs before anything is copied.
A source checkout uses the repository itself.

Installed layout, in `<skills folder>/fidune-studio/`: the skill folder's files as they are (SKILL.md, rules/,
starters/, scripts/, SHA256SUMS, ...) and `spec/edit-ops.md`, `spec/vectors/edit-ops-v1.json`. The skills folder is
`--dir`, else `$CLAUDE_CONFIG_DIR/skills`, else `~/.claude/skills`.

An existing copy is left alone unless it is already this exact copy (nothing to do) or `--replace` is given; a replaced
copy is renamed to `fidune-studio.previous-<UTC time>`, never deleted. The new copy is written next to the target and
renamed into place, so a failure leaves the old copy as it was.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import skill_files as SF

NAME = SF.SKILL.name  # "fidune-studio"
PACKAGED = Path(__file__).resolve().parent / "skill_data"


def source_root() -> Path:
    """Where this install's skill files are: the packaged copy in a wheel, else the repository."""
    return PACKAGED if (PACKAGED / SF.SUMS).is_file() else SF.ROOT


def default_dir() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base).expanduser() if base else Path.home() / ".claude") / "skills"


def _installed_path(rel: str) -> str:
    """A repository path from SHA256SUMS -> its path inside the installed skill folder."""
    prefix = SF.SKILL.as_posix() + "/"
    return rel[len(prefix):] if rel.startswith(prefix) else rel


def planned(root: Path) -> dict[str, bytes]:
    """{installed path: bytes}: every file SHA256SUMS lists, checked (raises SkillFilesError), plus SHA256SUMS."""
    out = {_installed_path(rel): data for rel, data in SF.builder_door(root).items()}
    out[_installed_path(SF.SUMS.as_posix())] = (root / SF.SUMS).read_bytes()
    return out


def _version(files: dict[str, bytes]) -> str:
    try:
        return str(json.loads(files["skill.json"].decode("utf-8"))["version"])
    except (KeyError, ValueError, UnicodeDecodeError, TypeError):
        return "unknown"


def _read_tree(folder: Path) -> dict[str, bytes] | None:
    if not folder.is_dir():
        return None
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def install(skills_dir: Path | None = None, *, replace: bool = False, root: Path | None = None,
            out=print, err=None) -> int:
    """0 installed or already this copy; 1 the packaged skill fails its check, or a different copy is there and
    `replace` is off (nothing changed)."""
    err = err or (lambda s: print(s, file=sys.stderr))
    root = root or source_root()
    try:
        files = planned(root)
    except SF.SkillFilesError as e:
        err(f"The skill files in this install fail their SHA256SUMS check ({e}). Nothing was copied. "
            "Reinstall fidune-agents.")
        return 1
    version = _version(files)
    skills_dir = Path(skills_dir).expanduser() if skills_dir else default_dir()
    target = skills_dir / NAME
    present = target.exists() or target.is_symlink()
    if present:
        there = _read_tree(target) if not target.is_symlink() else None
        if there == files:
            out(f"The Fidune Studio skill v{version} is already in {target}; nothing changed.")
            return 0
        if not replace:
            old = _version(there) if there else "unknown"
            err(f"{target} already holds a different copy of the skill (version {old}). Nothing was changed.\n"
                f"To replace it: fidune-agents skill install --replace (the old copy is kept as "
                f"{NAME}.previous-<time>).")
            return 1
    skills_dir.mkdir(parents=True, exist_ok=True)
    tmp = skills_dir / f".{NAME}.installing-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        for rel, data in files.items():
            f = tmp / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            f.chmod(0o755 if rel.endswith(".sh") else 0o644)
        backup = None
        if present:
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
            backup = skills_dir / f"{NAME}.previous-{stamp}"
            n = 1
            while backup.exists() or backup.is_symlink():
                n += 1
                backup = skills_dir / f"{NAME}.previous-{stamp}-{n}"
            target.rename(backup)
        tmp.rename(target)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        err(f"Could not install into {target}: {e}")
        return 1
    out(f"Installed the Fidune Studio skill v{version} in {target} ({len(files)} files, each checked against "
        "SHA256SUMS).")
    if backup is not None:
        out(f"The old copy is in {backup}.")
    out("Claude Code loads it in a new session. Checks: sh " + str(target / "scripts" / "check.sh") + " <folder>")
    return 0
