"""Typed edit ops for Fidune's builder assistant (plan 20261219-2126 phase 21; lead D-50, D-51, D-52; BRD-STU SPK-11,
SPK-13, SBA-09; BRD-CLD CAS-02, CAS-03, CAS-05, CAS-09). Spec: spec/edit-ops.md (`edit-ops-v1`); vectors:
spec/vectors/edit-ops-v1.json (edit_ops_vectors.py). The cloud's `edit-ops.ts` twin (cloud ph26) replays them.

The assistant (the creator's own one, or Fidune's in the portal) never writes a package. It proposes a plan: a list
of at most 40 typed ops. Code checks every op, applies them all or none, and renders each one as a fixed English
sentence, so the model chooses ops and values but never the words the creator approves (CAS-03).

    apply_ops(package, ops, template=None) -> {"package", "problems", "applied"}
    describe(op, template, package)        -> one plain sentence (at most 200 code points)
    plan_words(package, ops, template=None)-> the sentences of a plan, each against the package as the ops before it
                                              left it
    diff(package_a, package_b)             -> [{pointer, old?, new?}] for the review screen

A package is {"manifest": agent.json as a dict, "files": {path: text}} (templates.py). `template` is a template dict
(templates.load(job)); None means the common fields of `ask-my-expertise`. The result is a new draft: nothing here
submits, publishes, prices or deletes a package (D-51). No network.
"""

from __future__ import annotations

import copy
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from . import templates as T

VERSION = "edit-ops-v1"
MAX_OPS = 40
MAX_WORDS = 200
VALUE_CHARS = 80
LABEL_CHARS = 120
PART_CHARS = 40
ELLIPSIS = "\u2026"
DEFAULT_JOB = "ask-my-expertise"

# op name -> (required args, optional args)
OPS = {
    "set_field": (("pointer", "value"), ()),
    "add_item": (("pointer", "value"), ()),
    "remove_item": (("pointer", "index"), ()),
    "set_file": (("path", "text"), ()),
    "add_knowledge": (("id", "title", "text"), ("source",)),
    "remove_knowledge": (("id",), ()),
    "add_program_week": (("program", "week"), ()),
    "add_recipe": (("recipe",), ()),
    "set_starters": (("starters",), ()),
}

# Never changed by any op, whatever the template offers (D-51, SPK-11, CAS-05): identity, age, levels, category, the
# safety floor and its inputs (templates.FORBIDDEN), money, and the materials (read-only: they come only from the
# import, phase 20). A pointer at or under one of these refuses the whole plan (EDIT-01.pointer).
NEVER = ("/id", "/version", "/creator", "/levels", "/audience", "/category", "/safety", "/credit_actions", "/format",
         "/profile", "/license/code", "/tests", "/requested_capabilities", "/disclosure", "/memory",
         "/creator_contact", "/persona/relationship", "/actions", "/materials")
PRICE = re.compile(r"price", re.IGNORECASE)
# Field kinds an op may reach inside (a deeper pointer than the field's own).
DEEP_KINDS = ("list", "tools", "recipe", "week_plan", "form", "exercises")
# Field kinds an add_item / remove_item applies to at the field's own pointer.
ARRAY_KINDS = ("list", "recipe", "week_plan", "form", "exercises")
# set_file: (folder, extension, the manifest place that must name the file)
FILE_RULES = (("knowledge/", ".md", "knowledge"), ("programs/", ".json", "programs"), ("content/", ".json", "content"))
LOCATORS = {"pdf": "page", "captions": "at", "sheet": "row", "text": "section"}
SOURCE_KEYS = ("material", "page", "to", "at", "row", "section")
STARTERS_FIELD = {"id": "starters", "kind": "list", "label": "Conversation starters",
                  "target": {"file": "agent.json", "pointer": "/ui/starters"},
                  "limits": {"max_items": 6, "max_length": 80}}
KNOWLEDGE_MAX_CHARS = 20000


class _Fail(Exception):
    def __init__(self, rule: str, text: str, causes: list[str] | None = None):
        super().__init__(text)
        self.rule, self.text, self.causes = rule, text, sorted(set(causes or []))


# ---------------------------------------------------------------- the package being edited

class _Pkg:
    """A package being edited: JSON files are parsed on first use; only changed ones are written back (canonical),
    so untouched files keep their bytes."""

    def __init__(self, pkg: dict):
        self.manifest = copy.deepcopy(pkg["manifest"])
        self.files = dict(pkg["files"])
        self.parsed: dict[str, Any] = {}
        self.dirty: set[str] = set()

    def json_of(self, path: str) -> Any:
        if path == T.MANIFEST:
            return self.manifest
        if path not in self.parsed:
            if path not in self.files:
                return T._MISSING
            try:
                self.parsed[path] = json.loads(self.files[path], parse_float=T._json_float)
            except ValueError:
                raise _Fail("EDIT-03.target", f"{path} is not JSON") from None
        return self.parsed[path]

    def get(self, path: str, tokens: list[str]) -> Any:
        if path != T.MANIFEST and not path.endswith(".json"):
            return self.files.get(path, T._MISSING) if not tokens else T._MISSING
        doc = self.json_of(path)
        return T._MISSING if doc is T._MISSING else T.ptr_get(doc, tokens)

    def set(self, path: str, tokens: list[str], value: Any) -> None:
        if path != T.MANIFEST and not path.endswith(".json"):
            self.files[path] = value
            return
        doc = self.json_of(path)
        if doc is T._MISSING:
            raise _Fail("EDIT-03.target", f"{path} is not in the package")
        T.ptr_set(doc, tokens, value)
        if path != T.MANIFEST:
            self.dirty.add(path)

    def set_text(self, path: str, text: str) -> None:
        self.files[path] = text
        self.parsed.pop(path, None)
        self.dirty.discard(path)

    def package(self) -> dict:
        files = dict(self.files)
        for path in self.dirty:
            files[path] = T.dump_json(self.parsed[path])
        return {"manifest": copy.deepcopy(self.manifest), "files": dict(sorted(files.items()))}


