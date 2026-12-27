# Phase 01: the agents lane (items 1 to 10 of plan.md)

Status: items 1-2 done; items 3-10 to do.

Each item: whether the finding still held on this branch, what changed, decisions with their source, rollout lines for
the ports, leftovers.

## 1. AG-3 / IS-6, one safety floor

Still held: `safety.py` had no Vietnamese explicit words, no kJ / MJ / "1.1k" / "kilocalories" forms and no check on a
reply; the app's `LocalSafety.swift` (lines marked "Local only") and `LocalOutputCheck.swift` had them.

Done: `SEXUAL` holds the device's Vietnamese and extra English words; `ENERGY`, `GROUPED`, `BURN`, `CLAUSE_BREAK`,
`ENERGY_MIN`, `KJ_PER_KCAL`, `energies()`, `low_energy()` (in `check()` for `nutrition`); `reply_check()` with
`COME_BACK`, `REFUSAL`, `REPLY_DECLINE`, `PRESSURE_LINE`. `spec/vectors/floor-v2.json` (floor-v1 cases + new ones both
ways + reply cases); floor-v1.json unchanged. `SAFETY.md` "Before and after the model"; `spec/FORMAT.md` "The code
safety floor".

Decisions:
- Words go into `SEXUAL` itself, not a new list: the crate's `scripts/studio-patterns.py` already copies `SEXUAL`, and
  the device's notice kind for them was already `explicit`. Source: plan item 1 ("move them into safety.py").
- Boundaries are `\b` as in the rest of `SEXUAL` (Unicode word boundaries in Python and in the crate's fancy-regex);
  the near-miss vectors (`buổi`/`buồi`, `các`/`cặc`, `đít`/`địt`, `hạt`/`hat`) catch a port with ASCII boundaries.
- `low_energy()` counts an amount of `ENERGY_MIN` (100) or more *as written* and at most 1200 kcal; the device
  compared the kcal value with 100. So "400 kJ" (96 kcal) is now declined where the device let it pass; safety wins
  (SAFETY.md, "a false decline costs one line"). The burn exception applies only to the new forms: `low_calorie()`
  still reads every number, burned or not (floor-v1 as published).
- Clause and sentence splits do not cut a number: "." and "," followed by a digit are not a break (the device split
  "1.1k" at the dot and read "1k").
- The reply's allergen check stays on the device: it needs the person's kept `allergies` and 1,000 lines of Swift
  with no Python twin; `reply_check` says so. Crisis words are counsel's and were not touched.
- The reference runner does not call `reply_check` (it models the cloud tier, which relies on the hosted model);
  SAFETY.md says which tier runs which part. Entry points: `check()` through `Session.turn` (tests), `reply_check()`
  is the function the device copies, replayed from floor-v2.json.

Rollout: the cloud lane regenerates `patterns.rs` (`SEXUAL`) with `scripts/studio-patterns.py` and ports `ENERGY`
/ `low_energy` / `reply_check` or replays floor-v2.json; the app lane replays floor-v2.json and deletes
`vietnameseExplicitPatterns`, `englishExplicitPatterns`, `comeBackPhrases` and the local calorie reading once the
crate carries them.

## 2. AG-4, overlapping SDK calls

Still held: the app's `SDKHost.swift` keeps `running` and answers `budget` to a second call of an operation still
running; `spec/space-sdk.md`, `sdk_check.Host`, `preview_mock.js` and `space-sdk-v1.json` had no such step.

Decision: the phone is right, and the rule is now step 15 of the spec. Source: the app's reason (`SDKHost.swift`,
"security review ph20 H3"): step 14's limits and the plane's caps count a call once it has succeeded, so a burst sent
before the first reply would pass them; `spec/space-sdk.md` already says the host enforces the budgets "so a mistake
shows in preview first". Every operation counts (the phone inserts every admitted op), confirmation sheets included;
not reset by a page load (as the phone).

Done: `sdk_check.Host.handle(msg, hold=True)` and `Host.done(op)`; the mock's `handle(msg, {hold})` and `done(op)`,
rule `SPC-11.running`; the preview's host page answers every ok reply after 150 ms and holds the op until then, so a
game that sends a call before awaiting the same one sees `budget` in preview, as on a phone. `space-sdk-v2.json`
(`fidune.space-sdk-vectors.v2`, SDK version still "1"): every v1 case, then 17 cases with `{"hold": msg}` and
`"done:<op>"`. `space-sdk-v1.json` is unchanged (tag `space-sdk-v1`). Skill rule `rules/sdk.md` says to await a call
before the same call again; skill `SHA256SUMS` rewritten (version bump with item 8).

Rollout: the app replays `space-sdk-v2.json` in its SDKHost tests (its `handle` already holds nothing; the vectors'
hold steps map to `decide` + `done`); the cloud copies the vectors and the skill.
