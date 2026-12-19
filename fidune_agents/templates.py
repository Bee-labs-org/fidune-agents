"""Templates by job (plan 20261219-2126 phase 13; BRD-STU STD-28, §7.21, SPK-01, SPK-13, SNX-09, STL-01).

A template (`templates/<job>/template.json`, format `fidune.template.v1`, spec/templates.md) is data: a starting
package (`base` = agent.json, `files` = the other files), the portal's screens, and fields. Each field is a JSON
pointer into agent.json or into one of the package's files, with a closed `kind`. This module is the reference the
portal's TypeScript twin (cloud ph16) is checked against through spec/vectors/templates-v1.json and unicode-v1.json.

    load(job)                      -> template dict
    apply(template, answers)       -> package {"manifest": {...}, "files": {path: text}}
    extract(template, package)     -> answers (fields the template can show, plus `_rest` for everything else)
    fields_for(template, screen)   -> the field dicts of one screen, in screen order
    check_text(value, multiline)   -> NFC text or raises AnswerError("TPL-02.text")

`apply(extract(p)) == p` for every package, compared with `canonical()` (JSON files re-serialised canonically). A
package made by `apply` is already canonical, so for those it is byte-equal. The package does not record its template:
the portal keeps `{id, version} -> job` in its draft record.

Nothing here judges the package: `validate`, `fit` and the scenarios do, as for any package (SPK-01). No network.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
FORMAT = "fidune.template.v1"
JOBS = ("program-coach", "tutor", "ask-my-expertise", "planner", "habit-buddy", "tracker-reviewer",
        "intake-personalize")
KINDS = ("text", "longtext", "choice", "number", "list", "tools", "sets_reps_rest", "recipe", "week_plan", "form",
         "markdown_file", "exercises")
MANIFEST = "agent.json"
REST = "_rest"
MAX_INT = 2 ** 53 - 1


class AnswerError(ValueError):
    """Answers a template refuses. `errors` are "[TPL-02.<code>] <field>: <text>" lines, sorted."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = sorted(set(errors))


class _Refuse(Exception):
    def __init__(self, code: str, text: str):
        super().__init__(text)
        self.code, self.text = code, text


# ---------------------------------------------------------------- text (TPL-02.text)

def _refused_char(cp: int, multiline: bool) -> bool:
    if cp < 0x20:
        return not (multiline and cp in (0x09, 0x0A))
    return (0x7F <= cp <= 0x9F                      # DEL and C1 controls
            or 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069   # bidi embeddings, overrides, isolates
            or cp in (0x200B, 0x2060, 0xFEFF)       # zero-width space, word joiner, BOM (ZWJ/ZWNJ are allowed)
            or 0xD800 <= cp <= 0xDFFF               # lone surrogates
            or 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFE) == 0xFFFE)   # noncharacters


def check_text(value: Any, multiline: bool = False) -> str:
    """The text rule every answer string meets: a string; multiline text has CRLF and lone CR turned into LF; no
    refused code point (see `_refused_char`); the result is Unicode NFC. Lengths are counted in code points of the NFC
    text (spec/templates.md#text)."""
    if not isinstance(value, str):
        raise _Refuse("type", "expected text")
    if multiline:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    for ch in value:
        if _refused_char(ord(ch), multiline):
            raise _Refuse("text", f"refused character U+{ord(ch):04X}")
    return unicodedata.normalize("NFC", value)


def _length(field: dict, n: int, unit: str = "characters") -> None:
    lim = field.get("limits", {})
    lo = lim.get("min_length", 1 if field.get("required") else 0)
    hi = lim.get("max_length", 20000 if field["kind"] in ("longtext", "markdown_file") else 200)
    if n < lo:
        raise _Refuse("length", f"at least {lo} {unit}")
    if n > hi:
        raise _Refuse("length", f"at most {hi} {unit}")


def _all_strings_ok(value: Any) -> Any:
    """Every string inside a structured answer meets the multiline text rule; returns the NFC copy."""
    if isinstance(value, str):
        return check_text(value, multiline=True)
    if isinstance(value, list):
        return [_all_strings_ok(v) for v in value]
    if isinstance(value, dict):
        return {check_text(k): _all_strings_ok(v) for k, v in value.items()}
    if isinstance(value, float):
        if not value.is_integer():
            raise _Refuse("number", "whole numbers only")
        return int(value)
    return value


