"""CSV import for the `program-coach` and `planner` templates (SPK-07: an import is a reviewed draft).

This module is the reference; the portal's TypeScript twin (cloud ph16) must give the same result for every
case of `spec/vectors/csv-import-v1.json`. The algorithm below is the twin's spec.

API
  import_csv(job, text) -> {"answers": {...}, "flags": [{"row", "column", "code"}], "review_required": True}
      job is "program-coach" or "planner"; any other job (or text not a str) raises ValueError.
      Nothing is evaluated, nothing is guessed; `review_required` is always True.
  slug(text) -> str
  cases() -> list[dict]    hand-written vector cases {name, job, csv, expect}; raises AssertionError on a mismatch.

Flags
  `row` is the data row: the header is row 0, the first record after it row 1, counting every record
  (blank ones too), so the number matches the record a spreadsheet shows. `column` is the header name of the
  cell ("" when the flag is about a whole record or the file). The final list is sorted by row, stable (within
  a row, in the order found); per-recipe and per-week flags found at the end sit under their row.
  A fatal flag (csv.size, csv.quote, csv.cr, csv.rows, csv.header) gives answers {}.

1. Size. If the UTF-8 length of the text exceeds 262144 bytes (a lone surrogate counts as 3 bytes, like
   U+FFFD in a JS TextEncoder) -> fatal {row 0, column "", code "csv.size"}.
2. One leading U+FEFF is dropped.
3. Records (RFC 4180, hand-written; empty text -> no records):
   - fields are separated by ","; a record ends at LF or CRLF; a final line break is optional (it does not
     start an empty record);
   - a field that starts with `"` is quoted: it runs to the next `"` that is not doubled; `""` inside it is
     one `"`; it may hold ",", CR, LF; after the closing quote the next character must be ",", LF, CRLF or
     the end of the text;
   - a `"` anywhere in an unquoted field, any other character after a closing quote, or a quoted field with
     no closing quote -> fatal "csv.quote" (row = the record it is in, header = 0);
   - a CR that is not followed by LF outside quotes -> fatal "csv.cr" (RFC 4180 allows CR only in CRLF or
     inside quotes; old Mac "CR only" files are refused rather than guessed).
4. Header = first record. No records -> fatal "csv.header" for each required column. Each name is trimmed
   of U+0020/U+0009 and ASCII-lowercased (A-Z only). An unknown name -> {row 0, column <name>, "csv.column"}
   and that column is ignored. A known name twice -> fatal "csv.header" (column = the name). A required
   column missing -> fatal "csv.header" (column = the name, in the job's column order).
5. Data rows: more than 2000 non-blank data records -> fatal {row 0, column "", "csv.rows"}.
6. Each data record, in order:
   a. blank (every field is the empty string, e.g. an empty line or ",,,") -> skipped, no flag;
   b. field count differs from the header -> {row, "", "csv.width"}, skipped;
   c. for the known columns in header order: a cell holding a refused code point -> {row, column,
      "TPL-02.text"} (first such column only), row skipped. Refused: U+0000-0008, U+000B, U+000C,
      U+000E-001F, U+007F-009F, U+200B, U+202A-202E, U+2060, U+2066-2069, U+FEFF, U+D800-DFFF (lone
      surrogates), U+FDD0-FDEF, and every code point whose low 16 bits are FFFE or FFFF. TAB, LF and CR are
      allowed (LF/CR can only come from a quoted field);
   d. cell text: CRLF -> LF, then CR -> LF; Unicode NFC; trim U+0020/U+0009 at both ends;
   e. for the known columns in header order: a cell whose first character is one of = + - @ TAB CR LF ->
      {row, column, "csv.formula"}. The cell is kept as text and never evaluated. There is no exception for
      numbers: "-5" is flagged too (no field of either job takes a negative number, so a review costs
      nothing, and one rule is simpler for the twin than a number grammar). TAB and CR cannot be first after
      step d; they stay in the list for twin parity;
   f. the job's rules below.
   Integer cells (week, sets, minutes, quantity): NFKC, then 1-9 ASCII digits with no leading zero, else not an
   integer ("1.5", "1/2", "+1", "01", "" are not integers). Out of the column's range -> "range".
7. slug(text): NFKD; drop U+0300-036F; U+0111/U+0110 (đ/Đ) -> "d"; ASCII-lowercase; every run of code points
   outside [a-z0-9] -> "-"; trim "-"; cut to 40 code points; trim "-" again.

program-coach
  Columns: required week, session, exercise; optional sets, reps, rest, minutes, do, focus.
  - week: integer >= 1, else {row, "week", "csv.week"}, row skipped.
  - slug(session) empty -> {row, "session", "csv.slug"}, skipped; then slug(exercise) empty -> {row,
    "exercise", "csv.slug"}, skipped.
  - Exercise library: id = slug(name), in order of first appearance, name as first written. A new id ->
    {row, "exercise", "csv.exercise_new"}. A name with an id already taken by a different name -> same id,
    {row, "exercise", "csv.slug_collision"} (once per distinct name).
  - Weeks in order of first appearance, kept as given. After all rows: every week w > 1 whose w-1 is absent
    -> {first row of w, "week", "csv.week_gap"}. focus = first non-empty focus of the week; a later different
    one -> {row, "focus", "csv.conflict"}.
  - Sessions grouped by id "w<week>-<slug(session)>" in order of first appearance, title as first written;
    a different title with the same id -> {row, "session", "csv.slug_collision"} (once per distinct title).
  - Entry {"exercise": id, sets?, reps?, rest_seconds?, minutes?}:
    if any of sets, reps, rest, minutes is non-empty, those columns are used (and a non-empty `do` gets
    {row, "do", "csv.do_ignored"}): sets integer 1..20; reps after NFKC must be "<n>", "<lo>-<hi>" (lo < hi)
    or "<n> seconds" with n 1..500 (seconds 1..3600), stored after NFKC; rest = domain_parse("rest");
    minutes integer 1..600. Otherwise a non-empty `do` = domain_parse("exercise"). A cell that does not
    parse -> {row, column, "unparsed" | "range"} and the entry keeps only what parsed.
  Answers {"exercises": [{"id", "name"}], "weeks": [{"week", "focus"?, "sessions": [{"id", "title",
  "exercises": [...]}]}]}.

planner
  Columns: required recipe, ingredient; optional servings, quantity, unit, aisle, contains, minutes, keeps.
  - slug(recipe) empty -> {row, "recipe", "csv.slug"}, skipped. Recipes grouped by id = slug(title) in order
    of first appearance, title as first written; a different title with the same id -> {row, "recipe",
    "csv.slug_collision"} (once per distinct title).
  - ingredient non-empty -> {"item", "qty"?, "unit"?, "aisle"?} appended; quantity is an integer 1..100000
    (else "unparsed"/"range" on "quantity" and no qty). An empty ingredient with a non-empty quantity, unit
    or aisle -> {row, "ingredient", "csv.ingredient"} (no ingredient; recipe-level cells still count).
  - servings = domain_parse("servings") (a bare integer is accepted); minutes integer 1..600; keeps =
    domain_parse("keeps") -> one step. Recipe-level: the first value wins; a later different value ->
    {row, column, "csv.conflict"}.
  - contains: split on ";", items trimmed of U+0020/U+0009 and ASCII-lowercased, empty items dropped.
    "none" states "no allergens"; an id from meals.ALLERGEN_WORDS is added; anything else -> {row,
    "contains", "csv.allergen"}. Food safety, fail closed: a recipe gets `contains` (sorted, unique; [] only
    from "none") only when some cell stated it and no cell of that recipe had an unknown id; otherwise it has
    no `contains` key and gets {first row, "contains", "contains_missing"} (the template's apply refuses it).
  - no steps -> {first row, "steps", "steps_missing"}.
  Answers {"recipes": [{"id", "title", "servings"?, "minutes"?, "tags": [], "contains"?, "ingredients",
  "steps"}]}.
"""

