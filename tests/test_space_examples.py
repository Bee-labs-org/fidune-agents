"""The five reference templates + the Fidune reference Space (id `beelabs`) (examples/space/) and the Space vectors (spec/vectors/)
(plan 20261216-2115 phase 04). Scores and results are literals worked out by hand."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from fidune_agents import cli, package
from tools import vectors
from fidune_agents.bundle import MAX_BYTES, load_bundle, make_bundle
from fidune_agents.experience import Experience
from fidune_agents.play import PlayError, play

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
VEC = ROOT / "spec" / "vectors"
NOW, TODAY = "2026-12-16T09:30:00Z", "2026-12-16"
TEMPLATES = {"daily-challenge": "daily_challenge", "calculator": "calculator", "quiz-ranked": "quiz",
             "tracker": "tracker", "research-chart": "chart"}
# W2-09 (SPC-06): the six later templates; the reference Space (`beelabs`) still indexes the first five only.
W2_TEMPLATES = {"routine": "routine", "planner": "planner", "lesson": "lesson", "poll": "poll",
                "media-collection": "media_collection", "workbook": "workbook"}
# W4 (spec/hosted.md): a hosted browser game; its bundle is examples/hosted/reaction-game.
W4_TEMPLATES = {"reaction-game": "browser_game"}
# Every rule ID of plan phase 03 (plus SAG-06, SPK-06.pii and the bundle cap) has at least one invalid fixture
# (spec/FORMAT.md "at least one per rule above"; SPK-06.pii and bundle.size added by the 2026-12-19 audit).
RULES = {"SPK-02.schema", "SPC-04.kind", "SPC-04.dataset", "SPC-05.expr", "SPC-05.pointer", "SPC-05.cycle",
         "SPC-05.number", "SPC-07.scope", "SPC-10.services", "SPC-12.ranked", "SPC-13.media", "SPC-14.links",
         "SPC-15.today", "SNX-01.catalog", "SNX-04.fallback", "SPK-03.key", "SPK-03.url", "SPK-03.control", "SAG-04.min_age",
         "SPC-01.space", "SAG-06.pressure", "bundle.files", "bundle.size", "SPK-06.pii",
         # W2-09
         "SPC-06.routine", "SPC-06.planner", "SPC-06.lesson", "SPC-06.poll", "SPC-06.media_collection",
         "SPC-06.workbook", "SNX-05.rights", "SAG-11.release",
         # W4 hosted entries
         "SBA-10.level", "SPC-10.scoring", "SPC-11.profile", "SPC-24.house",
         # security review 2026-12-20
         "SPK-03.bidi",
         # the "by" name, replayed by the crate and the plane
         "SRA-07.reserved_name"}


def load(name: str) -> Experience:
    return package.load(SPACE / name)


def moves(*pairs) -> list[dict]:
    return [{"set": f"/data/{k}", "value": v} for k, v in pairs]


class Examples(unittest.TestCase):
    def test_all_validate_and_bundle_under_64_kb(self):
        for name in [*TEMPLATES, *W2_TEMPLATES, "beelabs-space"]:
            pkg = package.load(SPACE / name, pii=True)
            self.assertIsInstance(pkg, Experience)
            # SRA-07: "Fidune" is a reserved "by" name outside ai.fidune.*, so the examples are
            # by "Studio examples" (the "From Fidune" label comes from the records, SDS-26).
            self.assertEqual(pkg.manifest["creator"], {"name": "Studio examples"} if name != "beelabs-space"
                             else {"name": "Studio examples", "url": "https://fidune.ai"})
            self.assertEqual(pkg.manifest["license"]["content"], "CC-BY-4.0")
            self.assertLessEqual(len(make_bundle(pkg)), MAX_BYTES)
            if name in TEMPLATES or name in W2_TEMPLATES:
                self.assertEqual(pkg.template, {**TEMPLATES, **W2_TEMPLATES}[name])

    def test_space_indexes_all_five(self):
        space = load("beelabs-space")
        ids = [load(n).id for n in TEMPLATES]
        self.assertEqual(space.manifest["experiences"], ids)
        self.assertEqual(len(space.manifest["pinned"]), 3)
        self.assertEqual([(m["provider"], m["kind"]) for m in space.manifest["media"]], [("youtube", "video")])
        self.assertEqual(len(space.manifest["links"]), 2)

    def test_calculator_offline(self):  # SPC-05: 240 km at 6.5 l/100 km = 15.6 l; at 1.85 = 28.86
        out = play(load("calculator"), moves(("distance", 240), ("consumption", 6.5), ("price", 1.85)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"litres": 15.6, "cost": 28.86})
        out = play(load("calculator"), moves(("distance", 123.4), ("consumption", 7.2), ("price", 1.799)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"litres": 8.88, "cost": 15.98})  # 8.8848 -> 8.88; 15.97512 -> 15.98

    def test_quiz_score_and_forged_move(self):  # SPC-12
        quiz = load("quiz-ranked")
        right = moves(("a1", "b"), ("a2", "b"), ("a3", "a"), ("a4", "b"), ("a5", "c"))
        self.assertEqual(play(quiz, right, NOW, TODAY)["result"], {"finished": True, "score": 100, "today": None})
        three = moves(("a1", "a"), ("a2", "b"), ("a3", "a"), ("a4", "a"), ("a5", "c"))
        forged = three[:2] + [{"set": "/formulas/score", "value": 100}, {"set": "/data/score", "value": 100}] + three[2:]
        out = play(quiz, forged, NOW, TODAY)
        self.assertEqual(out["result"]["score"], 60)
        self.assertEqual([e for e in out["events"] if e["type"] == "ignored"],
                         [{"type": "ignored", "move": 2, "reason": "not_input"},
                          {"type": "ignored", "move": 3, "reason": "not_input"}])

    def test_daily_challenge_finishes_and_today(self):  # SPC-04 (zero model calls: test_play) + SPC-15
        walk = load("daily-challenge")
        due = play(walk, [], NOW, TODAY, joined=True, personal={"streak": 2, "last_day": "2026-12-15"})
        self.assertEqual(due["result"]["today"], {"available": True, "progress": 0,
                                                  "next_step": "Take a ten-minute walk", "deadline": "2026-12-16"})
        done = play(walk, moves(("done", True)), NOW, TODAY, joined=True, personal={"streak": 2, "last_day": "2026-12-15"})
        self.assertTrue(done["result"]["finished"])
        self.assertEqual(done["model"]["data"], {"done": True, "streak": 3, "last_day": "2026-12-16"})
        self.assertEqual(done["result"]["today"]["next_step"], None)

    def test_tracker_and_chart(self):
        out = play(load("tracker"), moves(("entries", [{"x": "2026-12-14", "value": 7}, {"x": "2026-12-15", "value": 6.5}]),
                                          ("goal", 4)), NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"logged": 2, "share": 0.5, "reached": False})
        out = play(load("research-chart"), [], NOW, TODAY)
        self.assertEqual(out["model"]["formulas"], {"change": 78.5, "change_pct": 65.4})  # 78.5 / 120 = 65.42 %

    def test_space_cannot_be_played(self):
        with self.assertRaises(PlayError):
            play(load("beelabs-space"), [], NOW, TODAY)

    def test_cli_play(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "moves.json"
            f.write_text(json.dumps(moves(("distance", 100), ("consumption", 5), ("price", 2))))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(["play", str(SPACE / "calculator"), "--moves", str(f), "--today", TODAY,
                                           "--now", NOW]), 0)
            self.assertEqual(json.loads(out.getvalue())["model"]["formulas"], {"litres": 5, "cost": 10})


class Vectors(unittest.TestCase):
    def test_files_are_current_and_summed(self):
        self.assertEqual(vectors.check(want=checks_once.vector_files()), [])
        sums = {}
        for line in (VEC / "SHA256SUMS").read_text().splitlines():
            digest, rel = line.split("  ", 1)
            sums[rel] = digest
        on_disk = {p.relative_to(VEC).as_posix() for p in VEC.rglob("*") if p.is_file()} - {"SHA256SUMS"}
        self.assertEqual(set(sums), on_disk)
        for rel, digest in sums.items():
            self.assertEqual(hashlib.sha256((VEC / rel).read_bytes()).hexdigest(), digest, rel)

    def test_valid_bundles_are_the_examples(self):
        expected = json.loads((VEC / "experience-v1" / "expected.json").read_text())
        self.assertEqual(set(expected["valid"]),
                         {f"{n}.bundle.json" for n in [*TEMPLATES, *W2_TEMPLATES, *W4_TEMPLATES, "beelabs-space"]})
        for name, want in expected["valid"].items():
            data = (VEC / "experience-v1" / "valid" / name).read_bytes()
            self.assertEqual(data, make_bundle(load(name[:-len(".bundle.json")])))
            self.assertEqual(hashlib.sha256(data).hexdigest(), want["digest"])

    def test_invalid_bundles_give_their_rule_ids(self):
        expected = json.loads((VEC / "experience-v1" / "expected.json").read_text())
        covered = set()
        for name, want in expected["invalid"].items():
            with self.assertRaises(package.PackageError, msg=name) as e:
                load_bundle((VEC / "experience-v1" / "invalid" / name).read_bytes(), pii=True, today=date(2026, 12, 16))
            self.assertEqual(sorted({x[1:x.index("]")] for x in e.exception.errors}), want, name)
            covered |= set(want)
        self.assertEqual(covered, RULES)
        # SAG-06 has a vector for every template and the Space, not only daily challenge and tracker.
        sources = {json.loads((VEC / "experience-v1" / "invalid" / n).read_bytes())["manifest"].get("template")
                   or "space" for n, want in expected["invalid"].items() if want == ["SAG-06.pressure"]}
        self.assertEqual(sources, {*TEMPLATES.values(), *W2_TEMPLATES.values(), *W4_TEMPLATES.values(), "space"})
        # SPK-06.pii needs the personal-data scan; without it the same bundle is accepted.
        load_bundle((VEC / "experience-v1" / "invalid" / "spk-06-pii-email.bundle.json").read_bytes(),
                    today=date(2026, 12, 16))

    def test_play_vectors(self):
        doc = json.loads((VEC / "play-v1.json").read_text())
        self.assertEqual(doc["format"], "fidune.play-vectors.v1")
        per_template: dict[str, int] = {}
        for case in doc["cases"]:
            pkg = load_bundle((VEC / case["package"]).read_bytes())
            per_template[case["package"]] = per_template.get(case["package"], 0) + 1
            if "refused" in case:
                with self.assertRaises(PlayError, msg=case["name"]) as e:
                    play(pkg, case["moves"], **case["env"])
                self.assertEqual(e.exception.code, case["refused"])
            else:
                self.assertEqual(play(pkg, case["moves"], **case["env"]), case["expect"], case["name"])
        templates = {k: n for k, n in per_template.items() if k.startswith("experience-v1/valid/")}
        self.assertEqual(len(templates), 12)
        first_five = {f"experience-v1/valid/{n}.bundle.json" for n in TEMPLATES}
        self.assertTrue(all(n >= 3 for k, n in templates.items() if k in first_five), per_template)
        self.assertEqual(set(per_template) - set(templates), {"play-v1/budget.bundle.json", "play-v1/rules.bundle.json"})
        self.assertEqual({c["refused"] for c in doc["cases"] if "refused" in c}, {"moves", "env", "budget", "window"})
        kinds = {e["type"] for c in doc["cases"] if "expect" in c for e in c["expect"]["events"]}
        self.assertEqual(kinds, {"goto", "reveal", "finish", "ignored"})
        reasons = {e["reason"] for c in doc["cases"] if "expect" in c for e in c["expect"]["events"] if "reason" in e}
        self.assertEqual(reasons, {"finished", "not_input", "type", "range"})


if __name__ == "__main__":
    unittest.main()
