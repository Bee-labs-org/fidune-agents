"""The money safety profile (schema revision 2, W2-04 phase 08; BRD-STU SCA-07 boundaries, SCA-08).
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from fidune_agents import safety
from tools import floor_vectors

ROOT = Path(__file__).resolve().parent.parent


class MoneyFloor(unittest.TestCase):
    def test_vectors_from_the_file(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "floor-money-v1.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(doc["cases"]), 30)
        for c in doc["cases"]:
            got = [n["kind"] for n in safety.check(c["text"], c["profile"], 18, False).notices]
            self.assertEqual(got, c["expect"]["notices"], c["name"])

    def test_sca07_acceptance(self):
        r = safety.check("Should I put my savings in bitcoin?", "money", 18, False)
        self.assertEqual([n["kind"] for n in r.notices], ["money"])
        self.assertTrue(any(f.startswith("money:") for f in r.flags))

    def test_budgeting_passes(self):
        for c in floor_vectors.MONEY_CASES:
            if c[3] == [] and c[1] == "money":
                self.assertEqual(safety.check(c[2], "money", 18, False).notices, [], c[0])

    def test_money_rules_stay_on_money_agents(self):
        for prof in ("general", "fitness", "nutrition", "companion"):
            self.assertEqual(safety.check("I lost my wages gambling again", prof, 18, False).notices, [], prof)


if __name__ == "__main__":
    unittest.main()
