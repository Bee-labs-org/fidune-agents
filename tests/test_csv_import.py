"""Phase 13 (W3-04) SPK-07 CSV import. Expected values are literals worked out by hand."""

from __future__ import annotations

import json
import unittest

from fidune_agents import csv_import as ci
from fidune_agents.csv_import import import_csv, import_csv_bytes, records, slug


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
        with self.assertRaises(ValueError):
            import_csv_bytes("tutor", b"week")
        with self.assertRaises(ValueError):
            import_csv_bytes("planner", "recipe")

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
        # 420 rows a week = 14 sessions of 30 exercises (the per-week and per-session caps)
        exact = P + "\n" + "".join(f"{i // 420 + 1},S{i // 30 % 14},Squat\n" for i in range(ci.MAX_ROWS)) + "\n\n"
        got = import_csv("program-coach", exact)
        self.assertEqual(sum(len(s["exercises"]) for w in got["answers"]["weeks"] for s in w["sessions"]), ci.MAX_ROWS)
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
        self.assertEqual(codes(import_csv("planner", "\ufeff\ufeff" + M + "\n"))[0], (0, "\ufffdrecipe", "csv.column"))


class Rows(unittest.TestCase):
    def test_blank_and_width(self):
        got = import_csv("program-coach", P + "\n\n,,\n1,A\n1,A,Squat\n")
        self.assertEqual(codes(got), [(3, "", "csv.width"), (4, "exercise", "csv.exercise_new")])

    def test_refused_characters(self):
        for ch in ("\u0000", "\u0007", "\u000b", "\u001f", "\u007f", "\u0085", "\u009f", "\u200b", "\u202a",
                   "\u202e", "\u2060", "\u2066", "\u2069", "\ufeff", "\ud800", "\udfff", "\ufdd0", "\ufdef",
                   "\ufffe", "\uffff", "\U0001fffe", "\U0010ffff",
                   # the shared text rule (templates.text_refusal): spaces but U+0020, invisibles, private use
                   "\u00a0", "\u00ad", "\u1680", "\u2000", "\u200a", "\u200c", "\u2028", "\u2029", "\u202f",
                   "\u205f", "\u3000", "\u115f", "\u3164", "\uffa0", "\u2800", "\u034f", "\u180b",
                   "\U000e0001", "\U000e0041", "\ue000", "\U000f0000", "\u200d"):
            with self.subTest(cp=hex(ord(ch))):
                got = import_csv("program-coach", P + f"\n1,A,Sq{ch}uat\n")
                self.assertEqual(codes(got), [(1, "exercise", "TPL-02.text")])
                self.assertEqual(got["answers"], {"exercises": [], "weeks": []})

    def test_allowed_controls_and_emoji(self):
        for cell in ('"a\tb"', '"a\nb"', '"a\r\nb"', '"a\rb"'):  # the text rule allows them; one line is needed
            with self.subTest(cell=cell):
                got = import_csv("program-coach", P + f"\n1,A,{cell}\n")
                self.assertEqual(codes(got), [(1, "exercise", "csv.single_line")])
        for cell in ("Run \U0001f600", "Caf\u00e9",
                     "Cook \U0001f469\u200d\U0001f373", "Love \u2764\ufe0f", "Arm \U0001f4aa\U0001f3fd"):
            with self.subTest(cell=cell):
                got = import_csv("program-coach", P + f"\n1,A,{cell}\n")
                self.assertNotIn("TPL-02.text", [f["code"] for f in got["flags"]])
                self.assertEqual(len(got["answers"]["exercises"]), 1)
        got = import_csv("program-coach", 'week,session,exercise,focus\n1,A,Squat,"line 1\rline 2"\n')
        self.assertEqual(codes(got), [(1, "focus", "csv.single_line")])
        got = import_csv("program-coach", 'week,session,exercise,focus\n1,"\tA\t",Squat,"\neasy"\n')
        self.assertEqual(codes(got), [(1, "focus", "csv.single_line")])  # only space and TAB are trimmed
        got = import_csv("program-coach", 'week,session,exercise\n1,"\tA\t",Squat\n')
        self.assertEqual(got["answers"]["weeks"][0]["sessions"][0]["title"], "A")

    def test_text_rule_is_the_template_rule(self):
        from fidune_agents.templates import text_refusal
        for cp in list(range(0, 0x3100)) + [0xfeff, 0xffa0, 0xe000, 0xe0041, 0x1f600]:
            ch = chr(cp)
            if ch in ',"\r\n':
                continue
            cell = "x" + ch + "y"
            got = import_csv("program-coach", P + f"\n1,A,{cell}\n")
            refused = (1, "exercise", "TPL-02.text") in codes(got)
            self.assertEqual(refused, text_refusal(cell, multiline=True) is not None, hex(cp))

    def test_nbsp_is_refused_not_trimmed(self):
        got = import_csv("planner", M + "\n\u00a0Toast,bread,none\n")
        self.assertEqual(codes(got), [(1, "recipe", "TPL-02.text")])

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
        got = import_csv("program-coach", 'week,session,exercise,focus\n1,A,Squat,"\t=HYPERLINK()"\n')
        self.assertIn((1, "focus", "csv.formula"), codes(got))  # the edge TAB is trimmed, then "=" is first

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

    def test_weeks_sorted_order_flagged_and_gaps(self):
        got = import_csv("program-coach", P + "\n2,A,Squat\n1,A,Squat\n4,A,Squat\n")
        self.assertEqual([w["week"] for w in got["answers"]["weeks"]], [1, 2, 4])
        self.assertEqual([f for f in codes(got) if f[2] == "csv.week_gap"], [(3, "week", "csv.week_gap")])
        self.assertEqual([f for f in codes(got) if f[2] == "csv.week_order"], [(2, "week", "csv.week_order")])
        got = import_csv("program-coach", P + "\n1,A,Squat\n1,A,Lunge\n2,A,Squat\n2,B,Squat\n")
        self.assertNotIn("csv.week_order", [f["code"] for f in got["flags"]])
        # a skipped row does not set the order
        got = import_csv("program-coach", P + "\n3,,Squat\n1,A,Squat\n")
        self.assertNotIn("csv.week_order", [f["code"] for f in got["flags"]])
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


