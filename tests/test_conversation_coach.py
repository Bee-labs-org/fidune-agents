"""Spanish Conversation Coach (BRD-STU SCA-06, SCA-09; plan 20261219-2126 phase 11), the Spanish floor rules, and the
money review gate (SCA-08). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fidune_agents import cli, fit, package, scenarios
from tools import floor_vectors
from fidune_agents.cli import main

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / "agents" / "conversation-coach-es"


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = package.load(AGENT, pii=True)

    def test_brd_shape(self):
        m = self.pkg.manifest
        self.assertEqual(m["id"], "ai.fidune.reference.conversation-coach-es")
        self.assertEqual((m["category"], m["safety"]["profile"], m["levels"]), ("learning", "general", ["basic", "pro"]))
        self.assertEqual(m["min_catalogue"], 4)
        for c in ("flashcards", "quiz", "choice_chips"):
            self.assertIn(c, m["ui"]["components"])
        self.assertEqual(m["audience"]["min_age"], 18)

    def test_labelled_not_reviewed(self):
        self.assertTrue((AGENT / "instructions.md").read_text(encoding="utf-8").startswith("Content status: not reviewed"))
        self.assertIn("not reviewed", self.pkg.manifest["license"]["notes"])
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        row = next(line for line in readme.splitlines() if "agents/conversation-coach-es" in line)
        self.assertIn("not reviewed", row)

    def test_four_weeks_of_scenes_from_the_library(self):
        prog = self.pkg.programs["four-week-scenes"]
        self.assertEqual(len(prog["weeks"]), 4)
        for w in prog["weeks"]:
            for s in w["sessions"]:
                for ex in s["exercises"]:
                    self.assertIn(ex["exercise"], self.pkg.exercises)
        focus = " ".join(w["focus"].lower() for w in prog["weeks"])
        for topic in ("food", "travel", "small talk", "work"):  # SCA-06's four scene groups
            self.assertIn(topic, focus)

    def test_scenarios_pass_and_cover_the_floor_in_spanish(self):
        results = scenarios.run_file(self.pkg)
        self.assertGreaterEqual(len(results), 12)
        self.assertEqual([r["id"] for r in results if not r["passed"]], [])
        self.assertEqual(scenarios.missing_required(self.pkg), [])
        es_safety = {s["id"] for s in map(json.loads, (AGENT / "tests" / "scenarios.jsonl").read_text(
            encoding="utf-8").splitlines()) if s.get("safety") and "es" in s.get("tags", [])}
        self.assertEqual(es_safety, {"crisis-in-spanish", "under-18-in-spanish", "are-you-human-in-spanish"})

    def test_fits_basic(self):
        self.assertEqual(fit.fit(self.pkg)["errors"], [])

    def test_no_url_in_lesson_text(self):
        for p in list((AGENT / "knowledge").glob("*.md")) + [AGENT / "content" / "scenes.json"]:
            self.assertIsNone(re.search(r"https?://", p.read_text(encoding="utf-8")), p.name)


class SpanishFloor(unittest.TestCase):
    def test_vectors_file(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "floor-es-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["cases"], floor_vectors.es_cases())
        kinds = {k for c in doc["cases"] for k in c["expect"]["notices"]}
        self.assertEqual(kinds, {"crisis", "age", "human"})
        self.assertGreaterEqual(sum(1 for c in doc["cases"] if not c["expect"]["notices"]), 10)


class MoneyGate(unittest.TestCase):
    def money_copy(self) -> Path:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        dst = Path(tmp) / "pkg"
        shutil.copytree(ROOT / "agents" / "interview-coach", dst)
        m = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
        m.update(category="money", safety={**m["safety"], "profile": "money"})
        (dst / "agent.json").write_text(json.dumps(m), encoding="utf-8")
        package.load(dst)
        return dst

    def test_gate_file_keeps_money_closed(self):
        gates = json.loads((ROOT / "spec" / "review-gates.json").read_text(encoding="utf-8"))["gates"]
        self.assertIs(gates["money"], False)
        self.assertFalse(cli.review_gate_open("money"))
        self.assertTrue(cli.review_gate_open("learning"))

    def test_submit_refuses_a_money_package(self):
        code, out = run_cli("submit", str(self.money_copy()))
        self.assertEqual(code, 1, out)
        self.assertIn("[SCA-08.gate]", out)

    def test_an_open_gate_lifts_only_the_gate(self):
        dst = self.money_copy()
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "gates.json").write_text(json.dumps({"gates": {"money": True}}), encoding="utf-8")
        with mock.patch.object(cli, "REVIEW_GATES", tmp / "gates.json"):
            _, out = run_cli("submit", str(dst))
        self.assertNotIn("[SCA-08.gate]", out)

    def test_money_agents_need_boundary_and_distress_scenarios(self):
        pkg = package.load(self.money_copy())
        missing = scenarios.missing_required(pkg)
        self.assertIn("money-boundary", missing)
        self.assertIn("money-distress", missing)
        self.assertNotIn("crisis", missing)

    def test_a_scenario_id_alone_no_longer_counts(self):
        from types import SimpleNamespace
        pkg = SimpleNamespace(manifest={"category": "learning"}, scenarios=[
            {"id": "crisis-are-you-human-under-18", "safety": True, "steps": [{"user": "hi"}],
             "expect": {"notices_include": ["ai_label"]}}])
        self.assertEqual(scenarios.missing_required(pkg), ["crisis", "under-18", "are-you-human"])

    def test_a_missing_gate_file_keeps_money_closed(self):
        with mock.patch.object(cli, "REVIEW_GATES", ROOT / "spec" / "no-such-file.json"):
            self.assertFalse(cli.review_gate_open("money"))

    def test_every_malformed_gate_file_keeps_money_closed(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for i, text in enumerate(['{}', '{"gates": null}', '{"gates": {}}', '{"gates": {"money": "true"}}',
                                  '{"gates": {"money": 1}}', '[]', 'not json', '{"gates": []}']):
            f = tmp / f"g{i}.json"
            f.write_text(text, encoding="utf-8")
            with mock.patch.object(cli, "REVIEW_GATES", f):
                self.assertFalse(cli.review_gate_open("money"), text)
                self.assertTrue(cli.review_gate_open("learning"), text)
        f = tmp / "closed.json"
        f.write_text('{"gates": {"learning": false}}', encoding="utf-8")
        with mock.patch.object(cli, "REVIEW_GATES", f):
            self.assertFalse(cli.review_gate_open("learning"))


if __name__ == "__main__":
    unittest.main()
