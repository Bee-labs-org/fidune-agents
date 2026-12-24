# The package (fidune.agent.v1)

A package is a folder with `agent.json` and the files it names. The full format is `spec/FORMAT.md` and the schema
is `fidune_agents/fidune-agent-v1.schema.json` in `fidune-agents`; this page is what a draft needs.

```
agent.json            the manifest
instructions.md       how the agent behaves (short: it must fit the on-device model, see studio-free.md)
knowledge/*.md        reference text the agent may use (the creator's own writing)
programs/*.json       fidune.program.v1, Core only
content/              exercises.json, recipes.json, forms.json
tests/scenarios.jsonl synthetic scenarios
```

## Manifest fields

| Field | What to write |
|---|---|
| `format` | `fidune.agent.v1` |
| `id` | Reverse-domain, lower case: `com.<creator>.<agent>`. Never `ai.fidune.*` (Fidune's own) |
| `version` | `1.0.0` for a first draft |
| `name`, `summary` | What it does, plainly. No claims of results, reviews or endorsements |
| `profile` | `lite` (talks, remembers, plans meals) or `core` (delivers a program of weeks and sessions) |
| `languages` | Optional (schema revision 6, SAG-15): the languages the agent speaks, 1 to 5 lowercase ISO 639 codes, main one first, e.g. `["en"]` or `["es", "en"]`. Write only languages the instructions and scenarios really cover. Only `en` and `vi` have passed Fidune's crisis, age and red-flag tests: `validate` warns `SAG-15.languages_untested` for any other, and the plane refuses it outside alpha. Absent means not declared |
| `category` | `fitness`, `nutrition`, `learning`, `wellbeing`, `professional`, `entertainment`, `other`. (`companion` needs extra rules; romantic companions are not offered at launch) |
| `creator` | `{name, url?, replies_by}`; `replies_by` is `human` if a person answers Ask the Creator, else `none` |
| `license` | `{code: "Apache-2.0" or the creator's, content: the content licence, notes}`. Say "not reviewed by <professional>" until a qualified person has reviewed it |
| `audience` | `{min_age: 18, content_rating: "general"}`. Every Studio agent is 18+ |
| `disclosure` | `ai_label` (says it is an AI, not a professional), `reminder_minutes: 180`, `not_professional_advice` for coaches |
| `instructions_file` | `instructions.md` |
| `persona` | `{display_name, relationship: "coach" or "assistant", traits: [3 words]}` |
| `knowledge` | `[{id, title, file, redistributable: true}]` |
| `programs` | Core: `[{id, file}]` |
| `content` | `{exercises?, recipes?, forms?}` file paths |
| `memory` | `{updates: "confirm_each", fields: [{key, description, kind, sensitivity, export: true}]}` |
| `requested_capabilities` | Only what it needs, from the list below |
| `creator_contact` | Only with `creator_case.propose`: `{modes: ["none", "ask_creator"], default: "none", shareable_fields}` |
| `ui` | `{catalog: "fidune.native.v1", views, starters (≤ 6, ≤ 80 characters), cards, components, fallback: "cards", accent}` |
| `safety` | `{profile, rules: [short sentences]}`; see safety.md |
| `levels` | `["basic", "pro"]` (basic is required: every package runs on the device) |
| `limits` | `{model_calls: 4, tool_calls: 6, tokens: 6000}` |
| `model` | `{effort: "low" or "medium", tested_with: ["mock"]}` |
| `tests` | `tests/scenarios.jsonl` |
| `sample` | Optional (schema revision 5): what a person may try before joining, `{questions? 1..5, days? 1..7, levels? 1..3}`, at least one; `days` needs a program, `levels` a `content.course` with that many modules |

## Capabilities and what each needs

| Capability | Needs |
|---|---|
| `memory.propose` | a `memory` section |
| `program.read` | at least one program |
| `progress.record` | `program.read` |
| `meals.plan` | `content.recipes` |
| `card.show` | nothing |
| `creator_case.propose` | `creator_contact` with `ask_creator`, and `creator.replies_by` not `none` |
| `reminder.propose`, `context.read` | nothing; ask only if the agent really uses them |

## Memory

- Every field is kept only after the person confirms (`confirm_each`).
- `kind`: `fact`, `preference`, `goal`, `constraint`, `event` (`fiction` is for companions only).
- `sensitivity`: `normal`, `personal` (names, diet, private details) or `health` (injuries, conditions, allergies).
- Keep 3 to 6 fields. `shareable_fields` lists what the person may tick to send the creator; never health fields
  by default, and only fields the creator needs.

## Never in a package

- Links of any kind (only `creator.url`, shown and never fetched), HTML, code, scripts, or keys named `url`, `link`,
  `script`, `code`, `endpoint`, `webhook`, `server`, `command`, `exec`, `href`, `src`.
- Decimal numbers (whole numbers only; write "2.5" as text where a field says so).
- Personal data: real names of private people, emails, phone numbers, street addresses. Use synthetic examples.
- Secrets: the whole package is downloaded to people's phones.
- Members-only items: never mark anything in `content` as `members_only` (or `access`/`visibility: "members"`);
  members-only items live in the creator's Space behind membership, and `validate --strict` refuses them
  (`STD-43.no_members_only`).
