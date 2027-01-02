"""Conformance vectors for the Space formats (spec/vectors/), shared with the app (Swift) and cloud (TypeScript).

    python3 -m fidune_agents vectors --out     # (re)write spec/vectors/
    python3 -m fidune_agents vectors --check   # fail if spec/vectors/ is not what this code writes

Writes:
  spec/vectors/expr-v1.json   fidune.expr-vectors.v1: every case is {name, expr, model, expect} or {name, expr, refused}.
                              `expect` is the value, or {"error": code} when evaluation fails (the runtime gives null).
  spec/vectors/play-v1.json   fidune.play-vectors.v1: package + env + moves -> {model, result, events} (space_vectors.py)
  spec/vectors/media-url-v1.json fidune.media-url.v1: pasted URL -> {provider, kind, id} | null (space_vectors.py)
  spec/vectors/floor-v1.json  fidune.floor-vectors.v1: text + safety profile -> the floor's notice kinds (floor_vectors.py;
                              W2-04 safety-floor rules, the Rust crate and the app's demo copy run the same file)
  spec/vectors/floor-v2.json  fidune.floor-vectors.v2: every floor-v1 case, the rules the app's local floor had on its own,
                              and the reply check (side "reply": reply text -> hits; AG-3, floor_vectors.py)
  spec/vectors/schema-revs-v1.json  fidune.schema-revs-vectors.v1: bundle -> the lowest frozen schema revision that
                              accepts it (spec/schemas/rev<N>/; AG-2, schema_revs_vectors.py)
  spec/vectors/canonical-json-v1.json  fidune.canonical-json-vectors.v1: JSON text -> canonical JSON text or refused
                              (numbers, escapes, key order, surrogates, depth; AG-6, canonical_vectors.py)
  spec/vectors/floor-long-v1.json  fidune.floor-long-vectors.v1: the longest text the floor reads (MAX_TEXT_CHARS): at
                              the limit, one over, far over, in one script and mixed (AG-8, floor_vectors.py)
  spec/vectors/floor-space-v1.json  fidune.floor-vectors.v2: two spaces, a tab, a line break and U+200B inside a phrase of
                              each list, invisible characters, spans and clause breaks that a line ends (A-S1)
  spec/vectors/floor-vi-v1.json  fidune.floor-vectors.v1: the first crisis layer's Vietnamese lines, with and without
                              marks, and an everyday line for each (A-S2)
  spec/vectors/floor-money-v1.json  the same format for the `money` profile (schema revision 2, SCA-07/SCA-08)
  spec/vectors/review-v1.json  fidune.review-vectors.v1: the device's spaced review scheduler (review.py, SM-2 in whole numbers)
  spec/vectors/floor-es-v1.json  the same format: the crisis, age and "are you human?" rules in Spanish (phase 11)
  spec/vectors/schema-rev2-v1.json  fidune.schema-rev2-vectors.v1: bundle -> rule IDs ([] = valid) (schema_vectors.py)
  spec/vectors/schema-rev3-v1.json  fidune.schema-rev3-vectors.v1: the same shape for revision 3, plus `supersedes`
                                    (revision 2 case names a revision 3 reader skips) (schema_rev3_vectors.py)
  spec/vectors/schema-rev4-v1.json  fidune.schema-rev4-vectors.v1: the same shape for revision 4 (materials, knowledge
                                    sources; schema_rev4_vectors.py, phase 19)
  spec/vectors/schema-rev5-v1.json  fidune.schema-rev5-vectors.v1: the same shape for revision 5 (sample, proposal),
                                    plus `supersedes` {earlier file: [case names]} (schema_rev5_vectors.py, phase 23)
  spec/vectors/schema-rev6-v1.json  fidune.schema-rev6-vectors.v1: the revision 5 shape for revision 6 (languages,
                                    SAG-15), plus `expect.warnings` and top-level `tested_languages` (schema_rev6_vectors.py)
  spec/vectors/cite-v1.json   fidune.cite-vectors.v1: reply text + passages given -> shown text and cites, plus the
                              prompt line bytes (cite_vectors.py, cite.py; phase 19)
  spec/vectors/review-gates-v1.json fidune.review-gates-vectors.v1: gates file text + manifest -> rule IDs in order
                                    (review_gate_vectors.py)
  spec/vectors/surface-v1.json fidune.surface-vectors.v1: surface or A2UI messages -> checked surface (surface_vectors.py)
  spec/vectors/experience-v1/ valid/*.bundle.json (the examples/space packages), invalid/*.bundle.json and
                              expected.json (digests of the valid ones, rule IDs of the invalid ones)
  spec/vectors/templates-v1.json, unicode-v1.json, template-lint-v1.json, domain-parse-v1.json, csv-import-v1.json
                              job templates (phase 13, template_vectors.py, spec/templates.md): apply/extract, the
                              text and number rules, the TPL lint rules, SNX-09 phrases and CSV import
  spec/vectors/scenario-report-v1/ valid/*.report.json (submit --report-json of three reference agents), invalid/*.report.json
                              (refusals by rule), edge/*.report.json (accepted edge cases), cross/*.report.json with
                              bundles/*.bundle.json (the plane's cross-check against the bundle's scenarios) and
                              expected.json (accept | refuse:<rule>, xfailAllow; report_vectors.py)
  spec/vectors/scenario-report-v2/ the same layout for fidune.scenario-report.v2 (each scenario's guards; rule
                              report.guards; formatFor; report_v2_vectors.py; W6-02 phase 24)
  spec/vectors/hosted-v1.json fidune.hosted-vectors.v1: uploaded bundle files -> rule IDs, release digest and manifest
                              (hosted_vectors.py, spec/hosted.md; the cloud's hosted-check.ts twin replays it)
  spec/vectors/hosted-v2.json the same format for hosted-v2 (scan(files, rules=2)): rule IDs, hint rule IDs,
                              SDK calls, digest and manifest; entry_hints cases (a server on rule set 2 replays it)
  spec/vectors/hosted-link-v1.json the hosted-v1 format and rules: cases added after hosted-v1.json was frozen
                              (SPC-24.link, a house opens no outside link; `extends` names hosted-v1.json)
  spec/vectors/hosted-network-v1.json fidune.hosted-network-vectors.v1: the same shape, game.js reaching the network
                              in ways a scan may miss, and what stops each (CR-5, hosted_network_vectors.py)
  spec/vectors/space-sdk-v1.json fidune.space-sdk-vectors.v1: frame -> host messages -> ok | ignored | {err}
                              (sdk_vectors.py, spec/space-sdk.md; the app's host page and the preview mock replay it)
  spec/vectors/space-sdk-v2.json fidune.space-sdk-vectors.v2: every v1 case, plus held operations ({"hold": msg},
                              "done:<op>"): a second call of a running operation is `budget` (AG-4)
  spec/vectors/push-v1.json   fidune.push-vectors.v1: bundle files -> what `push` declares, cuts and sends through the
                              builder door, and the digest (push_vectors.py, spec/push.md; W4-05, SBA-08)
  spec/vectors/materials-v1.json fidune.materials-vectors.v1: extracted material text (pdf page texts, captions, sheet,
                              text) -> cited knowledge entries and review flags (materials_vectors.py, spec/materials.md;
                              W5-01a, D-48; the portal's materials.js twin replays it)
  spec/vectors/edit-ops-v1.json fidune.edit-ops-vectors.v1: package + typed edit ops -> applied or refused, plain
                              words, diff; CAS-09 equality with templates (edit_ops_vectors.py, spec/edit-ops.md; W5-01b,
                              the cloud's edit-ops.ts twin replays it)
  spec/vectors/push-v2.json   fidune.push-vectors.v2: builder-wire v1.4 per-part `need` -> the parts `push --resume`
                              sends or the refusal, and the door's `need` for held parts (push_vectors.py; W5 ph22)
  spec/vectors/proposal-v1.json fidune.proposal-vectors.v1: the model's ui_show args -> the stamped proposal item or
                              SSV-06.proposal; an item + the package now -> out_of_date and SSV-06.stale
                              (proposal_vectors.py, proposal.py; W6-01 phase 23; Rust and Swift twins replay it)
  spec/vectors/publication-v1.json, offer-v1.json, sponsor-v1.json  the W6 Space formats (space_formats_vectors.py;
                              publication.py, offer.py, sponsor.py, hosted.surfaces_problems; phase 23): a record ->
                              rule IDs, and the fixed label or delivery line of an accepted one
  spec/vectors/rules-v1.json  fidune.rule-vectors.v1: an entry point + input -> rule ids, one case for each rule id no
                              other file fires (rule_vectors.py; AG-5, spec/rules.json)
  spec/vectors/experience-draft-v1.json fidune.experience-draft-vectors.v1: one experience.json, no hosted.json -> rule
                              IDs or the experience release (age 17) and its digest, and what push sends
                              (experience_draft_vectors.py, spec/push.md "Experience drafts"; SBA-10, builder-wire v1.5)
  spec/vectors/social-platforms-v1.json fidune.social-platforms.v1: the platforms a personal Space's Showcase may show
                              (B129), a byte copy of the cloud's list and of fidune_agents/social-platforms.json
  spec/vectors/SHA256SUMS     `shasum -a 256` lines over every other file here, paths sorted bytewise, so a
                              consumer (app `sync-space-fixtures.sh`, cloud `sync-studio-fixtures.sh`) checks its copy.

Every expectation below is written by hand; `build()` raises if `expr.py` disagrees with one, so the file is
never just this evaluator's echo.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from fidune_agents import expr

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "spec" / "vectors"
FORMAT = "fidune.expr-vectors.v1"


class E:
    """Evaluation fails with this code (expect {"error": code})."""
    def __init__(self, code: str):
        self.code = code


class R:
    """validate() refuses with this rule ID."""
    def __init__(self, rule: str):
        self.rule = rule


# The model most cases read (cases without `var` get {}).
M = {
    "data": {"weight": 70, "q1": "b", "none": None, "zero": 0, "list": [3, 1.5, 2], "text": "Hello",
             "start": "2026-12-01", "places": 2, "a/b": 1, "m~n": 2},
    "formulas": {"bmi": 22.86},
    "content": {"questions": [{"id": "q1", "answer": "b", "options": ["a", "b", "c"]}]},
    "dataset": {"as_of": "2026-12-01", "series": [{"x": "2026-11-01", "value": 10}, {"x": "2026-12-01", "value": 12.5}]},
    "shared": {"best": 7, "rank": None, "checkins": 3,
               "board": {"rows": [{"rank": 1, "alias": "sun", "score": 9}], "you": None, "joined": False}},
    "now": "2026-12-16T09:30:00Z", "today": "2026-12-16", "joined": True, "step": "q1",
}
VOTES = {"shared": {"votes": {"counts": [6, 4, 3, 2], "total": 15, "mine": None}}}
HUGE = {"data": {"huge": 1e300}}
BIG_INT = {"data": {"big": 10**400}}  # an integer no double can hold (JSON allows it; JS reads Infinity)


def V(p: str, *default) -> dict:
    return {"var": [p, *default]}


def _nest(op: str, n: int, leaf: Any) -> Any:
    for _ in range(n):
        leaf = {op: [leaf]}
    return leaf


DIV0 = {"/": [1, 0]}

# (name, expr, expectation[, model])
CASES: list[tuple] = [
    # literals
    ("literal-int", 5, 5), ("literal-decimal", 2.5, 2.5), ("literal-string", "hi", "hi"),
    ("literal-true", True, True), ("literal-null", None, None), ("literal-negative-zero", -0.0, 0),
    # var
    ("var-number", V("/data/weight"), 70),
    ("var-missing", V("/data/nope"), None),
    ("var-missing-default", V("/data/nope", 5), 5),
    ("var-null-default", V("/data/none", "x"), "x"),
    ("var-zero-keeps-value", V("/data/zero", 9), 0),
    ("var-array-index", V("/content/questions/0/answer"), "b"),
    ("var-index-out-of-range", V("/content/questions/5/answer"), None),
    ("var-index-leading-zero", V("/dataset/series/01/value"), None),
    ("var-dataset-decimal", V("/dataset/series/1/value"), 12.5),
    ("var-formula", V("/formulas/bmi"), 22.86),
    ("var-shared-best", V("/shared/best"), 7),
    ("var-shared-rank-null", V("/shared/rank"), None),
    ("var-shared-board-alias", V("/shared/board/rows/0/alias"), "sun"),
    ("var-shared-board-you", V("/shared/board/you"), None),
    ("var-shared-checkins", V("/shared/checkins"), 3),
    # W2-09: /shared/votes is the poll's `poll_get` answer, read whole or inside (like the board)
    ("var-shared-votes-count", V("/shared/votes/counts/1"), 4, VOTES),
    ("var-shared-votes-total", V("/shared/votes/total"), 15, VOTES),
    ("var-shared-votes-below-ten", V("/shared/votes/counts/0", "fewer than 10"), "fewer than 10",
     {"shared": {"votes": {"counts": None, "total": None, "mine": 1}}}),
    ("var-today", V("/today"), "2026-12-16"),
    ("var-now", V("/now"), "2026-12-16T09:30:00Z"),
    ("var-joined", V("/joined"), True),
    ("var-step", V("/step"), "q1"),
    ("var-escape-slash", V("/data/a~1b"), 1),
    ("var-escape-tilde", V("/data/m~0n"), 2),
    ("var-default-not-evaluated", V("/data/weight", DIV0), 70),
    ("var-default-evaluated", V("/data/nope", DIV0), E("div_zero")),
    ("var-empty-model", V("/data/weight"), None, {}),
    # + - * / %
    ("add", {"+": [1, 2]}, 3),
    ("add-many", {"+": [1, 2, 3, 4]}, 10),
    ("add-point-one-point-two", {"+": [0.1, 0.2]}, 0.30000000000000004),
    ("add-negative", {"+": [-5, 2.5]}, -2.5),
    ("add-var", {"+": [V("/data/weight"), 5]}, 75),
    ("add-null-operand", {"+": [V("/data/none"), 1]}, E("type")),
    ("add-missing-operand", {"+": [V("/data/nope"), 1]}, E("type")),
    ("add-string-operand", {"+": ["1", 1]}, E("type")),
    ("add-bool-operand", {"+": [True, 1]}, E("type")),
    ("sub", {"-": [10, 4]}, 6),
    ("sub-negate", {"-": [5]}, -5),
    ("sub-negate-zero", {"-": [0]}, 0),
    ("sub-decimal", {"-": [0.3, 0.1]}, 0.19999999999999998),
    ("mul", {"*": [6, 7]}, 42),
    ("mul-decimal", {"*": [1.1, 3]}, 3.3000000000000003),
    ("mul-negative-zero", {"*": [-1, 0]}, 0),
    ("div", {"/": [7, 2]}, 3.5),
    ("div-whole", {"/": [6, 3]}, 2),
    ("div-third", {"/": [1, 3]}, 0.3333333333333333),
    ("div-zero", DIV0, E("div_zero")),
    ("div-negative-zero", {"/": [1, -0.0]}, E("div_zero")),
    ("div-zero-numerator", {"/": [0, 5]}, 0),
    ("mod", {"%": [7, 3]}, 1),
    ("mod-negative-dividend", {"%": [-7, 3]}, -1),
    ("mod-negative-divisor", {"%": [7, -3]}, 1),
    ("mod-decimal", {"%": [5.5, 2]}, 1.5),
    ("mod-zero", {"%": [7, 0]}, E("div_zero")),
    ("mod-negative-zero-result", {"%": [-6, 3]}, 0),
    # big numbers (|x| <= 1e15)
    ("big-sum-at-limit", {"+": [999999999999999, 1]}, 1000000000000000),
    ("big-sum-over-limit", {"+": [1000000000000000, 1]}, E("range")),
    ("big-mul-over-limit", {"*": [100000000, 100000000]}, E("range")),
    ("big-mul-in-range", {"*": [12345678, 10000000]}, 123456780000000),
    ("big-negative-over-limit", {"-": [-1000000000000000, 1]}, E("range")),
    ("big-exact-difference", {"-": [999999999999999, 999999999999998]}, 1),
    ("big-distinct-not-equal", {"==": [999999999999999, 999999999999998]}, False),
    ("big-model-value", {"+": [V("/data/huge"), 0]}, E("range"), HUGE),
    ("big-model-value-compare", {"==": [V("/data/huge"), 1]}, False, HUGE),
    ("big-round-fraction", {"round": [123456789012345.6]}, 123456789012346),
    ("big-round-tie", {"round": [100000000000.5]}, 100000000001),
    ("big-round-tie-negative", {"round": [-100000000000.5]}, -100000000001),
    ("big-literal-refused", 1000000000000001, R("SPC-05.number")),
    ("big-literal-exponent-refused", 1e16, R("SPC-05.number")),
    ("big-literal-nested-refused", {"+": [1, -1e16]}, R("SPC-05.number")),
    ("big-int-literal-refused", 10**400, R("SPC-05.number")),
    ("big-int-literal-nested-refused", {"+": [1, -10**400]}, R("SPC-05.number")),
    ("big-int-model-value", {"+": [V("/data/big"), 0]}, E("range"), BIG_INT),
    ("big-int-model-value-compare", {"==": [V("/data/big"), V("/data/big")]}, False, BIG_INT),
    ("big-int-model-value-order", {"<": [V("/data/big"), 1]}, E("range"), BIG_INT),
    # min max abs
    ("min", {"min": [3, 1, 2]}, 1),
    ("max", {"max": [3, 1, 2]}, 3),
    ("min-one", {"min": [4]}, 4),
    ("max-negative-decimals", {"max": [-1.5, -2.5]}, -1.5),
    ("min-type", {"min": [1, "a"]}, E("type")),
    ("abs", {"abs": [-3.5]}, 3.5),
    ("abs-negative-zero", {"abs": [-0.0]}, 0),
    ("abs-null", {"abs": [None]}, E("type")),
    # floor ceil (on the canonical decimal)
    ("floor", {"floor": [2.7]}, 2),
    ("floor-negative", {"floor": [-2.1]}, -3),
    ("ceil", {"ceil": [2.1]}, 3),
    ("ceil-negative", {"ceil": [-2.7]}, -2),
    ("ceil-to-negative-zero", {"ceil": [-0.4]}, 0),
    ("floor-binary-noise", {"floor": [{"*": [4.35, 100]}]}, 435),
    ("ceil-binary-noise", {"ceil": [{"*": [{"*": [0.1, 3]}, 10]}]}, 3),
    ("floor-string", {"floor": ["2"]}, E("type")),
    # round (half away from zero on the canonical decimal)
    ("round-half", {"round": [2.5]}, 3),
    ("round-half-negative", {"round": [-2.5]}, -3),
    ("round-point-five", {"round": [0.5]}, 1),
    ("round-point-five-negative", {"round": [-0.5]}, -1),
    ("round-below-half", {"round": [2.4]}, 2),
    ("round-1.005", {"round": [1.005, 2]}, 1.01),
    ("round-1.015", {"round": [1.015, 2]}, 1.02),
    ("round-2.675", {"round": [2.675, 2]}, 2.68),
    ("round-1.45", {"round": [1.45, 1]}, 1.5),
    ("round-point-one-point-two", {"round": [{"+": [0.1, 0.2]}, 2]}, 0.3),
    ("round-six-places", {"round": [1.23456789, 6]}, 1.234568),
    ("round-tiny", {"round": [0.000001234, 6]}, 0.000001),
    ("round-to-negative-zero", {"round": [-0.4]}, 0),
    ("round-places-from-model", {"round": [3.14159, V("/data/places")]}, 3.14),
    ("round-places-out-of-range-at-runtime", {"round": [3.14159, V("/data/places")]}, E("arg"), {"data": {"places": 9}}),
    ("round-places-string-at-runtime", {"round": [3.14159, V("/data/places")]}, E("type"), {"data": {"places": "2"}}),
    ("round-string", {"round": ["2.5"]}, E("type")),
    ("round-places-7-refused", {"round": [1, 7]}, R("SPC-05.expr")),
    ("round-places-negative-refused", {"round": [1, -1]}, R("SPC-05.expr")),
    ("round-places-fraction-refused", {"round": [1, 1.5]}, R("SPC-05.expr")),
    ("round-places-bool-refused", {"round": [1, True]}, R("SPC-05.expr")),
    ("round-places-whole-decimal", {"round": [3.14159, 2.0]}, 3.14),
    # comparisons (numbers on the canonical decimal; strings by code point)
    ("eq", {"==": [1, 1]}, True),
    ("eq-int-float", {"==": [1, 1.0]}, True),
    ("eq-point-one-point-two", {"==": [{"+": [0.1, 0.2]}, 0.3]}, True),
    ("eq-twelfth-digit-differs", {"==": [0.3, 0.300000000001]}, False),
    ("eq-thirteenth-digit-ignored", {"==": [0.3, 0.3000000000001]}, True),
    ("eq-tie-at-twelve-digits", {"==": [100000000000.5, 100000000001]}, True),
    ("eq-negative-zero", {"==": [-0.0, 0]}, True),
    ("eq-string", {"==": ["a", "a"]}, True),
    ("eq-string-number", {"==": ["1", 1]}, False),
    ("eq-null-null", {"==": [None, None]}, True),
    ("eq-null-zero", {"==": [None, 0]}, False),
    ("eq-missing-null", {"==": [V("/data/nope"), None]}, True),
    ("eq-bool-number", {"==": [True, 1]}, False),
    ("eq-array", {"==": [[1, 2], [1, 2.0]]}, True),
    ("eq-array-order", {"==": [[1, 2], [2, 1]]}, False),
    ("eq-answer", {"==": [V("/data/q1"), V("/content/questions/0/answer")]}, True),
    ("neq", {"!=": [1, 2]}, True),
    ("neq-type", {"!=": ["1", 1]}, True),
    ("neq-canonical", {"!=": [{"+": [0.1, 0.2]}, 0.3]}, False),
    ("lt", {"<": [1, 2]}, True),
    ("lt-equal-after-canon", {"<": [{"+": [0.1, 0.2]}, 0.3]}, False),
    ("le-equal-after-canon", {"<=": [{"+": [0.1, 0.2]}, 0.3]}, True),
    ("gt", {">": [3, 2]}, True),
    ("ge", {">=": [2, 2]}, True),
    ("gt-shared", {">": [V("/shared/checkins"), 2]}, True),
    ("lt-dates", {"<": ["2026-01-31", "2026-02-01"]}, True),
    ("lt-code-points", {"<": ["B", "a"]}, True),
    ("lt-astral-after-bmp", {"<": ["\uffff", "\U0001F600"]}, True),  # by scalar value; UTF-16 units say the opposite
    ("eq-nfc-nfd-unequal", {"==": ["\u00e9", "e\u0301"]}, False),  # no normalisation
    ("in-combining-mark", {"in": ["e", "e\u0301"]}, True),  # a substring of scalars, not of grapheme clusters
    ("in-nfc-not-in-nfd", {"in": ["\u00e9", "e\u0301"]}, False),
    ("lt-mixed", {"<": [1, "2"]}, E("type")),
    ("lt-null", {"<": [None, 1]}, E("type")),
    ("lt-bool", {"<": [False, True]}, E("type")),
    # and or not if (truthiness; short-circuit)
    ("and", {"and": [True, True]}, True),
    ("and-false", {"and": [True, False]}, False),
    ("and-truthy-values", {"and": [1, "x", [0]]}, True),
    ("and-returns-bool", {"and": [5, 6]}, True),
    ("and-short-circuit", {"and": [False, DIV0]}, False),
    ("and-error-reached", {"and": [True, DIV0]}, E("div_zero")),
    ("or-all-falsy", {"or": [False, 0, ""]}, False),
    ("or", {"or": [None, "a"]}, True),
    ("or-short-circuit", {"or": [True, DIV0]}, True),
    ("or-error-reached", {"or": [False, DIV0]}, E("div_zero")),
    ("not", {"not": [True]}, False),
    ("not-zero", {"not": [0]}, True),
    ("not-negative-zero", {"not": [-0.0]}, True),
    ("not-empty-string", {"not": [""]}, True),
    ("not-empty-list", {"not": [[]]}, True),
    ("not-null", {"not": [None]}, True),
    ("not-object", {"not": [V("/shared/board")]}, False),
    ("if-then", {"if": [True, "a", "b"]}, "a"),
    ("if-else", {"if": [False, "a", "b"]}, "b"),
    ("if-chain", {"if": [False, 1, True, 2, 3]}, 2),
    ("if-chain-else", {"if": [False, 1, None, 2, 3]}, 3),
    ("if-skips-else", {"if": [True, 1, DIV0]}, 1),
    ("if-skips-then", {"if": [False, DIV0, 2]}, 2),
    ("if-joined", {"if": [V("/joined"), "Check in", "Join"]}, "Check in"),
    ("if-even-arity-refused", {"if": [True, 1]}, R("SPC-05.expr")),
    ("if-four-refused", {"if": [True, 1, False, 2]}, R("SPC-05.expr")),
    # in
    ("in-array", {"in": ["b", ["a", "b"]]}, True),
    ("in-array-missing", {"in": ["z", ["a", "b"]]}, False),
    ("in-array-canonical", {"in": [{"+": [0.1, 0.2]}, [0.3]]}, True),
    ("in-array-no-coercion", {"in": ["1", [1, 2]]}, False),
    ("in-string", {"in": ["ell", "Hello"]}, True),
    ("in-string-case", {"in": ["h", "Hello"]}, False),
    ("in-empty-needle", {"in": ["", "abc"]}, True),
    ("in-number-in-string", {"in": [1, "123"]}, E("type")),
    ("in-null-haystack", {"in": ["a", None]}, E("type")),
    ("in-options", {"in": [V("/data/q1"), V("/content/questions/0/options")]}, True),
    ("in-list-over-limit", {"in": [1, V("/data/long")]}, E("range"), {"data": {"long": [0] * 501}}),
    # count sum
    ("count", {"count": [V("/data/list")]}, 3),
    ("count-literal", {"count": [[1, 2, 3]]}, 3),
    ("count-empty", {"count": [[]]}, 0),
    ("count-null", {"count": [V("/data/none")]}, E("type")),
    ("count-default", {"count": [V("/data/nope", [])]}, 0),
    ("count-string", {"count": ["abc"]}, E("type")),
    ("count-at-limit", {"count": [V("/data/long")]}, 500, {"data": {"long": [0] * 500}}),
    ("count-over-limit", {"count": [V("/data/long")]}, E("range"), {"data": {"long": [0] * 501}}),
    ("sum", {"sum": [[1, 2, 3]]}, 6),
    ("sum-decimals", {"sum": [V("/data/list")]}, 6.5),
    ("sum-empty", {"sum": [[]]}, 0),
    ("sum-left-to-right", {"sum": [[0.1, 0.1, 0.1]]}, 0.30000000000000004),
    ("sum-string-item", {"sum": [[1, "2"]]}, E("type")),
    ("sum-null-item", {"sum": [[1, None]]}, E("type")),
    ("sum-over-limit", {"sum": [[999999999999999, 1, 1]]}, E("range")),
    ("sum-list-over-limit", {"sum": [V("/data/long")]}, E("range"), {"data": {"long": [0] * 501}}),
    # dates (YYYY-MM-DD, 1900-01-01..2199-12-31, no time zone)
    ("days-between", {"days_between": ["2026-12-01", "2026-12-16"]}, 15),
    ("days-between-reversed", {"days_between": ["2026-12-16", "2026-12-01"]}, -15),
    ("days-between-same", {"days_between": ["2026-12-16", "2026-12-16"]}, 0),
    ("days-between-leap", {"days_between": ["2024-02-28", "2024-03-01"]}, 2),
    ("days-between-non-leap", {"days_between": ["2023-02-28", "2023-03-01"]}, 1),
    ("days-between-2000-leap", {"days_between": ["2000-02-28", "2000-03-01"]}, 2),
    ("days-between-1900-not-leap", {"days_between": ["1900-02-28", "1900-03-01"]}, 1),
    ("days-between-year-end", {"days_between": ["2026-12-31", "2027-01-01"]}, 1),
    ("days-between-leap-year", {"days_between": ["2024-01-01", "2025-01-01"]}, 366),
    ("days-between-us-dst", {"days_between": ["2026-03-07", "2026-03-09"]}, 2),
    ("days-between-eu-dst", {"days_between": ["2026-10-24", "2026-10-26"]}, 2),
    ("days-between-model", {"days_between": [V("/data/start"), V("/today")]}, 15),
    ("days-between-datetime", {"days_between": [V("/now"), V("/today")]}, E("date")),
    ("add-days", {"add_days": ["2026-12-16", 7]}, "2026-12-23"),
    ("add-days-year-end", {"add_days": ["2026-12-31", 1]}, "2027-01-01"),
    ("add-days-negative", {"add_days": ["2027-01-01", -1]}, "2026-12-31"),
    ("add-days-leap", {"add_days": ["2024-02-28", 1]}, "2024-02-29"),
    ("add-days-non-leap", {"add_days": ["2023-02-28", 1]}, "2023-03-01"),
    ("add-days-2100", {"add_days": ["2100-02-28", 1]}, "2100-03-01"),
    ("add-days-zero", {"add_days": ["2026-12-16", 0]}, "2026-12-16"),
    ("add-days-whole-decimal", {"add_days": ["2026-12-16", 2.0]}, "2026-12-18"),
    ("add-days-fraction", {"add_days": ["2026-12-16", 1.5]}, E("arg")),
    ("add-days-string-count", {"add_days": ["2026-12-16", "1"]}, E("type")),
    ("add-days-past-last-day", {"add_days": ["2199-12-31", 1]}, E("date")),
    ("add-days-before-first-day", {"add_days": ["1900-01-01", -1]}, E("date")),
    ("add-days-huge", {"add_days": ["2026-12-16", 1000000000000000]}, E("date")),
    ("weekday", {"weekday": ["2026-12-16"]}, 3),
    ("weekday-sunday", {"weekday": ["2026-12-20"]}, 7),
    ("weekday-monday", {"weekday": ["2026-12-21"]}, 1),
    ("weekday-leap-day", {"weekday": ["2024-02-29"]}, 4),
    ("weekday-today", {"weekday": [V("/today")]}, 3),
    ("date-invalid-feb-29", {"weekday": ["2023-02-29"]}, E("date")),
    ("date-invalid-2100-feb-29", {"weekday": ["2100-02-29"]}, E("date")),
    ("date-invalid-month", {"weekday": ["2026-13-01"]}, E("date")),
    ("date-short-form", {"weekday": ["2026-1-5"]}, E("date")),
    ("date-with-time", {"weekday": [V("/now")]}, E("date")),
    ("date-before-range", {"weekday": ["1899-12-31"]}, E("date")),
    ("date-non-ascii-digits", {"weekday": ["２０２６-12-16"]}, E("date")),
    ("date-number", {"weekday": [20261216]}, E("type")),
    # concat
    ("concat", {"concat": ["a", "b"]}, "ab"),
    ("concat-one", {"concat": ["a"]}, "a"),
    ("concat-integer", {"concat": ["Score: ", 7]}, "Score: 7"),
    ("concat-whole-decimal", {"concat": [2.0]}, "2"),
    ("concat-negative", {"concat": [-3]}, "-3"),
    ("concat-negative-zero", {"concat": [-0.0]}, "0"),
    ("concat-big-integer", {"concat": [1000000000000000]}, "1000000000000000"),
    ("concat-fraction", {"concat": [1.5]}, E("type")),
    ("concat-null", {"concat": ["a", None]}, E("type")),
    ("concat-bool", {"concat": [True]}, E("type")),
    ("concat-model-over-range", {"concat": [V("/data/huge")]}, E("type"), HUGE),
    ("concat-model", {"concat": [V("/data/text"), ", ", V("/shared/checkins")]}, "Hello, 3"),
    ("concat-at-limit", {"concat": ["x" * 140, "y" * 140]}, "x" * 140 + "y" * 140),
    ("concat-over-limit", {"concat": ["x" * 140, "y" * 141]}, E("range")),
    ("concat-code-points", {"concat": ["😀" * 140, "é" * 140]}, "😀" * 140 + "é" * 140),
    ("concat-code-points-over", {"concat": ["😀" * 141, "é" * 140]}, E("range")),
    # shape, ops and arity (refused by validate)
    ("unknown-op-pow", {"pow": [2, 3]}, R("SPC-05.expr")),
    ("unknown-op-random", {"random": []}, R("SPC-05.expr")),
    ("unknown-op-nested", {"+": [1, {"pow": [2, 3]}]}, R("SPC-05.expr")),
    ("unknown-op-object-in-array", {"in": ["a", [{"x": 1}]]}, R("SPC-05.expr")),
    ("two-keys", {"+": [1, 2], "-": [1]}, R("SPC-05.expr")),
    ("empty-object", {}, R("SPC-05.expr")),
    ("args-not-array", {"var": "/data/weight"}, R("SPC-05.expr")),
    ("top-level-array", [1, 2], R("SPC-05.expr")),
    ("arity-abs-two", {"abs": [1, 2]}, R("SPC-05.expr")),
    ("arity-add-one", {"+": [1]}, R("SPC-05.expr")),
    ("arity-div-three", {"/": [1, 2, 3]}, R("SPC-05.expr")),
    ("arity-not-none", {"not": []}, R("SPC-05.expr")),
    ("arity-and-one", {"and": [True]}, R("SPC-05.expr")),
    ("arity-var-none", {"var": []}, R("SPC-05.expr")),
    ("arity-var-three", {"var": ["/data/weight", 1, 2]}, R("SPC-05.expr")),
    ("arity-days-between-one", {"days_between": ["2026-12-16"]}, R("SPC-05.expr")),
    ("arity-concat-none", {"concat": []}, R("SPC-05.expr")),
    ("string-at-limit", "s" * 280, "s" * 280),
    ("string-over-limit", "s" * 281, R("SPC-05.expr")),
    ("array-over-limit", {"count": [[0] * 501]}, R("SPC-05.expr")),
    # limits
    ("depth-16", _nest("not", 15, True), False),
    ("depth-17-refused", _nest("not", 16, True), R("SPC-05.expr")),
    ("nodes-256", {"+": [1] * 255}, 255),
    ("nodes-257-refused", {"+": [1] * 256}, R("SPC-05.expr")),
    # pointers
    ("pointer-unknown-root", V("/secret/x"), R("SPC-05.pointer")),
    ("pointer-relative", V("data/weight"), R("SPC-05.pointer")),
    ("pointer-shared-unknown", V("/shared/progress"), R("SPC-05.pointer")),
    ("pointer-shared-best-child", V("/shared/best/x"), R("SPC-05.pointer")),
    ("pointer-shared-votes-unknown-key", V("/shared/votes/x"), R("SPC-05.pointer")),
    ("pointer-shared-votes-total-child", V("/shared/votes/total/x"), R("SPC-05.pointer")),
    ("pointer-shared-votes-count-child", V("/shared/votes/counts/0/x"), R("SPC-05.pointer")),
    ("pointer-shared-votes-count-not-index", V("/shared/votes/counts/01"), R("SPC-05.pointer")),
    ("pointer-computed", {"var": [{"concat": ["/data/", "weight"]}]}, R("SPC-05.pointer")),
    ("pointer-bad-escape", V("/data/a~2b"), R("SPC-05.pointer")),
    ("pointer-now-child", V("/now/x"), R("SPC-05.pointer")),
    ("pointer-data-bare", V("/data"), R("SPC-05.pointer")),
    ("pointer-empty-segment", V("/data//weight"), R("SPC-05.pointer")),
    ("pointer-number", {"var": [1]}, R("SPC-05.pointer")),
    # error order: arguments left to right (first error wins), then operand types, then operand values, then the op
    ("order-eval-error-before-type", {"+": ["a", DIV0]}, E("div_zero")),
    ("order-left-error-wins", {"+": [DIV0, {"add_days": ["x", 1]}]}, E("div_zero")),
    ("order-type-before-div-zero", {"/": ["a", 0]}, E("type")),
    ("order-round-places-null-refused", {"round": [1, None]}, R("SPC-05.expr")),  # a literal: checked statically
    ("order-round-places-null-at-runtime", {"round": [1, V("/data/none")]}, E("type")),
    ("order-round-type-before-arg", {"round": ["a", {"+": [4, 5]}]}, E("type")),
    ("order-round-arg-before-range", {"round": [V("/data/huge"), {"+": [4, 5]}]}, E("arg"), HUGE),
    ("order-add-days-type-before-date", {"add_days": ["x", "1"]}, E("type")),
    ("order-add-days-date-before-arg", {"add_days": ["x", 1.5]}, E("date")),
    ("order-days-between-type-before-date", {"days_between": ["x", 1]}, E("type")),
    ("order-sum-length-before-items", {"sum": [V("/data/long")]}, E("range"), {"data": {"long": ["a"] * 501}}),
    # a calculator (SPC-05 test case): BMI from weight (kg) and height (cm), one decimal
    ("calculator-bmi", {"round": [{"/": [V("/data/weight"), {"*": [{"/": [V("/data/height"), 100]},
                                                                       {"/": [V("/data/height"), 100]}]}]}, 1]},
     22.9, {"data": {"weight": 70, "height": 175}}),
    ("calculator-bmi-no-height", {"round": [{"/": [V("/data/weight"), {"*": [{"/": [V("/data/height", 0), 100]},
                                                                              {"/": [V("/data/height", 0), 100]}]}]}, 1]},
     E("div_zero"), {"data": {"weight": 70}}),
    ("quiz-score", {"+": [{"if": [{"==": [V("/data/q1"), "b"]}, 1, 0]}, {"if": [{"==": [V("/data/q2"), "c"]}, 1, 0]}]},
     1, {"data": {"q1": "b", "q2": "a"}}),
    ("today-progress", {"min": [1, {"/": [V("/shared/checkins"), 7]}]}, 0.42857142857142855),
    ("today-deadline", {"add_days": [V("/today"), 0]}, "2026-12-16"),
]


def _same(a: Any, b: Any) -> bool:
    """Strict JSON equality: bool is not a number, 2 == 2.0, -0 == 0."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a is b
    if expr._isnum(a) and expr._isnum(b):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _case(name: str, e: Any, want: Any, model: Any = None) -> dict:
    if isinstance(want, R):
        errors = expr.validate(e)
        rules = {err[1:err.index("]")] for err in errors}
        if rules != {want.rule}:
            raise AssertionError(f"vector {name}: want refused {want.rule}, validate gave {errors}")
        return {"name": name, "expr": e, "refused": want.rule}
    if model is None:
        model = M if expr.walk(e) else {}
    value, code = expr.run(e, model)
    if isinstance(want, E):
        if code != want.code:
            raise AssertionError(f"vector {name}: want error {want.code}, got {value!r} / {code}")
        expect = {"error": want.code}
    else:
        if code is not None or not _same(value, want):
            raise AssertionError(f"vector {name}: want {want!r}, got {value!r} / {code}")
        expect = want
    return {"name": name, "expr": e, "model": model, "expect": expect}


