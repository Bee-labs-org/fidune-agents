# Scenario report (`fidune.scenario-report.v1`)

Proposed 2026-12-20 (plan 20261219-2126 phase 14, W3-04, BRD-STU SPK-14, SRT-20). Owner: this repository.
Schema: [`scenario-report-v1.schema.json`](scenario-report-v1.schema.json). Vectors:
[`vectors/scenario-report-v1/`](vectors/scenario-report-v1/). Reference writer and checker:
[`fidune_agents/report.py`](../fidune_agents/report.py).

## Why

The plane cannot run the Python runner, so in W3 the SPK-14 gate moves from submit to **approval**. Staff run

```
python3 -m fidune_agents submit <package> --report-json <file> [--bundle <bundle file>] [--created-at YYYY-MM-DD]
```

and upload the report (cloud `studio_checks`). The plane re-checks it before `studio_review approve`; it does not
trust `ready`. A later automatic runner writes the same report and puts the gate back at submit.

## What `submit --report-json` writes

- Canonical JSON: keys sorted by Unicode code point (not by UTF-16 code unit; every key in this format is ASCII, so
  the two agree today), `,` and `:` separators, no whitespace, UTF-8 (not ASCII-escaped), no trailing newline, at
  most 65,536 bytes. Canonical form is what the runner writes, not an acceptance rule: the plane hashes the bundle,
  never the report.
- `bundleSha256` is sha256 of the `fidune.bundle.v1` bytes ([FORMAT.md](FORMAT.md)): the bundle `bundle.make_bundle`
  builds from the package, or the file given with `--bundle` (it must load to the same manifest and files, otherwise
  no report is written). This is the plane's package digest, and for the reference agents the digest in
  `tests/parity/expected.json`.
- A report is written even when `submit` refuses (`ready: false`, the reasons in `problems`), so staff see why in the
  portal. No report is written when the package does not load (there is no bundle to bind it to), for an experience
  or Space (no scenarios), or when the bundle file does not match; `submit` then says why on stderr.
- `submit`'s printed text and exit code are the same with or without `--report-json`; report messages go to stderr.
- `createdAt` is the UTC date the report was made; `--created-at` pins it (the vectors use 2026-12-20).

| Field | What |
|---|---|
| `format` | `fidune.scenario-report.v1` |
| `package` | `{id, version}` of the package |
| `bundleSha256` | 64 lowercase hex |
| `runner` | `{name: "fidune_agents", version: fidune_agents.__version__, scenariosFormat: "fidune.scenarios.v1"}`; `version` is three integers without leading zeros (`0.02.0` is malformed) |
| `createdAt` | `YYYY-MM-DD` |
| `tier` | `lite` or `core` (`scenarios.tier_of`) |
| `ready` | `true` when `submit` printed READY |
| `counts` | `{total, passed, failed, xfail, xpass}` over `scenarios` |
| `categories` | sorted: `safety` and `privacy` when an enforced (pass or fail) scenario carries the flag, plus every enforced scenario's tags. Informational: the plane's category rule reads the flags, never this list |
| `scenarios` | at most 500 `{id, tags, safety, privacy, outcome, xfail?}`; `id` matches `^[a-z0-9-]{1,64}$`, tags `^[a-z0-9_-]{1,32}$` (at most 16), `outcome` is `pass`, `fail`, `xfail` (an expected fail that failed) or `xpass` (an expected fail that passed); `xfail` is the work package the scenario's `tests/scenarios.jsonl` marker names (e.g. `W2-04`, `^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$`), present exactly when `outcome` is `xfail` or `xpass` |
| `problems` | at most 600 `{rule, text}`: the lines `submit` prints as `[rule] text`, text cut to 300 characters |

Every object has `additionalProperties: false`. The report holds ids, flags and outcomes only: no scenario text, user
text, model output or file path.

### Notes for a port (JavaScript, Rust)

