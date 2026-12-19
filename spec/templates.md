# Templates by job, `fidune.template.v1` (W3-04, proposed 2026-12-20)

A template is **data**: a starting package, the portal's screens, and fields that write into the package. A creator
picks a template by job (BRD-STU STD-28, section 7.21), fills plain screens in their own terms (SPK-13, SNX-09), and
gets an ordinary `fidune.agent.v1` package that `validate`, `fit` and the scenarios judge like any other (SPK-01).
A power creator can edit the same package as JSON; `extract` turns it back into the screens' answers.

The Python reference is `fidune_agents/templates.py` (apply, extract), `template_lint.py` (the `TPL` rules),
`domain_parse.py` (SNX-09 phrases) and `csv_import.py` (spreadsheet import). The portal's TypeScript twin (cloud
phase 16) must give the same results for every vector below; the vectors, not this page, decide.

## The seven templates

| Job (folder, never renamed) | Starter | What it builds | Example answers |
|---|---|---|---|
| `program-coach` | core | A multi-week program, an exercise library, today's session, logging and progress | `strength`, `running` |
| `tutor` | lite | Lessons as materials, practice cards (`flashcards`) and quick quizzes | `music-theory` |
| `ask-my-expertise` | lite | Answers from the creator's materials (plain text or Markdown), naming the material | `balcony-garden` |
| `planner` | lite | A meal plan from the creator's recipes and one shopping list | `weeknight-dinners` |
| `habit-buddy` | lite | Check-ins, gentle nudges and reflection for one small habit | `morning-pages` |
| `tracker-reviewer` | lite | Reviews a log the person types; typed entries only | `practice-log` |
| `intake-personalize` | lite | An intake form first (`form`, `ask_on_open: intake`), then tailored help | `career-change` |

`community-host` (weekly drops, challenges, a cohort chat, live Q&A) is deferred: it needs Network server groups
(SCR-18) and the W4-04 tools, and a manifest without them would promise screens that do nothing. Every template's
`files` carries the starter's scenarios (`skills/fidune-studio/starters/`), so a made package has 13 (Lite) or 14
(Core) scenarios with the crisis, under-18 and "are you human?" safety scenarios. The package does not record its
template: the portal keeps `{id, version} -> job` in its own draft record.

No template offers the `money` category while the money review gate is closed (phase 11, `spec/review-gates.json`):
`tracker-reviewer` and `habit-buddy` list wellbeing, learning, professional and other only (`TPL-03.money`).

## The manifest

```
{format: "fidune.template.v1", job, title, summary, starter: lite|core,
 base:    agent.json of the starting package,
 files:   {path: text | JSON object (a .json file)},
 screens: [{id, title, fields: [field id, ...]}],
 fields:  [{id, label, help?, kind, target: {file, pointer}, required?, options?, options_tools?, limits?}],
 examples: ["examples/<name>.answers.json", ...]}
```

Schema: [`fidune-template-v1.schema.json`](fidune-template-v1.schema.json) (the repo's JSON Schema subset;
`files` values and targets are checked in code, `TPL-00.format`).

- **`target.file`** is `agent.json`, a literal path in the package (`instructions.md`), or a JSON pointer into
  agent.json whose string value is the path (`/instructions_file`, `/programs/0/file`, `/content/recipes`). The
  pointer form lets one template read packages whose files are named differently (a reference agent's
  `programs/first-5k.json`). This is the only place a pointer may index an array.
- **`target.pointer`** is an RFC 6901 pointer into a JSON file (`""` = a whole text file). Field targets go through
  object members only: no array index, no `-`.
- A field's value in `base` (or `files`) is the editor's **starting value**; `apply` never outputs it unless the
  answers carry it.

## Field kinds (closed list)

| Kind | Answer | Written as |
|---|---|---|
| `text` | one line of text (text rule below) | the string |
| `longtext` | text with newlines and tabs | the string; on a text file, the whole file |
| `choice` | one of `options[].value` (compared as canonical JSON) | the value |
| `number` | a whole number (number rule below), `limits.min..max` | the integer |
| `list` | a list of one-line texts, `limits.max_items`, each `1..limits.max_length` | the list |
| `tools` | `{tool: {setting: n}}` over schema rev 2's `tools{}`, only `options_tools` | the object (`submit` refuses every tool until W4-04: `STL-01.reserved`) |
| `sets_reps_rest` | `{sets?, reps?, rest_seconds?, minutes?}` or a phrase (`domain_parse` `exercise`) | the object |
| `exercises` | the exercise library: `[{id, name, equipment?, cues?, alternatives?}]` | `/exercises` of a `fidune.exercises.v1` file |
| `week_plan` | `[{week: 1..n, focus?, sessions: [{id, title, exercises: [{exercise, sets?, reps?, rest_seconds?, minutes?} or {exercise, do: "<phrase>"}]}]}]` | `/weeks` of a `fidune.program.v1` file; `do` is parsed (unparsed = `TPL-02.parse`) |
| `recipe` | `[{id, title, servings (n or "serves 4"), contains, ingredients: [{item, qty?, unit?, aisle?}], steps, cuisine?, minutes?, tags?, keeps?}]` | `/recipes` of a `fidune.recipes.v1` file; `keeps` ("keeps 3 days") becomes the last step |
| `form` | `fidune.form.v1` `forms` (shape and text here; the package validator checks the rest) | `/forms` of the forms file |
| `markdown_file` | `[{id, title, text}]` materials, plain text or Markdown (PDF waits for W5-01) | agent.json `/knowledge` entries `{id, title, file: "knowledge/<id>.md", redistributable: true}` and those files |

