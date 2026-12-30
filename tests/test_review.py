"""The device's spaced review scheduler (plan 20261219-2126 phase 11): review.py and spec/vectors/review-v1.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from fidune_agents import review
from tools import review_vectors

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "review-v1.json"


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], review_vectors.FORMAT)
        self.assertGreaterEqual(len(doc["cases"]), 40)
        for c in doc["cases"]:
            self.assertEqual(review_vectors._run(c["kind"], c), c["expect"], c["name"])

    def test_the_file_is_what_the_code_writes(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["cases"], json.loads(json.dumps(review_vectors.cases())))


class Rules(unittest.TestCase):
    def test_a_long_run_never_breaks_the_bounds(self):
        card = review.new_card("c", "2027-01-01")
        day = "2027-01-01"
        for i in range(200):
            card = review.schedule(card, [5, 4, 3, 2, 1, 0][i % 6] if i % 7 else 5, day)
            self.assertGreaterEqual(card["ease"], review.EASE_MIN)
            self.assertLessEqual(card["interval"], review.MAX_INTERVAL)
            self.assertGreaterEqual(card["interval"], 1)
            day = card["due"]

    def test_the_input_card_is_not_changed(self):
        card = review.new_card("c", "2027-01-01")
        before = dict(card)
        review.schedule(card, 5, "2027-01-01")
        self.assertEqual(card, before)

    def test_a_lapse_comes_back_the_next_day(self):
        card = {"id": "c", "reps": 6, "interval": 200, "ease": 260, "lapses": 0, "due": "2027-06-01"}
        out = review.schedule(card, 1, "2027-06-01")
        self.assertEqual((out["interval"], out["due"], out["reps"], out["lapses"]), (1, "2027-06-02", 0, 1))
        self.assertEqual(review.due([out], "2027-06-02"), ["c"])


if __name__ == "__main__":
    unittest.main()
