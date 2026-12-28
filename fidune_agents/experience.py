"""Check a Fidune Space package: `fidune.experience.v1`, kinds `experience` and `space` (spec/FORMAT.md, BRD-STU §6.15).

    build_experience(manifest, pii=False, today=None) -> Experience   (raises package.PackageError)

Same entry points and output style as agent packages (`package.load`, `bundle.load_bundle` dispatch on
`manifest.format`); every refusal starts with its rule ID. Order: nesting depth and Unicode text -> schema -> kind and
template needs -> expressions (shape, pointers, cycle, numbers) -> scopes and services -> ranking -> media and links ->
Today -> text rules. Nothing is fetched and no model is involved. Every walker here is iterative or bounded: a manifest
nested deeper than MAX_JSON_DEPTH is refused before anything recursive reads it (`parse_json` does the same on text,
before `json.loads`).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import expr, media, rules
from .schema import validate as schema_validate

FORMAT = "fidune.experience.v1"
SPEC = Path(__file__).resolve().parent / "fidune-experience-v1.schema.json"
MANIFESTS = {"experience.json": "experience", "space.json": "space"}

EXPERIENCE_FIELDS = ("template", "ui", "data", "formulas", "rules", "steps", "content", "dataset", "services",
                     "ranked", "scoring", "today", "hosted", "ai")
# SPC-36 (AI services stage 1, alpha, off by default): the frame's Fidune.ai.text, only in a hosted game or tool.
AI_TEMPLATES = ("browser_game", "browser_tool")
SPACE_FIELDS = ("cover", "experiences", "pinned", "agents", "house")
# W4 (SP-2, spec/hosted.md): templates whose view is an uploaded fidune.hosted.v1 bundle. The bundle draws itself, so
# such an entry has no ui, steps, rules, today or dataset; data, formulas, scoring and content stay (the server replays
# a ranked game's moves with the scoring formula, D-27).
HOSTED_TEMPLATES = ("browser_game", "browser_tool", "house")
HOSTED_REFUSES = ("ui", "steps", "rules", "today", "dataset")
HOSTED_PROFILES = {"browser_game": ("local", "ranked", "friend_challenge"), "browser_tool": ("local",),
                   "house": ("local",)}
# `/shared/<name>` -> the service that provides it (FORMAT.md "Model pointers", frozen).
SHARED_SERVICE = {"best": "attempts", "rank": "rankings", "board": "rankings", "checkins": "checkin", "votes": "vote"}
# Components that need a service (SPC-10).
COMPONENT_SERVICE = {"check_in": "checkin", "leaderboard": "rankings"}
# Catalogue revision 3: the bind slots of every component an experience can show (FORMAT.md "Slots").
SLOTS = {"button": {"label"}, "choice_chips": {"prompt", "options"}, "form": {"title", "intro", "value_label"},
         "stat_tile": {"label", "value", "of"}, "progress": {"label", "value"}, "check_in": {"prompt", "label"},
         "leaderboard": {"rows", "you", "joined"}, "chart": {"title", "style", "points", "as_of"}}
# Input controls: the data field types each single-field control writes (`field`); a form writes any input (`fields`).
CONTROL_TYPES = {"choice_chips": "string", "button": "bool", "check_in": "bool"}
# Containers nest at most this deep (the manifest object is level 1); a valid expression needs at most 32 levels.
MAX_JSON_DEPTH = 64
CHART_STYLES = ("bar", "line")
MAX_SCORE = 1_000_000_000
MAX_POINTS = 60
MAX_LABEL = 16
# SPC-06 (W2-09): the six templates after the first five. The first five keep their needs under SPC-04.kind; these
# six report SPC-06.<template>. The five marked "not scored" never rank, score or count attempts.
W2_TEMPLATES = ("routine", "planner", "lesson", "poll", "media_collection", "workbook")
NOT_SCORED = ("routine", "planner", "poll", "media_collection", "workbook")
# Services a template refuses on top of the not-scored rule ("vote" outside a poll is SPC-10.services).
TEMPLATE_REFUSES = {"poll": ("checkin", "progress", "booking"), "planner": ("checkin",),
                    "media_collection": ("checkin",), "workbook": ("checkin",)}
POLL_OPTIONS = (2, 6)       # the vote op's choice is the option's index, 0..5
POLL_MIN_VOTES = 10         # D-12: counts are shown (and handed to /shared/votes) only from 10 votes
POLL_STEP = 5               # /shared/votes is a snapshot taken when the total reaches 10, 15, 20, ... (review 2026-12-20)
POLL_LABEL = 80             # an option's label (or string option) at most this long
# SPC-12: ranked packages are recreational; no money talk.
MONEY = re.compile(r"(?i)\b(cash|prizes?|payouts?|win(ning)? money)\b")

# Schema errors that belong to a more specific rule (checked on the schema error's path).
SCHEMA_RULES = [
    (re.compile(r"\$\.audience\.min_age:"), "SAG-04.min_age"),
    (re.compile(r"\$\.ui(\.catalog:|: missing required field 'catalog')"), "SNX-01.catalog"),
    (re.compile(r"\$\.ui(\.fallback:|: missing required field 'fallback')"), "SNX-04.fallback"),
    (re.compile(r"\$\.media\[\d+\]\.rights[.:]"), "SNX-05.rights"),
    (re.compile(r"\$\.media[\[.:]"), "SPC-13.media"),
    (re.compile(r"\$\.links[\[.:]"), "SPC-14.links"),
    (re.compile(r"\$\.data\[\d+\]\.scope:"), "SPC-07.scope"),
    (re.compile(r"\$\.rules\[\d+\]\.do\[\d+\]\.set:"), "SPC-07.scope"),
    (re.compile(r"\$\.scoring\.label:"), "SPC-12.ranked"),
    (re.compile(r"\$\.services\[\d+\]:"), "SPC-10.services"),
    (re.compile(r"\$\.ai[\[.:]"), "SPC-36.ai"),
    (re.compile(r"\$\.dataset[\[.:]"), "SPC-04.dataset"),
    (re.compile(r"\$\.(experiences|pinned|agents)[\[.:]"), "SPC-01.space"),
    (re.compile(r"\$\.house:"), "SPC-24.house"),
]


@dataclass
class Experience:
    manifest: dict
    root: Path
    digest: str                                  # first 16 hex of the sha256 of the canonical bundle bytes
    files: dict = field(default_factory=dict)    # always {}: everything is inline

    @property
    def id(self) -> str:
        return self.manifest["id"]

    @property
    def version(self) -> str:
        return self.manifest["version"]

    @property
    def kind(self) -> str:
        return self.manifest["kind"]

    @property
    def template(self) -> str | None:
        return self.manifest.get("template")

    @property
    def services(self) -> list[str]:
        return list(self.manifest.get("services", []))

    @property
    def ranked(self) -> bool:
        return bool(self.manifest.get("ranked", False))


def is_experience(manifest: Any) -> bool:
    return isinstance(manifest, dict) and manifest.get("format") == FORMAT


def _load_schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _schema_error(e: str) -> str:
    for pattern, rule in SCHEMA_RULES:
        if pattern.match(e):
            return f"[{rule}] {e}"
    return f"[SPK-02.schema] {e}"


def _isnum(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_date(v: Any) -> bool:
    try:
        expr._date(v)
        return True
    except expr._Fail:
        return False


def _segments(pointer: str) -> list[str]:
    return [s.replace("~1", "/").replace("~0", "~") for s in pointer[1:].split("/")]


_MISSING = object()


def _resolve(doc: Any, segs: list[str]) -> Any:
    cur = doc
    for seg in segs:
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and re.fullmatch(r"0|[1-9][0-9]*", seg) and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return _MISSING
    return cur


# ---------------------------------------------------------------- values (shared with play.py)


def _item_ok(v: Any) -> bool:
    """A list item: a scalar, or a flat object of at most 8 scalars (a tracker entry {x, value})."""
    def scalar(x: Any) -> bool:
        if x is None or isinstance(x, bool):
            return True
        if _isnum(x):
            return expr.in_range(x)
        return isinstance(x, str) and len(x) <= expr.MAX_STRING and expr.text_ok(x)
    if isinstance(v, dict):
        return len(v) <= 8 and all(isinstance(k, str) and len(k) <= 32 and scalar(x) for k, x in v.items())
    return scalar(v)


def value_problem(field_def: dict, v: Any) -> str | None:
    """Why `v` cannot be the value of a data field: "type" or "range"; None when it can. Used for defaults
    (validator) and moves (play). `min`/`max` bound a number, or a list's item count."""
    t = field_def["type"]
    lo, hi = field_def.get("min"), field_def.get("max")
    if t == "number":
        if not _isnum(v):
            return "type"
        if not expr.in_range(v):
            return "range"
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            return "range"
        return None
    if t == "string":
        return None if isinstance(v, str) and len(v) <= expr.MAX_STRING and expr.text_ok(v) else "type"
    if t == "bool":
        return None if isinstance(v, bool) else "type"
    if t == "date":
        return None if _is_date(v) else "type"
    if t == "list":
        if not isinstance(v, list):
            return "type"
        if not all(_item_ok(x) for x in v):
            return "type"
        if len(v) > expr.MAX_LIST or (lo is not None and len(v) < lo) or (hi is not None and len(v) > hi):
            return "range"
        return None
    return "type"


