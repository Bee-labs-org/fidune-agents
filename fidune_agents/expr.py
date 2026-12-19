"""Reference evaluator for the expressions in `fidune.experience.v1` packages (spec/EXPRESSIONS.md, SPC-05).

    validate(expr)        -> ["[SPC-05.expr] ...", ...]   empty = valid
    evaluate(expr, model) -> value, or None on any error
    run(expr, model, budget=None, checked=False)
                          -> (value, None) or (None, error code); raises BudgetExceeded when `budget` runs out
    walk(expr)            -> the JSON Pointers the expression reads (`var`), in order, once each (iterative)

Pure and deterministic: stdlib only, no clock, no I/O. `validate` stops descending past the depth limit and `walk`
is iterative, so a hostile expression of any depth never exhausts the Python stack; `_ev` only runs on validated
expressions (depth <= 16). `now` and `today`
come from the model (`/now`, `/today`). The Swift (app) and TypeScript (cloud) ports must give the same answers
on spec/vectors/expr-v1.json (`python3 -m fidune_agents vectors --out` writes it from this module).
"""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Context, Decimal
from typing import Any

MAX_DEPTH = 16
MAX_NODES = 256
MAX_EXPRESSIONS = 128  # per package; counted by the package validator (phase 03)
MAX_LIST = 500
MAX_STRING = 280
MAX_NUMBER = 1e15
MAX_DP = 6
FIRST_DAY, LAST_DAY = date(1900, 1, 1), date(2199, 12, 31)

# Pointer roots the runtime supplies (spec/FORMAT.md "Model pointers"); `/shared/*` names are frozen.
ROOTS = ("data", "formulas", "content", "dataset", "shared", "now", "today", "joined", "step")
SHARED = ("best", "rank", "board", "checkins", "votes")  # votes: W2-09, the poll template (vote service)
# Shared values whose inside may be read (`/shared/board/rows/0/alias`); the others are read whole.
SHARED_OBJECTS = ("board", "votes")
VOTES_KEYS = ("counts", "total", "mine")

# op -> (fewest arguments, most arguments or None for no upper bound)
ARITY = {
    "var": (1, 2),
    "+": (2, None), "-": (1, 2), "*": (2, None), "/": (2, 2), "%": (2, 2),
    "min": (1, None), "max": (1, None), "abs": (1, 1), "floor": (1, 1), "ceil": (1, 1), "round": (1, 2),
    "==": (2, 2), "!=": (2, 2), "<": (2, 2), "<=": (2, 2), ">": (2, 2), ">=": (2, 2),
    "and": (2, None), "or": (2, None), "not": (1, 1), "if": (3, None),
    "in": (2, 2), "count": (1, 1), "sum": (1, 1),
    "days_between": (2, 2), "add_days": (2, 2), "weekday": (1, 1),
    "concat": (1, None),
}
ERRORS = ("type", "div_zero", "range", "date", "arg", "invalid")

_SEGMENT = re.compile(r"(?:[^~/]|~[01])+")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INDEX = re.compile(r"0|[1-9][0-9]*")
_CTX = Context(prec=400)  # enough for the exact value of any finite double


