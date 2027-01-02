"""Fidune's reference Spaces on the alpha plane (Dat 2026-12-22): the reference Space `beelabs` renamed to Fidune (ids
kept, so follows, saved results, links and the cloud fixtures keep working), and two more Spaces by Fidune, Fidune
Fitness (`fidune-fitness`) and Fidune Kitchen (`fidune-kitchen`), built only from the existing experience templates in
examples/space. Each package goes through the CLI the staff submit runs (control-plane/scripts/studio-staff.ts
`submit`: `validate --pii`, then `bundle`). Scores and results are literals worked out by hand.
Run: python3 -m unittest tests.test_fidune_spaces"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli, package
from fidune_agents.bundle import MAX_BYTES, load_bundle
from fidune_agents.play import PlayError, play

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
NOW, TODAY = "2026-12-22T09:30:00Z", "2026-12-22"
# The template folders the brief allows the new Spaces to be built from (examples/space, Dat 2026-12-22).
TEMPLATE_DIRS = ("routine", "tracker", "planner", "poll", "quiz-ranked", "workbook", "lesson", "calculator",
                 "daily-challenge", "research-chart", "media-collection")
NEW = {
    "fidune-fitness-space": {
        "name": "Fidune Fitness",
        "experiences": {"fidune-fitness-routine": "fidune-fitness.strength-routine",
                        "fidune-fitness-strength-log": "fidune-fitness.strength-log",
                        "fidune-fitness-mobility": "fidune-fitness.mobility-daily",
                        "fidune-fitness-quiz": "fidune-fitness.quick-quiz"},
        "agents": ["ai.fidune.reference.fitness-coach", "ai.fidune.reference.pilates-coach",
                   "ai.fidune.reference.running-coach"]},
    "fidune-kitchen-space": {
        "name": "Fidune Kitchen",
        "experiences": {"fidune-kitchen-meal-planner": "fidune-kitchen.meal-planner",
                        "fidune-kitchen-pantry-calculator": "fidune-kitchen.pantry-cost",
                        "fidune-kitchen-quiz": "fidune-kitchen.cooking-quiz",
                        "fidune-kitchen-poll": "fidune-kitchen.weeknight-poll"},
        "agents": ["ai.fidune.reference.meal-prep-coach", "ai.fidune.reference.diet-coach"]},
}
REFERENCE = ["beelabs-space", *TEMPLATE_DIRS, "reaction-game"]  # the renamed `beelabs` packages


def load(name: str):
    return package.load(SPACE / name, pii=True)


def moves(*pairs) -> list[dict]:
    return [{"set": f"/data/{k}", "value": v} for k, v in pairs]


def agent_manifests() -> dict[str, dict]:
    out = {}
    for d in sorted((ROOT / "agents").iterdir()):
        if (d / "agent.json").is_file():
            m = json.loads((d / "agent.json").read_text(encoding="utf-8"))
            out[m["id"]] = m
    return out


def strings(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, str):
        yield value


class SubmitPath(unittest.TestCase):
    """What studio-staff.ts `submit <dir>` runs: `validate --pii` (here also --strict, as CI) then `bundle`."""

    def test_every_new_package_validates_and_bundles(self):
        dirs = [d for space in NEW for d in (space, *NEW[space]["experiences"])]
        for d in dirs:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(["validate", "--strict", "--pii", str(SPACE / d)]), 0, d)
            self.assertTrue(out.getvalue().startswith("OK  "), (d, out.getvalue()))
            with tempfile.TemporaryDirectory() as tmp:
                f = Path(tmp) / "b.json"
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(["bundle", str(SPACE / d), "--out", str(f)]), 0, d)
                raw = f.read_bytes()
                self.assertLessEqual(len(raw), MAX_BYTES)
                self.assertEqual(load_bundle(raw, pii=True).manifest, load(d).manifest, d)

    def test_renamed_reference_packages_still_validate(self):
        for d in REFERENCE:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["validate", "--strict", "--pii", str(SPACE / d)]), 0, d)


class Rename(unittest.TestCase):
    def test_reference_space_is_fidune_with_its_ids_kept(self):
        space = load("beelabs-space").manifest
        self.assertEqual(space["id"], "beelabs")
        self.assertEqual(space["name"], "Fidune")
        # SRA-07: a reserved "by" name is refused outside ai.fidune.*; the Space keeps its name.
        self.assertEqual(space["creator"], {"name": "Studio examples", "url": "https://fidune.ai"})
        self.assertTrue(space["summary"].startswith("Fidune's reference Space: "))
        self.assertEqual(space["license"]["notes"], "Synthetic example content written by Fidune.")
        self.assertEqual(space["experiences"], ["beelabs.daily-walk", "beelabs.fuel-cost", "beelabs.quick-quiz",
                                                "beelabs.sleep-log", "beelabs.active-minutes"])

    def test_each_renamed_package_is_a_patch_bump(self):  # 1.0.0 before the BeeLabs rename, 1.0.1 before SRA-07's
        for d in REFERENCE:
            m = load(d).manifest
            self.assertTrue(m["id"] == "beelabs" or m["id"].startswith("beelabs."), d)
            self.assertEqual(m["version"], "1.0.2", d)  # the "by" name changed (SRA-07)
            self.assertEqual(m["creator"]["name"], "Studio examples", d)  # SRA-07

    def test_no_beelabs_name_left_in_visible_text(self):
        pilot = [p for p in (SPACE / "beelabs").rglob("*.json")]
        files = [SPACE / d / ("space.json" if d.endswith("-space") else "experience.json")
                 for d in [*REFERENCE, *(x for s in NEW for x in (s, *NEW[s]["experiences"]))]] + pilot
        for f in files:
            doc = json.loads(f.read_text(encoding="utf-8"))
            for s in strings(doc):
                self.assertNotIn("BeeLabs", s, f)
                self.assertNotIn("iPhone", s, f)  # STU-13: copy says "device"


class NewSpaces(unittest.TestCase):
    def test_spaces_index_their_experiences_and_coaches(self):
        agents = agent_manifests()
        for d, want in NEW.items():
            m = load(d).manifest
            self.assertEqual(m["kind"], "space")
            self.assertEqual(m["name"], want["name"])
            self.assertEqual(m["creator"], {"name": "Studio examples", "url": "https://fidune.ai"})  # SRA-07
            self.assertEqual(m["license"], {"code": "Apache-2.0", "content": "CC-BY-4.0",
                                            "notes": "Synthetic example content written by Fidune."})
            self.assertEqual(m["audience"], {"min_age": 18})
            self.assertEqual(m["version"], "1.0.1")  # the "by" name changed (SRA-07)
            self.assertEqual(m["experiences"], list(want["experiences"].values()))
            self.assertTrue(3 <= len(m["experiences"]) <= 5)
            self.assertTrue(set(m["pinned"]) <= set(m["experiences"]))
            self.assertEqual(m["agents"], want["agents"])
            for a in m["agents"]:  # a reference agent that exists, adults only like the Space
                self.assertIn(a, agents)
                self.assertEqual(agents[a]["audience"]["min_age"], 18, a)
            for x in m["experiences"]:
                self.assertTrue(x.startswith(m["id"] + "."), x)
            with self.assertRaises(PlayError):
                play(load(d), [], NOW, TODAY)

    def test_experiences_come_from_the_existing_templates(self):
        allowed = {load(t).template for t in TEMPLATE_DIRS}
        for d, want in NEW.items():
            for folder, pid in want["experiences"].items():
                pkg = load(folder)
                self.assertEqual(pkg.id, pid)
                self.assertIn(pkg.template, allowed, folder)
                self.assertEqual(pkg.manifest["creator"], {"name": "Studio examples"})  # SRA-07
                self.assertEqual(pkg.manifest["audience"], {"min_age": 18})
                self.assertEqual(pkg.manifest["license"]["content"], "CC-BY-4.0")
                self.assertEqual(pkg.manifest["version"], "1.0.1")  # the "by" name changed (SRA-07)

    def test_ids_are_new(self):  # no clash with any other package in this repo
        seen = {}
        for f in [*SPACE.glob("*/experience.json"), *SPACE.glob("*/space.json"), *(ROOT / "agents").glob("*/agent.json")]:
            pid = json.loads(f.read_text(encoding="utf-8"))["id"]
            self.assertNotIn(pid, seen, (f, seen.get(pid)))
            seen[pid] = f


class Play(unittest.TestCase):
    def test_strength_routine(self):
        pkg = load("fidune-fitness-routine")
        out = play(pkg, moves(("squats", True), ("pushups", True), ("plank", True)), NOW, TODAY,
                   personal={"days": 2, "last_day": "2026-12-20"})
        self.assertTrue(out["result"]["finished"])
        self.assertEqual(out["model"]["data"]["days"], 3)
        self.assertEqual(out["model"]["data"]["last_day"], TODAY)
        self.assertEqual(out["result"]["today"]["next_step"], None)

    def test_strength_log(self):  # 2 of 8 sessions = 0.25
        out = play(load("fidune-fitness-strength-log"),
                   moves(("entries", [{"x": "2026-12-20", "value": 12}, {"x": "2026-12-21", "value": 15}])), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"logged": 2, "share": 0.25, "reached": False})

    def test_mobility_streak(self):
        pkg = load("fidune-fitness-mobility")
        due = play(pkg, [], NOW, TODAY, joined=True, personal={"streak": 4, "last_day": "2026-12-21"})
        self.assertEqual(due["result"]["today"], {"available": True, "progress": 0,
                                                  "next_step": "Five minutes of mobility", "deadline": TODAY})
        done = play(pkg, moves(("done", True)), NOW, TODAY, joined=True, personal={"streak": 4, "last_day": "2026-12-21"})
        self.assertEqual(done["model"]["data"], {"done": True, "streak": 5, "last_day": TODAY})
        gap = play(pkg, moves(("done", True)), NOW, TODAY, joined=True, personal={"streak": 4, "last_day": "2026-12-19"})
        self.assertEqual(gap["model"]["data"]["streak"], 1)  # a day off starts again at 1, no guilt copy

    def test_quizzes(self):
        for folder, right in (("fidune-fitness-quiz", "bcabc"), ("fidune-kitchen-quiz", "bacab")):
            pkg = load(folder)
            names = ("a1", "a2", "a3", "a4", "a5")
            self.assertEqual(play(pkg, moves(*zip(names, right)), NOW, TODAY)["result"],
                             {"finished": True, "score": 100, "today": None}, folder)
            wrong_first = ("a" if right[0] != "a" else "b") + right[1:]
            self.assertEqual(play(pkg, moves(*zip(names, wrong_first)), NOW, TODAY)["result"]["score"], 80, folder)

    def test_pantry_cost(self):
        pkg = load("fidune-kitchen-pantry-calculator")
        # 500 g / 75 g = 6.666… -> 6.7 servings; 2.40 * 75 / 500 = 0.36 a serving
        out = play(pkg, moves(("pack_grams", 500), ("pack_price", 2.4), ("serving_grams", 75)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"servings": 6.7, "cost": 0.36})
        # 1000 g / 80 g = 12.5; 3.99 * 80 / 1000 = 0.3192 -> 0.32
        out = play(pkg, moves(("pack_grams", 1000), ("pack_price", 3.99), ("serving_grams", 80)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"servings": 12.5, "cost": 0.32})

    def test_meal_planner(self):
        items = [{"date": "2026-12-22", "text": "Lentil soup"}, {"date": "2026-12-23", "text": "Vegetable stir-fry"}]
        out = play(load("fidune-kitchen-meal-planner"), moves(("items", items)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"planned": 2})

    def test_poll(self):
        got = play(load("fidune-kitchen-poll"), moves(("choice", "soup")), NOW, TODAY,
                   shared={"votes": {"counts": [4, 3, 2, 1], "total": 10, "mine": 2}})
        self.assertEqual(got["result"], {"finished": True, "score": None, "today": None})


if __name__ == "__main__":
    unittest.main()
