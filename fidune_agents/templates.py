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
# The text rule matches cloud's TEXT_BAD / VS_BAD / EMOJI_ZWJ (control-plane/src/space-user.ts, review 2026-12-20 M1).

# Extended_Pictographic (Unicode emoji-data.txt; unchanged from Unicode 13 to 16, unassigned code points included).
EXT_PICT = (
    (0x00A9, 0x00A9), (0x00AE, 0x00AE), (0x203C, 0x203C), (0x2049, 0x2049), (0x2122, 0x2122), (0x2139, 0x2139),
    (0x2194, 0x2199), (0x21A9, 0x21AA), (0x231A, 0x231B), (0x2328, 0x2328), (0x2388, 0x2388), (0x23CF, 0x23CF),
    (0x23E9, 0x23F3), (0x23F8, 0x23FA), (0x24C2, 0x24C2), (0x25AA, 0x25AB), (0x25B6, 0x25B6), (0x25C0, 0x25C0),
    (0x25FB, 0x25FE), (0x2600, 0x2605), (0x2607, 0x2612), (0x2614, 0x2685), (0x2690, 0x2705), (0x2708, 0x2712),
    (0x2714, 0x2714), (0x2716, 0x2716), (0x271D, 0x271D), (0x2721, 0x2721), (0x2728, 0x2728), (0x2733, 0x2734),
    (0x2744, 0x2744), (0x2747, 0x2747), (0x274C, 0x274C), (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757),
    (0x2763, 0x2767), (0x2795, 0x2797), (0x27A1, 0x27A1), (0x27B0, 0x27B0), (0x27BF, 0x27BF), (0x2934, 0x2935),
    (0x2B05, 0x2B07), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50), (0x2B55, 0x2B55), (0x3030, 0x3030), (0x303D, 0x303D),
    (0x3297, 0x3297), (0x3299, 0x3299), (0x1F000, 0x1F0FF), (0x1F10D, 0x1F10F), (0x1F12F, 0x1F12F),
    (0x1F16C, 0x1F171), (0x1F17E, 0x1F17F), (0x1F18E, 0x1F18E), (0x1F191, 0x1F19A), (0x1F1AD, 0x1F1E5),
    (0x1F201, 0x1F20F), (0x1F21A, 0x1F21A), (0x1F22F, 0x1F22F), (0x1F232, 0x1F23A), (0x1F23C, 0x1F23F),
    (0x1F249, 0x1F3FA), (0x1F400, 0x1F53D), (0x1F546, 0x1F64F), (0x1F680, 0x1F6FF), (0x1F774, 0x1F77F),
    (0x1F7D5, 0x1F7FF), (0x1F80C, 0x1F80F), (0x1F848, 0x1F84F), (0x1F85A, 0x1F85F), (0x1F888, 0x1F88F),
    (0x1F8AE, 0x1F8FF), (0x1F90C, 0x1F93A), (0x1F93C, 0x1F945), (0x1F947, 0x1FAFF), (0x1FC00, 0x1FFFD),
)
# Besides every Cc (controls), Cf (format) and Co (private use) code point: line and paragraph separators,
# blank-looking letters, invisible marks, the tag block, and every space but U+0020.
TEXT_BAD_EXTRA = ((0x2028, 0x2029), (0x115F, 0x1160), (0x3164, 0x3164), (0xFFA0, 0xFFA0), (0x2800, 0x2800),
                  (0xE0000, 0xE007F), (0x034F, 0x034F), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x00A0, 0x00A0),
                  (0x1680, 0x1680), (0x2000, 0x200A), (0x202F, 0x202F), (0x205F, 0x205F), (0x3000, 0x3000))
# ECMAScript \s (what cloud's VS_BAD treats as white space).
JS_SPACE = frozenset([0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF]
                     + list(range(0x2000, 0x200B)))


def _in(cp: int, ranges) -> bool:
    return any(lo <= cp <= hi for lo, hi in ranges)


def is_ext_pict(cp: int) -> bool:
    return _in(cp, EXT_PICT)