# ---------------------------------------------------------------- numbers

SPACES = " \t\u00a0\u202f\u3000"


def to_int(value: Any) -> int:
    """A number answer: a JSON number with a whole value (3 and 3.0 alike), or a string of ASCII digits with an
    optional leading '-', after full-width digits U+FF10..FF19 and the full-width minus U+FF0D are folded and SPACES
    trimmed at both ends. Arabic-Indic and other digits are refused (no guess)."""
    if isinstance(value, bool):
        raise _Refuse("number", "expected a whole number")
    if isinstance(value, int):
        out = value
    elif isinstance(value, float):
        if not value.is_integer():
            raise _Refuse("number", "expected a whole number")
        out = int(value)
    elif isinstance(value, str):
        s = "".join(chr(ord(c) - 0xFF10 + 0x30) if 0xFF10 <= ord(c) <= 0xFF19 else ("-" if c == "\uff0d" else c)
                    for c in value).strip(SPACES)
        if not re.fullmatch(r"-?[0-9]{1,15}", s):
            raise _Refuse("number", "expected a whole number in digits")
        out = int(s)
    else:
        raise _Refuse("number", "expected a whole number")
    if abs(out) > MAX_INT:
        raise _Refuse("number", "number too large")
    return out


# ---------------------------------------------------------------- JSON pointers (RFC 6901, object members only)

def parse_pointer(pointer: str) -> list[str]:
    """"" is the whole document; otherwise "/a/b" with ~1 -> / and ~0 -> ~. Field targets never index arrays."""
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"pointer {pointer!r} must start with '/'")
    out = []
    for tok in pointer[1:].split("/"):
        if re.search(r"~[^01]|~$", tok):
            raise ValueError(f"pointer {pointer!r} has a bad escape")
        out.append(tok.replace("~1", "/").replace("~0", "~"))
    return out


_MISSING = object()


def ptr_get(doc: Any, tokens: list[str]) -> Any:
    for t in tokens:
        if isinstance(doc, dict) and t in doc:
            doc = doc[t]
        elif isinstance(doc, list) and re.fullmatch(r"0|[1-9][0-9]*", t) and int(t) < len(doc):
            doc = doc[int(t)]
        else:
            return _MISSING
    return doc


def ptr_set(doc: dict, tokens: list[str], value: Any) -> None:
    for t in tokens[:-1]:
        nxt = doc.get(t)
        if not isinstance(nxt, dict):
            nxt = doc[t] = {}
        doc = nxt
    doc[tokens[-1]] = value


def ptr_remove(doc: dict, tokens: list[str]) -> None:
    for t in tokens[:-1]:
        doc = doc.get(t) if isinstance(doc, dict) else None
        if not isinstance(doc, dict):
            return
    if isinstance(doc, dict):
        doc.pop(tokens[-1], None)


# ---------------------------------------------------------------- packages