def _isnum(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def in_range(v: Any, limit: int = 10**15) -> bool:
    """A number that is finite with |v| <= limit, checked without converting a huge integer to a float
    (`math.isfinite(10**400)` raises OverflowError)."""
    if isinstance(v, int):
        return -limit <= v <= limit
    return math.isfinite(v) and abs(v) <= limit


def text_ok(s: str) -> bool:
    """Valid Unicode text: no lone surrogate (U+D800..U+DFFF), which JSON's \\uD800 escape can smuggle into a
    Python str but which no UTF-8 encoder, Swift String or well-formed JS string can hold."""
    return not any("\ud800" <= ch <= "\udfff" for ch in s)


# ---------------------------------------------------------------- validate


def pointer_ok(p: Any) -> bool:
    """A `var` pointer: RFC 6901, starting at one of ROOTS; `/shared/<name>` uses a frozen name."""
    if not isinstance(p, str) or len(p) > MAX_STRING or not p.startswith("/"):
        return False
    segs = p[1:].split("/")
    if not all(_SEGMENT.fullmatch(s) for s in segs) or segs[0] not in ROOTS:
        return False
    root = segs[0]
    if root in ("now", "today", "joined", "step"):
        return len(segs) == 1
    if root in ("data", "formulas"):
        return len(segs) >= 2
    if root == "shared":
        if len(segs) < 2 or segs[1] not in SHARED:
            return False
        if segs[1] == "votes":  # {counts, total, mine}: counts may be indexed, the others are read whole
            return len(segs) == 2 or (segs[2] in VOTES_KEYS and (len(segs) == 3 or (
                segs[2] == "counts" and len(segs) == 4 and bool(_INDEX.fullmatch(segs[3])))))
        return segs[1] in SHARED_OBJECTS or len(segs) == 2
    return True


def validate(expr: Any) -> list[str]:
    """Static checks: shape, op allowlist, arity, pointers, literals, depth and node budgets."""
    errors: list[str] = []
    nodes = [0]

    def err(rule: str, msg: str) -> None:
        line = f"[{rule}] {msg}"
        if line not in errors:
            errors.append(line)

    def check(e: Any, depth: int, path: str, top: bool = False) -> None:
        nodes[0] += 1
        if nodes[0] > MAX_NODES:
            return
        if depth > MAX_DEPTH:
            err("SPC-05.expr", f"deeper than {MAX_DEPTH} levels")
            return
        if e is None or isinstance(e, bool):
            return
        if _isnum(e):
            if not in_range(e):
                err("SPC-05.number", f"{path}: number outside -1e15..1e15")
            return
        if isinstance(e, str):
            if len(e) > MAX_STRING:
                err("SPC-05.expr", f"{path}: string longer than {MAX_STRING} characters")
            if not text_ok(e):
                err("SPC-05.expr", f"{path}: string holds a lone surrogate (not Unicode text)")
            return
        if isinstance(e, list):
            if top:
                err("SPC-05.expr", f"{path}: an array is allowed only as an argument")
            if len(e) > MAX_LIST:
                err("SPC-05.expr", f"{path}: array longer than {MAX_LIST} items")
            for i, item in enumerate(e):
                if nodes[0] > MAX_NODES:
                    return
                check(item, depth + 1, f"{path}[{i}]")
            return
        if not isinstance(e, dict) or len(e) != 1:
            err("SPC-05.expr", f"{path}: an operation is an object with exactly one key")
            return
        (op, args), = e.items()
        if not isinstance(op, str):
            err("SPC-05.expr", f"{path}: unknown operation {op!r}")
            return
        if op not in ARITY:
            err("SPC-05.expr", f"{path}: unknown operation {op!r}")
            return
        if not isinstance(args, list):
            err("SPC-05.expr", f"{path}: arguments of {op!r} must be an array")
            return
        lo, hi = ARITY[op]
        if len(args) < lo or (hi is not None and len(args) > hi) or (op == "if" and len(args) % 2 == 0):
            err("SPC-05.expr", f"{path}: wrong number of arguments for {op!r} ({len(args)})")
            return
        if op == "var" and not (pointer_ok(args[0]) and text_ok(args[0])):
            err("SPC-05.pointer", f"{path}: {args[0]!r} is not a known model pointer")
        places = args[1] if op == "round" and len(args) == 2 else 0
        if not isinstance(places, dict) and (isinstance(places, bool) or places not in range(MAX_DP + 1)):
            err("SPC-05.expr", f"{path}: round places must be a whole number 0..{MAX_DP}")
        for i, a in enumerate(args):
            if nodes[0] > MAX_NODES:
                return
            check(a, depth + 1, f"{path}.{op}[{i}]")

    check(expr, 1, "$", top=True)
    if nodes[0] > MAX_NODES:
        err("SPC-05.expr", f"more than {MAX_NODES} nodes")
    return errors


def walk(expr: Any) -> list[str]:
    """The pointers an expression reads, in order of appearance (pre-order), each once. Iterative: safe on an
    expression of any depth, valid or not."""
    out: list[str] = []
    seen: set[str] = set()
    stack = [expr]
    while stack:
        e = stack.pop()
        if isinstance(e, list):
            stack.extend(reversed(e))
        elif isinstance(e, dict) and len(e) == 1:
            (op, args), = e.items()
            if isinstance(args, list):
                if op == "var" and args and isinstance(args[0], str) and args[0] not in seen:
                    seen.add(args[0])
                    out.append(args[0])
                stack.extend(reversed(args))
    return out


# ---------------------------------------------------------------- numbers


class _Fail(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def canon(x: float) -> Decimal:
    """The number's canonical decimal: its exact binary value rounded half away from zero to 12 significant
    digits, but never coarser than a whole number (so every whole number in range stays exact). A non-finite
    number (only a malformed model can hold one) is `range`."""
    if not math.isfinite(x):
        raise _Fail("range")
    d = Decimal(x)
    if not d:
        return Decimal(0)
    return d.quantize(Decimal(1).scaleb(min(d.adjusted() - 11, 0)), rounding=ROUND_HALF_UP, context=_CTX)


def _f(v: Any) -> float:
    """An operand as a double: `type` when not a number; `range` when it has no finite double value."""
    if not _isnum(v):
        raise _Fail("type")
    try:
        x = float(v)
    except OverflowError:
        raise _Fail("range") from None
    if not math.isfinite(x):
        raise _Fail("range")
    return x


def _types(vals: list, kinds: str) -> None:
    """Phase 2 of the error order: every operand's type, left to right (n = number, s = string, l = list)."""
    for v, k in zip(vals, kinds):
        ok = _isnum(v) if k == "n" else isinstance(v, str) if k == "s" else isinstance(v, list)
        if not ok:
            raise _Fail("type")


def _num(x: float | Decimal) -> int | float:
    """Every number an operation returns: finite, |x| <= 1e15, -0 written as 0, whole numbers as integers."""
    x = float(x)
    if not math.isfinite(x) or abs(x) > MAX_NUMBER:
        raise _Fail("range")
    return int(x) if x == int(x) else x


def _eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if _isnum(a) and _isnum(b):
        try:
            return canon(float(a)) == canon(float(b))
        except (OverflowError, _Fail):
            return False  # a number with no finite double value equals nothing
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k]) for k in a)
    if _isnum(a) or _isnum(b):
        return False
    return type(a) is type(b) and a == b