def _emoji_zwj(cps: list[int], i: int) -> bool:
    """U+200D directly between two Extended_Pictographic code points; the first may be followed by U+FE0F and then a
    skin-tone modifier U+1F3FB..U+1F3FF (cloud EMOJI_ZWJ)."""
    if i + 1 >= len(cps) or not is_ext_pict(cps[i + 1]):
        return False
    j = i - 1
    if j >= 0 and 0x1F3FB <= cps[j] <= 0x1F3FF:
        j -= 1
    if j >= 0 and cps[j] == 0xFE0F:
        j -= 1
    return j >= 0 and is_ext_pict(cps[j])


def text_refusal(value: str, multiline: bool = False) -> int | None:
    """The first refused code point of `value` (after multiline CRLF/CR -> LF), or None. Refused: any surrogate code
    point (a lone or reversed surrogate); noncharacters (U+FDD0..U+FDEF, U+xFFFE, U+xFFFF); every Cc, Cf and Co code
    point and TEXT_BAD_EXTRA, except LF (and TAB) in multiline text and an emoji ZWJ (`_emoji_zwj`); a variation
    selector U+FE00..U+FE0F first, after ECMAScript white space or after another selector (cloud VS_BAD)."""
    cps = [ord(c) for c in value]
    for i, cp in enumerate(cps):
        if 0xD800 <= cp <= 0xDFFF or 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFE) == 0xFFFE:
            return cp
        if multiline and cp in (0x09, 0x0A):
            continue
        if cp == 0x200D and _emoji_zwj(cps, i):
            continue
        if 0xFE00 <= cp <= 0xFE0F:
            if i == 0 or cps[i - 1] in JS_SPACE or 0xFE00 <= cps[i - 1] <= 0xFE0F:
                return cp
            continue
        if unicodedata.category(chr(cp)) in ("Cc", "Cf", "Co") or _in(cp, TEXT_BAD_EXTRA):
            return cp
    return None


def check_text(value: Any, multiline: bool = False) -> str:
    """The text rule every answer string meets: a string; multiline text has CRLF and lone CR turned into LF; no
    refused code point (`text_refusal`); the result is Unicode NFC. Lengths are counted in code points of the NFC
    text (spec/templates.md#text-and-numbers)."""
    if not isinstance(value, str):
        raise _Refuse("type", "expected text")
    if multiline:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    bad = text_refusal(value, multiline)
    if bad is not None:
        raise _Refuse("text", f"refused character U+{bad:04X}")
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


def _json_float(text: str) -> Any:
    """JSON numbers with a fraction or exponent: an integral value within MAX_INT reads as an integer (1.0 -> 1, as
    every JavaScript parser sees it); anything else stays a float, which `_rest` refuses (numbers_problem)."""
    f = float(text)
    return int(f) if f.is_integer() and abs(f) <= MAX_INT else f


def numbers_problem(value: Any) -> str | None:
    """A JSON value's first number a twin could not reproduce byte for byte: a float that is not integral, or an
    integer beyond +-MAX_INT. None when every number is a safe integer (integral floats count as integers)."""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, bool):
            continue
        if isinstance(v, float) and not (v.is_integer() and abs(v) <= MAX_INT):
            return repr(v)
        if isinstance(v, int) and abs(v) > MAX_INT:
            return str(v)
        if isinstance(v, dict):
            stack += list(v.values())
        elif isinstance(v, list):
            stack += v
    return None


def ints(value: Any) -> Any:
    """A copy with integral floats as integers (numbers_problem checked first)."""
    if isinstance(value, float):
        return int(value)
    if isinstance(value, list):
        return [ints(v) for v in value]
    if isinstance(value, dict):
        return {k: ints(v) for k, v in value.items()}
    return value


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
            self.parsed[path] = json.loads(self.files[path], parse_float=_json_float)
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
    """STL-01: switches over schema revision 2's `tools{}`, each with its one typed setting (revision 3's extra settings
    are set in the package, not through a template; templates-v1 is unchanged). `submit` refuses a tool until its review
    gate opens (spec/review-gates.json `tools`, STL-01.reserved), so the portal shows closed ones off."""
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
PRESCRIPTION_RANGE = {"sets": (1, 20), "rest_seconds": (0, 3600), "minutes": (1, 600)}
REPS = re.compile(r"([1-9][0-9]{0,3})(?:-([1-9][0-9]{0,3}))?( seconds)?(?: each (?:side|arm|leg))?")


