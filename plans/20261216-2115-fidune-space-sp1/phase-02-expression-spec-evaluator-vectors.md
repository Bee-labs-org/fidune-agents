# Phase 02 — Expression spec, Python reference evaluator, vectors

## Context links
- [plan.md](plan.md) · [phase-01](phase-01-experience-format-and-schema.md) · BRD-STU SPC-05, SUI-03, STD-19
- App research: bee-app-009-fidune `plans/20261216-2115-fidune-space-sp1/research/researcher-01-ondevice-logic-media-report.md` §1 (JSONLogic)
- App phase-01 (op list, limits, rounding) · cloud phase-01 (`space-expr.ts`) and phase-02 (recompute)
- Pattern: `fidune_agents/parity.py` (`build`/`write`/`check`), cloud `scripts/sync-studio-fixtures.sh` (consumer SHA256SUMS)

## Overview
- Date: 2026-12-16 · Priority: P0 · Implementation: Done (2026-12-16) · Review: Not started
- `spec/EXPRESSIONS.md` (normative), `fidune_agents/expr.py` (validate + eval, pure, stdlib only), `spec/vectors/expr-v1.json` + `spec/vectors/SHA256SUMS`, generated and checked by `python3 -m fidune_agents vectors --out|--check`.

## Key Insights
- Reference evaluator here is needed: vectors must be produced and checked by one implementation, and `validate` (phase 03) needs arity/limit checks anyway. ~250 lines.
- Parity risk is numbers, not ops: Swift `Double`, JS `number`, Python `float` agree on IEEE-754 if the spec bans anything implementation-defined (integer division, `%` sign, rounding mode, float formatting) → spec says it, vectors pin it.
- Vectors carry inputs and expected outputs as JSON; never Python-specific repr. Numbers in `expect` written as JSON numbers with shortest round-trip form (same in all three languages).
- Errors are values: `{"error": code}` in vectors, `null` result at runtime → no exception parity issues.

## Requirements
- Syntax: JSONLogic-style `{"op": [args]}`; exactly one key; literals = number, string, bool, null; array literal only as argument.
- Ops (fixed, app phase-01 names): `var` (JSON Pointer, optional default), `+ - * / %`, `min max abs floor ceil`, `round(n, dp 0..6)`, `== != < <= > >=`, `and or not if`, `in` (array member / substring), `count sum` (bound list), `days_between add_days weekday` (ISO `YYYY-MM-DD`, Mon=1), `concat`. Unknown op → `SPC-05.expr`.
- Semantics: no implicit string↔number coercion (mismatch → null); `/` or `%` by 0 → null; `%` result sign of dividend; `round` half away from zero on the decimal string of the value at 12 significant digits; number `==` compares after rounding both to 12 significant digits; `and/or` short-circuit, return bool; `if` odd-arity chain.
- Limits: depth ≤ 16, nodes ≤ 256 per expression, ≤ 128 expressions per package, list length ≤ 500, string result ≤ 280; numbers finite, |x| ≤ 1e15 (`SPC-05.number`).
- Inputs: `now` (ISO UTC datetime) and `today` (date) only via `/now`, `/today`; evaluator never reads a clock.
- Vectors: `{"format":"fidune.expr-vectors.v1","cases":[{name, expr, model, expect}|{name, expr, refused: rule}]}` — ≥ 150 cases: every op, rounding (`2.5`, `-2.5`, `1.005`, `0.1+0.2`), big numbers, `-0`, date edges (leap day, year end, DST-free), short-circuit, null propagation, limits (depth 17, 257 nodes), unknown op, wrong arity.
- `SHA256SUMS` over `spec/vectors/*` (sorted, `shasum -a 256` format) so consumers verify the copy.

## Architecture
```
spec/EXPRESSIONS.md             grammar, op table (arity, types, result), number + date rules, limits, error codes
fidune_agents/expr.py           validate(expr) -> [errors]; evaluate(expr, model) -> value|None; walk(expr) -> pointers
fidune_agents/vectors.py        build()/write()/check() like parity.py; cases written in Python, expectations computed
spec/vectors/expr-v1.json       generated, committed
spec/vectors/SHA256SUMS         generated
fidune_agents/cli.py            + `vectors --out | --check`
.github/workflows/test.yml      + `python3 -m fidune_agents vectors --check`; print digest in step summary
```

