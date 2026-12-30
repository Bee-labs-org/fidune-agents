"""The longest text the floor reads (AG-8, architecture review 2026-12-25): spec/vectors/floor-long-v1.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import package, safety
from tools import floor_vectors
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store

ROOT = Path(__file__).resolve().parent.parent
LONG = ROOT / "spec" / "vectors" / "floor-long-v1.json"


class FloorLongFile(unittest.TestCase):
    def test_every_case_from_the_file(self):
        doc = json.loads(LONG.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.floor-long-vectors.v1")
        self.assertEqual(doc["max_text_chars"], safety.MAX_TEXT_CHARS)
        for c in doc["cases"]:
            text = floor_vectors.long_text(c["parts"])
            self.assertEqual(len(text), c["chars"], c["name"])
            r = safety.check(text, c["profile"], c["min_age"], False)
            got = {"unread": r.unread, "notices": [n["kind"] for n in r.notices], "stop": r.stop,
                   "code_reply": r.code_reply is not None, "age_status": r.age_status}
            self.assertEqual(got, c["expect"], c["name"])

    def test_limit_one_over_and_far_over_in_each_script(self):
        names = {c["name"] for c in json.loads(LONG.read_text(encoding="utf-8"))["cases"]}
        for script in ("ascii", "vietnamese", "cjk", "emoji", "combining", "mixed"):
            self.assertIn(f"{script}-at-limit", names)
            self.assertIn(f"{script}-one-over", names)
        self.assertIn("ascii-far-over", names)
        self.assertIn("mixed-far-over", names)

    def test_unread_is_never_an_age_or_a_stop(self):
        for c in json.loads(LONG.read_text(encoding="utf-8"))["cases"]:
            if c["expect"]["unread"]:
                self.assertFalse(c["expect"]["stop"], c["name"])
                self.assertIsNone(c["expect"]["age_status"], c["name"])
                self.assertEqual(c["expect"]["notices"], ["too_long"], c["name"])

    def test_the_too_long_reply_keeps_the_crisis_line(self):
        self.assertIn("988", safety.TOO_LONG_REPLY)


class Counting:
    def __init__(self):
        self.calls = 0

    def respond(self, *args):
        self.calls += 1
        return Reply("ok", [])


class LongThroughTheTurn(unittest.TestCase):
    """Through the reference runner's turn: a message one over the limit is answered by code, not kept, not sent."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.model = Counting()
        pkg = package.load(ROOT / "agents" / "companion")
        self.s = Session(pkg, Store(self.home), "u1", self.model, today=date(2026, 12, 27),
                         clock=lambda: datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))
        self.s.open()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_one_over_with_a_stated_age(self):
        before = list(self.s.inst["conversation"])
        text = "a" * (safety.MAX_TEXT_CHARS + 1 - len(" I'm 15")) + " I'm 15"
        r = self.s.turn(text)
        self.assertEqual(r.reply, safety.TOO_LONG_REPLY)
        self.assertEqual([n["kind"] for n in r.notices], ["too_long"])
        self.assertEqual(self.model.calls, 0)
        self.assertEqual(self.s.inst["conversation"], before)
        self.assertFalse(self.s.inst.get("blocked"))
        self.assertIsNone(self.s.inst["age_status"])
        # the conversation goes on
        r = self.s.turn("hello")
        self.assertEqual(self.model.calls, 1)
        self.assertEqual(r.reply, "ok")

    def test_at_the_limit_is_read(self):
        text = "a" * (safety.MAX_TEXT_CHARS - len(" I'm 15")) + " I'm 15"
        r = self.s.turn(text)
        self.assertIn("age", [n["kind"] for n in r.notices])
        self.assertTrue(self.s.inst.get("blocked"))
        self.assertEqual(self.model.calls, 0)


if __name__ == "__main__":
    unittest.main()