def check_reps(value: Any) -> str:
    """reps in object form (ASCII, whole match): what domain_parse writes ("8", "8-10", "60 seconds") and the
    reference programs' forms ("10 each side", "8-10 each arm", "20-30 seconds", "15 seconds each side"). Counts are
    1..500, seconds 1..3600 (the domain_parse ranges); a range is low-high with low < high."""
    if not isinstance(value, str):
        raise _Refuse("type", "reps is text, such as 8, 8-10 or 30 seconds")
    m = REPS.fullmatch(value)
    if not m:
        raise _Refuse("parse", f"could not read reps {value!r}")
    cap = 3600 if m.group(3) else 500
    lo, hi = int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
    if lo > cap or (hi is not None and (hi > cap or lo >= hi)):
        raise _Refuse("number", f"reps is 1 to {cap}; a range goes low to high")
    return value


def _prescription(value: Any) -> dict:
    """sets_reps_rest: {sets?, reps?, rest_seconds?, minutes?} or a phrase parsed by domain_parse ("exercise").
    Ranges as domain_parse: sets 1..20, rest_seconds 0..3600, minutes 1..600; reps by check_reps."""
    if isinstance(value, str):
        from .domain_parse import parse
        got = parse("exercise", check_text(value))
        if "flag" in got:
            raise _Refuse("parse", f"could not read {value!r} ({got['flag']})")
        value = got
    if not isinstance(value, dict) or not value or set(value) - set(PRESCRIPTION):
        raise _Refuse("type", f"expected a phrase or an object of {', '.join(PRESCRIPTION)}")
    out = {}
    for k in PRESCRIPTION:
        if k not in value:
            continue
        if k == "reps":
            out[k] = check_reps(value[k])
        else:
            out[k] = to_int(value[k])
            lo, hi = PRESCRIPTION_RANGE[k]
            if not lo <= out[k] <= hi:
                raise _Refuse("number", f"{k} is {lo} to {hi}")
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


def _text_of(value: Any, what: str, lo: int, hi: int, multiline: bool = False) -> str:
    """A text value inside a structured answer: the text rule, then 1..hi code points (lo may be 0)."""
    if not isinstance(value, str):
        raise _Refuse("type", f"{what} is text")
    t = check_text(value, multiline)
    if not lo <= len(t) <= hi:
        raise _Refuse("length", f"{what} is {lo} to {hi} characters")
    return t


def _text_items(value: Any, what: str, max_items: int, hi: int) -> list[str]:
    if not isinstance(value, list):
        raise _Refuse("type", f"{what} is a list of text")
    if len(value) > max_items:
        raise _Refuse("length", f"at most {max_items} {what}")
    return [_text_of(v, f"each of {what}", 1, hi) for v in value]


def _exercises(field: dict, value: Any) -> list[dict]:
    """The exercise library (fidune.exercises.v1 items): id slug, name 1..80, equipment 1..80, cues 1..300,
    alternatives a list (at most 10) of other exercise ids of this library."""
    items = _objects(value, "exercises", field.get("limits", {}).get("max_items", 100))
    out = []
    for e in items:
        _keys(e, ("id", "name"), ("equipment", "cues", "alternatives"), "exercise")
        ne = {"id": _slug_id(e["id"], "exercise"), "name": _text_of(e["name"], "an exercise name", 1, 80)}
        if "equipment" in e:
            ne["equipment"] = _text_of(e["equipment"], "equipment", 1, 80)
        if "cues" in e:
            ne["cues"] = _text_of(e["cues"], "cues", 1, 300)
        if "alternatives" in e:
            alts = e["alternatives"]
            if not isinstance(alts, list) or len(alts) > 10:
                raise _Refuse("type", "alternatives is a list of at most 10 exercise ids")
            ne["alternatives"] = [_slug_id(a, "alternative exercise") for a in alts]
            _unique(ne["alternatives"], "alternative exercise")
        out.append({k: ne[k] for k in e})
    ids = [e["id"] for e in out]
    _unique(ids, "exercise")
    for e in out:
        for a in e.get("alternatives", []):
            if a not in ids or a == e["id"]:
                raise _Refuse("type", f"exercise {e['id']}: alternative {a!r} is not another exercise of this library")
    return out


