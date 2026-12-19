"""Phase 13 (W3-04) SPK-07 CSV import. Expected values are literals worked out by hand."""

from __future__ import annotations

import json
import unittest

from fidune_agents import csv_import as ci
from fidune_agents.csv_import import import_csv, records, slug


def F(row, column, code):
    return {"row": row, "column": column, "code": code}


def codes(result):
    return [(f["row"], f["column"], f["code"]) for f in result["flags"]]


P = "week,session,exercise"
M = "recipe,ingredient,contains"


class Records(unittest.TestCase):
    def test_rfc4180(self):
        self.assertEqual(records(""), [])
        self.assertEqual(records("a,b\n1,2"), [["a", "b"], ["1", "2"]])
        self.assertEqual(records("a,b\r\n1,2\r\n"), [["a", "b"], ["1", "2"]])
        self.assertEqual(records('a,"b,c"\n"x\r\ny","say ""hi"""\n'), [["a", "b,c"], ["x\r\ny", 'say "hi"']])
        self.assertEqual(records('""\n,\n'), [[""], ["", ""]])
        self.assertEqual(records("a\n\n"), [["a"], [""]])

    def test_quote_errors(self):
        for text, row in (('a\nb"c\n', 1), ('"a\nb', 0), ('a\n"b"c', 1), ('"a" ,b', 0)):
            with self.subTest(text=text):
                with self.assertRaises(ci._Fatal) as cm:
                    records(text)
                self.assertEqual(cm.exception.flags, [F(row, "", "csv.quote")])

    def test_bare_cr(self):
        with self.assertRaises(ci._Fatal) as cm:
            records("a\nb\rc\n")
        self.assertEqual(cm.exception.flags, [F(1, "", "csv.cr")])
        self.assertEqual(records('"a\rb"\n'), [["a\rb"]])