from __future__ import annotations

import unicodedata
from typing import Any

from . import domain_parse
from .meals import ALLERGEN_WORDS

JOBS = ("program-coach", "planner")
MAX_BYTES = 262144
MAX_ROWS = 2000
COLUMNS = {
    "program-coach": ("week", "session", "exercise", "sets", "reps", "rest", "minutes", "do", "focus"),
    "planner": ("recipe", "ingredient", "servings", "quantity", "unit", "aisle", "contains", "minutes", "keeps"),
}
REQUIRED = {"program-coach": ("week", "session", "exercise"), "planner": ("recipe", "ingredient")}
ALLERGENS = frozenset(ALLERGEN_WORDS)
FORMULA_START = frozenset("=+-@\t\r\n")


class _Fatal(Exception):
    def __init__(self, flags: list[dict]):
        super().__init__(flags)
        self.flags = flags


def _flag(row: int, column: str, code: str) -> dict:
    return {"row": row, "column": column, "code": code}


# ---- text helpers ----------------------------------------------------------------------------------------

def _trim(s: str) -> str:
    a, b = 0, len(s)
    while a < b and s[a] in " \t":
        a += 1
    while b > a and s[b - 1] in " \t":
        b -= 1
    return s[a:b]


def _ascii_lower(s: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def refused(ch: str) -> bool:
    cp = ord(ch)
    if cp < 0x20:
        return ch not in "\t\n\r"
    return (0x7F <= cp <= 0x9F or cp in (0x200B, 0x2060, 0xFEFF) or 0x202A <= cp <= 0x202E
            or 0x2066 <= cp <= 0x2069 or 0xD800 <= cp <= 0xDFFF or 0xFDD0 <= cp <= 0xFDEF
            or (cp & 0xFFFE) == 0xFFFE)


def _clean(raw: str) -> str:
    return _trim(unicodedata.normalize("NFC", raw.replace("\r\n", "\n").replace("\r", "\n")))


def slug(text: str) -> str:
    out: list[str] = []
    dash = False
    for ch in unicodedata.normalize("NFKD", text):
        if "\u0300" <= ch <= "\u036f":
            continue
        if ch in "\u0111\u0110":
            ch = "d"
        ch = _ascii_lower(ch)
        if "a" <= ch <= "z" or "0" <= ch <= "9":
            if dash and out:
                out.append("-")
            dash = False
            out.append(ch)
        else:
            dash = True
    return "".join(out)[:40].strip("-")


_NOT_INT = object()


def _integer(cell: str) -> Any:
    """An int, or _NOT_INT. More than 9 digits -> domain_parse.BIG (out of every range)."""
    s = unicodedata.normalize("NFKC", cell)
    if not s or not all("0" <= c <= "9" for c in s) or (len(s) > 1 and s[0] == "0"):
        return _NOT_INT
    if len(s) > 9:
        return domain_parse.BIG
    v = 0
    for c in s:
        v = v * 10 + (ord(c) - 48)
    return v


def _int_in(cell: str, lo: int, hi: int) -> tuple[int | None, str | None]:
    v = _integer(cell)
    if v is _NOT_INT:
        return None, "unparsed"
    if not lo <= v <= hi:
        return None, "range"
    return v, None


def _reps(cell: str) -> tuple[str | None, str | None]:
    s = unicodedata.normalize("NFKC", cell)
    if s.endswith(" seconds"):
        v, code = _int_in(s[: -len(" seconds")], 1, 3600)
        return (None, code) if code else (f"{v} seconds", None)
    if "-" in s:
        lo_s, _, hi_s = s.partition("-")
        lo, c1 = _int_in(lo_s, 1, 500)
        hi, c2 = _int_in(hi_s, 1, 500)
        if c1 == "unparsed" or c2 == "unparsed":
            return None, "unparsed"
        if c1 or c2 or lo >= hi:
            return None, "range"
        return f"{lo}-{hi}", None
    v, code = _int_in(s, 1, 500)
    return (None, code) if code else (str(v), None)


# ---- RFC 4180 records ------------------------------------------------------------------------------------

def records(text: str) -> list[list[str]]:
    """Raises _Fatal on csv.quote / csv.cr."""
    out: list[list[str]] = []
    n = len(text)
    if n == 0:
        return out
    i = 0
    fields: list[str] = []
    while True:
        buf: list[str] = []
        if i < n and text[i] == '"':
            i += 1
            while True:
                if i >= n:
                    raise _Fatal([_flag(len(out), "", "csv.quote")])
                c = text[i]
                if c == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(c)
                i += 1
            if i < n and text[i] not in ",\n\r":
                raise _Fatal([_flag(len(out), "", "csv.quote")])
        else:
            while i < n and text[i] not in ",\n\r":
                if text[i] == '"':
                    raise _Fatal([_flag(len(out), "", "csv.quote")])
                buf.append(text[i])
                i += 1
        if i < n and text[i] == "\r" and not (i + 1 < n and text[i + 1] == "\n"):
            raise _Fatal([_flag(len(out), "", "csv.cr")])
        fields.append("".join(buf))
        if i >= n:
            out.append(fields)
            return out
        if text[i] == ",":
            i += 1
            continue
        i += 2 if text[i] == "\r" else 1
        out.append(fields)
        fields = []
        if i >= n:
            return out


# ---- jobs ------------------------------------------------------------------------------------------------

class _Program:
    def __init__(self, flags: list[dict]):
        self.flags = flags
        self.library: dict[str, dict] = {}
        self.names: dict[str, set[str]] = {}
        self.weeks: dict[int, dict] = {}

    def row(self, r: int, c: dict[str, str]) -> None:
        f = self.flags
        week = _integer(c.get("week", ""))
        if week is _NOT_INT or week < 1 or week == domain_parse.BIG:
            f.append(_flag(r, "week", "csv.week"))
            return
        session, exercise = c.get("session", ""), c.get("exercise", "")
        s_slug, e_id = slug(session), slug(exercise)
        if not s_slug:
            f.append(_flag(r, "session", "csv.slug"))
            return
        if not e_id:
            f.append(_flag(r, "exercise", "csv.slug"))
            return
        if e_id not in self.library:
            self.library[e_id] = {"id": e_id, "name": exercise}
            self.names[e_id] = {exercise}
            f.append(_flag(r, "exercise", "csv.exercise_new"))
        elif exercise not in self.names[e_id]:
            self.names[e_id].add(exercise)
            f.append(_flag(r, "exercise", "csv.slug_collision"))
        w = self.weeks.get(week)
        if w is None:
            w = self.weeks[week] = {"row": r, "focus": None, "sessions": {}, "titles": {}}
        sid = f"w{week}-{s_slug}"
        s = w["sessions"].get(sid)
        if s is None:
            s = w["sessions"][sid] = {"id": sid, "title": session, "exercises": []}
            w["titles"][sid] = {session}
        elif session not in w["titles"][sid]:
            w["titles"][sid].add(session)
            f.append(_flag(r, "session", "csv.slug_collision"))
        focus = c.get("focus", "")
        if focus:
            if w["focus"] is None:
                w["focus"] = focus
            elif w["focus"] != focus:
                f.append(_flag(r, "focus", "csv.conflict"))
        entry: dict[str, Any] = {"exercise": e_id}
        cols = [k for k in ("sets", "reps", "rest", "minutes") if c.get(k, "")]
        if cols:
            parsed: dict[str, Any] = {}
            if c.get("sets", ""):
                v, code = _int_in(c["sets"], 1, 20)
                if code:
                    f.append(_flag(r, "sets", code))
                else:
                    parsed["sets"] = v
            if c.get("reps", ""):
                v, code = _reps(c["reps"])
                if code:
                    f.append(_flag(r, "reps", code))
                else:
                    parsed["reps"] = v
            if c.get("rest", ""):
                res = domain_parse.parse("rest", c["rest"])
                if "flag" in res:
                    f.append(_flag(r, "rest", res["flag"]))
                else:
                    parsed["rest_seconds"] = res["rest_seconds"]
            if c.get("minutes", ""):
                v, code = _int_in(c["minutes"], 1, 600)
                if code:
                    f.append(_flag(r, "minutes", code))
                else:
                    parsed["minutes"] = v
            if c.get("do", ""):
                f.append(_flag(r, "do", "csv.do_ignored"))
        elif c.get("do", ""):
            res = domain_parse.parse("exercise", c["do"])
            if "flag" in res:
                f.append(_flag(r, "do", res["flag"]))
                parsed = {}
            else:
                parsed = res
        else:
            parsed = {}
        for k in ("sets", "reps", "rest_seconds", "minutes"):
            if k in parsed:
                entry[k] = parsed[k]
        s["exercises"].append(entry)

    def answers(self) -> dict:
        for wk, w in self.weeks.items():
            if wk > 1 and wk - 1 not in self.weeks:
                self.flags.append(_flag(w["row"], "week", "csv.week_gap"))
        weeks = []
        for wk, w in self.weeks.items():
            out: dict[str, Any] = {"week": wk}
            if w["focus"] is not None:
                out["focus"] = w["focus"]
            out["sessions"] = list(w["sessions"].values())
            weeks.append(out)
        return {"exercises": list(self.library.values()), "weeks": weeks}


class _Planner:
    def __init__(self, flags: list[dict]):
        self.flags = flags
        self.recipes: dict[str, dict] = {}

    def _level(self, rec: dict, key: str, value: Any, r: int, column: str) -> None:
        if key not in rec["level"]:
            rec["level"][key] = value
        elif rec["level"][key] != value:
            self.flags.append(_flag(r, column, "csv.conflict"))

    def row(self, r: int, c: dict[str, str]) -> None:
        f = self.flags
        title = c.get("recipe", "")
        rid = slug(title)
        if not rid:
            f.append(_flag(r, "recipe", "csv.slug"))
            return
        rec = self.recipes.get(rid)
        if rec is None:
            rec = self.recipes[rid] = {"row": r, "id": rid, "title": title, "titles": {title}, "level": {},
                                       "contains": set(), "stated": False, "bad": False, "ingredients": []}
        elif title not in rec["titles"]:
            rec["titles"].add(title)
            f.append(_flag(r, "recipe", "csv.slug_collision"))
        item = c.get("ingredient", "")
        qty_cell, unit, aisle = c.get("quantity", ""), c.get("unit", ""), c.get("aisle", "")
        if not item and (qty_cell or unit or aisle):
            f.append(_flag(r, "ingredient", "csv.ingredient"))
        if c.get("servings", ""):
            res = domain_parse.parse("servings", c["servings"])
            if "flag" in res:
                f.append(_flag(r, "servings", res["flag"]))
            else:
                self._level(rec, "servings", res["servings"], r, "servings")
        if item:
            ing: dict[str, Any] = {"item": item}
            if qty_cell:
                v, code = _int_in(qty_cell, 1, 100000)
                if code:
                    f.append(_flag(r, "quantity", code))
                else:
                    ing["qty"] = v
            if unit:
                ing["unit"] = unit
            if aisle:
                ing["aisle"] = aisle
            rec["ingredients"].append(ing)
        if c.get("contains", ""):
            for part in c["contains"].split(";"):
                a = _ascii_lower(_trim(part))
                if not a:
                    continue
                rec["stated"] = True
                if a == "none":
                    continue
                if a in ALLERGENS:
                    rec["contains"].add(a)
                else:
                    rec["bad"] = True
                    f.append(_flag(r, "contains", "csv.allergen"))
        if c.get("minutes", ""):
            v, code = _int_in(c["minutes"], 1, 600)
            if code:
                f.append(_flag(r, "minutes", code))
            else:
                self._level(rec, "minutes", v, r, "minutes")
        if c.get("keeps", ""):
            res = domain_parse.parse("keeps", c["keeps"])
            if "flag" in res:
                f.append(_flag(r, "keeps", res["flag"]))
            else:
                self._level(rec, "step", res["step"], r, "keeps")

    def answers(self) -> dict:
        out = []
        for rec in self.recipes.values():
            d: dict[str, Any] = {"id": rec["id"], "title": rec["title"]}
            for k in ("servings", "minutes"):
                if k in rec["level"]:
                    d[k] = rec["level"][k]
            d["tags"] = []
            if rec["stated"] and not rec["bad"]:
                d["contains"] = sorted(rec["contains"])
            else:
                self.flags.append(_flag(rec["row"], "contains", "contains_missing"))
            d["ingredients"] = rec["ingredients"]
            d["steps"] = [rec["level"]["step"]] if "step" in rec["level"] else []
            if not d["steps"]:
                self.flags.append(_flag(rec["row"], "steps", "steps_missing"))
            out.append(d)
        return {"recipes": out}


# ---- entry point -----------------------------------------------------------------------------------------

def _header(job: str, recs: list[list[str]]) -> tuple[dict[str, int], list[dict]]:
    flags: list[dict] = []
    if not recs:
        raise _Fatal([_flag(0, name, "csv.header") for name in REQUIRED[job]])
    index: dict[str, int] = {}
    fatal: list[dict] = []
    for i, raw in enumerate(recs[0]):
        name = _ascii_lower(_trim(raw))
        if name not in COLUMNS[job]:
            flags.append(_flag(0, name, "csv.column"))
        elif name in index:
            fatal.append(_flag(0, name, "csv.header"))
        else:
            index[name] = i
    fatal += [_flag(0, name, "csv.header") for name in REQUIRED[job] if name not in index]
    if fatal:
        raise _Fatal(flags + fatal)
    return index, flags


def import_csv(job: str, text: str) -> dict:
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}; CSV import supports {', '.join(JOBS)}")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    try:
        answers, flags = _import(job, text)
    except _Fatal as e:
        answers, flags = {}, e.flags
    return {"answers": answers, "flags": sorted(flags, key=lambda x: x["row"]), "review_required": True}


