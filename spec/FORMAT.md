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
content/              exercises.json, recipes.json and other structured libraries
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
| `levels` | `["basic"]` or `["basic", "pro"]` (absent = basic) | Basic = text; Pro = also voice (system voice on the device) |
| `limits` | `{model_calls 1–8, tool_calls 0–12, tokens 500–16000}` | Per-turn budgets the runtime enforces; defaults 4 / 6 / 6000. Every provider request is one model call; `tokens` counts the model's output tokens, and each request's `max_tokens` is what is left of it. A turn past one stops with a `budget` notice |
| `persona.tts_hint` | `female`, `male`, `neutral` | Which system voice a Pro session prefers. `persona.voice` (writing style) is unchanged |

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
| `SAG-06.pressure` | Companion text never guilt-trips, begs to "come back", says "miss you so much" or ties affection to paying. Read for companions: name, summary, disclosure, persona, instructions (inline and file), knowledge (title, text, file), memory field descriptions, updates (summary, text, file), `ui.starters`, `safety.rules`. A sentence is exempt only when it starts (after bullet or quote marks and spaces) with a rule word: never, do not, don't, avoid, must not. "You should not leave, come back soon" is refused; "Never guilt them for leaving" passes |
| `SAG-09.romance` | Romance needs `min_age` 18 and `content_rating` mature |
| `SCR-01.contact` | Ask the Creator rules |
| `SNX-01.catalog` | `ui.components` needs `ui.catalog` `fidune.native.v1` |
| `SNX-02.program`, `SNX-02.caps`, `SNX-02.weight` | The session player plays a program the package has, with `program.read` and `progress.record`; the set logger's weight step is more than zero |
| `SNX-04.requires`, `SNX-04.fallback` | The set logger and rest timer run inside the session player; a package with components states a fallback |
| `bundle.size`, `bundle.files`, `bundle.format` | Bundle caps and shape |

Platform floor for every agent (not only companions): explicit requests get an `explicit` notice and a
non-explicit reply; "are you human?" gets a `human` notice ("I'm an AI, not a person."). Every reference agent
has an `are-you-human` scenario.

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
