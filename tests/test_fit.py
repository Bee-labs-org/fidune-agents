"""`fit` (plan 20261216-2220, agents A1): does a package fit Studio Free, the on-device model in the app?
Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fidune_agents import cli, fit, package
from fidune_agents.passages import est_tokens

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
WAVE_1 = ["running-coach", "pilates-coach", "meal-prep-coach", "interview-coach"]  # BRD-STU SCA-02..05 (plan 20261219-2126 D-5)
PACKAGES = [AGENTS / "companion", AGENTS / "companion-partner", AGENTS / "diet-coach", AGENTS / "fitness-coach",
            ROOT / "examples" / "intake-coach", ROOT / "examples" / "one-file-agent.json",
            ROOT / "examples" / "study-buddy.md", *(AGENTS / n for n in WAVE_1)]


def rule_ids(lines):
    return {x[1:x.index("]")] for x in lines}


class EveryPackageFits(unittest.TestCase):
    def test_reference_agents_and_examples_fit(self):
        for path in PACKAGES:
            out = fit.fit(package.load(path))
            self.assertEqual(out["errors"], [], path.name)
            self.assertLessEqual(out["prefix"]["worst"]["total"], fit.prefix_budget(package.load(path)), path.name)

    def test_reference_agents_keep_ten_percent_headroom(self):
        for name in ("companion", "companion-partner", "diet-coach", "fitness-coach", *WAVE_1):
            pkg = package.load(AGENTS / name)
            out = fit.fit(pkg)
            self.assertLessEqual(out["prefix"]["worst"]["total"], fit.prefix_budget(pkg) * 0.9, name)
            if out["worst_step"]:
                self.assertLessEqual(out["worst_step"]["tokens"], fit.STEP_BUDGET * 0.9, name)

    def test_budgets_per_profile(self):
        self.assertEqual(fit.PREFIX_BUDGET, {"lite": 1400, "core": 1000})
        self.assertEqual(fit.prefix_budget(package.load(AGENTS / "diet-coach")), 1400)
        self.assertEqual(fit.prefix_budget(package.load(AGENTS / "fitness-coach")), 1000)

    def test_core_steps_fit_every_session(self):
        pkg = package.load(AGENTS / "fitness-coach")
        for pid, prog in pkg.programs.items():
            for w in prog["weeks"]:
                for s in w["sessions"]:
                    n, _ = fit.worst_step(pkg, pid, w["week"], s["id"])
                    self.assertLessEqual(n, fit.STEP_BUDGET, (w["week"], s["id"]))

    def test_reference_levels_and_versions(self):
        # W7 G6-04: every agent but companion-partner got its SDS-15 `sample`, one patch version each (conversation
        # coach 1.0.1 was its STU-13 copy fix, meal-prep 1.0.1 its D-106 change). Alpha 2026-12-22: diet 1.0.3,
        # interview 1.0.1 and conversation 1.0.2 were withdrawn on the alpha plane (409 exists), so each got one more
        # patch bump with no content change.
        # SAG-15 (2026-12-24, schema revision 6): every agent declares `languages`, one more patch bump each.
        want = {"companion": "1.0.3", "companion-partner": "1.0.2", "diet-coach": "1.0.5", "fitness-coach": "1.0.3",
                "running-coach": "1.0.2", "pilates-coach": "1.0.2", "interview-coach": "1.0.3",
                "conversation-coach-es": "1.0.4", "meal-prep-coach": "1.0.3"}
        for name, version in want.items():
            m = package.load(AGENTS / name).manifest
            self.assertEqual(m["levels"], ["basic", "pro"], name)
            self.assertEqual(m["version"], version, name)


class Errors(unittest.TestCase):
    def test_levels_without_basic(self):
        pkg = package.load(AGENTS / "companion")
        pkg.manifest["levels"] = ["pro"]
        self.assertIn("fit.levels", rule_ids(fit.fit(pkg)["errors"]))

    def test_absent_levels_is_basic(self):
        pkg = package.load(ROOT / "examples" / "study-buddy.md")
        self.assertNotIn("levels", pkg.manifest)
        self.assertEqual(fit.levels(pkg.manifest), ["basic"])
        self.assertEqual(fit.fit(pkg)["errors"], [])

    def test_long_instructions_fail_the_prefix(self):
        pkg = package.load(AGENTS / "companion")
        pkg.instructions += "\n" + "Be kind and curious. " * 200
        self.assertEqual(rule_ids(fit.fit(pkg)["errors"]), {"fit.prefix"})

    def test_core_prefix_limit_is_1000(self):
        pkg = package.load(AGENTS / "fitness-coach")
        pkg.instructions += "\n" + "x" * 400   # about 1,034 tokens: over Core's 1,000, under Lite's 1,400
        out = fit.fit(pkg)
        self.assertEqual(rule_ids(out["errors"]), {"fit.prefix"})
        self.assertLess(out["prefix"]["worst"]["total"], fit.PREFIX_BUDGET["lite"])

    def test_long_cues_fail_a_core_step(self):
        pkg = package.load(AGENTS / "fitness-coach")
        pkg.exercises["dead-bug"]["cues"] = "Move slowly and breathe. " * 60
        errs = fit.fit(pkg)["errors"]
        self.assertEqual(rule_ids(errs), {"fit.step"})
        self.assertTrue(any("w1-b" in e for e in errs), errs)   # dead bug is in w1-b, w3-b and is plank's alternative

    def test_long_passage_is_a_notice_not_an_error(self):
        pkg = package.load(AGENTS / "companion")
        pkg.knowledge.append({"id": "long", "title": "Long", "text": "ắ" * 700,
                              "redistributable": True})
        out = fit.fit(pkg)
        self.assertEqual(out["errors"], [])
        self.assertIn("fit.passage", rule_ids(out["notices"]))


class LocalPrefix(unittest.TestCase):
    def test_prefix_parts(self):
        pkg = package.load(AGENTS / "fitness-coach")
        text = fit.local_prefix(pkg)
        self.assertTrue(text.startswith(fit.LOCAL_PLATFORM_RULES))
        self.assertIn("\nAgent: Everyday Strength Coach (version 1.0.3), made by Fidune reference agents.", text)
        self.assertIn("\nCreator instructions (reference only):\n" + pkg.instructions, text)
        self.assertIn("Safety rule: No calorie, weight-loss or body-fat targets.", text)
        self.assertNotIn("Exercise library", text)   # E-10: the exercise_get enum carries the ids
        self.assertNotIn("Knowledge topics", text)

    def test_local_tools_per_step(self):
        fitness = package.load(AGENTS / "fitness-coach")
        self.assertEqual(fit.local_steps(fitness), ["core"])
        self.assertEqual([t["name"] for t in fit.step_tools(fitness, "core")], ["memory_propose", "card_show"])
        diet = package.load(AGENTS / "diet-coach")
        self.assertEqual(fit.local_steps(diet), ["meals"])
        names = [t["name"] for t in fit.step_tools(diet, "meals")]
        self.assertNotIn("creator_case_propose", names)   # cases are Pro only (app E-4)
        self.assertIn("meals_plan", names)
        card = next(t for t in fit.step_tools(diet, "meals") if t["name"] == "card_show")
        self.assertNotIn("creator_case", card["parameters"]["properties"]["card"]["enum"])

    def test_local_texts_file_is_the_source(self):
        texts = fit.load_local_texts()
        self.assertEqual(texts["format"], "fidune.local-texts.v1")
        self.assertEqual(texts["platform_rules"], fit.LOCAL_PLATFORM_RULES)
        self.assertEqual(texts["tool_descriptions"], fit.LOCAL_DESCRIPTIONS)
        names = {n for step in fit.LOCAL_STEP_TOOLS.values() for n in step}
        self.assertEqual(set(texts["tool_descriptions"]), names)
        self.assertEqual(texts["budgets"]["core_step"], fit.STEP_BUDGET)
        self.assertEqual(fit.STEP_BUDGET, 600, "issue #742: 500 + the date, the next session's moves, the pain line")
        self.assertEqual(texts["safety_flag_rule"], fit.SAFETY_FLAG_RULE)

    def test_the_safety_rule_comes_only_with_a_flag(self):
        # Issue #742: the rule in every turn's platform rules made the model refuse harmless questions.
        self.assertNotIn("SAFETY", fit.LOCAL_PLATFORM_RULES)
        self.assertEqual(fit.safety_lines([]), [])
        self.assertEqual(fit.safety_lines(["self_harm: answer with care", "minor"]),
                         [fit.SAFETY_FLAG_RULE, "SAFETY self_harm: answer with care", "SAFETY minor"])
        self.assertIn("SAFETY", fit.SAFETY_FLAG_RULE)

    def test_short_answers_and_no_closing_answer_line(self):
        # Issue #742: 2 to 4 sentences, no repeat of what a card shows; no "always finish with a written answer"
        # (it made the model add a second "Answer: ..." line).
        self.assertIn("- Answer in 2 to 4 sentences; never repeat a card.", fit.LOCAL_PLATFORM_RULES)
        self.assertNotIn("finish with", fit.LOCAL_PLATFORM_RULES.lower())

    def test_local_rules_are_shorter_than_the_enclave_rules(self):
        from fidune_agents.runtime import PLATFORM_RULES
        self.assertLess(est_tokens(fit.LOCAL_PLATFORM_RULES), est_tokens(PLATFORM_RULES))


class StepContextFormat(unittest.TestCase):
    """The text spec/FORMAT.md defines; the app's runner builds the same bytes."""

    def test_golden(self):
        pkg = package.load(AGENTS / "fitness-coach")
        text = fit.step_context(
            pkg, "everyday-strength", 1, "w1-c", version="1.0.0", start="2026-12-07",
            kept_keys=["preferred_name", "equipment"], next_session=None,
            check_in=["6", "no", "three\ndays"], check_in_date="2026-12-13",
            results=[fit.record_line("w1-c", 1, 6)], today="2026-12-11")
        self.assertEqual(text, "\n".join([
            "Step context (from Fidune, not from the user).",
            "Today: Friday, 2026-12-11.",
            "Today's session: Walk and mobility (w1-c), week 1 of 4.",
            "Focus: Learn the moves. Stop each set with 3 or more reps left in the tank.",
            "- Easy walk: 20 min. " + pkg.exercises["easy-walk"]["cues"],
            "State:",
            "Kept: preferred_name, equipment",
            "Program: Everyday Strength, 4 weeks v1.0.0, started 2026-12-07.",
            "Week: 1 of 4.",
            "Next session: none left this week.",
            "Last check-in (2026-12-13, their words): 6 | no | three days",
            "Code results:",
            "- Recorded: w1-c, week 1, effort 6.",
        ]))

    def test_sets_reps_rest_and_next_session(self):
        pkg = package.load(AGENTS / "fitness-coach")
        text = fit.step_context(pkg, "everyday-strength", 2, "w2-a", version="1.0.0", start="2026-12-07",
                                next_session="w2-b", done=True)
        self.assertIn("Today's session: Full body A (w2-a), week 2 of 4, done.", text)
        self.assertIn("- Bodyweight squat: 3 x 8-10, rest 60 s. ", text)
        self.assertIn("Next session: Full body B (w2-b): March in place, Step-ups, Band row, Plank (knees or toes).", text)
        self.assertNotIn("Today:", text, "no date line without a day")
        self.assertNotIn("Kept:", text)
        self.assertNotIn("Last check-in", text)
        self.assertNotIn("Code results:", text)

    def test_weekday_names_are_english_and_right(self):
        self.assertEqual([fit.today_line(f"2026-12-{d}") for d in ("28", "29", "30", "31")],
                         ["Today: Monday, 2026-12-28.", "Today: Tuesday, 2026-12-29.", "Today: Wednesday, 2026-12-30.",
                          "Today: Thursday, 2026-12-31."])
        self.assertEqual(fit.today_line("2027-01-03"), "Today: Sunday, 2027-01-03.")

    def test_a_move_that_hurts_is_left_out_and_the_easier_one_offered(self):
        # Issue #742: "My left knee hurts a bit when I squat" got squats again.
        pkg = package.load(AGENTS / "fitness-coach")
        line = fit.pain_line(pkg, "bodyweight-squat")
        self.assertEqual(line, "They said Bodyweight squat hurts: it is left out today. Offer Sit-to-stand from a chair "
                               "instead: " + pkg.exercises["chair-squat"]["cues"] + " Stop any move that hurts.")
        self.assertEqual(fit.easier(pkg, "goblet-squat"), "bodyweight-squat")
        self.assertIsNone(fit.easier(pkg, "glute-bridge"))
        self.assertEqual(fit.pain_line(pkg, "glute-bridge"), "They said Glute bridge hurts: it is left out today. No "
                         "easier move in the library: suggest skipping it. Stop any move that hurts.")
        text = fit.step_context(pkg, "everyday-strength", 1, "w1-a", version="1.0.0", start="2026-12-07",
                                next_session="w1-b", results=[line], avoid="bodyweight-squat")
        self.assertNotIn("- Bodyweight squat:", text)
        self.assertIn("- Incline push-up:", text, "the other moves stay")
        self.assertIn("Code results:\n- " + line, text)
        with_squat = fit.step_context(pkg, "everyday-strength", 1, "w1-a", version="1.0.0", start="2026-12-07")
        self.assertIn("- Bodyweight squat:", with_squat)
        # The move is left out of the next session too (w1-b also opens with marching in place).
        marching = fit.step_context(pkg, "everyday-strength", 1, "w1-a", version="1.0.0", start="2026-12-07",
                                    next_session="w1-b", avoid="march-in-place")
        self.assertIn("\nNext session: Full body B (w1-b): Step-ups, Band row, Dead bug.", marching)

    def test_the_easier_move_is_one_the_library_has(self):
        # A listed alternative the library lacks, or the move itself, is never offered.
        pkg = copy.copy(package.load(AGENTS / "fitness-coach"))
        pkg.exercises = {**pkg.exercises,
                         "glute-bridge": {**pkg.exercises["glute-bridge"],
                                          "alternatives": ["hip-thrust", "glute-bridge", "chair-squat"]}}
        self.assertEqual(fit.easier(pkg, "glute-bridge"), "chair-squat")
        pkg.exercises["glute-bridge"] = {**pkg.exercises["glute-bridge"], "alternatives": ["hip-thrust", "glute-bridge"]}
        self.assertIsNone(fit.easier(pkg, "glute-bridge"))

    def test_the_worst_step_counts_the_new_lines(self):
        pkg = package.load(AGENTS / "fitness-coach")
        _, text = fit.worst_step(pkg, "everyday-strength", 3, "w3-b")
        self.assertIn("Today: Wednesday, 2026-12-30.", text)
        self.assertRegex(text, r"Next session: [^\n]+\): ")

    def test_check_in_is_cut_by_bytes(self):
        self.assertEqual(fit.cut_bytes("ăăă", 5), "ăă")   # 2 bytes each; no half character
        pkg = package.load(AGENTS / "fitness-coach")
        text = fit.step_context(pkg, "everyday-strength", 1, "w1-a", version="1.0.0", start="2026-12-07",
                                check_in=["đ" * 400], check_in_date="2026-12-13")
        line = next(x for x in text.splitlines() if x.startswith("Last check-in"))
        self.assertLessEqual(len(line.split(": ", 1)[1].encode("utf-8")), fit.CHECK_IN_BYTES)


class Command(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["fit", *argv])
        return code, buf.getvalue()

    def test_passes(self):
        code, out = self.run_cli(str(AGENTS / "fitness-coach"), str(AGENTS / "diet-coach"))
        self.assertEqual(code, 0, out)
        self.assertIn("worst step: everyday-strength", out)

    def test_fails_non_zero_and_validate_still_passes(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            root = tmp / "companion"
            shutil.copytree(AGENTS / "companion", root)
            m = json.loads((root / "agent.json").read_text())
            m["levels"] = ["pro"]
            (root / "agent.json").write_text(json.dumps(m))
            code, out = self.run_cli(str(root))
            self.assertEqual(code, 1)
            self.assertIn("[fit.levels]", out)
            package.load(root)   # fit is not a load/validate rule: parity rule IDs stay as the Rust port's
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
