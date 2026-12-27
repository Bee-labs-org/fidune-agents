"""The surface tree and the A2UI map (W2-05, plan 20261219-2126 phase 09). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from fidune_agents import a2ui, kit, surface
from tools import surface_vectors

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "spec" / "vectors" / "surface-v1.json"


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(FILE.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.surface-vectors.v1")
        self.assertGreaterEqual(len(doc["cases"]), 60)
        for c in doc["cases"]:
            inp = surface_vectors.expanded(c["input"], c.get("expand", []))  # long strings as {text, times}
            got = surface_vectors.run(c["kind"], inp, c["catalogue_rev"], c["declared"])
            want = c["expect"]
            self.assertEqual((got["ok"], [r["rule"] for r in got["refusals"]], got["fallback_text"], got["surface"]),
                             (want["ok"], want["rules"], want["fallback_text"], want["surface"]), c["name"])

    def test_both_kinds_and_every_rule_are_covered(self):
        doc = json.loads(FILE.read_text(encoding="utf-8"))
        kinds = {c["kind"] for c in doc["cases"]}
        rules = {r for c in doc["cases"] for r in c["expect"]["rules"]}
        self.assertEqual(kinds, {"surface", "a2ui"})
        for r in ("SUI-01.surface", "SUI-01.caps", "SUI-01.text", "SUI-01.cards", "SUI-02.not_in_catalogue",
                  "SUI-02.binding", "SUI-06.version", "SNX-19.data", "SUI-04.undeclared", "SUI-01.ids"):
            self.assertIn(r, rules)


class Properties(unittest.TestCase):
    def test_a_flat_list_is_a_valid_surface(self):
        items = [kit.button("Next", "reply", 1), kit.choice_chips("How was it?", ["Easy", "Hard"], 2)]
        out = surface.check(surface.from_items(items), 2, {"components": {"button": 1, "choice_chips": 1}, "actions": []})
        self.assertTrue(out["ok"])
        self.assertEqual(out["surface"]["root"]["children"], items)

    def test_check_does_not_change_its_input(self):
        for c in surface_vectors.CASES:
            src = c[2].inp if isinstance(c[2], surface_vectors.Big) else c[2]
            inp = copy.deepcopy(src)
            surface_vectors.run(c[1], inp, c[3], c[4])
            self.assertEqual(inp, src, c[0])

    def test_output_is_a_fixed_point(self):
        """A checked surface checks clean."""
        for c in surface_vectors.cases():
            s = c["expect"]["surface"]
            if s is not None:
                again = surface.check(copy.deepcopy(s), c["catalogue_rev"], c["declared"])
                self.assertEqual(again["surface"], s, c["name"])
                self.assertTrue(again["ok"], (c["name"], again["refusals"]))

    def test_map_table_names_only_catalogue_components(self):
        from fidune_agents.catalogue import ENTRIES
        known = {(n, v) for n, v, _, _ in ENTRIES}
        table = a2ui.load_map()
        for kind, row in table["leaves"].items():
            if row["to"] != "text":
                self.assertIn((row["to"], row["version"]), known, kind)


if __name__ == "__main__":
    unittest.main()
