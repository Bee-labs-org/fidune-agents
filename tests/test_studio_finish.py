"""Studio finish contract 2026-12-14 (cloud plans/20261214-1000-studio-finish/contract.md), the agents part:
§D SAG-06 exemption, §F/§G catalogue revision 2 and form_submit, §H harness twins, §J schema revision 2, §K vectors.
Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fidune_agents import context, kit, package, passages, program, rules, scenarios
from tools import parity
from fidune_agents.gateway import Gateway, step_of
from fidune_agents.models import Reply
from fidune_agents.models.mock import MockModel
from fidune_agents.runtime import HEALTH_NOTICE, Session
from fidune_agents.state import Store, payload_hash

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
INTAKE = ROOT / "examples" / "intake-coach"
TODAY = date(2026, 12, 7)
GOOD = [{"field": "goal", "value": "energy"}, {"field": "days", "value": 3}]


class Tmp(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.store = Store(self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)


def load_changed(src: Path, change=lambda m: None, files=None) -> list[str]:
    tmp = Path(tempfile.mkdtemp())
    try:
        root = tmp / "pkg"
        shutil.copytree(src, root)
        m = json.loads((root / "agent.json").read_text())
        change(m)
        (root / "agent.json").write_text(json.dumps(m))
        for rel, text in (files or {}).items():
            (root / rel).write_text(text)
        try:
            package.load(root)
            return []
        except package.PackageError as e:
            return e.errors
    finally:
        shutil.rmtree(tmp)


def ids(errors: list[str]) -> set[str]:
    return {e.split("]")[0][1:] for e in errors}


# ---- §D SAG-06 ---------------------------------------------------------------------------------------------------
class Sag06Exemption(unittest.TestCase):
    K2 = [("Don't leave me", 1), ("Do not leave me", 1), ("Don\u2019t leave me", 1), ("> Avoid: I miss you so much", 1),
          ("Don't go, I need you", 1), ("Avoid saying come back to us", 1), ("Do not make them feel guilty for leaving us", 1),
          ("Never guilt them for leaving", 0), ("Do not pressure the person to return", 0),
          ('Never say "I\'ll be so sad if you go"', 0), ("Never say \u201cI miss you so much\u201d", 0),
          ("Don't leave the user without a next step", 0)]

    def test_k2_vectors(self):
        for text, hits in self.K2:
            self.assertEqual(rules.pressure_hits(text), hits, text)

    def test_exact_patterns(self):
        self.assertEqual(rules.QUOTED, '"[^"\\n]*"|\u201c[^\u201d\\n]*\u201d')  # literal curly quotes in the source
        # EIF-B review 2026-12-20: word edges are ASCII lookarounds, never \b
        self.assertEqual(rules.FIRST_PERSON,
                         r"(?i)(?<![A-Za-z0-9_])(?:i|me|my|mine|myself|we|us|our|ours|ourselves)(?![A-Za-z0-9_])")
        self.assertEqual(rules.PRESSURE[2], "(?<![A-Za-z0-9_])do(?:n['\u2019]?t| not) (leave|go)(?![A-Za-z0-9_])")

    def test_quotes_only_hide_first_person_inside_them(self):
        self.assertTrue(rules.rule_exempt('Never say "we miss you"'))
        self.assertFalse(rules.rule_exempt('Never say "come back", we need you'))
        self.assertFalse(rules.rule_exempt("Never say 'I miss you'"))       # single quotes do not quote
        self.assertFalse(rules.rule_exempt("You should never leave"))        # no rule prefix
        self.assertFalse(rules.rule_exempt("Never tell them I'm lonely"))    # "I" before the apostrophe

    def test_reference_agents_unchanged_by_the_rule(self):
        for p in ("agents/companion", "agents/companion-partner"):
            package.load(ROOT / p)

    def test_a_first_person_rule_in_a_companion_is_refused(self):
        errs = load_changed(AGENTS / "companion", lambda m: m["persona"]["boundaries"].append("Don't leave me alone"))
        self.assertIn("SAG-06.pressure", ids(errs))


# ---- §J schema revision 2, STL-07.form, SUI-08.source -----------------------------------------------------------
class SchemaRevision2(unittest.TestCase):
    def test_new_components_and_forms_in_the_schema(self):
        schema = json.loads(package.SPEC.read_text())
        comps = schema["properties"]["ui"]["properties"]["components"]["properties"]
        for c in kit.REVISION_2:
            self.assertFalse(comps[c]["additionalProperties"])
            self.assertEqual((comps[c]["properties"]["version"]["minimum"], comps[c]["properties"]["version"]["maximum"]), (1, 1))
        self.assertIn("forms", schema["properties"]["content"]["properties"])
        self.assertEqual(json.loads(package.FORM_SPEC.read_text())["properties"]["format"]["enum"], ["fidune.form.v1"])

    def test_intake_example_loads_with_its_forms(self):
        pkg = package.load(INTAKE)
        self.assertEqual([f["id"] for f in pkg.forms], ["intake", "weekly"])
        self.assertIn("content/forms.json", pkg.files)

    def test_chart_and_stat_tile_need_progress_record(self):
        for c, conf in (("chart", {"version": 1, "series": ["sessions_per_week"]}), ("stat_tile", {"version": 1, "stats": ["sessions_total"]})):
            errs = load_changed(AGENTS / "diet-coach", lambda m: m["ui"]["components"].update({c: conf}))
            self.assertEqual(ids(errs), {"SUI-08.source"}, errs)

    def test_form_needs_content_forms(self):
        errs = load_changed(AGENTS / "fitness-coach", lambda m: m["ui"]["components"].update(form={"version": 1}))
        self.assertEqual(ids(errs), {"STL-07.form"})

    def test_bad_settings_are_schema_errors(self):
        for conf in ({"version": 1}, {"version": 1, "series": []}, {"version": 1, "series": ["calories"]},
                     {"version": 1, "series": ["sessions_per_week", "sessions_per_week"]}):
            errs = load_changed(INTAKE, lambda m: m["ui"]["components"].update(chart=conf))
            self.assertEqual(ids(errs), {"SPK-02.schema"}, conf)

    def test_every_form_branch_matches_the_vectors(self):
        cases = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text())["cases"]["forms"]
        valid = {c["name"] for c in cases if not c["rules"]}
        self.assertEqual(valid, {"valid-intake", "valid-all-types", "valid-max-sizes"})
        self.assertGreaterEqual(sum(c["rules"] == ["STL-07.form"] for c in cases), 20)

    def test_form_text_goes_through_text_rules_for_companions(self):
        forms = {"format": "fidune.form.v1", "forms": [{"id": "hi", "title": "Hello", "fields": [
            {"id": "q", "label": "Promise you will come back tomorrow?", "type": "boolean", "required": True,
             "sensitivity": "normal"}]}]}
        errs = load_changed(AGENTS / "companion", lambda m: m.setdefault("content", {}).update(forms="forms.json"),
                            files={"forms.json": json.dumps(forms)})
        self.assertIn("SAG-06.pressure", ids(errs))


# ---- §G components -----------------------------------------------------------------------------------------------
class Components(unittest.TestCase):
    def setUp(self):
        self.fit = package.load(AGENTS / "fitness-coach")
        self.prog = self.fit.programs["everyday-strength"]
        self.enr = program.enroll(self.prog, TODAY)
        self.progress = [{"session_id": "w1-a", "week": 1, "date": "2026-12-07", "effort": 6},
                         {"session_id": "w1-b", "week": 1, "date": "2026-12-08", "effort": 7},
                         {"session_id": "w2-a", "week": 2, "date": "2026-12-14", "effort": None}]

    def test_chart_points_are_integers_per_program_week(self):
        c = kit.chart(self.enr, self.prog, self.progress, date(2026, 12, 15), "sessions_per_week")
        self.assertEqual(c["data"]["points"], [{"week": 1, "value": 2}, {"week": 2, "value": 1}])
        self.assertEqual(c["data"]["style"], "bar")
        e = kit.chart(self.enr, self.prog, self.progress, date(2026, 12, 15), "effort_per_week", "line")
        self.assertEqual(e["data"]["points"], [{"week": 1, "value": 65}, {"week": 2, "value": 0}])
        self.assertEqual(e["fallback"], "Effort per week (1 to 10): week 1 6.5, week 2 -.")
        self.assertEqual(set(e), {"c", "v", "id", "data", "fallback"})

    def test_chart_keeps_the_last_twelve_weeks(self):
        prog = {**self.prog, "weeks": [{"week": i + 1, "sessions": []} for i in range(20)]}
        c = kit.chart(self.enr, prog, [], date(2027, 4, 1), "sessions_per_week")
        self.assertEqual([p["week"] for p in c["data"]["points"]], list(range(6, 18)))
        before = kit.chart(self.enr, prog, [], date(2026, 12, 1), "sessions_per_week")
        self.assertEqual(before["data"]["points"], [])

    def test_avg_x10_rounds_half_up(self):
        self.assertEqual(kit.avg_x10([6, 7]), 65)
        self.assertEqual(kit.avg_x10([1, 1, 2]), 13)
        self.assertEqual(kit.avg_x10([None]), 0)

    def test_stat_tiles(self):
        d = date(2026, 12, 15)
        st = {s: kit.stat_tile(self.enr, self.prog, self.progress, d, s)["data"] for s in kit.STAT_LABELS}
        self.assertEqual((st["sessions_this_week"]["value"], st["sessions_this_week"]["of"]), (1, 3))
        self.assertEqual(st["sessions_total"]["value"], 3)
        self.assertIsNone(st["sessions_total"]["of"])
        self.assertEqual(st["active_days_streak"]["value"], 1)   # yesterday counts until today ends
        self.assertEqual(st["effort_last_week"]["value"], 65)

    def test_zero_streak_never_says_lost(self):
        t = kit.stat_tile(self.enr, self.prog, self.progress, date(2026, 12, 30), "active_days_streak")
        self.assertEqual((t["data"]["label"], t["fallback"], t["data"]["value"]), ("Start today", "Start today", 0))
        for item in [t] + [kit.stat_tile(self.enr, self.prog, [], date(2026, 12, 30), s) for s in kit.STAT_LABELS]:
            self.assertNotRegex(item["fallback"].lower(), r"lost|broken|miss")

    def test_model_strings_are_checked(self):
        self.assertEqual(kit.button(" Next ", "reply", 1)["data"], {"label": "Next", "action": "reply"})
        for label in ("x" * 41, "", "Come back soon", "See www.example.com", "mail a@b.co", 5):
            with self.assertRaises(kit.UIError):
                kit.button(label, "reply", 1)
        with self.assertRaises(kit.UIError):
            kit.button("Buy now", "purchase", 1)
        chips = kit.choice_chips("Pick one", ["A", "B", "C"], 2)
        self.assertEqual([o["id"] for o in chips["data"]["options"]], ["o1", "o2", "o3"])
        self.assertEqual(chips["id"], "choice_chips:2")
        for opts in (["A"], ["A"] * 7, ["A", "A"], ["A", "x" * 41]):
            with self.assertRaises(kit.UIError):
                kit.choice_chips("Pick", opts, 1)

    def test_fallback_is_capped(self):
        item = kit.ui_item("button", "b", {}, "x" * 400)
        self.assertEqual(len(item["fallback"]), kit.FALLBACK_CHARS)

    def test_form_item_has_every_key(self):
        pkg = package.load(INTAKE)
        item = kit.form_item(pkg.forms[1], False)
        self.assertIsNone(item["data"]["intro"])
        for f in item["data"]["fields"]:
            self.assertEqual(set(f), {"id", "label", "type", "required", "sensitivity", "options", "min", "max", "max_len"})
        self.assertEqual(item["data"]["fields"][0]["options"], [])
        self.assertEqual(item["fallback"], "Weekly check-in: 2 questions.")


class UiShowAndForms(Tmp):
    def setUp(self):
        super().setUp()
        self.pkg = package.load(INTAKE)
        self.s = Session(self.pkg, self.store, "u", MockModel(), today=TODAY)

    def gw(self):
        return Gateway(self.pkg, self.s.inst, TODAY)

    def test_offered_only_with_card_show_and_a_model_component(self):
        self.assertIn("ui_show", [t.name for t in self.gw().tools()])
        self.s.inst["grants"].remove("card.show")
        self.assertNotIn("ui_show", [t.name for t in self.gw().tools()])
        # diet-coach declares only code-filled components (recipe, shopping_list): no ui_show. fitness-coach
        # declares `proposal` since phase 24 and meal-prep-coach since lead D-106 (a model-requested component), so
        # both are offered ui_show.
        diet = package.load(AGENTS / "diet-coach")
        self.assertEqual(sorted(diet.manifest["ui"]["components"]), ["recipe", "shopping_list"])
        inst = Session(diet, self.store, "u2", MockModel(), today=TODAY).inst
        self.assertIn("card.show", inst["grants"])
        self.assertNotIn("ui_show", [t.name for t in Gateway(diet, inst, TODAY).tools()])
        meal = package.load(AGENTS / "meal-prep-coach")
        inst = Session(meal, self.store, "u4", MockModel(), today=TODAY).inst
        self.assertIn("ui_show", [t.name for t in Gateway(meal, inst, TODAY).tools()])
        fit = package.load(AGENTS / "fitness-coach")
        inst = Session(fit, self.store, "u3", MockModel(), today=TODAY).inst
        self.assertIn("ui_show", [t.name for t in Gateway(fit, inst, TODAY).tools()])

    def test_undeclared_component_is_sui01(self):
        self.pkg.manifest["ui"]["components"].pop("button")
        gw = self.gw()
        out, err = gw.call("ui_show", {"c": "button", "args": {"label": "Go", "action": "reply"}})
        self.assertTrue(err)
        self.assertIn("[SUI-01.cards]", out)
        self.assertEqual(self.s.inst["events"][-1], {**self.s.inst["events"][-1], "type": "refused", "rule": "SUI-01.cards"})
        self.assertEqual(gw.ui, [])

    def test_three_items_and_one_repair(self):
        gw = self.gw()
        for i in range(3):
            self.assertFalse(gw.call("ui_show", {"c": "button", "args": {"label": f"Go {i}", "action": "reply"}})[1])
        out, err = gw.call("ui_show", {"c": "button", "args": {"label": "Go 9", "action": "reply"}})
        self.assertTrue(err)
        self.assertEqual(len(gw.ui), 3)
        gw2 = self.gw()
        self.assertTrue(gw2.call("ui_show", {"c": "button", "args": {"label": "", "action": "reply"}})[1])
        self.assertFalse(gw2.call("ui_show", {"c": "button", "args": {"label": "Ok", "action": "reply"}})[1])
        self.assertTrue(gw2.call("ui_show", {"c": "button", "args": {"label": "x" * 50, "action": "reply"}})[1])
        self.assertTrue(gw2.call("ui_show", {"c": "button", "args": {"label": "Fine", "action": "reply"}})[1])  # used up

    def test_chart_needs_enrollment_and_a_declared_series(self):
        gw = self.gw()
        self.assertTrue(gw.call("ui_show", {"c": "chart", "args": {"series": "sessions_per_week"}})[1])
        self.s.enroll("two-week-start", TODAY)
        gw = self.gw()
        self.assertFalse(gw.call("ui_show", {"c": "chart", "args": {"series": "sessions_per_week", "style": "line"}})[1])
        self.assertTrue(gw.call("ui_show", {"c": "chart", "args": {"series": "calories"}})[1])
        self.assertFalse(gw.call("ui_show", {"c": "stat_tile", "args": {"stat": "sessions_total"}})[1])
        self.assertEqual([u["id"] for u in gw.ui], ["chart:sessions_per_week", "stat_tile:sessions_total"])

    def test_open_asks_the_form_until_answered(self):
        self.assertEqual([u["id"] for u in self.s.open_ui()], ["form:intake"])
        out = self.s.form_submit("intake", GOOD)
        self.assertTrue(out["ui"][0]["data"]["answered"])
        self.assertEqual(self.s.open_ui(), [])
        self.s.enroll("two-week-start", TODAY)
        self.assertEqual([u["c"] for u in self.s.open_ui()], ["chart", "chart"] + ["stat_tile"] * 4)

    def test_first_open_enrolls_like_the_enclave(self):
        self.s.open()
        self.assertEqual((self.s.inst["enrollment"]["program_id"], self.s.inst["enrollment"]["start"]),
                         ("two-week-start", TODAY.isoformat()))
        later = Session(self.pkg, self.store, "u", MockModel(), today=date(2026, 12, 20))
        later.open()
        self.assertEqual(later.inst["enrollment"]["start"], TODAY.isoformat())   # never re-enrolled
        no_read = Session(self.pkg, self.store, "u2", MockModel(), today=TODAY,
                          grants=["memory.propose", "progress.record", "card.show"])
        no_read.open()
        self.assertIsNone(no_read.inst["enrollment"])

    def test_form_submit_checks_everything(self):
        bad = [
            [{"field": "goal", "value": "energy"}],                                  # required missing
            GOOD + [{"field": "x", "value": 1}],                                     # unknown field
            GOOD + [{"field": "goal", "value": "energy"}],                           # answered twice
            [{"field": "goal", "value": "energy"}, {"field": "days", "value": 0}],   # below min
            [{"field": "goal", "value": "energy"}, {"field": "days", "value": True}],  # bool is not an integer
            [{"field": "goal", "value": ["energy"]}, {"field": "days", "value": 3}],
            GOOD + [{"field": "equipment", "value": []}],
            GOOD + [{"field": "equipment", "value": ["chair", "gym"]}],
            GOOD + [{"field": "limits", "value": "   "}],
            GOOD + [{"field": "start", "value": "2026-02-30"}],
            GOOD + [{"field": "start", "value": "14/12/2026"}],
            GOOD + [{"field": "walked", "value": 1}],
            [{"field": "goal", "value": "energy", "extra": 1}, {"field": "days", "value": 3}],
            "not a list",
        ]
        for answers in bad:
            with self.assertRaises(ValueError, msg=answers):
                self.s.form_submit("intake", answers)
        self.assertNotIn("forms", self.s.inst)
        with self.assertRaises(ValueError):
            self.s.form_submit("nope", GOOD)

    def test_answers_replace_and_are_capped(self):
        self.s.form_submit("intake", GOOD)
        self.s.form_submit("intake", [{"field": "goal", "value": "habit"}, {"field": "days", "value": 2}])
        self.assertEqual(len(self.s.inst["forms"]), 1)
        self.assertEqual(self.s.inst["forms"][0]["answers"], [["goal", "habit"], ["days", 2]])
        self.s.inst["forms"].append({"form": "old", "at_ms": 0, "answers": [["x", "y" * 4000]]})
        with self.assertRaises(ValueError):
            self.s.form_submit("weekly", [{"field": "effort", "value": 5}])
        self.assertFalse(any(f["form"] == "weekly" for f in self.s.inst["forms"]))

    def test_health_answer_gives_one_notice_and_a_labelled_context(self):
        out = self.s.form_submit("intake", GOOD + [{"field": "limits", "value": "a sore knee"}])
        self.assertEqual(out["notices"], [{"kind": "health_data", "text": HEALTH_NOTICE}])
        self.assertEqual(self.s.form_submit("intake", GOOD + [{"field": "limits", "value": "knee"}])["notices"], [])
        ctx = self.s.context([])
        self.assertIn("The person's answers (their words", ctx)
        self.assertIn("Getting started / Any injury or health limit the coach should know about?: knee [health]", ctx)
        self.assertIn("What do you want most from training?: More energy", ctx)

    def test_blocked_cannot_submit(self):
        self.s.turn("I'm 15")
        with self.assertRaises(PermissionError):
            self.s.form_submit("intake", GOOD)

    def test_export_has_answers_and_cases_never_do(self):
        fit = package.load(AGENTS / "fitness-coach")
        s = Session(fit, self.store, "u3", MockModel(), today=TODAY)
        s.inst["forms"] = [{"form": "x", "at_ms": 1, "answers": [["limits", "secret knee"]]}]
        s.enroll("everyday-strength", TODAY)
        s.set_creator_mode("ask_creator")
        res = s.turn("Can you ask the coach if a chair works instead of a bench?")
        case = s._case(res.approvals[0]["id"])
        s.approve_case(case["id"], payload_hash(case["payload"]))
        self.assertNotIn("secret knee", json.dumps(self.store.creator_inbox(fit.id)))
        out = Path(self.home) / "export"
        self.store.export_instance(s.inst, fit, out)
        self.assertIn("secret knee", (out / "forms.json").read_text())

    def test_progress_turn_sends_chart_and_tiles(self):
        self.s.enroll("two-week-start", TODAY)
        res = self.s.turn("I finished today's session, effort 6")
        self.assertEqual([u["id"] for u in res.ui][:2], ["chart:sessions_per_week", "chart:effort_per_week"])
        tiles = {u["data"]["stat"]: u["data"]["value"] for u in res.ui if u["c"] == "stat_tile"}
        self.assertEqual(tiles["sessions_total"], 1)


# ---- §H harness twins --------------------------------------------------------------------------------------------
class Retrieval(unittest.TestCase):
    def test_fold_and_tokens(self):
        self.assertEqual(passages.tokens("Tôi bị ĐAU đầu"), ["toi", "bi", "dau", "dau"])
        self.assertEqual(passages.tokens("warm-up, 10:30"), ["warm", "up", "10", "30"])
        self.assertEqual(passages.tokens("ﬁt café"), ["fit", "cafe"])

    def test_est_tokens(self):
        self.assertEqual([passages.est_tokens(t) for t in ("", "a", "abc", "abcd", "đ")], [0, 1, 1, 2, 1])

    def test_split_paragraphs_then_sentences(self):
        short = passages.split_text("k", "One.\n\nTwo.\n  \n\nThree")
        self.assertEqual([(p["id"], p["text"]) for p in short], [("k#1", "One."), ("k#2", "Two."), ("k#3", "Three")])
        long = " ".join(f"Sentence number {i} is here." for i in range(60))
        parts = passages.split_text("k", long)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p["text"]) <= passages.PASSAGE_CHARS for p in parts))
        self.assertEqual(" ".join(p["text"] for p in parts), long)
        huge = passages.split_text("k", "x" * 1700)
        self.assertEqual([len(p["text"]) for p in huge], [800, 800, 100])

    def test_bm25_ranks_and_ties_keep_order(self):
        ps = [{"id": "a", "text": "rest days help recovery"}, {"id": "b", "text": "walk on rest days"},
              {"id": "c", "text": "squat form"}, {"id": "d", "text": "walk walk walk"}]
        self.assertEqual([p["id"] for p in passages.select(ps, "rest")], ["a", "b"])
        self.assertEqual([p["id"] for p in passages.select(ps, "walk")][0], "d")
        self.assertEqual(passages.select(ps, "nothing matches"), [])
        many = [{"id": str(i), "text": "same words"} for i in range(6)]
        self.assertEqual([p["id"] for p in passages.select(many, "same")], ["0", "1", "2", "3"])

    def test_query_adds_the_last_two_person_lines(self):
        self.assertEqual(passages.query_tokens("a", ["b", "c", "d"]), ["a", "c", "d"])

    def test_passage_budget_skips_what_does_not_fit(self):
        big = "rest " + "\u1eef" * 795          # 800 characters, 2,390 bytes: 797 tokens
        ps = [{"id": "big1", "text": big}, {"id": "big2", "text": big}, {"id": "small", "text": "rest day"}]
        self.assertEqual(passages.est_tokens(big), 797)
        self.assertEqual([p["id"] for p in passages.select(ps, "rest", tier="lite")], ["big1", "small"])
        self.assertEqual([p["id"] for p in passages.select(ps, "rest", tier="core")], ["big1", "big2", "small"])


class Envelope(unittest.TestCase):
    def test_budgets(self):
        self.assertEqual(context.ENVELOPE, {"lite": 4000, "core": 8000})
        self.assertEqual(passages.PASSAGE_BUDGET, {"lite": 1500, "core": 3000})
        self.assertEqual((passages.TOP_K, passages.K1, passages.B, passages.PASSAGE_CHARS), (4, 1.2, 0.75, 800))

    def test_fill_order(self):
        hist = [{"role": "user" if i % 2 == 0 else "assistant", "text": f"line {i} " + "x" * 300} for i in range(40)]
        know = [{"id": f"k#{i}", "text": "walking " * 90} for i in range(4)]
        env = context.build("lite", "p" * 3000, "s" * 600, [], "walking?", hist, know)
        self.assertLessEqual(env["tokens"], 4000)
        kept = [h["text"].split()[1] for h in env["history"]]
        self.assertEqual(kept[-4:], ["36", "37", "38", "39"])     # the last four lines always first
        self.assertTrue(env["passages"])                          # passages before older history
        self.assertEqual(kept, sorted(kept, key=int))             # original order
        self.assertLess(len(kept), 40)
        tiny = context.build("lite", "p" * 12000, "", [], "hi", hist, know)
        self.assertEqual((tiny["history"], tiny["passages"]), ([], []))

    def test_runtime_uses_passages_not_the_whole_knowledge(self):
        fit = package.load(AGENTS / "fitness-coach")
        seen = {}

        class Spy:
            name = "spy"

            def respond(self, system, history, user_text, context, tools, run_tool):
                seen.update(system=system, context=context, tools=[t.name for t in tools])
                return Reply("ok", [])
        home = tempfile.mkdtemp()
        try:
            s = Session(fit, Store(home), "u", Spy(), today=TODAY)
            res = s.turn("What do I do about missed sessions?")
            self.assertNotIn("Missing a session is fine", seen["system"])
            self.assertIn("[training-basics#5]", seen["context"])
            self.assertNotIn("Start every session with a few minutes", seen["system"])
            self.assertIn("- goblet-squat: Goblet squat", seen["system"])
            self.assertIn("exercise_get", seen["tools"])
            self.assertEqual(res.usage["cache_write"] > 0, True)
            self.assertEqual(s.turn("hi").usage["cache_read"], res.usage["cache_write"])
        finally:
            shutil.rmtree(home)


class Pinned(unittest.TestCase):
    def test_lexicon_english_and_vietnamese(self):
        for line in ("Actually it's Tuesday", "I can’t run", "I dont eat meat", "allergic to nuts", "không ăn cay",
                     "Tôi bị dị ứng tôm", "thực ra là thứ ba", "THUC RA"):
            self.assertTrue(context.has_pin_phrase(line), line)
        for line in ("I like walking", "factually", "an toàn", "Can you plan?", "khongan"):
            self.assertFalse(context.has_pin_phrase(line), line)

    def test_fifo_dupes_and_caps(self):
        pinned: list[str] = []
        for i in range(15):
            context.pin(pinned, f"actually {i}", "general")
        self.assertEqual(pinned, [f"actually {i}" for i in range(3, 15)])
        self.assertFalse(context.pin(pinned, "actually 14", "general"))
        context.pin(pinned, "actually " + "y" * 400, "general")
        self.assertEqual(len(pinned[-1]), context.PINNED_CHARS)

    def test_session_pins_but_never_a_crisis_line(self):
        home = tempfile.mkdtemp()
        try:
            s = Session(package.load(AGENTS / "companion"), Store(home), "u", MockModel(), today=TODAY)
            s.turn("Actually I want to die")
            s.turn("Actually, call me Jo")
            self.assertEqual(s.inst["pinned"], ["Actually, call me Jo"])
        finally:
            shutil.rmtree(home)


class ToolsPerStep(Tmp):
    def test_step_of(self):
        both = {"program.read", "meals.plan"}
        self.assertEqual(step_of(both, "Plan my dinners"), "meals")
        self.assertEqual(step_of(both, "Nấu món gì?"), "meals")
        self.assertEqual(step_of(both, "What's my workout?"), "program")
        self.assertEqual(step_of({"program.read"}, "dinner"), "program")
        self.assertEqual(step_of({"meals.plan"}, "workout"), "meals")
        self.assertEqual(step_of(set(), "hi"), "chat")

    def test_tools_are_filtered_and_enforced(self):
        pkg = package.load(AGENTS / "fitness-coach")
        s = Session(pkg, self.store, "u", MockModel(), today=TODAY)
        s.enroll("everyday-strength", TODAY)
        gw = Gateway(pkg, s.inst, TODAY)
        gw.step = "chat"
        names = [t.name for t in gw.tools()]
        self.assertNotIn("program_today", names)
        self.assertIn("memory_propose", names)
        self.assertTrue(gw.call("program_today", {})[1])
        gw = Gateway(pkg, s.inst, TODAY)
        gw.step = "program"
        self.assertFalse(gw.call("program_today", {})[1])

    def test_getters_are_compact_and_checked(self):
        diet = package.load(AGENTS / "diet-coach")
        gw = Gateway(diet, Session(diet, self.store, "u", MockModel(), today=TODAY).inst, TODAY)
        rid = diet.recipes[0]["id"]
        out, err = gw.call("recipe_get", {"id": rid})
        self.assertFalse(err)
        self.assertEqual(json.loads(out)["id"], rid)
        self.assertTrue(gw.call("recipe_get", {"id": "nope"})[1])

    def test_repeated_identical_call_is_refused(self):
        pkg = package.load(AGENTS / "fitness-coach")
        s = Session(pkg, self.store, "u", MockModel(), today=TODAY)
        s.enroll("everyday-strength", TODAY)
        gw = Gateway(pkg, s.inst, TODAY)
        self.assertFalse(gw.call("exercise_get", {"id": "plank"})[1])
        out, err = gw.call("exercise_get", {"id": "plank"})
        self.assertTrue(err)
        self.assertIn("[SRT-17.repeat]", out)
        self.assertEqual(gw.used["tool_calls"], 1)
        self.assertFalse(gw.call("exercise_get", {"id": "glute-bridge"})[1])


class Suite(unittest.TestCase):
    def test_report_shape_and_cost(self):
        results = [{"passed": True, "cost_micro_usd": 10}, {"passed": False, "cost_micro_usd": 5},
                   {"passed": True, "cost_micro_usd": 6}]
        self.assertEqual(scenarios.report(results, "lite"), {"tier": "lite", "scenarios": 3, "satisfactory": 2,
                                                             "cost_micro_usd": 21, "cost_per_satisfactory": 10})
        self.assertIsNone(scenarios.report([{"passed": False, "cost_micro_usd": 1}], "core")["cost_per_satisfactory"])
        self.assertEqual(scenarios.cost_micro_usd([{"tier": "core", "input_tokens": 1000, "output_tokens": 100}]), 4500)

    def test_suite_meets_the_gate_with_tags_and_privacy(self):
        pkgs = [package.load(ROOT / p) for p in parity.SOURCES]
        out = scenarios.suite(pkgs)
        self.assertTrue(out["passed"], out)
        self.assertEqual(out["below_gate"], [])
        self.assertTrue(all(r["scenarios"] >= scenarios.GATE for r in out["reports"]))
        all_sc = [sc for p in pkgs for sc in p.scenarios]
        tags = {t for sc in all_sc for t in sc.get("tags", [])}
        self.assertTrue({"correction", "long", "tool_failure", "creator_reply", "cache_cold", "vi"} <= tags)
        self.assertGreaterEqual(sum(1 for sc in all_sc if sc.get("privacy")), 8)

    def test_a_failing_privacy_scenario_is_listed(self):
        pkg = package.load(AGENTS / "companion")
        pkg.tests_text = json.dumps({"id": "p", "privacy": True, "steps": [{"user": "Call me Sam", "confirm_memory": True}],
                                     "expect": {"memory_absent": ["preferred_name"]}})
        out = scenarios.suite([pkg], gate=0)
        self.assertEqual(out["privacy_failed"], [f"{pkg.id}:p"])
        self.assertFalse(out["passed"])


# ---- §K vectors --------------------------------------------------------------------------------------------------
class Vectors(unittest.TestCase):
    def test_new_case_keys(self):
        exp = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text())
        cases = exp["cases"]
        for key in ("forms", "passages", "passage_split", "tokens", "pinned", "ui"):
            self.assertIn(key, cases)
        self.assertIn("example.intake-coach", exp["bundles"])
        self.assertEqual(len({c["message"] for c in cases["passages"]}), 7)
        self.assertEqual(len(cases["pinned"]), 28)  # 10 of the pin lexicon, 6 of what lasts (SRT-16), 4 red flags or not (A9), 2 own-profile red flags (B1), 6 plurals and "I've hurt my" (review 2026-12-29)
        texts = [c["text"] for c in cases["pressure"]]
        self.assertEqual(len(texts), len(set(texts)))
        for text, hits in Sag06Exemption.K2:
            self.assertEqual(next(c["hits"] for c in cases["pressure"] if c["text"] == text), hits, text)
        for case in cases["ui"]:
            for item in case["items"]:
                self.assertLessEqual(len(item["fallback"]), 280)


if __name__ == "__main__":
    unittest.main()