# ---------------------------------------------------------------- pointers

def parse_op_pointer(pointer: Any) -> tuple[str, list[str]]:
    """An op pointer: "/a/b" (RFC 6901 into agent.json) or "<package file path>#<pointer>" ("instructions.md#" is a
    whole text file, "programs/program.json#/title" a member of a JSON file)."""
    if not isinstance(pointer, str) or pointer == "":
        raise _Fail("EDIT-01.allow", "a pointer is \"/...\" or \"<file>#<pointer>\"")
    try:
        if pointer.startswith("/"):
            return T.MANIFEST, T.parse_pointer(pointer)
        if "#" not in pointer:
            raise _Fail("EDIT-01.allow", "a pointer is \"/...\" or \"<file>#<pointer>\"")
        path, ptr = pointer.split("#", 1)
        if not T.FILE_PATH.fullmatch(path) or path == T.MANIFEST:
            raise _Fail("EDIT-01.path", "the file part is not a package file path")
        return path, T.parse_pointer(ptr)
    except ValueError as e:
        raise _Fail("EDIT-01.allow", str(e)) from None


def format_pointer(path: str, tokens: list[str]) -> str:
    ptr = "".join("/" + t.replace("~", "~0").replace("/", "~1") for t in tokens)
    return ptr if path == T.MANIFEST else f"{path}#{ptr}"


def _never(pointer_tokens: list[str]) -> str | None:
    """The NEVER entry a manifest pointer is at or under, or None."""
    for n in NEVER:
        nt = T.parse_pointer(n)
        if pointer_tokens[:len(nt)] == nt:
            return n
    return None


