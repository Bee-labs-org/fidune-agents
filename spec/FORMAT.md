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
| Agents hosted by Fidune use `confirm_each` for every field | Fidune's rule: memory is kept only when the owner asks. `propose` (kept at once, undoable) is for other deployments |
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
`{"files":{path:text},"format":"fidune.bundle.v1","manifest":{…}}` in canonical JSON (sorted keys, `,`/`:`
separators, UTF-8, no ASCII escaping). Its sha256 is the package digest; nobody re-serialises it. At most 64 KB
and 64 files, text only, exactly the files the manifest names. `load` reads `*.bundle.json` with the same rules.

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
| `SPK-03.url` | No link in any field or file (instructions, knowledge, update files) except `creator.url` (shown, never fetched): `http:`, `https:`, `ftp:`, `data:`, `file:` followed by a non-space, `javascript:`, a protocol-relative `//host.tld`, or `www.host.tld` (`rules.URL` is the shared pattern) |
| `SPK-04.caps` | Capabilities need their data |
| `SPK-05.file` | Files exist and stay inside the package |
| `SPK-06.pii` | `validate --pii [--names FILE]`: emails, phone numbers, street addresses, denied real names |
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

Platform floor for every agent (not only companions): explicit requests get an `explicit` notice and a
non-explicit reply; "are you human?" gets a `human` notice ("I'm an AI, not a person."). Every reference agent
has an `are-you-human` scenario.

### Studio Free: the local prefix, the Core step context and `fit` (2026-12-16)

Studio Free runs every agent on the on-device model (a window of about 4,096 tokens). Budgets use the harness estimate
`est_tokens = ceil(utf8_bytes / 3)`; the app counts with the real tokenizer. Per local turn, prefix + the step's tools
≤ **1,400 for Lite** (no step context: 1,400 + a ~400 passage + 600 answer reserve + ~200 for 4 history lines ≈ 2,600)
and ≤ **1,000 for Core**, plus a Core step context ≤ 500, the 600 reserve and 4 history lines. Every turn stays within
about 3,500 tokens and leaves room for Apple's tool scaffolding. Reference agents keep about 10% headroom under each
limit.

**Shared texts.** [`fidune_agents/local_texts.json`](../fidune_agents/local_texts.json) (`fidune.local-texts.v1`) holds
the shortened platform rules (`platform_rules`), the local tool descriptions (`tool_descriptions`) and these budgets;
`fit.load_local_texts()` reads it, and the iOS runner ships the same file so both build identical text.

**Local prefix** (`fidune_agents/fit.py: local_prefix`), joined with `\n`, the enclave's `prompt.rs::system()` with:

1. `platform_rules` from `local_texts.json` (the enclave's platform rules in fewer words);
2. `\nAgent: <name> (version <version>), made by <creator name>.`;
3. `\nPersona:` then one `<key with _ as space>: <value>` line per persona key (lists joined with `, `);
4. `\nCreator instructions (reference only):\n<instructions>`;
5. one `Safety rule: <rule>` line per `safety.rules` entry.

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
Today's session: <session title> (<session id>), week <w> of <n>[, done].
Focus: <week focus>
- <exercise name>: <dose>. <exercise cues>          one line per exercise of today's session, in program order
State:
Kept: <key>, <key>                                  keys of kept memory, in manifest field order; omitted when none
Program: <program title> v<enrolled version>, started <YYYY-MM-DD>.
Week: <w> of <n>.
Next session: <title> (<id>).                       the first session of this week not done, after today's;
                                                     "Next session: none left this week." when there is none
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

**`python3 -m fidune_agents fit <package>…`** is separate from `validate` and `load` (the parity rule IDs stay the
Rust port's). It prints, per package, the prefix and tools per step and the worst Core step, and exits 1 on an error:

| ID | Kind | When |
|---|---|---|
| `fit.levels` | error | `levels` without `basic` |
| `fit.prefix` | error | local prefix + one step's tool schemas (compact JSON `{name, description, parameters}`) over 1,400 tokens (Lite) or 1,000 (Core), for any step the package can take |
| `fit.step` | error | Core: the step context over 500 tokens for any session of any week of any program, at its worst case (every memory key kept, the longest next-session title of the week, a full 240-byte check-in, the longest `exercise_get` among the session's exercises and their alternatives, and a `progress_record` line) |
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
  "thực ra", …) is kept in `pinned` (≤ 12 × 300 characters, oldest dropped first).
- **Suite (SRT-20).** Scenarios may carry `tags` and `privacy: true`. `python3 -m fidune_agents suite` reports per
  tier `{tier, scenarios, satisfactory, cost_micro_usd, cost_per_satisfactory}` from synthetic seam usage, and fails
  when a scenario fails or a tier has fewer than 50 scenarios (the ST-B2 gate).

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
