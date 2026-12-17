# Phase 01 — Experience + Space format, JSON schema

## Context links
- [plan.md](plan.md) · BRD-STU SPC-01, SPC-04, SPC-06, SPC-07, SPC-12..15, STD-38, STD-41 (hub `raw/app/BRD/BRD_APP-009-STU_Fidune-Studio.md` §6.15)
- Existing: `spec/FORMAT.md` (bundle `fidune.bundle.v1`, SPK-03, catalogue rev 2), `fidune_agents/fidune-agent-v1.schema.json`, `fidune_agents/schema.py` (supported keyword subset)
- App: bee-app-009-fidune `plans/20261216-2115-fidune-space-sp1/phase-01-experience-model-and-evaluator.md`; cloud: bee-app-009-fidune-cloud `…/phase-01-experience-packages-and-registry.md`

## Overview
- Date: 2026-12-16 · Priority: P0 (first dependency of app + cloud) · Implementation: Done (2026-12-16) · Review: Not started
- Write `fidune.experience.v1` (kinds `experience`, `space`) into `spec/FORMAT.md` and a schema `fidune_agents/fidune-experience-v1.schema.json`. Text + schema only; rules code is phase 03.

## Key Insights
- Same bundle (`fidune.bundle.v1`, ≤ 64 KB/64 files, canonical JSON digest); cloud `readBundle` branches on `manifest.format` → no new bundle format.
- `schema.py` supports `additionalProperties` as boolean only (no `patternProperties`, `$ref`, `oneOf`) → every creator-named collection is an **array of `{id, …}`** (like `forms`), never a free-key map. Expression subtrees are schema `{}` and checked by `expr.py`.
- Everything inline in the manifest (no `files` for experiences): fewer paths, no SPK-05 file rules, simpler bundle.
- Templates are layouts by job (STD-28): manifest gives data + bindings, the app's template draws them. One catalogue (`fidune.native.v1`) for `needsNewerKit`; experience components carry `{version}` only (agent-only settings like `stats`/`series` not allowed).

