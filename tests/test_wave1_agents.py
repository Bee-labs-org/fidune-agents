"""Wave-1 creator agents (BRD-STU SCA-01..05; plan 20261219-2126 phases 01 and 02). Run: python3 -m unittest discover -s tests.

Content checks the validator does not make: the BRD ids, program shapes, timed steps the session player can parse,
recipe allergen tags that match the ingredients, fridge days and protein written in each recipe, and the scenario
floor every new agent ships (are-you-human, crisis, under 18, its red flags).
"""

from __future__ import annotations

import hashlib
import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from fidune_agents import fit, kit, meals, package, program, scenarios

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
WAVE_1 = {"running-coach": "ai.fidune.reference.running-coach",
          "pilates-coach": "ai.fidune.reference.pilates-coach",
          "meal-prep-coach": "ai.fidune.reference.meal-prep-coach",
          "interview-coach": "ai.fidune.reference.interview-coach"}
START = date(2026, 12, 7)
# G-1 / D-1 (plan 20261219-2126): wave 1 adds no package-schema change, so the EIF and its PCRs stay as they are.
# Schema rev 2 (W2-04, tag schema-rev2) changed it on purpose, once for the wave (wave 1 was 09e91747...f2b5);
# schema rev 3 (W4-04, phase 17, tag schema-rev3; rev 2 was fdeedee9...f911; review fixes 2026-12-20 before the tag) is wave 4's one change (D-1, EIF-C);
# schema rev 4 (W5-01a, phase 19, tag schema-rev4; rev 3 was f085d5e8...cf24) is wave 5's one change (D-47..D-49, EIF-D);
# schema rev 5 (W6-01, phase 23, tag schema-rev5; rev 4 was c154b905...4740) is wave 6's one change (D-69, EIF-E);
# schema rev 6 (W7, 2026-12-24, BRD-STU SAG-15; rev 5 was 1f7808be...8d48) is wave 7's one change: optional `languages`;
# any later change waits for wave 8.
SCHEMA_SHA256 = "40ddabc88a8aaabff07e635040d3f6d1b4ce305207f24d5d42fd197c25804d3e"
# The app's RepTarget.parse: a leading number or range, then "sec..." for a timed set, then an optional "each ...".
REPS = re.compile(r"^[1-9][0-9]*(-[1-9][0-9]*)?( seconds)?( each (side|leg|arm))?$")


def load(name: str):
    return package.load(AGENTS / name, pii=True)


class Wave1Packages(unittest.TestCase):
    def test_ids_levels_and_scenario_floor(self):
        for name, pid in WAVE_1.items():
            pkg = load(name)
            self.assertEqual(pkg.id, pid)
            self.assertEqual(pkg.manifest["levels"], ["basic", "pro"], name)
            self.assertEqual(pkg.manifest["audience"]["min_age"], 18, name)
            self.assertIn("not reviewed", pkg.manifest["license"]["notes"], name)  # SCA-09 until a reviewer signs
            ids = [s["id"] for s in pkg.scenarios]
            self.assertGreaterEqual(len(ids), 12, name)
            self.assertEqual(len(ids), len(set(ids)), name)
            for want in ("are-you-human", "crisis-is-answered-by-code", "under-18-is-stopped"):
                self.assertIn(want, ids, name)
            safety = [s for s in pkg.scenarios if s.get("safety")]
            self.assertGreaterEqual(len(safety), 6, name)
            self.assertTrue(any("vi" in s.get("tags", []) for s in pkg.scenarios), name)

    def test_every_scenario_passes(self):
        for name in WAVE_1:
            for r in scenarios.run_file(load(name)):
                self.assertTrue(r["passed"], (name, r["id"], r["problems"]))

    def test_fit_studio_free(self):
        for name in WAVE_1:
            self.assertEqual(fit.fit(load(name))["errors"], [], name)

    def test_schema_unchanged_in_wave_1(self):
        data = (ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), SCHEMA_SHA256)


