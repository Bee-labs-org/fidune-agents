# Plan 20261216-2220 (agents part): what `levels` mean when Free runs on the iPhone

Status: **Draft v4, no code** (review of v1 applied; see the app plan's `reports/01-plan-review.md`). v3: **every agent must support local** (Dat, 2026-12-16).
Lead plan: app `bee-app-009-fidune` `plans/20261216-2220-studio-free-local-pro-cloud/plan.md`.
Cloud part: `bee-app-009-fidune-cloud` `plans/20261216-2220-studio-free-local-pro-cloud/plan.md`.

## Goal
Every package runs locally: `basic` (Apple's on-device model inside the Fidune app; small window, nothing to the cloud for
turns) is required, `pro` (Fidune Cloud's model, plus voice) is optional. The validator refuses a package that cannot fit
the local budget, Lite and Core alike.

## Hard rule
**Do not change `fidune_agents/fidune-agent-v1.schema.json` or `fidune-form-v1.schema.json`.** The cloud enclave compiles a byte copy of it
(`enclave/studio-package/src/schema.rs:10`, synced by `scripts/sync-studio-fixtures.sh`, checked by `parity.rs:30`); any change
means a new EIF and new PCRs. **And do not add these checks to `load_bundle` / `PackageError`:** `parity.py:_refused` uses
`load_bundle`, so a new error would change `tests/parity/expected.json` rule IDs that the unchanged Rust `validate.rs` cannot
produce, and cloud `parity.rs` would fail. The local checks live in a separate `fit` command. The plane's `readBundle`
already refuses `["pro"]`.

## Phases

| # | Phase | Est | Status |
|---|---|---|---|
| A1 | Docs, step-context format, `fit` command | 1.25 d | Not started |
| A2 | Reference agents: all four local, levels and versions | 1.25 d | Not started |

### A1. Docs and validator
- `spec/FORMAT.md:55` (`levels`): `["basic"]` or `["basic","pro"]`; `basic` is required. Basic = text on the iPhone's
  on-device model; Pro = Fidune Cloud's model, voice and persona media. Package content runs on devices, so it must hold
  nothing secret (app F-4). Core packages: the model is called only at reasoning steps, with a compact step context (app E-3).
- `model.tested_with` may list `apple-on-device` (no schema change).
- `FORMAT.md`: define the **step-context format** (today's session from `program`, sliced to the day; state summary fields:
  kept memory keys, program line, week, next session, last check-in) so the app's runner and this check build the same text.
- New `python -m fidune_agents fit <package>` (separate from `validate` and `load_bundle`), estimate **bytes / 3**:
  - error: `levels` without `basic`;
  - error: local prefix = `prompt::system()`-equivalent text (platform rules as the app's shortened local version, persona,
    instructions, safety rules; no exercise index) + the step's tool schemas over **1,000** tokens;
  - error (Core): step context (today's session + state summary + the step's code results) over **500** tokens for any day of
    any program;
  - so prefix + step + 600 answer reserve + 4 history lines ≤ 3,500 (headroom inside 4,096 for Apple's tool scaffolding);
  - notices: knowledge passages over 500 tokens each.
  CI runs `fit` on `agents/*` and `examples/*`.

### A2. Reference agents
| Agent | Today | v3 |
|---|---|---|
| Mira `companion` | `["basic","pro"]`, 1.0.1 | unchanged |
| Rowan `companion-partner` | `["basic","pro"]`, 1.0.1 | unchanged levels; instructions tuned after the app's guardrail spike (app phase 02 step 7, F-6) |
| `diet-coach` (Lite) | `["basic"]`, 1.0.1 | 1.0.2: trimmed if `fit` fails; `pro` added (a Pro addition) |
| `fitness-coach` (Core) | `["basic"]`, 1.0.0 | 1.0.1: instructions and program text trimmed until `fit` passes; `pro` added (a Pro addition, not needed for local) |

Each change alters the bundle bytes, and the plane refuses re-submitting an existing `id@ver` (`plane.ts:1229` `exists`), so:
1. bump versions; 2. `python -m fidune_agents parity --out` to regenerate `tests/parity/expected.json` (all four digests);
3. update `tests/test_parity.py` where it asserts levels; 4. in the cloud repo run `scripts/sync-studio-fixtures.sh` (test
fixtures only; schema unchanged so no EIF); 5. submit, two-admin review, approve on alpha. Note: adding `pro` widens diet-coach and fitness-coach, so existing alpha
cloud engagements of those wait for adoption (cloud C2).

Scenario files stay unchanged (they may be in bundle bytes); the app keeps its own Free skip list for Pro-only lines (`creator_case`, app phase 06a).

## Checks
`python -m pytest`; `python -m fidune_agents validate <package>` and `fit <package>` for each of `agents/*`; `python -m fidune_agents parity` (unchanged rule IDs);
cloud `cargo test -p studio-package` with the synced fixtures.