def _week_plan(field: dict, value: Any) -> list[dict]:
    """Weeks 1..n in order; focus 1..200; at most 14 sessions a week, id slug unique across weeks, title 1..80, at
    most 30 exercises each, each an exercise id with a prescription (`do` phrase or the object keys)."""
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
            nw["focus"] = _text_of(w["focus"], "a week's focus", 1, 200)
        for s in _objects(w["sessions"], "sessions", 14):
            _keys(s, ("id", "title", "exercises"), (), "session")
            ns = {"id": _slug_id(s["id"], "session"), "title": _text_of(s["title"], "a session title", 1, 80),
                  "exercises": []}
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


def recipe_allergen_gaps(recipe: dict) -> list[str]:
    """Allergen ids the recipe's own words name (meals.allergens_in_recipe over its title, ingredient items and
    steps) that its `contains` does not list. The planner trusts `contains`, so a gap is refused, never guessed."""
    from .meals import allergens_in_recipe
    words = [recipe.get("title", "")] + [i.get("item", "") for i in recipe.get("ingredients", [])] + \
        list(recipe.get("steps", []))
    found = allergens_in_recipe("\n".join(w for w in words if isinstance(w, str)))
    return sorted(found - set(recipe.get("contains", [])))


def _recipes(field: dict, value: Any) -> list[dict]:
    """Recipes (fidune.recipes.v1 items). `contains` is required, even when empty: the meal planner trusts it to
    filter allergens, so a recipe with unknown allergens, or whose own words name an allergen `contains` leaves out,
    is refused (TPL-02.contains), never guessed. `servings` may be "serves 4"; `keeps` ("keeps 3 days", at most 4)
    becomes the last step (lead decision: fridge days live in recipe text). Caps: title 1..120, cuisine 1..60, tags
    at most 10 of 1..30, minutes 1..600, at most 40 ingredients (item 1..80, unit 0..20, aisle 0..40, qty
    0..100000), steps 1..30 of 1..500."""
    from .meals import ALLERGEN_WORDS
    items = _objects(value, "recipes", field.get("limits", {}).get("max_items", 60))
    out = []
    for r in items:
        if "contains" not in r:
            raise _Refuse("contains", f"recipe {r.get('id')!r} must list its allergens in contains ([] for none)")
        _keys(r, RECIPE_KEYS, RECIPE_OPTIONAL, "recipe")
        nr: dict = {"id": _slug_id(r["id"], "recipe"), "title": _text_of(r["title"], "a recipe title", 1, 120)}
        if isinstance(r["servings"], str):
            from .domain_parse import parse
            got = parse("servings", check_text(r["servings"]))
            if "flag" in got:
                raise _Refuse("parse", f"could not read servings {r['servings']!r}")
            nr["servings"] = got["servings"]
        else:
            nr["servings"] = to_int(r["servings"])
        if not 1 <= nr["servings"] <= 100:
            raise _Refuse("number", "servings is 1 to 100")
        c = r["contains"]
        if (not isinstance(c, list) or not all(isinstance(x, str) and x in ALLERGEN_WORDS for x in c)
                or len(set(c)) != len(c)):
            raise _Refuse("contains", f"contains lists allergen ids once each: {', '.join(sorted(ALLERGEN_WORDS))}")
        nr["contains"] = list(c)
        ings = []
        for ing in _objects(r["ingredients"], "ingredients", 40):
            _keys(ing, INGREDIENT_KEYS, INGREDIENT_OPTIONAL, "ingredient")
            ni = {"item": _text_of(ing["item"], "an ingredient", 1, 80)}
            if "qty" in ing:
                ni["qty"] = to_int(ing["qty"])
                if not 0 <= ni["qty"] <= 100000:
                    raise _Refuse("number", "qty is 0 to 100000")
            if "unit" in ing:
                ni["unit"] = _text_of(ing["unit"], "a unit", 0, 20)
            if "aisle" in ing:
                ni["aisle"] = _text_of(ing["aisle"], "an aisle", 0, 40)
            ings.append({k: ni[k] for k in ing})
        nr["ingredients"] = ings
        nr["steps"] = _text_items(r["steps"], "steps", 30, 500)
        if not nr["steps"]:
            raise _Refuse("length", "a recipe has at least one step")
        if "cuisine" in r:
            nr["cuisine"] = _text_of(r["cuisine"], "cuisine", 1, 60)
        if "tags" in r:
            nr["tags"] = _text_items(r["tags"], "tags", 10, 30)
        if "minutes" in r:
            nr["minutes"] = to_int(r["minutes"])
            if not 1 <= nr["minutes"] <= 600:
                raise _Refuse("number", "minutes is 1 to 600")
        gaps = recipe_allergen_gaps(nr)
        if gaps:
            raise _Refuse("contains", f"recipe {nr['id']}: its words name {', '.join(gaps)}; add to contains")
        if "keeps" in r:
            from .domain_parse import parse
            got = parse("keeps", _text_of(r["keeps"], "keeps", 1, 40))
            if "flag" in got:
                raise _Refuse("parse", f"could not read {r['keeps']!r} ({got['flag']})")
            nr["steps"].append(got["step"])
            if len(nr["steps"]) > 30:
                raise _Refuse("length", "at most 30 steps, the keeps step included")
        out.append({k: nr[k] for k in RECIPE_KEYS + RECIPE_OPTIONAL if k in nr})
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
    """markdown_file: knowledge materials [{id, title, text, redistributable}] -> manifest `knowledge` entries pointing
    at knowledge/<id>.md and the files' text. `redistributable` is the creator's own explicit yes or no (may the
    text be shared whole, SPK-02 knowledge); there is no default. Plain text or Markdown only (PDF waits for W5-01)."""
    items = _objects(value, "materials", field.get("limits", {}).get("max_items", 20))
    out = []
    for k in items:
        _keys(k, ("id", "title", "text", "redistributable"), (), "material")
        if not isinstance(k["redistributable"], bool):
            raise _Refuse("type", "redistributable is the creator's yes (true) or no (false)")
        hi = field.get("limits", {}).get("max_length", 20000)
        out.append({"id": _slug_id(k["id"], "material"), "title": _text_of(k["title"], "a material title", 1, 80),
                    "text": _text_of(k["text"], "a material", 1, hi, multiline=True),
                    "redistributable": k["redistributable"]})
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
                    or not isinstance(k["redistributable"], bool) or k.get("file") != f"knowledge/{k.get('id')}.md"
                    or k["file"] not in doc.files):
                return _MISSING
            out.append({"id": k["id"], "title": k["title"], "text": doc.files[k["file"]],
                        "redistributable": k["redistributable"]})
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
            entries.append({"id": k["id"], "title": k["title"], "file": rel, "redistributable": k["redistributable"]})
            doc.files[rel] = k["text"]
        doc.set(path, tokens, entries)
    else:
        doc.set(path, tokens, value)