def restore_progress(manifest: dict, saved: Any) -> dict:
    """Saved progress (the `progress` service, D-11) back into `personal` values for play/the runtime: the decrypted
    blob is a `personal` object saved from some version of this experience; keep a key only when it names a personal
    field of *this* version and its value is null or fits the field now. Anything else is dropped, never an error, so
    a restore after an update never refuses the attempt (`env`)."""
    if not isinstance(saved, dict):
        return {}
    fields = {d["id"]: d for d in manifest.get("data", []) if d["scope"] == "personal"}
    return {k: v for k, v in saved.items()
            if k in fields and (v is None or (value_problem(fields[k], v) is None
                                               and not template_item_problems(manifest, fields[k], v)))}


def _planner_item_ok(it: Any) -> bool:
    return isinstance(it, dict) and set(it) == {"date", "text"} and _is_date(it["date"]) \
        and isinstance(it["text"], str) and bool(it["text"].strip()) and len(it["text"]) <= expr.MAX_STRING \
        and expr.text_ok(it["text"])


def template_item_problems(manifest: dict, field_def: dict, value: Any) -> list[int]:
    """Indexes of the items of a list value that break the template's item shape (W2-09): a planner's personal list
    input holds {date: YYYY-MM-DD, text (1..280, not blank)}; a routine's personal lists hold real dates YYYY-MM-DD
    (the days done). Other fields and templates: []. Used for defaults (SPC-06.<template>) and restore_progress."""
    if field_def["type"] != "list" or field_def["scope"] != "personal" or not isinstance(value, list):
        return []
    template = manifest.get("template")
    if template == "planner" and field_def.get("input"):
        return [i for i, it in enumerate(value) if not _planner_item_ok(it)]
    if template == "routine":
        return [i for i, it in enumerate(value) if not _is_date(it)]
    return []


def formula_order(manifest: dict) -> list[str]:
    """Formula ids in dependency order (declared order among ready formulas). Raises ValueError on a cycle."""
    formulas = {f["id"]: f["expr"] for f in manifest.get("formulas", [])}
    deps = {fid: [s[1] for s in (_segments(p) for p in expr.walk(e)) if s[0] == "formulas" and len(s) > 1
                  and s[1] in formulas] for fid, e in formulas.items()}
    order: list[str] = []
    done: set[str] = set()
    while len(order) < len(formulas):
        ready = [f for f in formulas if f not in done and all(d in done for d in deps[f])]
        if not ready:
            raise ValueError(sorted(set(formulas) - done))
        order.append(ready[0])
        done.add(ready[0])
    return order


# ---------------------------------------------------------------- static types


def _types(e: Any, data: dict) -> set[str]:
    """The result types an expression can have, as far as known statically ("any" = unknown)."""
    if e is None:
        return {"null"}
    if isinstance(e, bool):
        return {"bool"}
    if _isnum(e):
        return {"number"}
    if isinstance(e, str):
        return {"date"} if _is_date(e) else {"string"}
    if isinstance(e, list):
        return {"list"}
    if not isinstance(e, dict) or len(e) != 1:
        return {"any"}
    (op, args), = e.items()
    if op in ("==", "!=", "<", "<=", ">", ">=", "and", "or", "not", "in"):
        return {"bool"}
    if op in ("+", "-", "*", "/", "%", "min", "max", "abs", "floor", "ceil", "round", "count", "sum",
              "days_between", "weekday"):
        return {"number", "null"}  # null when evaluation fails
    if op == "add_days":
        return {"date", "null"}
    if op == "concat":
        return {"string", "null"}
    if op == "if":
        out: set[str] = set()
        for i in list(range(1, len(args) - 1, 2)) + [len(args) - 1]:
            out |= _types(args[i], data)
        return out
    if op == "var":
        p = args[0] if args and isinstance(args[0], str) else ""
        segs = _segments(p) if p.startswith("/") else []
        out = {"any"}
        if len(segs) == 2 and segs[0] == "data" and segs[1] in data:
            out = {data[segs[1]]["type"], "null"}
        elif p == "/joined":
            out = {"bool", "null"}
        elif p == "/today":
            out = {"date", "null"}
        elif p == "/step":
            out = {"string", "null"}
        if len(args) == 2:
            out |= _types(args[1], data)
        return out
    return {"any"}


def _integral(e: Any, known: dict[str, bool]) -> bool:
    """True when a valid expression can only give a whole number (or fail): the SPC-12 score wrapper check.
    `known` = the answer for each formula already worked out (formulas are visited in dependency order, so a
    `/formulas/<id>` reference is a lookup, never a recursion into another formula)."""
    if _isnum(e):
        return isinstance(e, int) or float(e).is_integer()
    if not isinstance(e, dict) or len(e) != 1:
        return False
    (op, args), = e.items()
    if not isinstance(args, list):
        return False
    if op == "round":
        return len(args) == 1 or (_isnum(args[1]) and args[1] == 0)
    if op in ("floor", "ceil", "count", "weekday", "days_between"):
        return True
    if op in ("+", "-", "*", "min", "max", "abs"):
        return all(_integral(a, known) for a in args)
    if op == "if":
        return all(_integral(args[i], known) for i in list(range(1, len(args) - 1, 2)) + [len(args) - 1])
    if op == "var" and len(args) == 1 and isinstance(args[0], str) and args[0].startswith("/formulas/"):
        segs = _segments(args[0])
        return len(segs) == 2 and known.get(segs[1], False)
    return False