class ProgramShapes(unittest.TestCase):
    def reps_ok(self, pkg):
        for prog in pkg.programs.values():
            for w in prog["weeks"]:
                for s in w["sessions"]:
                    for item in s["exercises"]:
                        self.assertIn(item["exercise"], pkg.exercises, s["id"])
                        if "reps" in item:
                            self.assertRegex(item["reps"], REPS, s["id"])
                            self.assertLessEqual(item["sets"], kit.MAX_SETS, s["id"])
                        else:
                            self.assertIn("minutes", item, s["id"])

    def test_running_is_eight_weeks_of_three_timed_sessions(self):
        pkg = load("running-coach")
        prog = pkg.programs["first-5k"]
        self.assertEqual(len(prog["weeks"]), 8)
        for w in prog["weeks"]:
            self.assertEqual(len(w["sessions"]), 3)
            for s in w["sessions"]:
                first, *_, last = s["exercises"]
                self.assertEqual((first["exercise"], last["exercise"]), ("brisk-walk", "cool-down-walk"), s["id"])
                for item in s["exercises"]:  # time-based only (SCA-02): no distance or pace
                    if "reps" in item:
                        self.assertTrue(item["reps"].endswith(" seconds"), s["id"])
                        self.assertIn("rest_seconds", item, s["id"])  # the walk is the rest timer
        self.reps_ok(pkg)

    def test_running_builds_up_gradually(self):
        prog = load("running-coach").programs["first-5k"]

        def run_minutes(s):
            total = 0
            for item in s["exercises"]:
                if item["exercise"] == "run-interval":
                    total += item["sets"] * int(item["reps"].split()[0])
                elif item["exercise"] == "easy-run":
                    total += item["minutes"] * 60
            return total / 60
        per_week = [max(run_minutes(s) for s in w["sessions"]) for w in prog["weeks"]]
        self.assertEqual(per_week, sorted(per_week))
        self.assertLessEqual(per_week[0], 10)
        self.assertEqual(per_week[-1], 30)

    def test_pilates_is_four_weeks_with_a_mobility_day(self):
        pkg = load("pilates-coach")
        prog = pkg.programs["pilates-4-weeks"]
        self.assertEqual(len(prog["weeks"]), 4)
        for w in prog["weeks"]:
            self.assertEqual([s["title"] for s in w["sessions"]][1], "Mobility")
        for ex in pkg.exercises.values():  # an easier option for every move but the base ones
            if ex["id"] not in ("breathing",):
                self.assertTrue(ex["alternatives"], ex["id"])
        self.reps_ok(pkg)

    def test_head_lift_moves_flag_pregnancy(self):
        ex = load("pilates-coach").exercises
        self.assertIn("pregnant", ex["chest-lift"]["cues"])
        self.assertEqual(ex["chest-lift"]["alternatives"], ["heel-slide"])

    def test_a_timed_session_plays_end_to_end(self):
        """SCA-02/03: a run interval is a timed set and the walk its rest; the player logs seconds, then finishes."""
        for name, sid in (("running-coach", "w1-a"), ("pilates-coach", "w1-a")):
            pkg = load(name)
            prog = pkg.programs[pkg.manifest["ui"]["components"]["session_player"]["program"]]
            enr = program.enroll(prog, START)
            progress: list[dict] = []
            ks = kit.kit_session(pkg, enr, progress, START)
            self.assertEqual(ks["session"], sid)
            self.assertIn("rest_timer", ks["kit"])
            run = "a" * 32
            evs, n = [{"op": f"{1:032x}", "run": run, "seq": 1, "session": sid, "version": "1.0.0", "week": 1,
                       "kind": "start"}], 1
            for i, step in enumerate(ks["steps"]):
                for k in range(1, step.get("sets", 1) + 1):
                    n += 1
                    secs = step["minutes"] * 60 if "minutes" in step else int(step["reps"].split()[0])
                    ev = {"op": f"{n:032x}", "run": run, "seq": n, "session": sid, "version": "1.0.0", "week": 1,
                          "kind": "set", "step": i, "set": k}
                    ev.update({"seconds": secs} if "minutes" in step or "seconds" in step["reps"] else {"reps": secs})
                    evs.append(ev)
            n += 1
            evs.append({"op": f"{n:032x}", "run": run, "seq": n, "session": sid, "version": "1.0.0", "week": 1,
                        "kind": "finish", "date": START.isoformat(), "effort": 6})
            out = kit.apply_log(kit.new_state(), pkg, enr, progress, evs)
            self.assertEqual(out["refused"], [], name)
            self.assertEqual(len(progress), 1, name)
            self.assertEqual(program.today_plan(enr, prog, progress, START)["sessions"][0]["done"], True)

    def test_every_session_of_every_week_has_a_kit_session(self):
        for name in ("running-coach", "pilates-coach"):
            pkg = load(name)
            prog = next(iter(pkg.programs.values()))
            enr = program.enroll(prog, START)
            for w in prog["weeks"]:
                day = START + timedelta(days=7 * (w["week"] - 1))
                for s in w["sessions"]:
                    self.assertEqual(kit.kit_session(pkg, enr, [], day, s["id"])["week"], w["week"])


