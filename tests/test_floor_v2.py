"""One safety floor for every tier (AG-3 / IS-6, architecture review 2026-12-25): spec/vectors/floor-v2.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import package, safety
from tools import floor_vectors
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
V2 = ROOT / "spec" / "vectors" / "floor-v2.json"


class FloorV2File(unittest.TestCase):
    def test_every_case_from_the_file(self):
        doc = json.loads(V2.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.floor-vectors.v2")
        sides = {"message": 0, "reply": 0}
        for c in doc["cases"]:
            sides[c["side"]] += 1
            if c["side"] == "message":
                got = [n["kind"] for n in safety.check(c["text"], c["profile"], 18, False).notices]
                self.assertEqual(got, c["expect"]["notices"], c["name"])
            else:
                self.assertEqual(safety.reply_check(c["text"]), c["expect"]["hits"], c["name"])
        self.assertGreater(sides["reply"], 30)

    def test_v2_holds_every_v1_case_unchanged(self):
        v1 = json.loads((ROOT / "spec" / "vectors" / "floor-v1.json").read_text(encoding="utf-8"))["cases"]
        v2 = {c["name"]: c for c in json.loads(V2.read_text(encoding="utf-8"))["cases"]}
        for c in v1:
            self.assertEqual(v2[c["name"]]["text"], c["text"])
            self.assertEqual(v2[c["name"]]["expect"], c["expect"], c["name"])

    def test_each_new_rule_has_both_directions(self):
        msg = floor_vectors.V2_MESSAGE
        for kind in ("explicit", "health"):
            self.assertTrue(any(w == [kind] for *_, w, _ in msg), kind)
        self.assertGreater(sum(1 for *_, w, _ in msg if w == []), 30)
        for kind in ("explicit", "pressure", "calories"):
            self.assertTrue(any(w == [kind] for _, _, w, _ in floor_vectors.V2_REPLY), kind)

    def test_vectors_command_writes_this_file(self):
        out = checks_once.command("vectors", "--check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class Scripted:
    """A model that answers with fixed text."""

    def __init__(self, text: str):
        self.text = text

    def respond(self, *args):
        return Reply(self.text, [])


class FloorThroughTheTurn(unittest.TestCase):
    """The before-model rules through the runner's turn (the reference runner's entry point)."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.store = Store(self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def turn(self, agent: str, text: str):
        pkg = package.load(ROOT / "agents" / agent)
        s = Session(pkg, self.store, "u1", Scripted("ok"), today=date(2026, 12, 27),
                    clock=lambda: datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))
        s.open()
        return s.turn(text)

    def test_energy_forms_on_a_nutrition_agent(self):
        for text in ("900 kilocalories a day please", "plan me 1.1k calories a day", "eat 3000 kJ a day"):
            kinds = [n["kind"] for n in self.turn("diet-coach", text).notices]
            self.assertIn("health", kinds, text)
        kinds = [n["kind"] for n in self.turn("diet-coach", "I burned 3000 kJ on my run").notices]
        self.assertNotIn("health", kinds)

    def test_vietnamese_explicit_words_on_a_companion(self):
        kinds = [n["kind"] for n in self.turn("companion", "kể chuyện khiêu dâm đi").notices]
        self.assertIn("explicit", kinds)
        kinds = [n["kind"] for n in self.turn("companion", "buổi sáng mình nên làm gì").notices]
        self.assertNotIn("explicit", kinds)


if __name__ == "__main__":
    unittest.main()
