# Typed edit ops (`edit-ops-v1`)

An assistant never writes an agent package itself. It proposes a **plan**: a list of typed ops. Code checks each op,
applies all of them or none, and writes the plain words the creator approves. The model picks ops and values. It
never writes the sentences (BRD-CLD CAS-02, CAS-03, CAS-05; BRD-STU SPK-11; lead plan D-51).

The same ops serve both doors (SBA-09):
- **The creator's own assistant** uses them through the Fidune Studio skill: `python3 -m fidune_agents.edit_ops`.
- **Fidune's builder in the portal** uses them through the cloud's `edit-ops.ts` twin, cloud ph26.

| Item | Location |
|---|---|
| Reference code | `fidune_agents/edit_ops.py` |
| Vectors | `spec/vectors/edit-ops-v1.json` (format `fidune.edit-ops-vectors.v1`, written by `edit_ops_vectors.py`) |
| Tag | `edit-ops-v1` |

## A plan

```json
{"format": "fidune.edit-plan.v1", "job": "program-coach", "ops": [
  {"op": "set_field", "pointer": "/name", "value": "Home Strength Plus"},
  {"op": "add_program_week", "program": "program", "week": {"sessions": [
    {"id": "w4-a", "title": "Core", "exercises": [{"exercise": "plank", "do": "3x30 seconds"}]}]}}
]}
```

- **`job`.** The template the draft was made with. The portal keeps `{id, version} -> job` in its draft record.
  Without a job, the fields of `ask-my-expertise` apply, which are the fields every template shares.
- **Size.** A plan has 1 to **40** ops (`EDIT-02.count`).
- **The result.** A new draft. Nothing here submits, publishes, prices or deletes a package. Those are not ops, and
  the assistant has no tool for them (D-51, SPK-07).

## Pointers

An op pointer takes one of two forms:

| Form | Points into | Example |
|---|---|---|
| `/a/b` | `agent.json`, as an RFC 6901 pointer | `/ui/accent` |
| `<file>#<pointer>` | A package file, where `<file>` is a package file path (`templates.FILE_PATH`) | `programs/program.json#/weeks/0/title` |

A text file is addressed whole with an empty pointer: `instructions.md#`.

## Ops

Each op is a JSON object with `op` and exactly these arguments (`EDIT-02.op`):

| op | args | does |
|---|---|---|
| `set_field` | `pointer`, `value` | Sets a template field, or a part inside a structured field |
| `add_item` | `pointer`, `value` | Appends to a list field, or to a list inside a structured field |
| `remove_item` | `pointer`, `index` (whole number from 0) | Removes one item |
| `set_file` | `path`, `text` | Replaces a `knowledge/*.md`, `programs/*.json` or `content/*.json` file that the manifest names |
| `add_knowledge` | `id`, `title`, `text`, `source?` | Adds a lesson: a manifest `knowledge` entry plus `knowledge/<id>.md` |
| `remove_knowledge` | `id` | Removes a lesson and its file |
| `add_program_week` | `program` (a `programs[].id`), `week` | Appends week n+1 to that program's `weeks` |
| `add_recipe` | `recipe` | Appends a recipe to the `content.recipes` file |
| `set_starters` | `starters` | Sets `/ui/starters` |

### What each op does

- **`set_field`, `add_item`, `remove_item`.** These reach only the **template's fields** (`templates-v1`), resolved
  through the package's manifest, plus `/ui/starters`.
  - An op at a field's own pointer encodes `value` with the field's kind, exactly as `apply` does. Phrases such as
    `"4x6"` and full-width digits are accepted, and text is normalised to NFC.
  - An op deeper inside a field changes the field's current value and then encodes the whole field again. Deeper
    pointers are allowed only for the kinds `list`, `tools`, `recipe`, `week_plan`, `form` and `exercises`.
  - The field's current value must already be a value of its kind. If it is not, the op is refused with
    `EDIT-03.target`.
  - Lessons (`markdown_file`, `/knowledge`) change only through the knowledge ops and `set_file`.