def _literals(e: Any) -> list[str]:
    """String literals of an expression (not the pointers of `var`), in order. Iterative."""
    out: list[str] = []
    stack = [e]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, list):
            stack.extend(reversed(x))
        elif isinstance(x, dict) and len(x) == 1:
            (op, args), = x.items()
            if isinstance(args, list):
                stack.extend(reversed(args[1:] if op == "var" else args))
    return out


# ---------------------------------------------------------------- checks


def expressions(m: dict) -> list[tuple[str, Any]]:
    """Every expression of a package with its path: formulas, rule conditions and set values, bindings, Today."""
    out = []
    for i, f in enumerate(m.get("formulas", [])):
        out.append((f"formulas[{i}].expr", f["expr"]))
    for i, r in enumerate(m.get("rules", [])):
        if "when" in r:
            out.append((f"rules[{i}].when", r["when"]))
        for j, a in enumerate(r["do"]):
            if "value" in a:
                out.append((f"rules[{i}].do[{j}].value", a["value"]))
    for i, s in enumerate(m.get("steps", [])):
        for j, item in enumerate(s["show"]):
            for k, b in enumerate(item["bind"]):
                out.append((f"steps[{i}].show[{j}].bind[{k}].value", b["value"]))
    for key in ("available", "progress", "next_step", "deadline"):
        if key in m.get("today", {}):
            out.append((f"today.{key}", m["today"][key]))
    return out


def creator_texts(m: dict) -> list[tuple[str, str]]:
    """Creator-written copy: listing, labels, titles, content, string literals in expressions, media/link titles."""
    out: list[tuple[str, str]] = []

    def add(path: str, v: Any) -> None:
        if isinstance(v, str):
            out.append((path, v))
    add("manifest.name", m.get("name"))
    add("manifest.summary", m.get("summary"))
    for i, d in enumerate(m.get("data", [])):
        add(f"manifest.data[{i}].label", d.get("label"))
    for i, s in enumerate(m.get("steps", [])):
        add(f"manifest.steps[{i}].title", s.get("title"))
    for path, e in expressions(m):
        for lit in _literals(e):
            add(f"manifest.{path}", lit)
    for path, key, v in rules._walk(m.get("content", {}), "manifest.content"):
        if key is None:
            add(path, v)
    ds = m.get("dataset")
    if ds:
        add("manifest.dataset.source_title", ds.get("source_title"))
    for i, x in enumerate(m.get("media", [])):
        add(f"manifest.media[{i}].title", x.get("title"))
    for i, x in enumerate(m.get("links", [])):
        add(f"manifest.links[{i}].title", x.get("title"))
    return out


# ---------------------------------------------------------------- JSON text, nesting depth, Unicode

# Where an expression sits in a manifest: a too-deep value there is SPC-05.expr, anywhere else SPK-02.schema.
_EXPR_SLOTS = [("formulas", int, "expr"), ("rules", int, "when"), ("rules", int, "do", int, "value"),
               ("steps", int, "show", int, "bind", int, "value"), ("today", str)]


def _expr_slot(path: list) -> str | None:
    """The package path of the expression `path` (keys and indexes from the manifest) lies in, or None."""
    for slot in _EXPR_SLOTS:
        if len(path) >= len(slot) and all(
                (isinstance(p, t) and not isinstance(p, bool)) if isinstance(t, type) else p == t
                for p, t in zip(path, slot)):
            head = path[:len(slot)]
            return "".join(f"[{p}]" if isinstance(p, int) else (f".{p}" if i else p) for i, p in enumerate(head))
    return None


def _deep_error(path: list) -> str:
    where = _expr_slot(path)
    if where:
        return f"[SPC-05.expr] {where}: deeper than {expr.MAX_DEPTH} levels"
    shown = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in path[:8])
    return f"[SPK-02.schema] ${shown}: JSON nested deeper than {MAX_JSON_DEPTH} levels"


def depth_problems(m: Any, limit: int = MAX_JSON_DEPTH) -> list[str]:
    """Iterative: every place where containers nest deeper than `limit` (the manifest is level 1), one error per
    expression or one SPK-02.schema error for anything else. Nothing below the limit is visited twice."""
    out: list[str] = []
    stack: list[tuple[Any, int, list]] = [(m, 1, [])]
    while stack:
        v, depth, path = stack.pop()
        if not isinstance(v, (dict, list)):
            continue
        if depth > limit:
            line = _deep_error(path)
            if line not in out:
                out.append(line)
            continue
        items = v.items() if isinstance(v, dict) else enumerate(v)
        stack.extend((x, depth + 1, path + [k]) for k, x in reversed(list(items)))
    return out


def _too_deep(text: str, limit: int) -> list | None:
    """Scan JSON text without parsing it: the key/index path of the first container nested deeper than `limit`
    (the outermost container is level 1), or None. Lets a loader refuse before `json.loads` recurses."""
    frames: list[list] = []  # [kind, key or index, expecting a key]
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if frames and frames[-1][0] == "{" and frames[-1][2]:
                try:
                    frames[-1][1] = json.loads(text[i:j + 1])
                except ValueError:
                    frames[-1][1] = text[i + 1:j]
                frames[-1][2] = False
            i = j + 1
            continue
        if ch in "{[":
            if len(frames) >= limit:
                return [f[1] for f in frames]
            frames.append([ch, None, True] if ch == "{" else [ch, 0, False])
        elif ch in "}]":
            if frames:
                frames.pop()
        elif ch == "," and frames:
            if frames[-1][0] == "[":
                frames[-1][1] += 1
            else:
                frames[-1][2] = True
        i += 1
    return None


def parse_json(text: str, in_bundle: bool = False) -> tuple[Any, list[str]]:
    """Parse a package's JSON text: (document, duplicate object keys). Refuses (PackageError) nesting deeper than
    MAX_JSON_DEPTH under the manifest before parsing. Duplicate keys are returned, not resolved silently: an
    experience refuses them (SPK-02.schema); agent packages keep their old behaviour (last key wins)."""
    from .package import PackageError
    path = _too_deep(text, MAX_JSON_DEPTH + (1 if in_bundle else 0))
    if path is not None:
        if in_bundle and path[:1] == ["manifest"]:
            path = path[1:]
        raise PackageError([_deep_error(path)])
    dups: list[str] = []

    def pairs(items: list) -> dict:
        d: dict = {}
        for k, v in items:
            if k in d and k not in dups:
                dups.append(k)
            d[k] = v
        return d
    return json.loads(text, object_pairs_hook=pairs), dups


def duplicate_key_errors(dups: list[str]) -> list[str]:
    return [f"[SPK-02.schema] the key {k!r} appears twice in one JSON object (parsers must refuse duplicates)"
            for k in dups]