class Limits(unittest.TestCase):
    def test_jobs(self):
        with self.assertRaises(ValueError):
            import_csv("tutor", P)
        with self.assertRaises(ValueError):
            import_csv("planner", b"recipe")

    def test_size_in_utf8_bytes(self):
        row = "1,A,Ổ\n"  # 7 code points, 9 bytes
        fill = P + "\n" + row * ((ci.MAX_BYTES - len(P) - 1) // 9)
        pad = ci.MAX_BYTES - len(fill.encode())
        ok = fill + "1,A," + "x" * (pad - 5) + "\n" if pad >= 5 else fill
        self.assertEqual(len(ok.encode()), ci.MAX_BYTES)
        self.assertNotIn("csv.size", [f["code"] for f in import_csv("program-coach", ok)["flags"]])
        over = ok + "x"
        self.assertEqual(import_csv("program-coach", over),
                         {"answers": {}, "flags": [F(0, "", "csv.size")], "review_required": True})

    def test_rows_limit_counts_non_blank_records(self):
        exact = P + "\n" + "1,A,Squat\n" * ci.MAX_ROWS + "\n\n"
        got = import_csv("program-coach", exact)
        self.assertEqual(len(got["answers"]["weeks"][0]["sessions"][0]["exercises"]), ci.MAX_ROWS)
        over = P + "\n" + "1,A,Squat\n" * (ci.MAX_ROWS + 1)
        self.assertEqual(import_csv("program-coach", over)["flags"], [F(0, "", "csv.rows")])
        self.assertEqual(import_csv("program-coach", over)["answers"], {})

    def test_review_always_required(self):
        for job, text in (("program-coach", ""), ("program-coach", P + "\n1,A,Squat"), ("planner", M)):
            self.assertIs(import_csv(job, text)["review_required"], True)


class Header(unittest.TestCase):
    def test_names_trimmed_and_ascii_lowercased(self):
        got = import_csv("program-coach", " WEEK\t, Session ,EXERCISE\n1,A,Squat\n")
        self.assertEqual(got["answers"]["exercises"], [{"id": "squat", "name": "Squat"}])

    def test_unknown_missing_duplicate(self):
        got = import_csv("program-coach", "week,session,exercise,notes\n1,A,Squat,x\n")
        self.assertEqual(codes(got), [(0, "notes", "csv.column"), (1, "exercise", "csv.exercise_new")])
        self.assertEqual(import_csv("program-coach", "week,session\n1,A\n")["flags"],
                         [F(0, "exercise", "csv.header")])
        self.assertEqual(import_csv("planner", "recipe,ingredient,RECIPE\n")["flags"], [F(0, "recipe", "csv.header")])
        self.assertEqual(import_csv("planner", "\ufeff")["flags"],
                         [F(0, "recipe", "csv.header"), F(0, "ingredient", "csv.header")])

    def test_bom_dropped_once(self):
        self.assertEqual(import_csv("planner", "\ufeff" + M + "\nToast,bread,none\n")["answers"]["recipes"][0]["id"],
                         "toast")
        self.assertEqual(codes(import_csv("planner", "\ufeff\ufeff" + M + "\n"))[0], (0, "\ufeffrecipe", "csv.column"))


class Rows(unittest.TestCase):
    def test_blank_and_width(self):
        got = import_csv("program-coach", P + "\n\n,,\n1,A\n1,A,Squat\n")
        self.assertEqual(codes(got), [(3, "", "csv.width"), (4, "exercise", "csv.exercise_new")])

    def test_refused_characters(self):
        for ch in ("\u0000", "\u0007", "\u000b", "\u001f", "\u007f", "\u0085", "\u009f", "\u200b", "\u202a",
                   "\u202e", "\u2060", "\u2066", "\u2069", "\ufeff", "\ud800", "\udfff", "\ufdd0", "\ufdef",
                   "\ufffe", "\uffff", "\U0001fffe", "\U0010ffff"):
            with self.subTest(cp=hex(ord(ch))):
                got = import_csv("program-coach", P + f"\n1,A,Sq{ch}uat\n")
                self.assertEqual(codes(got), [(1, "exercise", "TPL-02.text")])
                self.assertEqual(got["answers"], {"exercises": [], "weeks": []})

    def test_allowed_controls_and_emoji(self):
        self.assertFalse(any(ci.refused(c) for c in "\t\n\r\u200c\u200d\U0001f600é"))
        got = import_csv("program-coach", 'week,session,exercise,focus\n1,A,Squat,"line 1\rline 2"\n')
        self.assertEqual(got["answers"]["weeks"][0]["focus"], "line 1\nline 2")

    def test_refused_in_an_unknown_column_is_ignored(self):
        got = import_csv("program-coach", "week,session,exercise,notes\n1,A,Squat,x\u202ey\n")
        self.assertEqual(codes(got), [(0, "notes", "csv.column"), (1, "exercise", "csv.exercise_new")])

    def test_cells_nfc_and_trimmed(self):
        got = import_csv("planner", M + "\n Pho\u031b\u0309\t, ba\u0301nh ,none\n")
        r = got["answers"]["recipes"][0]
        self.assertEqual((r["id"], r["title"], r["ingredients"]), ("pho", "Phở", [{"item": "bánh"}]))

    def test_formula_cells_kept_as_text(self):
        got = import_csv("planner", M + '\n=1+1,@x,none\n"-5",+cmd,none\n')
        titles = [r["title"] for r in got["answers"]["recipes"]]
        self.assertEqual(titles, ["=1+1", "-5"])
        self.assertEqual([i["item"] for r in got["answers"]["recipes"] for i in r["ingredients"]], ["@x", "+cmd"])
        self.assertEqual([f for f in codes(got) if f[2] == "csv.formula"],
                         [(1, "recipe", "csv.formula"), (1, "ingredient", "csv.formula"),
                          (2, "recipe", "csv.formula"), (2, "ingredient", "csv.formula")])
        got = import_csv("program-coach", 'week,session,exercise,focus\n1,A,Squat,"\n=HYPERLINK()"\n')
        self.assertIn((1, "focus", "csv.formula"), codes(got))

    def test_flags_sorted_by_row(self):
        got = import_csv("program-coach", P + "\n1,A,Squat\n3,A,Squat\n")
        rows = [f["row"] for f in got["flags"]]
        self.assertEqual(rows, sorted(rows))


class Slug(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(slug("Back Squat"), "back-squat")
        self.assertEqual(slug("Đậu phụ sốt cà chua"), "dau-phu-sot-ca-chua")
        self.assertEqual(slug("  --Run / walk!! 2 "), "run-walk-2")
        self.assertEqual(slug("\uff32\uff35\uff2e"), "run")
        self.assertEqual(slug("Phở"), slug("Pho\u031b\u0309"))
        self.assertEqual(slug("烤鸡"), "")
        self.assertEqual(slug("a" * 39 + " b"), "a" * 39)
        self.assertEqual(len(slug("word " * 20)), 39)


class ProgramCoach(unittest.TestCase):
    def test_grouping_and_ids(self):
        text = ("week,session,exercise,minutes,focus\n"
                "1,Day A,Walk,5,Easy\n1,Day B,Walk,10,\n1,Day A,Run,20,\n2,Day A,Walk,5,Harder\n")
        a = import_csv("program-coach", text)["answers"]
        self.assertEqual(a["exercises"], [{"id": "walk", "name": "Walk"}, {"id": "run", "name": "Run"}])
        self.assertEqual([w["week"] for w in a["weeks"]], [1, 2])
        self.assertEqual([s["id"] for s in a["weeks"][0]["sessions"]], ["w1-day-a", "w1-day-b"])
        self.assertEqual(a["weeks"][0]["sessions"][0]["exercises"],
                         [{"exercise": "walk", "minutes": 5}, {"exercise": "run", "minutes": 20}])
        self.assertEqual((a["weeks"][0]["focus"], a["weeks"][1]["focus"]), ("Easy", "Harder"))
        self.assertEqual(list(a["weeks"][0]), ["week", "focus", "sessions"])

    def test_weeks_as_given_and_gaps(self):
        got = import_csv("program-coach", P + "\n2,A,Squat\n1,A,Squat\n4,A,Squat\n")
        self.assertEqual([w["week"] for w in got["answers"]["weeks"]], [2, 1, 4])
        self.assertEqual([f for f in codes(got) if f[2] == "csv.week_gap"], [(3, "week", "csv.week_gap")])
        got = import_csv("program-coach", P + "\n2,A,Squat\n")
        self.assertIn((1, "week", "csv.week_gap"), codes(got))

    def test_bad_weeks(self):
        for week in ("", "0", "01", "1.5", "-1", "one", "1234567890", "\u0661"):
            with self.subTest(week=week):
                got = import_csv("program-coach", P + f"\n{week},A,Squat\n")
                self.assertIn((1, "week", "csv.week"), codes(got))
                self.assertEqual(got["answers"]["weeks"], [])

    def test_columns_win_over_do(self):
        got = import_csv("program-coach", "week,session,exercise,sets,reps,rest,do\n1,A,Squat,3,8-12,90 s,5x5\n")
        self.assertEqual(got["answers"]["weeks"][0]["sessions"][0]["exercises"],
                         [{"exercise": "squat", "sets": 3, "reps": "8-12", "rest_seconds": 90}])
        self.assertIn((1, "do", "csv.do_ignored"), codes(got))

    def test_do_phrase(self):
        got = import_csv("program-coach", 'week,session,exercise,do\n1,A,Squat,"3 hiệp 8 lần, nghỉ 1 phút"\n')
        self.assertEqual(got["answers"]["weeks"][0]["sessions"][0]["exercises"],
                         [{"exercise": "squat", "sets": 3, "reps": "8", "rest_seconds": 60}])

    def test_reps_cell(self):
        for cell, want in (("8", "8"), ("8-10", "8-10"), ("60 seconds", "60 seconds"), ("\uff18", "8")):
            got = import_csv("program-coach", f"week,session,exercise,reps\n1,A,Squat,{cell}\n")
            self.assertEqual(got["answers"]["weeks"][0]["sessions"][0]["exercises"][0]["reps"], want)
        for cell, code in (("eight", "unparsed"), ("8 reps", "unparsed"), ("60 s", "unparsed"), ("08", "unparsed"),
                           ("501", "range"), ("10-8", "range"), ("0", "range"), ("3601 seconds", "range")):
            got = import_csv("program-coach", f"week,session,exercise,reps\n1,A,Squat,{cell}\n")
            self.assertIn((1, "reps", code), codes(got), cell)
            self.assertEqual(got["answers"]["weeks"][0]["sessions"][0]["exercises"], [{"exercise": "squat"}])

    def test_new_exercises_and_collisions(self):
        got = import_csv("program-coach", P + "\n1,A,Plank\n1,A,Plank\n1,A,PLANK\n1,A,PLANK\n")
        self.assertEqual(codes(got), [(1, "exercise", "csv.exercise_new"), (3, "exercise", "csv.slug_collision")])
        self.assertEqual(got["answers"]["exercises"], [{"id": "plank", "name": "Plank"}])


class Planner(unittest.TestCase):
    H = "recipe,ingredient,servings,quantity,unit,aisle,contains,minutes,keeps"

    def test_recipe_shape(self):
        got = import_csv("planner", self.H + "\nOats,oats,2,80,g,dry goods,wheat_gluten;milk;milk,10,keeps 2 days\n"
                                             "Oats,milk,,300,ml,dairy,MILK,,\n")
        self.assertEqual(got["flags"], [])
        r = got["answers"]["recipes"][0]
        self.assertEqual(list(r), ["id", "title", "servings", "minutes", "tags", "contains", "ingredients", "steps"])
        self.assertEqual(r["contains"], ["milk", "wheat_gluten"])
        self.assertEqual(r["steps"], ["Keeps 2 days in the fridge."])
        self.assertEqual(r["ingredients"][1], {"item": "milk", "qty": 300, "unit": "ml", "aisle": "dairy"})

    def test_contains_fail_closed(self):
        for cell in ("", ";", " ; "):
            got = import_csv("planner", M + f"\nToast,bread,{cell}\n")
            self.assertNotIn("contains", got["answers"]["recipes"][0])
            self.assertIn((1, "contains", "contains_missing"), codes(got))
        got = import_csv("planner", "recipe,ingredient\nToast,bread\n")
        self.assertNotIn("contains", got["answers"]["recipes"][0])
        got = import_csv("planner", M + "\nToast,bread,None\n")
        self.assertEqual(got["answers"]["recipes"][0]["contains"], [])
        got = import_csv("planner", M + "\nToast,bread,nuts\nToast,butter,milk\n")
        self.assertNotIn("contains", got["answers"]["recipes"][0])
        self.assertEqual(codes(got)[:2], [(1, "contains", "csv.allergen"), (1, "contains", "contains_missing")])

    def test_every_allergen_id_accepted(self):
        cell = ";".join(sorted(ci.ALLERGENS))
        got = import_csv("planner", M + f"\nMix,stuff,{cell}\n")
        self.assertEqual(got["answers"]["recipes"][0]["contains"], sorted(ci.ALLERGENS))

    def test_quantity_whole_numbers_only(self):
        for cell, code in (("1.5", "unparsed"), ("1/2", "unparsed"), ("1,5", None), ("0", "range"),
                           ("100001", "range"), ("\u00bd", "unparsed")):
            text = f'recipe,ingredient,quantity,contains\nR,x,"{cell}",none\n'
            got = import_csv("planner", text)
            ing = got["answers"]["recipes"][0]["ingredients"][0]
            self.assertNotIn("qty", ing, cell)
            self.assertIn((1, "quantity", code or "unparsed"), codes(got))

    def test_servings_phrase_and_conflict(self):
        got = import_csv("planner", "recipe,ingredient,servings,contains\nR,x,cho 4 người,none\nR,y,4,\nR,z,5,\n")
        self.assertEqual(got["answers"]["recipes"][0]["servings"], 4)
        self.assertEqual([f for f in codes(got) if f[2] == "csv.conflict"], [(3, "servings", "csv.conflict")])

    def test_slug_collision_merges(self):
        got = import_csv("planner", M + "\nPhở bò,x,none\nPho bo,y,\n")
        self.assertEqual(len(got["answers"]["recipes"]), 1)
        self.assertIn((2, "recipe", "csv.slug_collision"), codes(got))


class Vectors(unittest.TestCase):
    def test_cases(self):
        cs = ci.cases()
        self.assertGreaterEqual(len(cs), 20)
        self.assertEqual(len({c["name"] for c in cs}), len(cs))
        self.assertEqual({c["job"] for c in cs}, {"program-coach", "planner"})
        json.dumps(cs)
        for c in cs:
            text = c["csv"] if "csv" in c else c["csv_repeat"]["head"] + c["csv_repeat"]["row"] * c["csv_repeat"]["times"]
            got = import_csv(c["job"], text)
            if c.get("compare") == "flags":
                self.assertEqual(got["flags"], c["expect"]["flags"])
            else:
                self.assertEqual(got, c["expect"])

    def test_cases_catch_a_wrong_expectation(self):
        original = ci._case_list
        ci._case_list = lambda: [("bad", "planner", "", {"answers": {}, "flags": [], "review_required": True}, {})]
        try:
            with self.assertRaises(AssertionError):
                ci.cases()
        finally:
            ci._case_list = original


if __name__ == "__main__":
    unittest.main()