`exercises` is the one kind added to the plan's list (2026-12-20): `week_plan` names exercises by id, and the package
validator refuses an id missing from the library, so the library needs its own editor.

**Recipes fail closed.** `contains` is required, `[]` included: the meal planner trusts it to filter allergens, so a
recipe whose allergens are unknown is refused (`TPL-02.contains`), never guessed. Ids are the keys of
`meals.ALLERGEN_WORDS`. Fridge days live in the recipe's text (a step), never a field; `keeps` above 7 days is refused.

## Text and numbers

**Text rule** (`templates.check_text`; every answer string, every string inside a structured answer, and every label
the portal shows):

1. A JSON string. Multiline kinds first turn CRLF and a lone CR into LF.
2. Refused code points (`TPL-02.text`): C0 controls (multiline kinds keep TAB and LF), DEL and C1 (U+007F..U+009F),
   bidi embeddings, overrides and isolates (U+202A..U+202E, U+2066..U+2069), ZERO WIDTH SPACE U+200B, WORD JOINER
   U+2060, BOM U+FEFF, any surrogate code point (a lone or reversed surrogate in the JSON), and noncharacters
   (U+FDD0..U+FDEF and U+xFFFE, U+xFFFF in every plane). ZWJ U+200D and ZWNJ U+200C (emoji sequences, Persian),
   LRM, RLM and ALM marks are allowed.
3. The result is Unicode **NFC** (not NFKC: a creator's full-width letters or ligatures are content and stay).
4. Lengths count **code points of the NFC text**, not UTF-16 units: an astral emoji is 1, a decomposed Vietnamese
   letter counts after it composes. `limits.min_length` defaults to 1 for a required field, 0 otherwise;
   `max_length` defaults to 200 (`longtext`, `markdown_file`: 20000).

**Number rule** (`templates.to_int`): a JSON number with a whole value (`3` and `3.0` alike) within
+-(2^53 - 1), or a string: full-width digits U+FF10..U+FF19 and the full-width minus U+FF0D are folded to ASCII,
then U+0020, TAB, NBSP U+00A0, NARROW NBSP U+202F and IDEOGRAPHIC SPACE U+3000 are trimmed at both ends, then it must
be `-?[0-9]{1,15}`. Arabic-Indic, Devanagari and superscript digits, `+`, inner spaces, decimals and exponents are
refused (`TPL-02.number`). (`domain_parse` phrases use NFKC instead; see its docstring.)

Unicode version: the vectors use only characters assigned in Unicode 13.0 or earlier, so Python 3.10 (Unicode 13.0),
Python 3.14 (16.0) and a current Node ICU give the same NFC and NFKC results.

## apply and extract

```
apply(template, answers) -> {manifest, files}          raises AnswerError(["[TPL-02.<code>] <field>: <text>", ...])
extract(template, package) -> answers                  apply(template, extract(template, p)) == p
```

- `apply` starts from `answers._rest` when present, otherwise from `base` + `files` with **every field target
  removed**; then writes each answered field. Unknown answer keys are `TPL-02.unknown`; a required field missing
  (without `_rest`) is `TPL-02.required`. Codes: `unknown`, `required`, `type`, `text`, `length`, `pattern`,
  `choice`, `number`, `parse`, `contains`, `tools`, `rest`, `target`.
- JSON files a field writes are re-serialised canonically (sorted keys, `,` `:` separators, UTF-8, as
  `fidune.bundle.v1`); text files and untouched JSON files keep their bytes. `files` comes back sorted by path.
- `extract` reads every field whose target exists and whose value the field can show exactly (the value
  re-encodes to itself: already NFC, a known shape, a `markdown_file` entry of the exact form above); everything
  else stays in `_rest`, a `{manifest, files}` package with the extracted targets removed. `_rest` is omitted when
  it equals what the template's base gives (a template-made package extracts to clean answers).
- Equality is `canonical(p)`: every `.json` file re-serialised canonically, then the package as canonical JSON.
  A package made by `apply` is already canonical, so for those it is byte-equal.

A template-made package's `fidune.bundle.v1` bytes are `{"files", "format", "manifest"}` as canonical JSON of the
package; `templates-v1.json` gives their sha256 (the digest the plane stores).

## Lint rules

`python -m fidune_agents lint-template templates/*/template.json`. **Manifest-lint rules only**: they run here in
CI and in the portal's twin over the synced manifests, never in the Rust crate or the EIF (a template never
reaches the enclave; the package it produces meets the normal validator). A `TPL` rule that ever moves into package
validation needs a new schema revision (lead plan D-1).