def _import(job: str, text: str) -> tuple[dict, list[dict]]:
    if len(text.encode("utf-8", "surrogatepass")) > MAX_BYTES:
        raise _Fatal([_flag(0, "", "csv.size")])
    if text.startswith("\ufeff"):
        text = text[1:]
    recs = records(text)
    if sum(1 for rec in recs[1:] if any(rec)) > MAX_ROWS:
        raise _Fatal([_flag(0, "", "csv.rows")])
    index, flags = _header(job, recs)
    width = len(recs[0])
    known = sorted(index.items(), key=lambda kv: kv[1])  # header order
    handler = _Program(flags) if job == "program-coach" else _Planner(flags)
    for r, rec in enumerate(recs[1:], start=1):
        if not any(rec):
            continue
        if len(rec) != width:
            flags.append(_flag(r, "", "csv.width"))
            continue
        bad = next((name for name, i in known if any(refused(ch) for ch in rec[i])), None)
        if bad is not None:
            flags.append(_flag(r, bad, "TPL-02.text"))
            continue
        cells = {name: _clean(rec[i]) for name, i in known}
        for name, _ in known:
            if cells[name] and cells[name][0] in FORMULA_START:
                flags.append(_flag(r, name, "csv.formula"))
        handler.row(r, cells)
    return handler.answers(), flags


