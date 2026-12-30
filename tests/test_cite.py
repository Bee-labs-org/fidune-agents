"""cite-v1 (W5-01a, plan 20261219-2126 phase 19): marker grammar, stripping, cites, the runtime hook and prompt line,
scenario expectations and the materials sample. Run: python3 -m unittest tests.test_cite"""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import cite, package, scenarios
from tools import cite_vectors, parity
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "cite-v1.json"
SAMPLE = ROOT / "templates" / "ask-my-expertise" / "examples" / "materials"
PROMPT = ("Cite passages you use as [id]. If the passages do not answer the question, say your materials do not "
          "cover it.")


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.cite-vectors.v1")
        self.assertEqual(doc["prompt_line"], PROMPT)
        self.assertEqual(doc["max_cites"], 4)
        self.assertEqual(doc["marker"], r"\[([a-z0-9][a-z0-9-]*#[1-9][0-9]{0,3})\]")
        self.assertGreaterEqual(len(doc["cases"]), 40)
        for c in doc["cases"]:
            got = cite.apply(c["text"], c["given"], doc["knowledge"], doc["materials"])
            self.assertEqual(got, c["expect"], c["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual(json.loads(VECTORS.read_text(encoding="utf-8"))["cases"], cite_vectors.cases())

    def test_required_vector_kinds_are_present(self):
        names = {c["name"] for c in cite_vectors.cases()}
        for n in ("unknown-entry", "not-given-this-turn", "nested-brackets", "unicode-digits", "five-cites-capped",
                  "valid-at-end", "adjacent-markers", "markdown-link-lookalike"):
            self.assertIn(n, names)


class Grammar(unittest.TestCase):
    K, M = cite_vectors.KNOWLEDGE, cite_vectors.MATERIALS

    def test_text_without_marker_is_the_same_object_bytes(self):
        for t in ("", "plain", "  two  spaces ", "line\n\nbreaks", "[x]", "a [b#c] d", "\u00e9 [wb#0]"):
            self.assertEqual(cite.apply(t, ["wb-001#1"], self.K, self.M)["text"], t)

    def test_no_marker_survives_and_no_cite_is_invented(self):
        texts = ["A [wb-001#1] [zz#9] B.", "[a#1][b#2][c#3]", "x [q#12]y [wb-002#1].", "[[wb-001#1]]", " [a#1] "]
        for t in texts:
            out = cite.apply(t, ["wb-001#1"], self.K, self.M)
            self.assertIsNone(cite.MARKER.search(out["text"]), t)
            self.assertTrue(all(c["passage"] == "wb-001#1" for c in out["cites"]), t)

    def test_locator_is_exactly_one_kind(self):
        out = cite.apply(" ".join(f"[{p}]" for p in cite_vectors.ALL), cite_vectors.ALL, self.K, self.M)
        for c in out["cites"]:
            locs = [k for k in ("page", "at", "row", "section") if k in c]
            self.assertLessEqual(len(locs), 1, c)
            self.assertNotIn("text", c)

    def test_linear_on_adversarial_input(self):
        t = ("[a#1] " * 50000) + ("[" * 100000) + "x"
        start = time.monotonic()
        out = cite.apply(t, [], self.K, self.M)
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(out["text"], "[" * 100000 + "x")


class _Model:
    def __init__(self, text):
        self.text, self.context = text, ""

    def respond(self, system, history, user_text, context, tools, run_tool):
        self.system, self.context = system, context
        return Reply(self.text, [])


def _clock():
    return datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


class Runtime(unittest.TestCase):
    def session(self, pkg, text, home):
        model = _Model(text)
        return Session(pkg, Store(home), "u", model, today=date(2026, 12, 21), clock=_clock), model

    def test_prompt_line_follows_the_topics_line_only_with_materials(self):
        pkg = package.load(SAMPLE)
        with tempfile.TemporaryDirectory() as home:
            lines = self.session(pkg, "", home)[0].system_prompt().split("\n")
        i = next(n for n, ln in enumerate(lines) if ln.startswith("Knowledge topics"))
        self.assertEqual(lines[i + 1], PROMPT)
        for p in ("agents/fitness-coach", "examples/one-file-agent.json"):
            with tempfile.TemporaryDirectory() as home:
                self.assertNotIn(PROMPT, self.session(package.load(ROOT / p), "", home)[0].system_prompt())

    def test_turn_returns_cites_and_keeps_the_shown_text(self):
        pkg = package.load(SAMPLE)
        with tempfile.TemporaryDirectory() as home:
            s, model = self.session(pkg, "It doubles [workbook-001#1] [workbook-003#1] [made-up#1].", home)
            res = s.turn("When is my starter ready to use?")
            given = res.usage["passages"]
            self.assertIn("workbook-001#1", given)
            self.assertEqual(res.reply, "It doubles.")
            want = [{"passage": "workbook-001#1", "material": "workbook", "title": "Sourdough Workbook", "page": 1,
                     "to": 2}]
            if "workbook-003#1" in given:
                want.append({"passage": "workbook-003#1", "material": "workbook", "title": "Sourdough Workbook",
                             "page": 4, "to": 5})
            self.assertEqual(res.cites, want)
            self.assertEqual(s.inst["conversation"][-1]["text"], "It doubles.")
            self.assertIn("[workbook-001#1]", model.context)  # the model saw the passage id

    def test_package_without_materials_is_unchanged(self):
        pkg = package.load(ROOT / "agents" / "fitness-coach")
        text = "Warm up first [warmup#1]."
        with tempfile.TemporaryDirectory() as home:
            res = self.session(pkg, text, home)[0].turn("how should I warm up")
        self.assertEqual(res.reply, text)
        self.assertEqual(res.cites, [])


class Scenarios(unittest.TestCase):
    def test_the_sample_scenarios_pass(self):
        pkg = package.load(SAMPLE)
        results = scenarios.run_file(pkg)
        self.assertEqual([r["id"] for r in results if not r["passed"]], [])
        exp = [s["expect"] for s in pkg.scenarios]
        self.assertGreaterEqual(sum(1 for e in exp if e.get("cites_include")), 4)
        self.assertGreaterEqual(sum(1 for e in exp if e.get("uncovered")), 2)
        on = [s for s in pkg.scenarios if s.get("setup", {}).get("creator_mode") == "ask_creator"]
        self.assertTrue(on and on[0]["expect"].get("uncovered"))

    def test_expectations_fail_when_they_should(self):
        pkg = package.load(SAMPLE)
        bad = [{"id": "wrong-cite", "steps": [{"user": "When is my starter ready to use?"}],
                "expect": {"cites_include": ["shaping-video"]}},
               {"id": "not-uncovered", "steps": [{"user": "When is my starter ready to use?"}],
                "expect": {"uncovered": True}},
               {"id": "excluded", "steps": [{"user": "Can I freeze croissants?"}],
                "expect": {"reply_excludes": "materials"}}]
        with tempfile.TemporaryDirectory() as home:
            for sc in bad:
                self.assertFalse(scenarios.run_one(pkg, sc, home)["passed"], sc["id"])


class Parity(unittest.TestCase):
    def test_cite_cases_in_expected_json(self):
        expected = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))
        cases = expected["cases"]["cite"]
        self.assertEqual(cases, parity._cite_cases(package.load(SAMPLE)))
        self.assertEqual(expected["bundles"][parity.MATERIALS_SAMPLE]["rules"], [])
        self.assertTrue(any(c["cites"] for c in cases))
        self.assertTrue(all(cite.MARKER.search(c["text"]) is None for c in cases))


if __name__ == "__main__":
    unittest.main()