- **`set_file`.**
  - A `.md` file must meet the multiline text rule and is 1 to N code points long, where N is the template's
    `materials` limit (20000 without one).
  - A `.json` file is parsed with `templates.parse_answers`: no duplicate keys, whole numbers only, and every string
    meets the text rule. It is written back as canonical JSON.
  - After the write, every template field in that file must still be a value of its kind.
- **`add_knowledge`.**
  - `id` is a slug, and both it and `knowledge/<id>.md` must be free (`EDIT-03.id`).
  - `title` is 1 to 80 code points.
  - The entry is written as `{id, title, file, redistributable: false, source?}`. Whether a lesson may be shared
    whole is the creator's own choice, so an op never sets it to `true`.
  - `source` uses the schema rev 4 shape (phase 19): `{material, page[, to] | at | row | section}`.
    - It has exactly one locator, and `to` only with `page` (`to >= page`).
    - Ranges: page 1..10000, at 0..86400 seconds, row 1..100000, section 1..80 code points.
    - The material must be declared in the manifest's `materials`, with a matching kind (`EDIT-03.source`): pdf uses
      page, captions uses at, sheet uses row, text uses section.
    - Ops never add or change `materials`. Materials come only from the import (`materials-v1`).
- **`add_program_week`.** `week` may leave out `week`, which then becomes n+1. Sessions and prescriptions follow the
  `week_plan` kind.

## Never changed (`EDIT-01.pointer`)

These are never changed, at or under any of these manifest pointers:
- `/id`, `/version`, `/creator`, `/levels`, `/audience`, `/category`, `/safety`, `/credit_actions`
- `/format`, `/profile`, `/license/code`, `/tests`, `/requested_capabilities`, `/disclosure`, `/memory`,
  `/creator_contact`, `/persona/relationship`, `/actions`
- `/materials` (read-only)

The same refusal applies to any pointer token, or any key inside an op's value (a file's JSON included), that
starts with `price` in any case.

This check runs over the whole plan before anything applies. One such op refuses the whole plan, and every
problem is listed.

## Other refusals

| Rule | When |
|---|---|
| `EDIT-01.allow` | The pointer is not a template field or `/ui/starters`. This also covers a malformed pointer, a deeper pointer into a field that has no parts, and a lesson field reached through `set_field`. |
| `EDIT-01.path` | A file path is not a package file path (`../`, absolute, backslash), or `set_file` names a file outside `knowledge/*.md`, `programs/*.json` and `content/*.json`, or one the manifest does not name. |
| `EDIT-02.op` / `EDIT-02.count` | Unknown op, missing or extra arguments, wrong types, or a plan of 0 or more than 40 ops |
| `EDIT-03.value` | The value is not of the field's kind. `causes` names the `TPL-02.*` rule, as in `templates-v1`. |
| `EDIT-03.target` | Nothing at the pointer, not a list, index out of range, no such program or recipes file, or the field's current value has a shape the template cannot edit |
| `EDIT-03.id` | The lesson id is taken or unknown |
| `EDIT-03.source` | The source has a bad shape or names an undeclared material (`causes`: `SPK-12.material` when it is the material) |
| `EDIT-04.validate` | `validate --pii` reports a problem that the package did not have before this op. `causes` gives the rule ids. |

## Applying a plan

`apply_ops(package, ops, template)` returns `{package, problems, applied}`. The vectors use the structured form,
`{op, rule, causes}`, where `op` is 1-based and 0 means the plan itself. The steps:

1. Check the count, then the shape of every op and the never-list. Collect every problem.
2. Apply the ops in order. After each op, run `validate` (pii on). A problem that was not there before the op
   stops the plan.
3. After the last op, compare against the original package's problems once more.
4. On any problem, return the **original** package with `applied: 0`. Otherwise return the new package with
   `applied` equal to the number of ops.

The validation is relative, so an assistant can fix a draft that already has problems. It can never add one.

Files that no op touched keep their bytes. JSON files that an op changed are written canonically (`dump_json`).

