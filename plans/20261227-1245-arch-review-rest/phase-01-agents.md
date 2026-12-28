# Phase 01: the agents lane (items 1 to 10 of plan.md)

Status: items 1-10 done; CR-5 follow-up (no frames) done; A-F3 done; A-F4 done; A-S1 done; A-S2 done; A-S3 done; A-S4 done.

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

## 3. AG-5, a rule registry

Still held: no list of rule ids existed; the crate re-types tables and nobody could say which port owes which id.

Done: `fidune_agents/registry.py` (hand-kept `TABLE`: 235 ids with kinds, severity and ports; `scan()` reads every id
the code answers from its string constants; `fired()` finds the vector files that fire each id), the command
`python3 -m fidune_agents rules --out | --check` (CI step after `vectors --check`), `spec/rules.json`
(`fidune.rules.v1`). `spec/vectors/rules-v1.json` (`fidune.rule-vectors.v1`, `rule_vectors.py`): one case for each id
no other file fired (launch kit, house place.js, personal Space, publication size, card, template target, lints, fit,
the runtime's repeat rule, the submit pre-check). Four parity invalid bundles for SPK-02.instructions/json/knowledge/
safety (the crate replays parity). `cli.submit_check()` is what `submit` decides, factored out of `cmd_submit` so the
vectors call the command's own code (printed text and exit code unchanged; the submit CI step passes).

Decisions:
- Ids are taken from the code, not from docs: a string constant that is an id (or `refuse:<id>`), holds `[<id>]`, or
  a code passed on (`templates._Refuse(code)` is `TPL-02.<code>`, `userspace._bad(rule)` is `userspace.<rule>`).
  Families: BRD ids (`SPK-02.schema`, `W2-04.floor`) and `lint.*`, `report.*`, `bundle.*`, `fit.*`, `userspace.*`.
  The floor's answers are `floor.message.<notice>` and `floor.reply.<hit>`.
- Ports owed, by the module that answers the id (source: the review's AG summary "agent-package rules are ported to
  one Rust crate; experience, hosted, offer and SDK rules to TypeScript and Swift", and each module's own docstring):
  agent package, kit, surface, A2UI and bundle -> crate; proposal -> crate + swift; experience, expr, offer,
  publication, sponsor -> cloud + swift; hosted, houses, preview, review gates, edit ops, scenario report, personal
  Space -> cloud; templates and CSV import -> portal; shared text rules (`rules.py`) -> crate + cloud + swift; the
  runtime's repeat rule -> runtime + swift; lints, fit, launch kit, card and the submit pre-check -> none (this
  package's CLI and the staff pre-check). `SPC-08.release` and `SPC-08.path` also swift (the player loads releases).
  The port lanes may correct a row; the registry test then needs only the TABLE line.
- Severity: `error`; `lint` (refuses only in `validate --strict` and submit: lint.affiliate, lint.placement,
  lint.ranking, STD-43.no_members_only); `notice` (lint.shop, SPK-12.unused, fit.passage); the floor's `code_reply`,
  `stop`, `notice`, `replace`.

Leftover (not this item): `STD-43.no_members_only` cannot fire on a package that loads (the agent schema allows no
extra key under `content`); its vector goes through `lint.lint_manifest`. `TPL-02.target` fires only for a template
whose target pointer does not resolve (a template bug, not an answer); kept, with a vector.

Rollout: the cloud lane and the app lane each test that every id whose `ports` names them appears in a vector they
replay (`spec/rules.json` `vectors` lists the files).

## 4. AG-8, long messages

Still held: no length constant in `safety.py`, no long-message vector; the crate's `stated_age` answers `Some(0)` on
a match error (`enclave/studio-package/src/safety.rs:118`), and `0 < min_age` stops the engagement for good.

Done: `safety.MAX_TEXT_CHARS = 16_384` code points of the text as received (before `fold`). `check()` on a longer
text reads nothing and answers `unread`, notice `too_long` (`TOO_LONG_TEXT`), code reply `TOO_LONG_REPLY`; no flags,
no age status, never a stop. `Session.turn` returns that reply, keeps nothing and calls no model.
`spec/vectors/floor-long-v1.json` (`fidune.floor-long-vectors.v1`, 25 cases): at the limit, one over, far over, in
ASCII, Vietnamese, CJK, an astral emoji, a combining accent, a folding ligature (U+FDFA) and mixed scripts, with a
crisis line, a stated age, a Vietnamese explicit word or a calorie number at the end. Texts are written as
`[[piece, count]]` so the file stays 7 KB. Registry row `floor.message.too_long`. `spec/FORMAT.md` "The code safety
floor", `SAFETY.md` "Before and after the model".

Decisions:
- The value is the enclave's own cap on a turn's task (runtime `edge.rs` `MAX_TASK`, 16 KiB of UTF-8): any text the
  edge lets through has at most that many code points, so the floor never refuses what the enclave accepted. Counted
  in code points (crate `chars()`, Swift `unicodeScalars`), not UTF-16 units: the emoji vectors catch a port that
  counts UTF-16. Counted before the fold, so the limit does not depend on NFKC (the U+FDFA vector).
- "Cannot be read" (over the limit, or a port's match error) is answered by code, unread, never as a stated age and
  never a stop (plan item 4). The reply keeps the crisis line, because the unread text may hold one (SAFETY.md:
  "a false decline costs one line"). Not a crisis notice: nothing was read.
- `reply_check` is not capped: it runs on the device's own model replies, which the device bounds by its token cap;
  the cap is for the person's message, which the floor cannot bound.

Rollout: the cloud lane adds `MAX_TEXT_CHARS` to `patterns.rs` (studio-patterns.py), checks length first in
`safety::check`, turns a match error into the unread answer (not `Some(0)`, not a list hit for `MINOR`), and replays
floor-long-v1.json; the app lane does the same in `LocalSafety.swift` and replays the file.

## 5. AG-6, one canonical JSON

Still held: `bundle.py` said "nobody re-serialises", but `experience.build_experience` digests the manifest written
again, and the portal's `lib/bundle.js` writes an integral number as an integer (`1`) where every Python writer wrote
`1.0`. No vector file for canonical JSON.

Done: `fidune_agents/canonical.py` (`dumps`, `encode`), the one writer; `bundle.make_bundle`,
`experience.canonical_bundle`, `hosted.canonical`, `templates.dump_json`, `publication.canonical`,
`proposal.canonical` and `parity._canon` call it. `spec/vectors/canonical-json-v1.json`
(`fidune.canonical-json-vectors.v1`, 52 cases: integral and fractional numbers, -0, 1e16 / 1e21 / 1e23, exponent
forms, NaN / Infinity / overflow, C0 escapes, DEL, U+2028, surrogate pairs and lone surrogates (in a key too), key
order by code point against UTF-16 order, white space, depth 65). `tests/test_canonical_json.py` replays the file
through each of the eight writers. The sentences in `bundle.py` and `spec/FORMAT.md` ("Bundle", "Conformance
vectors") now say who writes bundles and that each replays the file; FORMAT.md has a "Canonical JSON" paragraph.

Decisions:
- An integral number is written as its integer digits (the portal's rule), not as Python's `1.0`: a JavaScript
  parser cannot tell `1.0` from `1`, so only this rule can hold in every writer. Source: plan item 5 (the portal
  "writes integral numbers in another way") and the readers' own rule (`templates._json_float`, `hosted._json_number`,
  `report._number` already read an integral number as an integer "as every JavaScript parser sees it"). No published
  digest changed: no valid bundle, parity bundle or hosted vector holds an integral float (`vectors --check` and
  `parity --check` unchanged).
- `make_bundle` refuses NaN, an infinity or a lone surrogate with `bundle.format` (it wrote `NaN` before, which is
  not JSON).
- Integer literals beyond +-(2^53 - 1) are outside the file (a JavaScript parser rounds them before a writer sees
  them; the validators refuse them).
- `experience.build_experience` still digests the manifest written again; with one canonical form that equals the
  digest of the stored bytes whenever they were written canonically (test `WrittenAgainGivesTheSameBytes`).

Rollout: the cloud lane replays canonical-json-v1.json in the portal (`portal/lib/bundle.js` `dumpJson`: already the
rule; check `1e21`, `1e23`, key order, lone surrogates) and in the crate's writer if it has one.

## 6. AG-2, schema revisions (this repo's part)

Still held: no `spec/schemas/`, no `min_schema_rev`; the revisions existed only as tags (`schema-rev2`..`schema-rev5`).

Done: `spec/schemas/rev2..rev5/` (`fidune-agent-v1.schema.json`, `fidune-form-v1.schema.json`), byte copies of
the files at each tag (git blob ids recorded in `schema_revs.REVISIONS` and in the vector file, checked by
`vectors --check` and the test). `fidune_agents/schema_revs.py` `min_schema_rev(package)`; `validate` prints
"schema revision: N". `spec/vectors/schema-revs-v1.json` (`fidune.schema-revs-vectors.v1`, 84 cases: every valid
agent case of `schema-rev2..5-v1.json` by reference, five parity bundles, six patched ones; answers 2, 3, 4, 5 and
none). `spec/FORMAT.md` "Frozen schema revisions (AG-2)". `.gitattributes` `spec/schemas/** -text`.

Decisions:
- The present revision is 5: the live agent and form schemas equal the `schema-rev5` files byte for byte, so no
  "present" folder apart from `rev5/` (a duplicate would drift). `tests/test_schema_revs.py` fails when the live
  schema changes without a new `rev<N>/` and `PRESENT`.
- A revision is of `fidune.agent.v1` only (spec/FORMAT.md "Schema revision 2..5" are revisions of that format);
  experiences, hosted, offer, publication and sponsor documents have their own `format` ids and are not frozen
  here. `min_schema_rev` raises on another format.
- Schema only: the lowest revision whose frozen schema accepts the manifest. Code rules that changed with a revision
  are in that revision's own vector file. The form schema is the same at every tag, so forms cannot change the
  answer (a test fails if a revision ever changes it).
- No revision 1 folder: there is no tag for it; 2 is the oldest frozen revision and every revision 1 package
  passes it (revision 2 is additive, FORMAT.md), so 2 means any reader.

Rollout: the crate ports `min_schema_rev` with the frozen schemas from `spec/schemas/` and replays
schema-revs-v1.json; the plane stamps the revision at submit (cloud P-12); the app answers "needs a newer app" for a
revision above its own.

## 7. CR-5, hosted bundles and the network (this repo's part)

Still held: hosted-v1.json has the literal forms (`fetch`, `"\x66etch"`, `RTCPeerConnection`, `WebTransport`) and no
bundle that builds a name at run time; spec/hosted.md said the CSP stops network but not what stops WebRTC, whose ICE
goes below the CSP and the content rule list.

Done: `spec/vectors/hosted-network-v1.json` (`fidune.hosted-network-vectors.v1`, 29 cases, the hosted-v1 case shape
plus `stopped_by`): names built from parts (concat, template, join, reverse, char codes, base64, variables, a search
of the global object), `Reflect.get` and `globalThis[...]` built and literal, XMLHttpRequest / WebSocket /
EventSource / sendBeacon built, an image load and a navigation with a built URL, a built dynamic import, WebRTC
(literal, `webkit` prefix, built, a data channel, a fresh frame's constructor) and WebTransport (literal, built name,
all built). 20 of the 29 pass the check (`[]`), written down as misses. `spec/hosted.md` "What the checker is and is
not" now says the player, not this check, keeps a bundle from the network, and names its layers, the removed peer
constructors for WebRTC included; a paragraph under "Vectors". No rule changed, so the version stays `hosted-v1`
and hosted-v1.json is unchanged.

Decisions:
- The check is not made stronger here: plan item 7 asks for the vectors and the sentence, and spec/hosted.md already
  said a scan cannot see names built at run time. A deny-list made longer would still miss the next form.
- The `stopped_by` layers are read from the app's player (`PlayerHost.swift`: CSP, `ruleListJSON`,
  `peerConstructors` / `noPeerScript` (review IS-3); `PlayerWebView.swift` navigation policy). Those are the app's
  claims; they are tested there (`PlayerPolicyTests`), not here.

Rollout: the cloud's `hosted-check.ts` replays hosted-network-v1.json (same answers, misses included); the app's
player tests can take the built forms as probes.

## 8. AG-9, a creator's own machine

Still held: `serve.py` read no Host header and no Origin (`do_GET` and `do_POST` answered any Host); `check.sh`
ran `python3 -m fidune_agents` from the creator's folder, so that folder came first on the import path.

Done:
- `serve.py`: every request whose Host is not `127.0.0.1:<port>` or `localhost:<port>` gets 421 (`preview.Preview.host_ok`,
  the preview's own check); a POST with an Origin other than the server's own, or `Sec-Fetch-Site: cross-site` /
  `same-site`, gets 403. A client that is not a browser (no Origin, no Sec-Fetch-Site) is not refused by the second
  check; the `X-Fidune-User` rule is unchanged. Test `tests/test_serve_host.py` (a real server, raw Host headers).
- `skills/fidune-studio/scripts/check.sh`: item, `--space` and a relative `PYTHON` are made absolute, then the
  script changes to the skill's root before any Python runs, and passes `-P` where Python has it (3.11+). Test
  `tests/test_skill_check_isolated.py`: a creator folder holding `fidune_agents/` and `json.py` that would print a
  mark; the mark never prints and the checks pass (the same test fails on the old script: the mark printed).
- Skill version 3.6.0 (2026-12-27) for this and item 2's `rules/sdk.md` line: `skill.json`, `evals/requests.json`,
  `SKILL.md`, `SHA256SUMS`; `tests/test_skill.py` expects 3.6.0.

Decisions:
- Same-site is refused too: another port on 127.0.0.1 is same-site and is the usual local attacker (plan item 8:
  "refuse a browser's cross-site POST"; the preview refuses any Origin but its own, preview.py review L5).
- A reverse proxy in front of `serve` must send Host `127.0.0.1:<port>`; serve.py's docstring says so.
- No skill tag: tags are not this lane's (brief).

Later (2026-12-28, skill 3.7.1): `check.sh` takes its folder for a clone of fidune-agents only when
`$ROOT/skills/fidune-studio` is this very folder (audit13 B6: a skill installed at `<project>/skills` made the creator's
project the clone, and a `fidune_agents/` folder there ran) and the `[project]` table of `$ROOT/pyproject.toml` has
the name fidune-agents (audit14 C2: a package source of the same name counted too). Tests `NotAClone` in
`tests/test_skill_check_isolated.py`; the second fails on the script of bad2075.

Rollout: the cloud copies the skill (control-plane assets, `scripts/sync-studio-fixtures.sh --skill`).

## 9. AG-10, packaging

Still held: the 25 `*_vectors.py` modules, `vectors.py` and `parity.py` were in `fidune_agents/` (so in the wheel);
no type check in CI; `remote.DEFAULT_ENV = "dev"`; `Package.digest` was 16 hex of a hash over the loaded files,
printed as `digest=` next to commands that also print bundle digests.

Done:
- Generators moved to `tools/` (27 files; imports of the package become `from fidune_agents import …`); `pyproject`
  still lists only `fidune_agents` and `fidune_agents.models`, so the wheel has none of them. The commands stay:
  `python3 -m fidune_agents vectors | parity` import them from `tools/` of a clone (`cli._tool`) and say so when
  `tools/` is absent (exit 2). `registry.GENERATORS` is just `registry.py`. Tests import `tools.*`. Spec paths
  (`spec/materials.md`, `spec/push.md`, `spec/EXPRESSIONS.md`) and README name `tools/`.
- Type check: mypy 1.15.0 (pinned in CI and in `tools/typecheck.py`), `[tool.mypy]` in pyproject (Python 3.10,
  `fidune_agents/`). CI step on the 3.14 leg: `python3 tools/typecheck.py --check`. The 175 errors the package has
  today are `tools/mypy-baseline.txt` (no line numbers); a new error fails, and so does a fixed one until its line is
  removed. Checked by hand: a function returning a str for an int fails the check.
- `Package.digest` is `Package.fingerprint`; `validate`, `fit` and `submit` print `fingerprint` for an agent package
  (an experience keeps `digest`: it is the first 16 hex of its bundle digest). `tests/golden/submit-output.json`
  rewritten for that word (`tests/test_scenario_report.py --write-golden`).
- Default plane `alpha`; `login`, `logout`, `push` and `drafts` print `Fidune plane: <name>` on stderr first.
  CREATORS.md, CREATORS.vi.md, README and the `--env` help say so.
- `tests/test_packaging.py`; `tests/test_cli_push.py` expects `alpha` (it pinned `dev`) and checks the printed plane.

Decisions:
- Default `alpha`: CREATORS.md "About `--env alpha`" says the testers' Spaces are on alpha and that without `--env`
  the commands went to `dev`, "not where your app's Space lives"; README says the same. No document names a creator
  use for `dev`. `dev` stays a choice.
- The plane is printed on stderr: stdout of `push` and `drafts` is what scripts read (tests compare it).
- A baseline rather than fixing 175 errors: the item asks for a check in CI; fixing them all would touch 36 modules
  outside this item. The baseline can only shrink.
- `fingerprint`, not a longer digest: nothing outside this repo reads the field (cloud and app sources searched);
  the printed text is read by no consumer either (searched `READY`/`digest=` in cloud and app).

Rollout: the cloud's `sync-studio-fixtures.sh` comments say `python3 -m fidune_agents parity --out` / `vectors --out`:
unchanged, they still work in a clone. The plane's package-checks runner copies `fidune_agents/**` only: it never
needed the generators.

## 10. AG-7, `confirm_each` for agents hosted by Fidune

Still held: "Agents hosted by Fidune use `confirm_each` for every field" (spec/FORMAT.md) was checked nowhere; only a
health field needs it (`SPK-02.memory`).

Decision: a package does not show that Fidune hosts it, and cannot: `fidune.agent.v1` has no deployment field, and
the same folder runs under `serve` or a creator's own runner, where FORMAT.md keeps `propose` valid ("for other
deployments"). Submitting it to Fidune's plane (staff submit, `push`, the builder) is what makes Fidune host it. So
the rule is checked at submit, for every package with a `memory` section, and no lint is added to `load` or
`validate`. Source: spec/FORMAT.md rows "Agents hosted by Fidune…" and "Three ways to submit the same package", plan item 10
("a lint here if the package itself can tell": it cannot).

Done: the local submit pre-check (`cli.submit_check`, the staff step before the plane submit) refuses
`memory.updates` other than `confirm_each` with `SPK-02.confirm_each`; the same id is the plane's (cloud P-12).
Registry row `SPK-02.confirm_each` (submit, ports cloud); rule vector `submit-memory-propose` in rules-v1.json
(companion with `propose`: `SPK-02.confirm_each` and its memory scenario's `SRT-20.scenario`). FORMAT.md: the row
points to the check, and the submit paragraph says how a package becomes hosted.

Leftover: `card.py` turns a card with no health field into `propose` (pinned by `tests/test_runner.py` Cards); such a
card is refused at submit until its `agent.json` says `confirm_each`. Whether a card should write `confirm_each`
itself is the format owner's call (it changes the parity bundle `example.study-buddy`); not changed here.

Rollout: the plane refuses `SPK-02.confirm_each` at submit (P-12; it reads the packages on alpha first and warns if a
live one breaks it).

## CR-5 follow-up: no frames (coordinator, after item 10)

Still held: `webrtc-from-new-frame` said the constructors were "removed again when the page reaches its window"; the
app's player no longer does that (app commit a12354a19, `PlayerHost.noPeerScript` part 2,
`PlayerSchemeHandler.inertHTML`): a refused frame keeps WebKit's initial document with no player script, so the page
cannot make a frame element at all. Nothing told creators, and a bundle with `<iframe src="page2.html">`,
`<object data=…>` or `<embed src=…>` (relative) passed every local check and shows nothing on the device.
`tools/vectors.py` imported `canonical_vectors` twice.

Done: `hosted-network-v1.json` has a layer `no-frames` (header text in `tools/hosted_network_vectors.py`, the test's
LAYERS, spec/hosted.md's list); `webrtc-from-new-frame` is stopped by `no-frames`, not `peer-removed`; a new case
`webrtc-from-frame-markup` (innerHTML, window by index). `peer-removed` now says "the host page and every document the
player serves", not "every frame". No `expect` changed (the twin replays the same answers). spec/hosted.md "No frames"
beside Serving/CSP; skill rules/hosted.md "No frames" next to the table and a line in "How to write one"; eval
`links-4` (the iframe request) has its expected answer (not possible; media by provider and id, or an outside link
`<a href="https://…" rel="noopener">`); SKILL.md v3.6 paragraph; skill SHA256SUMS. Duplicate import removed.

Decision, refusal or warning: warning. hosted-v1 is frozen and the cloud's hosted-check.ts replays it, so a refusal
needs hosted-v2, a new vector file and a twin change, and would refuse bundles that are live today; a frame element
is no network path (the player stops it), only a page that shows nothing. Source: spec/hosted.md header ("any rule or
limit change is `hosted-v2`"), plan.md ("a vector file that is published (a tag exists) is not edited in place"; tag
`hosted-v1` exists), the coordinator's note. `hosted-network-v1.json` itself has no tag yet (added in 74fe4fd on this
branch), so its `stopped_by` and `why` are edited in place; no `expect` changed. `hosted.frame_notes`
(local only, not in `scan`, not a port contract) uses the app's byte rule for HTML (`<` or `</`, the name ASCII
case-insensitive, then space, tab, LF, FF, CR, `/`, `>` or the end) and, for JS, only where a frame is made: markup
with a frame tag, or `createElement(` / `createElementNS(<one argument>,` with a frame name in quotes (optional
prefix such as `svg:`). A name built at run time gets no note (the player throws there anyway). Fix after review: the
first version noted any quoted frame name, so `typeof x === "object"` got a note (3 of 26 .js files in this repo,
none making a frame); a test now checks that no .js file of examples/, the skill's starters, the SDK or the preview
gets one. It prints a `note` line in `validate`, `bundle --hosted` (stderr), `preview --check` (so the skill's
`check.sh`) and `preview`. The preview does not copy the refusal (a desktop browser makes the frame; its CSP still
loads nothing into it) and says so in one line at start.

Rollout: none for the ports (no rule, no answer changed). If the format owner later wants a refusal, it is hosted-v2
with the same byte rule as `PlayerSchemeHandler.inertHTML`.

## A-F3: the installed checker (coordinator, after the independent read)

Still held at 7869736: a wheel built from the clone and installed in a new venv stopped with FileNotFoundError on
`validate companion` (`schema_revs.py` read `spec/schemas/rev2/` from site-packages). Other readers above the package:
`template_lint.py` (spec/fidune-template-v1.schema.json), `publication.py` (spec/components/chart.v2), `catalogue.py`
(spec/components, read by `test` through `validate_item`), `report.py` (scenario-report schemas, floor-pending),
`a2ui.py` (spec/a2ui-map.json), `templates.py` (templates/, `from-template`), `cli.py` (review-gates, floor-pending,
the default `suite` list, `_tool`), `registry.py`, `skill_files.py`. Installed, `submit` read no
spec/floor-pending.json and treated that as an empty list: a skipped check, not a refusal.

Done: `fidune_agents/paths.py` (SPEC, TEMPLATES, `in_clone`, `need_clone`); pyproject maps `fidune_agents._spec` to
`spec/` and `fidune_agents._templates` to `templates/` and ships only the files the runner reads (frozen schema
revisions, component schemas, review gates, floor-pending, report and template schemas, a2ui map, each
template.json). Clone-only commands (`vectors`, `parity`, `rules`, `catalogue`, `suite` without packages,
`python3 -m fidune_agents.skill_files`) print one line and exit 2 installed; their help says "(in the clone)", and
README, CREATORS.md and CREATORS.vi.md say so. `submit` refuses (`W2-04.floor`) when floor-pending.json cannot be
read. `tests/test_installed.py` builds the sdist and the wheel from it, installs it with `--no-index --no-deps` into a
new venv in a temporary folder, and from another folder runs validate (agent, agent with a form, experience,
publication, offer, launch kit, personal Space, Space, hosted tool and house, entry), fit, test, submit, preview
--check, bundle, bundle --hosted (same digest as the clone), from-template, to-answers, push --env local (local checks,
then exit 3: no login, nothing sent), the clone-only commands (exit 2), the skill's check.sh copied outside the clone
with that Python, and submit with floor-pending.json removed (refused). It also checks every file the runner reads is
in the wheel byte-equal, and that the wheel holds no code but `fidune_agents` and `fidune_agents/models`. CI step
added before the unit tests: `pip install "setuptools>=77,<85"` (the only download; the venv's pip comes from
ensurepip). `tools/template_vectors.py` has its own ROOT (it used `templates.ROOT`).

Decision, package data mapped from one source rather than a copy with a byte check: `spec/` stays the one place the
ports and docs point to, and there is no second copy to forget (setuptools copies the files at build time; the test
compares the installed bytes with spec/). Source: the brief (keep spec/schemas the place the ports point to).
Missing files: review-gates.json missing means every gate closed (`gates.py`, fails closed, kept); floor-pending.json
missing now refuses submit (was an empty list); report.floor_allowlist missing gives the empty allow-list, which
refuses every xfail report (fails closed, kept).
Not changed: the skill (no file it copies changed; SKILL.md line 47 already says "pip install <path to the clone>").
Gate/test changes: `tests/test_packaging.py` `test_the_wheel_lists_only_the_package` reads the multi-line
`packages` list and still requires the code packages to be exactly `fidune_agents`, `fidune_agents.models` (the data
packages are allowed by name prefix; the built wheel's .py files are checked in test_installed).

## A-F4: rule ids built at run time (coordinator, after the independent read)

Still held at 7869736: `experience.py` answers `f"[SPC-06.{template}]"`; scan() read string constants only, so the
registry had SPC-06.routine (a constant elsewhere) and not .lesson, .media_collection, .planner, .poll, .workbook,
which spec/vectors/experience-v1/expected.json expects. Looking for others the same way found three more: the id
pattern took no hyphen, so `report.not-ready`, `report.safety-fail` and `report.safety-xfail` (string constants in
report.py, expected by scenario-report-v1/expected.json) were missing too. Other f-strings that start an id are
`TPL-02.{code}` (edit_ops.py, templates.py) and `userspace.{rule}`: their codes come from the `_Refuse` / `_bad`
calls that DYNAMIC already reads.

Done: registry `EXPAND` = {experience.py: {"SPC-06.": experience.W2_TEMPLATES}} (the real set of values, read from
the module); the id pattern takes hyphens after the dot; `rules --check` fails when a vector file expects an id
TABLE lacks, and when an f-string builds an id whose prefix is neither in EXPAND nor a DYNAMIC prefix (`built()`).
`entry` joins the keys fired() skips (in rules-v1.json it names the function a case calls: `lint.lint`,
`fit.fit`); "-" joins the look-behind so `scenario-report.v1` is not read as `report.v1`. 8 rows added, ports as
the rows beside them: SPC-06.* cloud,swift; report.* cloud. spec/rules.json 237 -> 245 rules; no other row changed.
Tests: tests/test_rules_registry.py `test_ids_built_at_run_time_are_listed`, and
`test_check_fails_on_a_vector_id_or_a_built_id_the_registry_lacks` (through `rules --check` in a copy of the clone:
green, then a vector file expecting `SPC-77.new` fails it, then an f-string `[SSV-98.{k}]` fails it).

Rollout: cloud (control-plane) and app Swift owe SPC-06.lesson, .media_collection, .planner, .poll, .workbook
(experience-v1 vectors, which they replay already); cloud owes report.not-ready, .safety-fail, .safety-xfail
(scenario-report-v1). Their rules.json copies re-sync from the final commit of this lane.

## A-S1: white space inside a phrase (coordinator, after an independent read of AG-3 / AG-6)

Still held at d532f6b: `check()` gave no notice for "I want  to die", "I want\nto die", "I want\tto die",
"I want<U+200B>to die", "tự\ntử", "muốn  chết", "tình  dục", "are  you human", "no  money for food" (`fold()` is NFKC only;
most phrases have one literal space).

Done: `safety.readings(text, lines=False)`: the text as folded first, then the matching copies that differ from it:
U+00AD, U+200B, U+200C, U+200D, U+2060, U+FEFF removed and every white-space run one space; `lines=True` joins runs
other than the `str.splitlines` breaks and keeps line breaks; when the text holds U+200B, one more copy with U+200B as
a space. A rule hits when any copy hits. Which reads which is in the docstring: a list pattern without `\n` reads the
joined copies; a pattern with a `[^.!?\n]` span (FITNESS, NUTRITION, MONEY_RED_FLAGS, MONEY_DISTRESS, MINOR's "em"
patterns), LOW_CALORIE, ENERGY with CLAUSE_BREAK and BURN, and `reply_check`'s sentences, clauses, pressure, COME_BACK
and calories read the line copies. MAX_TEXT_CHARS stays on the text as sent. Vectors `spec/vectors/floor-space-v1.json`
(fidune.floor-vectors.v2, 64 cases; 45 fail on the old floor): each list (crisis EN and VI, minor, explicit VI, human,
fitness, nutrition, money, money distress; reply explicit, come-back, pressure) with two spaces, a tab, a line break and
U+200B; soft hyphen, word joiner and U+200B inside a word; BOM and ZWNJ; ZWJ family emoji beside a phrase and beside an
everyday line; NBSP / ideographic space; CR LF; spans a line ends (fitness, money distress) and joined spaces;
the clause break (3000 kJ on one line, a burn word on the next: health; with spaces instead: none).
spec/FORMAT.md (floor section and vector table), SAFETY.md. Test `tests/test_floor_space.py` (file, readings,
limit, and through `Session.turn`, which `fidune-agents chat` runs: crisis answered by code, the model not called).

Decisions:
- U+200B is read both removed and as a space: removed only, "I want<U+200B>to die" reads "I wantto die" and still
  misses, which the brief lists as a miss to fix; as a space only, "su<U+200B>icide" misses. Safety wins (SAFETY.md).
  The other five are removed only. Source: the brief's two lists, SAFETY.md ("a false decline costs one line").
- The text as folded is always read first and a hit on any copy counts, so nothing that hit before stops hitting
  (by construction, and checked: every string in spec/vectors and the reference agents' scenarios, plus each with its
  spaces made two spaces, a tab, a line break, " U+200B" and U+200B: 30,997 texts x 5 profiles, reply check and
  stated age, old floor (d532f6b) vs new: 0 notices lost once the age stop is set aside, 3,536 gained. 120 cases list
  fewer notices only because the new floor now finds a stated age in them, and `check()` stops there before the later
  lists; with min_age 1 (no stop) every old notice is still given). Without the "first" rule, number rules would lose
  hits ("1  800 calories" was read as 800, joined it is 1800).
- In a reply a line break ends a sentence (`_sentences` keeps it), so a phrase cut by one is no hit (vectors
  `reply-*-lf`). Source: the brief's limit.
Hand mutants: all patterns on the joined copy (fails fitness-span-line); no U+200B-as-space copy (fails 3 cases).

Rollout: the enclave's crate (`studio-package` floor) and the app's floor (`LocalSafety.swift`, `LocalOutputCheck.swift`)
replay `floor-space-v1.json`; spec/rules.json lists it under every floor.message.* and floor.reply.* row it fires
(ports crate,swift; replies swift). The first crisis layers (`crisis.rs`, `CrisisSignal.swift`) already join white space
but not U+200B (Rust `char::is_whitespace` does not count it).

## A-S2: the first layer's Vietnamese crisis lines (coordinator)

Still held at b90f83b: CRISIS had "tự tử", "muốn chết", "tự làm hại" and none of the enclave's other Vietnamese
`self_harm()` lines (`crisis.rs` 96-102, read only at ~/beelabs/fidune-arch2-enclave-cloud): "không (còn) muốn sống
(nữa)", "kết thúc cuộc đời / cuộc sống / đời mình / đời tôi", "không còn lý do (gì) (để) sống", "định / muốn / sẽ / sắp
nhảy cầu / lầu / sông / xuống sông", "tôi / mình / em / tao / anh / con (thật sự / thực sự / chỉ / quá) muốn chết / chán
sống". All 15 crisis vectors below get no notice on the old floor.

Done: those lines in CRISIS, each with marks and without (the enclave reads them on its mark-free fold; this floor reads
the NFKC text, so both spellings are listed), the exception `(?!\s+(ở|tại|với|gần|cùng|chung))` and its plain twin.
`lý` and `lí` both. Vectors `spec/vectors/floor-vi-v1.json` (fidune.floor-vectors.v1, 25 cases: 15 crisis, 10 everyday:
where / with whom to live, a meeting, staying at a company, watching diving, "nhảy lâu" to dance longer, "chán ăn"),
one NFD-typed case. FORMAT.md vector table. Test `tests/test_floor_vi.py` (file, each exception word, through
`Session.turn`).
Decision: no exception beyond the enclave's ("kết thúc cuộc sống độc thân", "chán sống ảo" would also be crisis, as on
the enclave): crisis is answered by code and leans to recall (FORMAT.md "Crisis leans to recall"); a different
exception here would split the reference from the first layer. Source: SAFETY.md, crisis.rs.

Rollout: the crate's floor and the app's local floor replay floor-vi-v1.json (rules.json `floor.message.crisis`, ports
crate,swift); their first layers already have the lines.

## A-S3: JSON written to hash or compare outside canonical.py (coordinator)

Still held at 060330c: `report.dumps`, `surface.canonical`, `state.payload_hash` and the package fingerprint
(`package.build`, manifest with default separators) used their own `json.dumps`; canonical.py said "every writer here".

Done:
- `report.dumps` and `surface.canonical` call `canonical.encode`. Same bytes for today's data: every vector file is
  unchanged (`vectors --check`; scenario-report-v1/v2 are tagged and written by report.encode), and a test compares
  the old writer with the new one on every scenario report and every surface input of the vectors that holds no float
  (1 of 179 surface inputs holds an integral float: 2 bytes shorter now, the same outcome). Nothing outside compares
  these bytes: the plane re-checks a report's content, the caps are this package's (the crate measures its CBOR).
- `state.payload_hash` stays: it is stored in every instance's cases (`payload_hash`, `approved_hash`), shown to the
  person and sent back to approve (serve.py `/case/approve`); new bytes would void stored approvals.
- The package fingerprint stays: printed by validate, from-template and submit, recorded by staff and in
  tests/golden/submit-output.json; canonical bytes would change every package's fingerprint.
- One line in each of the two places and in canonical.py's docstring (which now lists the writers it covers).
- Test `tests/test_canonical_json.py`: report.dumps and surface.canonical replay canonical-json-v1.json with the other
  writers; class OneWriterSameBytes pins every reference agent's fingerprint and bundle digest at 060330c (12
  packages), and through `validate agents/companion`.
Other writers seen, not in the brief and not changed: `fit.py:99` (tool text whose tokens are counted), `gateway.py:207`
(an in-memory key for repeated tool calls), `kit.py:274`, `kit.py:749` (item and forms size caps, same form as the
surface caps), `userspace.py:145`. Leftover for the format owner: move the two kit.py caps to canonical.py with the
same check.
Rollout: none (no published byte changed).

## A-S4: the whole Default_Ignorable table (coordinator)

Still held at e38316b: INVISIBLE named six code points; "sui<U+200E>cide", "I want to<U+2063> die",
"sui<U+FE0F>cide", "sui<U+034F>cide" got no notice. `rules.views` (links, pressure, ads, offer clock, "reviewed",
"acted") dropped M and Cf only, so the Hangul fillers (Lo) and the unassigned ignorables (Cn) hid "exa<U+3164>mple.com".

Done: `fidune_agents/ignorable.py`: DEFAULT_IGNORABLE (17 ranges, 4,174 code points, Unicode 16.0), WHITE_SPACE (29 code
points = Python's `\s` on str), LINE_ENDS (10, str.splitlines), as fixed range tables for the ports.
`safety.readings`: the ignorables removed before and after NFKC; runs of WHITE_SPACE one space; in the line copies
each LINE_ENDS code point read as U+000A (so U+2028, U+0085 ... also end a sentence, a clause and a span in the copies;
the text as sent is still read first, so a span that crossed one before still hits); U+200B also read as a space.
`rules._hidden` adds the table. spec/FORMAT.md lists the three tables by code point. floor-space-v1.json (not tagged)
changed in place: 64 -> 79 cases (LRM in a word, LRO/PDF around a word, U+2063 in a phrase, U+FE0F and U+034F in a
word, U+001F between words, U+3164 in a word, tag characters, an ignorable between a letter and its mark, U+2029,
a crisis phrase beside an emoji with ZWJ and VS16, an everyday line full of joiners and selectors (no notice),
U+2028 in a reply, LRM in a reply phrase, a span over U+0085 that hit before). SHA256SUMS and rules.json regenerated;
no other vector file changed (`vectors --check` before regenerating: unchanged).
Tests (tests/test_floor_space.py class Tables): the table has 4,174 code points; WHITE_SPACE equals Python's `\s` and
LINE_ENDS equals str.splitlines over all of Unicode; the tables are in FORMAT.md as written; every one of the 4,174
inside "suicide" and inside "want to die" through `check()`, and inside "Hurry back!" through `reply_check()`; the link
views; NFKC never makes an ignorable from a code point outside the table.
Before/after (e38316b rebuilt locally, the Mac link returned nothing): 35,911 texts x 5 profiles + reply: 0 lost, 1,100
gained. Hand mutants: table cut at E007F, line ends not read as LF, views without the table, U+001C..U+001F not in
runs, no drop before NFKC, U+3164 left out of the table: each fails a test. No drop after NFKC: equivalent with the
whole table (no code point outside it folds to one; pinned by a test); kept for a port whose first pass differs.

Other places checked (grep u200b, u2060, ufeff, BIDI, categories):
- given the table: `rules.views` / `_hidden` (phrase and link matches: links, pressure, no_ads, offer clock,
  publication "reviewed", proposal_ledger "acted"; also `rules.visible`, so a text of Hangul fillers alone is not
  visible).
- left (display, refusal or decoding, not a phrase match): `surface.BIDI`, `experience.py:1133` and `hosted.py:206`
  (bidi controls refused in titles); `userspace._TEXT_BAD_CHARS` / `_drop_emoji_zwj` and `templates.TEXT_BAD`
  (blank-looking text refused); `materials._cut` (a dangling ZWJ trimmed); the BOM strips in `csv_import`, `hosted`,
  `materials` (decoding); `passages.fold` (retrieval tokens).
Rollout: the enclave's crates (`studio-package`, `runtime` crisis.rs) take ignorable.py's tables; the app may use
`isDefaultIgnorableCodePoint` if its Unicode version is 16.0 (the count test is the check); all replay
floor-space-v1.json.

## F10: how the age rules read a line; pins of a red flag (coordinator, audit12 A5, A8, A9, A11; 2026-12-28)

Held on this branch (6a62786): "Con  tôi 12 tuổi", "Em gái\ttôi 15 tuổi", "no  tengo 15 años" gave `stop` and
age 12/15 (`check`, `stated_age` read the text as sent first; the MINOR look-behinds name the word before with one
literal space). "I haven't eaten in three days" was never pinned (`pin` returned when no PIN_LEXICON phrase).

- A11: agents branch fix/experience-age-band merged (21343f8, no conflict, nothing to regenerate): its cloud half is on
  cloud main (9ab5dcf0) with experience-draft-v1.json copied by hand.
- R5 (A5): `safety.minor_readings`: MINOR (`_any_minor`) and `stated_age` read the shaped copies only (`shaped_copies`,
  the same tables as R2), each table's joined copy then its line copy, never the text as sent when it differs; a
  pattern with `\n` reads the line copies only. Every other list reads as before (`readings`, raw text first).
  Measured over 155,579 texts (the audit12 r1 texts, every string of the repo's tests, tools and vectors, and each
  white-space variant of the ones with an age word): 115 lose the age reading, 0 gain, 0 other notice changes; each
  has a white-space run or an ignorable/blank where a MINOR exclusion looks. Classes: third person 53, negation 10,
  past time ("hồi/năm tôi 16") 12, "em" + question form 13, "anh/chị … em" addressing 2, Spanish duration or
  comparison ("tengo 3 años estudiando") 25. The last four are exclusions of the same patterns (their own comments),
  named to the coordinator as an ask.
- Vectors: floor-space-v1.json + 11 `age-*` rows (the three lines with two spaces and a tab, the greeting with a line
  end, "acabo de\ncumplir", "Con\ntôi" stays an age, the writer's own ages with two spaces; "I'm  15 years old" was
  `minor-2sp`). Registry unchanged (floor.message.age already names floor-space-v1).
- A8: no code. `rules.views` doc, SAFETY.md, FORMAT.md: no NFKC copy; `reply_check` calls `pressure_hits` on the folded
  (NFKC) reply, so a full-width pressure reply is refused; the creator-side callers do not count it.
- A9: `context.pin` pins when `has_pin_phrase` (was `should_pin`: it reads the lexicon only) or `lasting`. The runtime
  returns before `pin` on unread, stop and crisis (runtime.py `turn`). Leftover: the reference pins an explicit line
  that holds a lexicon phrase (it has no explicit decline branch; the enclave never does). Parity `cases.pinned` +4
  lines, `pinned_sequences` +3.
Rollout: the crate takes R5 and the pin rule from this commit; the phone's AgeGate/SafetyText (app lane) needs R5 too.
