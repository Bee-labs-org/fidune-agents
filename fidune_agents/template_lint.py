"""`lint-template`: the manifest rules of a `fidune.template.v1` template (plan 20261219-2126 phase 13, spec/templates.md).

    lint(template) -> ["[TPL-xx.code] where: text", ...]   ([] = valid), sorted and unique

`TPL-*` are manifest-lint rules only: they run here in CI and in cloud's TypeScript twin over the synced manifests,
never in the Rust crate or the EIF, because a template never reaches the enclave; the package a template produces is
judged by the normal validator. Vectors: spec/vectors/template-lint-v1.json.

  TPL-00.format   not a fidune.template.v1 document (spec/fidune-template-v1.schema.json), a `files` value that is
                  neither text nor (for a .json path) a JSON object, or a file path outside the package's form
  TPL-01.target   a field writes where a template may not: the safety floor and what decides it (safety, audience,
                  license, format, profile, tests, requested_capabilities, disclosure.reminder_minutes, memory,
                  creator_contact, persona.relationship, actions), or `levels` other than a choice whose every option
                  keeps "basic", or `tools` other than through the tools kind, or the tests file
  TPL-01.pointer  a malformed pointer, an array index in a field target, a file that does not resolve in `base`, a
                  pointer that does not fit the file (text files: ""; JSON files: not ""), a kind on the wrong target,
                  two fields on overlapping targets, a choice without unique options
  TPL-02.text     a title, label, help or option label that breaks the text rule (templates.check_text, one line)
  TPL-03.money    the money gate is closed (phase 11, spec/review-gates.json): no template is a money template and
                  no category field offers `money`; the category field is always a choice from a closed list.
                  `lint(template, gates)`: `gates` = the `gates` object of a fidune.review-gates.v1 doc (None = the
                  repo's spec/review-gates.json, money closed); with `gates["money"] is True` (an environment whose
                  money gate is open: cloud alpha, Dat 2026-12-23) a money template is allowed
  TPL-04.screens  screen and field ids unique; every field on exactly one screen; screens name only known fields
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import schema, templates as T

SCHEMA = Path(__file__).resolve().parent.parent / "spec" / "fidune-template-v1.schema.json"

# Field targets in agent.json that no template may write (or contain): templates.FORBIDDEN (the floor, the inputs that
# decide it, the fixed disclosure texts). `/knowledge[].redistributable` is never a field either: a field target never
# indexes an array (TPL-01.pointer), and the markdown_file field asks the creator for it per material.
FORBIDDEN = T.FORBIDDEN
PATH = T.FILE_PATH
JSON_KINDS = {"choice", "number", "list", "tools", "sets_reps_rest", "recipe", "week_plan", "form", "exercises"}
ARRAY_KINDS = {"recipe": "/recipes", "week_plan": "/weeks", "form": "/forms", "exercises": "/exercises"}


def _load_schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def _is_under(a: list[str], b: list[str]) -> bool:
    return a[:len(b)] == b


def _text_ok(value) -> bool:
    try:
        return T.check_text(value) == value and value.strip(" ") != ""
    except T._Refuse:
        return False


def lint(template, gates: dict | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(template, dict):
        return ["[TPL-00.format] template: expected an object"]
    errors += [f"[TPL-00.format] {e}" for e in schema.validate(template, _load_schema())]
    if errors:
        return sorted(set(errors))
    for path, value in template["files"].items():
        if not PATH.fullmatch(path) or path == T.MANIFEST or ".." in path.split("/"):
            errors.append(f"[TPL-00.format] files: {path!r} is not a package file path")
        elif path.endswith(".json") and not isinstance(value, dict):
            errors.append(f"[TPL-00.format] files: {path} must be a JSON object")
        elif not path.endswith(".json") and not isinstance(value, str):
            errors.append(f"[TPL-00.format] files: {path} must be text")
    if errors:
        return sorted(set(errors))

    # TPL-02.text: every text the portal shows
    for where, text in [("title", template["title"]), ("summary", template["summary"])] + \
            [(f"screens.{s['id']}.title", s["title"]) for s in template["screens"]] + \
            [(f"fields.{f['id']}.{k}", f[k]) for f in template["fields"] for k in ("label", "help") if k in f] + \
            [(f"fields.{f['id']}.options", o["label"]) for f in template["fields"] for o in f.get("options", [])]:
        if not _text_ok(text):
            errors.append(f"[TPL-02.text] {where}: breaks the text rule (refused character, not NFC, or blank)")

    # TPL-03.money
    base = template["base"]
    if isinstance(base.get("id"), str) and base["id"].startswith(T.RESERVED_ID):
        errors.append(f"[TPL-00.format] base.id: ids under {T.RESERVED_ID} are reserved for Fidune")
    money_open = T.money_open(gates)
    if not money_open and (base.get("category") == "money"
                           or (isinstance(base.get("safety"), dict) and base["safety"].get("profile") == "money")):
        errors.append("[TPL-03.money] base: no template is a money template while the money gate is closed")
    for f in template["fields"]:
        if f["target"] == {"file": T.MANIFEST, "pointer": "/category"}:
            if not money_open and any(o["value"] == "money" for o in f.get("options", [])):
                errors.append(f"[TPL-03.money] fields.{f['id']}: the category field offers money; the money gate "
                              "is closed (spec/review-gates.json)")
            if f["kind"] != "choice":
                errors.append(f"[TPL-03.money] fields.{f['id']}: the category is a choice from a closed list")

    # TPL-04.screens
    ids = [f["id"] for f in template["fields"]]
    if len(set(ids)) != len(ids):
        errors.append("[TPL-04.screens] fields: ids must be unique")
    sids = [s["id"] for s in template["screens"]]
    if len(set(sids)) != len(sids):
        errors.append("[TPL-04.screens] screens: ids must be unique")
    placed = [fid for s in template["screens"] for fid in s["fields"]]
    for fid in sorted(set(placed) - set(ids)):
        errors.append(f"[TPL-04.screens] screens: unknown field {fid}")
    for fid in ids:
        if placed.count(fid) != 1:
            errors.append(f"[TPL-04.screens] fields.{fid}: on {placed.count(fid)} screens; each field is on exactly one")

    # TPL-01: targets
    doc = T._Doc(T.base_package(template))
    tests_file = base.get("tests") if isinstance(base.get("tests"), str) else None
    seen: list[tuple[str, list[str], str]] = []
    for f in template["fields"]:
        where, kind, tgt = f"fields.{f['id']}", f["kind"], f["target"]
        try:
            tokens = T.parse_pointer(tgt["pointer"])
            if tgt["file"].startswith("/"):
                T.parse_pointer(tgt["file"])
        except ValueError as e:
            errors.append(f"[TPL-01.pointer] {where}: {e}")
            continue
        if any(re.fullmatch(r"[0-9]+|-", t) for t in tokens):
            errors.append(f"[TPL-01.pointer] {where}: a field target never indexes an array")
            continue
        path = doc.resolve(tgt["file"])
        if path is None or (path != T.MANIFEST and path not in template["files"]):
            errors.append(f"[TPL-01.pointer] {where}: target file {tgt['file']} does not resolve in base and files")
            continue
        if path == tests_file or path.startswith("tests/"):
            errors.append(f"[TPL-01.target] {where}: the scenarios (tests) are not a template field")
            continue
        is_json = path == T.MANIFEST or path.endswith(".json")
        if path == T.MANIFEST:
            for p in FORBIDDEN:
                ft = T.parse_pointer(p)
                if _is_under(tokens, ft) or _is_under(ft, tokens):
                    errors.append(f"[TPL-01.target] {where}: {tgt['pointer'] or '(whole agent.json)'} touches {p}, "
                                  "which a template never writes")
                    break
            else:
                if _is_under(tokens, ["levels"]) and not (kind == "choice" and tokens == ["levels"] and all(
                        isinstance(o["value"], list) and "basic" in o["value"] for o in f.get("options", []))):
                    errors.append(f"[TPL-01.target] {where}: levels only as a choice whose every option keeps basic")
                if (_is_under(tokens, ["tools"]) or (tokens and _is_under(["tools"], tokens))) != (kind == "tools") \
                        or (kind == "tools" and tokens != ["tools"]):
                    errors.append(f"[TPL-01.target] {where}: tools only through one tools field on /tools")
        # kind <-> target
        if kind in ("text", "longtext") and is_json and not tokens:
            errors.append(f"[TPL-01.pointer] {where}: a text field on a JSON file needs a pointer")
        if not is_json and (tokens or kind not in ("text", "longtext")):
            errors.append(f"[TPL-01.pointer] {where}: a text file is written whole (pointer \"\") by a text or longtext field")
        if kind in JSON_KINDS and not tokens:
            errors.append(f"[TPL-01.pointer] {where}: kind {kind} needs a pointer into a JSON file")
        if kind == "markdown_file" and (path != T.MANIFEST or tokens != ["knowledge"]):
            errors.append(f"[TPL-01.pointer] {where}: markdown_file writes agent.json /knowledge")
        if kind in ARRAY_KINDS and (path == T.MANIFEST or tgt["pointer"] != ARRAY_KINDS[kind]):
            errors.append(f"[TPL-01.pointer] {where}: kind {kind} writes {ARRAY_KINDS[kind]} of a content file")
        if kind == "choice":
            vals = [T.dump_json(o["value"]) for o in f.get("options", [])]
            if not vals or len(set(vals)) != len(vals):
                errors.append(f"[TPL-01.pointer] {where}: a choice needs unique options")
        elif "options" in f:
            errors.append(f"[TPL-01.pointer] {where}: options are for a choice")
        if "options_tools" in f and kind != "tools":
            errors.append(f"[TPL-01.pointer] {where}: options_tools are for a tools field")
        for other_where, other_path, other_tokens in seen:
            if other_path == path and (_is_under(tokens, other_tokens) or _is_under(other_tokens, tokens)):
                errors.append(f"[TPL-01.pointer] {where}: overlaps {other_where}")
        if path.startswith("knowledge/") and any(x["kind"] == "markdown_file" for x in template["fields"]):
            errors.append(f"[TPL-01.pointer] {where}: knowledge files belong to the markdown_file field")
        seen.append((where, path, tokens))
    return sorted(set(errors))


def lint_file(path: str | Path, gates: dict | None = None) -> list[str]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"[TPL-00.format] {path}: not readable JSON ({e.__class__.__name__})"]
    return lint(doc, gates)