def text_problems(m: Any) -> list[str]:
    """SPK-02.schema: every string (keys too) is Unicode text: no lone surrogate. Iterative."""
    out: list[str] = []
    stack: list[tuple[Any, str]] = [(m, "$")]
    while stack:
        v, path = stack.pop()
        if isinstance(v, str):
            if not expr.text_ok(v):
                out.append(f"[SPK-02.schema] {path}: a lone surrogate is not Unicode text")
        elif isinstance(v, dict):
            for k, x in v.items():
                if isinstance(k, str) and not expr.text_ok(k):
                    out.append(f"[SPK-02.schema] {path}: a key holds a lone surrogate (not Unicode text)")
                stack.append((x, f"{path}.{k}"))
        elif isinstance(v, list):
            stack.extend((x, f"{path}[{i}]") for i, x in enumerate(v))
    return out


def _kind_checks(m: dict, errors: list[str]) -> None:
    """SPC-04.kind: kind-specific fields, template needs, ids, targets, components and data fields."""
    def err(msg: str) -> None:
        errors.append(f"[SPC-04.kind] {msg}")
    kind = m["kind"]
    if kind == "experience":
        hosted = m.get("template") in HOSTED_TEMPLATES
        for f in ("template",) if hosted else ("template", "ui", "steps"):
            if f not in m:
                err(f"an experience needs '{f}'")
        if hosted:
            if "hosted" not in m:
                err(f"a {m['template']} needs 'hosted' (the release digest, profile and level of its bundle)")
            for f in HOSTED_REFUSES:
                if f in m:
                    err(f"a {m['template']} draws itself from its bundle; it has no '{f}'")
        elif "hosted" in m:
            err("'hosted' is for the browser_game, browser_tool and house templates")
        for f in SPACE_FIELDS:
            if f in m:
                err(f"'{f}' is a Space field; an experience cannot have it")
    else:
        for f in ("cover", "experiences"):
            if f not in m:
                err(f"a Space needs '{f}'")
        for f in EXPERIENCE_FIELDS:
            if f in m:
                err(f"'{f}' is an experience field; a Space cannot have it")
        return

    def unique(ids: list[str], what: str) -> None:
        seen: set[str] = set()
        for i in ids:
            if i in seen:
                err(f"{what} id '{i}' is used twice")
            seen.add(i)
    data = m.get("data", [])
    steps = m.get("steps", [])
    unique([d["id"] for d in data], "data")
    unique([f["id"] for f in m.get("formulas", [])], "formula")
    unique([s["id"] for s in steps], "step")
    shows = [item for s in steps for item in s["show"]]
    unique([item["id"] for item in shows if "id" in item], "show item")
    step_ids = {s["id"] for s in steps}
    hidden = {item["id"] for item in shows if "id" in item and item.get("hidden")}
    comps = m.get("ui", {}).get("components", {})
    for i, s in enumerate(steps):
        for j, item in enumerate(s["show"]):
            where = f"steps[{i}].show[{j}]"
            if item["c"] not in comps:
                err(f"{where}: component '{item['c']}' is not declared in ui.components")
            if item.get("hidden") and "id" not in item:
                err(f"{where}: a hidden item needs an id (the target of a reveal)")
            slots = [b["slot"] for b in item["bind"]]
            if len(slots) != len(set(slots)):
                err(f"{where}: a slot is bound twice")
            allowed = SLOTS.get(item["c"])
            if allowed is not None:
                for b in item["bind"]:
                    if b["slot"] not in allowed:
                        err(f"{where}: '{item['c']}' has no slot '{b['slot']}' (slots: {', '.join(sorted(allowed))})")
                    if item["c"] == "chart" and b["slot"] == "style" and isinstance(b["value"], str) \
                            and b["value"] not in CHART_STYLES:
                        err(f"{where}: chart style must be 'bar' or 'line'")
    for i, r in enumerate(m.get("rules", [])):
        for j, a in enumerate(r["do"]):
            if "goto" in a and a["goto"] not in step_ids:
                err(f"rules[{i}].do[{j}]: goto names unknown step '{a['goto']}'")
            if "reveal" in a and a["reveal"] not in hidden:
                err(f"rules[{i}].do[{j}]: reveal names '{a['reveal']}', which is not a hidden show item")
    for i, d in enumerate(data):
        where = f"data[{i}] '{d['id']}'"
        lo, hi = d.get("min"), d.get("max")
        if (lo is not None or hi is not None) and d["type"] not in ("number", "list"):
            err(f"{where}: min and max are only for number and list fields")
        if d["type"] == "list" and any(b is not None and (not 0 <= b <= expr.MAX_LIST or not float(b).is_integer())
                                       for b in (lo, hi)):
            err(f"{where}: a list's min and max are item counts 0..{expr.MAX_LIST}")
        if lo is not None and hi is not None and lo > hi:
            err(f"{where}: min is above max")
        if "default" in d and d["default"] is not None and value_problem(d, d["default"]):
            err(f"{where}: default is not a {d['type']} within its bounds")
    _control_checks(m, err)
    template = m.get("template")
    if template == "calculator" and not (any(d.get("input") for d in data) and m.get("formulas")):
        err("a calculator needs at least one input field and one formula")
    if template == "quiz" and not any(item["c"] == "choice_chips" for item in shows):
        err("a quiz needs at least one question step (a step showing choice_chips)")
    if template == "tracker" and not any(d["type"] == "list" and d["scope"] == "personal" for d in data):
        err("a tracker needs a personal list field")
    if template == "chart" and "dataset" not in m:
        err("a chart needs a dataset")
    if template == "daily_challenge" and "checkin" not in m.get("services", []):
        err("a daily challenge needs the 'checkin' service")


def _is_input_control(item: dict) -> bool:
    return item["c"] in CONTROL_TYPES or item["c"] == "form"


def _poll_options(m: dict, item: dict) -> Any:
    """The options a poll's choice_chips shows, when they are fixed: a `var` of a `/content` list (no default; a
    literal list is not an expression). Anything else (a formula, data, a missing slot) gives _MISSING."""
    for b in item["bind"]:
        if b["slot"] != "options":
            continue
        v = b["value"]
        if isinstance(v, dict) and list(v) == ["var"] and isinstance(v["var"], list) and len(v["var"]) == 1 \
                and isinstance(v["var"][0], str) and v["var"][0].startswith("/content/"):
            return _resolve(m.get("content", {}), _segments(v["var"][0])[1:])
    return _MISSING


def _option_id(o: Any) -> str | None:
    """An option's id (a string option is its own id), or None when the option is malformed: blank, a label over
    POLL_LABEL, other keys."""
    if isinstance(o, str):
        return o if o.strip() and len(o) <= POLL_LABEL else None
    if isinstance(o, dict) and set(o) == {"id", "label"} and all(isinstance(o[k], str) and o[k].strip() for k in o) \
            and len(o["label"]) <= POLL_LABEL:
        return o["id"]
    return None


