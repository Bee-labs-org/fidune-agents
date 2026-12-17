# Phase 03 — Validator extension and CLI

## Context links
- [plan.md](plan.md) · [phase-01](phase-01-experience-format-and-schema.md) · [phase-02](phase-02-expression-spec-evaluator-vectors.md) · BRD-STU SPC-04, 05, 07, 10, 12..15
- Code: `fidune_agents/package.py` (`load`, `build`, `_schema_error`, `_component_checks`), `fidune_agents/rules.py` (`FORBIDDEN_KEYS`, `ALLOWED_PATHS`, `URL`, `declarative`, `no_floats`, `text_rules`), `fidune_agents/bundle.py` (`make_bundle`, `load_bundle`), `fidune_agents/cli.py` (`cmd_validate`, `cmd_bundle`)
- Cloud phase-01: `studio-staff.ts submit` calls the Python validator unchanged; plane floor codes `bundle_expr`, `bundle_media`

## Overview
- Date: 2026-12-16 · Priority: P0 · Implementation: Done (2026-12-16) · Review: Not started
- `python3 -m fidune_agents validate <dir|.json|.bundle.json>` accepts experience and Space packages with the same entry, output style and `[rule]` prefixes; agent path untouched.

## Key Insights
- `load()` reads `agent.json` only, and `load_bundle()` calls `package.build` → branch once on `manifest.format` in a new `fidune_agents/experience.py` (`build_experience`), keep `package.build` for agents. Bundle code reused as is (files `{}`).
- `rules.declarative` walks every key/value → reuse with one more allowed path pattern `manifest.links[*].url` (and its URL value) instead of a second walker (DRY).
- `rules.no_floats` (`SPK-02.number`) is agent-only; experiences use `SPC-05.number` bounds (decimals allowed).
- Pasted-URL → `{provider, kind, id}` is a pure function; same code backs `SPC-13.media` regexes and a `media` CLI helper (SPC-13 "creator pastes a URL").

## Requirements
Rule IDs (new, each refusal `[id] message`; cloud maps `SPC-05.*` → `bundle_expr`, `SPC-13.media` → `bundle_media`):
| ID | Check |
|---|---|
| `SPC-04.kind` | kind-specific required fields; template needs (calculator: ≥1 input + ≥1 formula; quiz: ≥1 question step; tracker: personal list; chart: `dataset`; daily_challenge: `checkin` service) |
| `SPC-04.dataset` | `as_of` valid past-or-today date vs `--today`, `source_title` present, series ≤ 60 points (chart v2) |
| `SPC-05.expr` / `.pointer` / `.cycle` / `.number` | phase-02 validate; every `var` resolves to a declared pointer; rules write only `/data/*` input or session/personal fields; formula dependency graph acyclic; numbers bounded |
| `SPC-07.scope` | scope ∈ session/personal; `/shared/*` read-only and only names provided by declared services |
| `SPC-10.services` | a binding/rule using a service pointer or action declares it; `ranked` needs `attempts` + `rankings` |
| `SPC-12.ranked` | `ranked` on any template with `scoring`; `scoring.score` names a formula depending only on inputs + content (server can recompute) and wrapped so it yields an integer 0…1e9 (`round`); `scoring.label` fixed "For fun"; text deny-list (cash, prize, payout, win money) in ranked packages |
| `SPC-13.media` | provider/kind/id regex: YouTube video `^[A-Za-z0-9_-]{11}$`, playlist `^[A-Za-z0-9_-]{13,64}$`, TikTok post `^\d{8,25}$` (app phase-05) |
| `SPC-14.links` | https, host present, no userinfo/credentials, ≤ 16; no step, rule or expr references `links` |
| `SPC-15.today` | each `today` expr validates and has the right result type statically where known |
| `SNX-01.catalog`, `SNX-04.fallback` | reused: components need catalog; experience fallback must be `update` |
| `SPK-03.key`, `SPK-03.url` | reused; exempt `manifest.links[*].url` only |
| `SAG-04.min_age` | reused: 18–21 |
| `SPC-01.space` | Space: `pinned` ⊆ `experiences`, ids unique, agent ids match agent id pattern |

- Text rules (`rules.text_rules`: URL, PII with `--pii`) on every creator string (name, summary, content, titles); pressure check (SAG-06) on daily_challenge/tracker copy (no guilt for missed days) using an experience-specific list: the agent rule's `\bcome back\b` (`rules.py:32`) would refuse neutral copy like "come back tomorrow", so experiences check guilt/missed-day phrasing instead.
- `validate` output for experiences: `OK <id> <version> kind=… template=… services=… ranked=… digest=…`.

## Architecture
```
fidune_agents/experience.py   build_experience(manifest) -> Experience(id, kind, manifest, digest); rule checks above
fidune_agents/media.py        parse(url) -> {provider, kind, id} | None; ID regexes (one source)
fidune_agents/package.py      load(): find agent.json | experience.json | space.json; dispatch on format
fidune_agents/bundle.py       load_bundle(): dispatch on manifest.format (agent | experience)
fidune_agents/rules.py        ALLOWED_PATHS + links url pattern; number bound helper
fidune_agents/cli.py          validate (both), bundle (both), `media <url>`
```

## Related code files
- Modify: `fidune_agents/package.py`, `fidune_agents/bundle.py`, `fidune_agents/rules.py`, `fidune_agents/cli.py`, `spec/FORMAT.md` (rule ID table rows)
- Create: `fidune_agents/experience.py`, `fidune_agents/media.py`, `tests/test_experience.py`, `tests/test_media.py`

