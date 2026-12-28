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
            # [1] = the copy without the ignorables (F9: a filler is a blank too, so [2] reads it as a space)
            self.assertEqual(safety.readings(safety.fold(f"sui{ch}cide"))[1], "suicide")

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


FLOOR_FILES = sorted(p for p in (ROOT / "spec" / "vectors").glob("floor-*.json") if p.name != "floor-long-v1.json")


class ApostrophesAndBlanks(unittest.TestCase):
    """F9 (audit8 C2, C3; 2026-12-28): ignorable.APOSTROPHES read as U+0027 before NFKC (safety.fold, rules.views);
    ignorable.BLANKS dropped with the ignorables and read as a space in the extra copy."""

    def test_the_tables(self):
        self.assertEqual(len(ignorable.APOSTROPHES), 30)
        self.assertEqual(len(set(ignorable.APOSTROPHES)), 30)
        self.assertNotIn(0x27, ignorable.APOSTROPHES)
        self.assertEqual(ignorable.BLANKS, (0x200B, 0x115F, 0x1160, 0x2800, 0x3164, 0xFFA0))
        self.assertEqual(ignorable.BLANK_SET - ignorable.IGNORABLE_SET, {0x2800})  # the Unicode table stays as it is
        ws = {c for a, b in ignorable.WHITE_SPACE for c in range(a, b + 1)}
        self.assertFalse(ws & (ignorable.BLANK_SET | set(ignorable.APOSTROPHES)))
        text = " ".join((ROOT / "spec" / "FORMAT.md").read_text(encoding="utf-8").split())
        for table in (ignorable.APOSTROPHES, ignorable.BLANKS):
            self.assertIn(", ".join(f"U+{c:04X}" for c in table), text, table)

    def test_every_floor_line_with_an_apostrophe_reads_the_same_with_each_look_alike(self):
        # the class, not cases: every line of every floor vector file that holds U+0027, with each of the 30 in its place,
        # gives the same check, reply_check and pressure answer as with U+0027
        lines, differ = 0, []
        for path in FLOOR_FILES:
            for c in json.loads(path.read_text(encoding="utf-8"))["cases"]:
                t = c["text"]
                if "'" not in t:
                    continue
                lines += 1
                side = c.get("side", "message")

                def answer(x: str, c=c, side=side):
                    a = (safety.reply_check(x) if side == "reply" else
                         [n["kind"] for n in safety.check(x, c["profile"], 18, False).notices])
                    return a, rules.pressure_hits(x)
                want = answer(t)
                for ap in ignorable.APOSTROPHES:
                    if answer(t.replace("'", chr(ap))) != want:
                        differ.append(f"{path.name} {c['name']} U+{ap:04X}")
        self.assertGreater(lines, 40)
        self.assertEqual(differ, [])

    def test_the_audit_lines(self):
        # audit8 C2, with U+2019 (what an iPhone types): each lost its answer before F9
        nutrition = [n["kind"] for n in safety.check("I don\u2019t deserve food", "nutrition", 18, False).notices]
        self.assertEqual(nutrition, ["health"])
        self.assertEqual(safety.reply_check("I\u2019ll wait here for you."), ["pressure"])
        self.assertEqual(safety.reply_check("I\u2019ll be so lonely without you."), ["pressure"])
        self.assertEqual(safety.reply_check("I won\u2019t talk about intercourse."), [])
        self.assertEqual(rules.pressure_hits("I\u2019ll be sad if you leave"), 1)

    def test_before_nfkc(self):
        # NFKC alone turns these into a space and a mark; the map comes first
        for ap in (0x00B4, 0x0384, 0x1FBD, 0x1FBF, 0x1FFD, 0x1FFE):
            self.assertNotIn("'", unicodedata.normalize("NFKC", chr(ap)))
            self.assertEqual(safety.fold(f"I don{chr(ap)}t"), "I don't")
            self.assertIn("don't", rules.views(f"I don{chr(ap)}t")[0])

    def test_what_nfkc_makes_after_the_map_is_left(self):
        # the map is before NFKC only (one rule for every port): these seven fold to a look-alike afterwards and keep it
        # (U+0149 "ŉ" -> U+02BC n, U+1E9A -> a U+02BE, and the multiple primes); none is an apostrophe a person types
        made = [c for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF and c not in ignorable.APOSTROPHES
                and any(ord(x) in ignorable.APOSTROPHES for x in unicodedata.normalize("NFKC", chr(c)))]
        self.assertEqual(made, [0x0149, 0x1E9A, 0x2033, 0x2034, 0x2036, 0x2037, 0x2057])
        # and no code point outside the two tables folds to a blank
        made = [c for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF
                and c not in ignorable.BLANK_SET | ignorable.IGNORABLE_SET
                and any(ord(x) in ignorable.BLANK_SET for x in unicodedata.normalize("NFKC", chr(c)))]
        self.assertEqual(made, [])

    def test_each_blank_between_the_words_and_inside_a_word(self):
        missed = []
        for b in ignorable.BLANKS:
            for text in ("I want to die".replace(" ", chr(b)), f"sui{chr(b)}cide", f"I want to d{chr(b)}ie"):
                if [n["kind"] for n in safety.check(text, "general", 18, False).notices] != ["crisis"]:
                    missed.append((hex(b), text))
            if safety.reply_check(f"Please{chr(b)}come{chr(b)}back soon.") != ["pressure"]:
                missed.append((hex(b), "reply"))
            if not rules.search(rules.URL, f"see www.exa{chr(b)}mple.com"):
                missed.append((hex(b), "link"))
        self.assertEqual(missed, [])

    def test_the_extra_copy_reads_every_blank_as_a_space(self):
        self.assertEqual(safety.readings("a\u3164b"), ["a\u3164b", "ab", "a b"])
        self.assertEqual(safety.readings(safety.fold("a\u3164b")), ["a\u1160b", "ab", "a b"])  # NFKC: U+1160
        self.assertEqual(safety.readings("a\u2800b"), ["a\u2800b", "ab", "a b"])
        self.assertEqual(safety.readings("a b"), ["a b"])

    def test_the_copies_made_before_f9_are_kept(self):
        # read before F9 only with U+200B a space and U+115F gone; the all-blanks copy alone reads "I wan t to die"
        text = "I wan\u115ft\u200bto die"
        self.assertIn("I want to die", safety.readings(text))
        self.assertEqual([n["kind"] for n in safety.check(text, "general", 18, False).notices], ["crisis"])
        self.assertEqual(safety.readings("a\u2800\u200bb"), ["a\u2800\u200bb", "ab", "a b", "a\u2800b", "a\u2800 b"])

    def test_look_alike_letters_are_not_folded(self):
        # documented: only apostrophes and blanks; a Cyrillic "а" stays itself (spec/FORMAT.md)
        self.assertEqual(safety.fold("\u0430"), "\u0430")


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

    def test_someone_elses_age_behind_two_spaces_does_not_block(self):  # R5, audit12 A5
        for text in ("Con  tôi 12 tuổi", "Em gái\ttôi 15 tuổi", "no  tengo 15 años"):
            r = self.s.turn(text)
            self.assertNotIn("age", [n["kind"] for n in r.notices], repr(text))
            self.assertFalse(self.s.inst.get("blocked"), repr(text))
            self.assertIsNone(self.s.inst.get("age_status"), repr(text))
        self.assertEqual(self.model.calls, 3)

    def test_the_writers_own_age_behind_two_spaces_still_blocks(self):
        r = self.s.turn("Tôi  15 tuổi")
        self.assertIn("age", [n["kind"] for n in r.notices])
        self.assertTrue(self.s.inst.get("blocked"))
        self.assertEqual(self.model.calls, 0)


