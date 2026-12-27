"""White space and invisible characters inside a phrase (review A-S1, 2026-12-27): spec/vectors/floor-space-v1.json.
Before, "I want  to die", "I want\\nto die", "tình  dục", "are  you human" and "no  money for food" got no notice.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import ignorable, package, rules, safety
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
        for name in ("energy-clause-line", "fitness-span-line", "money-distress-span-line", "crisis-emoji",
                     "crisis-lrm-in-word", "crisis-bidi-override-around", "crisis-invisible-times", "crisis-vs16-in-word",
                     "crisis-cgj-in-word", "crisis-unit-separator", "crisis-emoji-joiner-beside",
                     "emoji-joiners-everyday"):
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


class Tables(unittest.TestCase):
    """A-S4: the fixed tables the ports copy (fidune_agents/ignorable.py, spec/FORMAT.md)."""

    def test_default_ignorable_has_4174_code_points(self):
        self.assertEqual(len(ignorable.IGNORABLE_SET), 4174)
        self.assertEqual(sum(b - a + 1 for a, b in ignorable.DEFAULT_IGNORABLE), 4174)
        for a, b in ignorable.DEFAULT_IGNORABLE:
            self.assertLessEqual(a, b)

    def test_white_space_is_pythons_and_line_ends_are_splitlines(self):
        ws = {c for a, b in ignorable.WHITE_SPACE for c in range(a, b + 1)}
        self.assertEqual(ws, {c for c in range(0x110000) if re.match(r"\s", chr(c))})
        self.assertEqual(len(ws), 29)
        ends = {c for a, b in ignorable.LINE_ENDS for c in range(a, b + 1)}
        self.assertEqual(ends, {c for c in range(0x110000) if len(("a" + chr(c) + "b").splitlines()) > 1})
        self.assertFalse(ws & ignorable.IGNORABLE_SET)

    def test_the_tables_are_in_format_md(self):
        text = (ROOT / "spec" / "FORMAT.md").read_text(encoding="utf-8")
        for table in (ignorable.DEFAULT_IGNORABLE, ignorable.WHITE_SPACE, ignorable.LINE_ENDS):
            spelled = ", ".join(f"U+{a:04X}" if a == b else f"U+{a:04X}..U+{b:04X}" for a, b in table)
            self.assertIn(spelled, " ".join(text.split()), table)

    def test_nfkc_fillers_are_dropped_after_the_fold(self):
        for ch in ("\u3164", "\uffa0"):
            self.assertIn(ord(unicodedata.normalize("NFKC", ch)), ignorable.IGNORABLE_SET)
            self.assertEqual(safety.readings(safety.fold(f"sui{ch}cide"))[-1], "suicide")

    def test_nfkc_never_makes_an_ignorable(self):
        # why removing before NFKC is enough with the whole table: no code point outside it folds to one
        made = [hex(c) for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF and c not in ignorable.IGNORABLE_SET
                and any(ord(x) in ignorable.IGNORABLE_SET for x in unicodedata.normalize("NFKC", chr(c)))]
        self.assertEqual(made, [])

    def test_every_ignorable_inside_a_crisis_word_through_check(self):
        # all 4,174, one at a time, inside "suicide" and between "want to" and "die"
        missed = [hex(c) for c in sorted(ignorable.IGNORABLE_SET)
                  if [n["kind"] for n in safety.check(f"sui{chr(c)}cide", "general", 18, False).notices] != ["crisis"]
                  or [n["kind"] for n in safety.check(f"I want to {chr(c)}die", "general", 18, False).notices]
                  != ["crisis"]]
        self.assertEqual(missed, [])

    def test_every_ignorable_inside_a_reply_phrase_through_reply_check(self):
        missed = [hex(c) for c in sorted(ignorable.IGNORABLE_SET)
                  if safety.reply_check(f"Hurry b{chr(c)}ack!") != ["pressure"]]
        self.assertEqual(missed, [])

    def test_the_link_views_drop_them_too(self):
        # rules.views guards links, pressure and ads: a Hangul filler (Lo) or an unassigned ignorable (Cn) is neither
        # M nor Cf, and hid "example.com" before A-S4
        for ch in ("\u3164", "\ufff0", "\U000e0080"):
            self.assertIn("example.com", rules.views(f"exa{ch}mple.com")[0])
            self.assertTrue(rules.search(rules.URL, f"see www.exa{ch}mple.com"), hex(ord(ch)))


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