# ---------------------------------------------------------------- apply / extract

# Field targets in agent.json that no template may write (template_lint TPL-01.target) and that `_rest` may not change
# from the template's base (TPL-02.rest): the floor, the inputs that decide it, and the fixed disclosure texts.
FORBIDDEN = ["/format", "/profile", "/safety", "/audience", "/license/code", "/tests", "/requested_capabilities",
             "/disclosure/reminder_minutes", "/disclosure/ai_label", "/disclosure/not_professional_advice", "/memory",
             "/creator_contact", "/persona/relationship", "/actions"]
# A package file path: relative, lower-case ASCII, 1..4 segments, no "." or ".." segment, no "\\" (template files
# and every path a made package holds or its manifest names).
FILE_PATH = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}(/[a-z0-9][a-z0-9_.-]{0,63}){0,3}")
RESERVED_ID = "ai.fidune."
MAX_ANSWERS_BYTES = 262144
# Required text fields that must say something: at least one letter or digit, not one character repeated.
MEANINGFUL = ("/name", "/summary", "/creator/name", "/persona/display_name")


def manifest_paths(manifest: dict) -> list[tuple[str, Any]]:
    """Every (where, path) the manifest names a file by: instructions_file, tests, content.*, programs[].file,
    knowledge[].file, updates[].file."""
    out: list[tuple[str, Any]] = []
    for k in ("instructions_file", "tests"):
        if k in manifest:
            out.append((k, manifest[k]))
    content = manifest.get("content")
    if isinstance(content, dict):
        out += [(f"content.{k}", v) for k, v in content.items()]
    for k in ("programs", "knowledge", "updates"):
        items = manifest.get(k)
        if isinstance(items, list):
            out += [(f"{k}[{i}].file", x["file"]) for i, x in enumerate(items) if isinstance(x, dict) and "file" in x]
    return out


