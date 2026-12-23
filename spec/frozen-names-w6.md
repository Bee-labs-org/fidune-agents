# Frozen names (W6): schema revision 5, `proposal-v1`, Space formats

Frozen 2026-12-21 (agents phase 23 step 1; lead plan D-69, D-70, D-78, D-80, D-85, D-90, D-91). Cloud ph33/34/37/40
and app ph37/42/43/45 start their wire work from this page. Later changes wait for W7. Frozen W1–W5 tags
(`hosted-v1`, `space-sdk-v1`, `schema-rev3`, `catalogue-rev5`, `schema-rev4`, `cite-v1`, `materials-v1`, `push-v1`,
`push-v2`, `edit-ops-v1`, `skill-v3`) and their vector files do not change.

**Tags** (one agents commit, D-1, set by the merge agent): `schema-rev5`, `catalogue-rev6`, `proposal-v1`,
`publication-v1`, `offer-v1`, `sponsor-v1`.

Common terms. *Clean text* = `surface.clean_text` (no control, bidi embedding/override/isolate, markup, entity, link,
bare domain or scheme in either text view). *Rights* = the media rights shape `{owner 1..80, licence: own | cc-by |
cc-by-sa | cc0 | licensed, release_ref? 1..80}`, `owner`/`release_ref` with a visible character (`media.rights_text_ok`).
*Canonical JSON* = keys sorted by code point, separators `,` `:`, UTF-8, no ASCII escaping. *UTC time* =
`YYYY-MM-DDTHH:MM:SSZ`. *Date* = `YYYY-MM-DD` (a real calendar date). Lengths are characters (code points).

## 1. Package schema revision 5 (`fidune.agent.v1`, enclave; EIF-E)

Additive; every revision 2–4 vector keeps its rule IDs (nothing superseded). Vectors:
`spec/vectors/schema-rev5-v1.json`, format `fidune.schema-rev5-vectors.v1` (the revision 4 shape).

| Field | Shape | Rule IDs |
|---|---|---|
| `sample` (SDS-15) | `{questions? 1..5, days? 1..7, levels? 1..3}` integers, closed | `SPK-02.schema` (type, bounds, unknown key); `SDS-15.sample`: at least one key; `days` needs a program (`programs` non-empty); `levels` needs `content.course` and is at most its module count |
| `min_catalogue` | 1..6 | `SUI-06.min`: `proposal` needs `min_catalogue` ≥ 6 |
| `ui.components.proposal` | `{version: 1}` | `SUI-06.min` (no capability needed) |

Lint (not a package rule; `validate --strict` and the submit pre-check; no Rust twin): **`STD-43.no_members_only`**
(error): no value anywhere under `content.*` has a key `members_only` (any value but `false`) or a key `access` /
`visibility` whose value is `members`, `members_only` or `members-only` (D-91: members-only items live in the Space
table behind an entitlement).

## 2. Catalogue revision 6: component `proposal` v1 (SSV-06)

`spec/components/proposal.v1.schema.json`; `since: 6`, `used_by: ["agents"]`. Item `c: "proposal"`, `v: 1`,
item id `proposal:<n>`, ≤ 4096 bytes canonical (as every item).

```
data = {
  id:        "p" + first 12 hex of sha256(canonical({title, items, expires_at, based_on})),
  title:     1..80, clean text,
  items:     [ {title 1..80 clean, kind: session | task | meal | reminder,
                at?: Date | "YYYY-MM-DDTHH:MM" (the person's local time; no offset),
                duration_min?: 1..600} ] 1..20,
  based_on:  {package_version, material?: material id, material_sha256?: 64 hex}   (both or neither),
  expires_at: UTC time,
  made_by:   {creator: manifest creator.name, agent: manifest id},
  out_of_date?: true                                                               (set on read, never emitted)
}
fallback = "<title>: <n> item(s), until <YYYY-MM-DD of expires_at>"
```

## 3. Runtime rule `proposal-v1` (Python reference `fidune_agents/proposal.py`; Rust cloud ph34, Swift via crate app ph42)