| Rule | Refuses |
|---|---|
| `TPL-00.format` | Not schema-valid (unknown key, a kind outside the list, a job outside the seven), a `files` value of the wrong type, a path outside the package's form |
| `TPL-01.target` | A field writing the floor or what decides it: `/format`, `/profile`, `/safety`, `/audience`, `/license/code`, `/tests`, `/requested_capabilities`, `/disclosure/reminder_minutes`, `/memory`, `/creator_contact`, `/persona/relationship`, `/actions` (or an ancestor such as `/license`); `/levels` other than a choice whose every option keeps `basic`; `/tools` other than one `tools` field; the tests file |
| `TPL-01.pointer` | A malformed pointer, an array index in a field target, a file that does not resolve in `base`, a pointer that does not fit the file or the kind, overlapping targets, a choice without unique options |
| `TPL-02.text` | A title, label, help or option label that breaks the text rule, is not NFC, or is blank |
| `TPL-03.money` | A money template, or a category field that offers `money` or is not a closed choice, while the money gate is closed |
| `TPL-04.screens` | Duplicate ids; a field on no screen or on two; a screen naming an unknown field |

## Domain phrases (SNX-09) and CSV import

- `domain_parse.parse(kind, text)`, kinds `exercise` ("3 sets of 8, rest 90 s", "3 hiep 8 lan, nghi 90 giay" with
  Vietnamese marks, "5 min", "60 seconds"), `rest`, `duration`, `servings` ("serves 4", "cho 4 nguoi"), `keeps`
  ("keeps 3 days" -> "Keeps 3 days in the fridge."). Anything else is `{raw, flag: "unparsed"}`, a number out of
  range `{raw, flag: "range"}`: never a guess. The module docstring is the twin's algorithm.
- `csv_import.import_csv(job, text) -> {answers, flags: [{row, column, code}], review_required: true}` for
  `program-coach` (week, session, exercise, sets/reps/rest/minutes or `do`) and `planner` (recipe, ingredient,
  servings, quantity, unit, aisle, contains, minutes, keeps). At most 256 KiB and 2,000 rows; RFC 4180 quoting; a
  formula-looking cell (`=`, `+`, `-`, `@` first) is kept as text and flagged, never evaluated. A recipe with no
  stated allergens gets no `contains` (flag `contains_missing`), so `apply` refuses it until the creator states
  them. Every import is a draft for review (SPK-07). `python -m fidune_agents import-csv <job> <file>`.

## Vectors (`spec/vectors/`, listed in `SHA256SUMS`)

| File | Format | Cases |
|---|---|---|
| `templates-v1.json` | `fidune.templates-vectors.v1` | the seven templates inline; each example's answers -> package + bundle sha256; the reverse (`extract`) for each, for `running-coach` (program-coach) and `meal-prep-coach` (planner, from `tests/parity/bundles/`); refusals with their rule IDs (`answers_from` + top-level `patch`) |
| `unicode-v1.json` | `fidune.unicode-vectors.v1` | the text and number rules: NFC and code-point lengths, combining-mark order, Vietnamese precomposed and decomposed, astral emoji, lone and reversed surrogates, bidi controls, zero-width characters, full-width digits, NBSP and other spaces, Arabic-Indic and superscript digits |
| `template-lint-v1.json` | `fidune.template-lint-vectors.v1` | a valid minimal template and at least one invalid template per `TPL` rule, including `TPL-03.money` (a category field offering money) |
| `domain-parse-v1.json` | `fidune.domain-parse-vectors.v1` | over 100 phrases, English and Vietnamese, unparsed and out of range included |
| `csv-import-v1.json` | `fidune.csv-import-vectors.v1` | 29 files: valid, CRLF, quoting, bad quoting, BOM, unknown and missing columns, width, formula-looking cells, refused characters, missing allergens; the two oversized files as `csv_repeat {head, row, times}` |

Every vector file except the bundles is written with ASCII escapes only, so invisible and combining characters are
visible in a diff and survive any JSON parser.

## Twin checklist (cloud phase 16)

1. Sync `templates/` and `spec/vectors/` at tag `templates-v1`; check `SHA256SUMS` and that each
   `templates/<job>/template.json` equals `templates-v1.json`'s `templates[job]`.
2. Implement the text and number rules exactly (no `trim()`, no `\s`, no `parseInt`, no `.length` on strings:
   count code points; NFC through `String.prototype.normalize("NFC")`).
3. Pointer get/set/remove over object members; file references through agent.json pointers.
4. The kinds above, then `apply`, `extract` and canonical JSON (sort keys by code point; every key here is ASCII).
5. `domain_parse` and `csv_import` from their docstrings (hand-written CSV parser, no library). CSV row numbers in
   every flag, `csv.quote` included: the header is row 0, data rows count from 1 (blank rows included); a bare CR
   outside quotes is fatal (`csv.cr`, `answers: {}`), never read as a line end.
6. `lint-template` rules over the synced manifests.
7. CI fails on any vector mismatch; any template change bumps the tag (`templates-vN`).