def _order(a: Any, b: Any) -> int:
    if _isnum(a) and _isnum(b):
        x, y = canon(_f(a)), canon(_f(b))
    elif isinstance(a, str) and isinstance(b, str):
        x, y = a, b  # Unicode scalar values, no normalisation (a str holds scalars; never UTF-16 units)
    else:
        raise _Fail("type")
    return (x > y) - (x < y)


def _truthy(v: Any) -> bool:
    if v is None or isinstance(v, bool):
        return bool(v)
    if _isnum(v):
        return v != 0
    if isinstance(v, (str, list)):
        return len(v) > 0
    return True


def _list(v: Any) -> list:
    if not isinstance(v, list):
        raise _Fail("type")
    if len(v) > MAX_LIST:
        raise _Fail("range")
    return v


def _date(v: Any) -> date:
    if not isinstance(v, str):
        raise _Fail("type")
    if not _DATE.fullmatch(v):
        raise _Fail("date")
    try:
        d = date.fromisoformat(v)
    except ValueError:
        raise _Fail("date") from None
    if not FIRST_DAY <= d <= LAST_DAY:
        raise _Fail("date")
    return d


def _whole(v: Any, code: str) -> int:
    if not _isnum(v):
        raise _Fail("type")
    if not in_range(v) or float(v) != int(v):
        raise _Fail(code)
    return int(v)


def _text(v: Any) -> str:
    if isinstance(v, str):
        return v
    if _isnum(v):
        return str(_whole(v, "type"))
    raise _Fail("type")


# ---------------------------------------------------------------- evaluate


def lookup(model: Any, pointer: str) -> Any:
    """RFC 6901 lookup; a missing key or index is null."""
    cur = model
    for seg in pointer[1:].split("/"):
        seg = seg.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and _INDEX.fullmatch(seg) and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return None
    return cur


class BudgetExceeded(Exception):
    """The attempt's evaluation budget ran out (play.py refuses the attempt with code `budget`)."""


class Budget:
    """A count of node evaluations left. Every node `_ev` evaluates costs 1: an operation, a literal, an array
    literal (and then each item it evaluates). `var`'s pointer is not evaluated, so it costs nothing; arguments that
    short-circuiting skips cost nothing."""
    def __init__(self, limit: int):
        self.left = limit

    def spend(self) -> None:
        self.left -= 1
        if self.left < 0:
            raise BudgetExceeded()


