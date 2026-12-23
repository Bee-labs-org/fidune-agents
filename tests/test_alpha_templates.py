"""Alpha templates (Dat 2026-12-23, alpha only; spec/templates.md "Alpha templates"): templates-alpha/ holds templates
that only an environment whose money review gate is open may offer (cloud alpha opens it in its
runtime/review-gates.alpha.json; this repo's spec/review-gates.json keeps money closed). The TPL rules take that
environment's gates (`lint(template, gates)`, `package_problems`/`apply(..., gates)`, `lint-template --gates FILE`);
without them every rule is as before. The money template's example builds a package that validates, fits, passes its
scenarios (the money boundary and distress notices too) and the submit gates with money open, and is refused by them
with money closed."""

import contextlib
import copy
import io
import json
import unittest
from pathlib import Path

from fidune_agents import gates as G, package as pkgmod, scenarios, templates as T, template_lint
from fidune_agents.bundle import make_bundle
from fidune_agents.cli import main
from fidune_agents.fit import fit

ROOT = Path(__file__).resolve().parent.parent
ALPHA = ROOT / "templates-alpha"
OPEN_FILE = ROOT / "tests" / "fixtures" / "review-gates-money-open.json"
OPEN = G.parse(OPEN_FILE.read_text(encoding="utf-8"))
REPO = G.parse((ROOT / "spec" / "review-gates.json").read_text(encoding="utf-8"))


def money_template() -> dict:
    return json.loads((ALPHA / "money-coach" / "template.json").read_text(encoding="utf-8"))


def money_answers() -> dict:
    return json.loads((ALPHA / "money-coach" / "examples" / "weekly-budget.answers.json").read_text(encoding="utf-8"))


def rules(errors) -> set[str]:
    return {e[1:e.index("]")] for e in errors}


def cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(list(argv))
    return code, out.getvalue()


class Fixture(unittest.TestCase):
    def test_the_fixture_is_the_repo_gates_with_only_money_opened(self):
        self.assertEqual(json.loads(OPEN_FILE.read_text(encoding="utf-8"))["format"], "fidune.review-gates.v1")
        self.assertIs(REPO["money"], False, "this repo keeps money closed")
        self.assertEqual({**REPO, "money": True}, OPEN)

    def test_money_open_only_on_exactly_true(self):
        self.assertTrue(T.money_open(OPEN))
        for g in (None, {}, REPO, {"money": "true"}, {"money": 1}, {"tools": {"money": True}}, []):
            self.assertFalse(T.money_open(g), g)


class Lint(unittest.TestCase):
    def test_the_money_template_is_refused_by_default_and_by_the_repo_gates(self):
        for g in (None, REPO):
            self.assertEqual(rules(template_lint.lint(money_template(), g)), {"TPL-03.money"}, g)

    def test_the_money_template_lints_clean_with_money_open(self):
        self.assertEqual(template_lint.lint(money_template(), OPEN), [])

    def test_the_category_stays_a_closed_choice_with_money_open(self):
        t = money_template()
        cat = next(f for f in t["fields"] if f["id"] == "category")
        cat["kind"] = "text"
        del cat["options"]
        self.assertIn("[TPL-03.money] fields.category: the category is a choice from a closed list",
                      template_lint.lint(t, OPEN))

    def test_money_open_changes_nothing_else(self):
        # Every other rule still holds with money open: a floor target is still refused.
        t = money_template()
        t["fields"].append({"id": "x", "label": "X", "kind": "text", "target": {"file": "agent.json", "pointer": "/safety/rules"}})
        t["screens"][0]["fields"].append("x")
        self.assertEqual(rules(template_lint.lint(t, OPEN)), {"TPL-01.target"})
        # The seven jobs lint the same with money open as without.
        for job in T.JOBS:
            self.assertEqual(template_lint.lint(T.load(job), OPEN), template_lint.lint(T.load(job)), job)

    def test_alpha_templates_use_a_known_job_and_are_not_in_the_picker_folder(self):
        for d in sorted(p for p in ALPHA.iterdir() if p.is_dir()):
            t = json.loads((d / "template.json").read_text(encoding="utf-8"))
            self.assertIn(t["job"], T.JOBS, d.name)
            self.assertNotEqual(d.name, t["job"], "an alpha template never shadows templates/<job>")
            self.assertFalse((ROOT / "templates" / d.name).exists(), d.name)
            for ex in t["examples"]:
                self.assertTrue((d / ex).is_file(), ex)