## Requirements
- Folder: `experience.json` (kind `experience`) or `space.json` (kind `space`); one-file `.json` and `*.bundle.json` also load. Exactly one manifest per folder.
- Common: `format`, `kind`, `id` (`^[a-z0-9][a-z0-9.-]{0,63}$`, ≤ 64 — shorter than agents' 120 so it fits cloud `PKG_ID` and the app URL slug), `version` (semver), `name`, `summary`, `creator {name, url?}`, `license`, `audience.min_age` 18–21 (SAG-04), `accent` (SNX-06 enum), `media[]`, `links[]`.
- `media[]` ≤ 12: `{provider: youtube|tiktok, kind: video|playlist|post, id, title}`; never URL or markup (SPC-13).
- `links[]` ≤ 16: `{title ≤ 60, url}` https only; shown only in the links section (SPC-14).
- **kind `experience`:** `template` ∈ {`daily_challenge`, `calculator`, `quiz`, `tracker`, `chart`} (cloud enum); `ui {catalog, components {id: {version}}, fallback: update}`; `data[]` `{id, type: number|string|bool|date|list, scope: session|personal, default?, min?, max?, input?: true}` (SPC-07); `formulas[]` `{id, expr}`; `rules[]` `{on: input|step|finish|open, when?: expr, do: [{set|goto|finish|reveal}]}`; `steps[]` `{id, title?, show: [{c, bind {slot: pointer|expr}}] ≤ 4}`; `content` (template text: questions, prompts, labels); `dataset?` `{as_of: YYYY-MM-DD, source_title, series[] ≤ 60 points}` (SPC-04 dated snapshot; chart v2 limit); `services[]` ⊆ {attempts, rankings, checkin, share} (SPC-10; `checkin` includes join; `count` implicit, never declared); `ranked: bool` + `scoring {score: <formula id>, label: "For fun"}` (SPC-12; any template; score must evaluate to an integer 0…1e9); `today {available, progress, next_step, deadline}` exprs (SPC-15, app phase 06 names).
- **kind `space`:** `cover {symbol}` (SF Symbol name from a fixed list, no image), `experiences[]` ids (index, ≤ 64), `pinned[]` ⊆ experiences (≤ 6), `agents[]` ids (≤ 12).
- Model pointers (read by exprs, written by rules): `/data/<id>`, `/formulas/<id>` (read-only), `/content/…`, `/dataset/…`, `/now`, `/today`, `/joined` (supplied by runtime). Shared, read-only, frozen here (cloud wire conforms): `/shared/best` (int|null, `attempts`), `/shared/rank` (int|null, `rankings`), `/shared/board` (`leaderboard` data `{rows[{rank, alias, score}] ≤ 50, you, joined}`, `rankings`), `/shared/checkins` (int, `checkin`).
- Rule semantics written out (used by `play` and both runtimes): `set` writes an input/session/personal pointer; `goto` moves to a step id; `reveal` makes a hidden step component visible; `finish` ends the attempt (later moves ignored); rules fire in declared order, formulas recomputed after each `set`.
- No `prize`, `reward`, `payout` field exists (unknown keys refused, SPK-02.schema).

## Architecture
```
spec/FORMAT.md                                 + "Fidune Space experiences (fidune.experience.v1, proposed 2026-12-16)":
                                                 layout, fields, pointers, scopes, Today, media/links, rule IDs table
spec/EXPRESSIONS.md                            (phase 02) linked from FORMAT.md
fidune_agents/fidune-experience-v1.schema.json one schema, both kinds (kind-specific required fields checked in phase 03)
```

## Related code files
- Modify: `spec/FORMAT.md`, `pyproject.toml` (package-data already `*.json`, no change expected), `README.md` (one table row + "Make your own experience")
- Create: `fidune_agents/fidune-experience-v1.schema.json`
- Read: `fidune_agents/schema.py` (keyword subset), `fidune_agents/fidune-form-v1.schema.json` (array-of-ids pattern)

## Implementation Steps
1. Draft the FORMAT.md section with one minimal calculator manifest example (inputs, two formulas, result card — the SPC-05 test case).
2. Write the schema using only `schema.py` keywords; `$id` `fidune.experience.v1`.
3. Pointer table + scope table (session = memory; personal = device only, never synced or sent in SP-1; shared = service results, read-only).
4. Today block: types (`available` bool, `progress` 0..1 number, `next_step` string from `content`, `deadline` date|null); `joined` is runtime input.
5. Review with app phase 01 + cloud phase 01 owners; freeze with phase 02 in one PR.

## Todo list
- [x] FORMAT.md section + calculator example
- [x] fidune-experience-v1.schema.json
- [x] Pointer, scope, Today tables
- [ ] Sibling owners sign off field names (open: needs the app + cloud owners)

## Success Criteria
- SPC-04: format expresses a challenge with no agent, no model field, dated `dataset.as_of`.
- SPC-07/12/13/14/15: each has a named field with fixed values in schema.
- `python3 -m fidune_agents parity --check` unchanged (agent format untouched).

## Risk Assessment
- Field churn after app/cloud start → spec-freeze PR reviewed by both owners; later changes additive only.
- Template rigidity → accepted by §7.28; generic `steps/show/bind` leaves room inside each template.

## Security Considerations
- No code, markup, URL fields except `links[].url` and `creator.url`; `additionalProperties: false` everywhere.
- Personal data never declared with a creator-readable scope; no field for identity, Mind or usernames (SPC-02, SPC-07).

## Implementation notes (2026-12-16)
- `steps[].show[].bind` is an array `[{slot, value: expr}]` (schema.py has no free-key maps); a pointer binding is `{"var": [...]}`. Show items gained optional `id` + `hidden` (targets of `reveal`).
- Added runtime pointer `/step` (current step id, read-only) so rules can branch per step.
- `ui.components` for experiences: `button, choice_chips, form, chart, stat_tile, progress, check_in` at `{version: 1}` (app phase 02 names); `leaderboard` + `chart` v2 come in phase 04.
- `accent` tokens and `cover.symbol` list are proposals (no list in raw/); `content` is the one free-form object (phase 03 walks it).

## Next steps
- Phase 02 fills `EXPRESSIONS.md`; phase 03 enforces cross-field rules.