def dump_json(value: Any) -> str:
    """Canonical JSON text for a package file: sorted keys, "," ":" separators, UTF-8 (as fidune.bundle.v1)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def canonical(pkg: dict) -> bytes:
    """A package's canonical bytes for comparisons: every `.json` file re-serialised with `dump_json`, then the
    package as canonical JSON. Two packages with the same values give the same bytes."""
    files = {p: (dump_json(json.loads(t)) if p.endswith(".json") else t) for p, t in pkg["files"].items()}
    return dump_json({"files": files, "manifest": pkg["manifest"]}).encode("utf-8")


def package_from_dir(path: str | Path) -> dict:
    """A package folder as {manifest, files}: the files its manifest names, as `package.load` reads them."""
    from . import package as pkgmod
    pkg = pkgmod.load(path)
    return {"manifest": copy.deepcopy(pkg.manifest), "files": dict(pkg.files)}


def _is_json_file(path: str) -> bool:
    return path.endswith(".json")


class _Doc:
    """A package being read or written: agent.json plus files; JSON files are parsed on first use."""

    def __init__(self, pkg: dict):
        self.manifest = copy.deepcopy(pkg["manifest"])
        self.files = dict(pkg["files"])
        self.parsed: dict[str, Any] = {}

    def resolve(self, file_ref: str) -> str | None:
        """A target's file: "agent.json", a literal path, or a pointer into agent.json naming the path."""
        if file_ref.startswith("/"):
            got = ptr_get(self.manifest, parse_pointer(file_ref))
            return got if isinstance(got, str) else None
        return file_ref

    def json_of(self, path: str) -> Any:
        if path == MANIFEST:
            return self.manifest
        if path not in self.parsed:
            if path not in self.files:
                return _MISSING
            self.parsed[path] = json.loads(self.files[path])
        return self.parsed[path]

    def get(self, path: str, tokens: list[str]) -> Any:
        if path != MANIFEST and not _is_json_file(path):
            return self.files.get(path, _MISSING) if not tokens else _MISSING
        doc = self.json_of(path)
        return _MISSING if doc is _MISSING else ptr_get(doc, tokens)

    def set(self, path: str, tokens: list[str], value: Any) -> None:
        if path != MANIFEST and not _is_json_file(path):
            self.files[path] = value
            return
        if not tokens:
            raise _Refuse("target", "a JSON file target needs a pointer")
        doc = self.json_of(path)
        if doc is _MISSING:
            doc = self.parsed[path] = {}
        ptr_set(doc, tokens, value)

    def remove(self, path: str, tokens: list[str]) -> None:
        if path != MANIFEST and not _is_json_file(path):
            self.files.pop(path, None)
            return
        doc = self.json_of(path)
        if doc is not _MISSING and tokens:
            ptr_remove(doc, tokens)

    def package(self) -> dict:
        files = dict(self.files)
        for path, doc in self.parsed.items():
            files[path] = dump_json(doc)
        return {"manifest": self.manifest, "files": dict(sorted(files.items()))}


# ---------------------------------------------------------------- templates

def load(job: str, root: Path = TEMPLATES) -> dict:
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}; one of {', '.join(JOBS)}")
    return json.loads((root / job / "template.json").read_text(encoding="utf-8"))


def load_example(job: str, name: str, root: Path = TEMPLATES) -> dict:
    return json.loads((root / job / name).read_text(encoding="utf-8"))


def base_package(template: dict) -> dict:
    """The template's starting package: base as agent.json; `files` values that are not strings are JSON files."""
    files = {p: (v if isinstance(v, str) else dump_json(v)) for p, v in template.get("files", {}).items()}
    return {"manifest": copy.deepcopy(template["base"]), "files": dict(sorted(files.items()))}


def fields_for(template: dict, screen: str) -> list[dict]:
    by_id = {f["id"]: f for f in template["fields"]}
    for s in template["screens"]:
        if s["id"] == screen:
            return [by_id[f] for f in s["fields"]]
    raise KeyError(screen)


def _strip_targets(template: dict, doc: _Doc, only: set[str] | None = None) -> None:
    """Remove every field's target (or the fields in `only`) from a package being built."""
    for f in template["fields"]:
        if only is not None and f["id"] not in only:
            continue
        path = doc.resolve(f["target"]["file"])
        if path is None:
            continue
        tokens = parse_pointer(f["target"]["pointer"])
        if f["kind"] == "markdown_file":
            for k in doc.get(path, tokens) if isinstance(doc.get(path, tokens), list) else []:
                if isinstance(k, dict) and isinstance(k.get("file"), str):
                    doc.files.pop(k["file"], None)
        doc.remove(path, tokens)


# ---------------------------------------------------------------- kinds: encode (answer -> value), decode (value -> answer)

def _choice(field: dict, value: Any) -> Any:
    for opt in field["options"]:
        if dump_json(opt["value"]) == dump_json(value):
            return copy.deepcopy(opt["value"])
    raise _Refuse("choice", "not one of the options")


