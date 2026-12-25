"""STD-10 (STQ-13): a content release changes content only.

`validate NEW --content-release-of OLD` checks NEW as a content release of OLD: a monthly program, new recipes, a
seasonal note. It keeps the id, raises the version, and changes nothing that sets what the agent may do or how it
behaves. Tools, destinations, permissions, instructions, persona, memory, safety, limits, model, UI and listing
fields need a new package version that each person adopts (CPK-02), not a content release.

Fail-closed: a change passes only when it sits in a content place below; anything else is refused and named.
Stdlib only, offline.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from . import edit_ops, templates as T

# Manifest places a content release may change (RFC 6901 first token), plus /license/notes (a label such as SRA-04's
# "not reviewed", never behaviour). `updates` is checked per entry: a new or
# changed entry must be (and stay) kind "content".
CONTENT_KEYS = ("version", "knowledge", "programs", "content", "tests")
# Manifest places whose string values name content files (a content update's file counts too).
CONTENT_FILE_KEYS = ("knowledge", "programs", "content", "tests")


def _read(root: Path) -> dict:
    """{"manifest", "files"} for edit_ops.diff: every file but agent.json, text as text, anything else by digest."""
    files: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel == T.MANIFEST or any(part.startswith(".") for part in Path(rel).parts):
            continue
        data = p.read_bytes()
        try:
            files[rel] = data.decode("utf-8")
        except UnicodeDecodeError:
            files[rel] = "sha256:" + hashlib.sha256(data).hexdigest()
    return files


def _strings(value) -> set[str]:
    if isinstance(value, str):
        return {value}
    if isinstance(value, dict):
        return set().union(*(_strings(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(_strings(v) for v in value)) if value else set()
    return set()


def _updates(manifest: dict) -> list[dict]:
    ups = manifest.get("updates")
    return [u for u in ups if isinstance(u, dict)] if isinstance(ups, list) else []


def _file_places(manifest: dict) -> set[str]:
    """Strings this manifest gives outside its content places: a file named there (instructions_file, a behaviour or
    permission update's file, the licence file) is behaviour, even when a content place names it too."""
    rest = {k: v for k, v in manifest.items() if k not in CONTENT_FILE_KEYS and k != "updates"}
    other = _strings(rest)
    other |= set().union(set(), *(_strings(u) for u in _updates(manifest) if u.get("kind") != "content"))
    return other


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def content_release_errors(old_manifest: dict, old_root: Path, new_manifest: dict, new_root: Path) -> list[str]:
    """Refusals for NEW as a content release of OLD (both already valid agent packages); [] when it is one."""
    errors: list[str] = []
    if new_manifest["id"] != old_manifest["id"]:
        errors.append(f"[STD-10.release] a content release keeps the id: '{old_manifest['id']}' became "
                      f"'{new_manifest['id']}'")
        return errors
    if _version(new_manifest["version"]) <= _version(old_manifest["version"]):
        errors.append(f"[STD-10.release] a content release raises the version: {old_manifest['version']} -> "
                      f"{new_manifest['version']}")
    old_ups = _updates(old_manifest)
    new_ups = _updates(new_manifest)
    named_elsewhere = _file_places(old_manifest) | _file_places(new_manifest)
    behaviour: list[str] = []
    for change in edit_ops.diff({"manifest": old_manifest, "files": {}}, {"manifest": new_manifest, "files": {}}):
        tokens = T.parse_pointer(change["pointer"])
        top = tokens[0] if tokens else ""
        if top in CONTENT_KEYS or tokens == ["license", "notes"]:
            continue
        if top == "updates":
            if len(tokens) >= 2 and tokens[1].isdigit():
                i = int(tokens[1])
                touched = old_ups[i:i + 1] + new_ups[i:i + 1]
            else:  # the list as a whole (an entry removed, or the list added or dropped)
                touched = old_ups + new_ups
            if all(u.get("kind") == "content" for u in touched):
                continue
        behaviour.append(change["pointer"])
    old_files, new_files = _read(old_root), _read(new_root)
    for path in sorted(set(old_files) | set(new_files)):
        if old_files.get(path) == new_files.get(path):
            continue
        # A file is behaviour when a place other than knowledge, programs, content, tests or a content update names
        # it (instructions_file, a behaviour or permission update, the licence file); a content file, or a file
        # no manifest names (never loaded), is not.
        if path not in named_elsewhere:
            continue
        behaviour.append(f"{path}#")
    if behaviour:
        errors.append("[STD-10.content_release] a content release changes content only (knowledge, programs, "
                      "content, tests, content updates); these change what the agent may do or how it behaves "
                      f"and need a new package version that each person adopts (CPK-02): {', '.join(behaviour)}")
    return errors
