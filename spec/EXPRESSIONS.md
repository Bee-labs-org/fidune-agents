# Fidune expressions, version 1 (proposed 2026-12-16)

The logic of a `fidune.experience.v1` package ([FORMAT.md](FORMAT.md#fidune-space-experiences-fiduneexperiencev1-proposed-2026-12-16))
is written as expressions: formulas, rule conditions, bindings and the Today block (BRD-STU SPC-05, SUI-03, STD-19).
This file is normative. Three implementations follow it and must agree on every case in
[`vectors/expr-v1.json`](vectors/expr-v1.json): the Python reference `fidune_agents/expr.py`, the app (Swift,
`ExprEval`) and the cloud (TypeScript, `space-expr.ts`).

No loops, no recursion, no user-defined functions, no eval, no randomness, no clock, no I/O. Evaluation is pure:
the same expression and model always give the same result.

## Syntax

An expression is JSON:

| Form | Meaning |
|---|---|
| number, string, `true`/`false`, `null` | A literal |
| `{"<op>": [arg, …]}` | An operation: an object with **exactly one key**, whose value is **always an array** of expressions |
| `[expr, …]` | An array literal, allowed only as an argument (`{"in": ["a", ["a", "b"]]}`), never as the whole expression |

Object literals do not exist: every object is an operation. The operation names are those in the table below;
anything else (`pow`, `random`, `map`, …) is refused. No compatibility with any JSONLogic library is claimed.

## Values

`null`, booleans, numbers, strings, arrays, and objects (only as read from the model, e.g. `/shared/board`).
A date is a string `YYYY-MM-DD`. Booleans are not numbers; strings are never turned into numbers or back
(no implicit coercion).

**Strings** are sequences of Unicode scalar values. `==`, `!=`, `<`, `<=`, `>`, `>=` and `in` compare them scalar by
scalar with **no normalisation**: `"é"` (U+00E9) and `"é"` are different strings, `"e"` is in `"é"`,
and `"￿" < "😀"` (U+FFFF < U+1F600), which a comparison of UTF-16 code units gets wrong (a Swift or JS port
compares `unicodeScalars` / code points, not `String` or UTF-16 order). A string with a lone surrogate is not text:
refused at validation (`SPC-05.expr`, and `SPK-02.schema` anywhere in a package) and in a runtime env.

**Truthiness** (`and`, `or`, `not`, `if`, rule `when`): `null`, `false`, `0` (and `-0`), `""` and `[]` are falsy;
everything else (including objects) is truthy.

## Operations

`n` = number, `s` = string, `d` = date string, `l` = array, `any` = any value. Arity is the number of arguments.

| Op | Arity | Arguments → result | Notes |
|---|---|---|---|
| `var` | 1–2 | pointer, default? → any | Arg 1 is a **string literal** JSON Pointer (below). A missing value or `null` gives the default (evaluated only then), else `null`. The value is returned as it is, with no range check: everything that enters the model is bounded where it enters (moves and rule writes by the field's type and `min`/`max`, `personal`/`shared` by the env checks, defaults and `content`/`dataset` by validation) |
| `+` | ≥ 2 | n… → n | Left to right |
| `-` | 1–2 | n → −n; n, n → n | |
| `*` | ≥ 2 | n… → n | Left to right |
| `/` | 2 | n, n → n | Divisor 0 (or −0) → `div_zero` |
| `%` | 2 | n, n → n | IEEE `fmod`: the result has the sign of the dividend (`-7 % 3 = -1`, `7 % -3 = 1`); divisor 0 → `div_zero` |
| `min`, `max` | ≥ 1 | n… → n | |
| `abs` | 1 | n → n | |
| `floor`, `ceil` | 1 | n → n | On the canonical decimal (below): `floor(4.35 * 100)` is 435 |
| `round` | 1–2 | n, places? → n | Places a whole number 0..6 (default 0; a whole decimal such as `2.0` counts, as a literal and at runtime); half away from zero on the canonical decimal |
| `==`, `!=` | 2 | any, any → bool | Never an error. Numbers compare as canonical decimals; values of different types are not equal (`"1" != 1`, `true != 1`, `null != 0`); arrays and objects compare item by item |
| `<`, `<=`, `>`, `>=` | 2 | n, n or s, s → bool | Numbers as canonical decimals; strings by Unicode scalar value, no normalisation (ISO dates order correctly); anything else → `type` |
| `and`, `or` | ≥ 2 | any… → bool | Short-circuit: stop at the first falsy (`and`) or truthy (`or`) argument; the rest are not evaluated. The result is always a boolean |
| `not` | 1 | any → bool | |
| `if` | odd, ≥ 3 | c1, v1, c2, v2, …, else → any | The value after the first truthy condition, else the last argument; only the chosen branch is evaluated |
| `in` | 2 | any, l → bool; s, s → bool | Array member (with `==`; a list over 500 items → `range`), or substring (a run of scalar values). Anything else → `type` |
| `count` | 1 | l → n | Length |
| `sum` | 1 | l → n | Left to right from 0; every item a number, else `type`; `[]` → 0 |
| `days_between` | 2 | d, d → n | Whole days from the first date to the second (`2026-12-01`, `2026-12-16` → 15) |
| `add_days` | 2 | d, n → d | The count must be a whole number (`arg`) |
| `weekday` | 1 | d → n | ISO weekday, Monday = 1 … Sunday = 7 |
| `concat` | ≥ 1 | (s or whole n)… → s | A number must be whole and within ±1e15; it is written in plain decimal digits (`7`, `-3`, `2.0` → `2`, `-0` → `0`); anything else → `type` |

Every other argument of the wrong type (including `null`) → `type`.

## Pointers

`var` reads the model with an [RFC 6901](https://www.rfc-editor.org/rfc/rfc6901) JSON Pointer: `/` separates
segments, `~1` is `/` and `~0` is `~`. A segment indexes an array only when it is `0` or a number without a
leading zero below the array's length; anything that does not resolve gives `null`.

The pointer must start at one of the runtime's roots (else `SPC-05.pointer`):

| Pointer | Shape |
|---|---|
| `/data/<id>…`, `/formulas/<id>…` | At least one segment after the root |
| `/content…`, `/dataset…` | Any path |
| `/now`, `/today`, `/joined`, `/step` | Exactly that, no child |
| `/shared/best`, `/shared/rank`, `/shared/checkins` | Exactly that |
| `/shared/board…`, `/shared/votes…` | The board (or a poll's votes, W2-09) or a path inside it |

No empty segment, no other `~` escape, at most 280 characters. The pointer is a literal so the validator can list
every pointer an expression reads (`walk`) and check each names a declared field (package rule, FORMAT.md).

## Numbers

All three implementations use IEEE-754 double precision. The spec bans everything that differs between languages:

1. **Arithmetic** is plain double arithmetic, in the order written (`+`, `*`, `sum` left to right). There is no
   integer division; `%` is `fmod`.
2. **Range.** Every number an operation returns must be finite with `|x| ≤ 1e15`, else `range`. A number literal
   outside that range is refused (`SPC-05.number`), judged on its exact value: `1` followed by 400 zeros is refused,
   never converted to infinity first and never a crash. Whole numbers in range are exact. A model value with no
   finite double value (an integer too large for a double, or a non-finite number: only a hand-made model can
   hold one) is `range` as an operand of arithmetic or an ordering, `type` in `concat`, and equal to nothing.
3. **Negative zero.** `-0` equals `0` everywhere, is falsy, and is written `0` (vectors compare numbers by value).
4. **Canonical decimal.** `c(x)` is the exact binary value of `x` rounded **half away from zero** to 12 significant
   digits, but never to fewer than all its integer digits (for `|x| ≥ 1e12` it is `x` rounded to a whole number).
   `floor`, `ceil`, `round` and every number comparison (`==`, `!=`, `<`, `<=`, `>`, `>=`, `in`) work on `c(x)`, so
   `0.1 + 0.2 == 0.3` is true and `0.3 == 0.300000000001` is false.
5. **`round(x, p)`** rounds the decimal `c(x)` half away from zero to `p` places, then reads it back as the nearest
   double: `round(2.5) = 3`, `round(-2.5) = -3`, `round(1.005, 2) = 1.01`, `round(2.675, 2) = 2.68`.
6. **Output.** A result is written as a JSON number in shortest round-trip form (`0.30000000000000004`,
   `0.3333333333333333`); a whole number is written without a fraction.

Hints for the ports (the vectors decide): for `|x| < 1e12`, `c(x)` is JavaScript's `x.toPrecision(12)` (which breaks
an exact tie away from zero); for `|x| ≥ 1e12` it is `sign(x) · Math.round(|x|)`. Swift's `String(format: "%.12g")`
breaks an exact tie to even, so it must not be used alone: `100000000000.5` is a tie at 12 digits and `c` gives
`100000000001`. Do `round`'s second step on the decimal string, not by multiplying by `10^p`.

## Dates

Dates are calendar dates with no time and no time zone: `YYYY-MM-DD` with ASCII digits, a real Gregorian date
(`2024-02-29` yes, `2023-02-29` and `2100-02-29` no) between `1900-01-01` and `2199-12-31`. Anything else, including
an `add_days` result outside that range or a date-time such as `/now`, → `date`; a non-string → `type`. Days are
counted on the calendar, so daylight-saving changes never matter. `/today` is the person's local date, supplied by
the device; the evaluator never reads a clock.

## Errors

An error anywhere stops the evaluation: the whole expression's result is `null` at runtime (never a crash), and the
vectors write `{"error": "<code>"}`. A branch that short-circuiting skipped cannot fail.

**Order.** When more than one thing is wrong, the first in this order is the error:

1. **Arguments**, evaluated left to right (all of them, except what `and`, `or`, `if` and `var` skip); the first
   argument whose evaluation fails gives its error: `{"+": ["a", {"/": [1, 0]}]}` → `div_zero`.
2. **Operand types**, left to right → `type`: `{"/": ["a", 0]}` → `type`; `{"add_days": ["x", "1"]}` → `type`;
   `round` places that evaluate to `null` → `type`.
3. **Operand values**, left to right: a number with no finite double value → `range`; a date string that is not a
   valid date → `date`; `round` places or an `add_days` count that is not a whole number (or outside 0..6 for places)
   → `arg`; a list over 500 items → `range`, then (for `sum`) its items' types left to right → `type`; a `concat`
   number that is not whole and within ±1e15 → `type`.
4. **The operation**: `/` or `%` by zero → `div_zero`; the result out of range → `range` (`date` for `add_days`).

A literal is checked statically first: `{"round": [1, null]}` (literal places) is refused at validation
(`SPC-05.expr`), while `{"round": [1, {"var": ["/data/none"]}]}` evaluates to the error `type`.

| Code | When |
|---|---|
| `type` | An argument of the wrong type (`null` included) |
| `div_zero` | `/` or `%` by 0 |
| `range` | A number result outside ±1e15 or not finite; a `concat` result over 280 characters; a list over 500 items given to `in`, `count` or `sum` |
| `date` | A string that is not a valid date in range; an `add_days` result out of range |
| `arg` | `round` places (a number) not a whole number 0..6; `add_days` count (a number) not a whole number |
| `invalid` | The expression fails validation (an implementation that evaluates without validating first never sees it) |

## Limits and refusals (validation)

Validation runs when a package is checked (Python validator, cloud plane floor, app) and refuses the package:

| Limit | Rule |
|---|---|
| Unknown operation, an object without exactly one key, arguments that are not an array, a top-level array, wrong arity (`if` needs an odd number ≥ 3) | `SPC-05.expr` |
| Depth ≤ 16: the longest chain of nodes from the root to a leaf (a literal, an array literal and an operation each count 1) | `SPC-05.expr` |
| Nodes ≤ 256 per expression (operations, literals and array literals; an operation's argument array is not a node) | `SPC-05.expr` |
| String literal ≤ 280 characters and Unicode text (no lone surrogate); array literal ≤ 500 items | `SPC-05.expr` |
| `round` places, when a literal, a whole number 0..6 | `SPC-05.expr` |
| `var` pointer not a string literal, or not a known root (above) | `SPC-05.pointer` |
| Number literal not finite or outside ±1e15 | `SPC-05.number` |
| ≤ 128 expressions per package (formulas, `when`, `set` values, bindings, `today`) | `SPC-05.expr` (package validator) |

Lengths of strings count Unicode code points (not UTF-16 units, not grapheme clusters). Validation never recurses
past the depth limit, so an expression nested thousands deep is refused (`SPC-05.expr`) without exhausting a stack;
a package parser applies the 64-level JSON depth rule (FORMAT.md) before parsing.

## Evaluation cost

A runtime meters evaluation (FORMAT.md "Evaluation budget": 200,000 per attempt). The cost of one evaluation is the
number of nodes evaluated: an operation, a literal and an array literal each cost 1 when evaluated (an array literal,
then each of its items); `var`'s pointer is never evaluated and costs nothing, its default costs only when it is
used; arguments skipped by `and`, `or` and `if` cost nothing. `{"+": [1, 2]}` costs 3, `{"var": ["/data/x"]}` 1,
`{"and": [false, {"+": [1, 2]}]}` 2, `{"in": [1, [1, 2]]}` 5. An evaluation that fails still costs what it evaluated.

## Vectors

`python3 -m fidune_agents vectors --out` writes [`vectors/expr-v1.json`](vectors/expr-v1.json) and
[`vectors/SHA256SUMS`](vectors/SHA256SUMS); `--check` (CI) fails if they are stale. Every expectation is written by
hand in `fidune_agents/vectors.py` and checked against the reference evaluator when the file is built.

```json
{"format": "fidune.expr-vectors.v1", "spec": "spec/EXPRESSIONS.md", "cases": [
 {"name": "round-1.005", "expr": {"round": [1.005, 2]}, "model": {}, "expect": 1.01},
 {"name": "div-zero", "expr": {"/": [1, 0]}, "model": {}, "expect": {"error": "div_zero"}},
 {"name": "unknown-op-pow", "expr": {"pow": [2, 3]}, "refused": "SPC-05.expr"}]}
```

A consumer: for a case with `refused`, validation must refuse with that rule; otherwise validation must pass and
evaluating `expr` over `model` must give `expect` (numbers compared by value), or fail with `expect.error`. Copies in
other repos are checked against `SHA256SUMS` (`shasum -a 256 -c SHA256SUMS`).

Version 1 is frozen once the app and cloud pass the file. A new operation or a changed rule is a new file
(`expr-v2.json`), never an edit of this one.