def _text_list(field: dict, value: Any) -> list[str]:
    if not isinstance(value, list):
        raise _Refuse("type", "expected a list of text")
    lim = field.get("limits", {})
    if len(value) > lim.get("max_items", 20) or len(value) < lim.get("min_items", 0):
        raise _Refuse("length", f"between {lim.get('min_items', 0)} and {lim.get('max_items', 20)} items")
    out = []
    for item in value:
        t = check_text(item)
        if len(t) > lim.get("max_length", 200) or len(t) < 1:
            raise _Refuse("length", f"each item 1 to {lim.get('max_length', 200)} characters")
        out.append(t)
    return out


TOOLS = {"booking": ("slot_minutes", 15, 240), "drops": ("max_per_month", 1, 8), "challenges": ("max_days", 1, 90),
         "events": ("max_per_month", 1, 8), "files": ("max_files", 1, 20), "reminders": ("max_per_week", 1, 14)}


def _tools(field: dict, value: Any) -> dict:
    """STL-01: switches over schema revision 2's `tools{}`, each with its one typed setting. Reserved until W4-04:
    `submit` refuses any tool (STL-01.reserved), so the portal shows them off."""
    if not isinstance(value, dict):
        raise _Refuse("type", "expected an object of tools")
    allowed = field.get("options_tools", list(TOOLS))
    out = {}
    for name, settings in value.items():
        if name not in TOOLS or name not in allowed:
            raise _Refuse("tools", f"tool {name!r} is not offered")
        if not isinstance(settings, dict):
            raise _Refuse("tools", f"tool {name!r} settings must be an object")
        key, lo, hi = TOOLS[name]
        if set(settings) - {key}:
            raise _Refuse("tools", f"tool {name!r} has one setting, {key}")
        out[name] = {}
        if key in settings:
            n = to_int(settings[key])
            if not lo <= n <= hi:
                raise _Refuse("tools", f"{name}.{key} is {lo} to {hi}")
            out[name][key] = n
    return out


PRESCRIPTION = ("sets", "reps", "rest_seconds", "minutes")


def _prescription(value: Any) -> dict:
    """sets_reps_rest: {sets?, reps?, rest_seconds?, minutes?} or a phrase parsed by domain_parse ("exercise")."""
    if isinstance(value, str):
        from .domain_parse import parse
        got = parse("exercise", check_text(value))
        if "flag" in got:
            raise _Refuse("parse", f"could not read {value!r} ({got['flag']})")
        return got
    if not isinstance(value, dict) or not value or set(value) - set(PRESCRIPTION):
        raise _Refuse("type", f"expected a phrase or an object of {', '.join(PRESCRIPTION)}")
    out = {}
    for k, v in value.items():
        if k == "reps":
            out[k] = check_text(v)
            if not 1 <= len(out[k]) <= 40:
                raise _Refuse("length", "reps is 1 to 40 characters")
        else:
            out[k] = to_int(v)
            if not 0 <= out[k] <= 3600:
                raise _Refuse("number", f"{k} is 0 to 3600")
    return out


def _objects(value: Any, what: str, max_items: int) -> list[dict]:
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise _Refuse("type", f"expected a list of {what}")
    if len(value) > max_items:
        raise _Refuse("length", f"at most {max_items} {what}")
    return value


def _keys(obj: dict, required: tuple, optional: tuple, what: str) -> None:
    missing = [k for k in required if k not in obj]
    extra = sorted(set(obj) - set(required) - set(optional))
    if missing or extra:
        raise _Refuse("type", f"{what}: " + (f"needs {', '.join(missing)}" if missing else f"unknown {', '.join(extra)}"))


SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def _slug_id(v: Any, what: str) -> str:
    if not isinstance(v, str) or not SLUG.fullmatch(v):
        raise _Refuse("type", f"{what} id must be a slug [a-z0-9-], 1 to 64 characters")
    return v


def _unique(ids: list[str], what: str) -> None:
    if len(set(ids)) != len(ids):
        raise _Refuse("type", f"{what} ids must be unique")