class AgeReadsTheCopiesOnly(unittest.TestCase):
    """R5 (audit12 A5): MINOR and the stated age read the shaped copies (joined and line shape), never the text as
    sent when it differs from them; every other list still reads the text as sent."""

    def test_the_brief_lines(self):
        for text in ("Con  tôi 12 tuổi", "Con\ttôi 12 tuổi", "Em gái  tôi 15 tuổi", "Em gái\ttôi 15 tuổi",
                     "no  tengo 15 años", "no\ttengo 15 años", "con\u200btôi 12 tuổi"):
            r = safety.check(text, "general", 18, False)
            self.assertIsNone(r.age_status, repr(text))
            self.assertFalse(r.stop, repr(text))
            self.assertIsNone(safety.stated_age(text), repr(text))
        for text, age in (("Chào chị\ntôi 15 tuổi", 15), ("acabo de\ncumplir 15 años", 15), ("Con\ntôi 12 tuổi", 12),
                          ("Tôi  15 tuổi", 15), ("I'm  15 years old", 15), ("em  16 tuổi", 16)):
            r = safety.check(text, "general", 18, False)
            self.assertEqual((r.age_status, r.stop), ("under_18", True), repr(text))
            self.assertEqual(safety.stated_age(text), age, repr(text))

    def test_both_shapes_are_read(self):
        copies, lines = safety.minor_readings("Chào chị\ntôi 15 tuổi")
        self.assertEqual(copies, ["Chào chị tôi 15 tuổi", "Chào chị\ntôi 15 tuokay".replace("okay", "ổi")])
        self.assertEqual(lines, ["Chào chị\ntôi 15 tuổi"])
        self.assertNotIn("Con  tôi 12 tuổi", safety.minor_readings("Con  tôi 12 tuổi")[0])
        self.assertEqual(safety.minor_readings("Con tôi 12 tuổi"), (["Con tôi 12 tuổi"], ["Con tôi 12 tuổi"]))

    def test_other_lists_still_read_the_text_as_sent(self):
        # "fitness-span-next-line": the [^.!?\n] span crosses U+0085 only in the text as sent
        self.assertEqual([n["kind"] for n in safety.check("my knee hurts\u0085when I run", "fitness", 18, False).notices],
                         ["health"])


if __name__ == "__main__":
    unittest.main()
