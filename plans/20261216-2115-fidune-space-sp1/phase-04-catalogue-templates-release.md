# Phase 04 — Catalogue rev 3, five templates, play vectors, release

## Context links
- [plan.md](plan.md) · phases [01](phase-01-experience-format-and-schema.md), [02](phase-02-expression-spec-evaluator-vectors.md), [03](phase-03-validator-extension.md) · BRD-STU SPC-04, SPC-06, SPC-10, SPC-12, SPC-15, SNX-17
- Existing: `spec/FORMAT.md` "Catalogue revision 2", `examples/intake-coach/` (example layout), `fidune_agents/parity.py`, `pyproject.toml` (0.1.0), `.github/workflows/test.yml`
- App phase-02 (`leaderboard`, template → components), phase-06 (`today`); cloud phase-01 (fixtures, sync), phase-02 (`attempt_finish` recompute)

## Overview
- Date: 2026-12-16 · Priority: P0 · Implementation: Done (2026-12-16), not tagged · Review: Not started
- Catalogue revision 3 (experience-only: `leaderboard` v1, `chart` v2 — decided 2026-12-16); five template packages + one Space under `examples/space/`; Python `play()` reference and `play-v1.json` vectors (moves → result); invalid-package fixtures; release 0.2.0.

## Key Insights
- Templates are the SPC-04/SPC-06 proof and the shared fixtures for app + cloud → author once here (DRY), app/cloud copy bundles by SHA.
- Server recompute (cloud phase 02) and device runtime (app phase 01) must agree on moves → score → `play-v1.json` gives both one oracle.
- `play()` has no model, no transport; a test asserting `fidune_agents.models` is never imported in `play` = SPC-04 "zero model calls".

## Requirements
- `leaderboard` v1 settings `{version}`; data `{rows ≤ 50 [{rank, alias, score}], you {rank, score}|null, joined bool}`; aliases only from board rows (opted in, SPC-12). Experience-only.
- `chart` v2 (decided): data `{title, style bar|line, points ≤ 60 [{x: date|label ≤ 16, value}], as_of?}`.
- Templates (synthetic content, CC BY 4.0, BeeLabs as creator):
  - `daily-challenge`: `checkin` service, personal streak (no guilt copy), `today` block (next step due today, deadline end of day).
  - `calculator`: 2+ inputs, two formulas, result `stat_tile`; decimals; no services (SPC-05 test case).
  - `quiz-ranked`: 5 `choice_chips` steps, `scoring.score` formula, `ranked: true`, services attempts + rankings + share, `leaderboard`.
  - `tracker`: personal `list` (device only, no service), `form` entry, `chart` v2 over entries, `progress` to goal.
  - `research-chart`: `dataset {as_of, source_title, series}`, `chart`, text; no services.
  - `beelabs-space` (kind space): all five indexed, 3 pinned, one YouTube video, two links.
- Moves: `[{set: <input pointer>, value}]` ordered, ≤ 200, only `input: true` pointers; `play(pkg, moves, now, today) -> {model, result, events}` applies each move, recomputes formulas, fires rules, stops on `finish`.
- Vectors: `spec/vectors/play-v1.json` (≥ 3 move scripts per template incl. invalid move, extra moves after finish, replay, and cases exercising `goto`, `reveal`, rule order; cloud `space-play.ts` and app `ExperienceRuntime` both pass it); `spec/vectors/experience-v1/{valid,invalid}/*.bundle.json` + `expected.json` (rule IDs per invalid bundle); all in `SHA256SUMS`.
- Template bundles live in one place only: generated into `spec/vectors/experience-v1/valid/` (sources stay in `examples/space/`).

## Architecture
```
examples/space/{daily-challenge,calculator,quiz-ranked,tracker,research-chart}/experience.json
examples/space/beelabs-space/space.json
fidune_agents/play.py                play(); used by tests, `play` CLI, vectors.py
fidune_agents/vectors.py             + play-v1.json, experience-v1/ valid+invalid bundles, expected.json
fidune_agents/fidune-experience-v1.schema.json  + leaderboard v1, chart v2
fidune_agents/cli.py                 + `play <pkg> --moves FILE [--today D]`
spec/FORMAT.md                       + "Catalogue revision 3 (2026-12-16, experiences only)"
README.md                            + Space examples table, "Make your own experience"
pyproject.toml                       version 0.2.0, description mentions fidune.experience.v1
```

## Related code files
- Create: files above, `tests/test_play.py`, `tests/test_space_examples.py`
- Modify: `fidune_agents/vectors.py`, `cli.py`, schema, `spec/FORMAT.md`, `README.md`, `pyproject.toml`, `.github/workflows/test.yml` (digest of `spec/vectors/SHA256SUMS` in summary)
- Consumers (other repos, not here): cloud `scripts/sync-studio-fixtures.sh` copies `spec/vectors/**` → `control-plane/test/fixtures/space/`; app copies same into `app/Tests/StudioTests/Fixtures/space/` (app script to add, same pattern).

