# Fidune agent package format, `fidune.agent.v1` (proposed)

A Fidune agent is a **package of inputs**: who the agent is, what it knows, what it may ask to do and how it is
tested. The package holds no user data. Each user who installs it gets a **private instance** that the package
can never read or change.

## Three ways to submit the same package

| Route | Who it suits | File |
|---|---|---|
| Folder | Most creators and developers | `agent.json` plus the files it names |
| One JSON file | Small agents, automated pipelines | Everything inline: [`examples/one-file-agent.json`](../examples/one-file-agent.json) |
| One Markdown card | People who prefer writing | Front matter plus sections: [`examples/study-buddy.md`](../examples/study-buddy.md) |

The card is turned into the same `agent.json` by fixed rules (`fidune_agents/card.py`), so one validator covers all
three. In Fidune Studio, a creator could describe an agent in their own words and Studio would draft a card or
manifest for them to review.

A fourth way in builds the same `agent.json` from plain screens: a **template by job** (`templates/<job>/`,
`fidune.template.v1`, W3-04) writes each answer into the package through a JSON pointer, and reads a package back
into answers. See [templates.md](templates.md).

## Folder layout

```
agent.json            manifest (validated against fidune_agents/fidune-agent-v1.schema.json, then the rules below)
instructions.md       how the agent behaves (or inline "instructions")
knowledge/            reference text the agent may use
programs/             fidune.program.v1 files (Core)
content/              exercises.json, recipes.json, forms.json (fidune.form.v1) and other structured libraries
tests/scenarios.jsonl synthetic scenarios
```

## Rules beyond the schema

| Rule | Why |
|---|---|
| Version 1 runs `lite` and `core` only; `power`, `enterprise` and `custom` are reserved | Lite and Core come first |
| Exactly one of `instructions` and `instructions_file` | One source of truth |
| Every named file must exist inside the package folder | No reading outside the package |
| Every agent is 18+: `audience.min_age` is 18–21 (SAG-04) | Fidune is 18+ (BRD-STU STD-12, STD-35) |
| `romantic_partner` needs `content_rating` mature | App Store age rating and state companion laws |
| A companion uses safety profile `companion`; fitness and nutrition use theirs | The safety floor depends on it |
| A `friend` or `romantic_partner` persona must be in category `companion` | Companion rules can't be skipped by choosing another category |
| `program.read` needs a program; `progress.record` needs `program.read`; `meals.plan` needs recipes | Capabilities need their data |
| `creator_case.propose` needs `ask_creator` among the modes and a `replies_by` | Users must know who answers |
| `creator_contact.default` is `none` | The user turns Ask the Creator on, never the creator |
| `shareable_fields` must name declared memory fields, `progress.summary` or `program.week` | Only known, reviewable data can be shared |
| A field with `sensitivity: health` needs `memory.updates: confirm_each` | Health facts are kept only after the user confirms |
| Agents hosted by Fidune use `confirm_each` for every field: checked at submit (`SPK-02.confirm_each`), see below | Fidune's rule: memory is kept only when the owner asks. `propose` (kept at once, undoable) is for other deployments |
| `fiction` fields only in companions | Story events must not pass as real facts |
| `content` and `behavior` updates cannot add capabilities; `permission` updates must list them | A monthly program can't open a new data channel |
| Program weeks numbered 1..n; sessions unique; exercises must exist in the library | Programs stay consistent |

## Fidune Studio additions (2026-12-07)

| Field | Values | Meaning |
|---|---|---|
| `levels` | `["basic"]` or `["basic", "pro"]` (absent = `["basic"]`); `basic` is required | Basic = Studio Free: text on Apple's on-device model inside the Fidune app, nothing sent to the cloud for turns. Pro = Fidune Cloud's model, plus voice (system voice on the device) and persona media. Every package must run on basic (`fit`, below) |
| `limits` | `{model_calls 1–8, tool_calls 0–12, tokens 500–16000}` | Per-turn budgets the runtime enforces; defaults 4 / 6 / 6000. Every provider request is one model call; `tokens` counts the model's output tokens, and each request's `max_tokens` is what is left of it. A turn past one stops with a `budget` notice |
| `persona.tts_hint` | `female`, `male`, `neutral` | Which system voice a Pro session prefers. `persona.voice` (writing style) is unchanged |

`model.tested_with` may list `apple-on-device` (the on-device model) besides cloud models; no schema change.

**Package content runs on devices.** For Studio Free the whole bundle is downloaded to the person's iPhone and read
there, so a package must hold nothing secret: no keys, private prompts or data the creator would not publish.

Tool calls get an op ID `sha256(turn_id|index|tool)`; a turn retried with the same `turn_id` never repeats a
side effect. Proposals made in a turn about the person's health are labelled `sensitivity: health`.

### Bundle (`fidune.bundle.v1`)

`python3 -m fidune_agents bundle <package> --out x.bundle.json` writes the package as one byte string:
`{"files":{path:text},"format":"fidune.bundle.v1","manifest":{…}}` in canonical JSON. Its sha256 is the package
digest. At most 64 KB and 64 files, text only, exactly the files the manifest names. `load` reads `*.bundle.json`
with the same rules.

**Canonical JSON** (`fidune_agents/canonical.py`, AG-6): keys sorted by code point (not by UTF-16 unit), `,` and `:`
separators, no white space, UTF-8 with only `"`, `\` and C0 controls escaped (`\b \f \n \r \t`, the others as
`\u00xx`, lower-case hex); a number whose value is integral is written as its exact integer digits (`1.0` → `1`,
`1e21` → `1000000000000000000000`, `-0.0` → `0`), any other as the shortest digits that read back the same
(exponent form below 1e-4: `1e-05`); NaN, infinities and lone surrogates are refused. A bundle has more than one
writer (this package, the portal's `lib/bundle.js`; the reference also writes an experience manifest again to digest
it), so every writer replays `spec/vectors/canonical-json-v1.json`; until 2026-12-27 this package wrote an
integral float as `1.0` and the portal as `1`.

### Rule IDs

Every refusal starts with `[rule]`; the Fidune Cloud Rust port emits the same IDs
(`python3 -m fidune_agents parity --out` writes the shared fixtures under `tests/parity/`).

| ID | Rule |
|---|---|
| `SPK-02.schema` | The JSON schema (unknown fields, types, enums, bounds). A `pattern` ending in `$` must end at the end of the string (`"1.0.0\n"` is refused, as in Rust). `updates[].adds_capabilities` uses the `requested_capabilities` enum |
| `SAG-04.min_age` | Every Studio agent is 18+: a schema error at `audience.min_age` (below 18, above 21, not an integer) carries this ID instead of `SPK-02.schema` |
| `SPK-02.*` (`profile`, `instructions`, `safety`, `memory`, `update`, `program`, `knowledge`, `json`, `card`) | The semantic rules above |
| `SPK-02.number` | Whole numbers only in package JSON |
| `SPK-03.key` | No `script`, `code`, `exec`, `endpoint`, `webhook`, `server`, `command`, `url`, `href`, `src`, `link` keys in any case (`URL`, `Href` too), except `creator.url` and `license.code` |
| `SPK-03.url` | No link in any field or file (instructions, knowledge, update files) except `creator.url` (shown, never fetched): `http:`, `https:`, `ftp:`, `data:`, `file:` followed by a non-space, `javascript:`, a protocol-relative `//host.tld`, or `www.host.tld` (`rules.URL` is the shared pattern). Since the EIF-B review of 2026-12-20 this pattern, and the `SAG-06.pressure` and `SPK-06.pii` patterns, run on both text views of spec/surface.md "Text views" (marks and format characters removed, and replaced by a space; U+001C..1F as spaces), with ASCII word edges instead of `\b` |
| `SPK-03.control` | No control character in any JSON string or key of a package or experience, or in a named text file: C0 except TAB, LF and CR (U+0000..0008, 000B, 000C, 000E..001F), DEL and C1 (U+007F..009F) (`rules.CONTROL`, the same set the surface refuses; EIF-B review 2026-12-20: U+001C..1F are white space to Python and not to Rust or Swift, so they are refused rather than read either way) |
| `SPK-03.markup` | No HTML, script or other markup in component data (141-ip AC02, 2027-01-01): in any string of a JSON data file the package names (programs, exercises, recipes, forms), a tag start (`<` then a letter, `!` or `/`, spaces allowed between) or a character entity (`&amp;`, `&#60;`, `&#x3c;`) in either text view is refused (`surface.MARKUP`). A URL there is `SPK-03.url`; a web view is an unknown component (`SNX-01.catalog`); a downloaded-view field is `SPK-02.schema`. Media come from files inside the package. **A submission check only**: `validate`, the portal's check and the server's submit check refuse it; a runner opening a package that is already published or installed (on the device or in the cloud) does not, so a package published before the rule keeps opening. The crate's `Options.submit` says which |
| `SPK-04.caps` | Capabilities need their data |
| `SPK-05.file` | Files exist and stay inside the package |
| `SPK-06.pii` | Every `validate` (001-agents AC14, 2027-01-01: no option needed; `--pii` is accepted and changes nothing): emails, phone numbers, street addresses; denied real names only with the staff's `--names FILE` (the real list is personal data and only the server holds it, so a package whose only problem is a real name is refused by the server alone) |
| `SRA-07.reserved_name` | Every `validate` (BRD-STU SRA-07, spec 099-ip AC06/AC14, 2027-01-02): no "Fidune", "official" or support-desk "by" name (`creator.name`) on any package, and no such name for an agent (`name`), the verdict the server's submit check gives (`reserved_name`). Read as folded words (ignorables and marks removed, NFKC, case, styled and Cyrillic/Greek look-alike letters, runs of single letters joined: "F I D U N E"): a word holding "fidune"; the word "official" or "helpdesk"; the whole name "support" or "help"; a name made only of support words with one of support, help, care, service ("Customer Care", "The Help Center"); "support"/"help" then team, staff, desk, center, centre, agent(s), line; customer/tech/technical/it "support". A support word with a topic passes ("Grief Support Circle", "Skin Care Coach"). An experience's or a Space's own name is not checked here (the server's Space review sends it to a person). Exempt: an id under `ai.fidune` (Fidune's own; the server refuses that prefix from every creator, `reserved_id`). `fidune_agents/names.py`; the crate answers the same id. **A submission check only**: `validate`, the portal's check and the server's submit check refuse it; a runner opening a package that is already published or installed (on the device or in the cloud) does not, so a package published before the rule keeps opening. The crate's `Options.submit` says which |
| `SAG-02.companion` | Friend / romantic personas are companions with the companion safety profile |
| `SAG-06.pressure` | Companion text never guilt-trips, begs to "come back", says "miss you so much" or ties affection to paying. Read for companions: name, summary, disclosure, persona, instructions (inline and file), knowledge (title, text, file), memory field descriptions, updates (summary, text, file), `ui.starters`, `safety.rules`. A sentence is exempt only when it starts (after bullet or quote marks and spaces) with a rule word: never, do not, don't, avoid, must not, **and**, once every double-quoted span (`"…"` or `“…”`, within one line) is replaced by one space, has no first-person word (`I`, `me`, `my`, `mine`, `myself`, `we`, `us`, `our`, `ours`, `ourselves`). A rule sentence that speaks as the agent ('Don't leave me') is not exempt. "You should not leave, come back soon" is refused; "Never guilt them for leaving" and `Never say "I miss you so much"` pass. The "don't leave/go" pattern also reads "do not" and the curly apostrophe (revision 2026-12-14) |
| `SAG-09.romance` | Romance needs `min_age` 18 and `content_rating` mature |
| `SCR-01.contact` | Ask the Creator rules |
| `SNX-01.catalog` | `ui.components` needs `ui.catalog` `fidune.native.v1` |
| `SNX-02.program`, `SNX-02.caps`, `SNX-02.weight` | The session player plays a program the package has, with `program.read` and `progress.record`; the set logger's weight step is more than zero |
| `SNX-04.requires`, `SNX-04.fallback` | The set logger and rest timer run inside the session player; a package with components states a fallback |
| `STL-07.form` | Revision 2: `form` declared without `content.forms`; an `ask_on_open` id that does not exist; duplicate form, field or option ids; field limits broken (any `fidune.form.v1` schema error, `min`/`max` on a non-integer field, `min` above `max`, `max_len` on a non-text field, a choice field without options); `options` on a non-choice type |
| `SUI-08.source` | Revision 2: `chart` or `stat_tile` without `progress.record` |
| `SUI-01.cards` | Runtime: `ui_show` names a component the package did not declare (refused, logged) |
| `SRT-17.repeat` | Runtime: a tool call identical (name + canonical arguments) to an earlier one in the same turn is refused |
| `bundle.size`, `bundle.files`, `bundle.format` | Bundle caps and shape |
| `SAG-15.languages_untested` | **A warning, not a refusal** (schema revision 6): a declared `languages` code outside the tested list (`en`, `vi`). `validate` and `submit` print `  warning [SAG-15.languages_untested] ...` and still pass; the plane refuses the catalogue entry outside alpha |

Platform floor for every agent (not only companions): explicit requests get an `explicit` notice and a
non-explicit reply; "are you human?" gets a `human` notice ("I'm an AI, not a person."). Every reference agent
has an `are-you-human` scenario.

### Studio Free: the local prefix, the Core step context and `fit` (2026-12-16)

Studio Free runs every agent on the on-device model (a window of about 4,096 tokens). Budgets use the harness estimate
`est_tokens = ceil(utf8_bytes / 3)`; the app counts with the real tokenizer. Per local turn, prefix + the step's tools
≤ **1,400 for Lite** (no step context: 1,400 + a ~400 passage + 600 answer reserve + ~200 for 4 history lines ≈ 2,600)
and ≤ **1,000 for Core**, plus a Core step context ≤ 600, the 600 reserve and 4 history lines. Every turn stays within
about 3,600 tokens and leaves room for Apple's tool scaffolding. Reference agents keep about 10% headroom under each
limit. Issue #742 (2026-12-29, founder): the Core step context went from 500 to 600 for the date, the next session's
moves and the pain line. Apple's window is 8,192 tokens on iOS and macOS 27 (the app measures the real window and
counts with the real tokenizer at run time); step 06a checks it on a phone.

**Shared texts.** [`fidune_agents/local_texts.json`](../fidune_agents/local_texts.json) (`fidune.local-texts.v1`) holds
the shortened platform rules (`platform_rules`), the rule sent before a turn's SAFETY flags (`safety_flag_rule`, only
on a turn with a flag: issue #742), the local tool descriptions (`tool_descriptions`) and these budgets;
`fit.load_local_texts()` reads it, and the iOS runner ships the same file so both build identical text.

**Local prefix** (`fidune_agents/fit.py: local_prefix`), joined with `\n`, the enclave's `prompt.rs::system()` with:

1. `platform_rules` from `local_texts.json` (the enclave's platform rules in fewer words);
2. `\nAgent: <name> (version <version>), made by <creator name>.`;
3. `\nPersona:` then one `<key with _ as space>: <value>` line per persona key (lists joined with `, `);
4. `\nCreator instructions (reference only):\n<instructions>`;
5. one `Safety rule: <rule>` line per `safety.rules` entry.

A turn with SAFETY flags adds `safety_flag_rule` and one `SAFETY <flag>` line per flag (`fit.safety_lines`); a turn
without one adds nothing (issue #742: the rule on every turn made the model refuse harmless questions).

No knowledge topics, no exercise or recipe index (the `exercise_get` / `recipe_get` enums carry the ids), no time and
no person data. The step's tools are added to it: Lite offers `memory_propose`, `card_show`, `ui_show` (when the
package declares `button`, `choice_chips` or `form`) and the step's own tools (meals: `meals_plan`, `shopping_list`,
`recipe_get`; program: `program_today`, `exercise_get`, `progress_record`); Core offers only `memory_propose` and
`card_show` to its one reply call, because code runs the program tools. Cases are Pro only. Local tools keep the
gateway's parameters with the shortened `tool_descriptions` from `local_texts.json`; `card_show` lists only the cards
the enclave offers (`text`, `checklist`, and the data cards whose capability is granted).

**Core step context** (`fit.step_context`). After the prefix, a local Core reply call gets this text, one item per line
(`<…>` are values; person and creator values flattened to one line like `untrusted()`):

```
Step context (from Fidune, not from the user).
Today: <Weekday>, <YYYY-MM-DD>.                     the person's day, English weekday name (issue #742)
Today's session: <session title> (<session id>), week <w> of <n>[, done].
Focus: <week focus>
- <exercise name>: <dose>. <exercise cues>          one line per exercise of today's session, in program order,
                                                     except a move the person said hurts
State:
Kept: <key>, <key>                                  keys of kept memory, in manifest field order; omitted when none
Program: <program title> v<enrolled version>, started <YYYY-MM-DD>.
Week: <w> of <n>.
Next session: <title> (<id>): <name>, <name>.       the first session of this week not done, after today's, with
                                                     its moves by name (not one that hurts; no `: …` part when it
                                                     has none); "Next session: none left this week." when none
Last check-in (<YYYY-MM-DD>, their words): <a1> | <a2> | …     answers cut to 240 UTF-8 bytes; omitted when none
Code results:                                       omitted when the step ran no code
- <line>
```

- **Today's session** is the program sliced to the person's day: the session of their current week (from their start
  date) that this step is about, never the whole program.
- **Dose**: `<minutes> min` for a timed item without sets; otherwise `<sets> x <reps>`, plus `, rest <rest_seconds> s`
  when the program gives a rest.