def poll_options(m: dict) -> list | None:
    """The fixed options of a valid poll (the list the vote's `choice` indexes), else None. A hosted experience with
    the `vote` service keeps its options at `content.options` (the SDK's `vote {option}` indexes them)."""
    if m.get("template") in HOSTED_TEMPLATES:
        options = m.get("content", {}).get("options")
        return options if "vote" in m.get("services", []) and isinstance(options, list) else None
    if m.get("template") != "poll":
        return None
    for s in m.get("steps", []):
        for item in s["show"]:
            if item["c"] == "choice_chips":
                options = _poll_options(m, item)
                return options if isinstance(options, list) else None
    return None


def _template_checks(m: dict, errors: list[str]) -> None:
    """SPC-06.<template>: the needs of the six W2-09 templates (spec/FORMAT.md "Templates"), and step timers."""
    template = m.get("template")
    steps = m.get("steps", [])
    for i, s in enumerate(steps):
        if "timer" in s and template != "routine":
            errors.append(f"[SPC-06.routine] steps[{i}]: a step timer is only for the routine template")
    if template not in W2_TEMPLATES:
        return

    def err(msg: str) -> None:
        errors.append(f"[SPC-06.{template}] {msg}")
    data = m.get("data", [])
    services = m.get("services", [])
    if template in NOT_SCORED:
        if m.get("ranked") or "scoring" in m:
            err(f"a {template} is not scored: no ranked or scoring")
        for svc in ("attempts", "rankings"):
            if svc in services:
                err(f"a {template} is not scored: no '{svc}' service")
    for svc in TEMPLATE_REFUSES.get(template, ()):
        if svc in services:
            err(f"a {template} does not take the '{svc}' service")
    shows = [(f"steps[{i}].show[{j}]", item) for i, s in enumerate(steps) for j, item in enumerate(s["show"])]
    bindings = input_bindings(m)
    by_id = {d["id"]: d for d in data}
    if template == "routine":
        if len(steps) < 2:
            err("a routine needs at least two steps, in order")
        if not any(d["scope"] == "personal" and d["type"] in ("date", "list") for d in data):
            err("a routine needs a personal date or list field (what was done, kept on the device)")
        for d in data:
            for k in template_item_problems(m, d, d.get("default")):
                err(f"data '{d['id']}' default[{k}]: a routine's personal list holds dates YYYY-MM-DD")
    elif template == "planner":
        items = [d for d in data if d["type"] == "list" and d["scope"] == "personal" and d.get("input")]
        if len(items) != 1:
            err("a planner needs exactly one personal list input field (its dated items)")
        for d in data:
            if d["scope"] != "personal":
                err(f"data '{d['id']}': a planner keeps personal fields only")
        for d in items:
            for k in template_item_problems(m, d, d.get("default")):
                err(f"data '{d['id']}' default[{k}]: a planner item is {{date: YYYY-MM-DD, text: 1..280}}")
    elif template == "lesson":
        content_steps = [s for s in steps if not any(item["c"] in ("choice_chips", "form") for item in s["show"])]
        if len(content_steps) < 2:
            err("a lesson needs at least two content steps (steps without choice_chips or a form)")
    elif template == "poll":
        if "vote" not in services:
            err("a poll needs the 'vote' service")
        controls = [(w, item) for w, item in shows if _is_input_control(item)]
        if len(controls) != 1 or controls[0][1]["c"] != "choice_chips":
            err("a poll asks one question: exactly one input control, a choice_chips")
        else:
            where, item = controls[0]
            options = _poll_options(m, item)
            lo, hi = POLL_OPTIONS
            ids = [_option_id(o) for o in options] if isinstance(options, list) else []
            if not isinstance(options, list) or not lo <= len(options) <= hi or None in ids:
                err(f"{where}: a poll's options are fixed: a /content list of {lo} to {hi}, each a string or "
                    f"{{id, label}}, labels 1..{POLL_LABEL}")
            elif len(set(ids)) != len(ids):
                err(f"{where}: a poll's option ids are unique")
            fields = bindings.get(where, [])
            if len(fields) != 1 or by_id[fields[0]]["scope"] != "session":
                err(f"{where}: a poll's choice writes one session string input (a vote never carries a personal value)")
            elif "default" in by_id[fields[0]]:
                err(f"{where}: a poll's choice field has no default (a vote is always the person's own tap)")
    elif template == "media_collection":
        if not m.get("media"):
            err("a media collection needs at least one media item (shown in the order of media[])")
    elif template == "workbook":
        if "progress" not in services:
            err("a workbook needs the 'progress' service (save and load)")
        if not any(bindings.get(w) for w, item in shows if _is_input_control(item)):
            err("a workbook needs a step with an input control that writes an input field")
        for d in data:
            if d.get("input") and d["scope"] != "personal":
                err(f"data '{d['id']}': a workbook's input fields are personal")


def _controls(m: dict) -> list[tuple[str, dict]]:
    """Input controls in document order (steps in order, then each step's show items in order, hidden ones too)."""
    return [(f"steps[{i}].show[{j}]", item) for i, s in enumerate(m.get("steps", []))
            for j, item in enumerate(s["show"]) if item["c"] in CONTROL_TYPES or item["c"] == "form"]


def _field_id(pointer: str) -> str:
    return pointer[len("/data/"):]


def _control_checks(m: dict, err) -> None:
    """SPC-04.kind: an explicit `field` (choice_chips, button, check_in) or `fields` (form) names declared input
    fields of a compatible type, each written by at most one control."""
    data = {d["id"]: d for d in m.get("data", [])}
    claimed: dict[str, str] = {}
    for i, s in enumerate(m.get("steps", [])):
        for j, item in enumerate(s["show"]):
            where = f"steps[{i}].show[{j}]"
            c = item["c"]
            if "field" in item and c not in CONTROL_TYPES:
                err(f"{where}: only choice_chips, button and check_in take 'field' (a form takes 'fields')")
                continue
            if "fields" in item and c != "form":
                err(f"{where}: only a form takes 'fields'")
                continue
            names = [item["field"]] if "field" in item else list(item.get("fields", []))
            for ptr in names:
                fid = _field_id(ptr)
                d = data.get(fid)
                if d is None or not d.get("input"):
                    err(f"{where}: {ptr!r} is not a declared input field")
                    continue
                if c in CONTROL_TYPES and d["type"] != CONTROL_TYPES[c]:
                    err(f"{where}: a {c} writes a {CONTROL_TYPES[c]} field; {ptr!r} is a {d['type']}")
                if fid in claimed:
                    err(f"{where}: {ptr!r} is already written by {claimed[fid]}")
                claimed.setdefault(fid, where)