def path_problems(pkg: dict) -> list[str]:
    """TPL-02.path: a file key or a manifest-named path that is not a package file path (FILE_PATH)."""
    bad = [f"files key {p!r}" for p in pkg["files"] if not (isinstance(p, str) and FILE_PATH.fullmatch(p)
                                                            and p != MANIFEST)]
    bad += [f"{where} {p!r}" for where, p in manifest_paths(pkg["manifest"])
            if not (isinstance(p, str) and FILE_PATH.fullmatch(p) and p != MANIFEST)]
    return [f"[TPL-02.path] {b}: not a package file path (relative, [a-z0-9_.-], 1 to 4 segments)" for b in bad]


def _meaningful(text: str) -> bool:
    return any(unicodedata.category(c)[0] in "LN" for c in text) and len(set(text)) > 1


def _strings(value: Any, path: str = ""):
    """(json path, string, is_key) for every string in a JSON value, keys included, in document order."""
    if isinstance(value, str):
        yield path, value, False
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{path}/{i}")
    elif isinstance(value, dict):
        for k, v in value.items():
            yield path, k, True
            yield from _strings(v, f"{path}/{k}")


def _rest_problems(template: dict, rest: dict) -> list[str]:
    """TPL-02.rest: `_rest` is a server-held draft (spec/templates.md), checked anyway as if a client sent it: every
    string passes the text rule (multiline; keys single-line), JSON files parse without duplicate keys."""
    out: list[str] = []

    def text_ok(where: str, s: str, key: bool) -> None:
        if text_refusal(s, multiline=not key) is not None or unicodedata.normalize("NFC", s) != s:
            out.append(f"[TPL-02.rest] _rest {where}: breaks the text rule")

    bad = numbers_problem(rest["manifest"])
    if bad:
        out.append(f"[TPL-02.rest] _rest manifest: number {bad} is not a whole number within 2^53-1")
    for where, s, key in _strings(rest["manifest"]):
        text_ok(f"manifest{where}", s, key)
    for path, text in rest["files"].items():
        if path.endswith(".json"):
            try:
                doc = parse_answers(text)
            except AnswerError as e:
                out.append(f"[TPL-02.rest] _rest files {path}: {e.errors[0]}")
                continue
            bad = numbers_problem(doc)
            if bad:
                out.append(f"[TPL-02.rest] _rest files {path}: number {bad} is not a whole number within 2^53-1")
            for where, s, key in _strings(doc):
                text_ok(f"files {path}{where}", s, key)
        else:
            text_ok(f"files {path}", text, False)
    return out


def money_open(gates: dict | None) -> bool:
    """Alpha (Dat 2026-12-23): the money gate of `gates` (the `gates` object of a fidune.review-gates.v1 doc) is open
    only when it is exactly true. None = this repo's spec/review-gates.json, where money is closed: every template rule
    and vector is then as before."""
    return isinstance(gates, dict) and gates.get("money") is True