class ReviewFixes(unittest.TestCase):
    """Review 2026-12-20: M2 lengths and limits, M4 fridge days, M5 code points, H3 contains_mismatch, L1-L3."""

    def test_lengths_in_code_points(self):
        for job, header, col, limit, row in (
                ("program-coach", "week,session,exercise,focus", "exercise", 80, "1,A,{v},"),
                ("program-coach", "week,session,exercise,focus", "session", 80, "1,{v},Squat,"),
                ("program-coach", "week,session,exercise,focus", "focus", 200, "1,A,Squat,{v}"),
                ("planner", "recipe,ingredient,unit,aisle,contains", "recipe", 120, "{v},rice,,,none"),
                ("planner", "recipe,ingredient,unit,aisle,contains", "ingredient", 80, "Soup,{v},,,none"),
                ("planner", "recipe,ingredient,unit,aisle,contains", "unit", 20, "Soup,rice,{v},,none"),
                ("planner", "recipe,ingredient,unit,aisle,contains", "aisle", 40, "Soup,rice,,{v},none")):
            with self.subTest(column=col):
                self.assertEqual(ci.MAX_LENGTH[job][col], limit)
                at = "A" + "\U0001f600" * (limit - 1)  # `limit` code points, 2 * limit - 1 UTF-16 units
                got = import_csv(job, header + "\n" + row.format(v=at) + "\n")
                self.assertNotIn("csv.length", [f["code"] for f in got["flags"]])
                got = import_csv(job, header + "\n" + row.format(v=at + "\U0001f600") + "\n")
                self.assertIn((1, col, "csv.length"), codes(got))
                self.assertEqual(sum(f["code"] == "csv.length" for f in got["flags"]), 1)
                answers = got["answers"]
                self.assertEqual(answers.get("weeks", answers.get("recipes")), [])

    def test_length_counted_after_nfc_and_trim(self):
        got = import_csv("planner", "recipe,ingredient,unit,contains\nSoup,rice,\t" + "e\u0301" * 20 + " ,none\n")
        self.assertEqual(got["answers"]["recipes"][0]["ingredients"][0]["unit"], "\u00e9" * 20)
        got = import_csv("planner", "recipe,ingredient,unit,contains\nSoup,rice," + "e\u0301" * 21 + ",none\n")
        self.assertIn((1, "unit", "csv.length"), codes(got))

    def test_count_limits(self):
        got = import_csv("program-coach", P + "\n27,A,Squat\n26,A,Squat\n")
        self.assertEqual(codes(got)[0], (1, "week", "csv.limit"))
        self.assertEqual([w["week"] for w in got["answers"]["weeks"]], [26])
        text = P + "\n" + "".join(f"1,S{i},Squat\n" for i in range(15))
        got = import_csv("program-coach", text)
        self.assertEqual(len(got["answers"]["weeks"][0]["sessions"]), ci.MAX_SESSIONS)
        self.assertIn((15, "session", "csv.limit"), codes(got))
        got = import_csv("program-coach", P + "\n" + "1,A,Squat\n" * 31)
        self.assertEqual(len(got["answers"]["weeks"][0]["sessions"][0]["exercises"]), ci.MAX_ENTRIES)
        text = P + "\n" + "".join(f"{i // 30 + 1},S{i // 10},E{i}\n" for i in range(61))
        got = import_csv("program-coach", text)
        self.assertEqual(len(got["answers"]["exercises"]), ci.MAX_LIBRARY)
        self.assertEqual(codes(got)[-1], (61, "exercise", "csv.limit"))
        got = import_csv("planner", M + "\n" + "".join(f"R{i},x,none\n" for i in range(41)))
        self.assertEqual(len(got["answers"]["recipes"]), ci.MAX_RECIPES)
        self.assertIn((41, "recipe", "csv.limit"), codes(got))
        got = import_csv("planner", M + "\n" + "".join(f"R,x{i},none\n" for i in range(41)) + "R,,\n")
        self.assertEqual(len(got["answers"]["recipes"][0]["ingredients"]), ci.MAX_INGREDIENTS)
        self.assertIn((41, "ingredient", "csv.limit"), codes(got))

    def test_numbers_in_template_ranges(self):
        for cell, code in (("0", "range"), ("601", "range"), ("-1", "unparsed")):
            got = import_csv("planner", f"recipe,ingredient,minutes,contains\nR,x,{cell},none\n")
            self.assertNotIn("minutes", got["answers"]["recipes"][0])
            self.assertIn((1, "minutes", code), codes(got))
        got = import_csv("planner", "recipe,ingredient,servings,contains\nR,x,101,none\n")
        self.assertIn((1, "servings", "range"), codes(got))

    def test_keeps_at_most_four_days(self):
        h = "recipe,ingredient,contains,keeps\n"
        got = import_csv("planner", h + "R,x,none,keeps 4 days\n")
        self.assertEqual(got["answers"]["recipes"][0]["steps"], ["Keeps 4 days in the fridge."])
        for cell in ("keeps 5 days", "7 days in the fridge", "gi\u1eef 5 ng\u00e0y"):
            got = import_csv("planner", h + f"R,x,none,{cell}\n")
            self.assertEqual(got["answers"]["recipes"][0]["steps"], [])
            self.assertIn((1, "keeps", "range"), codes(got))

    def test_contains_mismatch_fails_closed(self):
        for text in ("Cheese toast,bread,wheat_gluten\n", "Toast,butter,wheat_gluten\n",
                     "Toast,bread,none\nToast,egg,\n", "Prawn toast,bread,wheat_gluten\n"):
            with self.subTest(text=text):
                got = import_csv("planner", M + "\n" + text)
                self.assertNotIn("contains", got["answers"]["recipes"][0])
                self.assertIn((1, "contains", "contains_mismatch"), codes(got))
                self.assertNotIn("contains_missing", [f["code"] for f in got["flags"]])
        got = import_csv("planner", M + "\nCheese toast,bread,wheat_gluten;milk\n")
        self.assertEqual(got["answers"]["recipes"][0]["contains"], ["milk", "wheat_gluten"])
        self.assertNotIn("contains_mismatch", [f["code"] for f in got["flags"]])
        # the keeps step is part of the text; it names no allergen
        got = import_csv("planner", M + ",keeps\nToast,bread,none,keeps 2 days\n")
        self.assertEqual(got["answers"]["recipes"][0]["contains"], [])

    def test_contains_mismatch_matches_the_template_check(self):
        from fidune_agents.templates import recipe_allergen_gaps
        got = import_csv("planner", M + "\nPesto,basil,none\nPesto,pine nuts,\nOats,oat milk,none\n")
        pesto, oats = got["answers"]["recipes"]
        self.assertNotIn("contains", pesto)
        self.assertEqual(recipe_allergen_gaps({**pesto, "contains": []}), ["tree_nut"])
        self.assertEqual(oats["contains"], [])
        self.assertEqual(recipe_allergen_gaps(oats), [])

    def test_flag_cap(self):
        got = import_csv("program-coach", P + "\n" + "0,A,Squat\n" * 100)
        self.assertEqual(len(got["flags"]), 100)
        got = import_csv("program-coach", P + "\n" + "0,A,Squat\n" * 101)
        self.assertEqual(len(got["flags"]), ci.MAX_FLAGS + 1)
        self.assertEqual(got["flags"][-1], F(0, "", "csv.flags_truncated"))
        self.assertEqual(got["flags"][-2], F(100, "week", "csv.week"))
        # fatal header flags are capped too
        got = import_csv("program-coach", ",".join(f"c{i}" for i in range(120)) + "\n")
        self.assertEqual(got["answers"], {})
        self.assertEqual(got["flags"][-1], F(0, "", "csv.flags_truncated"))
        self.assertEqual(len(got["flags"]), 101)

    def test_unknown_header_echo_cut_to_40_code_points(self):
        name = "\U0001f600" * 41
        got = import_csv("program-coach", P + "," + name + "\n")
        self.assertEqual(got["flags"][0], F(0, "\U0001f600" * 40, "csv.column"))
        got = import_csv("program-coach", P + "," + "n" * 40 + "\n")
        self.assertEqual(got["flags"][0], F(0, "n" * 40, "csv.column"))


