"""Domain phrase parsers for the template editors (SNX-09): "3 sets of 8, rest 90 seconds", "serves 4".

This module is the reference; the portal's TypeScript twin (cloud ph16) must give the same result for every
line of `spec/vectors/domain-parse-v1.json`. The algorithm below is the twin's spec, so every rule is explicit.

API
  parse(kind, text) -> dict      kind is one of KINDS; any other kind raises ValueError.
  cases() -> list[dict]          hand-written vector lines {name, kind, text, expect}; raises AssertionError
                                 if parse() disagrees with one.

Result
  The parsed object (see "Kinds"), or {"raw": text, "flag": "unparsed"} when no pattern matches the whole
  phrase (also: text not a str, empty, or longer than MAX_LEN code points), or {"raw": text, "flag": "range"}
  when a pattern matches but a number is outside its range. `raw` is the caller's original text, unchanged.
  The parser never guesses: a phrase is either matched in full by one pattern, or flagged.

Step 1, normalise (in this order)
  1. Unicode NFKC (Python `unicodedata`, Unicode 16.0 at the time of writing). This folds full-width
     digits and letters (U+FF10-FF19, U+FF41-FF5A) to ASCII, NBSP U+00A0 and NARROW NBSP U+202F to U+0020,
     mathematical digits (U+1D7CE-1D7FF) to ASCII, superscript/subscript digits ("³", "₈") to ASCII digits
     (so "³x⁸" parses as "3x8"), and composes decomposed Vietnamese ("phu" + U+0301 + "t" -> "phút").
     Digits of other scripts (Arabic-Indic U+0660-0669, Devanagari, ...) are NOT folded, so they stay
     letters of a word and the phrase is unparsed.
  2. Unicode default lowercase (Python str.lower, JS String.prototype.toLowerCase without locale).
  3. Replace every U+00D7 MULTIPLICATION SIGN with "x".
  4. Replace every run of U+0020, U+0009, U+000A, U+000D with one U+0020, then drop U+0020 at both ends.
  MAX_LEN (200 code points) is checked on the original text before step 1. Every length in this module is in
  Unicode code points, never UTF-16 units: an astral character (U+10000 and above, e.g. U+1D7D1) counts 1, so
  the twin counts with `[...text].length` (or a for-of loop), not `text.length`; a lone surrogate counts 1.

Step 2, tokens (scan the normalised string left to right, by code point)
  - a maximal run of ASCII digits "0"-"9"         -> number token (kept as its digit string)
  - U+0020                                        -> separates tokens, produces nothing
  - one of , ; : - . /                            -> a punctuation token of that one character
  - a maximal run of any other code points        -> word token
  So "3x8" is [3, "x", 8], "90s" is [90, "s"], "1:30" is [1, ":", 30], "1.5" is [1, ".", 5] (no pattern has
  ".", so decimals are unparsed; "1,5" likewise matches nothing), "+3" is ["+", 3] (unparsed).

Step 3, numbers
  A number token is an integer in base 10. A token with a leading zero ("03", "00") is unparsed, except the
  single digit "0" and the clock seconds below. A token longer than 9 digits counts as out of range.
  Clock form m:ss: ss must be exactly two digits ("1:05" = 65 s; "1:5" is unparsed); ss > 59 is out of range.

Step 4, patterns. A pattern must match the whole token list. Patterns are tried in the order listed; the
first one that matches decides (then its numbers are checked: leading zero -> unparsed, out of range -> range).
`[x]` is optional, `a|b` is a choice of words, N is a number token.

  Word sets
    SET   set sets hiệp                    REP  rep reps lần                  X    x
    SEC   s sec secs second seconds giây   MIN  min mins minute minutes phút
    HOUR  h hr hrs hour hours giờ          REST rest nghỉ                     DAY  day days ngày
    SERVU serving servings portion portions people person người phần suất
    FRIDGE  "in [the] fridge|refrigerator" | "trong tủ lạnh"
  REPSPEC  = N "-" N [REP]  (reps "lo-hi", lo < hi)  |  N SEC (reps "<n> seconds")  |  N [REP] (reps "<n>")
  RESTVAL  = N MIN (n*60)  |  N ":" SS (n*60+ss)  |  N [SEC] (n)
  TAIL     = [ "," | ";" ] REST [":"] RESTVAL

  exercise  -> keys of a fidune.program.v1 exercise; reps is always a string.
    N SET "of" REPSPEC [TAIL]  |  N SET [X] REPSPEC [TAIL]  |  N X REPSPEC [TAIL]
                                         -> {sets, reps[, rest_seconds]}
    N MIN                                -> {minutes}
    N HOUR                               -> {minutes: n*60}
    N SEC                                -> {reps: "<n> seconds"}
  rest      -> {rest_seconds}:   REST [":"] RESTVAL  |  RESTVAL REST  |  RESTVAL   (bare "90" = 90 seconds)
  duration  -> N MIN -> {minutes}  |  N HOUR -> {minutes: n*60}  |  N SEC -> {seconds}
  servings  -> {servings}:  serves|serve N [SERVU]  |  makes N [SERVU]  |  for N [SERVU]  |  cho N [SERVU]
                            |  N SERVU  |  N (bare)
  keeps     -> {step: "Keeps <n> days in the fridge."} ("Keeps 1 day in the fridge." for 1):
                 keeps|keep [for] N DAY [FRIDGE]  |  N DAY FRIDGE  |  fridge [":"] N DAY
                 |  giữ [được] N DAY [FRIDGE]  |  để tủ lạnh N DAY  |  tủ lạnh N DAY
               Lead decision: fridge days live in the recipe text (a step), not in a field.

  Ranges (inclusive): sets 1..20; reps 1..500 (each end of a range, and lo < hi); rep seconds 1..3600;
  rest 0..3600 (after the minute/clock conversion); minutes 1..600 (after hours*60); seconds 1..3600;
  servings 1..100; fridge days 1..4 (food safety, coordinator decision 2026-12-20: never more than 4 days in
  the fridge; "keeps 5 days" is flagged "range").

Key order of a result (matters for canonical JSON): sets, reps, rest_seconds; minutes; seconds; servings; step.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Iterator

KINDS = ("exercise", "rest", "duration", "servings", "keeps")
MAX_LEN = 200
MAX_FRIDGE_DAYS = 4  # food safety (review 2026-12-20 M4)
BIG = 1_000_000_000  # stands for any number token of more than 9 digits: outside every range

_PUNCT = frozenset(",;:-./")
_SPACES = frozenset(" \t\n\r")

SET = frozenset({"set", "sets", "hiệp"})
REP = frozenset({"rep", "reps", "lần"})
X = frozenset({"x"})
SEC = frozenset({"s", "sec", "secs", "second", "seconds", "giây"})
MIN = frozenset({"min", "mins", "minute", "minutes", "phút"})
HOUR = frozenset({"h", "hr", "hrs", "hour", "hours", "giờ"})
REST = frozenset({"rest", "nghỉ"})
DAY = frozenset({"day", "days", "ngày"})
SERVU = frozenset({"serving", "servings", "portion", "portions", "people", "person", "người", "phần", "suất"})


class _Range(Exception):
    pass


class _Unparsed(Exception):
    pass


# ---- normalise and tokenise ------------------------------------------------------------------------------

def normalise(text: str) -> str:
    s = unicodedata.normalize("NFKC", text).lower().replace("\u00d7", "x")
    out: list[str] = []
    space = False
    for ch in s:
        if ch in _SPACES:
            space = True
            continue
        if space and out:
            out.append(" ")
        space = False
        out.append(ch)
    return "".join(out)


def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def tokens(s: str) -> list[tuple[str, str]]:
    """("n", digits) | ("p", one punctuation char) | ("w", word)."""
    out: list[tuple[str, str]] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
        elif _is_digit(ch):
            j = i
            while j < n and _is_digit(s[j]):
                j += 1
            out.append(("n", s[i:j]))
            i = j
        elif ch in _PUNCT:
            out.append(("p", ch))
            i += 1
        else:
            j = i
            while j < n and s[j] != " " and not _is_digit(s[j]) and s[j] not in _PUNCT:
                j += 1
            out.append(("w", s[i:j]))
            i = j
    return out


# ---- a tiny backtracking matcher -------------------------------------------------------------------------
# Elements: ("N", name) number; ("S2", name) two-digit clock seconds; ("W", words); ("P", char);
# ("OPT", seq); ("ALT", [seq, ...]).

def _w(*words: str) -> tuple:
    return ("W", frozenset(words))


def _opt(*seq: tuple) -> tuple:
    return ("OPT", list(seq))


def _alt(*seqs: list) -> tuple:
    return ("ALT", list(seqs))


def _match(seq: list, toks: list, i: int, caps: dict) -> Iterator[tuple[int, dict]]:
    if not seq:
        yield i, caps
        return
    head, rest = seq[0], seq[1:]
    kind = head[0]
    if kind == "OPT":
        for j, c in _match(head[1], toks, i, caps):
            yield from _match(rest, toks, j, c)
        yield from _match(rest, toks, i, caps)
        return
    if kind == "ALT":
        for alt in head[1]:
            for j, c in _match(alt, toks, i, caps):
                yield from _match(rest, toks, j, c)
        return
    if i >= len(toks):
        return
    t, v = toks[i]
    if kind == "N" and t == "n":
        yield from _match(rest, toks, i + 1, {**caps, head[1]: v})
    elif kind == "S2" and t == "n" and len(v) == 2:
        yield from _match(rest, toks, i + 1, {**caps, head[1]: v})
    elif kind == "W" and t == "w" and v in head[1]:
        yield from _match(rest, toks, i + 1, caps)
    elif kind == "P" and t == "p" and v == head[1]:
        yield from _match(rest, toks, i + 1, caps)


def _full(seq: list, toks: list) -> dict | None:
    for j, caps in _match(seq, toks, 0, {}):
        if j == len(toks):
            return caps
    return None


# ---- numbers ---------------------------------------------------------------------------------------------

def _int(digits: str) -> int:
    if len(digits) > 1 and digits[0] == "0":
        raise _Unparsed
    if len(digits) > 9:
        return BIG
    v = 0
    for ch in digits:
        v = v * 10 + (ord(ch) - 48)
    return v


def _ranged(v: int, lo: int, hi: int) -> int:
    if not lo <= v <= hi:
        raise _Range
    return v


def _check_all(caps: dict) -> None:
    """Leading zeros make the whole phrase unparsed, whatever else is out of range."""
    for k, v in caps.items():
        if k != "rest_cs":
            _int(v)


# ---- patterns --------------------------------------------------------------------------------------------

_REPSPEC = _alt([("N", "reps_lo"), ("P", "-"), ("N", "reps_hi"), _opt(("W", REP))],
                [("N", "reps_secs"), ("W", SEC)],
                [("N", "reps"), _opt(("W", REP))])
_RESTVAL = _alt([("N", "rest_min"), ("W", MIN)],
                [("N", "rest_cm"), ("P", ":"), ("S2", "rest_cs")],
                [("N", "rest_s"), _opt(("W", SEC))])
_TAIL = _opt(_opt(_alt([("P", ",")], [("P", ";")])), ("W", REST), _opt(("P", ":")), _RESTVAL)

_EXERCISE = [
    [("N", "sets"), ("W", SET), _w("of"), _REPSPEC, _TAIL],
    [("N", "sets"), ("W", SET), _opt(("W", X)), _REPSPEC, _TAIL],
    [("N", "sets"), ("W", X), _REPSPEC, _TAIL],
    [("N", "minutes"), ("W", MIN)],
    [("N", "hours"), ("W", HOUR)],
    [("N", "reps_secs"), ("W", SEC)],
]
_REST = [
    [("W", REST), _opt(("P", ":")), _RESTVAL],
    [_RESTVAL, ("W", REST)],
    [_RESTVAL],
]
_DURATION = [
    [("N", "minutes"), ("W", MIN)],
    [("N", "hours"), ("W", HOUR)],
    [("N", "seconds"), ("W", SEC)],
]
_FRIDGE = _alt([_w("in"), _opt(_w("the")), _w("fridge", "refrigerator")],
               [_w("trong"), _w("tủ"), _w("lạnh")])
_SERVINGS = [
    [_w("serves", "serve"), ("N", "servings"), _opt(("W", SERVU))],
    [_w("makes"), ("N", "servings"), _opt(("W", SERVU))],
    [_w("for"), ("N", "servings"), _opt(("W", SERVU))],
    [_w("cho"), ("N", "servings"), _opt(("W", SERVU))],
    [("N", "servings"), ("W", SERVU)],
    [("N", "servings")],
]
_KEEPS = [
    [_w("keeps", "keep"), _opt(_w("for")), ("N", "days"), ("W", DAY), _opt(_FRIDGE)],
    [("N", "days"), ("W", DAY), _FRIDGE],
    [_w("fridge"), _opt(("P", ":")), ("N", "days"), ("W", DAY)],
    [_w("giữ"), _opt(_w("được")), ("N", "days"), ("W", DAY), _opt(_FRIDGE)],
    [_w("để"), _w("tủ"), _w("lạnh"), ("N", "days"), ("W", DAY)],
    [_w("tủ"), _w("lạnh"), ("N", "days"), ("W", DAY)],
]
_PATTERNS = {"exercise": _EXERCISE, "rest": _REST, "duration": _DURATION, "servings": _SERVINGS,
             "keeps": _KEEPS}


def _rest_seconds(c: dict) -> int | None:
    if "rest_min" in c:
        return _ranged(_int(c["rest_min"]) * 60, 0, 3600)
    if "rest_cm" in c:
        ss = int(c["rest_cs"])  # exactly two ASCII digits, checked by the matcher
        if ss > 59:
            raise _Range
        return _ranged(_int(c["rest_cm"]) * 60 + ss, 0, 3600)
    if "rest_s" in c:
        return _ranged(_int(c["rest_s"]), 0, 3600)
    return None


def _build(kind: str, c: dict) -> dict:
    _check_all(c)
    if kind == "exercise":
        if "sets" in c:
            out: dict[str, Any] = {"sets": _ranged(_int(c["sets"]), 1, 20)}
            if "reps_lo" in c:
                lo, hi = _ranged(_int(c["reps_lo"]), 1, 500), _ranged(_int(c["reps_hi"]), 1, 500)
                if lo >= hi:
                    raise _Range
                out["reps"] = f"{lo}-{hi}"
            elif "reps_secs" in c:
                out["reps"] = f"{_ranged(_int(c['reps_secs']), 1, 3600)} seconds"
            else:
                out["reps"] = str(_ranged(_int(c["reps"]), 1, 500))
            rest = _rest_seconds(c)
            if rest is not None:
                out["rest_seconds"] = rest
            return out
        if "minutes" in c:
            return {"minutes": _ranged(_int(c["minutes"]), 1, 600)}
        if "hours" in c:
            return {"minutes": _ranged(_int(c["hours"]) * 60, 1, 600)}
        return {"reps": f"{_ranged(_int(c['reps_secs']), 1, 3600)} seconds"}
    if kind == "rest":
        return {"rest_seconds": _rest_seconds(c)}
    if kind == "duration":
        if "minutes" in c:
            return {"minutes": _ranged(_int(c["minutes"]), 1, 600)}
        if "hours" in c:
            return {"minutes": _ranged(_int(c["hours"]) * 60, 1, 600)}
        return {"seconds": _ranged(_int(c["seconds"]), 1, 3600)}
    if kind == "servings":
        return {"servings": _ranged(_int(c["servings"]), 1, 100)}
    days = _ranged(_int(c["days"]), 1, MAX_FRIDGE_DAYS)
    return {"step": f"Keeps {days} {'day' if days == 1 else 'days'} in the fridge."}


def parse(kind: str, text: Any) -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; expected one of {', '.join(KINDS)}")
    if not isinstance(text, str) or len(text) > MAX_LEN:
        return {"raw": text, "flag": "unparsed"}
    toks = tokens(normalise(text))
    if not toks:
        return {"raw": text, "flag": "unparsed"}
    for pattern in _PATTERNS[kind]:
        caps = _full(pattern, toks)
        if caps is None:
            continue
        try:
            return _build(kind, caps)
        except _Unparsed:
            return {"raw": text, "flag": "unparsed"}
        except _Range:
            return {"raw": text, "flag": "range"}
    return {"raw": text, "flag": "unparsed"}


# ---- vectors ---------------------------------------------------------------------------------------------

def _u(text: str) -> dict:
    return {"raw": text, "flag": "unparsed"}


def _r(text: str) -> dict:
    return {"raw": text, "flag": "range"}


def _case_list() -> list[tuple[str, str, Any, dict]]:
    """(name, kind, text, expect), every expectation written by hand."""
    fw3, fw8 = "\uff13", "\uff18"  # full-width 3 and 8
    bold3x8 = "\U0001d7d1x\U0001d7d6"  # astral (math bold) digits: 3 code points, 5 UTF-16 units
    return [
        # exercise: sets x reps
        ("ex-sets-of", "exercise", "3 sets of 8", {"sets": 3, "reps": "8"}),
        ("ex-sets-of-rest-s", "exercise", "3 sets of 8, rest 90 s", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-sets-of-rest-seconds", "exercise", "3 sets of 8, rest 90 seconds",
         {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-3x8", "exercise", "3x8", {"sets": 3, "reps": "8"}),
        ("ex-3-x-8-range", "exercise", "3 x 8-10", {"sets": 3, "reps": "8-10"}),
        ("ex-sets-of-reps", "exercise", "3 sets of 8 reps", {"sets": 3, "reps": "8"}),
        ("ex-seconds-reps", "exercise", "8 x 60 seconds", {"sets": 8, "reps": "60 seconds"}),
        ("ex-seconds-reps-rest", "exercise", "8 x 60 s, rest 90 s", {"sets": 8, "reps": "60 seconds", "rest_seconds": 90}),
        ("ex-rest-no-comma", "exercise", "3x8 rest 90 seconds", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-rest-min", "exercise", "5 x 5, rest 1 min", {"sets": 5, "reps": "5", "rest_seconds": 60}),
        ("ex-rest-clock", "exercise", "4x6 rest 1:30", {"sets": 4, "reps": "6", "rest_seconds": 90}),
        ("ex-rest-clock-05", "exercise", "4x6; rest: 1:05", {"sets": 4, "reps": "6", "rest_seconds": 65}),
        ("ex-rest-bare", "exercise", "3x12, rest 45", {"sets": 3, "reps": "12", "rest_seconds": 45}),
        ("ex-rest-zero", "exercise", "2x10 rest 0", {"sets": 2, "reps": "10", "rest_seconds": 0}),
        ("ex-times-sign", "exercise", "3 \u00d7 8", {"sets": 3, "reps": "8"}),
        ("ex-uppercase", "exercise", "3 SETS OF 8, REST 90 SECONDS", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-extra-spaces", "exercise", "  3   sets\tof\n8 ,  rest   90  s  ",
         {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-vi-hiep-lan", "exercise", "3 hiệp 8 lần", {"sets": 3, "reps": "8"}),
        ("ex-vi-hiep-x", "exercise", "3 hiệp x 8", {"sets": 3, "reps": "8"}),
        ("ex-vi-rest-giay", "exercise", "3 hiệp 8 lần, nghỉ 90 giây", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-vi-rest-phut", "exercise", "4 hiệp x 10, nghỉ 1 phút", {"sets": 4, "reps": "10", "rest_seconds": 60}),
        ("ex-vi-decomposed", "exercise", "3 hie\u0323\u0302p 8 la\u0302\u0300n, nghi\u0309 2 phu\u0301t",
         {"sets": 3, "reps": "8", "rest_seconds": 120}),
        ("ex-vi-uppercase", "exercise", "3 HIỆP 8 LẦN, NGHỈ 90 GIÂY", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-minutes", "exercise", "5 min", {"minutes": 5}),
        ("ex-minutes-word", "exercise", "5 minutes", {"minutes": 5}),
        ("ex-minutes-vi", "exercise", "5 phút", {"minutes": 5}),
        ("ex-hour", "exercise", "1 hour", {"minutes": 60}),
        ("ex-seconds-alone", "exercise", "60 seconds", {"reps": "60 seconds"}),
        ("ex-s-alone", "exercise", "60 s", {"reps": "60 seconds"}),
        ("ex-giay-alone", "exercise", "60 giây", {"reps": "60 seconds"}),
        ("ex-full-width", "exercise", f"{fw3}\uff58{fw8}", {"sets": 3, "reps": "8"}),
        ("ex-nbsp-unit", "exercise", "5\u00a0min", {"minutes": 5}),
        ("ex-narrow-nbsp-rest", "exercise", "3x8, rest 90\u202fs", {"sets": 3, "reps": "8", "rest_seconds": 90}),
        ("ex-superscript", "exercise", "\u00b3x\u2078", {"sets": 3, "reps": "8"}),
        ("ex-math-bold-digit", "exercise", "\U0001d7d1x\U0001d7d6", {"sets": 3, "reps": "8"}),
        ("ex-arabic-indic", "exercise", "\u0663x\u0668", _u("\u0663x\u0668")),
        ("ex-decimal-min", "exercise", "1.5 min", _u("1.5 min")),
        ("ex-decimal-comma-min", "exercise", "1,5 min", _u("1,5 min")),
        ("ex-plus-sign", "exercise", "+3x8", _u("+3x8")),
        ("ex-leading-zero", "exercise", "03x8", _u("03x8")),
        ("ex-clock-one-digit", "exercise", "3x8 rest 1:5", _u("3x8 rest 1:5")),
        ("ex-words-only", "exercise", "a few sets until tired", _u("a few sets until tired")),
        ("ex-trailing-junk", "exercise", "3x8 slowly", _u("3x8 slowly")),
        ("ex-minutes-then-rest", "exercise", "5 min, rest 1 min", _u("5 min, rest 1 min")),
        ("ex-empty", "exercise", "", _u("")),
        ("ex-spaces-only", "exercise", " \t\n ", _u(" \t\n ")),
        ("ex-not-a-string", "exercise", 38, _u(38)),
        ("ex-sets-range", "exercise", "21 sets of 8", _r("21 sets of 8")),
        ("ex-zero-sets", "exercise", "0x8", _r("0x8")),
        ("ex-reps-range", "exercise", "3x501", _r("3x501")),
        ("ex-reps-range-reversed", "exercise", "3 x 10-8", _r("3 x 10-8")),
        ("ex-reps-range-equal", "exercise", "3 x 8-8", _r("3 x 8-8")),
        ("ex-rest-range", "exercise", "3x8 rest 3601", _r("3x8 rest 3601")),
        ("ex-rest-clock-60", "exercise", "3x8 rest 1:60", _r("3x8 rest 1:60")),
        ("ex-minutes-range", "exercise", "601 min", _r("601 min")),
        ("ex-ten-digits", "exercise", "3x1234567890", _r("3x1234567890")),
        # MAX_LEN counts code points: 200 code points (202 UTF-16 units) parse, 201 do not
        ("ex-max-len-astral", "exercise", bold3x8 + " " * 197, {"sets": 3, "reps": "8"}),
        ("ex-over-max-len-astral", "exercise", bold3x8 + " " * 198, _u(bold3x8 + " " * 198)),
        ("ex-max-len-ascii", "exercise", "3x8" + " " * 197, {"sets": 3, "reps": "8"}),
        ("ex-over-max-len-ascii", "exercise", "3x8" + " " * 198, _u("3x8" + " " * 198)),
        # rest
        ("rest-word-first", "rest", "rest 90 s", {"rest_seconds": 90}),
        ("rest-word-last", "rest", "90 s rest", {"rest_seconds": 90}),
        ("rest-vi-phut", "rest", "nghỉ 2 phút", {"rest_seconds": 120}),
        ("rest-clock", "rest", "1:30", {"rest_seconds": 90}),
        ("rest-bare", "rest", "90", {"rest_seconds": 90}),
        ("rest-bare-zero", "rest", "0", {"rest_seconds": 0}),
        ("rest-seconds-unit", "rest", "45 seconds", {"rest_seconds": 45}),
        ("rest-vi-decomposed", "rest", "nghi\u0309 90 gia\u0302y", {"rest_seconds": 90}),
        ("rest-range", "rest", "61 min", _r("61 min")),
        ("rest-decimal", "rest", "1.5 min", _u("1.5 min")),
        ("rest-hours", "rest", "1 h", _u("1 h")),
        # duration
        ("dur-min", "duration", "20 min", {"minutes": 20}),
        ("dur-hour", "duration", "1 h", {"minutes": 60}),
        ("dur-hours-word", "duration", "2 hours", {"minutes": 120}),
        ("dur-gio", "duration", "1 giờ", {"minutes": 60}),
        ("dur-seconds", "duration", "30 seconds", {"seconds": 30}),
        ("dur-nbsp", "duration", "30\u00a0s", {"seconds": 30}),
        ("dur-hours-range", "duration", "11 hours", _r("11 hours")),
        ("dur-zero", "duration", "0 min", _r("0 min")),
        ("dur-no-unit", "duration", "20", _u("20")),
        # servings
        ("srv-serves", "servings", "serves 4", {"servings": 4}),
        ("srv-n-servings", "servings", "4 servings", {"servings": 4}),
        ("srv-portions", "servings", "4 portions", {"servings": 4}),
        ("srv-for", "servings", "for 4", {"servings": 4}),
        ("srv-for-people", "servings", "For 6 people", {"servings": 6}),
        ("srv-makes", "servings", "makes 4 portions", {"servings": 4}),
        ("srv-vi-cho-nguoi", "servings", "cho 4 người", {"servings": 4}),
        ("srv-vi-nguoi", "servings", "4 người", {"servings": 4}),
        ("srv-vi-phan", "servings", "4 phần", {"servings": 4}),
        ("srv-vi-suat", "servings", "4 suất", {"servings": 4}),
        ("srv-bare", "servings", "4", {"servings": 4}),
        ("srv-full-width", "servings", f"serves {fw8}", {"servings": 8}),
        ("srv-range-zero", "servings", "serves 0", _r("serves 0")),
        ("srv-range-high", "servings", "serves 101", _r("serves 101")),
        ("srv-fraction", "servings", "serves 1/2", _u("serves 1/2")),
        ("srv-words", "servings", "a family", _u("a family")),
        # keeps
        ("keeps-days", "keeps", "keeps 3 days", {"step": "Keeps 3 days in the fridge."}),
        ("keeps-one-day", "keeps", "Keeps 1 day", {"step": "Keeps 1 day in the fridge."}),
        ("keeps-in-the-fridge", "keeps", "3 days in the fridge", {"step": "Keeps 3 days in the fridge."}),
        ("keeps-fridge-first", "keeps", "fridge 3 days", {"step": "Keeps 3 days in the fridge."}),
        ("keeps-vi-giu-duoc", "keeps", "giữ được 3 ngày", {"step": "Keeps 3 days in the fridge."}),
        ("keeps-vi-tu-lanh", "keeps", "để tủ lạnh 3 ngày", {"step": "Keeps 3 days in the fridge."}),
        ("keeps-vi-decomposed", "keeps", "giư\u0303 đu\u031bo\u031b\u0323c 4 nga\u0300y",
         {"step": "Keeps 4 days in the fridge."}),
        ("keeps-four", "keeps", "keeps 4 days in the fridge", {"step": "Keeps 4 days in the fridge."}),
        ("keeps-five-range", "keeps", "keeps 5 days", _r("keeps 5 days")),
        ("keeps-seven-range", "keeps", "keeps 7 days in the fridge", _r("keeps 7 days in the fridge")),
        ("keeps-vi-five-range", "keeps", "gi\u1eef \u0111\u01b0\u1ee3c 5 ng\u00e0y", _r("gi\u1eef \u0111\u01b0\u1ee3c 5 ng\u00e0y")),
        ("keeps-eight-range", "keeps", "keeps 8 days", _r("keeps 8 days")),
        ("keeps-zero-range", "keeps", "keeps 0 days", _r("keeps 0 days")),
        ("keeps-days-alone", "keeps", "3 days", _u("3 days")),
        ("keeps-decimal", "keeps", "keeps 2.5 days", _u("keeps 2.5 days")),
    ]


def cases() -> list[dict]:
    out, names = [], set()
    for name, kind, text, expect in _case_list():
        if name in names:
            raise AssertionError(f"duplicate case name {name}")
        names.add(name)
        got = parse(kind, text)
        if got != expect:
            raise AssertionError(f"{name}: parse({kind!r}, {text!r}) = {got!r}, expected {expect!r}")
        out.append({"name": name, "kind": kind, "text": text, "expect": expect})
    return out