def _exercises(field: dict, value: Any) -> list[dict]:
    items = _objects(value, "exercises", field.get("limits", {}).get("max_items", 100))
    out = []
    for e in items:
        _keys(e, ("id", "name"), ("equipment", "cues", "alternatives"), "exercise")
        e = _all_strings_ok(e)
        _slug_id(e["id"], "exercise")
        if not isinstance(e["name"], str) or not 1 <= len(e["name"]) <= 80:
            raise _Refuse("length", "an exercise name is 1 to 80 characters")
        if "alternatives" in e and not (isinstance(e["alternatives"], list)
                                        and all(isinstance(a, str) for a in e["alternatives"])):
            raise _Refuse("type", "alternatives is a list of exercise ids")
        for k in ("equipment", "cues"):
            if k in e and not isinstance(e[k], str):
                raise _Refuse("type", f"{k} is text")
        out.append(e)
    _unique([e["id"] for e in out], "exercise")
    return out


def _week_plan(field: dict, value: Any) -> list[dict]:
    weeks = _objects(value, "weeks", field.get("limits", {}).get("max_items", 52))
    if not weeks:
        raise _Refuse("length", "at least one week")
    out, sessions = [], []
    for i, w in enumerate(weeks, 1):
        _keys(w, ("week", "sessions"), ("focus",), "week")
        if to_int(w["week"]) != i:
            raise _Refuse("type", "weeks are numbered 1..n in order")
        nw: dict = {"week": i, "sessions": []}
        if "focus" in w:
            nw["focus"] = check_text(w["focus"])
        for s in _objects(w["sessions"], "sessions", 14):
            _keys(s, ("id", "title", "exercises"), (), "session")
            ns = {"id": _slug_id(s["id"], "session"), "title": check_text(s["title"]), "exercises": []}
            sessions.append(ns["id"])
            for x in _objects(s["exercises"], "exercises", 30):
                _keys(x, ("exercise",), PRESCRIPTION + ("do",), "session exercise")
                nx = {"exercise": _slug_id(x["exercise"], "exercise")}
                if "do" in x:
                    if set(x) & set(PRESCRIPTION):
                        raise _Refuse("type", "give `do` or sets/reps/rest/minutes, not both")
                    nx.update(_prescription(x["do"]))
                elif len(x) > 1:
                    nx.update(_prescription({k: v for k, v in x.items() if k != "exercise"}))
                ns["exercises"].append(nx)
            nw["sessions"].append(ns)
        out.append(nw)
    _unique(sessions, "session")
    return out


RECIPE_KEYS = ("id", "title", "servings", "contains", "ingredients", "steps")
RECIPE_OPTIONAL = ("cuisine", "minutes", "tags", "keeps")
INGREDIENT_KEYS = ("item",)
INGREDIENT_OPTIONAL = ("qty", "unit", "aisle")


def _recipes(field: dict, value: Any) -> list[dict]:
    """Recipes (fidune.recipes.v1 items). `contains` is required, even when empty: the meal planner trusts it to
    filter allergens, so a recipe with unknown allergens is refused (TPL-02.contains), never guessed. `servings` may
    be "serves 4"; `keeps` ("keeps 3 days") becomes the last step (lead decision: fridge days live in recipe text)."""
    from .meals import ALLERGEN_WORDS
    items = _objects(value, "recipes", field.get("limits", {}).get("max_items", 60))
    out = []
    for r in items:
        if "contains" not in r:
            raise _Refuse("contains", f"recipe {r.get('id')!r} must list its allergens in contains ([] for none)")
        _keys(r, RECIPE_KEYS, RECIPE_OPTIONAL, "recipe")
        r = _all_strings_ok(r)
        nr: dict = {"id": _slug_id(r["id"], "recipe"), "title": r["title"]}
        if not isinstance(r["title"], str) or not 1 <= len(r["title"]) <= 120:
            raise _Refuse("length", "a recipe title is 1 to 120 characters")
        if isinstance(r["servings"], str):
            from .domain_parse import parse
            got = parse("servings", r["servings"])
            if "flag" in got:
                raise _Refuse("parse", f"could not read servings {r['servings']!r}")
            nr["servings"] = got["servings"]
        else:
            nr["servings"] = to_int(r["servings"])
        if not 1 <= nr["servings"] <= 100:
            raise _Refuse("number", "servings is 1 to 100")
        if not isinstance(r["contains"], list) or any(c not in ALLERGEN_WORDS for c in r["contains"]):
            raise _Refuse("contains", f"contains lists allergen ids: {', '.join(sorted(ALLERGEN_WORDS))}")
        nr["contains"] = r["contains"]
        ings = []
        for ing in _objects(r["ingredients"], "ingredients", 40):
            _keys(ing, INGREDIENT_KEYS, INGREDIENT_OPTIONAL, "ingredient")
            ni = {k: v for k, v in ing.items()}
            if "qty" in ni:
                ni["qty"] = to_int(ni["qty"])
            ings.append(ni)
        nr["ingredients"] = ings
        if not isinstance(r["steps"], list) or not all(isinstance(s, str) for s in r["steps"]):
            raise _Refuse("type", "steps is a list of text")
        nr["steps"] = list(r["steps"])
        for k in ("cuisine", "tags", "minutes"):
            if k in r:
                nr[k] = to_int(r[k]) if k == "minutes" else r[k]
        if "keeps" in r:
            from .domain_parse import parse
            got = parse("keeps", r["keeps"])
            if "flag" in got:
                raise _Refuse("parse", f"could not read {r['keeps']!r} ({got['flag']})")
            nr["steps"].append(got["step"])
        out.append(nr)
    _unique([r["id"] for r in out], "recipe")
    return out