def _price_keys(value: Any) -> bool:
    if isinstance(value, dict):
        return any(PRICE.match(k) or _price_keys(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_price_keys(v) for v in value)
    return False


# ---------------------------------------------------------------- template fields

def _template(template: dict | None) -> dict:
    return template if template is not None else T.load(DEFAULT_JOB)


def _resolve(pkg: _Pkg, file_ref: str) -> str | None:
    if file_ref.startswith("/"):
        got = T.ptr_get(pkg.manifest, T.parse_pointer(file_ref))
        return got if isinstance(got, str) and T.FILE_PATH.fullmatch(got) else None
    return file_ref


def _fields(template: dict, pkg: _Pkg) -> list[tuple[dict, str, list[str]]]:
    out = []
    for f in template["fields"]:
        path = _resolve(pkg, f["target"]["file"])
        if path is not None:
            out.append((f, path, T.parse_pointer(f["target"]["pointer"])))
    if not any(p == T.MANIFEST and t == ["ui", "starters"] for _, p, t in out):
        out.append((STARTERS_FIELD, T.MANIFEST, ["ui", "starters"]))
    return out


def _field_at(template: dict, pkg: _Pkg, path: str, tokens: list[str]) -> tuple[dict, list[str], list[str]]:
    """The template field whose target holds (path, tokens): (field, field tokens, tokens below the field)."""
    best = None
    for f, fp, ft in _fields(template, pkg):
        if fp == path and tokens[:len(ft)] == ft and (best is None or len(ft) > len(best[1])):
            best = (f, ft)
    if best is None:
        raise _Fail("EDIT-01.allow", f"{format_pointer(path, tokens)} is not a field of this agent's template")
    f, ft = best
    if f["kind"] == "markdown_file":
        raise _Fail("EDIT-01.allow", "lessons change through add_knowledge, remove_knowledge and set_file")
    return f, ft, tokens[len(ft):]


def _field_for_file(template: dict, pkg: _Pkg, path: str, tokens: list[str], default: dict) -> dict:
    for f, fp, ft in _fields(template, pkg):
        if fp == path and ft == tokens:
            return f
    return default


def _encode(field: dict, value: Any) -> Any:
    try:
        return T._encode(field, value)
    except T._Refuse as e:
        raise _Fail("EDIT-03.value", f"{field.get('label', field['id'])}: {e.text}", [f"TPL-02.{e.code}"]) from None
    except (TypeError, ValueError, KeyError, AttributeError):
        raise _Fail("EDIT-03.value", f"{field.get('label', field['id'])}: not a value of this kind",
                    ["TPL-02.type"]) from None


def _current(field: dict, pkg: _Pkg, path: str, ftokens: list[str]) -> Any:
    """The field's value now, which an op inside it starts from; it must already be a value of the field's kind."""
    old = pkg.get(path, ftokens)
    if old is T._MISSING:
        return old
    try:
        again = T._encode(field, copy.deepcopy(old))
    except (T._Refuse, TypeError, ValueError, KeyError, AttributeError):
        again = T._MISSING
    if again is T._MISSING or T.dump_json(again) != T.dump_json(old):
        raise _Fail("EDIT-03.target", f"{field.get('label', field['id'])} has a shape the template cannot edit; "
                                      "change the file instead")
    return copy.deepcopy(old)


def _walk(value: Any, sub: list[str]) -> Any:
    got = T.ptr_get(value, sub)
    return got


def _index(token: str, n: int, allow_end: bool = False) -> int:
    if not re.fullmatch(r"0|[1-9][0-9]*", token) or int(token) > n or (int(token) == n and not allow_end):
        raise _Fail("EDIT-03.target", f"no item {token}")
    return int(token)


def _put(container: Any, token: str, value: Any) -> None:
    if isinstance(container, list):
        container[_index(token, len(container))] = value
    elif isinstance(container, dict):
        container[token] = value
    else:
        raise _Fail("EDIT-03.target", "the pointer goes inside a value that has no parts")


# ---------------------------------------------------------------- op checks before anything applies

def _shape(op: Any) -> None:
    if not isinstance(op, dict) or not isinstance(op.get("op"), str) or op["op"] not in OPS:
        raise _Fail("EDIT-02.op", "unknown op; one of " + ", ".join(OPS))
    req, opt = OPS[op["op"]]
    args = set(op) - {"op"}
    missing = [a for a in req if a not in op]
    extra = sorted(args - set(req) - set(opt))
    if missing or extra:
        raise _Fail("EDIT-02.op", f"{op['op']}: " + (f"needs {', '.join(missing)}" if missing
                                                     else f"unknown {', '.join(extra)}"))
    want = {"pointer": str, "path": str, "text": str, "id": str, "title": str, "program": str, "week": dict,
            "recipe": dict, "starters": list, "source": dict}
    for a in args:
        if a in want and not isinstance(op[a], want[a]):
            raise _Fail("EDIT-02.op", f"{op['op']}: {a} must be {want[a].__name__}")
    if "index" in op and (isinstance(op["index"], bool) or not isinstance(op["index"], int) or op["index"] < 0):
        raise _Fail("EDIT-02.op", f"{op['op']}: index must be a whole number from 0")
    try:
        T.dump_json(op)
    except (TypeError, ValueError):
        raise _Fail("EDIT-02.op", f"{op['op']}: not JSON") from None


def _targets(op: dict) -> list[str]:
    """The manifest/file pointers an op reaches, for the NEVER check."""
    kind = op["op"]
    if kind in ("set_field", "add_item", "remove_item"):
        return [op["pointer"]]
    if kind == "set_starters":
        return ["/ui/starters"]
    if kind in ("add_knowledge", "remove_knowledge"):
        return ["/knowledge"]
    return []


def _prepass(op: dict) -> None:
    _shape(op)
    for p in _targets(op):
        try:
            path, tokens = parse_op_pointer(p)
        except _Fail:
            continue  # reported when the op applies
        if path == T.MANIFEST and _never(tokens):
            raise _Fail("EDIT-01.pointer", f"{_never(tokens)} is never changed by an assistant")
        if any(PRICE.match(t) for t in tokens):
            raise _Fail("EDIT-01.pointer", "prices are never changed by an assistant")
    values = [op[k] for k in ("value", "week", "recipe", "source") if k in op]
    if op["op"] == "set_file" and op["path"].endswith(".json"):
        try:
            values.append(json.loads(op["text"]))
        except ValueError:
            pass
    if any(_price_keys(v) for v in values):
        raise _Fail("EDIT-01.pointer", "prices are never changed by an assistant")


# ---------------------------------------------------------------- applying one op

def _set_field(template: dict, pkg: _Pkg, op: dict) -> None:
    path, tokens = parse_op_pointer(op["pointer"])
    field, ftokens, sub = _field_at(template, pkg, path, tokens)
    if not sub:
        value = _encode(field, op["value"])
    else:
        if field["kind"] not in DEEP_KINDS:
            raise _Fail("EDIT-01.allow", f"{field['label']} is changed whole, at {format_pointer(path, ftokens)}")
        whole = _current(field, pkg, path, ftokens)
        if whole is T._MISSING:
            raise _Fail("EDIT-03.target", f"{field['label']} is empty; set it whole first")
        parent = _walk(whole, sub[:-1])
        if parent is T._MISSING:
            raise _Fail("EDIT-03.target", f"nothing at {op['pointer']}")
        _put(parent, sub[-1], copy.deepcopy(op["value"]))
        value = _encode(field, whole)
    if path != T.MANIFEST and path not in pkg.files:
        raise _Fail("EDIT-03.target", f"{path} is not in the package")
    pkg.set(path, ftokens, value)


def _items(template: dict, pkg: _Pkg, op: dict) -> None:
    path, tokens = parse_op_pointer(op["pointer"])
    field, ftokens, sub = _field_at(template, pkg, path, tokens)
    if sub and field["kind"] not in DEEP_KINDS:
        raise _Fail("EDIT-01.allow", f"{field['label']} has no items inside")
    if not sub and field["kind"] not in ARRAY_KINDS:
        raise _Fail("EDIT-03.target", f"{field['label']} is not a list")
    if path != T.MANIFEST and path not in pkg.files:
        raise _Fail("EDIT-03.target", f"{path} is not in the package")
    whole = _current(field, pkg, path, ftokens)
    if whole is T._MISSING:
        if sub or op["op"] == "remove_item":
            raise _Fail("EDIT-03.target", f"{field['label']} is empty")
        whole = []
    arr = _walk(whole, sub)
    if not isinstance(arr, list):
        raise _Fail("EDIT-03.target", f"{op['pointer']} is not a list")
    if op["op"] == "add_item":
        arr.append(copy.deepcopy(op["value"]))
    else:
        if op["index"] >= len(arr):
            raise _Fail("EDIT-03.target", f"no item {op['index']} (the list has {len(arr)})")
        del arr[op["index"]]
    pkg.set(path, ftokens, _encode(field, whole))


def _named_files(manifest: dict) -> dict[str, str]:
    """path -> the manifest place naming it (knowledge, programs, content)."""
    out = {}
    for k in manifest.get("knowledge", []) if isinstance(manifest.get("knowledge"), list) else []:
        if isinstance(k, dict) and isinstance(k.get("file"), str):
            out[k["file"]] = "knowledge"
    for p in manifest.get("programs", []) if isinstance(manifest.get("programs"), list) else []:
        if isinstance(p, dict) and isinstance(p.get("file"), str):
            out[p["file"]] = "programs"
    content = manifest.get("content")
    if isinstance(content, dict):
        for v in content.values():
            if isinstance(v, str):
                out[v] = "content"
    return out


def _knowledge_limit(template: dict) -> int:
    for f in template["fields"]:
        if f["kind"] == "markdown_file":
            return f.get("limits", {}).get("max_length", KNOWLEDGE_MAX_CHARS)
    return KNOWLEDGE_MAX_CHARS


def _text(value: str, what: str, lo: int, hi: int, multiline: bool = False) -> str:
    try:
        return T._text_of(value, what, lo, hi, multiline)
    except T._Refuse as e:
        raise _Fail("EDIT-03.value", f"{what}: {e.text}", [f"TPL-02.{e.code}"]) from None


def _set_file(template: dict, pkg: _Pkg, op: dict) -> None:
    path = op["path"]
    named = _named_files(pkg.manifest)
    rule = next((r for r in FILE_RULES if path.startswith(r[0]) and path.endswith(r[1])), None)
    if (not T.FILE_PATH.fullmatch(path) or rule is None or named.get(path) != rule[2]
            or path not in pkg.files):
        raise _Fail("EDIT-01.path", "set_file changes only knowledge/*.md, programs/*.json and content/*.json files "
                                    "the manifest names")
    if path.endswith(".md"):
        pkg.set_text(path, _text(op["text"], "the file", 1, _knowledge_limit(template), multiline=True))
        return
    try:
        doc = T.parse_answers(op["text"])
    except T.AnswerError as e:
        raise _Fail("EDIT-03.value", e.errors[0], ["TPL-02.json"]) from None
    bad = T.numbers_problem(doc)
    if bad:
        raise _Fail("EDIT-03.value", f"number {bad} is not a whole number within 2^53-1", ["TPL-02.number"])
    try:
        doc = T._all_strings_ok(doc)
    except T._Refuse as e:
        raise _Fail("EDIT-03.value", e.text, [f"TPL-02.{e.code}"]) from None
    if not isinstance(doc, dict):
        raise _Fail("EDIT-03.value", "a package JSON file is an object", ["TPL-02.type"])
    pkg.set_text(path, T.dump_json(doc))
    for f, fp, ft in _fields(template, pkg):
        if fp == path and ft:
            if _current(f, pkg, path, ft) is T._MISSING and f.get("required"):
                raise _Fail("EDIT-03.value", f"{f['label']} is required", ["TPL-02.required"])


def _source(pkg: _Pkg, src: dict) -> dict:
    extra = sorted(set(src) - set(SOURCE_KEYS))
    if extra or not isinstance(src.get("material"), str):
        raise _Fail("EDIT-03.source", "a source is {material, page[, to] | at | row | section}")
    locs = [k for k in ("page", "at", "row", "section") if k in src]
    if len(locs) != 1 or ("to" in src and locs != ["page"]):
        raise _Fail("EDIT-03.source", "a source has exactly one of page, at, row or section; to only with page")
    loc = locs[0]
    ranges = {"page": (1, 10000), "at": (0, 86400), "row": (1, 100000)}
    for k in ("page", "to", "at", "row"):
        if k in src:
            v = src[k]
            lo, hi = ranges.get(k, (1, 10000))
            if k == "to":
                lo = src.get("page", 1) if isinstance(src.get("page"), int) else 1
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise _Fail("EDIT-03.source", f"{k} is a whole number from {lo} to {hi}")
    out = {"material": src["material"]}
    if loc == "section":
        out["section"] = _text(src["section"], "section", 1, 80) if isinstance(src["section"], str) else None
        if out["section"] is None:
            raise _Fail("EDIT-03.source", "section is text")
    else:
        out[loc] = src[loc]
        if "to" in src:
            out["to"] = src["to"]
    mats = pkg.manifest.get("materials") if isinstance(pkg.manifest.get("materials"), list) else []
    mat = next((m for m in mats if isinstance(m, dict) and m.get("id") == src["material"]), None)
    if mat is None:
        raise _Fail("EDIT-03.source", f"material {src['material']!r} is not declared in the package's materials",
                    ["SPK-12.material"])
    if LOCATORS.get(mat.get("kind")) != loc:
        raise _Fail("EDIT-03.source", f"a {mat.get('kind')} material is cited by {LOCATORS.get(mat.get('kind'))}",
                    ["SPK-12.material"])
    return out


def _knowledge(pkg: _Pkg) -> list:
    k = pkg.manifest.get("knowledge")
    if k is None:
        k = pkg.manifest["knowledge"] = []
    if not isinstance(k, list):
        raise _Fail("EDIT-03.target", "knowledge is not a list")
    return k


def _add_knowledge(template: dict, pkg: _Pkg, op: dict) -> None:
    if not T.SLUG.fullmatch(op["id"]):
        raise _Fail("EDIT-03.value", "a lesson id is a slug [a-z0-9-], 1 to 64 characters", ["TPL-02.type"])
    title = _text(op["title"], "a lesson title", 1, 80)
    text = _text(op["text"], "a lesson", 1, _knowledge_limit(template), multiline=True)
    entries = _knowledge(pkg)
    rel = f"knowledge/{op['id']}.md"
    if any(isinstance(k, dict) and k.get("id") == op["id"] for k in entries) or rel in pkg.files:
        raise _Fail("EDIT-03.id", f"lesson id {op['id']} is taken")
    entry = {"id": op["id"], "title": title, "file": rel, "redistributable": False}
    if "source" in op:
        entry["source"] = _source(pkg, op["source"])
    entries.append(entry)
    pkg.files[rel] = text


def _remove_knowledge(template: dict, pkg: _Pkg, op: dict) -> None:
    entries = _knowledge(pkg)
    hit = [i for i, k in enumerate(entries) if isinstance(k, dict) and k.get("id") == op["id"]]
    if not hit:
        raise _Fail("EDIT-03.id", f"no lesson {op['id']}")
    gone = entries.pop(hit[0])
    f = gone.get("file")
    if isinstance(f, str) and f not in _named_files(pkg.manifest) and f in pkg.files:
        del pkg.files[f]


def _program_path(pkg: _Pkg, program: str) -> str:
    progs = pkg.manifest.get("programs") if isinstance(pkg.manifest.get("programs"), list) else []
    hit = next((p for p in progs if isinstance(p, dict) and p.get("id") == program), None)
    if hit is None or not isinstance(hit.get("file"), str) or hit["file"] not in pkg.files:
        raise _Fail("EDIT-03.target", f"no program {program}")
    return hit["file"]


def _add_program_week(template: dict, pkg: _Pkg, op: dict) -> None:
    path = _program_path(pkg, op["program"])
    field = _field_for_file(template, pkg, path, ["weeks"],
                            {"id": "weeks", "kind": "week_plan", "label": "Weeks and sessions", "limits": {}})
    whole = _current(field, pkg, path, ["weeks"])
    whole = [] if whole is T._MISSING else whole
    week = copy.deepcopy(op["week"])
    week.setdefault("week", len(whole) + 1)
    whole.append(week)
    pkg.set(path, ["weeks"], _encode(field, whole))


def _add_recipe(template: dict, pkg: _Pkg, op: dict) -> None:
    content = pkg.manifest.get("content")
    path = content.get("recipes") if isinstance(content, dict) else None
    if not isinstance(path, str) or path not in pkg.files:
        raise _Fail("EDIT-03.target", "this agent has no recipes file")
    field = _field_for_file(template, pkg, path, ["recipes"], {"id": "recipes", "kind": "recipe", "label": "Recipes"})
    whole = _current(field, pkg, path, ["recipes"])
    whole = [] if whole is T._MISSING else whole
    whole.append(copy.deepcopy(op["recipe"]))
    pkg.set(path, ["recipes"], _encode(field, whole))


def _set_starters(template: dict, pkg: _Pkg, op: dict) -> None:
    _set_field(template, pkg, {"op": "set_field", "pointer": "/ui/starters", "value": op["starters"]})


APPLY = {"set_field": _set_field, "add_item": _items, "remove_item": _items, "set_file": _set_file,
         "add_knowledge": _add_knowledge, "remove_knowledge": _remove_knowledge,
         "add_program_week": _add_program_week, "add_recipe": _add_recipe, "set_starters": _set_starters}


# ---------------------------------------------------------------- validate

def validation_errors(pkg: dict) -> list[str]:
    """`validate --pii` over a package ({manifest, files}), as the builder door runs it: [] when it passes."""
    from . import package as pkgmod
    try:
        pkgmod.build(pkg["manifest"], pkgmod._bundle_reader(pkg["files"]), pii=True)
    except pkgmod.PackageError as e:
        return list(e.errors)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        return [f"[SPK-02.schema] {e.__class__.__name__}"]
    return []


def _rule(error: str) -> str:
    return error[1:error.index("]")] if error.startswith("[") and "]" in error else "SPK-02.schema"


# ---------------------------------------------------------------- apply_ops

def run(package: dict, ops: Any, template: dict | None = None) -> dict:
    """apply_ops with structured refusals: {package, applied, refusals: [{op, rule, causes, text}]}; op is 1-based (0
    for the plan itself)."""
    template = _template(template)
    original = {"manifest": copy.deepcopy(package["manifest"]), "files": dict(package["files"])}
    refusals: list[dict] = []

    def refuse(i: int, f: _Fail) -> dict:
        return {"package": original, "applied": 0,
                "refusals": refusals + [{"op": i, "rule": f.rule, "causes": f.causes, "text": f.text}]}

    if not isinstance(ops, list) or not ops or len(ops) > MAX_OPS:
        return refuse(0, _Fail("EDIT-02.count", f"a plan has 1 to {MAX_OPS} ops"))
    for i, op in enumerate(ops, 1):
        try:
            _prepass(op)
        except _Fail as f:
            refusals.append({"op": i, "rule": f.rule, "causes": f.causes, "text": f.text})
    if refusals:
        return {"package": original, "applied": 0, "refusals": refusals}
    before = set(validation_errors(original))
    start = before
    pkg = _Pkg(original)
    for i, op in enumerate(ops, 1):
        try:
            APPLY[op["op"]](template, pkg, op)
        except _Fail as f:
            return refuse(i, f)
        now = pkg.package()
        errors = validation_errors(now)
        new = [e for e in errors if e not in before]
        if new:
            return refuse(i, _Fail("EDIT-04.validate", new[0], [_rule(e) for e in new]))
        before = set(errors)
    final = pkg.package()
    new = [e for e in validation_errors(final) if e not in start]
    if new:
        return refuse(len(ops), _Fail("EDIT-04.validate", new[0], [_rule(e) for e in new]))
    return {"package": final, "applied": len(ops), "refusals": []}


def apply_ops(package: dict, ops: Any, template: dict | None = None) -> dict:
    """Apply a plan all or nothing. Returns {package, problems, applied}: on any problem the original package,
    applied 0, and "[RULE] op <n>: text" lines (op 0 = the plan as a whole)."""
    out = run(package, ops, template)
    problems = [f"[{r['rule']}] op {r['op']}: {r['text']}" + (f" ({', '.join(r['causes'])})" if r["causes"] else "")
                for r in out["refusals"]]
    return {"package": out["package"], "problems": problems, "applied": out["applied"]}


# ---------------------------------------------------------------- plain words (CAS-03)

def _clean(text: str) -> str:
    """Display-safe text: white space runs -> one space (trimmed); control, format, private-use and other refused
    code points (templates.text_refusal's set, single-line) -> U+FFFD; an emoji ZWJ stays."""
    cps = [ord(c) for c in text]
    out: list[str] = []
    for i, cp in enumerate(cps):
        if cp in T.JS_SPACE or cp == 0x85:
            if out and out[-1] != " ":
                out.append(" ")
            elif not out:
                out.append(" ")
            continue
        if cp == 0x200D and T._emoji_zwj(cps, i):
            out.append(chr(cp))
            continue
        bad = (0xD800 <= cp <= 0xDFFF or 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFE) == 0xFFFE
               or unicodedata.category(chr(cp)) in ("Cc", "Cf", "Co") or T._in(cp, T.TEXT_BAD_EXTRA))
        out.append("\ufffd" if bad else chr(cp))
    return "".join(out).strip(" ")


