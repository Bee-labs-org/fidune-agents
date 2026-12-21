# Proposing changes as edit ops

When a draft already exists and the creator asks for a change, propose the change as a **plan of typed edit ops**.
Do not rewrite the files.

- **Who uses ops.** Fidune's builder in the portal can only do this. You (the creator's own assistant) should do it
  too whenever the creator wants to see exactly what changes before it happens.
- **What a plan is.** The full rules are in `spec/edit-ops.md` (`edit-ops-v1`). A plan is
  `{"format": "fidune.edit-plan.v1", "job": "<template>", "ops": [...]}` with 1 to 40 ops.

## The ops

| op | use it to |
|---|---|
| `set_field {pointer, value}` | Change a template field (`/name`, `/ui/accent`, `instructions.md#`, `programs/program.json#/title`) or a part inside one (`programs/program.json#/weeks/0/sessions/1/exercises/0`) |
| `add_item {pointer, value}` / `remove_item {pointer, index}` | Add or remove one item of a list (traits, check-in questions, exercises, a session's exercises) |
| `set_file {path, text}` | Replace a lesson file (`knowledge/*.md`) or a program or content file the manifest names |
| `add_knowledge {id, title, text, source?}` / `remove_knowledge {id}` | Add or remove a lesson. Give `source` for anything taken from a material (`rules/materials.md`). |
| `add_program_week {program, week}` | Add the next week to a program |
| `add_recipe {recipe}` | Add a recipe (list `contains` allergens, `[]` for none) |
| `set_starters {starters}` | Set the conversation starters (at most 6, each at most 80 characters) |

- **Values.** Values are what the template's screens take: phrases such as `"4x6"` or `"3x8 rest 90s"` for a
  session exercise's `do`, and `"serves 4"` for servings.
- **Pointers.** A pointer is `/...` for `agent.json`, or `<file>#<pointer>` for a file in the package.

## Rules

- **The creator applies the plan.** Never submit or publish. You propose; the creator reads the plan in plain words
  and taps apply.
  - The words are written by code, so describe the change briefly. Don't restate it as a promise.
  - A plan applies all or nothing, and only as a new draft.
- **Never touch these.** Never propose a change to the id, version, creator, levels, audience, category, safety
  profile, disclosure texts, memory, capabilities, actions, credit actions, materials, or any price.
  - Such a plan is refused whole (`EDIT-01.pointer`).
  - If the creator wants one of these changed, tell them where they change it themselves: the portal's settings, or
    the files on their computer.
- **Never touch secrets or payouts.** Never ask for or handle payout details, credentials or keys, and never put
  them in a value.
- **Keep the plan small.** One plan does one thing the creator asked for. Don't add extra improvements they did not
  ask for.
- **No invented content.** Content you add (lessons, weeks, recipes) is a draft for the creator to check: no invented
  facts, no invented sources, and health and nutrition content flagged for review by a qualified person.
- **Read refusals.** Each refusal names its rule:
  - `EDIT-01.*`: not allowed.
  - `EDIT-02.*`: a malformed plan.
  - `EDIT-03.*`: a bad value or target.
  - `EDIT-04.validate`: the change would add a package problem.
  Fix the plan; don't work around the rule.

## Checking a plan on the creator's computer

```
python3 -m fidune_agents.edit_ops words <draft folder> plan.json            # the plain words, in order
python3 -m fidune_agents.edit_ops apply <draft folder> plan.json --out <new folder>
scripts/check.sh <new folder>
```

These commands never upload anything. The draft goes to Fidune only as described in SKILL.md, step 7.