# ---- vectors ---------------------------------------------------------------------------------------------

def _f(row: int, column: str, code: str) -> dict:
    return {"row": row, "column": column, "code": code}


def _ok(answers: dict, *flags: dict) -> dict:
    return {"answers": answers, "flags": list(flags), "review_required": True}


def _fatal(*flags: dict) -> dict:
    return {"answers": {}, "flags": list(flags), "review_required": True}


def _session(sid: str, title: str, *exercises: dict) -> dict:
    return {"id": sid, "title": title, "exercises": list(exercises)}


def _lib(*pairs: tuple[str, str]) -> list[dict]:
    return [{"id": i, "name": n} for i, n in pairs]


PROGRAM_HEADER = "week,session,exercise,sets,reps,rest,minutes,do,focus"
_ROW = "1,A,Squat\n"


def _case_list() -> list[tuple[str, str, str, dict | None, dict]]:
    """(name, job, csv, expect, options). Every expectation is written by hand.

    options {"flags_only": True}: the vector compares flags only (the generated oversized files, shipped as
    `csv_repeat: {head, row, times}`: the CSV text is head followed by `times` copies of row)."""
    new = "csv.exercise_new"
    big = "week,session,exercise\n" + _ROW * (MAX_BYTES // len(_ROW) + 1)  # 262172 bytes, one record over 256 KiB
    many = "week,session,exercise\n" + _ROW * (MAX_ROWS + 1)
    return [
        ("program-valid-lf", "program-coach",
         PROGRAM_HEADER + "\n"
         "1,Run-walk 1,Brisk walk,,,,5,,Slow is right\n"
         '1,Run-walk 1,Run interval,,,,,"8 x 60 seconds, rest 90 s",\n'
         "1,Run-walk 1,Cool-down walk,,,,5,,\n"
         "2,Run-walk 2,Brisk walk,,,,5,,\n"
         "2,Run-walk 2,Run interval,6,90 seconds,2:00,,,\n",
         _ok({"exercises": _lib(("brisk-walk", "Brisk walk"), ("run-interval", "Run interval"),
                                ("cool-down-walk", "Cool-down walk")),
              "weeks": [{"week": 1, "focus": "Slow is right", "sessions": [_session(
                  "w1-run-walk-1", "Run-walk 1", {"exercise": "brisk-walk", "minutes": 5},
                  {"exercise": "run-interval", "sets": 8, "reps": "60 seconds", "rest_seconds": 90},
                  {"exercise": "cool-down-walk", "minutes": 5})]},
                        {"week": 2, "sessions": [_session(
                            "w2-run-walk-2", "Run-walk 2", {"exercise": "brisk-walk", "minutes": 5},
                            {"exercise": "run-interval", "sets": 6, "reps": "90 seconds", "rest_seconds": 120})]}]},
             _f(1, "exercise", new), _f(2, "exercise", new), _f(3, "exercise", new)), {}),
        ("program-crlf-header-case", "program-coach",
         " Week ,SESSION,Exercise,Do\r\n"
         '1,Day A,Back squat,"3 sets of 8, rest 90 seconds"\r\n'
         "1,Day A,Bench press,3x8-10\r\n",
         _ok({"exercises": _lib(("back-squat", "Back squat"), ("bench-press", "Bench press")),
              "weeks": [{"week": 1, "sessions": [_session(
                  "w1-day-a", "Day A", {"exercise": "back-squat", "sets": 3, "reps": "8", "rest_seconds": 90},
                  {"exercise": "bench-press", "sets": 3, "reps": "8-10"})]}]},
             _f(1, "exercise", new), _f(2, "exercise", new)), {}),
        ("planner-valid-quoted-commas", "planner",
         "recipe,servings,ingredient,quantity,unit,aisle,contains,minutes,keeps\n"
         "Lentil soup,serves 4,red lentils,250,g,dry goods,none,35,keeps 4 days\n"
         "Lentil soup,,carrots,2,,produce,,,\n"
         '"Chicken, rice and greens",4 portions,chicken thighs,600,g,meat,,45,\n'
         '"Chicken, rice and greens",,soy sauce,2,tbsp,sauces,soy; Wheat_Gluten,,3 days in the fridge',
         _ok({"recipes": [
             {"id": "lentil-soup", "title": "Lentil soup", "servings": 4, "minutes": 35, "tags": [],
              "contains": [], "ingredients": [
                  {"item": "red lentils", "qty": 250, "unit": "g", "aisle": "dry goods"},
                  {"item": "carrots", "qty": 2, "aisle": "produce"}],
              "steps": ["Keeps 4 days in the fridge."]},
             {"id": "chicken-rice-and-greens", "title": "Chicken, rice and greens", "servings": 4, "minutes": 45,
              "tags": [], "contains": ["soy", "wheat_gluten"], "ingredients": [
                  {"item": "chicken thighs", "qty": 600, "unit": "g", "aisle": "meat"},
                  {"item": "soy sauce", "qty": 2, "unit": "tbsp", "aisle": "sauces"}],
              "steps": ["Keeps 3 days in the fridge."]}]}), {}),
        ("quoted-newline-escaped-quote", "program-coach",
         'week,session,exercise,focus\n1,"Day ""A""",Squat,"Easy week,\r\nlearn the moves"\n',
         _ok({"exercises": _lib(("squat", "Squat")),
              "weeks": [{"week": 1, "focus": "Easy week,\nlearn the moves",
                         "sessions": [_session("w1-day-a", 'Day "A"', {"exercise": "squat"})]}]},
             _f(1, "exercise", new)), {}),
        ("quote-stray", "program-coach", 'week,session,exercise\n1,Day "A",Squat\n',
         _fatal(_f(1, "", "csv.quote")), {}),
        ("quote-unterminated", "program-coach", 'week,session,exercise\n1,Day A,Squat\n2,"Day B,Lunge\n',
         _fatal(_f(2, "", "csv.quote")), {}),
        ("quote-text-after-closing", "program-coach", 'week,session,exercise\n1,"Day A"x,Squat\n',
         _fatal(_f(1, "", "csv.quote")), {}),
        ("bare-cr", "program-coach", "week,session,exercise\r1,A,Squat\r", _fatal(_f(0, "", "csv.cr")), {}),
        ("over-size", "program-coach", big, _fatal(_f(0, "", "csv.size")), {"flags_only": True}),
        ("over-rows", "program-coach", many, _fatal(_f(0, "", "csv.rows")), {"flags_only": True}),
        ("bom", "planner", "\ufeffrecipe,ingredient,contains\nToast,bread,wheat_gluten\n",
         _ok({"recipes": [{"id": "toast", "title": "Toast", "tags": [], "contains": ["wheat_gluten"],
                           "ingredients": [{"item": "bread"}], "steps": []}]},
             _f(1, "steps", "steps_missing")), {}),
        ("unknown-column", "program-coach", "week,session,exercise,colour\n1,A,Squat,red\n",
         _ok({"exercises": _lib(("squat", "Squat")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A", {"exercise": "squat"})]}]},
             _f(0, "colour", "csv.column"), _f(1, "exercise", new)), {}),
        ("missing-header-column", "program-coach", "week,exercise\n1,Squat\n",
         _fatal(_f(0, "session", "csv.header")), {}),
        ("duplicate-header-column", "program-coach", "week,session,exercise,Week\n1,A,Squat,1\n",
         _fatal(_f(0, "week", "csv.header")), {}),
        ("empty-file", "planner", "", _fatal(_f(0, "recipe", "csv.header"), _f(0, "ingredient", "csv.header")), {}),
        ("width-mismatch-and-blank", "program-coach",
         "week,session,exercise\n1,A,Squat\n1,A\n1,A,Lunge,extra\n\n,,\n1,A,Plank\n",
         _ok({"exercises": _lib(("squat", "Squat"), ("plank", "Plank")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A", {"exercise": "squat"},
                                                          {"exercise": "plank"})]}]},
             _f(1, "exercise", new), _f(2, "", "csv.width"), _f(3, "", "csv.width"), _f(6, "exercise", new)), {}),
        ("injection-program", "program-coach",
         "week,session,exercise,focus\n1,A,\"=cmd|' /C calc'!A0\",@SUM(1)\n+1,A,Squat,\n",
         _ok({"exercises": _lib(("cmd-c-calc-a0", "=cmd|' /C calc'!A0")),
              "weeks": [{"week": 1, "focus": "@SUM(1)",
                         "sessions": [_session("w1-a", "A", {"exercise": "cmd-c-calc-a0"})]}]},
             _f(1, "exercise", "csv.formula"), _f(1, "focus", "csv.formula"), _f(1, "exercise", new),
             _f(2, "week", "csv.formula"), _f(2, "week", "csv.week")), {}),
        ("injection-planner", "planner",
         "recipe,ingredient,quantity,contains,keeps\nSoup,@SUM(1),+1,none,-5\n",
         _ok({"recipes": [{"id": "soup", "title": "Soup", "tags": [], "contains": [],
                           "ingredients": [{"item": "@SUM(1)"}], "steps": []}]},
             _f(1, "ingredient", "csv.formula"), _f(1, "quantity", "csv.formula"), _f(1, "keeps", "csv.formula"),
             _f(1, "quantity", "unparsed"), _f(1, "keeps", "unparsed"), _f(1, "steps", "steps_missing")), {}),
        ("vietnamese-decomposed", "planner",
         "recipe,ingredient,servings,contains,keeps\n"
         "Pho\u031b\u0309 bo\u0300,ba\u0301nh pho\u031b\u0309,cho 4 ngu\u031bo\u031b\u0300i,none,"
         "đe\u0302\u0309 tu\u0309 la\u0323nh 3 nga\u0300y\n",
         _ok({"recipes": [{"id": "pho-bo", "title": "Phở bò", "servings": 4, "tags": [], "contains": [],
                           "ingredients": [{"item": "bánh phở"}],
                           "steps": ["Keeps 3 days in the fridge."]}]}), {}),
        ("full-width-digits", "program-coach", "week,session,exercise,sets,reps\n\uff11,A,Squat,\uff13,\uff18\n",
         _ok({"exercises": _lib(("squat", "Squat")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A",
                                                          {"exercise": "squat", "sets": 3, "reps": "8"})]}]},
             _f(1, "exercise", new)), {}),
        ("full-width-quantity", "planner", "recipe,ingredient,quantity,contains\nRice,rice,\uff12\uff10\uff10,none\n",
         _ok({"recipes": [{"id": "rice", "title": "Rice", "tags": [], "contains": [],
                           "ingredients": [{"item": "rice", "qty": 200}], "steps": []}]},
             _f(1, "steps", "steps_missing")), {}),
        ("refused-characters", "program-coach",
         "week,session,exercise\n1,A,Squ\u200bat\n1,A,\u202eLunge\n1,B\u0000,Plank\n1,A,Row\u0085\n"
         "1,A,Dip\ud800\n1,A,Plank\n",
         _ok({"exercises": _lib(("plank", "Plank")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A", {"exercise": "plank"})]}]},
             _f(1, "exercise", "TPL-02.text"), _f(2, "exercise", "TPL-02.text"), _f(3, "session", "TPL-02.text"),
             _f(4, "exercise", "TPL-02.text"), _f(5, "exercise", "TPL-02.text"), _f(6, "exercise", new)), {}),
        ("contains-missing", "planner", "recipe,ingredient\nToast,bread\n",
         _ok({"recipes": [{"id": "toast", "title": "Toast", "tags": [], "ingredients": [{"item": "bread"}],
                           "steps": []}]},
             _f(1, "contains", "contains_missing"), _f(1, "steps", "steps_missing")), {}),
        ("contains-unknown-fails-closed", "planner",
         "recipe,ingredient,contains\nToast,bread,wheat_gluten;peanuts\nToast,butter,milk\n",
         _ok({"recipes": [{"id": "toast", "title": "Toast", "tags": [],
                           "ingredients": [{"item": "bread"}, {"item": "butter"}], "steps": []}]},
             _f(1, "contains", "csv.allergen"), _f(1, "contains", "contains_missing"),
             _f(1, "steps", "steps_missing")), {}),
        ("week-gap-and-bad-week", "program-coach",
         "week,session,exercise\n1,A,Squat\n3,A,Squat\n1.5,A,Squat\n0,A,Squat\n01,A,Squat\n",
         _ok({"exercises": _lib(("squat", "Squat")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A", {"exercise": "squat"})]},
                        {"week": 3, "sessions": [_session("w3-a", "A", {"exercise": "squat"})]}]},
             _f(1, "exercise", new), _f(2, "week", "csv.week_gap"), _f(3, "week", "csv.week"),
             _f(4, "week", "csv.week"), _f(5, "week", "csv.week")), {}),
        ("slug-collision-and-empty-slug", "program-coach",
         "week,session,exercise\n1,A,Back squat\n1,A,back-squat\n1,A,!!!\n1,,Squat\n1,a,Back squat\n",
         _ok({"exercises": _lib(("back-squat", "Back squat")),
              "weeks": [{"week": 1, "sessions": [_session("w1-a", "A", {"exercise": "back-squat"},
                                                          {"exercise": "back-squat"},
                                                          {"exercise": "back-squat"})]}]},
             _f(1, "exercise", new), _f(2, "exercise", "csv.slug_collision"), _f(3, "exercise", "csv.slug"),
             _f(4, "session", "csv.slug"), _f(5, "session", "csv.slug_collision")), {}),
        ("program-cells-unparsed", "program-coach",
         "week,session,exercise,sets,reps,rest,minutes,do\n"
         "1,A,Squat,21,8-8,1.5 min,,\n1,A,Plank,,,,,hold it\n1,A,Lunge,3,8,,,3x8\n1,A,Walk,,,,10 min,\n",
         _ok({"exercises": _lib(("squat", "Squat"), ("plank", "Plank"), ("lunge", "Lunge"), ("walk", "Walk")),
              "weeks": [{"week": 1, "sessions": [_session(
                  "w1-a", "A", {"exercise": "squat"}, {"exercise": "plank"},
                  {"exercise": "lunge", "sets": 3, "reps": "8"}, {"exercise": "walk"})]}]},
             _f(1, "exercise", new), _f(1, "sets", "range"), _f(1, "reps", "range"), _f(1, "rest", "unparsed"),
             _f(2, "exercise", new), _f(2, "do", "unparsed"),
             _f(3, "exercise", new), _f(3, "do", "csv.do_ignored"),
             _f(4, "exercise", new), _f(4, "minutes", "unparsed")), {}),
        ("planner-conflict-and-range", "planner",
         "recipe,ingredient,servings,minutes,contains,keeps\n"
         "Stew,beef,4,60,none,keeps 3 days\nStew,onion,serves 6,60,,keeps 9 days\n",
         _ok({"recipes": [{"id": "stew", "title": "Stew", "servings": 4, "minutes": 60, "tags": [], "contains": [],
                           "ingredients": [{"item": "beef"}, {"item": "onion"}],
                           "steps": ["Keeps 3 days in the fridge."]}]},
             _f(2, "servings", "csv.conflict"), _f(2, "keeps", "range")), {}),
        ("planner-fraction-and-orphan-quantity", "planner",
         "recipe,ingredient,quantity,unit,contains\nSalad,cucumber,1/2,,none\nSalad,,2,cups,\nSalad,feta,1.5,,milk\n",
         _ok({"recipes": [{"id": "salad", "title": "Salad", "tags": [], "contains": ["milk"],
                           "ingredients": [{"item": "cucumber"}, {"item": "feta"}], "steps": []}]},
             _f(1, "quantity", "unparsed"), _f(1, "steps", "steps_missing"), _f(2, "ingredient", "csv.ingredient"),
             _f(3, "quantity", "unparsed")), {}),
    ]


def cases() -> list[dict]:
    out, names = [], set()
    for name, job, text, expect, options in _case_list():
        if name in names:
            raise AssertionError(f"duplicate case name {name}")
        names.add(name)
        got = import_csv(job, text)
        if options.get("flags_only"):
            if got["flags"] != expect["flags"] or got["review_required"] is not True:
                raise AssertionError(f"{name}: flags {got['flags']!r}, expected {expect['flags']!r}")
            head = "week,session,exercise\n"
            times = (len(text) - len(head)) // len(_ROW)
            if head + _ROW * times != text:
                raise AssertionError(f"{name}: not a generated file")
            # The file itself is not shipped (it would add 262 KB): the twin builds it as head + row * times.
            out.append({"name": name, "job": job, "csv_repeat": {"head": head, "row": _ROW, "times": times},
                        "expect": {"flags": expect["flags"]}, "compare": "flags"})
            continue
        if got != expect:
            raise AssertionError(f"{name}: import_csv gave {got!r}, expected {expect!r}")
        out.append({"name": name, "job": job, "csv": text, "expect": expect})
    return out