def _trim(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 1] + ELLIPSIS


def quote(text: str, n: int = VALUE_CHARS) -> str:
    """'text': cleaned, trimmed to n code points (the last one an ellipsis), then \\ and ' escaped."""
    t = _trim(_clean(text), n)
    return "'" + t.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _prescription_words(v: dict) -> str | None:
    if "do" in v:
        if not isinstance(v["do"], str):
            return None
        from .domain_parse import parse
        got = parse("exercise", v["do"]) if len(v["do"]) <= 200 else {"flag": "long"}
        return quote(v["do"]) if "flag" in got else _prescription_words(got)
    keys = [k for k in T.PRESCRIPTION if k in v]
    if not keys:
        return None
    for k in keys:
        x = v[k]
        if k == "reps":
            if not isinstance(x, str) or not T.REPS.fullmatch(x):
                return None
        elif isinstance(x, bool) or not isinstance(x, int):
            return None
    parts = []
    if "sets" in v and "reps" in v:
        parts.append(f"{v['sets']} \u00d7 {v['reps']}")
    elif "sets" in v:
        parts.append(f"{v['sets']} sets")
    elif "reps" in v:
        parts.append(v["reps"])
    if "rest_seconds" in v:
        parts.append(f"rest {v['rest_seconds']} s")
    if "minutes" in v:
        parts.append(f"{v['minutes']} min")
    return ", ".join(parts)


