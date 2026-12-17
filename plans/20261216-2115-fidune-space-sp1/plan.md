# Fidune Space SP-1 — fidune-agents (format, expressions, validator, templates)

**Goal.** The open format for Space SP-1 that the app (Swift) and cloud (TypeScript) both build on: `fidune.experience.v1` (kinds `experience`, `space`) beside `fidune.agent.v1`, a JSONLogic-subset expression language with a Python reference evaluator and canonical vectors, the Python validator extended for experience/Space packages, catalogue revision 3 (`leaderboard`), and five reference template packages that validate and play with zero model calls. BRD-STU v0.5 §6.15 (SPC-04..07, 10, 12..15), STD-38, STD-41, §7.28.

## Scope
- **In:** format spec + schema (SPC-04, SPC-07, SPC-15 fields, SPC-12 flag, SPC-13/14 shapes); expression spec, `fidune_agents/expr.py`, `spec/vectors/` + `SHA256SUMS` (SPC-05); validator rules + CLI (`validate`, `bundle`, `play`, `vectors`, `media`); `leaderboard` v1; five templates + one Space under `examples/space/`; release 0.2.0.
- **Out (later, no phases):** SP-2 hosted web bundle format, quarantine, player SDK (SPC-08, 09, 11, 19); SP-3 creator server functions (SPC-21); votes/polls; Rust port of experience rules (enclave never sees experiences); a Python Space service.
- **Unchanged:** `fidune.agent.v1`, its schema, `tests/parity/` (Rust sync in cloud `scripts/sync-studio-fixtures.sh` copies that folder whole, so experience fixtures stay out of it).

## Phases
| # | Phase | Effort* | Status |
|---|---|---|---|
| 01 | [Experience + Space format, JSON schema](phase-01-experience-format-and-schema.md) | 2 d | Done (2026-12-16), owner sign-off open |
| 02 | [Expression spec, Python reference evaluator, vectors](phase-02-expression-spec-evaluator-vectors.md) | 3 d | Done (2026-12-16), owner sign-off open |
| 03 | [Validator extension and CLI](phase-03-validator-extension.md) | 3 d | Done (2026-12-16) |
| 04 | [Catalogue rev 3, five templates, play vectors, release](phase-04-catalogue-templates-release.md) | 3 d | Done (2026-12-16), tag `v0.2.0` + sibling notice open |

\* Rough, one engineer, excluding review. 01+02 are on the critical path of both other repos: do them first.

## Order (this repo is the first dependency of both others)
- 01 + 02 land together as one "spec freeze" PR (format text, schema, `EXPRESSIONS.md`, `expr-v1.json`): unblocks **app phase 01** (Experience Codable, ExprEval conformance) and **cloud phase 01** (`space-expr.ts`, `readExperience`). Until merged, both siblings work from draft copies (their stated risk).
- 03 unblocks **cloud phase 01** step 4 (`studio-staff.ts submit` calls `python3 -m fidune_agents validate` on experience dirs) and fixes the refusal IDs the cloud maps to `bundle_expr` / `bundle_media`.
- 04 unblocks **app phase 02** (`leaderboard`, five fixtures), **app phase 06** (`today` block in a real fixture), **cloud phase 01** step 5 (fixtures) and **cloud phase 02** (`attempt_finish` recompute parity via `play-v1.json`).
- Release: tag `v0.2.0`; app and cloud pull `spec/vectors/**` + `examples/space/**/*.bundle.json` by SHA256SUMS.

## Cross-repo dependencies
- **bee-app-009-fidune** `plans/20261216-2115-fidune-space-sp1/` (branch `alpha`): phase-01 (model + evaluator), phase-02 (renderer, `leaderboard`), phase-05 (media/links), phase-06 (Today).
- **bee-app-009-fidune-cloud** `plans/20261216-2115-fidune-space-sp1/`: phase-01 (registry, `space-expr.ts`, `space-pkg.ts`, fixture sync), phase-02 (`attempt_finish` recompute, `space-wire.md`).

## Resolved across the three plans (2026-12-16, user accepted review recommendations)
1. Template ids `daily_challenge, calculator, quiz, tracker, chart` (`chart` template ≠ `chart` component).
2. Template bundles authored **only here**; app (`app/Scripts/sync-space-fixtures.sh`) and cloud (`scripts/sync-studio-fixtures.sh`) copy `spec/vectors/**` by SHA256SUMS.
3. `chart` v2 (experience-only, x = date|label, ≤ 60 points) in catalogue rev 3; `dataset.series` ≤ 60 points.
4. `checkin` service covers `join` + `checkin`; `count` (anonymous start/complete) is implicit for every experience, never declared.
5. Moves = ordered `[{set: <input pointer>, value}]`.
6. Decimals allowed in experiences (`SPC-05.number`), `SPK-02.number` stays agent-only.
7. No `random` op in v1; cloud's `seed` unused until a template needs shuffling.
8. Op names `not`, `concat` (no JSONLogic library compatibility claimed).
9. No progress sync in SP-1: no `progress` service; `personal` scope = device only.
10. Daily rounds and check-ins use the person's local date (`/today` from the device).
11. Ranking on any template with `scoring.score` (BRD has no template limit: SPC-06, SPC-12, STL-08); score = integer 0…1e9.
12. `/shared/*` names and shapes frozen **here** in phase 01 (cloud `space-wire.md` conforms): `/shared/best` (int|null), `/shared/rank` (int|null), `/shared/board` (= `leaderboard` data), `/shared/checkins` (int, days checked in).
13. Experience/space ids `^[a-z0-9][a-z0-9.-]{0,63}$` (≤ 64, fits cloud `PKG_ID` and the app URL slug).
14. YouTube playlists: any public id `^[A-Za-z0-9_-]{13,64}$` (BRD names playlists without a prefix rule); TikTok posts get the player too (SPC-13 ✅ B111).

## Unresolved questions (checked against raw/ and repos on 2026-12-16; only these are truly open)
1. Spec owner who pins vector SHAs: no person named in raw/ (format = Studio BRD capability C31).
2. Hub `tools/sources.json` for `agents` mirrors `spec/**` (vectors JSON would land in `raw/agents/`) and not `plans/**` — hub maintainers to add `plans/**/*.md` and exclude `spec/vectors/**`.
