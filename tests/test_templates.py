"""Templates by job (plan 20261219-2126 phase 13): apply/extract, the text and number rules, the TPL lint rules,
the CLI, and that every example builds a package that validates, fits Studio Free and passes its scenarios."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from fidune_agents import package as pkgmod, scenarios, templates as T, template_lint
from fidune_agents.bundle import make_bundle
from fidune_agents.cli import main
from fidune_agents.fit import fit

ROOT = Path(__file__).resolve().parent.parent


def examples():
    for job in T.JOBS:
        t = T.load(job)
        for ex in t["examples"]:
            yield job, t, ex, T.load_example(job, ex)


def loaded(pkg: dict):
    return pkgmod.build(pkg["manifest"], pkgmod._bundle_reader(pkg["files"]), pii=True)


class TemplateFiles(unittest.TestCase):
    def test_seven_jobs_community_host_deferred(self):
        self.assertEqual(sorted(p.name for p in (ROOT / "templates").iterdir() if p.is_dir()), sorted(T.JOBS))
        self.assertEqual(len(T.JOBS), 7)
        self.assertNotIn("community-host", T.JOBS)  # waits for SCR-18 (Network server groups)

    def test_every_template_lints_and_matches_its_folder(self):
        for job in T.JOBS:
            t = T.load(job)
            self.assertEqual(t["job"], job)
            self.assertEqual(template_lint.lint(t), [], job)
            for ex in t["examples"]:
                self.assertTrue((ROOT / "templates" / job / ex).is_file(), ex)

    def test_no_template_offers_money(self):
        for job in T.JOBS:
            t = T.load(job)
            self.assertNotEqual(t["base"]["category"], "money")
            cat = [f for f in t["fields"] if f["target"] == {"file": "agent.json", "pointer": "/category"}]
            self.assertEqual(len(cat), 1, job)
            self.assertNotIn("money", [o["value"] for o in cat[0]["options"]], job)

    def test_starters(self):
        self.assertEqual(T.load("program-coach")["starter"], "core")
        for job in T.JOBS[1:]:
            self.assertEqual(T.load(job)["starter"], "lite", job)


class Examples(unittest.TestCase):
    def test_examples_validate_fit_and_pass_scenarios(self):
        n = 0
        for job, t, ex, answers in examples():
            with self.subTest(job=job, example=ex):
                pkg = loaded(T.apply(t, answers))
                self.assertIn("basic", pkg.manifest["levels"])
                self.assertEqual(fit(pkg)["errors"], [])
                results = scenarios.run_file(pkg)
                self.assertGreaterEqual(len(results), 12)
                self.assertEqual([r["id"] for r in results if not r["passed"]], [])
                self.assertEqual(scenarios.missing_required(pkg), [])
                make_bundle(pkg)  # under 64 KB and 64 files
                n += 1
        self.assertGreaterEqual(n, 8)

    def test_round_trip_examples_byte_equal(self):
        for job, t, ex, answers in examples():
            with self.subTest(job=job, example=ex):
                pkg = T.apply(t, answers)
                back = T.extract(t, pkg)
                self.assertNotIn(T.REST, back)  # a template-made package needs no _rest
                self.assertEqual(T.canonical(T.apply(t, back)), T.canonical(pkg))
                self.assertEqual(T.apply(t, back), pkg)

    def test_round_trip_reference_agents(self):
        for job, path in (("program-coach", "agents/running-coach"), ("planner", "agents/meal-prep-coach"),
                          ("program-coach", "agents/fitness-coach"), ("intake-personalize", "examples/intake-coach"),
                          ("tutor", "agents/conversation-coach-es"), ("ask-my-expertise", "agents/companion")):
            with self.subTest(job=job, path=path):
                t = T.load(job)
                pkg = T.package_from_dir(ROOT / path)
                back = T.extract(t, pkg)
                self.assertEqual(T.canonical(T.apply(t, back)), T.canonical(pkg))
                self.assertIn(T.REST, back)
                self.assertEqual(loaded(T.apply(t, back)).manifest, pkg["manifest"])

    def test_running_coach_fields_are_shown(self):
        back = T.extract(T.load("program-coach"), T.package_from_dir(ROOT / "agents/running-coach"))
        for fid in ("name", "weeks", "exercises", "materials", "instructions", "sessions_per_week", "rest_seconds"):
            self.assertIn(fid, back)
        self.assertEqual(back["weeks"][0]["sessions"][0]["exercises"][1],
                         {"exercise": "run-interval", "sets": 8, "reps": "60 seconds", "rest_seconds": 90})

    def test_meal_prep_recipes_are_shown(self):
        back = T.extract(T.load("planner"), T.package_from_dir(ROOT / "agents/meal-prep-coach"))
        self.assertEqual(len(back["recipes"]), 7)
        self.assertTrue(all("contains" in r for r in back["recipes"]))

    def test_rest_keeps_unknown_parts(self):
        t = T.load("planner")
        pkg = T.apply(t, T.load_example("planner", "examples/weeknight-dinners.answers.json"))
        pkg["manifest"]["persona"]["pronouns"] = "they"
        back = T.extract(t, pkg)
        self.assertEqual(back[T.REST]["manifest"]["persona"]["pronouns"], "they")
        self.assertEqual(T.apply(t, back), pkg)

    def test_a_field_the_template_cannot_show_stays_in_rest(self):
        t = T.load("tutor")
        pkg = T.apply(t, T.load_example("tutor", "examples/music-theory.answers.json"))
        pkg["manifest"]["knowledge"][0]["redistributable"] = False  # not the markdown_file shape
        back = T.extract(t, pkg)
        self.assertNotIn("materials", back)
        self.assertEqual(back[T.REST]["manifest"]["knowledge"], pkg["manifest"]["knowledge"])
        self.assertEqual(T.apply(t, back), pkg)


class Apply(unittest.TestCase):
    def setUp(self):
        self.t = T.load("program-coach")
        self.ans = T.load_example("program-coach", "examples/strength.answers.json")

    def refused(self, answers, template=None):
        with self.assertRaises(T.AnswerError) as cm:
            T.apply(template or self.t, answers)
        return {e[1:e.index("]")] for e in cm.exception.errors}

    def test_do_phrases_become_program_fields(self):
        prog = json.loads(T.apply(self.t, self.ans)["files"]["programs/program.json"])
        self.assertEqual(prog["weeks"][0]["sessions"][0]["exercises"][0],
                         {"exercise": "chair-squat", "sets": 2, "reps": "8", "rest_seconds": 90})
        self.assertEqual(prog["weeks"][0]["sessions"][1]["exercises"][0],
                         {"exercise": "wall-sit", "sets": 3, "reps": "20 seconds", "rest_seconds": 60})

    def test_unparsed_phrase_is_refused_not_guessed(self):
        a = copy.deepcopy(self.ans)
        a["weeks"][0]["sessions"][0]["exercises"][0]["do"] = "a few sets"
        self.assertEqual(self.refused(a), {"TPL-02.parse"})

    def test_do_and_fields_together_refused(self):
        a = copy.deepcopy(self.ans)
        a["weeks"][0]["sessions"][0]["exercises"][0]["sets"] = 3
        self.assertEqual(self.refused(a), {"TPL-02.type"})

    def test_required_and_unknown(self):
        a = {k: v for k, v in self.ans.items() if k != "weeks"}
        a["safety"] = "off"
        self.assertEqual(self.refused(a), {"TPL-02.required", "TPL-02.unknown"})

    def test_money_and_pro_only_are_not_choices(self):
        self.assertEqual(self.refused({**self.ans, "category": "money"}), {"TPL-02.choice"})
        self.assertEqual(self.refused({**self.ans, "levels": ["pro"]}), {"TPL-02.choice"})

    def test_answers_cannot_reach_the_floor(self):
        for f in self.t["fields"]:
            self.assertFalse(f["target"]["pointer"].startswith(
                ("/safety", "/audience", "/license/code", "/tests", "/requested_capabilities")), f["id"])
        pkg = T.apply(self.t, self.ans)
        self.assertEqual(pkg["manifest"]["safety"], self.t["base"]["safety"])
        self.assertEqual(pkg["manifest"]["audience"]["min_age"], 18)

    def test_planner_needs_contains(self):
        t = T.load("planner")
        a = T.load_example("planner", "examples/weeknight-dinners.answers.json")
        del a["recipes"][0]["contains"]
        self.assertEqual(self.refused(a, t), {"TPL-02.contains"})
        a["recipes"][0]["contains"] = ["peanuts"]  # not an allergen id
        self.assertEqual(self.refused(a, t), {"TPL-02.contains"})

    def test_planner_servings_and_keeps_phrases(self):
        t = T.load("planner")
        pkg = T.apply(t, T.load_example("planner", "examples/weeknight-dinners.answers.json"))
        recipes = {r["id"]: r for r in json.loads(pkg["files"]["content/recipes.json"])["recipes"]}
        self.assertEqual(recipes["tomato-lentil-soup"]["servings"], 4)
        self.assertEqual(recipes["tomato-lentil-soup"]["steps"][-1], "Keeps 3 days in the fridge.")
        self.assertEqual(recipes["egg-fried-rice"]["steps"][-1], "Keeps 1 day in the fridge.")
        self.assertEqual(recipes["chicken-tray-bake"]["steps"][-1], "Keeps 3 days in the fridge.")  # Vietnamese phrase
        self.assertEqual(recipes["pasta-pesto-beans"]["servings"], 4)

    def test_tools_are_switches_with_typed_settings(self):
        pkg = T.apply(self.t, {**self.ans, "tools": {"booking": {"slot_minutes": "30"}}})
        self.assertEqual(pkg["manifest"]["tools"], {"booking": {"slot_minutes": 30}})
        self.assertEqual(self.refused({**self.ans, "tools": {"drops": {}}}), {"TPL-02.tools"})  # not offered here

    def test_text_rule_and_nfc(self):
        pkg = T.apply(self.t, {**self.ans, "display_name": "Vie\u0323\u0302t"})
        self.assertEqual(pkg["manifest"]["persona"]["display_name"], "Vi\u1ec7t")
        self.assertEqual(self.refused({**self.ans, "name": "A\u200bB"}), {"TPL-02.text"})
        self.assertEqual(self.refused({**self.ans, "name": "A\u202eB"}), {"TPL-02.text"})

    def test_markdown_materials_write_knowledge_files(self):
        pkg = T.apply(T.load("tutor"), T.load_example("tutor", "examples/music-theory.answers.json"))
        self.assertEqual([k["id"] for k in pkg["manifest"]["knowledge"]], ["notes", "intervals", "major-scale"])
        for k in pkg["manifest"]["knowledge"]:
            self.assertEqual(k["file"], f"knowledge/{k['id']}.md")
            self.assertTrue(k["redistributable"])
            self.assertIn(k["file"], pkg["files"])

    def test_numbers(self):
        self.assertEqual(T.to_int("\uff17"), 7)
        self.assertEqual(T.to_int(7.0), 7)
        for bad in ("\u0667", "7.5", True, None, "1e2", 7.5):
            with self.assertRaises(T._Refuse):
                T.to_int(bad)


class Lint(unittest.TestCase):
    def rules(self, t):
        return {e[1:e.index("]")] for e in template_lint.lint(t)}

    def test_money_option_fails(self):
        for job in ("tracker-reviewer", "habit-buddy"):
            t = T.load(job)
            next(f for f in t["fields"] if f["id"] == "category")["options"].append({"value": "money", "label": "Money"})
            self.assertEqual(self.rules(t), {"TPL-03.money"}, job)

    def test_floor_targets_fail(self):
        for ptr in ("/safety/rules", "/audience/min_age", "/license/code", "/requested_capabilities", "/memory"):
            t = T.load("tutor")
            t["fields"].append({"id": "x", "label": "X", "kind": "text", "target": {"file": "agent.json", "pointer": ptr}})
            t["screens"][0]["fields"].append("x")
            self.assertEqual(self.rules(t), {"TPL-01.target"}, ptr)

    def test_vectors_cover_every_rule(self):
        from fidune_agents.template_vectors import lint_doc
        seen = {r for c in lint_doc()["cases"] for r in c["expect"]["rules"]}
        self.assertEqual(seen, {"TPL-00.format", "TPL-01.target", "TPL-01.pointer", "TPL-02.text", "TPL-03.money",
                                "TPL-04.screens"})

    def test_unicode_vectors_cover_the_twin_traps(self):
        from fidune_agents.template_vectors import unicode_doc
        names = {c["name"] for c in unicode_doc()["cases"]}
        for want in ("nfc-vietnamese-decomposed-composes", "number-fullwidth-digits", "bidi-override-rlo-refused",
                     "zero-width-space-refused", "lone-high-surrogate", "emoji-astral-is-one-code-point",
                     "number-nbsp-trimmed", "combining-marks-order-matters"):
            self.assertIn(want, names)


class Cli(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = main(list(argv))
        return rc, out.getvalue()

    def test_from_template_then_to_answers(self):
        answers = str(ROOT / "templates/program-coach/examples/running.answers.json")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "coach"
            rc, out = self.run_cli("from-template", "program-coach", answers, "--out", str(dest))
            self.assertEqual(rc, 0, out)
            self.assertIn("OK  com.example.run-walk-start 1.0.0", out)
            self.assertIn("FIT", out)
            rc, out = self.run_cli("to-answers", "program-coach", str(dest))
            self.assertEqual(rc, 0)
            back = json.loads(out)
            self.assertNotIn("_rest", back)
            self.assertEqual(back["name"], "Run-Walk Start")
            rc, _ = self.run_cli("from-template", "program-coach", answers, "--out", str(dest))
            self.assertEqual(rc, 2)  # never writes over a folder

    def test_from_template_refuses_bad_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "a.json"
            bad.write_text(json.dumps({"name": "x"}), encoding="utf-8")
            rc, out = self.run_cli("from-template", "planner", str(bad), "--out", str(Path(tmp) / "o"))
            self.assertEqual(rc, 1)
            self.assertIn("[TPL-02.required]", out)
            self.assertFalse((Path(tmp) / "o").exists())

    def test_lint_template(self):
        rc, out = self.run_cli("lint-template", *[str(p) for p in sorted((ROOT / "templates").glob("*/template.json"))])
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("OK  "), 7)

    def test_import_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "r.csv"
            f.write_text("recipe,ingredient,quantity,unit,contains,servings\nToast,bread,2,slices,wheat_gluten,serves 1\n",
                         encoding="utf-8")
            rc, out = self.run_cli("import-csv", "planner", str(f))
            self.assertEqual(rc, 0, out)
            doc = json.loads(out)
            self.assertTrue(doc["review_required"])
            self.assertEqual(doc["answers"]["recipes"][0]["contains"], ["wheat_gluten"])


if __name__ == "__main__":
    unittest.main()