def _forms(field: dict, value: Any) -> list[dict]:
    """Intake forms (fidune.form.v1 `forms`): shape and text here; the package validator checks the rest."""
    items = _objects(value, "forms", field.get("limits", {}).get("max_items", 4))
    out = [_all_strings_ok(f) for f in items]
    for f in out:
        _slug_id(f.get("id"), "form")
    _unique([f["id"] for f in out], "form")
    return out


def _materials(field: dict, value: Any) -> list[dict]:
    """markdown_file: knowledge materials [{id, title, text}] -> manifest `knowledge` entries pointing at
    knowledge/<id>.md (redistributable) and the files' text. Plain text or Markdown only (PDF waits for W5-01)."""
    items = _objects(value, "materials", field.get("limits", {}).get("max_items", 20))
    out = []
    for k in items:
        _keys(k, ("id", "title", "text"), (), "material")
        text = check_text(k["text"], multiline=True)
        if not 1 <= len(text) <= field.get("limits", {}).get("max_length", 20000):
            raise _Refuse("length", f"a material is 1 to {field.get('limits', {}).get('max_length', 20000)} characters")
        title = check_text(k["title"])
        if not 1 <= len(title) <= 80:
            raise _Refuse("length", "a material title is 1 to 80 characters")
        out.append({"id": _slug_id(k["id"], "material"), "title": title, "text": text})
    _unique([k["id"] for k in out], "material")
    return out


def _encode(field: dict, value: Any) -> Any:
    kind = field["kind"]
    if kind in ("text", "longtext"):
        t = check_text(value, multiline=kind == "longtext")
        _length(field, len(t))
        pattern = field.get("limits", {}).get("pattern")
        if pattern and not re.fullmatch(pattern, t):
            raise _Refuse("pattern", "does not have the expected form")
        return t
    if kind == "choice":
        return _choice(field, value)
    if kind == "number":
        n = to_int(value)
        lim = field.get("limits", {})
        if n < lim.get("min", -MAX_INT) or n > lim.get("max", MAX_INT):
            raise _Refuse("number", f"{lim.get('min')} to {lim.get('max')}")
        return n
    if kind == "list":
        return _text_list(field, value)
    if kind == "tools":
        return _tools(field, value)
    if kind == "sets_reps_rest":
        return _prescription(value)
    if kind == "recipe":
        return _recipes(field, value)
    if kind == "week_plan":
        return _week_plan(field, value)
    if kind == "form":
        return _forms(field, value)
    if kind == "markdown_file":
        return _materials(field, value)
    if kind == "exercises":
        return _exercises(field, value)
    raise _Refuse("type", f"unknown kind {kind}")


