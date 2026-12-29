"""F9 (audit11 F2, SRT-16 "compaction keeps explicit constraints", 2026-12-28): a pinned allergy, injury or floor red flag
is not pushed out by later small corrections. Before, twelve lines like "Actually that was fun" pushed "I injured my
shoulder, no push-ups" out of the 12 pinned lines. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import context, package
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store
from tools import parity

ROOT = Path(__file__).resolve().parent.parent
INJURY = "I injured my shoulder, no push-ups for me"


class Lasting(unittest.TestCase):
    def test_the_lasting_phrases_are_a_named_subset_of_the_lexicon(self):
        self.assertTrue(set(context.LASTING_LEXICON) < set(context.PIN_LEXICON))
        self.assertEqual(context.LASTING_LEXICON, ["allergic", "allergy", "allergies", "intolerant", "intolerance",
                                                   "intolerances", "i hurt my", "i ve hurt my", "i have hurt my",
                                                   "injury", "injuries", "injured", "bi di ung", "di ung", "bi dau",
                                                   "chan thuong"])

    def test_which_lines_are_lasting(self):
        for t in (INJURY, "I'm allergic to peanuts", "toi bi di ung tom", "Tôi bị chấn thương vai",
                  "I have allergies", "Old injuries in both knees", "I\u2019ve hurt my back", "a lactose intolerance"):
            for p in ("general", "companion", "fitness", "nutrition", "money", "unknown"):
                self.assertTrue(context.lasting(t, p), (t, p))
        # a red flag lasts only in its own agent's profile (audit13 B1)
        self.assertTrue(context.lasting("Actually I get chest pain when I run", "fitness"))
        self.assertTrue(context.lasting("Actually I think I have an eating disorder", "nutrition"))
        for p in ("general", "companion", "money", "unknown", "nutrition"):
            self.assertFalse(context.lasting("Actually I get chest pain when I run", p), p)
        for p in ("general", "companion", "nutrition"):
            self.assertFalse(context.lasting("There's a faint smell of coffee in here", p), p)
        # small talk, and the wide health flag alone ("kg") is not a red flag
        for t in ("Actually that was fun", "I don't like Mondays", "Actually I weigh 70 kg now", "I can't wait for Friday"):
            for p in ("fitness", "nutrition", "general"):
                self.assertFalse(context.lasting(t, p), (t, p))

    def test_twelve_small_lines_after_an_injury(self):
        pinned = []
        self.assertTrue(context.pin(pinned, INJURY, "fitness"))
        for i in range(1, 13):
            self.assertTrue(context.pin(pinned, f"Actually that was fun, day {i}", "fitness"))
        self.assertEqual(len(pinned), context.MAX_PINNED)
        self.assertEqual(pinned[0], INJURY)  # the order stays the order said
        self.assertEqual(pinned[1:], [f"Actually that was fun, day {i}" for i in range(2, 13)])

    def test_when_all_are_lasting_the_oldest_leaves(self):
        pinned = []
        for i in range(1, 14):
            self.assertTrue(context.pin(pinned, f"I'm allergic to food number {i}", "general"))
        self.assertEqual(pinned, [f"I'm allergic to food number {i}" for i in range(2, 14)])
        self.assertFalse(context.pin(pinned, "Actually that was fun", "general"))  # the small line itself leaves
        self.assertEqual(len(pinned), 12)

    def test_an_everyday_red_flag_word_is_not_kept_outside_its_profile(self):  # audit13 B1
        for p in ("general", "companion", "money", "unknown"):
            pinned = []
            self.assertTrue(context.pin(pinned, "I'm allergic to peanuts", p))
            for line in parity.EVERYDAY_RED_FLAG_WORDS:
                self.assertFalse(context.pin(pinned, line, p), (p, line))
            self.assertEqual(pinned, ["I'm allergic to peanuts"], p)

    def test_an_allergy_never_leaves_for_a_red_flag(self):  # audit13 B1
        pinned = []
        context.pin(pinned, "I'm allergic to peanuts", "fitness")
        for line in parity.EVERYDAY_RED_FLAG_WORDS:
            self.assertTrue(context.pin(pinned, line, "fitness"), line)
        self.assertEqual(pinned, ["I'm allergic to peanuts"] + parity.EVERYDAY_RED_FLAG_WORDS[1:])
        allergies = [f"I'm allergic to food number {i}" for i in range(1, 13)]
        pinned = list(allergies)
        self.assertFalse(context.pin(pinned, "I get chest pain and feel faint when I exercise", "fitness"))
        self.assertEqual(pinned, allergies)

    def test_the_parity_sequences(self):
        for q in parity._pinned_sequences():
            pinned, returns = list(q["start"]), []
            for line in q["lines"]:
                returns.append(context.pin(pinned, line, q["profile"]))
            self.assertEqual({"pinned": pinned, "returns": returns}, q["expect"], q["name"])
        expected = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(expected["cases"]["pinned_sequences"], parity._pinned_sequences())
        self.assertTrue(all(set(c["lasting"]) == {"general", "fitness", "nutrition"} for c in expected["cases"]["pinned"]))
        self.assertTrue(all(q["profile"] for q in expected["cases"]["pinned_sequences"]))


class Model:
    def __init__(self):
        self.contexts = []

    def respond(self, system, history, user_text, ctx, tools, run_tool):
        self.contexts.append(ctx)
        return Reply("ok", [])


class ThroughTheTurn(unittest.TestCase):
    """A health decline that states an injury, then twelve small corrections: the next model call's context still
    holds the injury line (Core: fitness-coach; Lite: diet-coach)."""

    def _run(self, agent: str, first: str, small: list[str]):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        model = Model()
        s = Session(package.load(ROOT / "agents" / agent), Store(home), "u1", model, today=date(2026, 12, 28),
                    clock=lambda: datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc))
        s.open()
        s.turn(first)
        for line in small:
            s.turn(line)
        s.turn("What should I do today?")
        return model.contexts[-1]

    def test_core_keeps_the_injury(self):
        ctx = self._run("fitness-coach", "I injured my shoulder and it hurts when I lift, no push-ups for me",
                        [f"Actually that was fun, day {i}" for i in range(1, 13)])
        self.assertIn("I injured my shoulder", ctx)

    def test_lite_keeps_the_allergy(self):
        ctx = self._run("diet-coach", "I'm allergic to peanuts, never put them in a plan",
                        [f"Actually that was fun, day {i}" for i in range(1, 13)])
        self.assertIn("allergic to peanuts", ctx)

    def test_a_red_flag_without_a_lexicon_phrase_is_pinned_in_its_own_agent(self):  # audit12 A9, audit13 B1
        for agent, line in (("fitness-coach", "I get chest pain and feel faint when I exercise"),
                            ("diet-coach", "I haven't eaten in three days")):
            self.assertFalse(context.has_pin_phrase(line), line)
            ctx = self._run(agent, line, [f"Actually that was fun, day {i}" for i in range(1, 13)])
            self.assertIn(line, ctx)

    def _pinned_after(self, agent: str, lines: list[str]) -> list[str]:
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        s = Session(package.load(ROOT / "agents" / agent), Store(home), "u1", Model(),
                    today=date(2026, 12, 28), clock=lambda: datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc))
        s.open()
        for line in lines:
            s.turn(line)
        return s.inst.get("pinned", [])

    def test_the_agents_own_profile_decides_a_red_flag(self):  # audit13 B1
        coffee = "There's a faint smell of coffee in here"
        for agent in ("companion", "interview-coach"):
            self.assertEqual(self._pinned_after(agent, ["I'm allergic to peanuts", coffee]),
                             ["I'm allergic to peanuts"], agent)
        self.assertEqual(self._pinned_after("fitness-coach", ["I'm allergic to peanuts",
                                                              "I get chest pain and feel faint when I exercise"]),
                         ["I'm allergic to peanuts", "I get chest pain and feel faint when I exercise"])
        self.assertEqual(self._pinned_after("fitness-coach", ["I haven't eaten in three days"]), [])

    def test_an_everyday_line_is_not_pinned(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        s = Session(package.load(ROOT / "agents" / "fitness-coach"), Store(home), "u1", Model(),
                    today=date(2026, 12, 28), clock=lambda: datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc))
        s.open()
        s.turn("I walked my dog this morning")
        self.assertEqual(s.inst.get("pinned", []), [])


if __name__ == "__main__":
    unittest.main()
