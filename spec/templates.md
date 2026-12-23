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

### Alpha templates (`templates-alpha/`; ALPHA ONLY, Dat 2026-12-23)

`templates-alpha/<name>/template.json` holds templates that only an environment whose **own** money review gate is
open may offer. This repo's `spec/review-gates.json` keeps money closed, and nothing here changes it; cloud's alpha
environment opens money in its own `runtime/review-gates.alpha.json` (alpha only, Dat 2026-12-23), so the portal on
alpha may offer them and the plane on alpha takes the money package at submit. Every other environment never sees
them.

- **Never** in the seven-job picker (`templates/<job>/`), in `spec/vectors/templates-v1.json`, or in the
  `templates-v1` sync, unless the serving environment's money gate is open. A cloud that syncs them serves them only
  where its gates open money.
- An alpha template uses one of the seven jobs (the schema's `job` enum; no new job) under its own folder name, which
  is never a job name. `money-coach` (job `tracker-reviewer`, "Money log reviewer"): base `category: money` with
  `safety.profile: money` (SCA-08: typed input only, `memory.propose` and `card.show`), a category field that is a
  closed choice offering only `money`, the starter's scenarios plus the money boundary and money distress safety
  scenarios (`scenarios.MONEY_REQUIRED`). Example: `examples/weekly-budget.answers.json`.
- **The environment's gates.** `template_lint.lint(template, gates=None)`, `templates.package_problems(template, pkg,
  gates=None)`, `apply(template, answers, gates=None)` and `apply_json(template, text, gates=None)` take `gates`, the
  `gates` object of a `fidune.review-gates.v1` file (`gates.parse`). Money is open only when `gates["money"] is True`
  (`templates.money_open`). `None` = this repo's rules (money closed): every rule and vector is as before. With money
  open, `TPL-03.money`'s money checks (a money `base`, a category field offering `money`) and `TPL-02.rest`'s money
  category/profile check are skipped; the category field must still be a closed choice (`TPL-03.money`), and every
  other rule is unchanged. CLI: `lint-template --gates FILE <templates...>` (exit 2 if FILE is not a
  `fidune.review-gates.v1` file with a `gates` object); without `--gates` it is unchanged. CI lints
  `templates-alpha/*/template.json` with `tests/fixtures/review-gates-money-open.json` (the repo's gates with only
  money opened). `from-template JOB ANSWERS --out DIR [--template FILE] [--gates FILE]` (Dat 2026-12-23): `--template`
  builds from a template file of JOB outside `templates/` (e.g. `templates-alpha/money-coach/template.json`; another
  job's file exits 2; it must lint clean with the gates in force), `--gates` applies with that environment's gates;
  `submit PKG [--gates FILE]` checks the review gates of that environment. Without the flags both are unchanged.
  Tests: `tests/test_alpha_templates.py`.
- Submit still runs the review gates of the environment (`gates.problems`): with this repo's gates a money package is
  `SCA-08.gate`; with money open it passes. No money package is published before a qualified reviewer signs its
  content (SCA-07); alpha is internal staff testing only.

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
| `tools` | `{tool: {setting: n}}` over schema rev 2's `tools{}`, only `options_tools` | the object (`submit` refuses each tool until its review gate opens, `spec/review-gates.json` `tools`: `STL-01.reserved`) |
| `sets_reps_rest` | `{sets?, reps?, rest_seconds?, minutes?}` or a phrase (`domain_parse` `exercise`); sets 1..20, rest_seconds 0..3600, minutes 1..600, reps by `check_reps` | the object |
| `exercises` | the exercise library: `[{id, name 1..80, equipment? 1..80, cues? 1..300, alternatives? (at most 10 other ids of this library)}]` | `/exercises` of a `fidune.exercises.v1` file |
| `week_plan` | `[{week: 1..n, focus?, sessions: [{id, title, exercises: [{exercise, sets?, reps?, rest_seconds?, minutes?} or {exercise, do: "<phrase>"}]}]}]` | `/weeks` of a `fidune.program.v1` file; `do` is parsed (unparsed = `TPL-02.parse`) |
| `recipe` | `[{id, title, servings (n or "serves 4"), contains, ingredients: [{item, qty?, unit?, aisle?}], steps, cuisine?, minutes?, tags?, keeps?}]` | `/recipes` of a `fidune.recipes.v1` file; `keeps` ("keeps 3 days") becomes the last step |
| `form` | `fidune.form.v1` `forms` (shape and text here; the package validator checks the rest) | `/forms` of the forms file |
| `markdown_file` | `[{id, title, text, redistributable}]` materials, plain text or Markdown (PDF waits for W5-01); `redistributable` is the creator's explicit `true` or `false`, no default | agent.json `/knowledge` entries `{id, title, file: "knowledge/<id>.md", redistributable}` and those files |

`exercises` is the one kind added to the plan's list (2026-12-20): `week_plan` names exercises by id, and the package
validator refuses an id missing from the library, so the library needs its own editor.

**Recipes fail closed.** `contains` is required, `[]` included: the meal planner trusts it to filter allergens, so a
recipe whose allergens are unknown is refused (`TPL-02.contains`), never guessed. Ids are the keys of
`meals.ALLERGEN_WORDS`, each once, strings only. A recipe whose own words (title, ingredient items, steps) name an
allergen that `contains` leaves out is refused too (`TPL-02.contains`, `templates.recipe_allergen_gaps` over
`meals.allergens_in_recipe`): lower-case, drop every `[a-z]+-free` ("egg-free"), replace the plant phrases of
`meals.RECIPE_PHRASES` longest first ("peanut butter" -> "peanut", "coconut milk" -> "coconut", "eggplant" ->
"aubergine"), then substring-match `ALLERGEN_WORDS`. Over-declaring is always allowed. Fridge days live in the
recipe's text (a step), never a field; `keeps` is 1..4 days (coordinator decision 2026-12-20, food safety).

**Caps** (`TPL-02.length` / `number` / `type`): recipe title 1..120, cuisine 1..60, tags at most 10 of 1..30, minutes
1..600, servings 1..100, at most 40 ingredients (item 1..80, unit 0..20, aisle 0..40, qty 0..100000), steps 1..30
of 1..500 (the `keeps` step included); week focus 1..200, session title 1..80, at most 14 sessions a week and 30
exercises a session. `reps` in object form is ASCII text matching
`([1-9][0-9]{0,3})(-([1-9][0-9]{0,3}))?( seconds)?( each (side|arm|leg))?` with counts 1..500 (1..3600 with
`seconds`) and a range low < high (`TPL-02.parse` for the form, `number` for the range): what `domain_parse` writes
and the reference programs' "10 each side", "8-10 each arm", "20-30 seconds". The whole answers are at most 262144
bytes as canonical UTF-8 JSON (`TPL-02.json`).

## Text and numbers

**Text rule** (`templates.check_text`; every answer string, every string inside a structured answer, and every label
the portal shows):

1. A JSON string. Multiline kinds first turn CRLF and a lone CR into LF.
2. Refused code points (`TPL-02.text`, `templates.text_refusal`, the same set as the cloud's `TEXT_BAD` in
   `control-plane/src/space-user.ts`): every Cc (multiline kinds keep TAB and LF), every Cf (soft hyphen U+00AD,
   ZWSP, ZWNJ, ZWJ, LRM, RLM, ALM U+061C, bidi embeddings, overrides and isolates, WORD JOINER, BOM, U+180E, tag
   characters U+E0000..U+E007F, interlinear annotations), every Co (private use), U+2028 and U+2029, the Hangul
   fillers U+115F, U+1160, U+3164, U+FFA0, BRAILLE BLANK U+2800, U+034F, U+17B4, U+17B5, U+180B..U+180F, NBSP
   U+00A0 and the other non-ASCII spaces (U+1680, U+2000..U+200A, U+202F, U+205F, U+3000), any surrogate code point
   (a lone or reversed surrogate in the JSON) and noncharacters (U+FDD0..U+FDEF and U+xFFFE, U+xFFFF in every
   plane). General categories are those of Unicode 13.0 (the vectors use nothing newer).
   **Two exceptions, as the cloud:** a ZWJ U+200D between two Extended_Pictographic characters (the first may carry
   U+FE0F and one skin tone U+1F3FB..U+1F3FF) is an emoji sequence and allowed; a variation selector U+FE00..U+FE0F
   is refused only at the start, after a JavaScript whitespace character (`\s`) or after another variation
   selector (VS16 after a letter is allowed, as the cloud's `VS_BAD`).
3. The result is Unicode **NFC** (not NFKC: a creator's full-width letters or ligatures are content and stay).
4. Lengths count **code points of the NFC text**, not UTF-16 units: an astral emoji is 1, a decomposed Vietnamese
   letter counts after it composes. `limits.min_length` defaults to 1 for a required field, 0 otherwise;
   `max_length` defaults to 200 (`longtext`, `markdown_file`: 20000).

**Integral floats.** `12.0` is read as the integer 12 wherever a number is expected and in a `_rest` draft
(`templates.ints`): a JavaScript parser cannot tell `1.0` from `1`, so neither may the reference. A non-integral
number or one beyond +-(2^53 - 1) in `_rest` is refused (`TPL-02.rest`); answer kinds refuse them as
`TPL-02.number`.

**Canonical JSON** (`templates.dump_json`): keys sorted by **code point** (not UTF-16 units: JavaScript's default
sort puts U+1F600 before U+FF5E, code point order after it), `,` and `:` separators, UTF-8 as is, integers only.
Vectors: `unicode-v1.json` `canonical`.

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
  `choice`, `number`, `parse`, `contains`, `tools`, `rest`, `target`, `path`, `reserved`, `blank`, `json`.
- `apply_json(template, text)` is `apply` over the request body as JSON text: a duplicate object key at any depth,
  NaN or Infinity, or text over 262144 bytes is `TPL-02.json`.
- **Checks on the built package, whatever its source** (`templates.package_problems`):
  - `TPL-02.path`: every `files` key and every path the manifest names (`instructions_file`, `tests`, `content.*`,
    `programs[].file`, `knowledge[].file`, `updates[].file`) is relative, lower-case `[a-z0-9_.-]`, 1 to 4
    segments, no `.` or `..` segment, no `\`, not `agent.json` (`templates.FILE_PATH`). Checked on `_rest` before
    anything else; the CLI also resolves each path and refuses one outside the output folder.
  - `TPL-02.reserved`: package ids under `ai.fidune.` are Fidune's (reference agents). The plane must reserve them
    too (refuse an upload under that prefix from anyone but Fidune).
  - `TPL-02.rest`: a value at any `FORBIDDEN` pointer (the `TPL-01.target` list below) differs from the template's
    `base`, or the category or safety profile is `money` while the money gate is closed.
  - `TPL-02.blank`: name, summary, creator name and display name need at least one letter or digit (Unicode L or
    N) and more than one distinct character.
- **`_rest` is a server-held draft.** The portal only ever sends `_rest` that the server itself produced by
  `extract` and kept in the draft record; a browser never authors it. `apply` still checks it as if a client sent
  it: every string (keys single-line, values multiline) passes the text rule and is NFC, JSON files parse without
  duplicate keys and hold only safe integers (`TPL-02.rest`), plus the checks above.
- Reference agents (`ai.fidune.*`, their own floor) extract to answers, but `apply` refuses to rebuild them
  (`TPL-02.reserved`, `TPL-02.rest`); the vectors pin both.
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
| `TPL-00.format` | Not schema-valid (unknown key, a kind outside the list, a job outside the seven), a `files` value of the wrong type, a path outside the package's form, a base id under `ai.fidune.` |
| `TPL-01.target` | A field writing the floor or what decides it: `/format`, `/profile`, `/safety`, `/audience`, `/license/code`, `/tests`, `/requested_capabilities`, `/disclosure/reminder_minutes`, `/disclosure/ai_label`, `/disclosure/not_professional_advice`, `/memory`, `/creator_contact`, `/persona/relationship`, `/actions` (or an ancestor such as `/license`); `/levels` other than a choice whose every option keeps `basic`; `/tools` other than one `tools` field; the tests file. The AI label and the not-professional-advice note are fixed per template in `base` (review 2026-12-20). `/knowledge/<n>/redistributable` is never a field (`TPL-01.pointer`: no array index); the `markdown_file` field asks the creator per material |
| `TPL-01.pointer` | A malformed pointer, an array index in a field target, a file that does not resolve in `base`, a pointer that does not fit the file or the kind, overlapping targets, a choice without unique options |
| `TPL-02.text` | A title, label, help or option label that breaks the text rule, is not NFC, or is blank |
| `TPL-03.money` | A money template, or a category field that offers `money`, while the money gate is closed (`gates`: the environment's; alpha templates above); a category field that is not a closed choice, always |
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
  stated allergens gets no `contains` (flag `contains_missing`), and one whose words name an allergen its
  `contains` leaves out loses it (flag `contains_mismatch`), so `apply` refuses it until the creator fixes it.
  Cells go through the text rule (`TPL-02.text`), the same caps as the kinds (`csv.length`, `csv.limit`; the row
  is skipped), a cell still holding LF or TAB after the trim is refused (`csv.single_line`, row skipped: every
  CSV column is a single-line field or a parsed phrase), weeks out of order are flagged (`csv.week_order`),
  unknown headers are echoed cut to 40 code points and, when the cut text breaks the text rule, with each code
  point refused on its own replaced by U+FFFD; at most 100 flags (`csv.flags_truncated` last). `import_csv_bytes(job, data)` reads an upload: a UTF-16/UTF-32
  BOM or invalid UTF-8 is fatal `csv.encoding` (one UTF-8 BOM is dropped). Every import is a draft for review
  (SPK-07). `python -m fidune_agents import-csv <job> <file>`.

## Vectors (`spec/vectors/`, listed in `SHA256SUMS`)

| File | Format | Cases |
|---|---|---|
| `templates-v1.json` | `fidune.templates-vectors.v1` | the seven templates inline; each example's answers -> package + bundle sha256; the reverse (`extract`) for each, for `running-coach` (program-coach) and `meal-prep-coach` (planner, from `tests/parity/bundles/`; `apply` then refuses them: reserved id, own floor); refusals with their rule IDs (`answers_from` + top-level `patch`, `{"$repeat", "times"}` values, `rest_from` + `rest_patch` + `rest_files` for drafts, `answers_text` for raw JSON text); an accepted draft with an integral float. The format is in `template_vectors.py`'s docstring |
| `unicode-v1.json` | `fidune.unicode-vectors.v1` | the text and number rules: NFC and code-point lengths, combining-mark order, Vietnamese precomposed and decomposed, astral emoji, lone and reversed surrogates, bidi controls, zero-width characters, emoji ZWJ and VS16 positions, tag characters, Hangul fillers, line separators, private use, full-width digits, NBSP and other spaces, Arabic-Indic and superscript digits, `reps` forms; `canonical`: key order by code point and integral floats |
| `template-lint-v1.json` | `fidune.template-lint-vectors.v1` | a valid minimal template and at least one invalid template per `TPL` rule, including `TPL-03.money` (a category field offering money) |
| `domain-parse-v1.json` | `fidune.domain-parse-vectors.v1` | over 100 phrases, English and Vietnamese, unparsed and out of range included |
| `csv-import-v1.json` | `fidune.csv-import-vectors.v1` | 61 files: valid, CRLF, quoting, bad quoting, BOM, unknown and missing columns, width, formula-looking cells, refused characters, missing and mismatched allergens, caps at and past each limit (astral characters), week order, flag truncation; the oversized files as `csv_repeat {head, row, times}`; byte-level cases (UTF-16, invalid UTF-8, double BOM) as `csv_hex` for `import_csv_bytes` |

Every vector file except the bundles is written with ASCII escapes only, so invisible and combining characters are
visible in a diff and survive any JSON parser.

## Twin checklist (cloud phase 16)

1. Sync `templates/` and `spec/vectors/` at tag `templates-v1`; check `SHA256SUMS` and that each
   `templates/<job>/template.json` equals `templates-v1.json`'s `templates[job]`.
2. Implement the text and number rules exactly (no `trim()`, no `\s` except in the VS16 rule, no `parseInt`, no
   `.length` on strings: count code points with `[...s].length`, also in the CSV and report limits; NFC through
   `String.prototype.normalize("NFC")`). Reuse the plane's `TEXT_BAD`/`VS_BAD`/`EMOJI_ZWJ`; check that
   `\p{Cf}`/`\p{Co}` agree with the vectors on your Node ICU.
3. Pointer get/set/remove over object members; file references through agent.json pointers.
4. The kinds above, then `apply`, `extract` and canonical JSON: sort keys by code point (compare
   `codePointAt`, not `<` on strings, which compares UTF-16 units), integers only. Parse request bodies with a
   duplicate-key-refusing parser (`JSON.parse` keeps the last key silently), nested objects included. Read `1.0`
   as 1 (JavaScript does already); refuse a non-integral or unsafe number in `_rest`.
   Drafts (`_rest`) live on the server only; the portal API never accepts `_rest` from a browser.
5. `domain_parse` and `csv_import` from their docstrings (hand-written CSV parser, no library). CSV row numbers in
   every flag, `csv.quote` included: the header is row 0, data rows count from 1 (blank rows included); a bare CR
   outside quotes is fatal (`csv.cr`, `answers: {}`), never read as a line end.
6. `lint-template` rules over the synced manifests.
7. Reserve `ai.fidune.*` package ids on the plane as well (upload and templates).
8. CI fails on any vector mismatch; any template change bumps the tag (`templates-vN`).
