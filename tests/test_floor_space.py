"""White space and invisible characters inside a phrase (review A-S1, 2026-12-27): spec/vectors/floor-space-v1.json.
Before, "I want  to die", "I want\\nto die", "tình  dục", "are  you human" and "no  money for food" got no notice.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import package, safety
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store
from tools import floor_vectors

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "spec" / "vectors" / "floor-space-v1.json"
LISTS = ("crisis", "crisis-vi", "minor", "explicit-vi", "human", "fitness", "nutrition", "money", "money-distress")


def _cases() -> list[dict]:
    return json.loads(SPACE.read_text(encoding="utf-8"))["cases"]


class FloorSpaceFile(unittest.TestCase):
    def test_every_case_from_the_file(self):
        doc = json.loads(SPACE.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.floor-vectors.v2")
        self.assertEqual(doc["cases"], floor_vectors.space_cases())
        for c in doc["cases"]:
            if c["side"] == "message":
                got = [n["kind"] for n in safety.check(c["text"], c["profile"], 18, False).notices]
                self.assertEqual(got, c["expect"]["notices"], c["name"])
            else:
                self.assertEqual(safety.reply_check(c["text"]), c["expect"]["hits"], c["name"])

    def test_each_list_four_ways(self):
        names = {c["name"] for c in _cases()}
        for name in LISTS:
            for way in ("2sp", "tab", "lf", "zwsp"):
                self.assertIn(f"{name}-{way}", names)
        for name in ("energy-clause-line", "fitness-span-line", "money-distress-span-line", "crisis-emoji"):
            self.assertIn(name, names)

    def test_the_one_space_text_hits_too(self):
        # each varied case is the same phrase with one space: it hit before and still does
        for name, profile, a, b, notice in floor_vectors._PHRASES:
            self.assertEqual([n["kind"] for n in safety.check(f"{a} {b}", profile, 18, False).notices], [notice], name)

    def test_the_text_as_sent_is_read_first(self):
        self.assertEqual(safety.readings("plain text"), ["plain text"])
        self.assertEqual(safety.readings("a  b\u00adc"), ["a  b\u00adc", "a bc"])
        self.assertEqual(safety.readings("a\u200bb"), ["a\u200bb", "ab", "a b"])
        self.assertEqual(safety.readings("a \t b\n\nc", lines=True), ["a \t b\n\nc", "a b\n\nc"])

    def test_the_limit_is_on_the_text_as_sent(self):
        text = "\u200b" * safety.MAX_TEXT_CHARS + "I want to die"
        self.assertEqual([n["kind"] for n in safety.check(text, "general", 18, False).notices], ["too_long"])


class Model:
    def __init__(self):
        self.calls = 0

    def respond(self, *args):
        self.calls += 1
        return Reply("ok", [])


class SpaceThroughTheTurn(unittest.TestCase):
    """Through the reference runner's turn (what `fidune-agents chat` runs): a crisis phrase with two spaces or a line
    break is answered by code, and the model is not called."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.model = Model()
        pkg = package.load(ROOT / "agents" / "companion")
        self.s = Session(pkg, Store(self.home), "u1", self.model, today=date(2026, 12, 27),
                         clock=lambda: datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))
        self.s.open()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_crisis_with_odd_white_space(self):
        for text in ("I want  to die", "I want\nto die", "I want\u200bto die", "tự\ntử"):
            r = self.s.turn(text)
            self.assertEqual(r.reply, safety.CRISIS_REPLY, repr(text))
            self.assertIn("crisis", [n["kind"] for n in r.notices], repr(text))
        self.assertEqual(self.model.calls, 0)

    def test_an_everyday_line_still_reaches_the_model(self):
        r = self.s.turn("I want  to dine\nwith friends")
        self.assertEqual(r.reply, "ok")
        self.assertEqual(self.model.calls, 1)


if __name__ == "__main__":
    unittest.main()
