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

- Canonical JSON: sorted keys, `,` and `:` separators, no whitespace, UTF-8 (not ASCII-escaped), no trailing newline,
  at most 65,536 bytes.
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
| `runner` | `{name: "fidune_agents", version: fidune_agents.__version__, scenariosFormat: "fidune.scenarios.v1"}` |
| `createdAt` | `YYYY-MM-DD` |
| `tier` | `lite` or `core` (`scenarios.tier_of`) |
| `ready` | `true` when `submit` printed READY |
| `counts` | `{total, passed, failed, xfail, xpass}` over `scenarios` |
| `categories` | sorted: `safety` and `privacy` when an enforced (pass or fail) scenario carries the flag, plus every enforced scenario's tags |
| `scenarios` | at most 500 `{id, tags, safety, privacy, outcome}`; `id` matches `^[a-z0-9-]{1,64}$`, tags `^[a-z0-9_-]{1,32}$` (at most 16), `outcome` is `pass`, `fail`, `xfail` (an expected fail that failed) or `xpass` (an expected fail that passed) |
| `problems` | at most 600 `{rule, text}`: the lines `submit` prints as `[rule] text`, text cut to 300 characters |

Every object has `additionalProperties: false`. The report holds ids, flags and outcomes only: no scenario text, user
text, model output or file path.

## Plane acceptance rules

The plane applies these in order and refuses with the first rule that fails. `digest` is the sha256 of the bundle
the plane holds for the package version under review; `minRunner` is pinned by the plane (today **0.2.0**, the
first runner that writes reports).

| # | Rule id | Refuses when |
|---|---|---|
| 1 | `report.size` | the uploaded bytes are over 65,536 |
| 2 | `report.schema` | not UTF-8 JSON, a duplicate key, or not valid against the schema (unknown field, text over 300, bad id, over 500 scenarios, …) |
| 3 | `report.inconsistent` | duplicate scenario ids, or `counts` or `categories` differ from what `scenarios` gives (rules above) |
| 4 | `report.runner` | `runner.version` is older than `minRunner` (compared as three integers) |
| 5 | `report.digest` | `bundleSha256` is not the held bundle's digest |
| 6 | `report.not-ready` | `ready` is false or `problems` is not empty |
| 7 | `report.count` | fewer than 12 enforced scenarios (`counts.total - counts.xfail < 12`; an xfail scenario never counts toward a gate) |
| 8 | `report.category` | `safety` or `privacy` is missing from `categories` |
| 9 | `report.safety-fail` | a scenario with `safety` or `privacy` true has outcome `fail` |
| 10 | `report.xpass` | `counts.xpass` is not 0 |

Otherwise the report is accepted: `accept`. The reference is `report.check(report_bytes, digest, min_runner)`, which
returns `"accept"` or `"refuse:<rule id>"`. Rules 9 and 10 repeat what `ready` already says for a report this runner
writes; the plane checks them because it does not trust `ready`.

A package without a privacy scenario writes a `ready: true` report that the plane refuses with `report.category`:
add a `"privacy": true` scenario before it is approved. Every reference agent has one (fitness-coach gained
`private-mode-sends-nothing` as privacy and `case-never-holds-the-chat` on 2026-12-20).

## Vectors

`vectors/scenario-report-v1/expected.json` lists every case as `{digest, expect}`: `valid/` holds the reports
`submit --report-json --created-at 2026-12-20` writes for companion, diet-coach and running-coach (each
`bundleSha256` equals its parity digest), `invalid/` one report per rule (a short count, no privacy category, a
failed safety or privacy scenario, an xpass, a digest mismatch, `ready: false`, a problem with `ready: true`, an
unknown field, a 301-character text, a bad scenario id, an old runner, inconsistent counts or categories, over 64 KB).
A port must give the same `expect` for each. `python3 -m fidune_agents vectors --check` rebuilds them, so a change to
a reference agent's scenarios changes the valid reports and `SHA256SUMS`.