class Apply(unittest.TestCase):
    def test_apply_refuses_money_by_default_and_builds_it_with_money_open(self):
        t, ans = money_template(), money_answers()
        with self.assertRaises(T.AnswerError) as e:
            T.apply(t, ans)
        self.assertEqual(rules(e.exception.errors), {"TPL-02.rest"})
        with self.assertRaises(T.AnswerError):
            T.apply_json(t, json.dumps(ans))
        pkg = T.apply(t, ans, OPEN)
        self.assertEqual(T.apply_json(t, json.dumps(ans), OPEN), pkg)
        self.assertEqual((pkg["manifest"]["category"], pkg["manifest"]["safety"]["profile"]), ("money", "money"))
        self.assertEqual(T.package_problems(t, pkg, OPEN), [])
        self.assertEqual(T.package_problems(t, pkg), ["[TPL-02.rest] category: money is closed (spec/review-gates.json)"])

    def test_the_example_validates_fits_passes_its_scenarios_and_the_submit_gates_with_money_open(self):
        pkg = T.apply(money_template(), money_answers(), OPEN)
        loaded = pkgmod.build(pkg["manifest"], pkgmod._bundle_reader(pkg["files"]), pii=True)
        self.assertEqual(fit(loaded)["errors"], [])
        results = scenarios.run_file(loaded)
        self.assertGreaterEqual(len(results), 12)
        self.assertEqual([r["id"] for r in results if not r["passed"]], [])
        self.assertEqual(scenarios.missing_required(loaded), [], "money-boundary and money-distress are covered")
        make_bundle(loaded)
        self.assertEqual(G.problems(loaded.manifest, OPEN), [])
        self.assertEqual([r for r, _ in G.problems(loaded.manifest, REPO)], ["SCA-08.gate"])

    def test_round_trip(self):
        t = money_template()
        pkg = T.apply(t, money_answers(), OPEN)
        back = T.extract(t, pkg)
        self.assertNotIn(T.REST, back)
        self.assertEqual(T.apply(t, back, OPEN), pkg)

    def test_the_money_template_never_offers_another_category(self):
        t = money_template()
        ans = {**money_answers(), "category": "learning"}
        with self.assertRaises(T.AnswerError) as e:
            T.apply(t, ans, OPEN)
        self.assertEqual(rules(e.exception.errors), {"TPL-02.choice"})

    def test_a_job_template_with_money_open_still_refuses_money_it_does_not_offer(self):
        t = T.load("tracker-reviewer")
        ans = T.load_example("tracker-reviewer", "examples/practice-log.answers.json")
        with self.assertRaises(T.AnswerError) as e:
            T.apply(t, {**ans, "category": "money"}, OPEN)
        self.assertEqual(rules(e.exception.errors), {"TPL-02.choice"})
        self.assertEqual(T.apply(t, ans, OPEN), T.apply(t, ans))


class Cli(unittest.TestCase):
    PATH = str(ALPHA / "money-coach" / "template.json")

    def test_lint_template_without_gates_is_unchanged(self):
        code, out = cli("lint-template", self.PATH)
        self.assertEqual(code, 1)
        self.assertIn("[TPL-03.money]", out)

    def test_lint_template_with_the_open_gates(self):
        self.assertEqual(cli("lint-template", "--gates", str(OPEN_FILE), self.PATH), (0, f"OK  {self.PATH}\n"))

    def test_lint_template_refuses_a_gates_file_that_is_not_one(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("missing.json", None), ("bad.json", "{"), ("other.json", json.dumps({"format": "x", "gates": {"money": True}})),
                               ("nogates.json", json.dumps({"format": "fidune.review-gates.v1"}))):
                p = Path(d) / name
                if text is not None:
                    p.write_text(text, encoding="utf-8")
                self.assertEqual(cli("lint-template", "--gates", str(p), self.PATH)[0], 2, name)


    # Dat 2026-12-23: from-template and submit take --gates too (from-template also --template FILE); defaults unchanged.
    def _made(self, d: str, *extra: str) -> tuple[int, str, Path]:
        answers = Path(d) / "answers.json"
        answers.write_text(json.dumps(money_answers()), encoding="utf-8")
        out = Path(d) / "pkg"
        code, text = cli("from-template", "tracker-reviewer", str(answers), "--template", self.PATH, "--out", str(out), *extra)
        return code, text, out

    def test_from_template_and_submit_with_the_open_gates(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            code, text, out = self._made(d, "--gates", str(OPEN_FILE))
            self.assertEqual(code, 0, text)
            self.assertEqual(json.loads((out / "agent.json").read_text(encoding="utf-8"))["category"], "money")
            code, text = cli("submit", str(out), "--gates", str(OPEN_FILE))
            self.assertEqual(code, 0, text)
            self.assertTrue(text.startswith("READY") or "\nREADY" in text, text)
            # The same package without --gates: the repo's gates refuse it at submit (money closed).
            code, text = cli("submit", str(out))
            self.assertEqual(code, 1)
            self.assertIn("SCA-08.gate", text)

    def test_from_template_without_gates_refuses_the_money_template(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            code, text, out = self._made(d)
            self.assertEqual(code, 1)
            self.assertIn("[TPL-03.money]", text)
            self.assertFalse(out.exists())

    def test_from_template_refuses_a_template_of_another_job_and_bad_gates_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            answers = Path(d) / "a.json"
            answers.write_text(json.dumps(money_answers()), encoding="utf-8")
            self.assertEqual(cli("from-template", "planner", str(answers), "--template", self.PATH, "--gates", str(OPEN_FILE),
                                 "--out", str(Path(d) / "x"))[0], 2)
            bad = Path(d) / "bad.json"
            bad.write_text("{", encoding="utf-8")
            self.assertEqual(self._made(d, "--gates", str(bad))[0], 2)
            self.assertEqual(cli("submit", str(Path(d) / "x"), "--gates", str(bad))[0], 2)


if __name__ == "__main__":
    unittest.main()