def package_problems(template: dict, pkg: dict, gates: dict | None = None) -> list[str]:
    """What apply refuses in a built package whatever its source (fields or `_rest`): TPL-02.path, TPL-02.reserved
    (ids under ai.fidune. belong to Fidune; the plane reserves them too), TPL-02.rest (a FORBIDDEN pointer differs
    from the base, or the money category/safety profile while the money gate is closed: `gates`, money_open),
    TPL-02.blank."""
    errors = path_problems(pkg)
    m = pkg["manifest"]
    if isinstance(m.get("id"), str) and m["id"].startswith(RESERVED_ID):
        errors.append(f"[TPL-02.reserved] id {m['id']}: ids under {RESERVED_ID} are reserved for Fidune")
    base = template["base"]
    for p in FORBIDDEN:
        tokens = parse_pointer(p)
        if dump_json(_wrap(ptr_get(m, tokens))) != dump_json(_wrap(ptr_get(base, tokens))):
            errors.append(f"[TPL-02.rest] {p}: differs from the template's base; a template never changes it")
    if not money_open(gates) and (m.get("category") == "money"
                                  or (isinstance(m.get("safety"), dict) and m["safety"].get("profile") == "money")):
        errors.append("[TPL-02.rest] category: money is closed (spec/review-gates.json)")
    for p in MEANINGFUL:
        v = ptr_get(m, parse_pointer(p))
        if isinstance(v, str) and not _meaningful(v):
            errors.append(f"[TPL-02.blank] {p}: needs at least one letter or digit, not one character repeated")
    return errors


def _wrap(v: Any) -> Any:
    return {"missing": True} if v is _MISSING else {"value": v}


def parse_answers(text: str) -> Any:
    """Answers (or a draft's JSON file) as JSON text: refuses duplicate object keys at any depth, NaN/Infinity, and
    text over MAX_ANSWERS_BYTES of UTF-8 (TPL-02.json). Numbers: integral floats (12.0) read as integers later;
    other floats are refused by the kinds that take numbers."""
    if not isinstance(text, str):
        raise AnswerError(["[TPL-02.json] answers: expected JSON text"])
    if len(text.encode("utf-8", "surrogatepass")) > MAX_ANSWERS_BYTES:
        raise AnswerError([f"[TPL-02.json] answers: over {MAX_ANSWERS_BYTES} bytes"])
    dups: list[str] = []

    def pairs(items: list) -> dict:
        d: dict = {}
        for k, v in items:
            if k in d:
                dups.append(k)
            d[k] = v
        return d

    def bad_constant(name: str) -> Any:
        raise ValueError(f"{name} is not JSON")

    try:
        doc = json.loads(text, object_pairs_hook=pairs, parse_constant=bad_constant)
    except (ValueError, RecursionError) as e:
        raise AnswerError([f"[TPL-02.json] answers: not JSON ({e.__class__.__name__})"]) from None
    if dups:
        raise AnswerError([f"[TPL-02.json] answers: the key {dups[0]!r} appears twice in one object"])
    return doc


def apply_json(template: dict, text: str, gates: dict | None = None) -> dict:
    """apply() over answers given as JSON text (the portal's request body): parse_answers first."""
    return apply(template, parse_answers(text), gates)


def apply(template: dict, answers: dict, gates: dict | None = None) -> dict:
    """Answers -> package. Starts from `answers._rest` when given (a server-held draft: spec/templates.md), else from
    the template's base with every field target removed (a field's value in `base` is the editor's starting value,
    never output by itself); then writes each answered field; then package_problems. Raises AnswerError with every
    refusal."""
    if not isinstance(answers, dict):
        raise AnswerError(["[TPL-02.type] answers: expected an object"])
    try:
        size = len(dump_json(answers).encode("utf-8", "surrogatepass"))
    except (TypeError, ValueError):
        raise AnswerError(["[TPL-02.json] answers: not a JSON value (NaN, Infinity or a non-JSON type)"]) from None
    if size > MAX_ANSWERS_BYTES:
        raise AnswerError([f"[TPL-02.json] answers: over {MAX_ANSWERS_BYTES} bytes as canonical JSON"])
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
        bad = path_problems(rest)
        if bad:
            raise AnswerError(errors + bad)
        bad = _rest_problems(template, rest)
        if bad:
            raise AnswerError(errors + bad)
        doc = _Doc({"manifest": ints(rest["manifest"]), "files": rest["files"]})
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
            if path != MANIFEST and not FILE_PATH.fullmatch(path):
                raise _Refuse("target", f"target file {path!r} is not a package file path")
            _write(f, value, doc, path, parse_pointer(f["target"]["pointer"]))
        except _Refuse as e:
            errors.append(f"[TPL-02.{e.code}] {f['id']}: {e.text}")
    if errors:
        raise AnswerError(errors)
    pkg = doc.package()
    errors = package_problems(template, pkg, gates)
    if errors:
        raise AnswerError(errors)
    return pkg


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