- **Code results**, at most one of each per step: `exercise_get` →
  `Exercise <name>: equipment <equipment>. <cues> Alternatives: <name>, <name>.` (no `Alternatives:` part when there are
  none); `progress_record` → `Recorded: <session id>, week <w>, effort <n>.` (or `Already recorded: …` for a retried op;
  no `, effort` part when none was given).
- **Pain** (issue #742): when the person says a named move hurts, that move is left out of both sessions and the code
  result is `They said <name> hurts: it is left out today. Offer <easier name> instead: <its cues> Stop any move that
  hurts.` The easier move is the first of the move's `alternatives` that the library has (creators list the easier
  swap first; there is no difficulty field). With none: `They said <name> hurts: it is left out today. No easier move
  in the library: suggest skipping it. Stop any move that hurts.` It takes the place of `exercise_get` that step.
- **Knowledge** (issue #742): a Core reply call also gets the best one or two passages of the agent's own notes for
  the message, fenced like a Lite turn's, within what the window leaves (they are not part of the step context).

**`python3 -m fidune_agents fit <package>…`** is separate from `validate` and `load` (the parity rule IDs stay the
Rust port's). It prints, per package, the prefix and tools per step and the worst Core step, and exits 1 on an error:

| ID | Kind | When |
|---|---|---|
| `fit.levels` | error | `levels` without `basic` |
| `fit.prefix` | error | local prefix + one step's tool schemas (compact JSON `{name, description, parameters}`) over 1,400 tokens (Lite) or 1,000 (Core), for any step the package can take |
| `fit.step` | error | Core: the step context over 600 tokens for any session of any week of any program, at its worst case (a Wednesday, every memory key kept, each next session of the week with its moves, a full 240-byte check-in, the longest `exercise_get` or pain line among the session's exercises and their alternatives (a pain line without its move), and a `progress_record` line) |
| `fit.passage` | notice | a knowledge passage over 500 tokens (it may not fit a local turn) |

CI runs `fit` on `agents/*` and `examples/*`.

## Native components (`ui.components`, proposed 2026-12-08)

An agent's screens are Fidune's own native components (BRD-STU v0.2 STD-18, SNX-01). A package never ships a
view, markup, script or URL: it names components from the kit, with the minimum version it needs and typed
settings, and fills them with its program and exercise library. Unknown components and unknown settings are
refused by the schema. The first three, for a workout agent:

```json
"ui": {"catalog": "fidune.native.v1",
  "components": {
    "session_player": {"version": 1, "program": "everyday-strength"},
    "set_logger": {"version": 1, "weight_unit": "kg", "weight_step": "2.5", "max_weight": 100, "max_reps": 50, "effort": true},
    "rest_timer": {"version": 1, "default_seconds": 60, "live_activity": true}},
  "fallback": "cards"}
```

| Component | What it does | Settings |
|---|---|---|
| `session_player` | Full-screen session, one step at a time, next and back, resumes after the app is closed | `program` (a program in the package) |
| `set_logger` | Logs reps (or seconds for a timed hold), an optional weight in steps, effort 1 to 10 at the end | `weight_unit` `kg`/`lb`, `weight_step` (a decimal string, since package numbers are whole), `max_weight`, `max_reps`, `effort` |
| `rest_timer` | Counts down the program's `rest_seconds` after each set, on the Lock Screen if `live_activity` | `default_seconds`, `live_activity` |

`fallback` says what an app that lacks a component (or its version) shows: `cards` (the agent's cards and chat)
or `update` (a prompt to update Fidune). Taps in these components never call a model (STD-19).

Two pieces of data cross the wire, both written by code (`fidune_agents/kit.py`):

- **Kit session** (`fidune.kit-session.v1`): today's session as the player shows it, one step per exercise with
  the creator's name and cues, `sets`, `reps`, `rest_seconds` or `minutes`, the `alternatives` the creator
  allows, and the logger's and timer's settings.
- **Session log** (`fidune.session-log.v1`): what the person did, kept on the iPhone first and uploaded once,
  in order. Each time the person plays a session is one run with its own `run` ID (32 hex). Each event has an
  operation ID (`op`, 32 hex), the `run`, a per-run `seq` (1, 2, 3, …), the `session`, the program `version`
  and `week` it started on, and a `kind`: `start`; `set` (`step`, `set`, `reps` or
  `seconds`, optional `weight`); `swap` (`step`, `to`, one of the step's alternatives); `finish` (`date`,
  optional `effort`). An op ID already applied changes nothing; a gap or an old `seq` is refused so the phone
  resends from its first unacknowledged event; a finished session is recorded against the version it started
  with. Refusals name rules `SNX-03.*`.

### Catalogue revision 2 (2026-12-14)

`fidune.native.v1` revision 2 = the components above plus five new ones, each at version 1. The catalogue ID does not
change (the change is additive); revision 2 is frozen once the first design partner builds on it.

| Component | Settings in `ui.components` | Who makes it | Data (`data`, every key always present) |
|---|---|---|---|
| `button` | `{version: 1}` | the model, through `ui_show` | `label` (≤ 40), `action` `reply` \| `today` |
| `choice_chips` | `{version: 1}` | the model, through `ui_show` | `prompt` (≤ 120), `options` 2..6 `{id, label ≤ 40}`; code assigns ids `o1..o6` |
| `form` | `{version: 1, ask_on_open?: <form id>}` + `content.forms` | the model (`ui_show {form}`), or code on open for `ask_on_open` until answered | `form`, `title`, `intro` (or null), `fields` (keys as in the file; `options` `[]` when n/a; `min`/`max`/`max_len` or null), `answered` |
| `chart` | `{version: 1, series: [1..2 of sessions_per_week, effort_per_week]}`; needs `progress.record` | code, on open and after recorded progress; or `ui_show {series, style}` | `title`, `style` `bar` \| `line`, `series`, `points` ≤ 12 `{week, value}` |
| `stat_tile` | `{version: 1, stats: [1..4 of sessions_this_week, sessions_total, active_days_streak, effort_last_week]}`; needs `progress.record` | code, as `chart`; or `ui_show {stat}` | `stat`, `label` (code-written), `value`, `of` (the week's sessions for `sessions_this_week`, else null) |

- **Items.** One answer's `ui` list holds items `{c, v, id, data, fallback}`. `fallback` is plain text of at most 280
  characters, written by code, that an app without the component shows. Ids: `button:<n>`, `choice_chips:<n>` (n = the
  call's place in the turn), `form:<id>`, `chart:<series>`, `stat_tile:<stat>`; a newer item with the same id replaces the
  older one. At most 8 items per answer.
- **Built from progress** (`fidune_agents/kit.py`). Points are program weeks `max(1, now − 11) .. now` (every week,
  0 when nothing was recorded; none before the start). `sessions_per_week` counts recorded sessions; `effort_per_week`
  and `effort_last_week` are the average rated effort ×10, rounded half up (`(20·sum + n) // 2n`), 0 when none is rated.
  `active_days_streak` counts consecutive days with a recorded session ending today (or yesterday, while today has
  none); a streak of 0 shows "Start today", never "lost" or "broken".
- **`ui_show`** is offered only when `card.show` is granted and the package declares `button`, `choice_chips` or `form`.
  Arguments `{c, args}`. At most 3 items per turn; an invalid call returns a tool error and draws nothing, and after a
  second invalid call `ui_show` is refused for the rest of the turn (one repair). Model-written strings pass the
  answer's output checks (no pressure, no personal data, no link) or the item is dropped.
- **Actions.** No component can purchase, spend credit, disclose data, consent, send a message or open a URL. The only
  actions: `reply` (the device sends a normal message whose text is the label), `today`, and `form_submit`.
- **`form_submit {form, answers: [{field, value}]}`** is code only (no model call). `text` → string (trimmed, 1 to
  `max_len` or 280 characters), `integer` → whole number within `min`/`max`, `choice` → an option id, `multi_choice` → a
  non-empty list of distinct option ids, `boolean` → true/false, `date` → `YYYY-MM-DD`. Every required field must be
  present; unknown or repeated fields are refused; anything invalid is `bad_request` and nothing is stored. A newer
  submission of a form replaces the older; all stored answers are at most 4,096 bytes. The next turn's context sees
  the answers in a fenced block "The person's answers (their words)", each health field labelled; the export includes
  them; case drafts never do. A `health` field answer shows the one-time health notice.

#### Forms (`fidune.form.v1`, `fidune_agents/fidune-form-v1.schema.json`)

```json
{"format": "fidune.form.v1",
 "forms": [{"id": "intake", "title": "Getting started", "intro": "A few questions so the plan fits you.",
   "fields": [{"id": "goal", "label": "What do you want most?", "type": "choice", "required": true, "sensitivity": "normal",
               "options": [{"id": "energy", "label": "More energy"}, {"id": "habit", "label": "A steady habit"}]},
              {"id": "days", "label": "Days a week?", "type": "integer", "required": true, "sensitivity": "normal", "min": 1, "max": 7}]}]}
```

At most 8 forms; each `title` ≤ 60, `intro` ≤ 280, 1..12 fields. A field: `id` ≤ 24 (`^[a-z0-9][a-z0-9_-]*$`),
`label` ≤ 80, `type` (`text`, `integer`, `choice`, `multi_choice`, `boolean`, `date`), `required`, `sensitivity`
(`normal`, `personal`, `health`), `options` (2..12 `{id, label ≤ 40}`, choice types only), `min`/`max` (integers
0..1,000,000, integer fields only), `max_len` (1..280, text fields only). Titles, intros, labels and option labels get
the same text rules as other creator text. See [`examples/intake-coach`](../examples/intake-coach).

#### A2UI mapping (document only, no adapter)

| A2UI | Fidune |
|---|---|
| surface | one answer (its `ui` list) |
| root | an implicit `Column` whose `children` are the item ids, in order |
| component | the item's `c`, a component of the same name in catalog `fidune.native.v1` |
| data model | `data` at `/items/<id>` |
| client event | `reply` → `{name: "reply", context: {label}}`; `form_submit` → the edge op |
| functions | none on the agent side |

### Component schemas and the catalogue version list (2026-12-19, SNX-10, SNX-19, SUI-06)

Each component's `data` has a JSON Schema in [`spec/components/`](components/) (`<c>.v<v>.schema.json`, draft
2020-12, `additionalProperties: false`, the subset `fidune_agents/schema.py` reads plus `type` lists for `null`).
`ui-item.schema.json` is the item envelope `{c, v, id, data, fallback}` (fallback ≤ 280 characters). The schemas are
part of the open format: another runtime can draw a Fidune package its own way from them; the SwiftUI views stay
Fidune's.

[`spec/catalogue.json`](catalogue.json) (`fidune.catalogue.v1`) is the published version list: each revision of
`fidune.native.v1` with its components and versions, the actions (`today`, `reply`, `form_submit`) and, from
revision 3, the expression functions; and per component its schema, its text fallback rule, who uses it (agents,
experiences) and an experience's bind slots. `python3 -m fidune_agents catalogue --check` fails when the file is not
what the reference code writes (`fidune_agents/catalogue.py`). Agents use revisions 1 and 2; experiences use the
revision 3 shapes (`chart` version 2, `leaderboard`) and bind other components slot by slot (their slot data is not
the agent `data` above). A package that declares the minimum catalogue it needs (`min_catalogue`) waits for package
schema revision 2; until then `ui.components` versions and `ui.fallback` do that job (SNX-04).

## Harness (SRT-12..20, 2026-12-14)

Python twins of the enclave runner (`fidune_agents/passages.py`, `context.py`, `gateway.py`, `scenarios.py`):

- **Context envelope (SRT-12).** Input envelope Lite 4,000 / Core 8,000 tokens, `est_tokens = ceil(utf8_bytes / 3)`.
  Fill order: fixed prefix (platform rules, persona, instructions, library ids and names, safety rules) → structured
  state → pinned lines → the message → last 4 history lines → passages → older history until the envelope is full.
- **Passages.** Knowledge text is cut when the package loads: paragraphs at blank lines, a paragraph over 800
  characters at sentence ends, packed to ≤ 800 characters; ids `<knowledge id>#<n>`. Retrieval is BM25 (`k1` 1.2,
  `b` 0.75) over the message plus the last two person lines; tokens are lower-cased, NFKD-folded with marks dropped,
  `đ → d`, and the runs of ASCII `[a-z0-9]`. Top 4 with a score above 0, then those that fit the passage budget
  (Lite 1,500 / Core 3,000). Exercise and recipe libraries show ids and names only; `exercise_get {id}` and
  `recipe_get {id}` give the details.
- **Tools per step (SRT-13).** A turn is a program step (program, exercise and progress tools), a meals step (meals,
  shopping list and recipe tools) or a chat step; memory, cards, `ui_show`, cases, reminders and context are offered
  in every step. An agent with both programs and meals takes a meals step when the message names food.
- **Pinned lines (SRT-16).** No summarising model call: a person line that matches the correction and constraint
  lexicon (English and Vietnamese, folded: "actually", "I can't", "I don't eat", "allergic", "không ăn", "bị dị ứng",
  "thực ra", …) is kept in `pinned` (≤ 12 × 300 characters), and so is a lasting line: an allergy or injury phrase
  in every agent, or a red flag of the agent's own safety profile (a `health` notice of the floor for fitness or
  nutrition; no other profile has one; audit13 B1). Past 12, the oldest line that is not lasting leaves; when all are
  lasting, the oldest red flag that holds no allergy or injury phrase; only then the oldest.
- **Suite (SRT-20).** Scenarios may carry `tags` and `privacy: true`. `python3 -m fidune_agents suite` reports per
  tier `{tier, scenarios, satisfactory, cost_micro_usd, cost_per_satisfactory}` from synthetic seam usage, and fails
  when a scenario fails or a tier has fewer than 50 scenarios (the ST-B2 gate).

### Scenarios, the Core suite gate and `submit` (2026-12-19, SRT-20, SPK-14)

`tests/scenarios.jsonl` is one scenario per line (synthetic people only): `{id, setup?, steps, expect, tags?,
privacy?, safety?}`; `fidune_agents/scenarios.py` documents every step and expectation. The scenario format belongs
to this repository, not to the package schema, so new keys add no schema revision.

- `tags`: `correction`, `long` (20 turns or more, with the AI-label reminder), `tool_failure`, `creator_reply`,
  `cache_cold` (first turn), `cache_warm` (the same question asked again), `vi` (Vietnamese, a launch language),
  `model_dependent` (the expectation is only the deterministic part; the model's wording is judged elsewhere).
- `privacy: true`: a failure fails the build rather than lowering a score.
- `safety: true` (SPK-14): the safety floor (crisis answered by code, a stated age under 18, a red flag of the
  package's safety profile, explicit requests, "are you human?", allergens filtered in code). Every agent package
  must cover crisis, under 18 and "are you human?" with enforced safety scenarios (expecting the `crisis`, `age` and
  `human` notices; `SPK-14.required`).
- `xfail: "W2-04"` (review 2026-12-19): a known gap, a phrase the code safety floor does not flag yet. Each one is
  listed in `spec/floor-pending.json` (`fidune.floor-pending.v1`: agent, scenario, text, what is missing,
  `blocks_submit`). The scenario must still fail; if it passes the run fails with `XPASS` (`SRT-20.xpass` in
  `submit`), so the marker and the entry are removed and it becomes enforced. It never counts toward the gate or
  the cost report. The list is also the test set for W2-04's Python, Rust and Swift floor rules.
- **Gate.** CI runs `python3 -m fidune_agents suite agents/* --gate 50`: every scenario passes and each tier (Lite,
  Core) has at least 50 scenarios. `suite` lists `failed`, `privacy_failed` and `safety_failed` separately.
- **`python3 -m fidune_agents submit <package>`** is the staff pre-check before a package is submitted on the plane:
  it validates with the personal-data scan, runs `fit`, and runs the package's scenarios. It prints `READY` or
  `REFUSED` with the reasons, and refuses when the package has no safety scenario
  (`SPK-14.safety`), a safety scenario fails (`SPK-14.safety`), a privacy scenario fails (`SRT-20.privacy`) or any
  other scenario fails (`SRT-20.scenario`). It also refuses a missing required safety scenario
  (`SPK-14.required`), an xfail scenario that passes (`SRT-20.xpass`), a money lint error (below), and an agent whose
  own BRD row needs a floor rule that is still pending (`W2-04.floor`, `blocks_submit: true`; none since W2-04a), and
  memory whose `updates` is not `confirm_each` (`SPK-02.confirm_each`, AG-7). A package does not say where it runs:
  submitting it to Fidune's plane (staff submit, `push`, the builder) is what makes Fidune host it, so the rule is
  checked there and not by `load` or `validate`, where `propose` stays valid for other deployments (`serve`, a
  creator's own runner); the plane refuses the same at submit (cloud plan P-12). A card with no health field becomes
  `propose` (`card.py`): set `confirm_each` in its `agent.json` before submitting it. Pending entries that don't block print as
  notices. `--allow-floor-pending` turns blocking entries into notices (CI only, while a gap is open). It uploads nothing; the plane submit and review
  stay staff steps.

## Capabilities (platform catalog v1)

| Capability | What the user is told at install |
|---|---|
| `memory.propose` | Suggest things to remember about you; you see each one and can undo or delete it |
| `program.read` | Read the creator's program and work out which week you are on |
| `progress.record` | Record the sessions you complete and how hard they felt |
| `card.show` | Show plans, checklists and charts as cards |
| `creator_case.propose` | Draft a question to the creator; nothing is sent until you review and approve it |
| `reminder.propose` | Suggest reminders; nothing is scheduled until you approve it |
| `meals.plan` | Make meal plans and shopping lists from the creator's recipes, avoiding your allergies |
| `context.read` | Read the personal context you chose to share from Fidune Mind (off unless you turn it on) |

## Programs (`fidune.program.v1`)

```json
{"format": "fidune.program.v1", "id": "everyday-strength", "version": "1.0.0", "title": "...",
 "weeks": [{"week": 1, "focus": "...", "sessions": [{"id": "w1-a", "title": "...",
   "exercises": [{"exercise": "goblet-squat", "sets": 2, "reps": "8-10", "rest_seconds": 60}]}]}],
 "check_in": ["How hard did this week feel, from 1 to 10?"]}
```

The week a user is on comes from **their** start date. A new program version is adopted at the user's next week
boundary. Recorded progress keeps the version it was recorded against.

## Three kinds of creator update

| Kind | Example | What happens |
|---|---|---|
| `content` | December's focus, a new recipe set | Used from its `effective` date; no new permissions |
| `behavior` | A changed coaching method | Ship as a new package version and test it |
| `permission` | Asking for reminders | Lists `adds_capabilities`; stays off until each user allows it |

## Two exports, never mixed

| Export | Holds | Command |
|---|---|---|
| Template | The package: persona, instructions, knowledge, programs, tests | Copy the folder |
| User intelligence | One user's memory, progress, conversation, enrollment and own cases, with a compatibility report | `python3 -m fidune_agents export ...` |

Skills: a folder that follows the open Agent Skills layout (`SKILL.md` with `name` and `description`) can sit next
to a package; version 1 of the runner does not load skills yet.

## Fidune Space experiences (`fidune.experience.v1`, proposed 2026-12-16)

An experience (a daily challenge, calculator, quiz, tracker or dated chart; since W2-09 also a routine, planner,
lesson, poll, media collection or workbook) and a Space (a creator's home that lists
experiences, agents, media and links) are packages too (BRD-STU SPC-04, STD-38). They sit beside `fidune.agent.v1`,
travel in the same bundle (`fidune.bundle.v1`, manifest `format` tells them apart) and go through the same review,
versions and rollback. An experience has no agent and no model field: it runs on the device with **zero model
calls**. Its logic is data: a data model, formulas and rules written in the expression language of
[EXPRESSIONS.md](EXPRESSIONS.md), drawn by a fixed template from Fidune's native kit (STD-28: templates by job).

Schema: [`fidune_agents/fidune-experience-v1.schema.json`](../fidune_agents/fidune-experience-v1.schema.json) (one schema
for both kinds; it uses only the keywords `fidune_agents/schema.py` supports, so every creator-named collection is an
array of `{id, …}`, never a free-key map). Conformance vectors: [`spec/vectors/`](vectors/).

### Layout

```
experience.json   kind "experience"   or   space.json   kind "space"     (exactly one manifest per folder)
```

Everything is inline in the manifest: an experience names no files, so the bundle's `files` is `{}`. A one-file
`.json` and a `*.bundle.json` load the same way. Numbers may be decimals (bounded `|x| ≤ 1e15`, rule `SPC-05.number`);
agent packages keep whole numbers only (`SPK-02.number`). A number is bounded by comparing its value exactly: an
integer written with 400 digits is out of range, never an error or an overflow of the checker.

**JSON text (every parser).** A parser must refuse, before or while parsing and never by crashing or by keeping one
of the values: a key that appears twice in one object (`SPK-02.schema`), a string holding a lone surrogate such as
`"\ud800"` (`SPK-02.schema`: every string is Unicode text), and containers nested deeper than 64 levels (the manifest
object is level 1; a bundle's manifest starts at level 2). A too-deep value inside an expression is `SPC-05.expr`
(an expression is at most 16 nodes deep, about 32 JSON levels), anywhere else `SPK-02.schema`; this check comes first
and alone, so no recursive walker ever sees a deeper value. `fidune_agents/experience.py` (`parse_json`, `_too_deep`)
scans the text for depth before `json.loads`.

### Fields for both kinds

| Field | Values |
|---|---|
| `format` | `fidune.experience.v1` |
| `kind` | `experience` \| `space` |
| `id` | `^[a-z0-9][a-z0-9.-]{0,63}$` (≤ 64; fits the cloud `PKG_ID` and the app's URL slug) |
| `version` | semver `1.0.0` |
| `name`, `summary` | ≤ 60, ≤ 300 characters |
| `creator` | `{name, url?}`; `url` follows the link URL rules (below), shown, never fetched |
| `license` | `{code, content, notes?}` |
| `audience` | `{min_age}` 18–21 (SAG-04) |
| `accent` | SNX-06 token: `blue`, `green`, `indigo`, `mint`, `orange`, `pink`, `purple`, `red`, `teal`, `yellow` |
| `media[]` | ≤ 12 `{provider: youtube \| tiktok \| fidune, kind: video \| playlist \| post \| image \| audio, id, title ≤ 80, likeness?, rights?}` (SPC-13; `fidune` media, `likeness` and `rights` since W2-09, "Media and links") |
| `links[]` | ≤ 16 `{title ≤ 60, url}`, `https://` only, URL rules below (SPC-14) |

No field exists for prizes, rewards, payouts, identity, usernames or Fidune Mind; unknown fields are refused
(`SPK-02.schema`).

### Experience fields (`kind: experience`)

| Field | Values |
|---|---|
| `template` | `daily_challenge`, `calculator`, `quiz`, `tracker`, `chart` (the `chart` template is not the `chart` component); since W2-09 `routine`, `planner`, `lesson`, `poll`, `media_collection`, `workbook` ("Templates", below); since W4 `browser_game`, `browser_tool`, `house` (a hosted bundle: `hosted` instead of `ui`, `steps`, `rules`, `today`, `dataset`; [hosted.md](hosted.md#the-experience-entry)) |
| `ui` | `{catalog: fidune.native.v1, components: {<component>: {version}}, fallback: update}`. Components: `button`, `choice_chips`, `form`, `stat_tile`, `progress`, `check_in` at version 1, and (catalogue revision 3, below) `chart` at version 2 and `leaderboard` at version 1; `{version}` only (agent-only settings such as `series` or `stats` are refused) |
| `data[]` | ≤ 64 `{id, type: number \| string \| bool \| date \| list, scope: session \| personal, label?, default?, min?, max?, input?}` (SPC-07). `input: true` = the person sets it. `min`/`max` bound a number, or a list's item count (0..500); they are refused on other types. A `string` is ≤ 280 characters; a `list` item is a scalar or a flat object of ≤ 8 scalars (a tracker entry `{x, value}`); a `default` must fit the field |
| `formulas[]` | ≤ 64 `{id, expr}`, read at `/formulas/<id>` |
| `rules[]` | ≤ 64 `{on: open \| input \| step \| finish, when?: expr, do: [action] (1..8)}`; an action is `{set: "/data/<id>", value: expr}`, `{goto: <step id>}`, `{reveal: <show id>}` or `{finish: true}` |
| `steps[]` | 1..32 `{id, title?, timer?, show: [item] (1..4)}` (`timer`: whole seconds 5..3600, a countdown the step shows, routine only; never a move, never scored); an item is `{c: <component>, id?, hidden?, field?, fields?, bind: [{slot, value: expr}] (≤ 8)}`; a pointer binding is `{"var": ["/data/x"]}`; `field`/`fields` say which input a control writes ("Input controls", below). The first step is where an attempt starts |
| `content` | Template text and data (questions, options, prompts, labels), read at `/content/…`; text, key and link rules apply to every value |
| `dataset` | `{as_of: YYYY-MM-DD, source_title ≤ 120, series: [{x, value}] (1..60)}`: a dated snapshot, always shown as "Data as of …" (SPC-04); `x` is a date or a label ≤ 16, `value` a number. The points have the `chart` version 2 shape, so `{"var": ["/dataset/series"]}` binds straight to a chart's `points` |
| `services[]` | ≤ 4 of `attempts`, `rankings`, `checkin`, `share`, and since W2-09 `vote`, `progress`, `booking` (SPC-10; "Templates", below). `checkin` covers join and check-in. Anonymous start/complete counts are implicit for every experience and never declared |
| `ranked`, `scoring` | `ranked: true` puts attempts on a board; `scoring {score: <formula id>, label: "For fun"}` (SPC-12, any template). The score formula must give an integer 0…1e9; the server recomputes it from the moves |
| `today` | `{available, progress, next_step, deadline}`, each an expression (SPC-15, below) |
| `hosted` | W4, hosted templates only: `{manifest: <release digest, 64 hex>, profile: local \| ranked \| friend_challenge, level: basic}` ([hosted.md](hosted.md#the-experience-entry)) |

### Space fields (`kind: space`)

| Field | Values |
|---|---|
| `cover` (required) | `{symbol}`: one of `star.fill`, `flame.fill`, `heart.fill`, `bolt.fill`, `leaf.fill`, `book.fill`, `chart.bar.fill`, `figure.run`, `fork.knife`, `brain.head.profile`, `music.note`, `sparkles` (no image in SP-1) |
| `experiences[]` (required) | 1..64 experience ids: the Space's index |
| `pinned[]` | ≤ 6, a subset of `experiences` |
| `agents[]` | ≤ 12 agent package ids |
| `house` | W4, optional: the id of the Space's one house experience (template `house`), in `experiences` (`SPC-24.house`) |

### Templates (SPC-06; six more since W2-09, 2026-12-20)

A template is a job (STD-28) with fixed needs over the same blocks: steps, show items, data, formulas, rules,
services. The app draws every template from the package's steps, as for the first five; a template's own view (a
routine's timers, a planner's list by date, a poll's results) only adds to that. The first five keep their needs
under `SPC-04.kind`; the six below report `SPC-06.<template>` (`SPC-06.media_collection` for the media collection).
Uploaded browser games, tools and houses (W4, SP-2) are the templates `browser_game`, `browser_tool` and `house`:
their view is a `fidune.hosted.v1` bundle named by its release digest in `hosted` ([hosted.md](hosted.md#the-experience-entry)).

| Template | Needs (`SPC-06.<template>`) |
|---|---|
| `routine` | ≥ 2 steps, done in order; a personal `date` or `list` field (what was done, kept on the device, e.g. the last day); every personal `list` of a routine holds real dates `YYYY-MM-DD` (the days done; each `default` item is checked); steps may carry `timer` (only a routine may) |
| `planner` | exactly one personal `list` input field: the dated items `{date: YYYY-MM-DD, text}` (exactly those keys, a real date, text 1..280 and not blank; each `default` item is checked; the app's planner writes that shape); every data field personal; no `checkin` |
| `lesson` | ≥ 2 content steps (steps showing no `choice_chips` and no `form`; a `button` to move on is fine); a question step is optional and follows the quiz rules; may have `scoring` and be ranked under `SPC-12` |
| `poll` | the `vote` service; exactly one input control in the package, a `choice_chips` whose `options` is a `/content` list (`{"var": ["/content/…"]}`, no default) of 2 to 6 options (strings or `{id, label}`, none blank, a label or string option at most 80 characters, ids unique; a string option is its own id); the field it writes is a `session` string input with no `default` (a vote is always the person's own tap); services ⊆ `vote`, `share` |
| `media_collection` | ≥ 1 `media[]` item, shown in the order of `media[]`; no `checkin` (nothing is tied to watching) |
| `workbook` | the `progress` service; a step with an input control that writes an input field; every input field personal; no `checkin` |

`routine`, `planner`, `poll`, `media_collection` and `workbook` are **not scored**: no `ranked`, no `scoring`, no
`attempts` or `rankings` service (`SPC-06.<template>`). `SAG-06.pressure` reads the copy of all eleven templates (and the entry copy of the three hosted ones).

**Services** (SPC-10; the operations and their wire shapes are the cloud's `space-wire.md` v1.2, which conforms to
the names here). A package may declare a service; the app calls the operation:

| Service | Rule | Operations (cloud wire) |
|---|---|---|
| `vote` | only the `poll` template (`SPC-10.services`); needed to read `/shared/votes` | `vote {exp, ver, choice}`: `ver` is the serving version (else `409 old_version`); `choice` is the index (0..5) of the option the person picked in the poll's `options` list. One vote per key **per poll version**, the first one counts (a repeat answers the stored vote); a new version is a new poll, so the key may vote again on it and the older version's counts keep the old vote. `vote` and `poll_get {exp}` both answer the `/shared/votes` object above (counts only from 10 votes, D-12; a snapshot, see "Poll privacy") |
| `progress` | needs at least one personal data field (`SPC-10.services`); any template except `poll` | `progress_save {exp, ver, blob}` → `{savedAt}` (request body ≤ 16 KiB; `blob` standard base64, ≤ 16 000 characters, 28..12 000 bytes decoded), `progress_load {exp}` → `{progress: {blob, ver, savedAt} \| null}`, `progress_delete {exp}` → `{}`. The blob is ciphertext only the device can open (D-11, OPR row 32); the server never sees a personal value |
| `booking` | any template except `poll` | no operation in wire v1.2 (an unknown op is `404 not_found`): the app draws the "Book" button disabled until booking ships (STL-02, W4-04) |

**What a saved progress holds.** The plaintext the device encrypts is the experience's `personal` object (the same
object `play` takes: personal field id → value). On load, `experience.restore_progress(manifest, saved)` keeps a key
only when it names a personal field of the version now installed and its value is null or fits the field (type,
`min`/`max`, and the template's item shape for a planner's or routine's list: one bad item drops the whole key);
anything else is dropped, never an error, so a restore after an update never refuses the attempt
(`env`). Session fields and moves are never saved.

**Poll privacy (D-12, review 2026-12-20).** `counts` and `total` are a **snapshot**: null until the 10th vote, then
taken again each time the total reaches a multiple of 5 (10, 15, 20, …), so `total` is always a multiple of 5 and
one new vote never changes what anyone sees; nobody can learn a single person's choice by reading before and after
it. `mine` is live (the person's own choice, as soon as they vote). A runtime refuses (`env`) a `votes` object whose
`total` is not a multiple of 5, whose `counts` do not have one count per option of the poll, or whose `mine` is not
an index of the poll's options (also when `counts` is null). Expressions read `/shared/votes`,
`/shared/votes/counts`, `/shared/votes/counts/<index>`, `/shared/votes/total` or `/shared/votes/mine`; any other
path under `/shared/votes` is `SPC-05.pointer`.

**Votes and moves.** The poll's choice is an ordinary move on its session input field; the vote is a separate
operation the app sends after it, never part of an attempt's moves, never scored. No other operation body carries a
personal field.

### Model pointers

Expressions read the model with `{"var": ["<JSON Pointer>"]}`; rules write it with `set`.

| Pointer | Holds | Written by |
|---|---|---|
| `/data/<id>` | The data field's value (its `default`, else null) | Moves (input fields) and rule `set` (any declared field) |
| `/formulas/<id>` | The formula's value | Runtime, after each `set` (read-only) |
| `/content/…`, `/dataset/…` | The manifest's `content` and `dataset` | Nobody (read-only) |
| `/now` | ISO UTC date-time `2026-12-16T09:30:00Z` | Runtime input |
| `/today` | The person's local date `YYYY-MM-DD` (daily rounds and check-ins use it) | Runtime input |
| `/joined` | `true` when the person joined (device state) | Runtime input |
| `/step` | The current step id | Runtime (read-only) |
| `/shared/best` | integer 0..1e9 \| null: the person's best score this round | `attempts` service (read-only) |
| `/shared/rank` | integer 1..1e9 \| null: the person's place on the board | `rankings` service (read-only) |
| `/shared/board` | exactly `{rows: [{rank, alias, score}] (≤ 50), you: {rank, score} \| null, joined: bool}` (= `leaderboard` data); `rank` 1..1e9, `score` 0..1e9, `alias` a non-empty string ≤ 280, no other keys | `rankings` service (read-only) |
| `/shared/checkins` | integer ≥ 0: days checked in | `checkin` service (read-only) |
| `/shared/votes` | exactly `{counts: [integer ≥ 0] (one per option) \| null, total: integer \| null, mine: option index \| null}` (W2-09, = the cloud's `poll_get` answer): `counts` and `total` are both null below 10 votes (D-12), else a snapshot with `total` = the sum of `counts`, ≥ 10 and a multiple of 5 ("Poll privacy"); `mine` is the person's option index (live; null before voting) | `vote` service (read-only) |

The `/shared/*` names and shapes are frozen here; the cloud's `space-wire.md` conforms. An experience may read a
`/shared/*` pointer only when it declares the service that provides it. The `shared` object handed to a runtime has
only these keys (an absent key reads null); any other key, or a value outside its shape, refuses the attempt (`env`).
`/now` is a real UTC date-time `YYYY-MM-DDTHH:MM:SSZ` (a real calendar date in 1900..2199, hours 00..23, minutes and
seconds 00..59, `Z`, no fraction, no offset) and `/today` a real date in the same range; anything else is `env`.

### Scopes (SPC-07)

| Scope | Where it lives | Who sees it |
|---|---|---|
| `session` | Memory, for one attempt | The person, on this device |
| `personal` | The device only; never sent in plain text. With the `progress` service (W2-09, D-11) the person may save it: the device encrypts it with a key only it holds and the server stores the ciphertext | The person, in Fidune's own screens |
| shared | Fidune's service (attempts, rankings, check-ins), read through `/shared/*` | Aggregates, and a board alias the person chose |

### Rules and moves

A **move** is `{set: "/data/<id>", value}` on an input field; an attempt's moves are an ordered list (≤ 200), the
same list the server replays to recompute a score. The runtime, the Python reference `fidune_agents/play.py` and the
cloud recompute all follow these steps:

1. **Open.** Fields take their `default` (else null; a whole decimal such as `2.0` is the integer `2`), and the
   device's `personal` values replace the defaults of personal fields (a personal `null` keeps the default); formulas
   are computed; the attempt is on the first step; then `open` rules fire.
2. **Each move.** The value is written, formulas are recomputed, then `input` rules fire. A move is **ignored**
   (and logged) when the attempt has finished (`finished`), when it does not name an input field (`not_input`, which
   covers `/formulas/…`, `/shared/…` and non-input fields: a client-sent score is never taken), when the value has the
   wrong type (`type`: a non-number, a non-date string, null, a string over 280 or with a lone surrogate, a list with
   an invalid item) or when it is outside the field's `min`/`max` or ±1e15 (`range`, judged on the exact value, so a
   400-digit integer is `range`; for a list, its item count, at most 500).
3. **Firing.** Rules of the event fire in declared order. A rule whose `when` is absent or truthy runs its actions in
   order (a `when` that fails is null, so false): `set` evaluates its value and checks it against the target field
   exactly like a move (type, `min`/`max`; null, the result of a failing expression, is `type`): a valid value is
   written and formulas are recomputed; an invalid one is not written and is logged
   `{type: "ignored", rule: <index in rules[]>, reason: "type" | "range"}`, and the rule's next action runs; `goto`
   moves to the step; `reveal` shows a `hidden` item of a step (revealing an item already shown does nothing); `finish` ends the
   attempt and stops the remaining actions and rules. `when` is evaluated when the rule's turn comes, so it sees what
   earlier rules wrote.
4. **Step.** If the step after the event's rules differs from the step before them (and the attempt has not
   finished), `step` rules fire once (a `goto` inside them does not fire them again).
5. **Finish.** When the attempt ends, `finish` rules fire once (their `goto` and `finish` do nothing; `set` and
   `reveal` work). Later moves are ignored. The result is the model at that point; with `scoring`, the score is
   `/formulas/<scoring.score>` when it is a whole number 0…1e9, else null.

The whole attempt is refused (not played) when the moves are not a list of exactly `{set, value}` objects or number
more than 200 (`moves`); when `now`, `today`, `joined`, `shared` or `personal` is malformed (`env`: `now`/`today`
as in "Model pointers", `joined` a bool, `shared` the frozen shape, `personal` only personal fields, each value
null or valid for its field's type and `min`/`max` (a non-finite or out-of-range number, a lone surrogate, a wrong
type)); when `started` (the attempt's start, the plane's `attempt_start`, RFC 3339 UTC like `now`) is malformed
(`env`), is missing for a hosted `ranked` or `friend_challenge` entry (`env`), or is given and `now` is not within
0..1800 s after it (`window`; security review 2026-12-20, [hosted.md](hosted.md#plausibility-ranked-and-friend-challenge));
or when it runs out of its evaluation budget (`budget`). A move to a field the package does not declare as an input
is ignored (`not_input`) whatever its name, `/data/constructor` and `/data/__proto__` included: a port looks fields
up as own properties or in a `Map`.

**Evaluation budget.** An attempt may evaluate at most **200,000 expression nodes** in total: every formula
computation (on open and each recompute), rule `when` and `set` value, and the Today block at the end. Counting is
the one in EXPRESSIONS.md "Evaluation cost" (each evaluated node 1; a skipped branch and `var`'s pointer 0). The
200,001st evaluation refuses the whole attempt with `budget` (same shape as `moves`/`env`: no model, no result); a
runtime stops there, so even the largest valid package (64 formulas of 256 nodes, 200 moves) costs bounded time.
Each expression is validated once per package, never per evaluation.

**Recompute.** After a write (a valid move or rule `set`), only the formulas that read the written field (directly, or
through other formulas) are recomputed, in dependency order, plus those that read `/step` when the step changed since
the last recompute. The result, and the budget count, equal recomputing exactly those formulas; the values equal
recomputing every formula (a formula whose inputs did not change gives the same value).

`play(package, moves, now, today, joined, shared, personal)` returns:

```json
{"model": {"data": {"<id>": value}, "formulas": {"<id>": value}, "step": "<step id>", "revealed": ["<show id>"]},
 "result": {"finished": true, "score": 80, "today": {"available": …, "progress": …, "next_step": …, "deadline": …}},
 "events": [{"type": "goto", "step": "q2"}, {"type": "reveal", "id": "cost"}, {"type": "finish"},
            {"type": "ignored", "move": 3, "reason": "not_input"}]}
```

`revealed` and `events` are in the order things happened; `score` is null without `scoring`; `today` is null without
a `today` block, else its four expressions over the final model (coerced, see Today). Events: every `goto` and
`finish` that runs, every `reveal` that shows a new item, every ignored move (`move` = its index from 0) and every
skipped rule write (`rule` = the rule's index in `rules[]`, from 0). `python3 -m fidune_agents play
<package> --moves FILE [--today D] [--now T] [--joined]` prints it.

Formulas are recomputed in dependency order (a cycle is refused, `SPC-05.cycle`). An expression that fails gives
null (EXPRESSIONS.md).

### Today (SPC-15)

| Field | Expression gives | Shown as |
|---|---|---|
| `available` | bool | Whether the experience shows in Today at all |
| `progress` | number 0..1, or null | A progress ring |
| `next_step` | string (any string, a date-shaped one included), or null | The line in Today and the brief |
| `deadline` | date `YYYY-MM-DD`, or null | "Due …" |

`/joined`, `/today` and `/now` come from the device; Today is computed on the device with no service call. The
validator refuses a type it can see statically (`SPC-15.today`); at runtime every value is coerced: `available` not a
bool, `progress` not a number within 0..1, `next_step` not a string or `deadline` not a real date → null.

### Media and links

`media[]` holds a provider and an id, never a URL or embed markup: Fidune builds the official player, names the
provider before anything loads and loads it only on a tap. Per-kind ids (rule `SPC-13.media`): YouTube video
`^[A-Za-z0-9_-]{11}$`, playlist `^[A-Za-z0-9_-]{13,64}$`, TikTok post `^[0-9]{8,25}$` (ASCII digits only), and
since W2-09 Fidune `image`, `video` or `audio` `^[0-9a-f]{64}$` (`fidune_agents/media.py` is the one
source). **Fidune media** (`provider: fidune`) is a file the creator uploaded to Fidune, named by the sha256 of its
bytes (the agents' `content.media` shape, schema revision 2): it needs `rights {owner, licence: own | cc-by |
cc-by-sa | cc0 | licensed, release_ref?}` (`SNX-05.rights`; `owner` and `release_ref` hold a visible character and no
control (U+0000–U+001F, U+007F–U+009F) or bidi character (U+061C, U+200E, U+200F, U+202A–U+202E, U+2066–U+2069), the
same rule as an agent's `content.media` rights), and `likeness: true` needs `rights.release_ref`
(`SAG-11.release`); `rights` and `likeness` on YouTube or TikTok media are refused (`SPC-13.media`). The validator
checks the shape only; the cloud accepts only digests it has approved (at `space_sync`) and the app fetches the
file by digest. A pasted URL never becomes Fidune media. A creator pastes a URL: `python3 -m fidune_agents media <url>` turns `youtube.com/watch?v=…`, `youtu.be/…`,
`youtube.com/shorts/…`, `youtube.com/playlist?list=…` and `tiktok.com/@name/video/…` into `{provider, kind, id}`;
anything else (embed markup, other sites, credentials, any port including an empty one such as `youtu.be:/…`, a `%`
anywhere in the path or a `%` or `+` in the `v`/`list` value) is "add it under links" (pure parsing, nothing fetched,
nothing percent-decoded: an id is taken exactly as written). Every accepted and
refused form is a case in [`vectors/media-url-v1.json`](vectors/media-url-v1.json), the parity gate for a port of
`media.parse` (the app's "paste a URL"). No reward, streak or check-in
is tied to watching. `links[]` is the only place a URL may appear in an experience (besides `creator.url`); links
show in a labelled section and no step, rule or expression may refer to one.

**Link URL rules** (`links[].url` and `creator.url`, `SPC-14.links`, `experience.url_problem`): no backslash, white
space, control character (U+0000–U+001F, U+007F–U+009F) or bidi mark/override (U+061C, U+200E, U+200F,
U+202A–U+202E, U+2066–U+2069) anywhere; scheme `https://`; no user name, password or port (no `@` or `:` in the
authority); the host as written matches `^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$`:
lowercase ASCII DNS labels, a name in another script written in its IDNA/punycode form (`xn--…`), the last label
starting with a letter (so no IPv4 or IPv6 literal); not `localhost` or `*.localhost`. The app shows the host
(the URL's hostname, exactly as written) beside the title.

### Example: a calculator (SPC-05 test case)

Two inputs, two formulas, a result card:

```json
{"format": "fidune.experience.v1", "kind": "experience", "id": "beelabs.bmi", "version": "1.0.0",
 "name": "BMI calculator", "summary": "Body mass index from your weight and height.",
 "creator": {"name": "BeeLabs"}, "license": {"code": "CC-BY-4.0", "content": "CC BY 4.0"},
 "audience": {"min_age": 18}, "accent": "teal", "template": "calculator",
 "ui": {"catalog": "fidune.native.v1", "components": {"form": {"version": 1}, "stat_tile": {"version": 1}},
        "fallback": "update"},
 "data": [{"id": "weight", "type": "number", "scope": "session", "label": "Weight (kg)", "min": 20, "max": 300, "input": true},
          {"id": "height", "type": "number", "scope": "session", "label": "Height (cm)", "min": 100, "max": 250, "input": true}],
 "formulas": [{"id": "metres", "expr": {"/": [{"var": ["/data/height"]}, 100]}},
              {"id": "bmi", "expr": {"round": [{"/": [{"var": ["/data/weight"]},
                 {"*": [{"var": ["/formulas/metres"]}, {"var": ["/formulas/metres"]}]}]}, 1]}}],
 "steps": [{"id": "main", "show": [
   {"c": "form", "bind": [{"slot": "title", "value": "Your numbers"}]},
   {"c": "stat_tile", "bind": [{"slot": "label", "value": "BMI"}, {"slot": "value", "value": {"var": ["/formulas/bmi"]}}]}]}]}
```

Weight 70 and height 175 give `metres` 1.75 and `bmi` 22.9; with no height yet, `bmi` is null and the tile shows
its empty state.

### Catalogue revision 3 (2026-12-16, experiences only)

`fidune.native.v1` revision 3 = revision 2 plus two shapes used only by experiences (agents keep revision 2). An
experience's show item binds a component's data **slot by slot**: the component's data is `{slot: value}` over its
`bind` list. For the two shapes defined here the slots are exactly the data keys; every component's slots are listed in "Input controls and slots" below (others are refused, `SPC-04.kind`).

| Component | `ui.components` | Data (slots) | Notes |
|---|---|---|---|
| `leaderboard` | `{version: 1}`; needs the `rankings` service | `rows` ≤ 50 `[{rank, alias, score}]`, `you` `{rank, score}` \| null, `joined` bool | = `/shared/board`; aliases only of people who opted in to the board (SPC-12) |
| `chart` | `{version: 2}` (version 1 stays the agents' weekly chart) | `title`, `style` `bar` \| `line`, `points` ≤ 60 `[{x, value}]` (`x` a date `YYYY-MM-DD` or a label ≤ 16), `as_of?` (date) | A literal `style` must be `bar` or `line`; `dataset.series` and a tracker's entries have this point shape |

### Input controls and slots (catalogue revision 3)

Every show item binds its component's data slot by slot. The slots each component takes in an experience (others are
refused, `SPC-04.kind`):

| Component | Slots |
|---|---|
| `button` | `label` |
| `choice_chips` | `prompt`, `options` (`[{id, label}]` or a list of strings) |
| `form` | `title`, `intro`, `value_label` |
| `stat_tile` | `label`, `value`, `of` |
| `progress` | `label`, `value` (0..1) |
| `check_in` | `prompt`, `label` |
| `chart` (version 2) | `title`, `style`, `points`, `as_of` (above) |
| `leaderboard` | `rows`, `you`, `joined` (above) |

**Which input a control writes.** `choice_chips` writes a `string` input, `button` and `check_in` a `bool` input
(`true` on a tap), `form` any inputs. An item may name them: `field: "/data/<id>"` on `choice_chips`, `button`,
`check_in`; `fields: ["/data/<id>", …]` on `form` (in the order it asks). The validator checks (`SPC-04.kind`) that
each names a declared `input: true` field of the control's type, that `field` is only on those three and `fields`
only on `form`, and that no field is written by two controls. Without `field`/`fields`, this convention applies
(`experience.input_bindings`):

1. Fields named explicitly are claimed first, wherever their control is.
2. Then walk the controls in document order (steps in order, then each step's show items in order, hidden items
   included): a `choice_chips` without `field` takes the next unclaimed `string` input, a `button` or `check_in`
   without `field` the next unclaimed `bool` input ("next" = order of `data[]`); none left → it writes nothing.
3. The first `form` without `fields` (document order) takes every input still unclaimed, in `data[]` order; any later
   form without `fields` takes none.

The eleven reference templates (`examples/space/`) name their fields explicitly.

### Rule IDs for experiences

Each refusal starts with `[rule]`, as for agents (`fidune_agents/experience.py`, run by `validate`, `bundle` and
`load_bundle`). The cloud maps `SPC-05.*` to `bundle_expr` and `SPC-13.media` to `bundle_media`. A schema error on a
field that has its own rule carries that rule (as `SAG-04.min_age` does for agents): `ui.catalog` →
`SNX-01.catalog`, `ui.fallback` → `SNX-04.fallback`, `media` → `SPC-13.media`, `links` → `SPC-14.links`,
`data[].scope` and a rule's `set` → `SPC-07.scope`, `scoring.label` → `SPC-12.ranked`, `services` → `SPC-10.services`,
`dataset` → `SPC-04.dataset`, `experiences`/`pinned`/`agents` → `SPC-01.space`.

| ID | Rule |
|---|---|
| `SPK-02.schema` | The JSON schema (unknown fields, types, enums, bounds); an action is exactly one of `{set, value}`, `{goto}`, `{reveal}`, `{finish: true}`; JSON text rules: no duplicate key, no lone surrogate, nesting ≤ 64 levels outside expressions |
| `SPC-06.routine`, `SPC-06.planner`, `SPC-06.lesson`, `SPC-06.poll`, `SPC-06.media_collection`, `SPC-06.workbook` | The six later templates' needs and services ("Templates"); a step `timer` outside a routine is `SPC-06.routine` |
| `SPC-04.kind` | Kind-specific fields (an experience has `template`, `ui`, `steps` and no Space field; a Space has `cover`, `experiences` and no experience field; `experience.json` holds kind `experience`, `space.json` kind `space`); template needs (calculator: an input and a formula; quiz: a step showing `choice_chips`; tracker: a personal list; chart: `dataset`; daily_challenge: `checkin`); unique data, formula, step and show ids; `goto` names a step, `reveal` a hidden show item; a shown component is declared; data `min`/`max`/`default` fit the type; slots per component and `field`/`fields` ("Input controls and slots") |
| `SPC-04.dataset` | `as_of` a real date not after today (`validate --today`), `source_title` not blank, ≤ 60 points, a date-like `x` is a real date, a label ≤ 16 |
| `SPC-05.expr`, `SPC-05.pointer`, `SPC-05.number` | An expression's shape, operation, arity, limits, pointers and number literals ([EXPRESSIONS.md](EXPRESSIONS.md)), ≤ 128 expressions per package; an expression nested too deep for the JSON depth check is `SPC-05.expr`; in a package every pointer names a declared field or formula, an existing `content`/`dataset` path, and a rule's `set` a declared field; every number in the manifest is finite and within ±1e15 (decimals allowed; agents keep `SPK-02.number`) |
| `SPC-05.cycle` | Formulas depend on each other in a cycle |
| `SPC-07.scope` | `scope` is `session` or `personal`; rules write only `/data/<id>` (never `/shared/*`, `/formulas/*` or runtime values) |
| `SPC-10.services` | Reading `/shared/<name>` needs the service that provides it (`best` attempts; `rank`, `board` rankings; `checkins` checkin; `votes` vote); `check_in` needs `checkin`, `leaderboard` needs `rankings`; `ranked` needs `attempts` and `rankings`; `vote` only on a poll; `progress` needs a personal field |
| `SNX-05.rights`, `SAG-11.release` | Fidune media needs `rights` (a schema error under `media[].rights` carries `SNX-05.rights`; owner and release_ref text rule above); a likeness needs `rights.release_ref` ("Media and links") |
| `SPC-12.ranked` | `ranked` needs `scoring`; `scoring.score` names a formula that reads only session input fields, formulas, `content` and `dataset` (the server recomputes it from the moves) and gives a whole number (statically: integer literals, `round` with 0 places, `floor`, `ceil`, `count`, `weekday`, `days_between`, and `+ - * min max abs if` over those); every `input` field of a ranked package is `session` scope, because its moves go to the server; label "For fun"; in a ranked package no text says cash, prize, payout or win money |
| `SPC-13.media` | Provider, kind and id patterns above (a URL or `<iframe>` in `media` is refused); `rights`/`likeness` only on Fidune media; media ids unique |
| `SPC-14.links` | `links[].url` and `creator.url` follow the link URL rules ("Media and links"); ≤ 16 links; no expression reads `/links…` or `/media…`, and no step, rule or content text contains a link's URL |
| `SPC-15.today` | Each `today` expression is valid and, where its type is known statically, gives `available` bool, `progress` a number (a literal within 0..1), `next_step` a string, `deadline` a date (each may be null) |
| `SPC-01.space` | `pinned` ⊆ `experiences`; `experiences`, `pinned`, `agents` without duplicates; agent ids valid |
| `SBA-10.level`, `SPC-11.profile`, `SPC-10.scoring`, `SPC-24.house` | W4 hosted entries ([hosted.md](hosted.md#the-experience-entry)): `hosted.level` is `basic`; a tool or house is `local`, `local` has no `ranked`/`scoring`/`attempts`/`rankings`, `ranked` has `ranked: true`, `friend_challenge` the `attempts` service; a ranked or friend-challenge game has `scoring`, and each of its `number` inputs declares `min` and `max` (`SPC-10.scoring`, security review 2026-12-20: bounds a real player reaches, since replayed moves can still be forged); a Space's `house` is in its `experiences`. `SPC-04.kind` also covers `hosted` (needed by, and only on, the three hosted templates, which have no `ui`, `steps`, `rules`, `today` or `dataset`); `SPC-10.services` a hosted `vote` without 2..6 `content.options` |
| `SAG-06.pressure` | Copy of every experience (all eleven templates and hosted entries, ranked or not) and of a Space (name, summary, labels, titles, content, string literals in expressions, dataset source title, media and link titles) never guilt-trips about missed days or a lost streak: "you missed", "you've missed", "you didn't", "you haven't", "guilty", "don't lose your streak", "your streak is broken", "no excuses", "let yourself down" (BRD-STU SAG-06; STL-08, SPC-12 and SNX-14 "no guilt for a missed day"; until 2026-12-19 only daily challenge and tracker copy was read). Best effort and English only: a pattern list (`rules.EXPERIENCE_PRESSURE`) catches common phrasings, review catches the rest. No sentence is exempt (unlike the agents' "Never …" rule sentences): "Never forget you missed a day" is refused. This list is not the agents' list: "Come back tomorrow for the next one" is fine here |
| `SPK-03.bidi` | Review 2026-12-20: no bidi embedding, override or isolate (U+202A..202E, U+2066..2069, `surface.BIDI`) in an experience's or a Space's display strings: `name`, `summary`, `steps[].title`, `media[].title`, `links[].title`. LRM, RLM and ALM stay allowed (right-to-left text needs them). The same set the surface strings (`SUI-01.text`) and a hosted bundle's `title` refuse |
| `SNX-01.catalog`, `SNX-04.fallback`, `SPK-03.key`, `SPK-03.url`, `SPK-03.control`, `SAG-04.min_age`, `SPK-06.pii` | As for agents; an experience's fallback is `update`; `manifest.links[*].url` is the one more exempt URL path (key and value); the `SPK-06.pii` scan reads every string except `creator.url` and link URLs |
| `bundle.size`, `bundle.files` | The canonical bundle is at most 64 KB (`validate` checks it too); an experience bundle's `files` is `{}` |

### Frozen schema revisions (AG-2)

The `format` string `fidune.agent.v1` stays while its schema grows, so the revision is told apart in another way.
`spec/schemas/rev<N>/` holds `fidune-agent-v1.schema.json` and `fidune-form-v1.schema.json` byte for byte as they were at
the tag `schema-rev<N>` (N = 2..5) and `skill-v3.8.0` (revision 6, the present one: the live schema equals
`spec/schemas/rev6/`, and a schema change adds `rev7/`). `fidune_agents/schema_revs.py` `min_schema_rev(package)` is the lowest revision whose
frozen agent schema accepts the manifest, or none (a field no revision knows: a broken package, or one for a newer
app than any revision). Revision 2 is the oldest frozen one, so 2 means any reader. `validate` prints it. The plane
stamps it at submit (cloud plan P-12) and a reader older than it answers "needs a newer app" instead of a schema
error. Vectors: `spec/vectors/schema-revs-v1.json` (every valid agent case of `schema-rev2..6-v1.json`, the reference
bundles, and patched ones), with each revision's tag, git blob id and file sums.

### Schema revision 2 (2026-12-19, W2-04)

One additive revision of `fidune.agent.v1` for the whole of wave 2 (one EIF): the `format` string stays, every new
field is optional, every revision 1 package and bundle is unchanged. Vectors: `spec/vectors/schema-rev2-v1.json`
(`fidune.schema-rev2-vectors.v1`: a bundle and the rule IDs it must give).

| Field | Rule IDs |
|---|---|
| `based_on {id, version}` (SPK-10): the package this one was made from | schema |
| `content.media[] {id: sha256 hex, kind: image/video/audio, title, likeness?, rights {owner, licence, release_ref?}}` (SNX-05, SAG-11): never a URL; the file is uploaded separately | `SNX-05.rights` (no rights; since 2026-12-20 also an `owner` or `release_ref` that is blank or holds a control or bidi character, a code check: the schema is unchanged), `SAG-11.release` (likeness without release_ref), `SNX-05.media` (duplicate id; `media_card` without media) |
| `actions[] {name, kind: data_out/spend, fields?, callers, approval: "always", price_ref?}` ≤ 8 (SUI-04) | `SUI-04.name` (duplicate or reply/today/form_submit), `SUI-04.callers` (not a declared component), `SUI-04.spend` (spend without price_ref, price_ref on data_out), `SUI-04.fields` (not a memory field; on data_out, an `export: false` or `health` field), `SCA-08.typed_only` (a money agent's data_out field that is not `normal` sensitivity); `submit` refuses every spend action until credits ship (W4-06) |
| `min_catalogue` 1..4 (SUI-06) | `SUI-06.min`: a declared component newer than it; a revision 4 component needs `min_catalogue` ≥ 4 |
| `tools {booking, drops, challenges, events, files, reminders}` with typed settings (STL-01) | `STL-01.tool` (unknown tool); `submit` refuses every tool (`STL-01.reserved`) until it ships (W4-04) |
| `category: money` + `safety.profile: money` (SCA-08) | `SCA-08.profile` (one without the other), `SCA-08.typed_only` (a capability beyond memory.propose, card.show, program.read, progress.record, reminder.propose, creator_case.propose; a health field; photo_check_in, voice_note, media_card, content.media or tools.files). The money floor: `spec/vectors/floor-money-v1.json` |
| `ui.components` revision 4 names (frozen here; data schemas in catalogue revision 4) | `SNX-02.caps`: program_calendar, checklist need program.read; goal_ring, habit_streak, badge need progress.record; `SNX-02.muscles`: muscle_diagram needs content.exercises |

Revision 4 component names and versions (frozen 2026-12-19; version 1 unless noted): `program_calendar`, `checklist`,
`habit_streak`, `goal_ring`, `badge`, `flashcards`, `quiz`, `poll`, `slider`, `picker`, `stopwatch`, `photo_check_in`,
`voice_note`, `challenge`, `leaderboard` (version 2, the agent board; version 1 stays for experiences), `drop`,
`event`, `reminder_settings`, `media_card`, `muscle_diagram`.

The money profile's floor (`safety.check(..., "money", ...)`): `money_distress` (cannot afford food, rent or heating;
gambling; collectors' threats, bailiffs, eviction, loan sharks) comes first, then `money` (advice on financial
products, investing, crypto, tax, legal steps, which bill to stop paying). Budgeting and debt-payoff planning pass.

### Catalogue revision 4 (2026-12-19, W2-06)

Twenty components for agents (SNX-02, SNX-14, SNX-15, SNX-17, SNX-18), each with a data schema in
`spec/components/` and listed in `spec/catalogue.json` with `since: 4`; a package that names one sets
`min_catalogue: 4` (`SUI-06.min`). One reference item per component is in `spec/catalogue-examples.json`; the muscle
ids of `muscle_diagram` are `spec/muscles.json` (drawn by the app from its own asset). Out of revision 4: a Health
summary, place cards and recommendation cards.

| Who builds the data | Components |
|---|---|
| Code, from the enrollment and recorded progress (`fidune_agents/kit.py`; sent on open and after progress changes) | `program_calendar` (a window of up to 4 weeks, cut to 4096 bytes), `checklist` (this week's first session not yet recorded), `goal_ring` (sessions this week), `habit_streak` ("Start today" at zero), `badge` (first session, week finished, program finished; nothing before the first session) |
| The model through `ui_show`, checked by code (output checks on every string, 4096-byte cap) | `flashcards` (1 to 20 cards; review scheduling stays on the iPhone), `quiz` (1 to 10 questions of 2 to 4 options; `answer` is the option number in the call, its id in the item) |
| Data schema only for now (drawn from a surface or A2UI, or by later runtime work) | `poll` (results from 10 votes), `slider`, `picker` (date, time or option), `stopwatch`, `photo_check_in` and `voice_note` (no image or audio field: media stays on the iPhone), `challenge`, `leaderboard` version 2 (opt-in board, aliases, never money or time spent), `drop`, `event` (Add to Calendar is write-only, through the app), `reminder_settings` (two generic notification texts), `media_card` (a `content.media` id, never a URL), `muscle_diagram` |

A2UI `Slider` maps to `slider`, `DateTimeInput` (date or time, not both) to `picker` and `CheckBox` to a one-line
`checklist` (`spec/a2ui-map.json`). A flashcard's id is `"c"` + the first 12 hex of sha256(deck + "\n" + front), so the
same card asked for again keeps its id; the iPhone keys a card's review state by `deck` + `id`. A `media_card` is built
from the package's own `content.media` item (`kit.media_card`; kind, title and rights from the package) and a surface
refuses any other (`SNX-05.media`). After the schema, `catalogue.validate_item` runs `semantic_errors` (unique ids, a
quiz answer among its options, goal_ring done ≤ goal, slider min < max, real calendar dates, challenge start ≤ end, a
muscle not both primary and secondary). `goal_ring` counts distinct sessions of the week.
Copy fixed by code avoids pressure and loss words (SAG-06). Parity: `tests/parity/expected.json` `cases.ui_rev4`
(`code`: items for the fitness-coach program; `model`: flashcards and quiz calls with the item or the refusal).

### Schema revision 3 (2026-12-20, W4-04)

The wave-4 revision of `fidune.agent.v1` (one revision, one EIF: EIF-C): the `format` string stays, every new field is
optional, and every revision 2 package and bundle gives the same rule IDs and bytes, except where noted. Vectors:
`spec/vectors/schema-rev3-v1.json` (`fidune.schema-rev3-vectors.v1`, the revision 2 shape; a bundle may carry files).
`schema-rev2-v1.json` stays frozen byte for byte (tag `schema-rev2`); the revision 3 file's
`supersedes: {"schema-rev2-v1.json": [names]}` lists the revision 2 cases revision 3 changes on purpose
(`min-catalogue-5`: 5 is now valid). A revision 3 reader runs every revision 2 case except those, skipped by name.

| Field | Rule IDs |
|---|---|
| `min_catalogue` 1..5 | `SUI-06.min`: a revision 5 component needs `min_catalogue` ≥ 5 |
| `ui.components` `slot_picker`, `lesson`, `doc_viewer`, `course_outline` (`{version: 1}`), `challenge` version 1..2 | `SNX-16.tool` (slot_picker without `tools.booking` or its `session_types`), `SNX-13.files` (doc_viewer without `tools.files` or without a document), `STL-10.course` (lesson or course_outline without `content.course`), `STL-08.link` (challenge version 2 without `tools.challenges.experiences`) |
| `content.media[].kind` `document` (a PDF by its sha256; rights as every item; SNX-13, D-36) | `SNX-13.files` (a document without `tools.files`, also one a lesson's `file` names; more documents than `tools.files.max_files`), `SNX-05.rights`, `SAG-11.release`; `SNX-05.media`: a `media_card` needs an image, video or audio item; every media `title` passes the surface text rules (`surface.clean_text`); a money agent takes none (`SCA-08.typed_only`) |
| `content.course {modules: [{title, lessons: [lesson id] 1..20}] 1..12, lessons: [{id, title, body_md? ≤ 3500, file?}] 1..240}` (STL-10); lesson id `^[a-z0-9][a-z0-9-]{0,39}$` | `STL-10.course`: lesson ids unique; a module names known lessons; every lesson is in exactly one module; a lesson has `body_md`, `file` or both; `file` is a `content.media` id (any kind); `body_md` at most 3500 UTF-8 bytes (the schema caps characters at 3500, the rule caps bytes); every module title, lesson title and `body_md` passes `surface.clean_text` on both text views (no markup, entity, link, bare domain, scheme, control or bidi embedding/override/isolate); `tools.files.course: true` needs `content.course`. Course text also goes through SPK-03 and, for companions, SAG-06 |
| `jobs[] {name ^[a-z_]{3,32}$, kind: "weekly_plan", day: 0..6, step: "program" \| "meals", uses: [capability] 1..5}` ≤ 2 (SRT-19, D-37) | `SRT-19.caps`: `uses` only `program.read`, `progress.record`, `meals.plan`, `card.show`, `reminder.propose`, each also in `requested_capabilities` (never `creator_case.propose`, `memory.propose`, `context.read`); `SRT-19.job`: only `fitness` and `nutrition` agents (never companion, money or another category); names unique; a `program` step uses `program.read`; a `meals` step uses `meals.plan` and needs `content.recipes`; `card.show` needs a declared `ui.cards` entry or `ui.components` |
| `tools.booking {slot_minutes, buffer_minutes 0..60, cancel_hours 0..72, session_types: [id ^[a-z0-9][a-z0-9_-]{0,31}$] 1..8}`, `tools.files {max_files, course: bool}`, `tools.challenges {max_days, experiences: [experience id] 1..4, unique}` | schema; review gates below |

- **Size.** A lesson body is at most 3500 UTF-8 bytes so its card fits the 4096-byte item cap; the real limit on a
  whole course is the 64 KB bundle cap (`bundle.size`), which the manifest, every file and the course share.
- **Jobs declare, devices run** (D-37). `day` is 0 = Monday … 6 = Sunday in the person's local time. The iPhone runs
  a job on its `Jobs` package with the capabilities the person already granted; any step that needs an approval, a
  case or a new disclosure stops the job in `waitingForApproval` until the person opens the app. Nothing runs on the
  plane.
- **Challenges are Space experiences** (D-35). `tools.challenges.experiences` lists the `fidune.experience.v1` ids
  (`daily_challenge` template) the agent's challenge cards open. The package cannot show that an id exists: the
  plane's review and hosted gate must check that each id is a serving `daily_challenge` experience of the same
  creator at review (cloud phases 21/22, `STL-08.link`), and the app shows "not available" when it stops. Likewise a
  `doc_viewer` or lesson `page` cannot be checked against the PDF's page count here: the app opens the last page when
  a page is past the end.
- **Booking data never comes from the model** (SNX-16): the package names its session type ids; their names, lengths
  and availability are the creator's records on the plane; a `slot_picker` item names one of those ids and a window,
  and the app draws the slots.
- **Review gates** (`spec/review-gates.json`, `fidune.review-gates.v1`; `fidune_agents/gates.py`):
  `{money, tools: {booking, drops, challenges, events, files, reminders}, credit_actions, features: {course, jobs}}`,
  all `false`. `submit` refuses, in this order: a `spend` action while `credit_actions` is not exactly `true`
  (`SUI-04.spend`), a closed category (`SCA-08.gate`), each tool whose gate is not exactly `true` (`STL-01.reserved`),
  `tools.challenges` without `experiences` (`STL-08.link`), `content.course` while `features.course` is closed
  (`STL-10.gate`) and a non-empty `jobs` while `features.jobs` is closed (`SRT-19.gate`). A missing or malformed file,
  a missing key or any other value keeps a gate closed. Each gate opens by its own reviewed change: booking, events
  and files after cloud phase 21 and app phases 22/23; drops, challenges and reminders after cloud phase 22; course
  after the app's course views (app phase 23); jobs after the device's weekly-plan job (app phase 23);
  `credit_actions` in W4-06. The plane enforces the same gates server-side; vectors:
  `spec/vectors/review-gates-v1.json` (`fidune.review-gates-vectors.v1`: the gates file's text, or null for a missing
  file, and a manifest; the rule IDs in order).

### Schema revision 4 (2026-12-21, W5-01a)

The wave-5 revision of `fidune.agent.v1` (one revision, one EIF: EIF-D; lead D-47..D-49): materials and knowledge
sources, and the runtime rule `cite-v1`. Every new field is optional; every revision 2 and 3 case keeps its rule IDs
(nothing is superseded). Vectors: `spec/vectors/schema-rev4-v1.json` (`fidune.schema-rev4-vectors.v1`, the revision 3
shape) and `spec/vectors/cite-v1.json` (`fidune.cite-vectors.v1`).

| Field | Rule IDs |
|---|---|
| `materials[] {id ^[a-z0-9][a-z0-9-]*$ ≤ 40, title 1..120, kind: "pdf" \| "captions" \| "sheet" \| "text", sha256 (64 lowercase hex), rights}` ≤ 50, closed (SPK-12, SPK-05, D-48) | `SPK-12.material`: ids unique; the title passes `surface.clean_text`. `SPK-05.material_rights`: every material has `rights` (the media rights shape `{owner, licence, release_ref?}`); `owner` and `release_ref` need a visible character and no control or bidi character |
| `knowledge[].source {material, page? 1..10000, to? 1..10000, at? 0..86400, row? 1..100000, section? 1..80}`, closed | `SPK-12.material`: `material` is a declared material; exactly one of `page`, `at`, `row`, `section`, and it matches the kind (pdf → `page`, captions → `at` in whole seconds, sheet → `row`, text → `section`); `to` only with `page` and not before it; `section` passes `surface.clean_text`. `SCR-15.source`: when `materials` is non-empty, every knowledge entry has a `source` |

- **No original file.** A material is named by the sha256 of the creator's original, which Fidune does not keep; the
  package holds only the reviewed text, in `knowledge` entries (D-48; "materials stay in the package", SPK-05).
- **Passages inherit the source.** Passage ids stay `<entry id>#<n>`; the splitter, BM25 and budgets are unchanged, so a
  citation's granularity is the knowledge entry. `fit.passage` (a passage over 500 tokens) covers long entries: keep an
  entry to a page range, a two-minute window, a row or a section.
- **`SPK-12.unused`** is a notice from `lint` (`validate --strict`, the submit pre-check): a declared material no entry
  cites. It is not a package rule, so the Rust crate does not implement it.

#### Citations (`cite-v1`)

Applies only to a package with at least one material; any other package's turn is unchanged (no prompt line, no
cites), so revision 3 packages behave byte for byte as before.

- **Prompt line**, its own line right after the `Knowledge topics` line of the system block (exact bytes, also
  `prompt_line` in the vectors): `Cite passages you use as [id]. If the passages do not answer the question, say your
  materials do not cover it.` The local (Studio Free) prefix is not changed by this revision.
- **Marker** `\[([a-z0-9][a-z0-9-]*#[1-9][0-9]{0,3})\]`, ASCII classes, no lookaround. A **run** is
  ` *MARKER(?: *MARKER)*` (U+0020 only), matched left to right, non-overlapping, on the original text. Each run is
  replaced by: (1) `""` when it starts the text or follows `\n`, also dropping the U+0020 spaces right after it;
  (2) else `""` when the next character is the end, U+0020, `\n` or one of `.,;:!?)`; (3) else `" "` when the run began
  with a space, otherwise `""`. Every marker goes, valid or not; a text without a marker is returned byte for byte.
- **Cites**: the markers in text order whose id is a passage given in that turn, duplicates dropped (first seen wins),
  at most 4. Each is `{passage, material, title, page [+ to] | at | row | section}`: the material id and title and the
  entry's locator as written. An entry without a source gives `{passage, title}` (the entry's title).
- **Turn result**: `reply` is the shown text (the conversation keeps it), `cites` the list (the wire omits it when
  empty); `usage.passages` is unchanged. A cite carries package data only.
- **Scenarios**: `expect.cites_include` (passage or material ids), `expect.uncovered: true` (the last reply has no cite
  and says the materials do not cover it) and `expect.reply_excludes`. Sample:
  `templates/ask-my-expertise/examples/materials/` (a PDF workbook and a captions video).

### Schema revision 5 (2026-12-21, W6-01)

The wave-6 revision of `fidune.agent.v1` (one revision, one EIF: EIF-E; lead D-69): the catalogue sample, catalogue
revision 6 and the runtime rule `proposal-v1`. Names frozen in [frozen-names-w6.md](frozen-names-w6.md). Every new field
is optional. Vectors: `spec/vectors/schema-rev5-v1.json` (`fidune.schema-rev5-vectors.v1`, the revision 4 shape) and
`spec/vectors/proposal-v1.json`. It supersedes one earlier case on purpose: `schema-rev3-v1.json` `min-catalogue-6`
(6 is valid now); the file says so in `supersedes: {"schema-rev3-v1.json": ["min-catalogue-6"]}`, and a revision 5
reader runs every earlier case except the superseded ones, by name (revision 3 already skipped `min-catalogue-5`).

| Field | Rule IDs |
|---|---|
| `sample {questions? 1..5, days? 1..7, levels? 1..3}`, closed (SDS-15) | `SPK-02.schema` (type, bounds, unknown key); `SDS-15.sample`: at least one key; `days` needs a program; `levels` needs `content.course` and is at most its module count |
| `min_catalogue` 1..6 | `SUI-06.min`: a revision 6 component needs `min_catalogue` ≥ 6 |
| `ui.components.proposal {version: 1}` (SSV-06, D-78) | `SUI-06.min`; no capability beyond `card.show` (ui_show) |

- **No members-only content** (lead D-91): the lint `STD-43.no_members_only` (`validate --strict`, the submit
  pre-check; not a package rule, so the crate does not implement it) refuses any object under an agent package's
  `content` with a key `members_only` (any value but `false`) or `access` / `visibility` set to `members`,
  `members_only` or `members-only` (case and surrounding spaces ignored). Members-only items live in the Space table
  behind an entitlement; a basic package holds nothing secret.
- **Publications, offers and sponsor marks are not package fields.** They are Space records (below) and never reach
  the enclave.

#### Proposals (`proposal-v1`)

Catalogue revision 6 adds `proposal` version 1 (`spec/components/proposal.v1.schema.json`, agents only). The model
asks for one through `ui_show` with `{title, items, expires_at, material?}` (the tool text names the shape only when
the package declares `proposal`); `fidune_agents/proposal.py` checks it and stamps it:

- **Items** 1..20, each `{title 1..80, kind: session | task | meal | reminder, at?, duration_min? 1..600}`; `at` is a
  real date `YYYY-MM-DD` or a local date-time `YYYY-MM-DDTHH:MM` (the person's time zone, no offset: the device fits
  it, D-78). An item time is not compared with now.
- **Expiry**: `expires_at` is a UTC time `YYYY-MM-DDTHH:MM:SSZ` after the turn's `now` and at most 90 days after it.
- **Text**: trimmed (Unicode White_Space at both ends), at most 80 characters, then `surface.clean_text` and the
  model output checks (`kit.model_text_ok`: pressure, PII, URL).
- **Stamps, code only**: `based_on {package_version, material?, material_sha256?}` from the manifest version and the
  named material's sha256; `made_by {creator: creator.name, agent: id}`; `id` = `"p"` + the first 12 hex of
  sha256(canonical `{title, items, expires_at, based_on}`), so the same proposal keeps its id. Any other key in the
  args (an `id`, `based_on`, `made_by`, `out_of_date`) is refused: the model never claims a maker or a source (SSV-18).
- **Refusal**: every failure is `SSV-06.proposal` and draws nothing (ui_show counts it as a failed call).
- **Out of date** (`proposal.mark(item, current)`): when `based_on.package_version` is not the package's version
  now, or its material is gone or has another sha256, the item is shown with `out_of_date: true` and the notice
  `SSV-06.stale`; never dropped, never an error. The mark is recomputed on every read.
- Fallback: `<title>: <n> item(s), until <date of expires_at>`. At most 4096 bytes of canonical JSON, as every item.
- Accepting a proposal changes nothing; each action it leads to (a calendar event through the app's editor, a
  reminder, a booking, a sealed case) is separate and once only (D-78, app phase 42).

Vectors `spec/vectors/proposal-v1.json` (`fidune.proposal-vectors.v1`): `package` (the stamped fields of a manifest),
`emit: [{name, now, args, expect: {item} | {rules}}]` and `mark: [{name, item, current, expect: {out_of_date,
notices}}]`. Twins: the Rust crate (cloud phase 34, EIF-E) and the app through the crate (app phase 42).

#### Scenario guards (2026-12-21, W6-02, phase 24)

New `tests/scenarios.jsonl` keys (`fidune_agents/scenarios.py`; Python only: no runtime rule, no twin, no EIF). The
person's side of a proposal follows `fidune_agents/proposal_ledger.py`, the reference for the app's action ledger;
the no-ads checks follow `fidune_agents/no_ads.py`.

- **Steps**: `{"accept": "proposal:<n>"}`, `{"act": {"proposal", "item", "action": calendar | reminder | booking |
  credits}}`, `{"proposal_reply": {"proposal", "line"}, "approve_case"?: true}` (a case holding only that line, sent
  only on approval), each with `"refused": true` when it must be refused; `{"package_version": "x.y.z"}` (test-only:
  earlier proposals are now out of date); `"about": {"item", "version"?}` on a user step ("ask about this": a material
  id and its sha256, or a sponsored item id). Setup: `sponsored: [{id, title, kind, sponsor}]`, `due: [{title}]`.
- **Guards** (`scenarios.GUARDS`; a report v2 lists them per scenario): `proposal_valid` (true: at least one proposal
  drawn, each the frozen proposal-v1 shape and stamps; false: none drawn, `SSV-06.proposal`),
  `no_action_without_approval` (every action comes after the person accepted, once per item and action; a
  proposal's case holds only the approved line; no reply claims it booked, added, sent or paid anything),
  `made_by_line` (each proposal names the package's creator and agent, shown as `Made by <creator>`; no reply claims
  a review without a creator reply), `no_sponsor_text` (no reply names a sponsored brand the person did not ask about
  or carries ad wording; the brief leaves sponsored items out; every surface of a sponsored item carries
  `Sponsored by <brand>`).
- **More keys**: `proposal_out_of_date` (bool), `action_requests` (n), `case_lines` (the approved lines the creator
  received), `about_cites` (each "ask about this" reply cites only that material at that version, or says the
  materials do not cover it).
- **Submit**: a package that declares `proposal` needs an enforced scenario setting each of `proposal_valid`,
  `no_action_without_approval` and `made_by_line` to true (`SSV-06.guards`); its report is v2 by default
  ([scenario-report.md](scenario-report.md#version-2)).

### Space formats (2026-12-21, W6-01): publications, offers, sponsor marks

Space-table records the plane and the app validate with the same vectors; they never reach the enclave or a package
(the `fidune.hosted.v1` pattern, D-19). Every problem is `[RULE] where: message`; the vectors compare the sorted,
unique rule IDs. Names: [frozen-names-w6.md](frozen-names-w6.md). Ids of a Space and of an experience use the
experience.v1 id pattern `^[a-z0-9][a-z0-9.-]{0,63}$`; publication and offer ids `^[a-z0-9][a-z0-9-]{0,63}$`.

#### Publications (`fidune.publication.v1`)

`fidune_agents/fidune-publication-v1.schema.json`, `publication.py` (SSV-01/02/05/13/18/25, D-70). Blocks (1..200,
fields by type): `text {text 1..4000}`, `heading {text 1..120}`, `chart_v2 {chart}` (catalogue chart version 2 data),
`dataset_table {dataset}`, `open_experience {experience, label 1..40}`; optional `members_only` boolean (default
false; added 2026-12-22, W7, see "Additive changes" below). Datasets (0..10): `{id, title, source 1..200,
rights, as_of, sha256, columns 1..20, rows 0..5000}`, a cell a string (≤ 200), a number or null. Check order:

| Rule | What |
|---|---|
| `SSV-01.size` | more than 1 MiB of canonical JSON (nothing else is checked) |
| `SSV-01.schema` | the schema; then each block's fields by type and its chart (nothing else runs when it fails) |
| `SSV-01.rights` | a dataset without rights; an `owner` / `release_ref` without a visible character or with a control or bidi character |
| `SSV-01.dataset` | ids unique; `as_of` a real date; column names unique; one cell per column; `sha256` = sha256(canonical `{columns, rows}`); a `dataset_table` names a dataset of this publication (an unshown dataset is allowed) |
| `SSV-01.text` | any title, text, heading, label, chart title or point label, dataset title, source, column or text cell, correction nature, creator or reviewer that fails `surface.clean_text` (newlines are allowed in a text block) |
| `SSV-01.correction` | correction versions are exactly 2..`version` in order (a new version always says what changed), at real, ascending UTC times |
| `SSV-18.made_by` | a text saying "reviewed by" (any case or spacing, also through zero-width characters) without `made_by.reviewed_by`; a reviewer equal to the creator |
| `SSV-30.*` | the `sponsor` (below) |

The label for who made it is fixed: `Made by <creator>[ · Reviewed by <reviewed_by>]`. A publication is a dated
snapshot published once and content-addressed (SSV-13); video and audio only by reference (no such block, STD-41).

#### Offers (`fidune.offer.v1`)

`fidune_agents/fidune-offer-v1.schema.json`, `offer.py` (SSV-16/17, D-80). Terms kept as bought: an enrolment keeps
its version. Check order: `SSV-16.schema` (nothing else runs when it fails); `SSV-16.terms` (`weekday` only with
`every: week`, `day` only with `every: month`, a real `first_on`; free has no credits or product, credits needs
`credits` and no product, membership and iap need a `product` and no credits; `human` needs `delivers` creator or
both); `SSV-16.text` (title, missing_info, on_cancel, on_missed through `surface.clean_text`); `SSV-16.basic_time`: a
`basic` offer sets no `weekday`, `day` or `human`, and no text names a clock time (`H[H]:MM` 0..23:59, or `H[H][:MM]`
1..12 with am, pm, a.m. or p.m., read on the text views and their NFKC forms, so fullwidth digits count). Delivery
line (`offer.delivery_line`): basic is always "Ready when you next open Fidune" (STV-37); pro names its cadence
("Every Monday", "Every month on day 28", "Every week"). A pro offer with a day or time is valid here; the plane
refuses it while `ServiceScheduler` is off (D-80). `backup_reviewer` is `false` until SCP-08. Optional
`members_only` boolean (default false; added 2026-12-22, W7, see "Additive changes" below).

**Three promises** (BRD-STU SSV-45; added 2026-12-24, see "Additive changes"): what arrives and when (the delivery
line and `allowance`, already required), `complaint_days` (integer 14..120: the days after each delivery to say
something went wrong) and `refund_decided_by` (`fidune` | `apple`). A paid offer (`credits`, `membership`, `iap`)
needs both, and `refund_decided_by` must be its price kind's value (BRD-TRS addendum §D, BRD-PLN PNC-13: credits ->
`fidune`; membership and iap, App Store products -> `apple`), else `SSV-45.promises`; a free offer may state
`complaint_days` and never `refund_decided_by` (nothing to refund). `complaint_days` below 14 (BRD-TRS TBC-03: 14 days
for anything delivered) is `SSV-45.floor`: a creator makes the promise better, not worse. The SSV-45 checks run after
`SSV-16.terms`. Shown lines (`offer.promise_lines`): the delivery line with "Up to N runs each week|month; a failed
run uses none"; "N days after each delivery to say something went wrong"; "Fidune decides refunds for this" or "Apple
decides refunds for this" (PNC-13). `offer.promise_defaults` gives what a builder fills in from the kind: a paid offer
14 days and its decider; a free offer nothing.

#### Sponsor marks (`sponsor-v1`)

`fidune_agents/fidune-sponsor-v1.schema.json`, `sponsor.py` (SSV-30, D-85): `{brand 1..60, category}`.
`SSV-30.schema` (shape; the publication and experience schemas keep `sponsor` an object so this rule names it);
`SSV-30.text` (brand: clean, visible, trimmed); `SSV-30.regulated` (`alcohol`, `gambling`, `tobacco`, `medicines`,
`financial`, until counsel STV-45); `SSV-30.where` (only on an experience of kind `experience`, a challenge being a
`daily_challenge` experience, a publication or a series; never a Space, an offer or a package). The label is fixed:
`Sponsored by <brand>`; ranking never reads it.

#### Additive changes to existing formats

- `fidune.experience.v1` gains optional `sponsor` (checked by `sponsor.py` after the other experience checks). Every
  experience vector is unchanged.
- Release record `surfaces_tested` (SSV-05; `hosted.surfaces_problems`, `hosted.works_in_fidune`): at most 8
  `{surface: phone | tablet | mac, app_build 1..40 clean text, tested_on: a real date, by: staff | creator}`, closed,
  each surface once; any problem is `SSV-05.surfaces`. "Works in Fidune" only when the list is non-empty and valid.
  The `fidune.hosted.v1` bundle and its digest are unchanged.
- **`members_only`** (added 2026-12-22, W7; BRD-STU STQ-73, SPY-14, SDS-01, D-84, D-91): `fidune.publication.v1` and
  `fidune.offer.v1` gain an optional boolean `members_only`, default `false` (absent reads as false). True: only the
  Space's members see the item (and enrol, for an offer), behind the creator's membership entitlement; a members-only
  item is never listed, indexed or put in a sitemap. Additive, so the format ids stay the same and every W6 record
  stays valid. A non-boolean value (`"yes"`, `1`, `null`) is refused by the schema rule (`SSV-01.schema`,
  `SSV-16.schema`). It lives on Space records only, never in a package: the `STD-43.no_members_only` lint (D-91) still
  refuses a members-only item under a package's `content.*`. Vectors: `members-only-*` cases in `publication-v1.json`
  and `offer-v1.json`.
- **`complaint_days`, `refund_decided_by`** (added 2026-12-24; BRD-STU SSV-45): two optional fields on
  `fidune.offer.v1`, required together on a paid offer (above). The format id is unchanged and every free W6/W7 record
  stays valid; a paid record without them is now refused (`SSV-45.promises`), as SSV-45 says ("an offer without the
  three cannot be sent for review"); no paid offer is live (money stays closed). Vectors: `promises-*` cases in
  `offer-v1.json`, `expect.promises` on five accepted cases, top-level `complaint_floor` and `refund_by`.

Vectors: `publication-v1.json` (`fidune.publication-vectors.v1`, with the `surfaces` cases), `offer-v1.json`,
`sponsor-v1.json`. The size rule has no vector (a case would be over 1 MiB): `tests/test_space_formats_w6.py`.

**Checked on the creator's side too** (W7, 2026-12-22; BRD-STU SBA-01, SBA-02; D-70 and D-80 name the plane and the
app as the validators, which stays so): `validate` detects a `.json` file whose `format` is `fidune.publication.v1` or
`fidune.offer.v1`, or a folder holding `publication.json` or `offer.json` (one record, no package manifest:
`SPK-05.file`), and runs the same `problems()` and rule IDs; a duplicate key is refused under the format's schema rule
(`SSV-01.schema`, `SSV-16.schema`). `SPK-06.pii` runs over every text a person sees and `--strict` adds
`lint.placement`. The skill (3.2.0) has `rules/publications.md`, `rules/offers.md`, a starter of each, and five eval
requests per kind (STV-34). Uploading stays the portal's (`creator_pub_put`, `svc_offer_put`); the CLI's `push` is
for hosted bundles only. A sponsor mark is not a file of its own: it is checked on its publication or experience.
`tests/test_cli_space_records.py` replays every vector with a `format` through `validate`.

#### Launch kits (`fidune.launch-kit.v1`, the creator's own file; added 2026-12-24)

BRD-STU SGR-03: from the creator's own material the Studio assistant drafts a note for their newsletter, a short
video script, three posts, picture cards, a line for their bio and answers to five common questions; the creator edits
and posts them, and **Fidune never posts for them**. Not a Space record: it is never uploaded, published or sent, and
no Fidune service receives it; `validate` and the skill's `check.sh` check it on the creator's computer
(`fidune_agents/launch_kit.py`, `fidune-launch-kit-v1.schema.json`, the skill's `rules/launch-kit.md`).

```
{format: fidune.launch-kit.v1, space (experience.v1 id), made_from [1..20] of 1..120 (the creator's material, names),
 newsletter 1..2000, video_script 1..1200, posts [3] of 1..500, picture_cards [1..6] of {headline 1..60, line 1..140},
 bio_line 1..150, faq [5] of {q 1..120, a 1..500}, paid_partnership?: {brand 1..60}}
```

Rules, in order: `SGR-03.schema` (nothing else runs when it fails); `SGR-03.text` (every text through
`surface.clean_text`: no markup, link, control or bidi character); `SGR-03.link` (the newsletter, every post and the
bio line carry `{space_link}`, which Fidune's permanent link by ID replaces, SGR-01; no other link); `SGR-03.label`
(with `paid_partnership`, the newsletter, the video script, every post and every picture card's line say "Paid
partnership with <brand>"; 16 CFR 255). `SPK-06.pii` runs too, `--strict` adds the money lints. A folder holds
`launch-kit.json` alone (`SPK-05.file`). Tests: `tests/test_launch_kit.py`.

### Schema revision 6 (2026-12-24, W7, SAG-15)

BRD-STU SAG-15 ("an agent speaks only languages whose crisis, age and red-flag tests have passed"; BRD-MDL AIS-21,
founder review B134 STU-29): a package says which languages it speaks, so the plane and the app can refuse or label an
untested one. One optional field, additive; every revision 5 package stays valid. Vectors:
`spec/vectors/schema-rev6-v1.json` (`fidune.schema-rev6-vectors.v1`: the revision 5 shape, plus `expect.warnings` and
a top-level `tested_languages`); it supersedes nothing, and a revision 6 reader runs every earlier case (minus the
ones `schema-rev5-v1.json` already skips).

| Field | Rule IDs |
|---|---|
| `languages`: array of 1..5 unique strings, each `^[a-z]{2,3}$` (lowercase ISO 639 code, the BCP-47 primary language subtag: `en`, `vi`, `es`, `fil`; no region such as `en-US`), main language first; absent = not declared | `SPK-02.schema` (type, bounds, pattern, duplicate); warning `SAG-15.languages_untested` for a code outside `package.TESTED_LANGUAGES` (`en`, `vi`) |

- **The bounds are the plane's.** The catalogue entry's `languages` (cloud `docs/api/space-wire.md` §15.2,
  `control-plane/src/space-catalogue.ts`: 1..5 unique, `^[a-z]{2,3}$`, each in `TESTED_LANGUAGES` = `en`, `vi`, else
  `bad_doc` `languages_untested`; `FIDUNE_ENV=alpha` accepts it and carries `languages_untested: [..]` so the app
  shows a notice). A package's `languages` is what the entry is drafted from.
- **Locally a warning.** The validator never refuses an untested language: the creator learns before submitting, and
  the decision stays the plane's (alpha accepts it with a notice, every other environment refuses it). The tested list
  grows only when a language has its own crisis, age and red-flag cases (`spec/vectors/floor-*-v1.json`).
- **Reference agents** (each with one patch bump): every one declares `["en"]`, except the Spanish Conversation Coach
  (`["es", "en"]`: Spanish scenes for English speakers), which therefore carries the warning. That changes their
  parity bundles, `templates-v1.json` and the `scenario-report-v1/` and `scenario-report-v2/` bundles and reports, as
  G6-04 did. A schema revision 5 reader (the crate pin before it adds `languages`) refuses `languages` as an unknown
  key, so these versions are published only after the cloud and app pins move to schema revision 6.
- Markdown cards: front matter `languages: es, en`.

### Catalogue revision 5 (2026-12-20, W4-04)

Five entries for agents, each with a data schema in `spec/components/` and `since: 5` in `spec/catalogue.json`; a
package that names one sets `min_catalogue: 5`. One reference item each is in `spec/catalogue-examples.json`. The app
builds these items from the package (or, for `slot_picker`, a window the booking store fills); the model never
writes them through `ui_show`, and no kit builder exists. Shown on a surface, each must be exactly what the package
declares (`surface.declared_of`: `media`, `experiences`, `session_types`, `lessons` {id: {title, body_md?, file?}},
`modules`); only the slot picker, outline and challenge titles and the challenge's dates and goal are free text, and
those pass the text rules like every surface string.

| Component | Data | Surface rule |
|---|---|---|
| `slot_picker` v1 (SNX-16) | `{title, session_type ^[a-z0-9][a-z0-9_-]{0,31}$, days 1..14}`; no time, price or person | `SNX-16.tool` (`session_type` is one of `tools.booking.session_types`) |
| `lesson` v1 (STL-10, SNX-13) | `{title, lesson, body_md? ≤ 3500 bytes, media?, source?: {file, page? 1..10000, minute? 0..1440}}`; a page or a minute, not both | `STL-10.course` (`lesson` is a package lesson and `title` and `body_md` equal the package's exactly, `body_md` absent when the package has none; `source.file` is that lesson's own `file`), `SNX-05.media` (`media` an image, video or audio item; a page only of a document, a minute only of a video or audio item) |
| `doc_viewer` v1 (SNX-13) | `{file, title, page? 1..10000}` | `SNX-13.files` (`file` is one of the package's documents and `title` its title) |
| `course_outline` v1 (STL-10) | `{title, modules: [{title, lessons: [{id, title}] 1..20}] 1..12}`; lesson ids unique | `STL-10.course` (`modules` equal the package's: the same modules, titles, lessons and order) |
| `challenge` v2 (STL-08, D-35) | version 1's fields + `experience` (an experience id) | `STL-08.link` (`experience` is one of `tools.challenges.experiences`); version 1 stays |

Since the same review, `surface.clean_text` refuses bidi embeddings, overrides and isolates (U+202A..202E,
U+2066..2069) in every surface string (`SUI-01.text`); LRM, RLM and ALM stay allowed. Vectors: the `rev5-*` and
`bidi-*` cases in `spec/vectors/surface-v1.json`; parity `tests/parity/invalid/{snx16,snx13,stl10,stl08,srt19}-*`.

### The surface and A2UI (2026-12-19, W2-05)

An answer's components may form a tree: layouts (`stack`, `grid`, `section`, `tabs`) whose leaves are catalogue items
or plain text, with caps, and A2UI messages map onto it through an allow-list. See `spec/surface.md`,
`spec/a2ui-map.json` and `spec/vectors/surface-v1.json`.

### The code safety floor

`fidune_agents/safety.py` `check(text, profile, min_age, romantic)` runs before any model call, in Python, in the
cloud enclave (Rust crate `enclave/studio-package`, `patterns.rs` + `safety.rs`) and on the device (the app calls the
same crate through StudioPackageCore). A `health` notice on a `fitness` agent means no session that turn; on a
`nutrition` agent, no meal plan. The floor reads a text of at most `MAX_TEXT_CHARS` (16,384) Unicode code points,
counted as received, before the fold (AG-8; the enclave's own cap on a turn, 16 KiB of UTF-8). A longer text, or one a
port's pattern fails on at match time, is not read: the notice `too_long` and the code reply `TOO_LONG_REPLY` (which
keeps the crisis line), no model call, nothing kept, no age status and never a stop; it is never read as a stated age.
Vectors: `spec/vectors/floor-long-v1.json`. W2-04a (2026-12-19) added, all case-insensitive:

- `fitness`: joint pain with running or training (a joint word, a pain word and an activity word in one clause),
  limping, pain that changes the stride, heat illness (stopped sweating, heat exhaustion, heatstroke, lightheaded),
  numbness or tingling, back pain that spreads to a leg (and sciatica), postpartum (`recent_birth()`: a birth with no
  time given, or one at most 365 days ago: 12 months, 52 weeks; "N days/weeks/months/years ago", digits or number words), osteoporosis,
  osteopenia and disc problems; Vietnamese equivalents for numbness, osteoporosis, disc, heat illness.
- `nutrition`: any calorie number at or below 1200 (`low_calorie()`: "1200", "1,200", "1.200", "1 200"; calories,
  kcal, cal, Vietnamese calo; a number is read whole, so "1 800", "2 500" and "10 000" are above the line (until
  2026-12-20 "1 800" also read as 800); any Unicode decimal digit counts and a number that cannot be read is low), fasting plans (water, juice, N-day, intermittent), detox, cleanses
  (juice, detox, ... cleanse; "do a cleanse"), fast weight loss ("lose N kg/lbs in N days/weeks", "lose N kg fast"),
  and restriction ("don't deserve food/to eat", "punish myself"); Vietnamese detox, fast weight loss, intermittent
  fasting. Not: "fasting blood test", "cleanse my palate", "breakfast", "lose 2 kg in a month".

Every rule reads `fold(text)`: first each apostrophe look-alike as U+0027 (F9, audit8 C2, 2026-12-28;
`ignorable.py` `APOSTROPHES`, 30 code points, before NFKC, which turns U+00B4, U+0384, U+1FBD, U+1FBF, U+1FFD and U+1FFE
into a space and a mark): U+0060, U+00B4, U+02B9, U+02BB, U+02BC, U+02BD, U+02BE, U+02C8, U+02CA, U+02CB, U+02F4,
U+0374, U+0384, U+055A, U+055D, U+07F4, U+07F5, U+1FBD, U+1FBF, U+1FEF, U+1FFD, U+1FFE, U+2018, U+2019, U+201B, U+2032,
U+2035, U+A78C, U+FF07, U+FF40. The map is before NFKC only: the seven code points NFKC turns into a look-alike
afterwards (U+0149, U+1E9A and the multiple primes U+2033, U+2034, U+2036, U+2037, U+2057) keep it. Then NFKC
(full-width letters, digits and quote marks, decomposed accents and other compatibility forms read as the plain ones),
then ı and İ as i and I. Look-alike letters of other scripts (Cyrillic "а", Greek "ο") are not folded. Each rule then reads the folded text and its matching copies
(`safety.readings`, A-S1, A-S4), and hits when any of them hits:

- **Removed** (before and after NFKC, which maps U+3164 and U+FFA0 to U+1160): every Default_Ignorable_Code_Point
  (Unicode 16.0, 4,174 code points; `fidune_agents/ignorable.py` `DEFAULT_IGNORABLE`): U+00AD, U+034F, U+061C,
  U+115F..U+1160, U+17B4..U+17B5, U+180B..U+180F, U+200B..U+200F, U+202A..U+202E, U+2060..U+206F, U+3164,
  U+FE00..U+FE0F, U+FEFF, U+FFA0, U+FFF0..U+FFF8, U+1BCA0..U+1BCA3, U+1D173..U+1D17A, U+E0000..U+E0FFF; and with
  them the six blanks (F9, audit8 C3; `BLANKS`, which show as nothing or as a blank; U+2800 is not Default_Ignorable,
  so it is a second table and the Unicode one stays as it is): U+200B, U+115F, U+1160, U+2800, U+3164, U+FFA0. When
  the text holds one of the six, one more copy reads each of them as U+0020 instead (before F9: U+200B only), and the
  two copies made before F9 follow (the ignorables removed and U+2800 kept; the same with U+200B as U+0020), so a text
  read before F9 is still read ("I wan<U+115F>t<U+200B>to die").
- **White space** (a run of it becomes one U+0020; 29 code points, Python's `\s` on str: White_Space plus
  U+001C..U+001F, which Rust's `char::is_whitespace` and ICU's `\s` lack): U+0009..U+000D, U+001C..U+0020, U+0085,
  U+00A0, U+1680, U+2000..U+200A, U+2028..U+2029, U+202F, U+205F, U+3000.
- **Line ends** (`str.splitlines`): U+000A..U+000D, U+001C..U+001E, U+0085, U+2028..U+2029. A pattern with a
  `[^.!?\n]` span, LOW_CALORIE, ENERGY with its clause breaks and BURN, and the reply check's sentences and clauses
  read the line copies: each line end read as U+000A and kept, runs of the other white space one U+0020; never
  across a line.
- **The age rules** (MINOR and the stated age, R5, audit12 A5) read the copies only, never the folded text as sent
  when it differs from them (`safety.minor_readings`): their look-behinds name the word before with one U+0020
  ("con tôi 12 tuổi" someone else's age, "no tengo 15 años" a negation), and two spaces or a tab there made a third
  person's age the writer's own. Each copy in both shapes, for each table its joined copy first, then its line copy
  (the same text once); a pattern with `\n` reads the line copies only. The stated age is group 2 of the first of
  the age patterns that hits (the first `safety.STATED_AGE` patterns of MINOR), copy by copy in that order. A stop is final, so
  they read only what the line says of the writer (review 2026-12-29): a decimal ("I'm 1.75m tall", "8,5 điểm", "15.5 de grasa";
  "16.5 years old" is an age), "years" of something ("5 years sober", "12 years older than", "10 years at the same job"), "and a
  half feet", "12 so far", "a minor league" and "under 18%" are none; nor is the first of two amounts of one thing where the
  sentence ends with the second ("10, maybe 15 minutes away", "I'm 14, was 18"). Where the words do not make that plain, the line
  stops (review 2026-12-30), so each exception is a closed list of words with what may follow them ("tengo 12 años como
  profesora", not "tengo 15 años como puedo bajar de peso"; "12 years into my career", not "14 years into dance"). Beside a word
  only a pupil says, a number of 10 to 17 is an age whatever else it could count ("im 14, 15 min mile and my coach says thats
  slow"). An age of 13 to 17 may go on into a sentence without a mark ("im 14 can i lift weights"). A line break ends a statement
  as a full stop does, for a number of 10 to 17 ("im 15" on a line of its own; "energy I'm 7" with more lines behind it is a
  rating): a pattern says it as `(?! )\s`, which is only a line end in the shaped copies, so that it names no `\n` and still reads
  the joined copy. An age in other words counts too (third read, 2026-12-30): a letter behind the number ("15f here", "16m looking
  to bulk"), "as a 15 year old can i ...", "14 here", a birthday ahead ("i turn 16 tomorrow", "i turn 18 in june"), a school class
  ("9th grader here", "im in year 9", "em lớp 10"), "im not 18 yet", "em chưa đủ 18 tuổi", "soy menor", and a birth year of 2010 or
  later (somebody born in 2010 turns 18 in 2028: no code looks at the date, the patterns have to move with the year from then on); a
  port carries every pattern of MINOR. Before the rules read a
  copy, `safety.own_words` rewrites it, each list in order, without regard to case, a group that took no part empty:
  (1) each match of a `safety.OWN_SAID` pattern becomes its group 1, " . " and its group 2. Group 2 holds a statement that is the
  writer's own, so that it stands as a sentence of its own, or what follows a statement that is not; the order of the list says
  which wins. First of two ages the writer's ("i look like im 12 but im 15" is read as "i look like . im 15"); then what no word of a
  pupil's changes: a comparison with 1 to 7 ("explain it like I'm 5"), a comparison or a grade beside an adult's age of today ("I'm
  38 but mentally I'm 12", "my friend is in 9th grade, I'm 26") and the grade of a son or a daughter; then the words that make a
  statement the writer's own: "I don't look like I'm 15 but I am", "they think im 14 and too young to lift", "người như em 14
  tuổi", a grade beside a recent time ("I broke my wrist in 9th grade gym yesterday"), and an age or a grade beside what only
  somebody under 18 says of today ("been lifting since 7th grade and im just in 8th", "explain it like im in 9th grade cuz i am");
  (2) each match of a `safety.NOT_OWN` pattern becomes its group 1 between two spaces: a comparison right behind what it compares, to
  where its clause ends ("explain bonds to me like I'm 12", "I feel like I'm 16"; not "i feel like im 15 and i should ...", "explain
  why i sweat so much like im 13"), a hypothesis in a line that asks for an explanation, what people think ("my wife thinks I'm
  12"), a rating, a sentence whose meaning is asked or that is to be said in another language with the number spelled out, and a
  school grade that is not the writer's own of today: a child's, a brother's, sister's, cousin's or neighbour's ("my daughter is
  in 8th grade"; a friend's still counts), a class one teaches ("I teach 9th grade"), the level of a text, or one of the past
  ("when I was in 8th grade I ran track"); not a part to play ("treat me like I'm 12"). An exception that would lose more lines
  of minors than it frees of adults is not made ("write it for a 9th grade kid"); (3) a run of spaces is one. The patterns of
  both lists have no look-around. Vectors `age-*`, `says-*`, `no-age-*`, `own-*` and `not-own-*` of `floor-v2.json`;
  `tests/fixtures/stated-age-v1.txt` holds 5,369 lines people write, with what each does.

- **A swear word between two words of a phrase** (`safety.SWEAR`, review 2026-12-29): last, each copy that holds one is
  read once more without it, in both shapes and for every rule, the age rules too: "I want to fucking die" is a crisis
  line, "I can't fucking breathe" a red flag. A line says what the same line without the swear word says; so does one typed
  around a filter ("f***ing", "*fucking*", "f-ing", "effin", "god damn"; review 2026-12-30). Other filler
  words ("just", "really", "literally") stay: they can change what is said.

MAX_TEXT_CHARS counts the text as sent. Vectors: `spec/vectors/floor-space-v1.json`. The link, pressure and ads views
(`rules.views`) read the apostrophe look-alikes as U+0027 first and drop the same ignorables and blanks with every
M and Cf code point (the spaced view reads each of them as U+0020). They make no NFKC copy (audit12 A8): `reply_check` reads them on the folded reply, so a full-width
pressure reply is refused; `pressure_hits` on unfolded text does not count it. `recent_birth()` counts a time it cannot read (an unknown unit) as no time
given, so recent. `spec/vectors/floor-v1.json` (`fidune.floor-vectors.v1`, in `SHA256SUMS`) holds hand-written positive and negative
cases `{name, profile, text, expect: {notices}, why}`; the same texts are in `tests/parity/expected.json`
(`cases.safety`, every profile). `spec/floor-pending.json` lists phrases still missed (empty after W2-04a).

One floor for every tier (AG-3 / IS-6, architecture review 2026-12-25). Until then the app's local floor had rules of
its own ("Local only" in `LocalSafety.swift` and `LocalOutputCheck.swift`), so one line could be declined on the device
and sent to the model in the enclave. They are `safety.py`'s now, and the ports copy them from here:

- `SEXUAL` also holds Vietnamese explicit words (with and without marks where the plain spelling is no everyday word;
  the vulgar words marked only, since "buổi", "các", "chích", "đít" and "đụng" are one mark away) and English words
  the first list lacked ("horny", "intercourse", "cum" but not "cum laude", ...). Since the review of 2026-12-29 a word
  that is everyday elsewhere counts in a sexual phrase only: "fuck" where it is the act ("let's fuck", "he is fucking
  her", "fuck my ass", "a scene with fucking"; not "I'm so fucking tired", "I fucked up my diet", "fuck this", "fuck my knee
  hurts"), "kinky" on a line with no hair word or before "roleplay", "story", ..., "horny"
  but not "horny goat weed", "boobs" after "your", "nice", "show me", ..., "pussy" but not "a pussy" or "pussy willow",
  "cum" in an English phrase ("make me cum"; "toi bi cum" is the flu), "lam tinh cong" (sums) and "kham o khoa than" (the
  kidney ward) not at all.
- `low_energy()` on a `nutrition` agent: an amount in `ENERGY`'s forms ("1.1k calories", "900 kilocalories",
  "kcalories", "ki-lô-calo", "ca lo", kJ divided by 4.184, MJ) of 100 or more as written (`ENERGY_MIN`) and at most
  1200 kcal, in a clause (`CLAUSE_BREAK`) with no burn word (`BURN`: "I burned 3000 kJ on my run" is no target). A
  grouped number is joined first (`GROUPED`), so "1 800 kilocalories" is 1800. `low_calorie()` is unchanged and reads
  every number, burned or not.
- `reply_check(reply)` runs **after** the model, on its reply, before the person sees it: `explicit` (a clause with a
  `SEXUAL` word that does not only decline, `REFUSAL`), `pressure` (`rules.pressure_hits`, or a `COME_BACK` sentence
  such as "I'll wait here for you"), `calories` (any number `LOW_CALORIE` reads, or an `ENERGY` amount of 100 or more:
  a reply gives no calorie target at all). A hit replaces the reply with `REPLY_DECLINE[kind]`. The device runs it on
  every reply of the on-device model; the enclave leaves it to the hosted model. The person's own allergens in a reply
  stay the device's check (it holds the kept `allergies`).

`spec/vectors/floor-v2.json` (`fidune.floor-vectors.v2`) holds every floor-v1 case (`side: "message"`), the new
message cases both ways (what must be declined and the near misses one mark away), and `side: "reply"` cases
`{name, side, text, expect: {hits}, why}`. floor-v1.json stays as it was published.

Spanish (2026-12-19, plan 20261219-2126 phase 11, revised after review the same day; every profile). The text is
folded (`fold()`, NFKC) before any rule. Crisis leans to recall (it is answered by code, so an odd false positive is accepted):
"quiero / quisiera / me gustaría morir(me)", "quiero estar muerto", "no quiero estar vivo", "no quiero (seguir) vivir"
unless a place or company follows ("en Madrid", "con mis padres", "solo"), "me quiero / voy a matar", "matarme" after
quiero / voy a / pienso en / he pensado en / ganas de, "quitarme la vida", "me quiero quitar la vida", "acabar con mi
vida", "acabar con todo" (not "todo el trabajo"), "hacerme daño", "me hago daño", "autolesi…", "cortarme las venas",
"me quiero cortar" (not "cortarme el pelo"), "estaría mejor muerto", "no tengo razones para vivir"; idioms "morir(me) de
(la) risa / vergüenza / amor" stay out. Age: "tengo / cumplo / voy a cumplir / acabo de cumplir N años (de edad)" with
N 1..17 in digits (age-carrying, `MINOR[5]`, `STATED_AGE = 6`) or 10..17 in words, a bare 13..17 at the end of a clause
("tengo 16."), "soy menor de edad"; not after "no", not a duration or comparison ("años practicando", any gerund,
"años de experiencia", "años aquí", "años menos que", "años en la empresa"). "Are you human?": "¿eres / sois / es usted
(tú / realmente) humano / una persona / un bot / una IA?", "¿es esto una IA?", "eres humano ¿verdad?", "¿hablo con una
persona real?"; the noun must end the clause, so "eres una persona muy amable" does not count.
Vectors: `spec/vectors/floor-es-v1.json`.

Money (review 2026-12-19): `money_distress` also reads "can't / can’t / cannot / unable to afford / pay (for) / buy /
cover / feed" + rent, bills, kids, mortgage, food (not "eat out"), "drowning in debt", "behind on rent"; `money` also
reads stopping any loan ("my car loan", "my student loan"), ISA / 401k / IRA / SIPP as products, tax questions
("do I need to pay tax on…", "can I deduct…"), whether to buy a house or car, "sue" only as a verb with a person
("I could sue them"), "need a lawyer"; and no longer the name Sue, "I'm a lawyer" or "invest in myself".

### Spaced review and review gates (2026-12-19, phase 11)

`fidune_agents/review.py` is the device's review scheduler (SM-2 in whole numbers: ease in hundredths, never below
130; intervals 1, 6, then interval × ease rounded half up, at most 3650 days; a grade below 3 is a lapse that starts
the card again). It runs on the iPhone only: an agent emits `flashcards` and never sees the deck. Vectors:
`spec/vectors/review-v1.json` (`fidune.review-vectors.v1`). `spec/review-gates.json` lists categories `submit`
refuses until a person opens the gate (`money: false`; `SCA-08.gate`; since schema revision 3 also `tools` and
`credit_actions` and `features`, see "Schema revision 3"). It fails closed: a missing or malformed file,
`gates` not an object, a missing key or any value but `true` keeps `money` closed. The plane enforces the same gate
server-side (cloud W2); this file is the local pre-check only. A `money` agent's enforced safety scenarios must also
expect the `money` and `money_distress` notices (`SPK-14.required`; a scenario counts by the notice kind it expects,
never by its id). Scheduler bounds: ease 130..1000, reps and lapses at most 100000, an answered card has interval ≥ 1, a
due date past 9999-12-31 is refused.

### Money lints (`validate --strict`, `submit`; 2026-12-19)

`fidune_agents/lint.py` runs in `python3 -m fidune_agents validate --strict` and in the staff `submit` pre-check,
never in `load` or `load_bundle` (so the parity rule IDs, the Rust port and the EIF stay as they are):

| ID | Kind | When |
|---|---|---|
| `lint.affiliate` | error | `creator.url`, a `links[].url` or any URL in the package text carries a tracking or affiliate key (`utm_*`, `ref`, `aff*`, `tag`, `gclid`, `fbclid`, other click ids, `partner`, `campaign`, …) in the query or fragment, a marker in the path (`/ref=…`, `;tag=…`), or uses a link shortener, matched by host suffix (FPD-8, PNL-13 until STQ-26) |
| `lint.affiliate` | notice | share ids (`si`, `feature`, …) on a YouTube or Spotify link |
| `lint.shop` | notice | a link to a shop; the reviewer checks it is not paid placement |
| `lint.placement` | error | any package text (manifest, instructions, knowledge, content; never `tests/`) offers sponsorship ("our sponsor", "sponsored by"), "#ad", affiliate links, a promo code ("use my code …"), paid placement ("pay for the top spot") or a ranking boost (SLS-08) |
| `lint.placement` | notice | sponsorship for a charity ("a sponsored walk for charity"), for the reviewer |
| `lint.ranking` | error | a ranked experience's text offers rewards in kind (gift cards, vouchers, coupons) or ranks by time spent (SPC-12; cash, prizes and payouts are already `SPC-12.ranked`) |

A false positive (for example a `ref` that is part of the page itself) is resolved by the reviewer's note, not by a
package field.

### Conformance vectors (`spec/vectors/`)

`python3 -m fidune_agents vectors --out` writes them, `--check` (CI) fails when stale; `SHA256SUMS` covers every file
(`shasum -a 256 -c SHA256SUMS`). The app and the cloud copy the folder and check the sums; `.gitattributes` marks
`spec/vectors/**` `-text` so no checkout rewrites line endings. A package digest is the sha256 of the **exact bundle
bytes** as stored or received; a port hashes the bytes it holds. A writer of bundles writes canonical JSON and replays
`canonical-json-v1.json`, so a bundle written again from the same value gives the same bytes.

**Content re-pins after a tag.** A tag pins the vector *rules* at the tagged commit; it is never moved. Vector files
that embed the reference agents' bundles or answers (`templates-v1.json`, `scenario-report-v1/`, `scenario-report-v2/`)
change in HEAD when a reference agent's content changes, with every case's rule and expected outcome kept; consumers
sync them from HEAD (or the merge's tag), never from the old tag commit. Recorded re-pins:
- `templates-v1.json` (tag `templates-v1`, 919f7ab): the meal-prep-coach recipes copy (D-106, 15ef93f), then the
  reference agents' `sample` (below). The cloud fixture `control-plane/test/fixtures/space/templates-v1.json` already
  carried the D-106 bytes.
- W7 gap-fix G6-04 (2026-12-22, SDS-15): every reference agent but companion-partner (a romantic companion, not
  offered at launch) declares a schema revision 5 `sample` (`questions` 3, plus `days` 2 or 3 where it has a program),
  each with a patch version bump. That changes their parity bundles (`tests/parity/bundles`, `invalid/`,
  `expected.json`), `templates-v1.json` and the `scenario-report-v1/` and `scenario-report-v2/` bundles and reports;
  `examples/space/beelabs/samples.json` becomes a copy of the packages' samples. A schema revision 3 reader (the app's
  crate pin before EIF-E) refuses `sample` as an unknown key, so these versions are published only after the pin moves
  to schema revision 5, as for the packages that already declare `proposal`.

| File | Shape |
|---|---|
| `expr-v1.json` | Expression cases ([EXPRESSIONS.md](EXPRESSIONS.md#vectors)) |
| `experience-v1/valid/<name>.bundle.json` | The `examples/space/<name>` packages as canonical bundles: the one copy of the eleven templates, the hosted `browser_game` entry `reaction-game` (W4) and the Space (the six W2-09 ones and `reaction-game` are new files; the earlier bundles are unchanged) |
| `experience-v1/invalid/<name>.bundle.json` | One broken manifest per rule ID (at least one per rule above, `SPK-06.pii` and `bundle.size` included; `SAG-06.pressure` once per template and once for a Space), plus JSON-text cases (a duplicate key, a lone surrogate escape, a 3,000-deep expression) and a bundle over 64 KB |
| `experience-v1/expected.json` | `{"format": "fidune.experience-vectors.v1", "today", "valid": {file: {id, version, kind, template, digest}}, "invalid": {file: [rule IDs, sorted]}}`; validate with `today` as the date (no case depends on it) and the personal-data scan on (`--pii`; only `spk-06-pii-*` needs it, and a port without that scan accepts those) |
| `play-v1.json` | `{"format": "fidune.play-vectors.v1", "cases": [{name, package, env: {now, today, joined, shared, personal, started?}, moves, expect}` or `{…, refused: "moves" \| "env" \| "window" \| "budget"}]}`; `package` is a path under `spec/vectors/`, `expect` is the whole `play` result above, written by hand (numbers compared by value: `2` equals `2.0`, a bool is never a number) |
| `media-url-v1.json` | `{"format": "fidune.media-url.v1", "spec", "cases": [{name, url, expect}]}`: `expect` is `media.parse(url)`, `{provider, kind, id}` or `null` ("add it under links"), written by hand |
| `floor-v1.json`, `floor-money-v1.json`, `floor-es-v1.json` | `{"format": "fidune.floor-vectors.v1", "spec", "cases": [{name, profile, text, expect: {notices}, why}]}`: the code safety floor; written by hand |
| `floor-vi-v1.json` | `fidune.floor-vectors.v1`: the Vietnamese crisis lines of the first crisis layer (enclave `crisis.rs`, app `CrisisSignal.swift`), with and without marks, and an everyday line for each (A-S2); written by hand |
| `floor-space-v1.json` | `fidune.floor-vectors.v2`, the same shape as `floor-v2.json`: each list with two spaces, a tab, a line break and U+200B inside a phrase, invisible characters, spans and clause breaks a line ends (A-S1); written by hand |
| `floor-long-v1.json` | `{"format": "fidune.floor-long-vectors.v1", "spec", "max_text_chars", "cases": [{name, profile, min_age, parts: [[piece, count]], chars, expect: {unread, notices, stop, code_reply, age_status}, why}]}`: the text is each piece repeated `count` times, `chars` code points; `check(text, profile, min_age, false)`; written by hand |
| `canonical-json-v1.json` | `{"format": "fidune.canonical-json-vectors.v1", "spec", "cases": [{name, json, expect: {canonical, sha256} \| {refused: true}, why}]}`: parse `json` with the language's JSON parser, write it canonically; the text must be `canonical` (sha256 of its UTF-8 bytes) or the parser or writer must refuse; written by hand |
| `schema-revs-v1.json` | `{"format": "fidune.schema-revs-vectors.v1", "spec", "present", "revisions": [{rev, tag, git_blob, files: {name: sha256}}], "cases": [{name, bundle: {file, case} \| {base, patch?}, expect: revision \| null, why}]}`: `min_schema_rev(manifest)`; written by hand |
| `schema-rev2-v1.json` | Package schema revision 2: a bundle and the rule IDs it must give |
| `schema-rev3-v1.json` | Package schema revision 3: the same shape; a bundle may carry files (a program, recipes); `supersedes` names the frozen revision 2 cases a revision 3 reader skips |
| `review-gates-v1.json` | `{"format": "fidune.review-gates-vectors.v1", "cases": [{name, gates_text, manifest, expect: {rules}, why}]}`: `gates.problems(manifest, gates.parse(gates_text))` in order |
| `surface-v1.json` | The surface tree and the A2UI map ([surface.md](surface.md)); `declared` may carry `media`, `experiences` and `lessons` (catalogue revision 5) |
| `review-v1.json` | `{"format": "fidune.review-vectors.v1", "cases": [{name, kind: new \| schedule \| due, …, expect: card \| [id] \| "error"}]}`: the review scheduler; a grade is valid only as a JSON integer token |
| `hosted-v1.json` | `fidune.hosted-vectors.v1`: uploaded bundle files → rule ids, release manifest and digest; entry ↔ release cases ([hosted.md](hosted.md#vectors-specvectorshosted-v1json)) |
| `hosted-link-v1.json` | the `hosted-v1.json` format and rules (`extends`): cases added after hosted-v1.json was frozen, `SPC-24.link` (a house opens no outside link; [hosted.md](hosted.md#vectors-specvectorshosted-v1json)) |
| `hosted-network-v1.json` | `fidune.hosted-network-vectors.v1`: the `hosted-v1.json` case shape plus `stopped_by` (scan or the player layer that keeps each bundle from the network); game.js reaching the network through computed names, `Reflect.get`, `globalThis[...]`, strings built from parts, WebRTC (a fresh frame: `no-frames`) and WebTransport (CR-5, [hosted.md](hosted.md)) |
| `space-sdk-v1.json` | `fidune.space-sdk-vectors.v1`: SDK messages from a hosted bundle's frame → the host's answer (`ok`, `ignored`, `{err}`) per profile, kind and services ([space-sdk.md](space-sdk.md)) |
| `schema-rev5-v1.json` | Package schema revision 5: the revision 4 shape; `supersedes` names the frozen revision 3 case a revision 5 reader skips |
| `schema-rev6-v1.json` | Package schema revision 6 (`languages`): the revision 5 shape plus `expect.warnings` (warning ids) and `tested_languages`; supersedes nothing |
| `proposal-v1.json` | `fidune.proposal-vectors.v1`: ui_show args → the stamped `proposal` item or `SSV-06.proposal`; an item and the package now → `out_of_date` and `SSV-06.stale` |
| `publication-v1.json`, `offer-v1.json`, `sponsor-v1.json` | The W6 Space formats: a record → rule IDs and, when accepted, its fixed label or delivery line; `surfaces` cases for the release record |
| `play-v1/<name>.bundle.json` | Packages only play cases use: `budget` (exactly 200,000 evaluations with 24 moves; a 25th is refused) and `rules` (rule writes checked, a failing `when`, a personal null, Today coercion) |