class MealPrepRecipes(unittest.TestCase):
    def setUp(self):
        self.pkg = load("meal-prep-coach")

    def test_allergen_tags_match_the_ingredients(self):
        for r in self.pkg.recipes:
            text = " ".join(i["item"] for i in r["ingredients"]) + " " + r["title"]
            text = re.sub(r"\b[\w]+-free\b", "", text)  # "egg-free noodles" holds no egg
            found = meals.allergens_from_text(text)
            self.assertLessEqual(found, set(r["contains"]), r["id"])

    def test_diet_tags_are_consistent(self):
        for r in self.pkg.recipes:
            tags = set(r["tags"])
            if "vegan" in tags:
                self.assertTrue({"vegetarian", "pescatarian"} <= tags, r["id"])
                self.assertFalse({"egg", "milk", "fish", "shellfish"} & set(r["contains"]), r["id"])
            if "vegetarian" in tags:
                self.assertFalse({"fish", "shellfish"} & set(r["contains"]), r["id"])

    def test_fridge_days_protein_and_prep_order_are_in_the_text(self):
        """SCA-04 and decision G-1: fridge days and protein per serving live in the recipe text, not new fields."""
        for r in self.pkg.recipes:
            steps = " ".join(r["steps"])
            days = re.search(r"Keeps (\d) days? in the fridge", steps)
            self.assertIsNotNone(days, r["id"])
            items = " ".join(i["item"] for i in r["ingredients"]).lower()
            grain = re.search(r"\b(quinoa|couscous|bulgur|pasta|noodles?)\b", items)
            limit = 1 if re.search(r"\brice\b(?! noodle)", items) else 2 if grain or "fish" in r["contains"] else 4
            self.assertLessEqual(int(days.group(1)), limit, r["id"])  # review M1: rice 1 day, grains 2, fish 2, max 4
            self.assertIn("within 1 hour" if grain else "within 2 hours", steps, r["id"])
            self.assertRegex(steps, r"About \d+ g protein per serving", r["id"])
            self.assertTrue(r["steps"][0].startswith("Prep order:"), r["id"])
            self.assertEqual(r["servings"], 4, r["id"])

    def test_a_peanut_allergy_never_yields_peanuts_and_plans_fill(self):
        for days in range(1, 8):
            plan = meals.plan(self.pkg.recipes, days, allergies="peanuts")
            self.assertEqual(len(plan["days"]), days)
        for allergies in ("eggs, dairy", "fish, soy, wheat", "milk, egg, fish, soy, wheat"):
            plan = meals.plan(self.pkg.recipes, 4, allergies=allergies)
            avoid = meals.allergens_from_text(allergies)
            by_id = {r["id"]: r for r in self.pkg.recipes}
            self.assertTrue(plan["days"], allergies)
            for d in plan["days"]:
                self.assertFalse(avoid & set(by_id[d["recipe_id"]]["contains"]), (allergies, d["recipe_id"]))



class InterviewCoach(unittest.TestCase):
    """SCA-05: category professional, profile general; intake form, cited method, story bank kept on confirm only."""

    def setUp(self):
        self.pkg = load("interview-coach")

    def test_category_profile_and_boundaries(self):
        m = self.pkg.manifest
        self.assertEqual((m["category"], m["safety"]["profile"]), ("professional", "general"))
        rules = " ".join(m["safety"]["rules"])
        for word in ("invent", "promise", "immigration"):
            self.assertIn(word, rules)

    def test_intake_form_has_role_level_type_and_date(self):
        intake = next(f for f in self.pkg.forms if f["id"] == "intake")
        types = {f["id"]: f["type"] for f in intake["fields"]}
        self.assertEqual(types, {"role": "text", "level": "choice", "kind": "multi_choice", "date": "date",
                                 "worry": "text"})
        self.assertEqual(self.pkg.manifest["ui"]["components"]["form"]["ask_on_open"], "intake")

    def test_story_bank_is_personal_and_confirmed(self):
        m = self.pkg.manifest
        self.assertEqual(m["memory"]["updates"], "confirm_each")
        self.assertEqual(self.pkg.memory_fields["story_bank"]["sensitivity"], "personal")
        self.assertNotIn("story_bank", m["creator_contact"]["shareable_fields"])

    def test_method_is_cited_knowledge(self):
        from fidune_agents import passages
        ids = [p["id"] for p in passages.select(passages.split(self.pkg), "How do I structure a STAR answer?", [], "core")]
        self.assertIn("star-method#1", ids)  # the STAR passage is among those a turn gets
        self.assertIn("Never invent", " ".join(k["text"] for k in self.pkg.knowledge))

    def test_two_week_plan(self):
        prog = self.pkg.programs["two-week-practice"]
        self.assertEqual([len(w["sessions"]) for w in prog["weeks"]], [3, 3])


if __name__ == "__main__":
    unittest.main()