def input_bindings(m: dict) -> dict[str, list[str]]:
    """{show item path: [data field ids it writes]} for every input control, by FORMAT.md "Input controls":
    explicit `field`/`fields` first; then, in document order, a choice_chips without `field` takes the next
    unclaimed string input and a button or check_in the next unclaimed bool input (data order); the first form
    without `fields` takes every input still unclaimed. A control left with nothing gets []."""
    inputs = [d for d in m.get("data", []) if d.get("input")]
    out: dict[str, list[str]] = {}
    claimed: set[str] = set()
    controls = _controls(m)
    for where, item in controls:
        names = [item["field"]] if "field" in item else item.get("fields")
        if names is not None:
            out[where] = [_field_id(p) for p in names]
            claimed.update(out[where])
    for where, item in controls:
        if where in out or item["c"] == "form":
            continue
        free = [d["id"] for d in inputs if d["type"] == CONTROL_TYPES[item["c"]] and d["id"] not in claimed]
        out[where] = free[:1]
        claimed.update(free[:1])
    first_form = True
    for where, item in controls:
        if item["c"] == "form" and where not in out:
            out[where] = [d["id"] for d in inputs if d["id"] not in claimed] if first_form else []
            claimed.update(out[where])
            first_form = False
    return {where: out[where] for where, _ in controls}


def _actions(m: dict, errors: list[str]) -> None:
    for i, r in enumerate(m.get("rules", [])):
        for j, a in enumerate(r["do"]):
            verbs = [v for v in ("set", "goto", "reveal", "finish") if v in a]
            if len(verbs) != 1 or ("value" in a) != (verbs == ["set"]):
                errors.append(f"[SPK-02.schema] $.rules[{i}].do[{j}]: an action is exactly one of {{set, value}}, "
                              "{goto}, {reveal} or {finish: true}")


def _dataset(m: dict, today: date, errors: list[str]) -> None:
    ds = m.get("dataset")
    if ds is None:
        return
    if not _is_date(ds["as_of"]):
        errors.append(f"[SPC-04.dataset] dataset.as_of '{ds['as_of']}' is not a real date")
    elif date.fromisoformat(ds["as_of"]) > today:
        errors.append(f"[SPC-04.dataset] dataset.as_of {ds['as_of']} is after today ({today.isoformat()})")
    if not ds["source_title"].strip():
        errors.append("[SPC-04.dataset] dataset.source_title is empty")
    if len(ds["series"]) > MAX_POINTS:
        errors.append(f"[SPC-04.dataset] dataset.series has more than {MAX_POINTS} points")
    for i, pt in enumerate(ds["series"]):
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", pt["x"]) and not _is_date(pt["x"]):
            errors.append(f"[SPC-04.dataset] dataset.series[{i}].x '{pt['x']}' looks like a date but is not a real one")


def _pointer_problem(p: str, m: dict) -> tuple[str, str] | None:
    """A pointer that is well formed (expr.pointer_ok) but names nothing this package declares."""
    segs = _segments(p)
    root = segs[0]
    if root == "data" and segs[1] not in {d["id"] for d in m.get("data", [])}:
        return "SPC-05.pointer", f"{p!r} names no declared data field"
    if root == "formulas" and segs[1] not in {f["id"] for f in m.get("formulas", [])}:
        return "SPC-05.pointer", f"{p!r} names no formula"
    if root in ("content", "dataset") and (root not in m or _resolve(m[root], segs[1:]) is _MISSING):
        return "SPC-05.pointer", f"{p!r} is not in the package's {root}"
    if root == "shared" and SHARED_SERVICE[segs[1]] not in m.get("services", []):
        return "SPC-10.services", f"{p!r} needs the '{SHARED_SERVICE[segs[1]]}' service"
    return None


def _at(line: str, path: str) -> str:
    """Re-anchor an expr.validate error ("[rule] $.+[1]: msg" or "[rule] msg") at the expression's package path."""
    rule, rest = line.split(" ", 1)
    return f"{rule} {path}{rest[1:]}" if rest.startswith("$") else f"{rule} {path}: {rest}"


def _expression_checks(m: dict, errors: list[str]) -> None:
    exprs = expressions(m)
    if len(exprs) > expr.MAX_EXPRESSIONS:
        errors.append(f"[SPC-05.expr] {len(exprs)} expressions; at most {expr.MAX_EXPRESSIONS} per package")
    link_urls = [x["url"] for x in m.get("links", [])]
    for path, e in exprs:
        problems = expr.validate(e)  # first: the walkers below only ever see a bounded expression
        pointers = expr.walk(e)  # iterative, so safe on an invalid expression too
        link_ptrs = [p for p in pointers if isinstance(p, str) and re.match(r"/(links|media)(/|$)", p)]
        for p in link_ptrs:
            errors.append(f"[SPC-14.links] {path}: {p!r}: no expression may refer to links or media")
        for line in problems:
            if any(line.startswith("[SPC-05.pointer]") and repr(p) in line for p in link_ptrs):
                continue
            errors.append(_at(line, path))
        if problems:
            continue
        for p in pointers:
            problem = _pointer_problem(p, m)
            if problem:
                errors.append(f"[{problem[0]}] {path}: {problem[1]}")
        for lit in _literals(e):
            if any(u in lit for u in link_urls):
                errors.append(f"[SPC-14.links] {path}: a link may be shown only in the links section")
    data_ids = {d["id"] for d in m.get("data", [])}
    for i, r in enumerate(m.get("rules", [])):
        for j, a in enumerate(r["do"]):
            if "set" in a and _segments(a["set"])[1] not in data_ids:
                errors.append(f"[SPC-05.pointer] rules[{i}].do[{j}]: set {a['set']!r} names no declared data field")
    try:
        formula_order(m)
    except ValueError as e:
        errors.append(f"[SPC-05.cycle] formulas depend on each other in a cycle: {', '.join(e.args[0])}")


def _service_checks(m: dict, errors: list[str]) -> None:
    services = set(m.get("services", []))
    hosted = m.get("template") in HOSTED_TEMPLATES
    if "vote" in services and m.get("template") != "poll" and not hosted:
        errors.append("[SPC-10.services] the 'vote' service is the poll template's (or a hosted experience's)")
    if "vote" in services and hosted:
        options = m.get("content", {}).get("options")
        lo, hi = POLL_OPTIONS
        ids = [_option_id(o) for o in options] if isinstance(options, list) else []
        if not isinstance(options, list) or not lo <= len(options) <= hi or None in ids or len(set(ids)) != len(ids):
            errors.append(f"[SPC-10.services] a hosted experience's 'vote' needs content.options: {lo} to {hi} "
                          f"unique options, each a string or {{id, label}}, labels 1..{POLL_LABEL}")
    # A hosted experience saves the frame's own JSON (the SDK's save/load), not experience.v1 personal fields.
    if "progress" in services and not hosted and not any(d["scope"] == "personal" for d in m.get("data", [])):
        errors.append("[SPC-10.services] the 'progress' service saves personal fields; this experience has none")
    for c, need in COMPONENT_SERVICE.items():
        if c in m.get("ui", {}).get("components", {}) and need not in services:
            errors.append(f"[SPC-10.services] the '{c}' component needs the '{need}' service")
    if m.get("ranked") and not {"attempts", "rankings"} <= services:
        errors.append("[SPC-10.services] a ranked experience needs the 'attempts' and 'rankings' services")