def render(value: Any, field: dict | None = None) -> str:
    """A value in plain words: option labels for a choice field, quoted text, numbers, prescriptions as 3 × 8."""
    if field is not None and field.get("kind") == "choice":
        for o in field.get("options", []):
            if T.dump_json(o["value"]) == T.dump_json(value):
                return o["label"]
    if value is T._MISSING or value is None:
        return "nothing"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else quote(repr(value))
    if isinstance(value, str):
        return quote(value)
    if isinstance(value, list):
        if not value:
            return "nothing"
        if all(isinstance(x, str) for x in value):
            return ", ".join(quote(x) for x in value)
        return f"{len(value)} item" + ("" if len(value) == 1 else "s")
    if isinstance(value, dict):
        if field is not None and field.get("kind") == "tools" and all(k in T.TOOLS for k in value):
            return ", ".join(sorted(value)) if value else "no tools"
        p = _prescription_words(value)
        if p is not None:
            return p
        for k in ("title", "name"):
            if isinstance(value.get(k), str):
                return quote(value[k])
        if isinstance(value.get("week"), int) and not isinstance(value.get("week"), bool):
            return f"week {value['week']}"
        return "a new value"
    return "a new value"


def _part(container: Any, token: str) -> str:
    if isinstance(container, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and int(token) < len(container):
        item = container[int(token)]
        if isinstance(item, dict):
            for k in ("title", "name", "exercise", "id"):
                if isinstance(item.get(k), str):
                    return _trim(_clean(item[k]), PART_CHARS)
            if isinstance(item.get("week"), int):
                return f"week {item['week']}"
        return f"item {int(token) + 1}"
    return _trim(_clean(token.replace("_", " ")), PART_CHARS)


def _label(field: dict, whole: Any, sub: list[str]) -> str:
    parts = [field.get("label", field["id"])]
    node = whole
    for i, t in enumerate(sub):
        nxt = T.ptr_get(node, [t]) if node is not T._MISSING else T._MISSING
        # a member that only holds the list the next token indexes adds nothing ("sessions", "exercises")
        if not (isinstance(node, dict) and isinstance(nxt, list) and i + 1 < len(sub)):
            parts.append(_part(node, t))
        node = nxt
    return quote(" > ".join(parts), LABEL_CHARS)


def _locator(src: dict) -> str:
    if "page" in src:
        return f"pp. {src['page']}\u2013{src['to']}" if "to" in src and src["to"] != src["page"] else f"p. {src['page']}"
    if "at" in src and isinstance(src["at"], int):
        h, rem = divmod(src["at"], 3600)
        m, s = divmod(rem, 60)
        return f"at {h}:{m:02d}:{s:02d}" if h else f"at {m}:{s:02d}"
    if "row" in src:
        return f"row {src['row']}"
    if isinstance(src.get("section"), str):
        return f"section {quote(src['section'])}"
    return ""


def _sentence(text: str) -> str:
    return _trim(text, MAX_WORDS)


def _describe(op: Any, template: dict, pkg: _Pkg) -> str:
    if not isinstance(op, dict) or op.get("op") not in OPS:
        return "Unknown change"
    kind = op["op"]
    try:
        if kind in ("set_field", "add_item", "remove_item"):
            path, tokens = parse_op_pointer(op.get("pointer"))
            try:
                field, ftokens, sub = _field_at(template, pkg, path, tokens)
                whole = pkg.get(path, ftokens)
                label = _label(field, whole, sub)
                at = T.ptr_get(whole, sub) if whole is not T._MISSING else T._MISSING
            except _Fail:
                field, label, at = None, quote(op.get("pointer", ""), LABEL_CHARS), T._MISSING
            fshow = field if field is not None and (kind != "set_field" or not sub) else None
            if kind == "set_field":
                new = render(op.get("value"), fshow)
                if at is T._MISSING:
                    return _sentence(f"Set {label} to {new}")
                return _sentence(f"Change {label} from {render(at, fshow)} to {new}")
            if kind == "add_item":
                return _sentence(f"Add {render(op.get('value'))} to {label}")
            idx = op.get("index")
            item = at[idx] if isinstance(at, list) and isinstance(idx, int) and 0 <= idx < len(at) else T._MISSING
            what = render(item) if item is not T._MISSING else f"item {idx + 1 if isinstance(idx, int) else '?'}"
            return _sentence(f"Remove {what} from {label}")
        if kind == "set_file":
            path = op.get("path", "")
            for k in pkg.manifest.get("knowledge", []) or []:
                if isinstance(k, dict) and k.get("file") == path:
                    return _sentence(f"Replace the text of lesson {quote(str(k.get('title', '')))}")
            for p in pkg.manifest.get("programs", []) or []:
                if isinstance(p, dict) and p.get("file") == path:
                    doc = pkg.get(path, [])
                    title = doc.get("title") if isinstance(doc, dict) and isinstance(doc.get("title"), str) \
                        and doc.get("title") else p.get("id", "")
                    return _sentence(f"Replace program {quote(str(title))}")
            content = pkg.manifest.get("content") if isinstance(pkg.manifest.get("content"), dict) else {}
            for k, v in sorted(content.items()):
                if v == path and k in ("exercises", "recipes", "forms"):
                    return _sentence(f"Replace the {k} file")
            return _sentence(f"Replace the file {quote(str(path))}")
        if kind == "add_knowledge":
            text = f"Add lesson {quote(str(op.get('title', '')))}"
            src = op.get("source")
            if isinstance(src, dict) and isinstance(src.get("material"), str):
                mats = pkg.manifest.get("materials") if isinstance(pkg.manifest.get("materials"), list) else []
                mat = next((m for m in mats if isinstance(m, dict) and m.get("id") == src["material"]), None)
                name = _trim(_clean(mat["title"]), 60) if mat and isinstance(mat.get("title"), str) \
                    else quote(src["material"])
                loc = _locator(src)
                text += f", from {name}" + (f" {loc}" if loc else "")
            return _sentence(text)
        if kind == "remove_knowledge":
            hit = next((k for k in pkg.manifest.get("knowledge", []) or []
                        if isinstance(k, dict) and k.get("id") == op.get("id")), None)
            title = hit.get("title") if hit and isinstance(hit.get("title"), str) else str(op.get("id", ""))
            return _sentence(f"Remove lesson {quote(title)}")
        if kind == "add_program_week":
            week = op.get("week") if isinstance(op.get("week"), dict) else {}
            sessions = week.get("sessions") if isinstance(week.get("sessions"), list) else []
            try:
                path = _program_path(pkg, str(op.get("program")))
                doc = pkg.get(path, [])
            except _Fail:
                doc = {}
            weeks = doc.get("weeks") if isinstance(doc, dict) and isinstance(doc.get("weeks"), list) else []
            title = doc.get("title") if isinstance(doc, dict) and isinstance(doc.get("title"), str) and doc["title"] \
                else str(op.get("program", ""))
            n = len(sessions)
            return _sentence(f"Add week {len(weeks) + 1} to program {quote(title)} with {n} session"
                             + ("" if n == 1 else "s"))
        if kind == "add_recipe":
            r = op.get("recipe") if isinstance(op.get("recipe"), dict) else {}
            return _sentence(f"Add recipe {quote(str(r.get('title', '')))}")
        if kind == "set_starters":
            s = op.get("starters")
            if not s:
                return "Remove every conversation starter"
            return _sentence(f"Change the conversation starters to {render(s)}")
    except _Fail:
        pass
    return "Unknown change"


def describe(op: Any, template: dict | None, package: dict) -> str:
    """One fixed English sentence for an op against `package` (spec/edit-ops.md#plain-words)."""
    return _describe(op, _template(template), _Pkg(package))


def plan_words(package: dict, ops: list, template: dict | None = None) -> list[str]:
    """The plan's sentences in order; each op is described against the package as the ops before it left it (an op
    that cannot apply leaves it unchanged; validation is not run here)."""
    template = _template(template)
    pkg = _Pkg(package)
    out = []
    for op in ops if isinstance(ops, list) else []:
        out.append(_describe(op, template, pkg))
        try:
            _shape(op)
            trial = _Pkg(pkg.package())
            APPLY[op["op"]](template, trial, op)
            pkg = _Pkg(trial.package())
        except _Fail:
            pass
    return out


# ---------------------------------------------------------------- diff (the review screen)

def _diff_value(path: str, tokens: list[str], a: Any, b: Any, out: list[dict]) -> None:
    if a is not T._MISSING and b is not T._MISSING and T.dump_json(a) == T.dump_json(b):
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            _diff_value(path, tokens + [k], a.get(k, T._MISSING), b.get(k, T._MISSING), out)
        return
    if isinstance(a, list) and isinstance(b, list):
        if len(a) == len(b):
            for i in range(len(a)):
                _diff_value(path, tokens + [str(i)], a[i], b[i], out)
            return
        if len(b) > len(a) and T.dump_json(b[:len(a)]) == T.dump_json(a):
            for i in range(len(a), len(b)):
                out.append({"pointer": format_pointer(path, tokens + [str(i)]), "new": copy.deepcopy(b[i])})
            return
    entry: dict = {"pointer": format_pointer(path, tokens)}
    if a is not T._MISSING:
        entry["old"] = copy.deepcopy(a)
    if b is not T._MISSING:
        entry["new"] = copy.deepcopy(b)
    out.append(entry)


def _file_value(files: dict, path: str) -> Any:
    if path not in files:
        return T._MISSING
    if path.endswith(".json"):
        try:
            return json.loads(files[path], parse_float=T._json_float)
        except ValueError:
            return files[path]
    return files[path]


def diff(package_a: dict, package_b: dict) -> list[dict]:
    """What changed from a to b: [{pointer, old?, new?}], the manifest first (keys in code point order), then each
    file by path; JSON values compared member by member, an array that only grew as its new items, text files whole.
    `old` is absent for something added, `new` for something removed."""
    out: list[dict] = []
    _diff_value(T.MANIFEST, [], package_a["manifest"], package_b["manifest"], out)
    for path in sorted(set(package_a["files"]) | set(package_b["files"])):
        _diff_value(path, [], _file_value(package_a["files"], path), _file_value(package_b["files"], path), out)
    return out


# ---------------------------------------------------------------- command line (stdlib only, offline)

def _write_package(pkg: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    (out / T.MANIFEST).write_text(json.dumps(pkg["manifest"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for rel, text in pkg["files"].items():
        p = (out / rel).resolve()
        if out.resolve() not in p.parents:
            raise SystemExit(f"refused: {rel} is outside the output folder")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def load_plan(path: str | Path) -> dict:
    """A plan file: {"format": "fidune.edit-plan.v1", "job"?: <template job>, "ops": [...]}."""
    doc = T.parse_answers(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("format") != "fidune.edit-plan.v1" or not isinstance(doc.get("ops"), list):
        raise ValueError("a plan is {\"format\": \"fidune.edit-plan.v1\", \"job\"?: ..., \"ops\": [...]}")
    return doc


def main(argv: list[str] | None = None) -> int:
    """python3 -m fidune_agents.edit_ops words|apply <package folder> <plan.json> [--out <new folder>]"""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 3 or args[0] not in ("words", "apply"):
        print(main.__doc__)
        return 2
    cmd, folder, plan_path = args[:3]
    plan = load_plan(plan_path)
    template = T.load(plan["job"]) if plan.get("job") else None
    pkg = T.package_from_dir(folder)
    for line in plan_words(pkg, plan["ops"], template):
        print(f"- {line}")
    if cmd == "words":
        return 0
    got = apply_ops(pkg, plan["ops"], template)
    for p in got["problems"]:
        print(p)
    if got["problems"]:
        print("PLAN REFUSED (nothing changed)")
        return 1
    if "--out" in args:
        _write_package(got["package"], Path(args[args.index("--out") + 1]))
    print(f"PLAN APPLIED ({got['applied']} ops; a draft only, nothing submitted or published)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