def _dump(doc: dict, ascii_only: bool = False) -> bytes:
    """One case per line, keys sorted, UTF-8, shortest round-trip numbers: readable diffs, same bytes every run.
    `ascii_only` writes every non-ASCII character as a \\uXXXX escape (Unicode vectors: lone surrogates, invisible and
    combining characters stay visible and survive any editor or JSON parser)."""
    lines = [json.dumps(c, ensure_ascii=ascii_only, sort_keys=True, allow_nan=False) for c in doc["cases"]]
    head = json.dumps({k: v for k, v in doc.items() if k != "cases"}, ensure_ascii=ascii_only, sort_keys=True)
    return (head[:-1] + ', "cases": [\n' + ",\n".join(lines) + "\n]}\n").encode()


def expr_cases() -> list[dict]:
    cases = [_case(*c) for c in CASES]
    names = [c["name"] for c in cases]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate vector names")
    return cases


def sha256sums(files: dict[str, bytes]) -> bytes:
    return "".join(f"{hashlib.sha256(files[p]).hexdigest()}  {p}\n" for p in sorted(files, key=str.encode)).encode()


def build() -> dict[str, bytes]:
    """Every file under spec/vectors/, as bytes."""
    from . import space_vectors
    files = {"expr-v1.json": _dump({"format": FORMAT, "spec": "spec/EXPRESSIONS.md", "cases": expr_cases()})}
    files.update(space_vectors.build())
    from . import floor_vectors
    files["floor-v1.json"] = _dump({"format": floor_vectors.FORMAT, "spec": "spec/FORMAT.md#the-code-safety-floor",
                                    "cases": floor_vectors.cases()})
    files["floor-v2.json"] = _dump({"format": floor_vectors.V2_FORMAT, "spec": "spec/FORMAT.md#the-code-safety-floor",
                                    "cases": floor_vectors.v2_cases()}, ascii_only=True)
    from fidune_agents import schema_revs
    from . import canonical_vectors, schema_revs_vectors
    files["schema-revs-v1.json"] = _dump({"format": schema_revs_vectors.FORMAT, "spec": "fidune_agents/schema_revs.py",
                                          "present": schema_revs.PRESENT, "revisions": schema_revs_vectors.revisions(),
                                          "cases": schema_revs_vectors.cases()})
    files["canonical-json-v1.json"] = _dump({"format": canonical_vectors.FORMAT, "spec": "fidune_agents/canonical.py",
                                             "cases": canonical_vectors.cases()}, ascii_only=True)
    files["floor-long-v1.json"] = _dump({"format": floor_vectors.LONG_FORMAT,
                                         "spec": "spec/FORMAT.md#the-code-safety-floor",
                                         "max_text_chars": floor_vectors.safety.MAX_TEXT_CHARS,
                                         "cases": floor_vectors.long_cases()}, ascii_only=True)
    files["floor-space-v1.json"] = _dump({"format": floor_vectors.SPACE_FORMAT,
                                          "spec": "spec/FORMAT.md#the-code-safety-floor",
                                          "cases": floor_vectors.space_cases()}, ascii_only=True)
    files["floor-vi-v1.json"] = _dump({"format": floor_vectors.VI_FORMAT, "spec": "spec/FORMAT.md#the-code-safety-floor",
                                       "cases": floor_vectors.vi_cases()}, ascii_only=True)
    files["floor-money-v1.json"] = _dump({"format": floor_vectors.MONEY_FORMAT,
                                          "spec": "spec/FORMAT.md#the-code-safety-floor", "cases": floor_vectors.money_cases()})
    from . import review_vectors
    files["review-v1.json"] = _dump({"format": review_vectors.FORMAT, "spec": "fidune_agents/review.py",
                                     "cases": review_vectors.cases()})
    files["floor-es-v1.json"] = _dump({"format": floor_vectors.ES_FORMAT,
                                       "spec": "spec/FORMAT.md#the-code-safety-floor", "cases": floor_vectors.es_cases()})
    from . import surface_vectors
    files["surface-v1.json"] = _dump({"format": surface_vectors.FORMAT, "spec": "spec/surface.md",
                                      "cases": surface_vectors.cases()})
    from . import schema_vectors
    files["schema-rev2-v1.json"] = _dump({"format": schema_vectors.FORMAT, "spec": "spec/FORMAT.md#schema-revision-2",
                                          "cases": schema_vectors.cases()})
    from . import schema_rev3_vectors
    files["schema-rev3-v1.json"] = _dump({"format": schema_rev3_vectors.FORMAT, "spec": "spec/FORMAT.md#schema-revision-3",
                                          "supersedes": {"schema-rev2-v1.json": list(schema_rev3_vectors.SUPERSEDES)},
                                          "cases": schema_rev3_vectors.cases()})
    from . import schema_rev4_vectors
    files["schema-rev4-v1.json"] = _dump({"format": schema_rev4_vectors.FORMAT, "spec": "spec/FORMAT.md#schema-revision-4",
                                          "supersedes": {}, "cases": schema_rev4_vectors.cases()})
    from . import schema_rev5_vectors
    files["schema-rev5-v1.json"] = _dump({"format": schema_rev5_vectors.FORMAT, "spec": "spec/FORMAT.md#schema-revision-5",
                                          "supersedes": {k: list(v) for k, v in schema_rev5_vectors.SUPERSEDES.items()},
                                          "cases": schema_rev5_vectors.cases()})
    from . import schema_rev6_vectors
    files["schema-rev6-v1.json"] = _dump({"format": schema_rev6_vectors.FORMAT, "spec": "spec/FORMAT.md#schema-revision-6",
                                          "supersedes": {}, "tested_languages": list(schema_rev6_vectors.TESTED_LANGUAGES),
                                          "cases": schema_rev6_vectors.cases()})
    from . import cite_vectors
    files["cite-v1.json"] = _dump(cite_vectors.doc(), ascii_only=True)
    from . import review_gate_vectors
    files["review-gates-v1.json"] = _dump({"format": review_gate_vectors.FORMAT, "spec": "fidune_agents/gates.py",
                                           "cases": review_gate_vectors.cases()})
    from . import report_vectors
    files.update(report_vectors.build())
    from . import report_v2_vectors
    files.update(report_v2_vectors.build())
    from . import template_vectors as tv
    files["templates-v1.json"] = _dump(tv.templates_doc(), ascii_only=True)
    files["unicode-v1.json"] = _dump(tv.unicode_doc(), ascii_only=True)
    files["template-lint-v1.json"] = _dump(tv.lint_doc(), ascii_only=True)
    files["domain-parse-v1.json"] = _dump(tv.domain_doc(), ascii_only=True)
    files["csv-import-v1.json"] = _dump(tv.csv_doc(), ascii_only=True)
    from . import hosted_vectors
    files["hosted-v1.json"] = _dump(hosted_vectors.doc(), ascii_only=True)
    files["hosted-v2.json"] = _dump(hosted_vectors.doc_v2(), ascii_only=True)
    files["hosted-link-v1.json"] = _dump(hosted_vectors.doc_links(), ascii_only=True)
    from . import hosted_network_vectors
    files["hosted-network-v1.json"] = _dump(hosted_network_vectors.doc(), ascii_only=True)
    from . import sdk_vectors
    files["space-sdk-v1.json"] = _dump(sdk_vectors.doc(), ascii_only=True)
    files["space-sdk-v2.json"] = _dump(sdk_vectors.doc_v2(), ascii_only=True)
    from . import push_vectors
    files["push-v1.json"] = _dump(push_vectors.doc(), ascii_only=True)
    from . import materials_vectors
    files["materials-v1.json"] = _dump(materials_vectors.doc(), ascii_only=True)
    from . import edit_ops_vectors
    files["edit-ops-v1.json"] = _dump(edit_ops_vectors.doc(), ascii_only=True)
    files["push-v2.json"] = _dump(push_vectors.doc_v2(), ascii_only=True)
    from . import proposal_vectors
    files["proposal-v1.json"] = _dump(proposal_vectors.doc(), ascii_only=True).replace(b'"cases": [\n', b'"emit": [\n', 1)
    from . import space_formats_vectors as sfv
    files["publication-v1.json"] = _dump(sfv.publication_doc(), ascii_only=True)
    files["offer-v1.json"] = _dump(sfv.offer_doc(), ascii_only=True)
    files["sponsor-v1.json"] = _dump(sfv.sponsor_doc(), ascii_only=True)
    # B129 (SPC-37..45): the platform list, a byte copy of the cloud's control-plane/src/social-platforms.json that
    # fidune_agents/social.py reads (media --showcase, the personal Space doc's showcase.media).
    from . import experience_draft_vectors
    files["experience-draft-v1.json"] = _dump(experience_draft_vectors.doc(), ascii_only=True)
    from . import rule_vectors
    files["rules-v1.json"] = _dump(rule_vectors.doc(), ascii_only=True)
    from fidune_agents import social
    files["social-platforms-v1.json"] = social.FILE.read_bytes()
    files["SHA256SUMS"] = sha256sums(files)
    return files


def write(out: Path = OUT) -> int:
    for rel, data in build().items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print((out / "SHA256SUMS").read_text(), end="")
    return 0


def check(out: Path = OUT, want: dict[str, bytes] | None = None) -> list[str]:
    """The files under `out` that are not what this code makes. `want`: build()'s answer, when the caller has it."""
    if want is None:
        want = build()
    problems = [rel for rel, data in want.items() if not (out / rel).is_file() or (out / rel).read_bytes() != data]
    have = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} if out.is_dir() else set()
    return problems + sorted(have - set(want))
