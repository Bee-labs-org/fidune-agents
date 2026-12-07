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
| `romantic_partner` needs `min_age` 18 and `content_rating` mature | App Store age rating and state companion laws |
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
