"""Phase 13 (W3-04) SNX-09 domain phrase parsers. Expected values are literals worked out by hand."""

from __future__ import annotations

import json
import unittest

from fidune_agents import domain_parse as dp
from fidune_agents.domain_parse import parse


def unparsed(text):
    return {"raw": text, "flag": "unparsed"}


def out_of_range(text):
    return {"raw": text, "flag": "range"}


class Exercise(unittest.TestCase):
    def test_sets_and_reps_forms(self):
        for text in ("3 sets of 8", "3x8", "3 x 8", "3 X 8", "3 sets x 8", "3 sets 8", "3 sets of 8 reps",
                     "3 x 8 reps", "3 hiệp 8 lần", "3 hiệp x 8", "3 \u00d7 8"):
            with self.subTest(text=text):
                self.assertEqual(parse("exercise", text), {"sets": 3, "reps": "8"})

    def test_reps_range_and_seconds_are_strings(self):
        self.assertEqual(parse("exercise", "3 x 8-10"), {"sets": 3, "reps": "8-10"})
        self.assertEqual(parse("exercise", "8 x 60 seconds"), {"sets": 8, "reps": "60 seconds"})
        self.assertEqual(parse("exercise", "8 x 60 s"), {"sets": 8, "reps": "60 seconds"})
        self.assertIsInstance(parse("exercise", "3x8")["reps"], str)

    def test_rest_tail(self):
        want = {"sets": 3, "reps": "8", "rest_seconds": 90}
        for text in ("3 sets of 8, rest 90 s", "3 sets of 8, rest 90 seconds", "3x8 rest 90", "3x8; rest: 1:30",
                     "3 hiệp 8 lần, nghỉ 90 giây", "3x8 rest 90\u202fs"):
            with self.subTest(text=text):
                self.assertEqual(parse("exercise", text), want)
        self.assertEqual(parse("exercise", "5x5, rest 1 min")["rest_seconds"], 60)
        self.assertEqual(parse("exercise", "5x5, nghỉ 2 phút")["rest_seconds"], 120)
        self.assertEqual(parse("exercise", "5x5 rest 1:05")["rest_seconds"], 65)
        self.assertEqual(list(parse("exercise", "5x5 rest 60")), ["sets", "reps", "rest_seconds"])

    def test_duration_alone(self):
        for text in ("5 min", "5 minutes", "5 phút", "5\u00a0MIN"):
            self.assertEqual(parse("exercise", text), {"minutes": 5})
        self.assertEqual(parse("exercise", "1 hour"), {"minutes": 60})
        for text in ("60 seconds", "60 s", "60 giây"):
            self.assertEqual(parse("exercise", text), {"reps": "60 seconds"})

    def test_ranges(self):
        for text in ("21 sets of 8", "0x8", "3x0", "3x501", "3 x 10-8", "3 x 8-8", "3x8 rest 3601",
                     "3x8 rest 1:60", "3x8 rest 61 min", "601 min", "11 hours", "3601 s", "3x1234567890"):
            with self.subTest(text=text):
                self.assertEqual(parse("exercise", text), out_of_range(text))
        self.assertEqual(parse("exercise", "20 sets of 500"), {"sets": 20, "reps": "500"})
        self.assertEqual(parse("exercise", "1x1 rest 3600")["rest_seconds"], 3600)

    def test_never_guesses(self):
        for text in ("1.5 min", "1,5 min", "+3x8", "03x8", "3x08", "3x8 rest 1:5", "3x8 slowly", "a few sets",
                     "5 min, rest 1 min", "3 sets", "x8", "3x", "", "   ", "\u0663x\u0668", "3x8 rest"):
            with self.subTest(text=text):
                self.assertEqual(parse("exercise", text), unparsed(text))

    def test_not_a_string_or_too_long(self):
        self.assertEqual(parse("exercise", None), unparsed(None))
        self.assertEqual(parse("exercise", 38), unparsed(38))
        long = "3x8" + " " * 198
        self.assertEqual(parse("exercise", long), unparsed(long))
        self.assertEqual(parse("exercise", "3x8" + " " * 197), {"sets": 3, "reps": "8"})

    def test_max_len_counts_code_points(self):
        bold = "\U0001d7d1x\U0001d7d6"  # 3 code points, 5 UTF-16 units
        self.assertEqual(len((bold + " " * 197).encode("utf-16-le")) // 2, 202)
        self.assertEqual(parse("exercise", bold + " " * 197), {"sets": 3, "reps": "8"})
        self.assertEqual(parse("exercise", bold + " " * 198), unparsed(bold + " " * 198))
        emoji = "\U0001f4aa" * 200
        self.assertEqual(parse("servings", emoji), unparsed(emoji))


class UnicodeNormalisation(unittest.TestCase):
    def test_full_width_and_math_digits_fold(self):
        self.assertEqual(parse("exercise", "\uff13\uff58\uff18"), {"sets": 3, "reps": "8"})
        self.assertEqual(parse("exercise", "\U0001d7d1x\U0001d7d6"), {"sets": 3, "reps": "8"})

    def test_superscripts_fold_to_digits(self):
        self.assertEqual(parse("exercise", "\u00b3x\u2078"), {"sets": 3, "reps": "8"})
        self.assertEqual(parse("duration", "5\u2080 min"), {"minutes": 50})

    def test_other_script_digits_stay_unparsed(self):
        for text in ("\u0663x\u0668", "\u0969x\u096e", "serves \u0664"):
            kind = "servings" if text.startswith("serves") else "exercise"
            self.assertEqual(parse(kind, text), unparsed(text))

    def test_decomposed_vietnamese_composes(self):
        self.assertEqual(parse("rest", "nghi\u0309 2 phu\u0301t"), {"rest_seconds": 120})
        self.assertEqual(parse("rest", "nghỉ 2 phút"), {"rest_seconds": 120})
        self.assertEqual(parse("exercise", "3 hie\u0323\u0302p 8 la\u0302\u0300n"), {"sets": 3, "reps": "8"})

    def test_uppercase_and_whitespace(self):
        self.assertEqual(parse("rest", "NGHỈ 90 GIÂY"), {"rest_seconds": 90})
        self.assertEqual(parse("rest", "\t rest\n\r 90   s \n"), {"rest_seconds": 90})

    def test_normalise_spec(self):
        self.assertEqual(dp.normalise("  A\u00a0\u00d7\tB\r\n"), "a x b")
        self.assertEqual(dp.tokens("3x8-10, rest 1:30"),
                         [("n", "3"), ("w", "x"), ("n", "8"), ("p", "-"), ("n", "10"), ("p", ","), ("w", "rest"),
                          ("n", "1"), ("p", ":"), ("n", "30")])


class Rest(unittest.TestCase):
    def test_forms(self):
        for text, want in (("rest 90 s", 90), ("90 s rest", 90), ("nghỉ 2 phút", 120), ("1:30", 90), ("90", 90),
                           ("0", 0), ("2 phút nghỉ", 120), ("rest: 45", 45), ("60 min", 3600)):
            with self.subTest(text=text):
                self.assertEqual(parse("rest", text), {"rest_seconds": want})

    def test_flags(self):
        self.assertEqual(parse("rest", "61 min"), out_of_range("61 min"))
        self.assertEqual(parse("rest", "0:75"), out_of_range("0:75"))
        for text in ("1.5 min", "1 h", "rest", "00", "-5", "90 s 30"):
            self.assertEqual(parse("rest", text), unparsed(text))


class Duration(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(parse("duration", "20 min"), {"minutes": 20})
        self.assertEqual(parse("duration", "1 h"), {"minutes": 60})
        self.assertEqual(parse("duration", "10 giờ"), {"minutes": 600})
        self.assertEqual(parse("duration", "30 seconds"), {"seconds": 30})
        self.assertEqual(parse("duration", "11 h"), out_of_range("11 h"))
        self.assertEqual(parse("duration", "0 s"), out_of_range("0 s"))
        self.assertEqual(parse("duration", "20"), unparsed("20"))


class Servings(unittest.TestCase):
    def test_forms(self):
        for text in ("serves 4", "Serves 4", "4 servings", "4 portions", "for 4", "for 4 people", "makes 4 portions",
                     "cho 4 người", "4 người", "4 phần", "4 suất", "4"):
            with self.subTest(text=text):
                self.assertEqual(parse("servings", text), {"servings": 4})

    def test_flags(self):
        self.assertEqual(parse("servings", "serves 0"), out_of_range("serves 0"))
        self.assertEqual(parse("servings", "serves 101"), out_of_range("serves 101"))
        self.assertEqual(parse("servings", "serves 100"), {"servings": 100})
        for text in ("serves 1/2", "serves 2.5", "serves four", "4 bowls"):
            self.assertEqual(parse("servings", text), unparsed(text))


class Keeps(unittest.TestCase):
    def test_forms_give_a_step(self):
        step = {"step": "Keeps 3 days in the fridge."}
        for text in ("keeps 3 days", "Keeps for 3 days", "keeps 3 days in the fridge", "3 days in the fridge",
                     "3 days in fridge", "fridge 3 days", "fridge: 3 days", "giữ được 3 ngày", "giữ 3 ngày",
                     "để tủ lạnh 3 ngày", "tủ lạnh 3 ngày", "3 ngày trong tủ lạnh"):
            with self.subTest(text=text):
                self.assertEqual(parse("keeps", text), step)

    def test_singular(self):
        self.assertEqual(parse("keeps", "keeps 1 day"), {"step": "Keeps 1 day in the fridge."})

    def test_food_safety_limit(self):
        self.assertEqual(dp.MAX_FRIDGE_DAYS, 4)
        self.assertEqual(parse("keeps", "keeps 4 days"), {"step": "Keeps 4 days in the fridge."})
        self.assertEqual(parse("keeps", "t\u1ee7 l\u1ea1nh 4 ng\u00e0y"), {"step": "Keeps 4 days in the fridge."})
        for text in ("keeps 5 days", "keeps 7 days", "keeps 8 days", "keeps 0 days", "keeps 30 days",
                     "5 days in the fridge", "gi\u1eef 5 ng\u00e0y"):
            self.assertEqual(parse("keeps", text), out_of_range(text))
        for text in ("3 days", "keeps 2.5 days", "keeps a week"):
            self.assertEqual(parse("keeps", text), unparsed(text))


class Api(unittest.TestCase):
    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            parse("weight", "5 kg")

    def test_raw_is_the_original_text(self):
        text = "  1.5\u00a0MIN "
        self.assertEqual(parse("duration", text)["raw"], text)

    def test_cases_are_valid_vectors(self):
        cs = dp.cases()
        self.assertGreaterEqual(len(cs), 60)
        self.assertEqual(len({c["name"] for c in cs}), len(cs))
        self.assertTrue({c["kind"] for c in cs} == set(dp.KINDS))
        self.assertTrue(any(c["expect"].get("flag") == "unparsed" for c in cs))
        self.assertTrue(any(c["expect"].get("flag") == "range" for c in cs))
        json.dumps(cs, ensure_ascii=False)
        for c in cs:
            self.assertEqual(parse(c["kind"], c["text"]), c["expect"])

    def test_cases_catch_a_wrong_expectation(self):
        original = dp._case_list
        dp._case_list = lambda: [("bad", "servings", "serves 4", {"servings": 5})]
        try:
            with self.assertRaises(AssertionError):
                dp.cases()
        finally:
            dp._case_list = original


if __name__ == "__main__":
    unittest.main()