def _ev(e: Any, model: Any, b: Budget | None = None) -> Any:
    if b is not None:
        b.spend()
    if isinstance(e, list):
        return [_ev(item, model, b) for item in e]
    if not isinstance(e, dict):
        return e
    (op, args), = e.items()
    ev = lambda a: _ev(a, model, b)  # noqa: E731

    if op == "var":
        v = lookup(model, args[0])
        return ev(args[1]) if v is None and len(args) == 2 else v
    if op == "and":
        return all(_truthy(ev(a)) for a in args)  # all/any stop at the first decisive operand
    if op == "or":
        return any(_truthy(ev(a)) for a in args)
    if op == "not":
        return not _truthy(ev(args[0]))
    if op == "if":
        for i in range(0, len(args) - 1, 2):
            if _truthy(ev(args[i])):
                return ev(args[i + 1])
        return ev(args[-1])

    # Error order (EXPRESSIONS.md "Errors"): 1. every argument is evaluated left to right and the first error wins;
    # 2. operand types, left to right (`type`); 3. operand values, left to right (`range`, `date`, `arg`);
    # 4. the operation itself (`div_zero`) and its result (`range`, `date`).
    vals = [ev(a) for a in args]
    if op in ("==", "!="):
        return _eq(vals[0], vals[1]) == (op == "==")
    if op in ("<", "<=", ">", ">="):
        c = _order(vals[0], vals[1])
        return {"<": c < 0, "<=": c <= 0, ">": c > 0, ">=": c >= 0}[op]
    if op == "in":
        needle, hay = vals
        if isinstance(hay, list):
            return any(_eq(needle, x) for x in _list(hay))
        if isinstance(hay, str) and isinstance(needle, str):
            return needle in hay  # a run of Unicode scalar values, no normalisation
        raise _Fail("type")
    if op == "count":
        return len(_list(vals[0]))
    if op == "sum":
        items = _list(vals[0])
        _types(items, "n" * len(items))
        acc = 0.0
        for x in items:
            acc += _f(x)
        return _num(acc)
    if op == "days_between":
        _types(vals, "ss")
        return (_date(vals[1]) - _date(vals[0])).days
    if op == "add_days":
        _types(vals, "sn")
        d, n = _date(vals[0]), _whole(vals[1], "arg")
        ordinal = d.toordinal() + n
        if not FIRST_DAY.toordinal() <= ordinal <= LAST_DAY.toordinal():
            raise _Fail("date")
        return date.fromordinal(ordinal).isoformat()
    if op == "weekday":
        return _date(vals[0]).isoweekday()
    if op == "concat":
        out = "".join(_text(v) for v in vals)
        if len(out) > MAX_STRING:
            raise _Fail("range")
        return out

    _types(vals, "n" * len(vals))
    xs = [_f(v) for v in vals] if op != "round" else [_f(vals[0])]
    if op == "+":
        acc = xs[0]
        for x in xs[1:]:
            acc += x
        return _num(acc)
    if op == "*":
        acc = xs[0]
        for x in xs[1:]:
            acc *= x
        return _num(acc)
    if op == "-":
        return _num(-xs[0] if len(xs) == 1 else xs[0] - xs[1])
    if op in ("/", "%"):
        if xs[1] == 0:
            raise _Fail("div_zero")
        return _num(xs[0] / xs[1] if op == "/" else math.fmod(xs[0], xs[1]))
    if op == "min":
        return _num(min(xs))
    if op == "max":
        return _num(max(xs))
    if op == "abs":
        return _num(abs(xs[0]))
    if op == "floor":
        return _num(canon(xs[0]).to_integral_value(rounding=ROUND_FLOOR))
    if op == "ceil":
        return _num(canon(xs[0]).to_integral_value(rounding=ROUND_CEILING))
    if op == "round":
        dp = _whole(vals[1], "arg") if len(vals) == 2 else 0
        if not 0 <= dp <= MAX_DP:
            raise _Fail("arg")
        return _num(canon(xs[0]).quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_UP, context=_CTX))
    raise _Fail("invalid")  # unreachable after validate


def run(expr: Any, model: Any, budget: Budget | None = None, checked: bool = False) -> tuple[Any, str | None]:
    """(value, None), or (None, code) with code in ERRORS. Any error anywhere makes the whole result null.
    `checked=True`: the caller validated `expr` already (play.py validates each expression once per package).
    BudgetExceeded is not an expression error: it propagates to the caller."""
    if not checked and validate(expr):
        return None, "invalid"
    try:
        return _ev(expr, model, budget), None
    except _Fail as f:
        return None, f.code


def evaluate(expr: Any, model: Any) -> Any:
    return run(expr, model)[0]