## Implementation Steps
1. Loader/bundle dispatch on `format`; agent path byte-identical (parity check proves it).
2. `experience.py`: schema → kind checks → expr/pointer/cycle (topological sort) → services/scopes → ranked → media/links → text rules.
3. Extend `rules.declarative` exemption; numbers rule split.
4. `media.py` + `media` CLI (accepts youtube.com/watch, youtu.be, /shorts, playlist?list=, tiktok.com/@x/video/<id>; anything else → "use a link").
5. Tests: one invalid manifest per rule ID (embed script in media, `{"pow":…}`, unbound pointer, cycle, ranked without rankings, prize text, http link, link used in rule, write to `/shared`).

## Todo list
- [x] Dispatch in load/load_bundle
- [x] experience.py rule checks
- [x] rules.py exemptions
- [x] media.py + CLI
- [x] Per-rule tests; parity --check unchanged

## Success Criteria
- SPC-05: unknown function refused at validation; SPC-13: pasted `<iframe…>` or URL in `media` refused; SPC-14: link referenced by flow refused; SPC-12: ranked without rankings/prize text refused; SPC-07: rule writing `/shared/*` refused.
- `python3 -m unittest discover -s tests` and `parity --check` green.

## Risk Assessment
- Python and cloud TS floor drift → cloud runs the same invalid fixtures (phase 04 `experience-v1/invalid`); rule IDs in expected JSON.
- Static type check of exprs partial → runtime null-safety stays the backstop.

## Security Considerations
- Only one URL-bearing path; https only, no credentials, never fetched by validator.
- No network in validator or `media` (pure parsing).

## Implementation notes (2026-12-16)
- Files: `fidune_agents/experience.py`, `media.py`; `package.load` (folder holds exactly one of `agent.json`,
  `experience.json`, `space.json`, else `[SPK-05.file]`; a one-file `.json` dispatches on `format`), `bundle.load_bundle`
  (experience bundle with `files` ≠ `{}` → `[bundle.files]`), `rules.declarative(..., links=True)`,
  `rules.bounded_numbers` (`SPC-05.number`), `rules.EXPERIENCE_PRESSURE*`; CLI `validate` (now 1..n packages,
  `--today`), `bundle`, `media <url>`. Tests: `tests/test_experience.py`, `tests/test_media.py`. Agent path unchanged
  (`parity --check` unchanged, agents keep `SPK-02.number`, the agent `come back` rule untouched).
- Deviations:
  - Schema errors on a field with its own rule carry that rule (as `SAG-04.min_age` for agents): `ui.catalog` →
    SNX-01, `ui.fallback` → SNX-04, `media` → SPC-13, `links` → SPC-14, `data[].scope` and rule `set` → SPC-07,
    `scoring.label` → SPC-12, `services` → SPC-10, `dataset` → SPC-04.dataset, `experiences/pinned/agents` → SPC-01.
  - Reading `/shared/<name>` without its service is `SPC-10.services` (not `SPC-07.scope`); SPC-07 = scope enum +
    rule writes only `/data/<declared>`.
  - `SPC-04.kind` also covers unique data/formula/step/show ids, `goto`/`reveal` targets, shown components declared,
    data `min`/`max`/`default` (min/max = number bounds or a list's item count 0..500), revision-3 slots; a Space
    needs `cover` + `experiences`. An action with ≠ 1 verb is `SPK-02.schema`.
  - `SPC-12.ranked`: the score formula may read only **session** input fields, formulas, content, dataset (personal
    fields are not sent to the server); integrality is static (integer literals, `round` 0 places, `floor`, `ceil`,
    `count`, `weekday`, `days_between`, and `+ - * min max abs if` over those, through `/formulas/*`); range 0..1e9
    is a runtime check (`play` gives score null outside it).
  - `SPC-14.links`: also a host with a dot; a `var` on `/links…`/`/media…` is reported as SPC-14 (not SPC-05.pointer).
  - Experience pressure (`SAG-06.pressure`, daily_challenge + tracker): two lists, guilt words (rule sentences exempt)
    and streak-loss / let-down / "no excuses" phrasing (never exempt: "Don't lose your streak!" is refused);
    "Come back tomorrow" passes.
  - `validate` on an experience also checks the 64 KB bundle cap; `digest` = first 16 hex of the bundle sha256.

## Review fixes 2026-12-17
- JSON text: duplicate keys (`object_pairs_hook`) and lone surrogates → `SPK-02.schema`; nesting > 64 levels refused
  first (text scan before `json.loads`, iterative walk on dicts): `SPC-05.expr` inside an expression, else
  `SPK-02.schema`. All walkers iterative or bounded; `_integral` memoised per formula; walkers skip invalid exprs.
- `SPC-14.links` hardened (`url_problem`): no `\`, white space, controls or bidi characters; https; no userinfo or
  port; lowercase ASCII host (punycode for IDN), no IP literal, no localhost. Applied to `creator.url` too.
- Experience pressure: one list, no "Never …" exemption (escape hatch); adds "you didn't / haven't / you've missed";
  documented as best effort, English only.
- Input controls: optional `field` (choice_chips/button/check_in) and `fields` (form) checked against input fields
  and types, one control per field; `input_bindings` implements the document-order convention. Slots per component
  enforced (`SPC-04.kind`).
- New invalid fixtures: links backslash / bidi / private IP, big-int literal, control field not input, duplicate key,
  lone surrogate, 3,000-deep expression.

## Next steps
- Phase 04 validates the five templates and writes invalid-package fixtures (done).