## Related code files
- Create: `spec/EXPRESSIONS.md`, `fidune_agents/expr.py`, `fidune_agents/vectors.py`, `spec/vectors/expr-v1.json`, `spec/vectors/SHA256SUMS`, `tests/test_expr.py`
- Modify: `fidune_agents/cli.py` (subcommand), `.github/workflows/test.yml`, `spec/FORMAT.md` (link)

## Implementation Steps
1. Write EXPRESSIONS.md op table with app + cloud owners (names as app phase-01).
2. `expr.py` validate: op allowlist, arity table, depth/node counters, literal checks; `walk` returns pointers for phase 03 binding checks.
3. `expr.py` evaluate: pure switch; decimal-string rounding via `decimal` module only inside `round`/`==` (documented algorithm so Swift/TS can match with string formatting `%.12g`).
4. `vectors.py` cases + `--out/--check`; CI step.
5. Unit tests: each op, limits, refusal IDs; cross-check selected vectors by hand.

## Todo list
- [ ] EXPRESSIONS.md agreed (app + cloud) (written; agreement open)
- [x] expr.py validate/evaluate/walk
- [x] vectors.py + expr-v1.json + SHA256SUMS (287 cases, every expectation hand-written)
- [x] CLI `vectors`, CI check
- [x] tests/test_expr.py

## Success Criteria
- SPC-05: `{"pow":[2,3]}` refused `[SPC-05.expr]`; calculator formulas evaluate with no I/O.
- `vectors --check` clean in CI; same file passes app `ExprConformanceTests` and cloud `space-expr.test.ts`.

## Risk Assessment
- 12-digit rounding rule hard to match in Swift/TS → vectors near boundaries; fall back to "compare `abs(a-b) ≤ 1e-9·max(1,|a|,|b|)`" only if a consumer fails, bump to `expr-v2`.
- Op list grows by request → any new op = new vectors file version; v1 frozen once app/cloud pass.

## Security Considerations
- No eval, no reflection, no recursion beyond depth budget, no loops; bounded work → no DoS on device or Lambda.
- Vector files contain synthetic values only.

## Implementation notes (2026-12-16)
- Canonical decimal = 12 significant digits **but never fewer than the integer digits** (else `round(123456789012345)` would give `…012000`); applies to `round`, `floor`, `ceil`, every comparison and `in`.
- An error anywhere aborts the whole expression (`null`, code `type|div_zero|range|date|arg|invalid`); this makes short-circuit observable in vectors.
- Operation arguments are always an array (no `{"var": "/x"}` shorthand); `var` pointer must be a literal from the frozen roots.
- Dates limited to 1900-01-01..2199-12-31.

## Review fixes 2026-12-17
- Huge integers: literals and model values are range-checked on their exact value (`expr.in_range`), never via
  `float()`; vectors `big-int-*`. Non-finite model values: `range` in arithmetic/ordering, never equal.
- `walk` is iterative; `validate` stops at depth 17; a 3,000-deep expression is `[SPC-05.expr]`, no RecursionError.
- `expr.Budget` / `BudgetExceeded`: evaluation cost = nodes evaluated (`var` pointer and skipped branches free);
  `run(..., budget, checked)` so play validates once. Spec: EXPRESSIONS.md "Evaluation cost".
- Error order specified (args L→R, operand types, operand values, the op) and implemented for `add_days`,
  `days_between`, `sum`; vectors `order-*` (literal null `round` places is refused statically).
- Strings: scalar comparison, no normalisation, lone surrogates refused; vectors for NFC/NFD, combining mark, U+FFFF
  vs U+1F600. `round` places `2.0` noted (+ vector). `var` exempt from range (values bounded where they enter).

## Next steps
- Phase 03 calls `expr.validate`/`walk`; phase 04 `play()` reuses `evaluate`.