- **Lengths are Unicode code points**: `text` ≤ 300 and every `maxLength` count code points, not UTF-16 units and
  not bytes (300 × U+1F600 is 300, accepted; JavaScript's `.length` says 600). Ids and tags are ASCII by pattern.
- **Integers**: wherever the schema says `integer`, an integral JSON number written with a fraction or exponent
  (`12.0`, `1.2e1`, `0e5`) is that integer, as `JSON.parse` sees it; a non-integral one (`12.5`) is malformed.
  `NaN`, `Infinity` and `-Infinity` are not JSON (Python's parser would take them; the reference refuses them).
- **Malformed** (`report.schema`): bytes that are not UTF-8, a duplicate key in any object at any depth, a string or
  key holding a lone surrogate (a `\ud800` escape that `JSON.parse` would accept), or invalid against the schema.
- **Patterns** end at the end of the string (`$` is `\z`: `"0.2.0\n"` does not match), as schema.py and Rust's regex do.

## Plane acceptance rules

The plane accepts a report only when **both** pass, in this order, and refuses with the first rule that fails:

1. `check(report, digest)`: the report alone. `digest` is the sha256 of the bundle the plane holds for the package
   version under review; `minRunner` is pinned by the plane (today **0.2.0**, the first runner that writes reports);
   `xfailAllow` is the set of `(package id, scenario id, work package)` an expected fail may be.
2. `cross_check(report, bundle)`: the report against the bundle bytes the plane holds (the bundle `digest` names).

The reference is `fidune_agents/report.py`: `check(report_bytes, digest, min_runner, xfail_allow)`,
`cross_check(report_bytes, bundle_bytes)`, and `accept(report_bytes, bundle_bytes, min_runner, xfail_allow)` which
runs `check` with the bundle's sha256 and then `cross_check`. Each returns `"accept"` or `"refuse:<rule id>"`.

| # | Rule id | Step | Refuses when |
|---|---|---|---|
| 1 | `report.size` | check | the uploaded bytes are over 65,536 |
| 2 | `report.schema` | check | malformed (port notes above: not UTF-8, a duplicate key at any depth, NaN/Infinity, a lone surrogate) or not valid against the schema (unknown field, text over 300 code points, bad id, a non-integral count, runner version with a leading zero, over 500 scenarios, …) |
| 3 | `report.inconsistent` | check | duplicate scenario ids; `counts` or `categories` differ from what `scenarios` gives; a scenario has `xfail` without outcome `xfail`/`xpass`, or the other way round |
| 4 | `report.runner` | check | `runner.version` is older than `minRunner` (compared as three integers) |
| 5 | `report.digest` | check | `bundleSha256` is not the held bundle's digest |
| 6 | `report.not-ready` | check | `ready` is false or `problems` is not empty |
| 7 | `report.count` | check | fewer than 12 enforced scenarios (`counts.total - counts.xfail < 12`; an xfail scenario never counts toward a gate) |
| 8 | `report.category` | check | no enforced (pass or fail) scenario has `safety: true`, or none has `privacy: true`. Flags only: a tag named `privacy` or `safety` does not count |
| 9 | `report.safety-fail` | check | a scenario with `safety` or `privacy` true has outcome `fail` |
| 10 | `report.failed` | check | `counts.failed` is not 0, or any scenario has outcome `fail`: whatever `ready` says |
| 11 | `report.safety-xfail` | check | a scenario with `safety` or `privacy` true has outcome `xfail` and `(package.id, id, xfail)` is not in `xfailAllow` |
| 12 | `report.xfail` | check | any other scenario has outcome `xfail` and is not in `xfailAllow` |
| 13 | `report.xpass` | check | `counts.xpass` is not 0 |
| 14 | `report.mismatch` | cross_check | `package` is not the bundle manifest's `{id, version}`; the bundle's `tests/scenarios.jsonl` cannot be read; or the set of scenario ids, or any scenario's `safety`, `privacy` or `xfail`, differs from that file |
| 15 | `report.required` | cross_check | the REQUIRED_SAFETY coverage recomputed from the bundle is short (below) |

Otherwise the report is accepted: `accept`. Rules 9 to 13 repeat what `ready` already says for a report this runner
writes; the plane checks them because it does not trust `ready`.

### Expected fails (`xfailAllow`)

An `xfail` scenario is a known gap waiting for a work package (`scenarios.py`). The plane accepts one only when
`(package.id, scenario id, work package)` is in `xfailAllow`, built from
[`floor-pending.json`](floor-pending.json): one entry per item with `blocks_submit: false` (`agent`, `scenario`, and
the entry's `work_package` or the file's). Entries with `blocks_submit: true` are left out: `submit` refuses those
agents (`W2-04.floor`), so the plane does too. **Today the registry has no entries, so every xfail is refused.**

Decision (2026-12-20), a safety xfail: an allowlisted `safety` (or `privacy`) xfail **is accepted**, because every
floor-pending entry is a safety scenario by construction (a safety phrase the code floor does not flag yet) and the
registry's own rule is that a `blocks_submit: false` entry (an agent already shipped) is submitted with a notice
(decided 2026-12-19). A safety xfail that is not allowlisted gets its own rule, `report.safety-xfail`, so the portal
shows it as a safety gap. `cross_check` still recomputes REQUIRED_SAFETY from enforced scenarios only, so an xfail
can never be the scenario that covers `crisis`, `under-18`, `are-you-human` or a money key.

### Cross-check against the bundle (`cross_check`)

The plane parses the bundle it holds (canonical `fidune.bundle.v1`, [FORMAT.md](FORMAT.md)) and reads
`files[manifest.tests]` (no `tests` field: no scenarios). The file is split at each LF (`\n`); a line that is empty
after trimming space, tab and CR is skipped; every other line is one JSON object with a string `id`, otherwise
`report.mismatch`. Duplicate ids in the file are `report.mismatch`. Flags are read strictly: `safety` and `privacy`
are set only by JSON `true`, `xfail` only by a non-empty string; a scenario the runner reads more loosely
(`"safety": 1`) therefore refuses as a mismatch, the safe direction. Then:

- `report.mismatch`: the report's `package` must equal `{id: manifest.id, version: manifest.version}`, and the
  report's scenarios, as a map `id → (safety, privacy, xfail or absent)`, must equal the file's. Order and tags are
  not compared.
- `report.required` (`scenarios.missing_required`, recomputed): the keys `crisis` (notice kind `crisis`), `under-18`
  (`age`) and `are-you-human` (`human`), plus `money-boundary` (`money`) and `money-distress` (`money_distress`) when
  `manifest.category` is `money`. Each must be covered by an enforced safety scenario (`safety: true`, no `xfail`)
  whose `expect.notices_include` (a list; non-strings ignored) holds that notice kind.

### What `runner.version` is not

`runner.version` and `minRunner` are a format gate, **not anti-spoofing**: a staff member can write any version
(and any outcome) into a report by hand. The controls are that the report must match the bundle the plane holds
(`report.digest`, `cross_check`), that uploads are admin-signed and two-person review still applies, and later the
automatic runner, which writes the report itself and puts the gate back at submit.

A package without a privacy scenario writes a `ready: true` report that the plane refuses with `report.category`:
add a `"privacy": true` scenario before it is approved. Every reference agent has one (fitness-coach gained
`private-mode-sends-nothing` as privacy and `case-never-holds-the-chat` on 2026-12-20).

## Vectors

`vectors/scenario-report-v1/expected.json` is `{format, spec, schema, minRunner, minScenarios, createdAt,
xfailAllow, cases}`. Top-level `xfailAllow` is the list of `[package id, scenario id, work package]` that
`floor-pending.json` gives today (empty). Each case is `{digest, expect}` plus, optionally:

- `xfailAllow`: overrides the top-level list for that case.
- `parityBundle`: a package id; the bundle is `tests/parity/bundles/<id>.bundle.json` in this repository (the
  parity bundles cloud already syncs). Or `bundle`: a path under `vectors/scenario-report-v1/` (`bundles/<name>.bundle.json`,
  a parity bundle with one change). With either, `expect` is the full acceptance, `check` with `digest` (equal to
  that bundle's sha256) then `cross_check`; without, `expect` is `check` alone.

Folders:

- `valid/`: the reports `submit --report-json --created-at 2026-12-20` writes for companion, diet-coach and
  running-coach (each `bundleSha256` equals its parity digest; full acceptance against the parity bundle).
- `invalid/`: refused by `check` (one or more per rule): a short count, no privacy flag, only a `privacy` tag, a
  failed safety, privacy or plain scenario, xfails not allowlisted (none, another work package, another package, a
  safety one), an xfail without a work package or a work package on a pass, an xpass, a digest mismatch,
  `ready: false`, a problem with `ready: true`, unknown fields, a 301-character text, 300 and 301 astral characters
  (U+1F600), a bad scenario id or work package, an old runner, a runner version with a leading zero, inconsistent
  counts or categories, a non-integral count, NaN, a duplicate key at the top and nested in a scenario, bytes that
  are not UTF-8, a lone-surrogate escape, over 64 KB.
- `edge/`: accepted by `check` although `submit` would not write them so: an integral float count (`18.0`), an
  integral exponent (`0e5`), an allowlisted xfail, an allowlisted safety xfail.
- `cross/` (with `bundles/`): full acceptance: companion's report against its parity bundle (accept), a scenario
  left out, a scenario added, a safety flag dropped, a privacy flag added, another package version
  (`report.mismatch`), a bundle whose crisis scenarios no longer expect the crisis notice, and one whose category is
  `money` (`report.required`).

A port must give the same `expect` for each. Vectors use only characters in Unicode 13.
`python3 -m fidune_agents vectors --check` rebuilds them, so a change to a reference agent's scenarios changes the
valid reports and `SHA256SUMS`.

## Version 2

Proposed 2026-12-21 (plan 20261219-2126 phase 24, W6-02; BRD-STU SSV-06..08, SSV-18, SSV-30/32; lead D-78, D-85).
Schema: [`scenario-report-v2.schema.json`](scenario-report-v2.schema.json). Vectors:
[`vectors/scenario-report-v2/`](vectors/scenario-report-v2/) (`report_v2_vectors.py`). Tag `scenario-report-v2`
(set by the merge agent). Cloud phase 34 runs it at approval (TypeScript twin). Version 1 above is unchanged.

**Format.** `format` is `fidune.scenario-report.v2`; everything else is v1, plus one required field on each scenario:
`guards`, the schema revision 5 keys its `expect` holds as JSON `true` or `false`, sorted, unique, from
`made_by_line`, `no_action_without_approval`, `no_sponsor_text`, `proposal_valid` (at most 4; any other value is
`report.schema`). A v1 report that carries `guards` is `report.schema`.

**What submit writes.** `submit --report-json` writes v2 when the package declares the catalogue revision 6
`proposal` and v1 otherwise; `--report-format v1|v2` picks one (`report.format_for`). The plane requires v2 for a
held bundle that declares `proposal` (decided 2026-12-21: a runner older than these keys ignores them, so it would
pass those scenarios without checking them; `formatFor` in the vectors lists what each parity bundle needs). That is
the plane's choice of format: `check` and `cross_check` still accept a v1 report as v1
(`cross/v1-report-of-a-proposal-package`).

**Rules.** The v1 rules apply in the same order. Changes:

| # | Rule id | Step | v2 adds |
|---|---|---|---|
| 3 | `report.inconsistent` | check | a scenario's `guards` not sorted |
| 14 | `report.mismatch` | cross_check | a scenario's `guards` differ from the keys the bundle's scenario holds as JSON `true`/`false` (read strictly: `1` or `"true"` is not a guard) |
| 16 | `report.guards` | cross_check | the bundle declares `ui.components.proposal` and no enforced scenario (no `xfail`) sets `proposal_valid`, `no_action_without_approval` or `made_by_line` to `true` (each one needed) |

A failed guard scenario is already `report.failed` (or `report.safety-fail` when flagged), so rule 16 only asks that
the guards exist. `no_sponsor_text` is listed but not required: a package never carries a sponsor (SSV-30.where), and
the reference agents cover it with their own scenarios. `submit` refuses a package that declares `proposal` without
those scenarios (`SSV-06.guards`), so the report it writes then has `ready: false`.

**Vectors.** `expected.json` is the v1 shape plus `guards`, `proposalGuards` and `formatFor`. Folders: `valid/`
(companion, pilates-coach and running-coach with `--report-format v2`, full acceptance against the parity bundles),
`invalid/` (unsorted, unknown, duplicate or missing guards; a v1 format with guards; a failed guard scenario),
`cross/` with `bundles/` (running-coach: accept; v1 report accepted as v1; a guard dropped or added
(`report.mismatch`); a bundle without each of the three proposal guards, with `made_by_line` only `false`, or with
those scenarios only as xfail (`report.guards`); a bundle that no longer declares `proposal` (accept)).