- **Emit** `proposal.emit(args, package, now, n)`: the model's `ui_show` args are `{title, items, expires_at,
  material?}` (closed). Code sets `id`, `based_on` (`package_version` = manifest `version`; `material_sha256` from the
  declared material) and `made_by`; the model never writes them. Refusals (the item is not drawn): **`SSV-06.proposal`**
  — shape, unknown key, 0 or > 20 items, a text that is not clean or fails the model output checks
  (`kit.model_text_ok`: pressure, PII, URL), an `at` that is not a real date / local date-time, `expires_at` not a UTC
  time, `expires_at` ≤ `now` or more than 90 days after `now`, `material` not a declared material, item over 4096 bytes.
- **Stale** `proposal.mark(item, current)`: `current = {package_version, materials: {id: sha256}}`. When
  `based_on.package_version` differs, or `based_on.material` is gone or its sha256 differs, the result has
  `out_of_date: true` and the notice **`SSV-06.stale`**. Never dropped, never an error (SSV-06 acceptance).
- Vectors: `spec/vectors/proposal-v1.json`, format `fidune.proposal-vectors.v1`:
  `{format, spec, package, emit: [{name, now, args, expect: {item} | {rules}}], mark: [{name, item, current,
  expect: {out_of_date, notices}}]}`.

## 4. Space formats (Space table; plane + app validate; never in a package or the enclave, D-19)

### `fidune.publication.v1` (SSV-01/05/13/18/25; `fidune-publication-v1.schema.json`)

```
{format, id ^[a-z0-9][a-z0-9-]{0,63}$, space (same id pattern), title 1..120, kind: article | analysis,
 issue: bool, version ≥ 1,
 blocks [1..200]: {type: "text", text 1..4000}
                | {type: "heading", text 1..120}
                | {type: "chart_v2", chart: <chart v2 data, spec/components/chart.v2.schema.json>}
                | {type: "dataset_table", dataset: dataset id}
                | {type: "open_experience", experience: experience id, label 1..40},
 datasets [0..10]: {id, title 1..120, source 1..200, rights, as_of: Date, sha256,
                    columns [1..20] of strings 1..40, rows [0..5000] of [cell] (cell: string ≤ 200 | number | null,
                    one per column)},
 corrections [0..50]: {version ≥ 2, at: UTC time, nature 1..200},
 made_by: {creator 1..80, agent?: agent id, reviewed_by? 1..80},
 sponsor?: sponsor-v1,
 members_only?: bool (default false; added 2026-12-22, W7)}
```

Record ≤ 1 MiB canonical (`SSV-01.size`). Rules: `SSV-01.schema` (shape); `SSV-01.rights` (a dataset without rights,
or rights text that fails `rights_text_ok`); `SSV-01.dataset` (dataset ids unique; `sha256` = sha256 of
canonical `{columns, rows}`; a row's length ≠ columns; a `dataset_table` names an unknown dataset; a dataset no block
shows is allowed); `SSV-01.text` (any title, text, heading, label, source, nature, column or creator/reviewer name not
clean); `SSV-01.correction` (correction versions unique, ascending, each ≤ `version`; `version` > 1 needs a
correction for that version; times ascending); `SSV-18.made_by` (a text that says "reviewed by" without
`made_by.reviewed_by`; `reviewed_by` equal to `creator`); `SSV-30.*` for `sponsor`. Shown label for who made it is
fixed: `Made by <creator>[ · Reviewed by <reviewed_by>]`.

### `fidune.offer.v1` (SSV-16/17; `fidune-offer-v1.schema.json`)

```
{format, id, space, title 1..120, version ≥ 1, level: basic | pro,
 recurs: {every: week | month, weekday?: 0..6 (week only; 0 = Monday), day?: 1..28 (month only), first_on: Date},
 delivers: creator | agent | both, personalised_from [0..10] of ^[a-z][a-z0-9_.]{0,39}$,
 allowance: {runs 1..100}, human?: {kind: review | reply, within_hours 1..336},
 missing_info 1..300, on_cancel 1..300, on_missed 1..300,
 price: {kind: free | credits | membership | iap, credits?: 1..100000, product?: ^[a-z0-9][a-z0-9._-]{0,99}$},
 places?: ≥ 1, backup_reviewer: false,
 members_only?: bool (default false; added 2026-12-22, W7),
 complaint_days?: 1..120 (≥ 14), refund_decided_by?: fidune | apple   (SSV-45; added 2026-12-24; both required on
                                                                        a paid offer)}
