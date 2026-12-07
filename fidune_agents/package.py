"""Load and check a Fidune agent package.

Three ways to submit the same thing:
  1. a folder holding agent.json and the files it names,
  2. one self-contained .json file (everything inline),
  3. one Markdown agent card (.md), see card.py.

Loading never grants anything: requested_capabilities are only a request. The runtime
grants a capability when the platform catalog has it AND the user allowed it (gateway.py).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .card import CardError, card_to_manifest
from .schema import validate

SPEC = Path(__file__).resolve().parent / "fidune-agent-v1.schema.json"
RUNNABLE_PROFILES = {"lite", "core"}
COMPANION_RELATIONSHIPS = {"friend", "romantic_partner"}


class PackageError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass
class Package:
    manifest: dict
    root: Path
    instructions: str
    knowledge: list[dict] = field(default_factory=list)      # {id, title, text, redistributable}
    programs: dict = field(default_factory=dict)             # id -> program dict
    exercises: dict = field(default_factory=dict)            # id -> exercise dict
    recipes: list[dict] = field(default_factory=list)
    updates: list[dict] = field(default_factory=list)        # manifest updates with resolved text
    tests_file: Path | None = None
    digest: str = ""                                          # content hash of everything loaded

    @property
    def id(self) -> str:
        return self.manifest["id"]

    @property
    def version(self) -> str:
        return self.manifest["version"]

    @property
    def requested(self) -> list[str]:
        return list(self.manifest.get("requested_capabilities", []))

    @property
    def memory_fields(self) -> dict:
        return {f["key"]: f for f in self.manifest.get("memory", {}).get("fields", [])}


def _load_schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _read_inside(root: Path, rel: str, errors: list[str]) -> str | None:
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()):
        errors.append(f"file '{rel}' is outside the package folder")
        return None
    if not target.is_file():
        errors.append(f"file '{rel}' does not exist")
        return None
    return target.read_text(encoding="utf-8")


def _semantic_checks(m: dict, errors: list[str]) -> None:
    caps = set(m.get("requested_capabilities", []))
    if m["profile"] not in RUNNABLE_PROFILES:
        errors.append(f"profile '{m['profile']}' is reserved: version 1 runs lite and core only")
    if ("instructions" in m) == ("instructions_file" in m):
        errors.append("give exactly one of 'instructions' (inline) or 'instructions_file'")
    persona = m.get("persona", {})
    if persona.get("relationship") in COMPANION_RELATIONSHIPS:
        if m["category"] != "companion" or m.get("safety", {}).get("profile") != "companion":
            errors.append("a friend or romantic_partner persona must use category 'companion' and safety.profile "
                          "'companion', so the companion safety rules always apply")
    if persona.get("relationship") == "romantic_partner":
        if m["audience"]["min_age"] < 18:
            errors.append("a romantic companion must set audience.min_age to 18 or more")
        if m["audience"].get("content_rating") != "mature":
            errors.append("a romantic companion must set audience.content_rating to 'mature'")
    if m["category"] == "companion" and m.get("safety", {}).get("profile") != "companion":
        errors.append("a companion must use safety.profile 'companion'")
    if m["category"] in ("fitness", "nutrition") and m.get("safety", {}).get("profile") not in ("fitness", "nutrition"):
        errors.append("a fitness or nutrition agent must use safety.profile 'fitness' or 'nutrition'")
    if "program.read" in caps and not m.get("programs"):
        errors.append("'program.read' needs at least one program")
    if "progress.record" in caps and "program.read" not in caps:
        errors.append("'progress.record' needs 'program.read'")
    if "meals.plan" in caps and not m.get("content", {}).get("recipes"):
        errors.append("'meals.plan' needs content.recipes")
    contact = m.get("creator_contact")
    if "creator_case.propose" in caps:
        if not contact or "ask_creator" not in contact["modes"]:
            errors.append("'creator_case.propose' needs creator_contact.modes to include 'ask_creator'")
        if m["creator"].get("replies_by", "none") == "none":
            errors.append("'creator_case.propose' needs creator.replies_by to say who answers")
    if contact:
        if contact["default"] not in contact["modes"]:
            errors.append("creator_contact.default must be one of creator_contact.modes")
        if contact["default"] != "none":
            errors.append("creator_contact.default must be 'none': the user turns Ask the Creator on")
        known = {f["key"] for f in m.get("memory", {}).get("fields", [])} | {"progress.summary", "program.week"}
        for key in contact.get("shareable_fields", []):
            if key not in known:
                errors.append(f"creator_contact.shareable_fields names unknown field '{key}'")
    mem = m.get("memory")
    if "memory.propose" in caps and not mem:
        errors.append("'memory.propose' needs a memory section")
    if mem:
        if any(f["sensitivity"] == "health" for f in mem["fields"]) and mem["updates"] != "confirm_each":
            errors.append("health fields need memory.updates 'confirm_each'")
        if m["category"] != "companion" and any(f["kind"] == "fiction" for f in mem["fields"]):
            errors.append("only companions may keep 'fiction' memory fields")
        keys = [f["key"] for f in mem["fields"]]
        if len(keys) != len(set(keys)):
            errors.append("memory field keys must be unique")
    for up in m.get("updates", []):
        adds = up.get("adds_capabilities", [])
        if up["kind"] != "permission" and adds:
            errors.append(f"update '{up['id']}' is a {up['kind']} update and cannot add capabilities")
        if up["kind"] == "permission" and not adds:
            errors.append(f"permission update '{up['id']}' must list adds_capabilities")
        if ("text" in up) == ("file" in up):
            errors.append(f"update '{up['id']}' needs exactly one of text or file")


def _check_program(pid: str, prog: dict, exercises: dict, errors: list[str]) -> None:
    if prog.get("format") != "fidune.program.v1":
        errors.append(f"program '{pid}' must have format 'fidune.program.v1'")
        return
    if prog.get("id") != pid:
        errors.append(f"program file id '{prog.get('id')}' does not match manifest id '{pid}'")
    weeks = prog.get("weeks", [])
    if [w.get("week") for w in weeks] != list(range(1, len(weeks) + 1)):
        errors.append(f"program '{pid}' weeks must be numbered 1..n in order")
    ids = set()
    for w in weeks:
        for s in w.get("sessions", []):
            if s.get("id") in ids:
                errors.append(f"program '{pid}' repeats session id '{s.get('id')}'")
            ids.add(s.get("id"))
            for ex in s.get("exercises", []):
                if exercises and ex.get("exercise") not in exercises:
                    errors.append(f"program '{pid}' session '{s.get('id')}' names unknown exercise '{ex.get('exercise')}'")


def load(path: str | Path) -> Package:
    path = Path(path)
    errors: list[str] = []
    if path.is_dir():
        root = path
        manifest_text = _read_inside(root, "agent.json", errors)
        if manifest_text is None:
            raise PackageError(errors)
        manifest = json.loads(manifest_text)
    elif path.suffix == ".json":
        root = path.parent
        manifest = json.loads(path.read_text(encoding="utf-8"))
    elif path.suffix == ".md":
        root = path.parent
        try:
            manifest = card_to_manifest(path.read_text(encoding="utf-8"))
        except CardError as e:
            raise PackageError([f"card: {e}"]) from None
    else:
        raise PackageError([f"'{path}' is not a package folder, a .json manifest or a .md card"])

    errors.extend(validate(manifest, _load_schema()))
    if errors:
        raise PackageError(errors)
    _semantic_checks(manifest, errors)

    hasher = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode())
    def read(rel: str) -> str | None:
        text = _read_inside(root, rel, errors)
        if text is not None:
            hasher.update(rel.encode() + b"\0" + text.encode())
        return text

    if "instructions" in manifest:
        instructions = manifest["instructions"]
    elif "instructions_file" in manifest:
        instructions = read(manifest["instructions_file"]) or ""
    else:
        instructions = ""
    knowledge = []
    for k in manifest.get("knowledge", []):
        if ("text" in k) == ("file" in k):
            errors.append(f"knowledge '{k['id']}' needs exactly one of text or file")
            continue
        text = k.get("text") if "text" in k else read(k["file"])
        knowledge.append({"id": k["id"], "title": k["title"], "text": text or "",
                          "redistributable": k.get("redistributable", False)})
    content = manifest.get("content", {})
    exercises, recipes = {}, []
    if "exercises" in content:
        raw = read(content["exercises"])
        exercises = {e["id"]: e for e in json.loads(raw)["exercises"]} if raw else {}
    if "recipes" in content:
        raw = read(content["recipes"])
        recipes = json.loads(raw)["recipes"] if raw else []
    programs = {}
    for p in manifest.get("programs", []):
        raw = read(p["file"])
        if raw:
            prog = json.loads(raw)
            _check_program(p["id"], prog, exercises, errors)
            programs[p["id"]] = prog
    updates = []
    for up in manifest.get("updates", []):
        text = up.get("text") if "text" in up else (read(up["file"]) if "file" in up else "")
        updates.append({**up, "text": text or ""})
    tests_file = None
    if "tests" in manifest:
        if read(manifest["tests"]) is not None:
            tests_file = (root / manifest["tests"]).resolve()
    if errors:
        raise PackageError(errors)
    return Package(manifest=manifest, root=root, instructions=instructions.strip(), knowledge=knowledge,
                   programs=programs, exercises=exercises, recipes=recipes, updates=updates,
                   tests_file=tests_file, digest=hasher.hexdigest()[:16])