## Implementation Steps
1. Schema: `leaderboard`, `chart` v2; FORMAT.md rev 3 table.
2. `play.py` over `expr.evaluate`; tests incl. "no model import".
3. Author five templates + Space; `validate` each; `bundle` each ≤ 64 KB.
4. `vectors.py`: play + experience-v1 fixtures; `vectors --out`; CI `--check`.
5. README + FORMAT.md; bump 0.2.0; tag `v0.2.0`; tell app/cloud owners the SHA256SUMS digest.

## Todo list
- [x] Catalogue rev 3 in schema + FORMAT.md
- [x] play.py + CLI + tests
- [x] Five templates + Space
- [x] play-v1 + experience-v1 vectors, SHA256SUMS
- [x] README, version 0.2.0
- [ ] Tag `v0.2.0`, notify app + cloud owners of the SHA256SUMS digest (open: after review and merge)

## Success Criteria
- SPC-04: `daily-challenge` validates and `play` finishes with zero model calls (test).
- SPC-05: `calculator` evaluates offline to expected result; SPC-06: five templates authored as JSON only.
- SPC-12: `quiz-ranked` score from `play` = expected; client-sent `score` move refused (not an input pointer).
- SPC-15: `daily-challenge` `today` exprs give `next_step` for `/joined=true`, `/today` = due day.
- All vectors pass in app Swift + cloud TS (their phases).

## Risk Assessment
- 64 KB cap with dataset → research-chart ≤ 60 points per series; larger is SP-2 content domain.

## Security Considerations
- Synthetic content only; no real names, no PII (`validate --pii` in CI on examples).
- Media id is a public test video id chosen by BeeLabs; no URLs except two links.

## Implementation notes (2026-12-16)
- Files: `fidune_agents/play.py`, `fidune_agents/space_vectors.py` (called by `vectors.build`), schema (rev 3),
  `examples/space/{daily-challenge,calculator,quiz-ranked,tracker,research-chart,beelabs-space}`,
  `spec/vectors/play-v1.json` (26 cases, 3–9 per template), `spec/vectors/experience-v1/{valid (6), invalid (27),
  expected.json}`, CLI `play`, CI step `validate --pii examples/space/*` + digest of `SHA256SUMS`; tests
  `tests/test_play.py`, `tests/test_space_examples.py`; version 0.2.0 (`pyproject.toml`, `__init__`). Ids:
  `beelabs.daily-walk`, `beelabs.fuel-cost`, `beelabs.quick-quiz`, `beelabs.sleep-log`, `beelabs.active-minutes`,
  Space `beelabs`. Bundles 1.0–4.6 KB.
- Deviations:
  - `dataset.series` points are `{x, value}` (was `{x, y}`) with `x` ≤ 16 (was 24), the chart v2 point shape, so
    `/dataset/series` binds straight to `points`; `expr-v1.json` model follows (2 cases read `/value`; regenerated).
  - In experiences `chart` is `{version: 2}` only (v1 stays the agents' weekly chart).
  - Bind = slots: a component's data is `{slot: value}`; slots enforced only for `leaderboard` (`rows, you, joined`)
    and `chart` v2 (`title, style, points, as_of`).
  - `play(pkg, moves, now, today, joined, shared, personal)`: `personal` = device values of personal fields
    (needed to replay a streak); ignored-move reasons `finished|not_input|type|range`; attempt refused as a whole
    (`PlayError` `moves` for > 200 or malformed moves, `env` for bad env); events `goto`, `finish`, `reveal` (only a
    newly shown item), `ignored`; step rules fire when the step after the event differs from before; finish rules:
    `set`/`reveal` work; `result.today` = Today block over the final model. Written into FORMAT.md "Rules and moves".
  - Tracker appends by a move that sets the whole list (no append op in expressions v1); list `max` 60.
  - The Space's video is a placeholder: `aqz-KE-bpKQ` (Blender's open movie, CC BY), to be replaced by a BeeLabs video.
  - Tag not created (instruction for this run); `license.code` is `Apache-2.0`, `license.content` `CC-BY-4.0`.

## Review fixes 2026-12-17
- play: env validated (strict RFC 3339 `now`, `/shared` frozen shape, typed `personal`; personal null keeps the
  default); defaults normalised; rule `set` checked like a move (skipped → `{type: ignored, rule, reason}`); failing
  `when` is false; Today coerced (wrong type / progress outside 0..1 → null; `next_step` any string).
- Budget 200,000 node evaluations per attempt (`budget` refusal); expressions validated once; recompute only the
  formulas depending on the written field (+ `/step` readers after a step change), equal to a full recompute (test).
- play-v1.json expectations are whole, hand-written results compared by value; new packages `play-v1/budget` and
  `play-v1/rules`; new cases for env, huge-int move, rule writes, Today coercion, budget at limit / exceeded.
- Templates name their input fields explicitly; `.gitattributes` marks `spec/vectors/** -text`; spec says digests
  are over exact bundle bytes.

## Next steps
- App phase 02/06 and cloud phase 01/02 swap draft fixtures for `v0.2.0` copies; SP-2 bundle format starts from this spec.