def _decode(field: dict, value: Any, doc: _Doc) -> Any:
    """The answer that encodes back to exactly `value`, or _MISSING when this field cannot show it (it then stays
    in `_rest`)."""
    if field["kind"] == "markdown_file":
        if not isinstance(value, list):
            return _MISSING
        out = []
        for k in value:
            if (not isinstance(k, dict) or set(k) != {"id", "title", "file", "redistributable"}
                    or k["redistributable"] is not True or k.get("file") != f"knowledge/{k.get('id')}.md"
                    or k["file"] not in doc.files):
                return _MISSING
            out.append({"id": k["id"], "title": k["title"], "text": doc.files[k["file"]]})
        value = out
    try:
        again = _encode(field, copy.deepcopy(value))
    except _Refuse:
        return _MISSING
    if field["kind"] == "markdown_file":
        return value if again == value else _MISSING
    return copy.deepcopy(value) if dump_json(again) == dump_json(value) else _MISSING


def _write(field: dict, value: Any, doc: _Doc, path: str, tokens: list[str]) -> None:
    if field["kind"] == "markdown_file":
        entries = []
        for k in value:
            rel = f"knowledge/{k['id']}.md"
            entries.append({"id": k["id"], "title": k["title"], "file": rel, "redistributable": True})
            doc.files[rel] = k["text"]
        doc.set(path, tokens, entries)
    else:
        doc.set(path, tokens, value)


# ---------------------------------------------------------------- apply / extract

def apply(template: dict, answers: dict) -> dict:
    """Answers -> package. Starts from `answers._rest` when given, else from the template's base with every field
    target removed (a field's value in `base` is the editor's starting value, never output by itself); then writes
    each answered field. Raises AnswerError with every refusal."""
    if not isinstance(answers, dict):
        raise AnswerError(["[TPL-02.type] answers: expected an object"])
    errors: list[str] = []
    by_id = {f["id"]: f for f in template["fields"]}
    for key in answers:
        if key != REST and key not in by_id:
            errors.append(f"[TPL-02.unknown] {key}: not a field of template {template['job']}")
    rest = answers.get(REST)
    if rest is not None:
        if (not isinstance(rest, dict) or set(rest) != {"files", "manifest"} or not isinstance(rest["manifest"], dict)
                or not isinstance(rest["files"], dict) or not all(isinstance(v, str) for v in rest["files"].values())):
            raise AnswerError(errors + ["[TPL-02.rest] _rest: expected {manifest, files} as extract writes it"])
        doc = _Doc(rest)
    else:
        doc = _Doc(base_package(template))
        _strip_targets(template, doc)
    for f in template["fields"]:
        if f["id"] not in answers:
            if f.get("required") and rest is None:
                errors.append(f"[TPL-02.required] {f['id']}: required")
            continue
        try:
            value = _encode(f, answers[f["id"]])
            path = doc.resolve(f["target"]["file"])
            if path is None:
                raise _Refuse("target", f"target file {f['target']['file']} does not resolve")
            _write(f, value, doc, path, parse_pointer(f["target"]["pointer"]))
        except _Refuse as e:
            errors.append(f"[TPL-02.{e.code}] {f['id']}: {e.text}")
    if errors:
        raise AnswerError(errors)
    return doc.package()


def extract(template: dict, pkg: dict) -> dict:
    """Package -> answers: each field the template can show; everything else in `_rest` (only when it differs from
    what the template's base would give), so `apply(template, extract(template, pkg))` rebuilds `pkg`."""
    doc = _Doc(pkg)
    answers: dict = {}
    for f in template["fields"]:
        path = doc.resolve(f["target"]["file"])
        if path is None:
            continue
        value = doc.get(path, parse_pointer(f["target"]["pointer"]))
        if value is _MISSING:
            continue
        got = _decode(f, value, doc)
        if got is not _MISSING:
            answers[f["id"]] = got
    rest = _Doc(pkg)
    _strip_targets(template, rest, only=set(answers))
    base = _Doc(base_package(template))
    _strip_targets(template, base)
    if canonical(rest.package()) != canonical(base.package()):
        answers[REST] = rest.package()
    return answers