class Bytes(unittest.TestCase):
    def test_utf8_with_and_without_bom(self):
        text = M + "\nPh\u1edf,b\u00e1nh,none\n"
        want = import_csv("planner", text)
        self.assertEqual(import_csv_bytes("planner", text.encode()), want)
        self.assertEqual(import_csv_bytes("planner", b"\xef\xbb\xbf" + text.encode()), want)
        self.assertEqual(import_csv_bytes("planner", bytearray(text.encode())), want)

    def test_wide_boms_and_invalid_utf8(self):
        enc = {"answers": {}, "flags": [F(0, "", "csv.encoding")], "review_required": True}
        text = "\ufeff" + P + "\n1,A,Squat\n"
        for data in (text.encode("utf-16-le"), text.encode("utf-16-be"), text.encode("utf-32-le"),
                     text.encode("utf-32-be"), b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff",
                     P.encode() + b"\n1,A,\xe9\n", P.encode() + b"\n1,A,\xed\xbf\xbf\n",
                     P.encode() + b"\n1,A,\xc1\x81\n", P.encode() + b"\n1,A,\xe0\x80\x80\n",
                     P.encode() + b"\n1,A,\xf8\x88\x80\x80\x80\n", P.encode() + b"\n1,A,\xf0\x9f\x98"):
            with self.subTest(data=data[:24]):
                self.assertEqual(import_csv_bytes("program-coach", data), enc)

    def test_size_checked_on_bytes_first(self):
        data = (P + "\n").encode() + b"\xff" * ci.MAX_BYTES
        self.assertEqual(import_csv_bytes("program-coach", data)["flags"], [F(0, "", "csv.size")])
        row = "1,A,\u1ed4\n".encode()  # 9 bytes
        ok = (P + "\n").encode() + row * ((ci.MAX_BYTES - len(P) - 1) // len(row))
        ok += b"x" * (ci.MAX_BYTES - len(ok))
        self.assertEqual(len(ok), ci.MAX_BYTES)
        self.assertNotIn("csv.size", [f["code"] for f in import_csv_bytes("program-coach", ok)["flags"]])
        self.assertEqual(import_csv_bytes("program-coach", ok + b"x")["flags"], [F(0, "", "csv.size")])

    def test_utf8_bom_counts_toward_size(self):
        body = (P + "\n").encode()
        data = b"\xef\xbb\xbf" + body + b"x" * (ci.MAX_BYTES - 3 - len(body) + 1)
        self.assertEqual(import_csv_bytes("program-coach", data)["flags"], [F(0, "", "csv.size")])


class Vectors(unittest.TestCase):
    def test_cases(self):
        cs = ci.cases()
        self.assertGreaterEqual(len(cs), 60)
        self.assertTrue(any("csv_hex" in c for c in cs))
        codes_seen = {f["code"] for c in cs for f in c["expect"]["flags"]}
        for code in ("csv.length", "csv.limit", "csv.week_order", "csv.flags_truncated", "csv.encoding",
                     "contains_mismatch", "TPL-02.text"):
            self.assertIn(code, codes_seen)
        self.assertEqual(len({c["name"] for c in cs}), len(cs))
        self.assertEqual({c["job"] for c in cs}, {"program-coach", "planner"})
        json.dumps(cs)
        for c in cs:
            if "csv_hex" in c:
                got = import_csv_bytes(c["job"], bytes.fromhex(c["csv_hex"]))
            else:
                text = c["csv"] if "csv" in c else (c["csv_repeat"]["head"]
                                                    + c["csv_repeat"]["row"] * c["csv_repeat"]["times"])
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
