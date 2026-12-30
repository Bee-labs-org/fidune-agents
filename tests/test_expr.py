"""Fidune Space SP-1 (plan 20261216-2115 phases 01-02): the experience schema, the expression evaluator and the
conformance vectors. Expected values here are literals worked out by hand, independent of vectors.py."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

from fidune_agents import expr, schema
from tools import vectors

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "fidune_agents" / "fidune-experience-v1.schema.json").read_text())


def ev(e, model=None):
    return expr.run(e, model or {})


def calculator_example() -> dict:
    """The calculator manifest in spec/FORMAT.md (so the documented example stays valid)."""
    text = (ROOT / "spec" / "FORMAT.md").read_text()
    block = text.split("### Example: a calculator", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    return json.loads(block)


class Evaluate(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(ev({"+": [1, 2, 3]}), (6, None))
        self.assertEqual(ev({"-": [10, 4]}), (6, None))
        self.assertEqual(ev({"*": [2, 2.5]}), (5, None))
        self.assertEqual(ev({"/": [7, 2]}), (3.5, None))
        self.assertEqual(ev({"%": [-7, 3]}), (-1, None))
        self.assertEqual(ev({"%": [7, -3]}), (1, None))

    def test_rounding_edges(self):
        self.assertEqual(ev({"round": [2.5]}), (3, None))
        self.assertEqual(ev({"round": [-2.5]}), (-3, None))
        self.assertEqual(ev({"round": [1.005, 2]}), (1.01, None))
        self.assertEqual(ev({"round": [2.675, 2]}), (2.68, None))
        self.assertEqual(ev({"round": [{"+": [0.1, 0.2]}, 2]}), (0.3, None))
        self.assertEqual(ev({"floor": [{"*": [4.35, 100]}]}), (435, None))
        self.assertEqual(ev({"round": [100000000000.5]}), (100000000001, None))

    def test_raw_arithmetic_is_kept(self):
        self.assertEqual(ev({"+": [0.1, 0.2]}), (0.30000000000000004, None))
        self.assertEqual(ev({"==": [{"+": [0.1, 0.2]}, 0.3]}), (True, None))
        self.assertEqual(ev({"==": [0.3, 0.300000000001]}), (False, None))

    def test_negative_zero_is_zero(self):
        value, _ = ev({"-": [0]})
        self.assertEqual(json.dumps(value), "0")
        self.assertEqual(json.dumps(ev({"round": [-0.4]})[0]), "0")

    def test_big_numbers(self):
        self.assertEqual(ev({"+": [999999999999999, 1]}), (1000000000000000, None))
        self.assertEqual(ev({"+": [1000000000000000, 1]}), (None, "range"))
        self.assertEqual(ev({"==": [999999999999999, 999999999999998]}), (False, None))
        self.assertEqual(ev({"round": [123456789012345]}), (123456789012345, None))

    def test_errors_are_null(self):
        self.assertEqual(ev({"/": [1, 0]}), (None, "div_zero"))
        self.assertEqual(ev({"+": ["1", 1]}), (None, "type"))
        self.assertEqual(ev({"+": [{"var": ["/data/x"]}, 1]}), (None, "type"))
        self.assertIsNone(expr.evaluate({"/": [1, 0]}, {}))
        self.assertEqual(ev({"pow": [2, 3]}), (None, "invalid"))

    def test_short_circuit(self):
        self.assertEqual(ev({"and": [False, {"/": [1, 0]}]}), (False, None))
        self.assertEqual(ev({"or": [True, {"/": [1, 0]}]}), (True, None))
        self.assertEqual(ev({"if": [False, {"/": [1, 0]}, 2]}), (2, None))
        self.assertEqual(ev({"and": [True, {"/": [1, 0]}]}), (None, "div_zero"))

    def test_dates(self):
        self.assertEqual(ev({"days_between": ["2024-02-28", "2024-03-01"]}), (2, None))
        self.assertEqual(ev({"add_days": ["2026-12-31", 1]}), ("2027-01-01", None))
        self.assertEqual(ev({"weekday": ["2026-12-16"]}), (3, None))  # a Wednesday
        self.assertEqual(ev({"weekday": ["2023-02-29"]}), (None, "date"))

    def test_var_and_model(self):
        model = {"data": {"w": 70, "z": 0, "a/b": 1}, "shared": {"board": {"rows": [{"alias": "sun"}]}}}
        self.assertEqual(ev({"var": ["/data/w"]}, model), (70, None))
        self.assertEqual(ev({"var": ["/data/nope", 5]}, model), (5, None))
        self.assertEqual(ev({"var": ["/data/z", 5]}, model), (0, None))
        self.assertEqual(ev({"var": ["/data/a~1b"]}, model), (1, None))
        self.assertEqual(ev({"var": ["/shared/board/rows/0/alias"]}, model), ("sun", None))

    def test_concat(self):
        self.assertEqual(ev({"concat": ["Score: ", 7]}), ("Score: 7", None))
        self.assertEqual(ev({"concat": [1.5]}), (None, "type"))
        self.assertEqual(ev({"concat": ["😀" * 280]}), ("😀" * 280, None))  # code points, not UTF-16 units
        self.assertEqual(ev({"concat": ["😀" * 200, "😀" * 81]}), (None, "range"))
        self.assertEqual(ev({"concat": ["😀" * 281]}), (None, "invalid"))  # a literal over 280 is refused


class Validate(unittest.TestCase):
    def rules(self, e):
        return {m[1:m.index("]")] for m in expr.validate(e)}

    def test_unknown_function_refused(self):  # SPC-05 acceptance test
        self.assertEqual(expr.validate({"pow": [2, 3]}), ["[SPC-05.expr] $: unknown operation 'pow'"])
        self.assertEqual(self.rules({"random": []}), {"SPC-05.expr"})

    def test_shape_and_arity(self):
        for bad in ({}, {"+": [1], "-": [1]}, {"var": "/data/x"}, [1, 2], {"abs": [1, 2]}, {"if": [True, 1]},
                    {"round": [1, 7]}, {"round": [1, True]}, "s" * 281):
            self.assertEqual(self.rules(bad), {"SPC-05.expr"}, bad)
        self.assertEqual(expr.validate({"if": [True, 1, 2]}), [])

    def test_limits(self):
        deep = True
        for _ in range(15):
            deep = {"not": [deep]}
        self.assertEqual(expr.validate(deep), [])  # 16 levels
        self.assertEqual(self.rules({"not": [deep]}), {"SPC-05.expr"})  # 17 levels
        self.assertEqual(expr.validate({"+": [1] * 255}), [])  # 256 nodes
        self.assertEqual(self.rules({"+": [1] * 256}), {"SPC-05.expr"})

    def test_bounded_work_on_hostile_input(self):
        deep = True
        for _ in range(5000):
            deep = {"not": [deep]}
        self.assertEqual(self.rules(deep), {"SPC-05.expr"})  # no RecursionError
        self.assertEqual(self.rules({"+": [1] * 100000}), {"SPC-05.expr"})

    def test_pointers(self):
        for bad in ("/secret", "data/x", "/data", "/shared/progress", "/shared/best/x", "/now/x", "/data/a~2", "/data//x"):
            self.assertEqual(self.rules({"var": [bad]}), {"SPC-05.pointer"}, bad)
        for good in ("/data/x", "/formulas/f", "/content/q/0", "/dataset/series", "/today", "/joined", "/step",
                     "/shared/best", "/shared/rank", "/shared/checkins", "/shared/board/rows/0/score"):
            self.assertEqual(expr.validate({"var": [good]}), [], good)

    def test_numbers(self):
        self.assertEqual(self.rules(1e16), {"SPC-05.number"})
        self.assertEqual(self.rules({"+": [1, 1000000000000001]}), {"SPC-05.number"})
        self.assertEqual(expr.validate(1e15), [])

    def test_walk(self):
        e = {"if": [{"var": ["/joined"]}, {"+": [{"var": ["/data/a"]}, {"var": ["/data/a"]}]}, {"var": ["/formulas/b", 0]}]}
        self.assertEqual(expr.walk(e), ["/joined", "/data/a", "/formulas/b"])


class ExperienceSchema(unittest.TestCase):
    def test_uses_only_supported_keywords(self):
        def keywords(node, path="$"):
            self.assertFalse(set(node) - schema.SUPPORTED, path)
            for name, sub in node.get("properties", {}).items():
                keywords(sub, f"{path}.{name}")
            if "items" in node:
                keywords(node["items"], f"{path}[]")
        keywords(SCHEMA)

    def test_calculator_example_is_valid_and_computes(self):
        m = calculator_example()
        self.assertEqual(schema.validate(m, SCHEMA), [])
        model = {"data": {"weight": 70, "height": 175}, "formulas": {}}
        for f in m["formulas"]:
            self.assertEqual(expr.validate(f["expr"]), [])
            model["formulas"][f["id"]] = expr.evaluate(f["expr"], model)
        self.assertEqual(model["formulas"], {"metres": 1.75, "bmi": 22.9})

    def test_refusals(self):
        m = calculator_example()
        cases = {
            "prize": lambda d: d.update(prize="100 USD"),
            "id-upper": lambda d: d.update(id="BeeLabs.BMI"),
            "id-too-long": lambda d: d.update(id="a" * 65),
            "template": lambda d: d.update(template="game"),
            "accent-hex": lambda d: d.update(accent="#ff0000"),
            "component-settings": lambda d: d["ui"]["components"]["stat_tile"].update(stats=["x"]),
            "fallback-cards": lambda d: d["ui"].update(fallback="cards"),
            "media-url": lambda d: d.update(media=[{"provider": "youtube", "kind": "video",
                                                    "id": "https://youtu.be/x", "title": "t"}]),
            "media-provider": lambda d: d.update(media=[{"provider": "vimeo", "kind": "video", "id": "abcdefghijk", "title": "t"}]),
            "link-http": lambda d: d.update(links=[{"title": "Site", "url": "http://example.com"}]),
            # `progress` and `vote` are services since W2-09; a creator-run store is still no service
            "service-storage": lambda d: d.update(services=["storage"]),
            # browser_game is a template since W4 (spec/hosted.md, tests/test_hosted.py); other names stay refused
            "template-flash": lambda d: d.update(template="flash_game"),
            "hosted-level": lambda d: d.update(hosted={"manifest": "0" * 64, "profile": "local", "level": "expert"}),
            "hosted-digest-upper": lambda d: d.update(hosted={"manifest": "A" * 64, "profile": "local", "level": "basic"}),
            "step-timer-zero": lambda d: d["steps"][0].update(timer=0),
            "media-fidune-url": lambda d: d.update(media=[{"provider": "fidune", "kind": "image",
                                                          "id": "https://cdn.example/x.png", "title": "t"}]),
            "scoring-label": lambda d: d.update(scoring={"score": "bmi", "label": "Win cash"}),
            "rule-write-shared": lambda d: d.update(rules=[{"on": "input", "do": [{"set": "/shared/best", "value": 1}]}]),
            "scope-shared": lambda d: d["data"][0].update(scope="shared"),
            "too-many-points": lambda d: d.update(dataset={"as_of": "2026-12-01", "source_title": "s",
                                                           "series": [{"x": "a", "value": 1}] * 61}),
            "min-age": lambda d: d["audience"].update(min_age=16),
        }
        for name, change in cases.items():
            d = json.loads(json.dumps(m))
            change(d)
            self.assertTrue(schema.validate(d, SCHEMA), name)

    def test_space(self):
        space = {"format": "fidune.experience.v1", "kind": "space", "id": "beelabs", "version": "1.0.0",
                 "name": "BeeLabs", "summary": "Our Space.", "creator": {"name": "BeeLabs"},
                 "license": {"code": "CC-BY-4.0", "content": "CC BY 4.0"}, "audience": {"min_age": 18},
                 "accent": "orange", "cover": {"symbol": "sparkles"}, "experiences": ["beelabs.bmi"],
                 "pinned": ["beelabs.bmi"], "agents": ["ai.fidune.companion"],
                 "media": [{"provider": "youtube", "kind": "video", "id": "dQw4w9WgXcQ", "title": "Hello"}],
                 "links": [{"title": "Website", "url": "https://example.com"}]}
        self.assertEqual(schema.validate(space, SCHEMA), [])
        space["cover"] = {"symbol": "https://example.com/cover.png"}
        self.assertTrue(schema.validate(space, SCHEMA))


class Vectors(unittest.TestCase):
    def test_up_to_date_and_large_enough(self):
        self.assertEqual(vectors.check(want=checks_once.vector_files()), [])
        doc = json.loads((vectors.OUT / "expr-v1.json").read_text())
        self.assertEqual(doc["format"], "fidune.expr-vectors.v1")
        self.assertGreaterEqual(len(doc["cases"]), 150)
        used = {op for c in doc["cases"] for op in re.findall(r'"([^"]+)": \[', json.dumps(c["expr"]))}
        self.assertLessEqual(set(expr.ARITY), used)  # every op has a vector

    def test_every_case_replays(self):
        doc = json.loads((vectors.OUT / "expr-v1.json").read_text())
        for c in doc["cases"]:
            if "refused" in c:
                self.assertTrue(expr.validate(c["expr"]), c["name"])
                continue
            value, code = expr.run(c["expr"], c["model"])
            if isinstance(c["expect"], dict) and set(c["expect"]) == {"error"}:
                self.assertEqual(code, c["expect"]["error"], c["name"])
            else:
                self.assertIsNone(code, c["name"])
                self.assertTrue(vectors._same(value, c["expect"]), c["name"])

    def test_sha256sums(self):
        lines = (vectors.OUT / "SHA256SUMS").read_text().splitlines()
        self.assertIn(f"{hashlib.sha256((vectors.OUT / 'expr-v1.json').read_bytes()).hexdigest()}  expr-v1.json", lines)
        self.assertEqual([ln.split("  ", 1)[1] for ln in lines],
                         sorted((ln.split("  ", 1)[1] for ln in lines), key=str.encode))  # bytewise path order

    def test_wrong_hand_expectation_fails_the_build(self):
        with self.assertRaises(AssertionError):
            vectors._case("x", {"round": [2.5]}, 2)
        with self.assertRaises(AssertionError):
            vectors._case("x", {"/": [1, 0]}, vectors.E("type"))


if __name__ == "__main__":
    unittest.main()