def _ranking_checks(m: dict, errors: list[str]) -> None:
    """SPC-12: any template with `scoring`; the server recomputes the score from the moves and the package."""
    scoring = m.get("scoring")
    if m.get("ranked") and not scoring:
        errors.append("[SPC-12.ranked] a ranked experience needs scoring {score, label: 'For fun'}")
    if scoring:
        formulas = {f["id"]: f["expr"] for f in m.get("formulas", [])}
        sid = scoring["score"]
        if sid not in formulas:
            errors.append(f"[SPC-12.ranked] scoring.score names unknown formula '{sid}'")
        else:
            data = {d["id"]: d for d in m.get("data", [])}
            todo, seen = [sid], set()
            while todo:
                fid = todo.pop()
                if fid in seen or fid not in formulas:
                    continue
                seen.add(fid)
                for p in expr.walk(formulas[fid]):
                    segs = _segments(p) if isinstance(p, str) and p.startswith("/") else [""]
                    if segs[0] == "formulas" and len(segs) > 1:
                        todo.append(segs[1])
                    elif segs[0] in ("content", "dataset"):
                        continue
                    elif segs[0] == "data" and len(segs) > 1 and segs[1] in data and data[segs[1]].get("input") \
                            and data[segs[1]]["scope"] == "session":
                        continue
                    else:
                        errors.append(f"[SPC-12.ranked] score formula '{fid}' reads {p!r}; a score depends only on "
                                      "session input fields, formulas and content (the server recomputes it)")
            if seen and any(expr.validate(formulas[f]) for f in seen if f in formulas):
                return  # an invalid formula is reported as SPC-05.*; the static checks below need valid ones
            try:
                order = formula_order(m)
            except ValueError:
                return  # SPC-05.cycle
            known: dict[str, bool] = {}
            for fid in order:
                known[fid] = not expr.validate(formulas[fid]) and _integral(formulas[fid], known)
            if not known[sid]:
                errors.append(f"[SPC-12.ranked] score formula '{sid}' must give a whole number: wrap it in round, "
                              "floor or ceil (an integer 0..1e9)")
    if m.get("ranked"):
        for d in m.get("data", []):
            if d.get("input") and d.get("scope") == "personal":
                errors.append(f"[SPC-12.ranked] data '{d['id']}': a ranked experience sends its moves to the server, "
                              "so its input fields are session scope (personal values never leave the device)")
        for path, text in creator_texts(m):
            if MONEY.search(text):
                errors.append(f"[SPC-12.ranked] {path}: rankings are for fun; no cash, prize or payout")


def _media_checks(m: dict, errors: list[str]) -> None:
    seen: set[str] = set()
    for i, x in enumerate(m.get("media", [])):
        if x["id"] in seen:
            errors.append(f"[SPC-13.media] media[{i}]: id {x['id']!r} is used twice")
        seen.add(x["id"])
        if not media.valid_id(x["provider"], x["kind"], x["id"]):
            errors.append(f"[SPC-13.media] media[{i}]: '{x['provider']}' {x['kind']} id {x['id']!r} is not valid "
                          "(YouTube video 11 characters, playlist 13-64, TikTok post 8-25 digits, Fidune image, "
                          "video or audio the file's sha256 in 64 lowercase hex)")
        if x["provider"] != "fidune":
            if "rights" in x or "likeness" in x:
                errors.append(f"[SPC-13.media] media[{i}]: rights and likeness are for Fidune media only")
        elif "rights" not in x:
            errors.append(f"[SNX-05.rights] media[{i}]: Fidune media needs rights (owner and licence)")
            continue
        if x["provider"] == "fidune":
            errors.extend(media.rights_problems(x["rights"], f"media[{i}]"))
        if x["provider"] == "fidune" and x.get("likeness") and "release_ref" not in x["rights"]:
            errors.append(f"[SAG-11.release] media[{i}]: a real person's likeness needs rights.release_ref")


