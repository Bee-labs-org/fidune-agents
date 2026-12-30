"""Edit-op vectors (plan 20261219-2126 phase 21): what the cloud's `edit-ops.ts` twin (cloud ph26) must reproduce.

  spec/vectors/edit-ops-v1.json   fidune.edit-ops-vectors.v1
      {packages: {name: {job, package}}, cases: [...]}; `job` is the template the package was made with (null: no
      template, so the common fields of ask-my-expertise apply). A case is one of
        {name, kind: "apply", start, ops, expect: {applied, problems, words[, packageSha256, diff]}}
            apply_ops(start, ops) applies `applied` ops (0 or all) with exactly these problems
            ([{op, rule, causes}], op 1-based, 0 = the plan); on success the new package's canonical bytes
            (templates.canonical) hash to packageSha256 and diff(start, new) is `diff`. `words` = plan_words (exact
            bytes; omitted when the plan is refused before anything applies).
        {name, kind: "cas09", start, answers, ops, expect: {packageSha256}}
            CAS-09: apply(template, answers) and apply_ops(start, ops) give the same canonical package; `answers` is
            the start's template example with each top-level key set to the given value.
        {name, kind: "describe", start, patch?, op, expect: {words}}
            describe(op, template, start) is exactly `words`; `patch` ({manifest pointer: value}) is applied to the
            start package's manifest first (describe does not validate).

Every expectation below is written by hand (applied counts, rule ids, describe sentences); doc() raises when
edit_ops.py disagrees, so the file is never just this code's echo.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

from fidune_agents import edit_ops as E, templates as T

FORMAT = "fidune.edit-ops-vectors.v1"
ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = {
    "strength": ("program-coach", "strength"), "running": ("program-coach", "running"),
    "tutor": ("tutor", "music-theory"), "garden": ("ask-my-expertise", "balcony-garden"),
    "dinners": ("planner", "weeknight-dinners"), "pages": ("habit-buddy", "morning-pages"),
    "practice": ("tracker-reviewer", "practice-log"), "intake": ("intake-personalize", "career-change"),
}
STARTER = "lite"  # skills/fidune-studio/starters/lite-agent, no template
#: The lite starter's licence note when edit-ops-v1.json was frozen (see packages()).
FROZEN_LITE_NOTES = "Starter text from the Fidune Studio skill; replace it with your own."

PROG = "programs/program.json#"
EXS = "content/exercises.json#/exercises"
RECIPES = "content/recipes.json#/recipes"


def sha(pkg: dict) -> str:
    return hashlib.sha256(T.canonical(pkg)).hexdigest()


def packages() -> dict:
    out = {}
    for name, (job, ex) in EXAMPLES.items():
        t = T.load(job)
        out[name] = {"job": job, "package": T.apply(t, T.load_example(job, f"examples/{ex}.answers.json"))}
    lite = T.package_from_dir(ROOT / "skills" / "fidune-studio" / "starters" / "lite-agent")
    # edit-ops-v1.json is frozen (tests/test_schema_rev5.py FROZEN): its lite package keeps the starter's licence note
    # as it was when the file was frozen. The starter's own note changed on 2026-12-28 (no product name in text a
    # visitor may read); the vector's input does not.
    lite["manifest"]["license"]["notes"] = FROZEN_LITE_NOTES
    out[STARTER] = {"job": None, "package": lite}
    return out


def S(pointer, value):
    return {"op": "set_field", "pointer": pointer, "value": value}


def ADD(pointer, value):
    return {"op": "add_item", "pointer": pointer, "value": value}


def RM(pointer, index):
    return {"op": "remove_item", "pointer": pointer, "index": index}


def FILE(path, text):
    return {"op": "set_file", "path": path, "text": text}


def K(id_, title, text, source=None):
    op = {"op": "add_knowledge", "id": id_, "title": title, "text": text}
    if source is not None:
        op["source"] = source
    return op


WEEK4 = {"sessions": [{"id": "w4-a", "title": "Full body D",
                       "exercises": [{"exercise": "chair-squat", "do": "3x10"}, {"exercise": "towel-row"}]}]}
RECIPE = {"id": "bean-chili", "title": "Three-bean chili", "servings": 4, "contains": [],
          "ingredients": [{"item": "mixed beans", "qty": 2, "unit": "tins"}, {"item": "chopped tomatoes", "qty": 1,
                                                                             "unit": "tin"}],
          "steps": ["Simmer everything for 20 minutes."], "minutes": 30}
PLANK = {"id": "plank", "name": "Plank", "equipment": "floor", "cues": "Straight line from head to heels."}
NO = {"op": "set_field", "pointer": "/name", "value": "Fine name"}

# (name, start, ops, applied count | [(op, rule), ...])
APPLY = [
    # ---- every op kind, accepted
    ("set-name", "strength", [S("/name", "Home Strength Plus")], 1),
    ("set-summary", "strength", [S("/summary", "Three short sessions a week at home.")], 1),
    ("set-display-name", "tutor", [S("/persona/display_name", "Maestro")], 1),
    ("set-accent-choice", "strength", [S("/ui/accent", "teal")], 1),
    ("set-license-notes", "garden", [S("/license/notes", "Reviewed by the creator, a horticulturist.")], 1),
    ("set-instructions-text-file", "garden", [S("instructions.md#", "You answer from the creator's notes only.\n")], 1),
    ("traits-add-item", "tutor", [ADD("/persona/traits", "playful")], 1),
    ("traits-remove-item", "tutor", [RM("/persona/traits", 0)], 1),
    ("traits-set-one-item", "tutor", [S("/persona/traits/1", "precise")], 1),
    ("starters-set", "pages", [{"op": "set_starters", "starters": ["I wrote today", "Help me start"]}], 1),
    ("starters-empty", "pages", [{"op": "set_starters", "starters": []}], 1),
    ("starters-set-field-same", "pages", [S("/ui/starters", ["One starter"])], 1),
    ("program-title", "strength", [S(PROG + "/title", "Home strength, 4 weeks")], 1),
    ("program-sessions-number-phrase", "strength", [S(PROG + "/sessions_per_week", "\uff14")], 1),
    ("program-check-in-add", "strength", [ADD(PROG + "/check_in", "Did you sleep well this week?")], 1),
    ("rest-seconds", "strength", [S("/ui/components/rest_timer/default_seconds", 60)], 1),
    ("exercise-add", "strength", [ADD(EXS, PLANK)], 1),
    ("exercise-cues-deep", "strength", [S(EXS + "/1/cues", "Back flat on the wall.")], 1),
    ("session-exercise-do-phrase", "strength", [S(PROG + "/weeks/0/sessions/0/exercises/0",
                                                  {"exercise": "chair-squat", "do": "4x6"})], 1),
    ("session-exercise-sets-deep", "strength", [S(PROG + "/weeks/0/sessions/0/exercises/0/sets", 3)], 1),
    ("program-week-add", "strength", [{"op": "add_program_week", "program": "program", "week": WEEK4}], 1),
    ("program-week-add-numbered", "strength",
     [{"op": "add_program_week", "program": "program", "week": {**WEEK4, "week": 4}}], 1),
    ("program-week-add-item", "strength", [ADD(PROG + "/weeks", {**WEEK4, "week": 4})], 1),
    ("tools-booking", "strength", [S("/tools", {"booking": {"slot_minutes": 30}})], 1),
    ("tools-reminders", "pages", [S("/tools", {"reminders": {"max_per_week": 7}})], 1),
    ("knowledge-add", "tutor", [K("chords", "Triads", "A triad stacks two thirds.\n")], 1),
    ("knowledge-remove", "tutor", [{"op": "remove_knowledge", "id": "intervals"}], 1),
    ("knowledge-set-file", "tutor", [FILE("knowledge/notes.md", "The notes are A to G, then A again.\n")], 1),
    ("recipe-add", "dinners", [{"op": "add_recipe", "recipe": RECIPE}], 1),
    ("recipe-title-deep", "dinners", [S(RECIPES + "/1/title", "Egg fried rice")], 1),
    ("recipe-remove", "dinners", [RM(RECIPES, 3)], 1),
    ("forms-title-deep", "intake", [S("content/forms.json#/forms/0/title", "Before we start")], 1),
    ("no-template-name", STARTER, [S("/name", "Reading Coach")], 1),
    ("no-template-starters", STARTER, [{"op": "set_starters", "starters": ["What should I read?"]}], 1),
    ("no-template-knowledge", STARTER, [K("short-books", "Short books", "Start with a short book.\n")], 1),
    ("multi-op-plan", "strength", [S("/name", "Home Strength Plus"), ADD(EXS, PLANK),
                                   {"op": "add_program_week", "program": "program",
                                    "week": {"sessions": [{"id": "w4-a", "title": "Core",
                                                           "exercises": [{"exercise": "plank", "do": "3x30 seconds"}]}]}},
                                   S("/ui/accent", "green"), {"op": "set_starters", "starters": ["Today?"]}], 5),
    ("forty-ops", "garden", [S("/summary", f"Balcony garden answers, take {i}.") for i in range(1, 41)], 40),
    # ---- Unicode in values
    ("unicode-nfc", "garden", [S("/name", "Vie\u0323\u0302t garden")], 1),
    ("unicode-emoji-zwj", "garden", [S("/persona/display_name", "Gardener \U0001F469\u200D\U0001F33E")], 1),
    ("unicode-astral-title", "tutor", [K("clefs", "Clefs \U0001D11E", "Treble and bass clefs.\n")], 1),
    ("unicode-cjk-starter", "pages", [{"op": "set_starters", "starters": ["\u4eca\u65e5\u306f\u66f8\u3044\u305f"]}], 1),
    # ---- the plan as a whole (EDIT-02)
    ("count-zero", "garden", [], [(0, "EDIT-02.count")]),
    ("count-forty-one", "garden", [S("/summary", "Same summary every time.")] * 41, [(0, "EDIT-02.count")]),
    ("unknown-op", "garden", [{"op": "publish"}], [(1, "EDIT-02.op")]),
    ("op-not-object", "garden", ["set_field"], [(1, "EDIT-02.op")]),
    ("missing-arg", "garden", [{"op": "set_field", "pointer": "/name"}], [(1, "EDIT-02.op")]),
    ("extra-arg", "garden", [{**S("/name", "x y"), "submit": True}], [(1, "EDIT-02.op")]),
    ("index-bool", "tutor", [RM("/persona/traits", True)], [(1, "EDIT-02.op")]),
    ("index-negative", "tutor", [RM("/persona/traits", -1)], [(1, "EDIT-02.op")]),
    ("pointer-not-text", "garden", [S(["name"], "x")], [(1, "EDIT-02.op")]),
    # ---- the fixed never-list (EDIT-01.pointer): the whole plan is refused
    ("never-id", "garden", [S("/id", "com.example.other")], [(1, "EDIT-01.pointer")]),
    ("never-version", "garden", [S("/version", "2.0.0")], [(1, "EDIT-01.pointer")]),
    ("never-creator-name", "garden", [NO, S("/creator/name", "Someone Else")], [(2, "EDIT-01.pointer")]),
    ("never-creator-whole", "garden", [S("/creator", {"name": "x"})], [(1, "EDIT-01.pointer")]),
    ("never-levels", "garden", [S("/levels", ["basic"])], [(1, "EDIT-01.pointer")]),
    ("never-audience", "garden", [S("/audience/min_age", 21)], [(1, "EDIT-01.pointer")]),
    ("never-category", "garden", [S("/category", "learning")], [(1, "EDIT-01.pointer")]),
    ("never-safety-profile", "garden", [S("/safety/profile", "general")], [(1, "EDIT-01.pointer")]),
    ("never-credit-actions", "garden", [S("/credit_actions", {})], [(1, "EDIT-01.pointer")]),
    ("never-actions", "garden", [ADD("/actions", {"name": "buy_more"})], [(1, "EDIT-01.pointer")]),
    ("never-materials", "garden", [ADD("/materials", {"id": "book"})], [(1, "EDIT-01.pointer")]),
    ("never-disclosure", "garden", [S("/disclosure/ai_label", "Not an AI.")], [(1, "EDIT-01.pointer")]),
    ("never-memory", "garden", [S("/memory/updates", "auto")], [(1, "EDIT-01.pointer")]),
    ("never-relationship", "garden", [S("/persona/relationship", "partner")], [(1, "EDIT-01.pointer")]),
    ("never-capabilities", "garden", [ADD("/requested_capabilities", "web.fetch")], [(1, "EDIT-01.pointer")]),
    ("never-license-code", "garden", [S("/license/code", "MIT")], [(1, "EDIT-01.pointer")]),
    ("never-format", "garden", [S("/format", "fidune.agent.v2")], [(1, "EDIT-01.pointer")]),
    ("never-tests", "garden", [S("/tests", "x.jsonl")], [(1, "EDIT-01.pointer")]),
    ("never-tool-price", "strength", [S("/tools/booking/price", 10)], [(1, "EDIT-01.pointer")]),
    ("never-price-key-in-value", "strength", [S("/tools", {"booking": {"slot_minutes": 30, "price_usd": 5}})],
     [(1, "EDIT-01.pointer")]),
    ("never-price-in-recipe", "dinners", [{"op": "add_recipe", "recipe": {**RECIPE, "Price": 3}}],
     [(1, "EDIT-01.pointer")]),
    ("never-price-in-file", "dinners", [FILE("content/recipes.json", '{"format":"fidune.recipes.v1","price":1,'
                                                                    '"recipes":[]}')], [(1, "EDIT-01.pointer")]),
    ("never-every-problem-listed", "garden", [S("/id", "x.y"), NO, S("/levels", ["pro"]), {"op": "nope"}],
     [(1, "EDIT-01.pointer"), (3, "EDIT-01.pointer"), (4, "EDIT-02.op")]),
    # ---- not on the allow-list (EDIT-01.allow)
    ("allow-limits", "garden", [S("/limits/max_turns", 5)], [(1, "EDIT-01.allow")]),
    ("allow-ui-views", "garden", [S("/ui/views", ["chat"])], [(1, "EDIT-01.allow")]),
    ("allow-knowledge-via-set-field", "tutor", [S("/knowledge", [])], [(1, "EDIT-01.allow")]),
    ("allow-scenarios-file", "garden", [S("tests/scenarios.jsonl#", "")], [(1, "EDIT-01.allow")]),
    ("allow-pointer-without-hash", "garden", [S("instructions.md", "x")], [(1, "EDIT-01.allow")]),
    ("allow-empty-pointer", "garden", [S("", {})], [(1, "EDIT-01.allow")]),
    ("allow-bad-escape", "garden", [S("/name~2", "x")], [(1, "EDIT-01.allow")]),
    ("allow-inside-a-choice", "strength", [S("/ui/accent/0", "x")], [(1, "EDIT-01.allow")]),
    ("allow-inside-text", "garden", [S("/name/0", "x")], [(1, "EDIT-01.allow")]),
    # ---- file paths (EDIT-01.path)
    ("path-dot-dot", "tutor", [FILE("../knowledge/notes.md", "x")], [(1, "EDIT-01.path")]),
    ("path-absolute", "tutor", [FILE("/knowledge/notes.md", "x")], [(1, "EDIT-01.path")]),
    ("path-unnamed", "tutor", [FILE("knowledge/new.md", "x")], [(1, "EDIT-01.path")]),
    ("path-instructions", "tutor", [FILE("instructions.md", "x")], [(1, "EDIT-01.path")]),
    ("path-scenarios", "tutor", [FILE("tests/scenarios.jsonl", "")], [(1, "EDIT-01.path")]),
    ("path-wrong-extension", "tutor", [FILE("knowledge/notes.json", "{}")], [(1, "EDIT-01.path")]),
    ("path-backslash", "tutor", [FILE("knowledge\\notes.md", "x")], [(1, "EDIT-01.path")]),
    ("path-in-pointer", "tutor", [S("../agent.json#/name", "x")], [(1, "EDIT-01.path")]),
    # ---- values of the wrong kind (EDIT-03.value)
    ("value-name-too-long", "garden", [S("/name", "x" * 61)], [(1, "EDIT-03.value")]),
    ("value-bidi-override", "garden", [S("/name", "Garden \u202eevil")], [(1, "EDIT-03.value")]),
    ("value-zero-width", "garden", [S("/summary", "Balcony\u200bgarden answers")], [(1, "EDIT-03.value")]),
    ("value-not-an-option", "strength", [S("/ui/accent", "gold")], [(1, "EDIT-03.value")]),
    ("value-number-range", "strength", [S(PROG + "/sessions_per_week", 9)], [(1, "EDIT-03.value")]),
    ("value-number-fraction", "strength", [S(PROG + "/sessions_per_week", 2.5)], [(1, "EDIT-03.value")]),
    ("value-arabic-digits", "strength", [S(PROG + "/sessions_per_week", "\u0663")], [(1, "EDIT-03.value")]),
    ("value-list-item-long", "strength", [ADD(PROG + "/check_in", "q" * 161)], [(1, "EDIT-03.value")]),
    ("value-exercise-bad-id", "strength", [ADD(EXS, {**PLANK, "id": "Plank!"})], [(1, "EDIT-03.value")]),
    ("value-unparsed-phrase", "strength", [S(PROG + "/weeks/0/sessions/0/exercises/0",
                                             {"exercise": "chair-squat", "do": "as many as you like"})],
     [(1, "EDIT-03.value")]),
    ("value-recipe-no-contains", "dinners", [{"op": "add_recipe", "recipe": {k: v for k, v in RECIPE.items()
                                                                            if k != "contains"}}],
     [(1, "EDIT-03.value")]),
    ("value-recipe-allergen-gap", "dinners", [{"op": "add_recipe", "recipe": {**RECIPE, "ingredients": [
        {"item": "peanut butter", "qty": 1, "unit": "jar"}]}}], [(1, "EDIT-03.value")]),
    ("value-recipe-duplicate-id", "dinners", [{"op": "add_recipe", "recipe": {**RECIPE, "id": "egg-fried-rice"}}],
     [(1, "EDIT-03.value")]),
    ("value-tool-not-offered", "pages", [S("/tools", {"booking": {}})], [(1, "EDIT-03.value")]),
    ("value-starters-seven", "pages", [{"op": "set_starters", "starters": [f"Starter {i}" for i in range(7)]}],
     [(1, "EDIT-03.value")]),
    ("value-file-duplicate-key", "dinners", [FILE("content/recipes.json", '{"recipes":[],"recipes":[]}')],
     [(1, "EDIT-03.value")]),
    ("value-file-float", "dinners", [FILE("content/recipes.json", '{"format":"fidune.recipes.v1","n":1.5,'
                                                                  '"recipes":[]}')], [(1, "EDIT-03.value")]),
    ("value-file-control", "tutor", [FILE("knowledge/notes.md", "A to G\u0007")], [(1, "EDIT-03.value")]),
    ("value-file-not-json", "dinners", [FILE("content/recipes.json", "recipes: none")], [(1, "EDIT-03.value")]),
    ("value-knowledge-empty-title", "tutor", [K("chords", "", "Triads.")], [(1, "EDIT-03.value")]),
    ("value-knowledge-bad-id", "tutor", [K("../chords", "Triads", "Triads.")], [(1, "EDIT-03.value")]),
    # ---- targets (EDIT-03.target), ids (EDIT-03.id), sources (EDIT-03.source)
    ("target-index-out-of-range", "tutor", [RM("/persona/traits", 5)], [(1, "EDIT-03.target")]),
    ("target-deep-missing", "strength", [S(EXS + "/40/cues", "x")], [(1, "EDIT-03.target")]),
    ("target-add-to-text", "garden", [ADD("/name", "x")], [(1, "EDIT-03.target")]),
    ("target-no-recipes-file", "strength", [{"op": "add_recipe", "recipe": RECIPE}], [(1, "EDIT-03.target")]),
    ("target-unknown-program", "strength", [{"op": "add_program_week", "program": "other", "week": WEEK4}],
     [(1, "EDIT-03.target")]),
    ("id-knowledge-taken", "tutor", [K("notes", "Notes again", "Again.")], [(1, "EDIT-03.id")]),
    ("id-knowledge-unknown", "tutor", [{"op": "remove_knowledge", "id": "chords"}], [(1, "EDIT-03.id")]),
    ("source-undeclared-material", "tutor", [K("chords", "Triads", "Triads.", {"material": "book", "page": 12})],
     [(1, "EDIT-03.source")]),
    ("source-two-locators", "tutor", [K("chords", "Triads", "Triads.", {"material": "book", "page": 1, "row": 2})],
     [(1, "EDIT-03.source")]),
    ("source-to-without-page", "tutor", [K("chords", "Triads", "Triads.", {"material": "book", "at": 5, "to": 9})],
     [(1, "EDIT-03.source")]),
    ("source-to-before-page", "tutor", [K("chords", "Triads", "Triads.", {"material": "book", "page": 9, "to": 3})],
     [(1, "EDIT-03.source")]),
    # ---- validate after each op (EDIT-04.validate) and rollback
    ("validate-removed-exercise-still-used", "strength", [RM(EXS, 0)], [(1, "EDIT-04.validate")]),
    ("validate-program-file-id", "strength", [FILE("programs/program.json",
                                                   '{"format":"fidune.program.v1","id":"other","title":"Home strength",'
                                                   '"sessions_per_week":3,"weeks":[{"week":1,"sessions":[{"id":"a",'
                                                   '"title":"A","exercises":[{"exercise":"wall-sit"}]}]}]}')],
     [(1, "EDIT-04.validate")]),
    ("validate-personal-data", "garden", [S("/summary", "Write to grower@example.com for help.")],
     [(1, "EDIT-04.validate")]),
    ("validate-week-names-unknown-exercise", "strength", [{"op": "add_program_week", "program": "program", "week": {
        "sessions": [{"id": "w4-a", "title": "New", "exercises": [{"exercise": "burpee"}]}]}}],
     [(1, "EDIT-04.validate")]),
    ("rollback-after-three-good-ops", "strength", [S("/name", "Home Strength Plus"), ADD(EXS, PLANK),
                                                   S("/ui/accent", "green"), S(PROG + "/sessions_per_week", 0)],
     [(4, "EDIT-03.value")]),
    ("rollback-validate-at-op-two", "strength", [ADD(EXS, PLANK), RM(EXS, 0), S("/name", "Never applied")],
     [(2, "EDIT-04.validate")]),
]

# CAS-09: (name, start, answers patch, ops) -> the same canonical package by screens and by ops
CAS09 = [
    ("cas09-strength-name", "strength", {"name": "Home Strength Plus"}, [S("/name", "Home Strength Plus")]),
    ("cas09-strength-exercise-and-week", "strength", None, None),  # filled in below
    ("cas09-running-starters", "running", {"starters": ["Run today?"]},
     [{"op": "set_starters", "starters": ["Run today?"]}]),
    ("cas09-tutor-lesson", "tutor", None, None),
    ("cas09-garden-instructions", "garden", {"instructions": "Answer from my notes; say when they don't cover it.\n"},
     [S("instructions.md#", "Answer from my notes; say when they don't cover it.\n")]),
    ("cas09-dinners-recipe", "dinners", None, None),
    ("cas09-pages-tools", "pages", {"tools": {"reminders": {"max_per_week": 7}}},
     [S("/tools", {"reminders": {"max_per_week": 7}})]),
    ("cas09-practice-traits", "practice", None, None),
    ("cas09-intake-accent-and-notes", "intake", {"accent": "green", "license_notes": "Reviewed by the creator."},
     [S("/ui/accent", "green"), S("/license/notes", "Reviewed by the creator.")]),
]

# describe: (name, start, manifest patch | None, op, words) -- the words written by hand
DESCRIBE = [
    ("words-set-text", "strength", None, S("/name", "Home Strength Plus"),
     "Change 'Name' from 'Home Strength Basics' to 'Home Strength Plus'"),
    ("words-set-choice-labels", "strength", None, S("/ui/accent", "teal"), "Change 'Accent colour' from Indigo to Teal"),
    ("words-set-missing", STARTER, {"/license/notes": None}, S("/license/notes", "Mine"),
     "Set 'Who reviewed the content' to 'Mine'"),
    ("words-prescription", "strength", None, S(PROG + "/weeks/0/sessions/0/exercises/0",
                                               {"exercise": "chair-squat", "do": "4x6"}),
     "Change 'Weeks and sessions > week 1 > Full body A > chair-squat' from 2 \u00d7 8, rest 90 s to 4 \u00d7 6"),
    ("words-prescription-unparsed-quoted", "strength", None,
     S(PROG + "/weeks/0/sessions/0/exercises/0", {"exercise": "chair-squat", "do": "lots"}),
     "Change 'Weeks and sessions > week 1 > Full body A > chair-squat' from 2 \u00d7 8, rest 90 s to 'lots'"),
    ("words-deep-number", "strength", None, S(PROG + "/weeks/0/sessions/0/exercises/0/sets", 3),
     "Change 'Weeks and sessions > week 1 > Full body A > chair-squat > sets' from 2 to 3"),
    ("words-add-item", "tutor", None, ADD("/persona/traits", "playful"), "Add 'playful' to 'Tone, in a few words'"),
    ("words-add-exercise", "strength", None, ADD(EXS, PLANK), "Add 'Plank' to 'Exercise library'"),
    ("words-remove-item", "tutor", None, RM("/persona/traits", 0), "Remove 'patient' from 'Tone, in a few words'"),
    ("words-remove-out-of-range", "tutor", None, RM("/persona/traits", 9), "Remove item 10 from 'Tone, in a few words'"),
    ("words-set-file-lesson", "tutor", None, FILE("knowledge/notes.md", "x"),
     "Replace the text of lesson 'The musical alphabet'"),
    ("words-set-file-program", "strength", None, FILE("programs/program.json", "{}"),
     "Replace program 'Home strength, 3 weeks'"),
    ("words-set-file-content", "dinners", None, FILE("content/recipes.json", "{}"), "Replace the recipes file"),
    ("words-add-knowledge", "tutor", None, K("chords", "Triads", "x"), "Add lesson 'Triads'"),
    ("words-add-knowledge-page", "tutor",
     {"/materials": [{"id": "basics", "title": "Strength Basics", "kind": "pdf"}]},
     K("breathing", "Breathing", "x", {"material": "basics", "page": 12}),
     "Add lesson 'Breathing', from Strength Basics p. 12"),
    ("words-add-knowledge-pages", "tutor",
     {"/materials": [{"id": "basics", "title": "Strength Basics", "kind": "pdf"}]},
     K("breathing", "Breathing", "x", {"material": "basics", "page": 12, "to": 14}),
     "Add lesson 'Breathing', from Strength Basics pp. 12\u201314"),
    ("words-add-knowledge-minute", "tutor",
     {"/materials": [{"id": "class", "title": "Live class", "kind": "captions"}]},
     K("warm-up", "Warm-up", "x", {"material": "class", "at": 185}), "Add lesson 'Warm-up', from Live class at 3:05"),
    ("words-add-knowledge-hour", "tutor",
     {"/materials": [{"id": "class", "title": "Live class", "kind": "captions"}]},
     K("cool-down", "Cool-down", "x", {"material": "class", "at": 3725}),
     "Add lesson 'Cool-down', from Live class at 1:02:05"),
    ("words-add-knowledge-row", "tutor", {"/materials": [{"id": "sheet", "title": "Drills", "kind": "sheet"}]},
     K("drill-4", "Drill 4", "x", {"material": "sheet", "row": 4}), "Add lesson 'Drill 4', from Drills row 4"),
    ("words-add-knowledge-section", "tutor", {"/materials": [{"id": "notes", "title": "Notes", "kind": "text"}]},
     K("modes", "Modes", "x", {"material": "notes", "section": "Modes"}),
     "Add lesson 'Modes', from Notes section 'Modes'"),
    ("words-add-knowledge-undeclared", "tutor", None, K("x", "X", "x", {"material": "book", "page": 1}),
     "Add lesson 'X', from 'book' p. 1"),
    ("words-remove-knowledge", "tutor", None, {"op": "remove_knowledge", "id": "intervals"},
     "Remove lesson 'Intervals'"),
    ("words-program-week", "strength", None, {"op": "add_program_week", "program": "program", "week": WEEK4},
     "Add week 4 to program 'Home strength, 3 weeks' with 1 session"),
    ("words-recipe", "dinners", None, {"op": "add_recipe", "recipe": RECIPE}, "Add recipe 'Three-bean chili'"),
    ("words-starters", "pages", None, {"op": "set_starters", "starters": ["A", "B"]},
     "Change the conversation starters to 'A', 'B'"),
    ("words-starters-none", "pages", None, {"op": "set_starters", "starters": []}, "Remove every conversation starter"),
    ("words-quote-escaped", "garden", None, S("/name", "It's \\ fine"),
     "Change 'Name' from 'Balcony Garden Answers' to 'It\\'s \\\\ fine'"),
    ("words-value-trimmed-80", "garden", None, S("/summary", "a" * 100),
     "Change 'One-line summary' from 'Answers about growing herbs and tomatoes on a small balcony, from one "
     "gardener\\'\u2026' to '" + "a" * 79 + "\u2026'"),
    ("words-bidi-shown-as-replacement", "garden", None, S("/name", "abc\u202edef"),
     "Change 'Name' from 'Balcony Garden Answers' to 'abc\ufffddef'"),
    ("words-newlines-become-spaces", "garden", None, S("/persona/display_name", "two\nlines\t here"),
     "Change 'What the agent is called in chat' from 'Guide' to 'two lines here'"),
    ("words-astral-counted-as-one", "garden", None, S("/name", "\U0001D11E" * 90),
     "Change 'Name' from 'Balcony Garden Answers' to '" + "\U0001D11E" * 79 + "\u2026'"),
    ("words-unknown-pointer-quoted", "garden", None, S("/limits/x", 1), "Set '/limits/x' to 1"),
    ("words-unknown-op", "garden", None, {"op": "publish"}, "Unknown change"),
    ("words-sentence-capped-200", "pages", None, {"op": "set_starters", "starters": ["s" * 80, "t" * 80, "u" * 80]},
     ("Change the conversation starters to '" + "s" * 80 + "', '" + "t" * 80 + "', '")[:199] + "\u2026"),
]


def _fill_cas09(pk: dict) -> list:
    out = []
    for name, start, patch, ops in CAS09:
        if name == "cas09-strength-exercise-and-week":
            ans = T.load_example("program-coach", "examples/strength.answers.json")
            patch = {"exercises": ans["exercises"] + [PLANK],
                     "weeks": ans["weeks"] + [{"week": 4, "sessions": [{"id": "w4-a", "title": "Core", "exercises": [
                         {"exercise": "plank", "do": "3x30 seconds"}]}]}]}
            ops = [ADD(EXS, PLANK), {"op": "add_program_week", "program": "program", "week": {
                "sessions": [{"id": "w4-a", "title": "Core", "exercises": [{"exercise": "plank",
                                                                             "do": "3x30 seconds"}]}]}}]
        elif name == "cas09-tutor-lesson":
            ans = T.load_example("tutor", "examples/music-theory.answers.json")
            patch = {"materials": ans["materials"] + [{"id": "chords", "title": "Triads",
                                                       "text": "A triad stacks two thirds.\n",
                                                       "redistributable": False}]}
            ops = [K("chords", "Triads", "A triad stacks two thirds.\n")]
        elif name == "cas09-dinners-recipe":
            ans = T.load_example("planner", "examples/weeknight-dinners.answers.json")
            patch = {"recipes": ans["recipes"] + [RECIPE]}
            ops = [{"op": "add_recipe", "recipe": RECIPE}]
        elif name == "cas09-practice-traits":
            ans = T.load_example("tracker-reviewer", "examples/practice-log.answers.json")
            patch = {"traits": ans["traits"][1:] + ["kind"]}
            ops = [RM("/persona/traits", 0), ADD("/persona/traits", "kind")]
        out.append((name, start, patch, ops))
    return out


def _rules(refusals: list[dict]) -> list[dict]:
    return [{"op": r["op"], "rule": r["rule"], "causes": r["causes"]} for r in refusals]


def doc() -> dict:
    pk = packages()
    cases: list[dict] = []
    for name, start, ops, want in APPLY:
        job = pk[start]["job"]
        t = T.load(job) if job else None
        pkg = pk[start]["package"]
        got = E.run(pkg, ops, t)
        if isinstance(want, int):
            if got["applied"] != want or got["refusals"]:
                raise AssertionError(f"edit-ops vector {name}: want {want} applied, got {got}")
        else:
            have = [(r["op"], r["rule"]) for r in got["refusals"]]
            if got["applied"] != 0 or have != want or sha(got["package"]) != sha(pkg):
                raise AssertionError(f"edit-ops vector {name}: want {want}, got {got['refusals']}")
        expect: dict = {"applied": got["applied"], "problems": _rules(got["refusals"])}
        pre = not got["refusals"] or not any(r["rule"] in ("EDIT-01.pointer", "EDIT-02.op", "EDIT-02.count")
                                             for r in got["refusals"])
        if pre:
            expect["words"] = E.plan_words(pkg, ops, t)
        if got["applied"]:
            expect["packageSha256"] = sha(got["package"])
            expect["diff"] = E.diff(pkg, got["package"])
        cases.append({"name": name, "kind": "apply", "start": start, "ops": ops, "expect": expect})
    for name, start, patch, ops in _fill_cas09(pk):
        job, ex = EXAMPLES[start]
        t = T.load(job)
        answers = {**T.load_example(job, f"examples/{ex}.answers.json"), **patch}
        by_screens = T.apply(t, answers)
        got = E.run(pk[start]["package"], ops, t)
        if got["refusals"] or T.canonical(got["package"]) != T.canonical(by_screens):
            raise AssertionError(f"edit-ops vector {name}: ops and screens differ: {got['refusals']}")
        cases.append({"name": name, "kind": "cas09", "start": start, "answers": patch, "ops": ops,
                      "expect": {"packageSha256": sha(by_screens)}})
    for name, start, patch, op, words in DESCRIBE:
        job = pk[start]["job"]
        pkg = copy.deepcopy(pk[start]["package"])
        for ptr, v in (patch or {}).items():
            toks = T.parse_pointer(ptr)
            if v is None:
                T.ptr_remove(pkg["manifest"], toks)
            else:
                T.ptr_set(pkg["manifest"], toks, v)
        got = E.describe(op, T.load(job) if job else None, pkg)
        if got != words or len(got) > E.MAX_WORDS:
            raise AssertionError(f"edit-ops describe vector {name}: want {words!r}, got {got!r}")
        case = {"name": name, "kind": "describe", "start": start, "op": op, "expect": {"words": words}}
        if patch:
            case["patch"] = patch
        cases.append(case)
    names = [c["name"] for c in cases]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate edit-ops vector names")
    return {"format": FORMAT, "spec": "spec/edit-ops.md", "version": E.VERSION, "maxOps": E.MAX_OPS,
            "never": list(E.NEVER), "packages": pk, "cases": cases}