```

Rules: `SSV-16.schema`; `SSV-16.text` (texts not clean); `SSV-16.terms` (`weekday` only with week, `day` only with
month; `free` has no credits/product; `credits` needs `credits` and no product; `membership`/`iap` need `product` and
no credits; `human` needs `delivers` creator or both); **`SSV-16.basic_time`**: a `basic` offer sets no `weekday`,
`day` or `human`, and no text names a clock time (`H[H][:MM] am|pm`, `HH:MM`); its delivery line is the fixed
"Ready when you next open Fidune" (STV-37). **`SSV-45.promises`** (2026-12-24): a paid offer (credits, membership,
iap) states `complaint_days` and `refund_decided_by`, the latter equal to its kind's value (credits `fidune`;
membership, iap `apple`; BRD-TRS §D); a free offer sets no `refund_decided_by`. **`SSV-45.floor`**: `complaint_days`
≥ 14 (BRD-TRS TBC-03).

### `sponsor-v1` (SSV-30; `{brand, category}`)

`brand` 1..60 clean text; `category`: `apparel | books | education | equipment | food | drink | home | media |
outdoors | software | sports | travel | other | alcohol | gambling | tobacco | medicines | financial`, closed.
Rules: `SSV-30.schema`, `SSV-30.text`; **`SSV-30.regulated`**: `alcohol`, `gambling`, `tobacco`, `medicines`,
`financial` are refused (STV-45). `SSV-30.where`: allowed only on an experience (`kind: experience`; a
`daily_challenge` is a challenge), a publication or a series; never on a Space (`kind: space`), an offer or a package.
Label is fixed: `Sponsored by <brand>` (never creator text; ranking never reads it).

### Additive changes to existing formats

- `fidune.experience.v1`: optional `sponsor` (sponsor-v1) on `kind: experience` only; rules as above. Readers that
  refuse unknown keys update in the same wave (cloud ph33, app ph37).
- Release record (SSV-05, `hosted.surfaces_problems`): `surfaces_tested [0..8] {surface: phone | tablet | mac,
  app_build 1..40, tested_on: Date, by: staff | creator}`, surfaces unique; rule `SSV-05.surfaces`. "Works in
  Fidune" is shown only when the list is non-empty. The `fidune.hosted.v1` bundle and its digest are unchanged.

## Clarifications (2026-12-21, from the reference; no name changed)

Written once the Python reference and vectors existed; the vectors decide any doubt.

1. `space` and `open_experience.experience` use the experience.v1 id pattern `^[a-z0-9][a-z0-9.-]{0,63}$` (a Space is
   an experience.v1 record, whose ids may hold dots). Publication and offer `id` keep `^[a-z0-9][a-z0-9-]{0,63}$`.
2. `datasets` and `corrections` are required arrays (may be empty). A missing dataset `rights` is `SSV-01.rights`, not
   a schema error. Correction versions are exactly 2..`version` in order (every later version says what changed).
3. `sponsor` inside a publication or an experience is checked by `sponsor.py`, so its refusals are `SSV-30.*`, never
   `SSV-01.schema` / `SPK-02.schema` (except a non-object sponsor on an experience: `SPK-02.schema`).
4. `SSV-16.basic_time` clock times: `H[H]:MM` (0..23:59) or `H[H][:MM]` 1..12 with am / pm / a.m. / p.m., matched on
   the text views and their NFKC forms (fullwidth digits count).
5. `proposal-v1.json` also carries `rule`, `stale`, `max_items`, `max_days`. An item's `at` is never compared with
   `now`; only `expires_at` is. `now` that is not a UTC time is the caller's error, not `SSV-06.proposal`.
6. `STD-43.no_members_only` ignores case and surrounding spaces of the `access` / `visibility` value and applies to
   agent packages only (`format: fidune.agent.v1`).
7. Vector files: `schema-rev5-v1.json`, `proposal-v1.json`, `publication-v1.json` (with `surfaces` cases for
   `SSV-05.surfaces`), `offer-v1.json`, `sponsor-v1.json`. Formats and shapes: spec/FORMAT.md "Schema revision 5" and
   "Space formats".