# SPC-14: a URL holds none of these anywhere: backslash, white space, C0/C1 controls, bidi marks and overrides.
_URL_BAD = re.compile("[\\\\\\s\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# The host as written: a DNS name in ASCII (a non-ASCII name in its IDNA/punycode `xn--` form), lowercase letters,
# digits and hyphens in dot-separated labels, ending in a label that starts with a letter (so no IP address).
_URL_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")


def url_problem(url: str) -> str | None:
    """Why `url` cannot be a link (`links[].url`, `creator.url`), or None. The display host is the URL's host."""
    if _URL_BAD.search(url) or not expr.text_ok(url):
        return "holds a backslash, white space, a control or a bidi character"
    try:
        parts = urlsplit(url)
    except ValueError:
        return "is not a valid URL"
    if parts.scheme != "https" or not url.startswith("https://"):
        return "is not https://"
    host = parts.netloc
    if "@" in host or ":" in host:
        return "carries a user name, password or port"
    if not _URL_HOST.fullmatch(host):
        return "needs a host name in lowercase ASCII (punycode xn-- for other scripts), not an IP address"
    if host.endswith(".localhost"):
        return "points at localhost"
    return None


def _link_checks(m: dict, errors: list[str]) -> None:
    for i, x in enumerate(m.get("links", [])):
        problem = url_problem(x["url"])
        if problem:
            errors.append(f"[SPC-14.links] links[{i}]: the URL {problem}")
    if "url" in m.get("creator", {}):
        problem = url_problem(m["creator"]["url"])
        if problem:
            errors.append(f"[SPC-14.links] creator.url: the URL {problem}")
    urls = [x["url"] for x in m.get("links", [])]
    for path, key, v in rules._walk({k: m[k] for k in ("content", "steps") if k in m}, "manifest"):
        if key is None and isinstance(v, str) and any(u in v for u in urls):
            errors.append(f"[SPC-14.links] {path}: a link may be shown only in the links section")


TODAY_TYPES = {"available": {"bool", "null"}, "progress": {"number", "null"},
               "next_step": {"string", "date", "null"}, "deadline": {"date", "null"}}


def _today_checks(m: dict, errors: list[str]) -> None:
    data = {d["id"]: d for d in m.get("data", [])}
    for key, allowed in TODAY_TYPES.items():
        if key not in m.get("today", {}):
            continue
        e = m["today"][key]
        if expr.validate(e):
            continue  # reported as SPC-05.*
        bad = _types(e, data) - allowed - {"any"}
        if bad:
            errors.append(f"[SPC-15.today] today.{key} can give {', '.join(sorted(bad))}; it must give "
                          f"{' or '.join(sorted(allowed))}")
        if key == "progress" and _isnum(e) and not 0 <= e <= 1:
            errors.append("[SPC-15.today] today.progress must be within 0..1")


def _sponsor_checks(m: dict, errors: list[str]) -> None:
    """W6 (SSV-30, D-85, phase 23): a sponsor-v1 mark, on an experience only (sponsor.py)."""
    if "sponsor" not in m:
        return
    from . import sponsor
    errors.extend(sponsor.where_problems(m["kind"]) + sponsor.problems(m["sponsor"]))


def _space_checks(m: dict, errors: list[str]) -> None:
    if m["kind"] != "space":
        return
    missing = [p for p in m.get("pinned", []) if p not in m.get("experiences", [])]
    if missing:
        errors.append(f"[SPC-01.space] pinned names experiences not in the index: {missing}")
    if "house" in m and m["house"] not in m.get("experiences", []):
        errors.append(f"[SPC-24.house] house '{m['house']}' is not in the Space's experiences")


def _ai_checks(m: dict, errors: list[str]) -> None:
    """SPC-36: the `ai` service and the `ai` declaration go together (the classes the frame may call and who pays,
    SRT-22, SRT-23); only a hosted game or tool calls AI (a house and a template experience run no creator code)."""
    if m.get("kind") != "experience":
        return
    has_service, has_decl = "ai" in m.get("services", []), "ai" in m
    if has_service != has_decl:
        errors.append("[SPC-36.ai] the 'ai' service and the 'ai' declaration {classes, payer} go together")
    if (has_service or has_decl) and m.get("template") not in AI_TEMPLATES:
        errors.append("[SPC-36.ai] only a hosted browser_game or browser_tool calls Fidune's AI (Fidune.ai.text)")


def _hosted_checks(m: dict, errors: list[str]) -> None:
    """W4 (spec/hosted.md): a hosted entry's level and profile. SBA-10.level: only basic is open (D-24).
    SPC-11.profile: a tool or a house is local; local makes no gameplay request (no ranked, scoring, attempts or
    rankings); ranked is on a board (ranked: true); a friend challenge plays attempts. SPC-10.scoring: a ranked or
    friend-challenge game has `scoring`, so the server replays the moves (D-27; the SPC-12 rules then apply)."""
    template = m.get("template")
    h = m.get("hosted")
    if template not in HOSTED_TEMPLATES or not h:
        return
    if h["level"] != "basic":
        errors.append(f"[SBA-10.level] hosted.level '{h['level']}' is not open; level 'basic' only (D-24)")
    profile = h["profile"]
    services = set(m.get("services", []))

    def err(msg: str) -> None:
        errors.append(f"[SPC-11.profile] {msg}")
    if profile not in HOSTED_PROFILES[template]:
        err(f"a {template} is profile 'local' (only a browser_game ranks)")
    if profile == "local":
        if m.get("ranked") or "scoring" in m:
            err("a local profile makes no gameplay request: no ranked, no scoring")
        for svc in ("attempts", "rankings"):
            if svc in services:
                err(f"a local profile makes no gameplay request: no '{svc}' service")
        return
    if "scoring" not in m:
        errors.append(f"[SPC-10.scoring] profile '{profile}' needs scoring {{score, label: 'For fun'}} over session "
                      "input fields: the game posts moves and the server computes the score")
    # Security review 2026-12-20 (M7): replaying moves stops a forged score, not forged inputs; bounds a real player
    # reaches keep implausible values out (a move outside them is ignored). spec/hosted.md "Plausibility".
    for d in m.get("data", []):
        if d.get("input") and d.get("type") == "number" and not ("min" in d and "max" in d):
            errors.append(f"[SPC-10.scoring] data '{d['id']}': a number input of a {profile} game declares min and "
                          "max (bounds a real player reaches)")
    if profile == "ranked" and not m.get("ranked"):
        err("profile 'ranked' needs ranked: true (attempts go on the board)")
    if profile == "friend_challenge" and "attempts" not in services:
        err("profile 'friend_challenge' needs the 'attempts' service (each side plays an attempt)")


def display_texts(m: dict) -> list[tuple[str, Any]]:
    """The strings Fidune shows as an experience's or a Space's own labels: name, summary, step titles, media and link
    titles (SPK-03.bidi)."""
    out: list[tuple[str, Any]] = [("manifest.name", m.get("name")), ("manifest.summary", m.get("summary"))]
    for key in ("steps", "media", "links"):
        for i, x in enumerate(m.get(key, []) or []):
            if isinstance(x, dict):
                out.append((f"manifest.{key}[{i}].title", x.get("title")))
    return out


def _text_checks(m: dict, errors: list[str], pii: bool) -> None:
    # Schema revision 3 review (2026-12-20): bidi embeddings, overrides and isolates (surface.BIDI) reorder what a
    # person reads, so the display strings refuse them, as surface strings and hosted titles do. LRM, RLM and ALM stay.
    from .surface import BIDI
    for path, text in display_texts(m):
        if isinstance(text, str) and re.search(BIDI, text):
            errors.append(f"[SPK-03.bidi] {path}: a bidi embedding, override or isolate (U+202A..202E, U+2066..2069)")
    # SAG-06 (and STL-08, SPC-12, SNX-14 "no guilt for a missed day") holds for every package: all five templates
    # and a Space's own copy, not only the daily challenge and tracker (audit 2026-12-19).
    for path, text in creator_texts(m):
        if rules.experience_pressure_hits(text):
            errors.append(f"[SAG-06.pressure] {path}: no guilt about missed days (a pause is fine)")
    if pii:
        for path, key, v in rules._walk(m, "manifest"):
            if key is None and isinstance(v, str) and path != "manifest.creator.url" \
                    and not rules.LINK_URL_PATH.fullmatch(path) and rules.pii_hits(v, rules.DENIED_NAMES):
                errors.append(f"[SPK-06.pii] {path}: looks like personal data (email, phone, address or a real name)")


def canonical_bundle(manifest: dict) -> bytes:
    from .bundle import FORMAT as BUNDLE_FORMAT
    doc = {"files": {}, "format": BUNDLE_FORMAT, "manifest": manifest}
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def build_experience(manifest: dict, root: Path | None = None, pii: bool = False, today: date | None = None,
                     expect_kind: str | None = None) -> Experience:
    """Check an experience or Space manifest; return it, or raise PackageError with every refusal."""
    from .bundle import MAX_BYTES
    from .package import PackageError
    errors = depth_problems(manifest)  # before anything that recurses over the manifest
    if errors:
        raise PackageError(errors)
    errors = text_problems(manifest) + [_schema_error(e) for e in schema_validate(manifest, _load_schema())]
    if errors:
        raise PackageError(errors)
    if expect_kind and manifest["kind"] != expect_kind:
        errors.append(f"[SPC-04.kind] the file names kind '{expect_kind}' but the manifest says '{manifest['kind']}'")
    _kind_checks(manifest, errors)
    _actions(manifest, errors)
    if errors:  # later checks walk ids, targets and actions, so they need these to hold
        raise PackageError(errors)
    _dataset(manifest, today or date.today(), errors)
    _template_checks(manifest, errors)
    _expression_checks(manifest, errors)
    rules.bounded_numbers(manifest, "manifest", errors)
    _service_checks(manifest, errors)
    _ranking_checks(manifest, errors)
    _media_checks(manifest, errors)
    _link_checks(manifest, errors)
    _today_checks(manifest, errors)
    _space_checks(manifest, errors)
    _hosted_checks(manifest, errors)
    _ai_checks(manifest, errors)
    _sponsor_checks(manifest, errors)
    rules.declarative(manifest, "manifest", errors, links=True)
    _text_checks(manifest, errors, pii)
    data = canonical_bundle(manifest)
    if len(data) > MAX_BYTES:
        errors.append(f"[bundle.size] the bundle is {len(data)} bytes; at most {MAX_BYTES}")
    errors = list(dict.fromkeys(errors))
    if errors:
        raise PackageError(errors)
    return Experience(manifest=manifest, root=root or Path("."), digest=hashlib.sha256(data).hexdigest()[:16])