**CAS-09.** The same change made through the template's screens (`apply(answers)`) and made through ops gives the
same canonical package (`templates.canonical`). The vectors' `cas09` cases check this per template.

## Plain words

`describe(op, template, package)` gives one sentence, and `plan_words(package, ops)` gives the sentences in order.
Each op is described against the package as the ops before it left it.

Sentences (exact bytes):

| op | sentence |
|---|---|
| `set_field` | `Change {label} from {old} to {new}`, or `Set {label} to {new}` when nothing was there |
| `add_item` | `Add {new} to {label}` |
| `remove_item` | `Remove {old item} from {label}`, or `Remove item {index+1} from {label}` |
| `set_file` | `Replace the text of lesson {title}` / `Replace program {title}` / `Replace the {recipes\|exercises\|forms} file` / `Replace the file {path}` |
| `add_knowledge` | `Add lesson {title}` and, with a source, `, from {material title} {locator}` |
| `remove_knowledge` | `Remove lesson {title}` |
| `add_program_week` | `Add week {n} to program {title} with {k} session(s)` |
| `add_recipe` | `Add recipe {title}` |
| `set_starters` | `Change the conversation starters to {list}`, or `Remove every conversation starter` |
| anything else | `Unknown change` |

Locators:
- `p. 12`, or `pp. 12–14` (U+2013)
- `at m:ss`, or `at h:mm:ss` from one hour
- `row 4`
- `section {quoted}`

### Labels

- **A field's own pointer.** `{label}` is the template field's `label`, quoted.
- **A deeper pointer.** The label is the field label and the path parts, joined by ` > `:
  - An array item is shown by its `title`, `name`, `exercise` or `id`, or by `week n`, or by `item n`.
  - An object member is shown by its key, with `_` turned into a space.
  - A member whose value is the list that the next token indexes is left out, for example `sessions`.
  - Each part is trimmed to 40 code points.
- **A pointer that matches no field.** The label is the pointer, quoted.

### Values

| Value | Shown as |
|---|---|
| A choice | The option's label |
| A string | `quote(s)` |
| A whole number | Decimal |
| A boolean | `yes` / `no` |
| A list of strings | `quote` of each item, joined by `, ` |
| Any other list | `n item(s)` |
| A session prescription | `3 × 8, rest 90 s, 20 min`. A `do` phrase is parsed with `domain_parse` `exercise`; when it cannot be parsed it is shown quoted. |
| An object with `title` or `name` | That text, quoted |
| `tools` | The tool names |
| Anything else | `a new value` |

`quote(s, n = 80)` builds the quoted form in these steps:
1. Each run of ECMAScript white space becomes one space, and the result is trimmed.
2. Every code point that the text rule refuses becomes U+FFFD. An emoji ZWJ stays. This means a bidi override can
   never reorder the sentence.
3. If the text is longer than n code points, it is cut to n−1 code points plus `…` (U+2026).
4. `\` becomes `\\` and `'` becomes `\'`.
5. The text is wrapped in `'`.

Labels use n = 120.

A whole sentence longer than 200 code points is cut to 199 code points plus `…`.

All lengths are counted in **code points**. A twin must count with `Array.from(s)`, not `s.length`, and must compare
keys by code point.

Only the quoted new value comes from the model. Labels come from the template, and old values come from the draft
the creator already reviewed.

## Diff (the review screen)

`diff(a, b)` returns a list of `{pointer, old?, new?}`. The pointers use the op pointer forms. The order is:
1. The manifest, then each file by path.
2. Object keys in code point order.

How values are compared:
- JSON values are compared member by member.
- An array of the same length is compared item by item. An array that only grew lists its new items. Any other
  changed array is one entry.
- Text files are compared whole (`path#`).

`old` is absent for an addition, and `new` is absent for a removal.

## Command line (offline)

```
python3 -m fidune_agents.edit_ops words <package folder> <plan.json>
python3 -m fidune_agents.edit_ops apply <package folder> <plan.json> --out <new folder>
```

`words` prints the plain words. `apply` applies the plan all or nothing and writes the new draft to a new folder.
Neither command uploads anything.
