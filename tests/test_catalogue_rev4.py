"""Catalogue revision 4 (W2-06, plan 20261219-2126 phase 10). Run: python3 -m unittest discover -s tests."""

import copy
import json
import re
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from fidune_agents import catalogue, kit, package, program, rules

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "spec" / "catalogue-examples.json"
FORBIDDEN_FIELDS = re.compile(r"url|href|link|html|markup|image|audio|video_data|bytes|base64", re.I)


def _objects(schema, path="$"):
    if isinstance(schema, dict):
        if schema.get("type") == "object" or (isinstance(schema.get("type"), list) and "object" in schema["type"]):
            yield path, schema
        for k, v in schema.items():
            yield from _objects(v, f"{path}.{k}")
    elif isinstance(schema, list):
        for i, v in enumerate(schema):
            yield from _objects(v, f"{path}[{i}]")


class Revision4(unittest.TestCase):
    def test_catalogue_lists_the_twenty_new_entries_at_revision_4(self):
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        self.assertGreaterEqual(cat["revision"], 4)  # revision 5 (phase 17) only adds
        new = [(c["name"], c["version"]) for c in cat["components"] if c["since"] == 4]
        self.assertEqual(new, catalogue.REV4)
        self.assertEqual(len(new), 20)
        rev4 = next(r for r in cat["revisions"] if r["revision"] == 4)
        listed = {(c["name"], c["version"]) for c in rev4["components"]}
        self.assertTrue(set(catalogue.REV4) <= listed)

    def test_every_schema_is_closed_and_has_no_url_markup_or_binary_field(self):
        for name, version in catalogue.REV4:
            schema = catalogue.load_schema(name, version)
            self.assertIn("Fallback", schema["description"], name)
            self.assertIn(" Source:", schema["description"], name)
            for path, obj in _objects(schema):
                self.assertIs(obj.get("additionalProperties"), False, f"{name} {path}")
                for field in obj.get("properties", {}):
                    self.assertIsNone(FORBIDDEN_FIELDS.search(field), f"{name} {path}.{field}")
            for path, obj in _objects(schema):
                for field, sub in obj.get("properties", {}).items():
                    if sub.get("type") == "string" and "enum" not in sub and "pattern" not in sub:
                        self.assertIn("maxLength", sub, f"{name} {path}.{field} needs a cap")

    def test_photo_and_voice_carry_no_media(self):
        for name in ("photo_check_in", "voice_note"):
            props = catalogue.load_schema(name, 1)["properties"]
            self.assertEqual(set(props) - {"prompt", "max_seconds"}, set(), name)

    def test_muscle_ids_match_the_diagram_enum(self):
        muscles = json.loads((ROOT / "spec" / "muscles.json").read_text(encoding="utf-8"))
        ids = [m["id"] for m in muscles["muscles"]]
        self.assertEqual(len(ids), len(set(ids)))
        props = catalogue.load_schema("muscle_diagram", 1)["properties"]
        self.assertEqual(props["primary"]["items"]["enum"], ids)
        self.assertEqual(props["secondary"]["items"]["enum"], ids)

    def test_fixed_copy_has_no_pressure_or_loss(self):
        texts = list(kit.BADGES.values()) + [kit.GOAL_LABEL, kit.STREAK_ZERO, kit.STAT_LABELS["active_days_streak"]]
        texts += catalogue.load_schema("reminder_settings", 1)["properties"]["text"]["enum"]
        for t in texts:
            self.assertEqual(rules.pressure_hits(t), 0, t)
            self.assertNotRegex(t.lower(), r"miss|lost|broke|fail|behind", t)


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(EXAMPLES.read_text(encoding="utf-8"))

    def test_one_valid_example_per_new_component(self):
        got = [(x["c"], x["v"]) for x in self.doc["items"]]
        self.assertEqual(sorted(got), sorted(catalogue.REV4 + catalogue.REV5))  # revision 5: phase 17
        for x in self.doc["items"]:
            self.assertEqual(catalogue.validate_item(x), [], x["c"])
            self.assertLessEqual(len(x["fallback"]), kit.FALLBACK_CHARS)
            self.assertLessEqual(kit.item_bytes(x), kit.MAX_ITEM_BYTES)
            for s in re.findall(r'"([^"]*)"', json.dumps(x["data"], ensure_ascii=False)):
                self.assertIsNone(re.search(rules.URL, s), s)
                self.assertIsNone(re.search(r"<\s*[a-zA-Z!/]", s), s)

    def test_code_built_examples_are_what_the_kit_builds(self):
        fit = package.load(ROOT / "agents" / "fitness-coach")
        prog = fit.programs["everyday-strength"]
        enr = program.enroll(prog, date(2026, 12, 7))
        progress = [{"session_id": "w1-a", "week": 1, "date": "2026-12-07", "effort": 6},
                    {"session_id": "w1-b", "week": 1, "date": "2026-12-09", "effort": 7},
                    {"session_id": "w1-c", "week": 1, "date": "2026-12-11", "effort": 7},
                    {"session_id": "w2-a", "week": 2, "date": "2026-12-14", "effort": 6},
                    {"session_id": "w2-b", "week": 2, "date": "2026-12-15", "effort": 7}]
        d = date(2026, 12, 15)
        built = {"program_calendar": kit.program_calendar(enr, prog, progress, d),
                 "checklist": kit.checklist(fit, enr, prog, progress, d),
                 "habit_streak": kit.habit_streak(progress, d), "goal_ring": kit.goal_ring(enr, prog, progress, d),
                 "badge": kit.badge(enr, prog, progress, d)}
        for x in self.doc["items"]:
            if x["c"] in built:
                self.assertEqual(x["data"], built[x["c"]]["data"], x["c"])
                self.assertEqual(x["fallback"], built[x["c"]]["fallback"], x["c"])


def _pkg(comps: dict):
    fit = package.load(ROOT / "agents" / "fitness-coach")
    m = copy.deepcopy(fit.manifest)
    m["ui"]["components"] = comps
    return SimpleNamespace(manifest=m, programs=fit.programs, exercises=fit.exercises, forms=[])


class Builders(unittest.TestCase):
    def setUp(self):
        fit = package.load(ROOT / "agents" / "fitness-coach")
        self.prog = fit.programs["everyday-strength"]
        self.enr = program.enroll(self.prog, date(2026, 12, 7))

    def test_code_items_follow_declared_names_and_grants(self):
        pkg = _pkg({n: {"version": 1} for n in kit.REV4_CODE})
        inst = {"enrollment": self.enr, "progress": [{"session_id": "w1-a", "week": 1, "date": "2026-12-07", "effort": 6}]}
        both = [i["c"] for i in kit.code_items(pkg, inst, date(2026, 12, 7), {"progress.record", "program.read"})]
        self.assertEqual(both, ["goal_ring", "habit_streak", "badge", "program_calendar", "checklist"])
        self.assertEqual([i["c"] for i in kit.code_items(pkg, inst, date(2026, 12, 7), {"program.read"})],
                         ["program_calendar", "checklist"])
        self.assertEqual(kit.code_items(pkg, {"progress": []}, date(2026, 12, 7), {"program.read"}), [])
        none = _pkg({"chart": {"version": 1, "series": ["sessions_per_week"]}})
        self.assertEqual([i["c"] for i in kit.code_items(none, inst, date(2026, 12, 7), {"progress.record", "program.read"})],
                         ["chart"])

    def test_no_badge_before_the_first_session_and_a_streak_of_zero_reads_start_today(self):
        self.assertIsNone(kit.badge(self.enr, self.prog, [], date(2026, 12, 8)))
        z = kit.habit_streak([], date(2026, 12, 8))
        self.assertEqual((z["data"], z["fallback"]), ({"days": 0, "label": "Start today"}, "Start today"))

    def test_calendar_window_is_four_weeks_and_stays_under_the_byte_cap(self):
        long_prog = copy.deepcopy(self.prog)
        week = long_prog["weeks"][0]
        long_prog["weeks"] = [{"focus": "f" * 160, "sessions": [{"id": f"s{w}-{i}" + "x" * 30, "title": "t" * 80,
                                                                 "exercises": week["sessions"][0]["exercises"]}
                                                                for i in range(7)]} for w in range(12)]
        enr = program.enroll(long_prog, date(2026, 12, 7))
        item = kit.program_calendar(enr, long_prog, [], date(2027, 1, 20))
        self.assertLessEqual(kit.item_bytes(item), kit.MAX_ITEM_BYTES)
        self.assertGreaterEqual(len(item["data"]["weeks"]), 1)
        self.assertEqual(item["data"]["weeks"][0]["week"], item["data"]["current"] - 1)
        self.assertEqual(catalogue.validate_item(item), [])
        short = kit.program_calendar(self.enr, self.prog, [], date(2026, 12, 1))
        self.assertEqual((short["data"]["current"], [w["week"] for w in short["data"]["weeks"]]), (0, [1, 2, 3, 4]))

    def test_ui_show_draws_declared_flashcards_and_quiz_only(self):
        pkg = _pkg({"flashcards": {"version": 1}, "quiz": {"version": 1}})
        item = kit.ui_show(pkg, {}, date(2026, 12, 7), "flashcards",
                           {"deck": "d", "cards": [{"front": "hola", "back": "hello"}]}, 1, set())
        self.assertEqual((item["id"], item["data"]["cards"][0]["id"]), ("flashcards:1", kit.card_id("d", "hola")))
        q = kit.ui_show(pkg, {}, date(2026, 12, 7), "quiz",
                        {"title": "T", "questions": [{"prompt": "P", "options": ["a", "b"], "answer": 2}]}, 2, set())
        self.assertEqual(q["data"]["questions"][0]["answer"], "o2")
        with self.assertRaises(kit.UIError) as e:
            kit.ui_show(_pkg({"quiz": {"version": 1}}), {}, date(2026, 12, 7), "flashcards", {"deck": "d", "cards": []}, 1, set())
        self.assertEqual(e.exception.rule, "SUI-01.cards")
        self.assertIn("flashcards {deck", kit.ui_show_extra(pkg.manifest["ui"]["components"]))
        self.assertEqual(kit.ui_show_extra({"button": {"version": 1}}), "")


if __name__ == "__main__":
    unittest.main()


class Semantics(unittest.TestCase):
    """Review 2026-12-19 (M1, M4, M10)."""

    def item(self, c, data, v=1):
        return {"c": c, "v": v, "id": "x", "data": data, "fallback": "f"}

    def test_rules_a_schema_cannot_say(self):
        bad = [
            self.item("quiz", {"title": "T", "questions": [{"id": "q1", "prompt": "P", "options": [
                {"id": "o1", "label": "a"}, {"id": "o2", "label": "b"}], "answer": "o3"}]}),
            self.item("quiz", {"title": "T", "questions": [{"id": "q1", "prompt": "P", "options": [
                {"id": "o1", "label": "a"}, {"id": "o1", "label": "b"}], "answer": "o1"}]}),
            self.item("choice_chips", {"prompt": "P", "options": [{"id": "o1", "label": "a"}, {"id": "o1", "label": "b"}]}),
            self.item("goal_ring", {"label": "Sessions this week", "done": 4, "goal": 3}),
            self.item("slider", {"label": "L", "min": 5, "max": 5, "step": 1}),
            self.item("event", {"title": "E", "date": "2027-02-30"}),
            self.item("challenge", {"title": "C", "start": "2027-02-10", "end": "2027-02-01", "goal": "g", "joined": False}),
            self.item("muscle_diagram", {"exercise": "squat", "primary": ["quads"], "secondary": ["quads"]}),
            self.item("checklist", {"title": "T", "session": "s", "items": [{"id": "i1", "label": "a", "done": False},
                                                                          {"id": "i1", "label": "b", "done": False}]}),
        ]
        for x in bad:
            self.assertNotEqual(catalogue.validate_item(x), [], x["c"])
        self.assertEqual(catalogue.validate_item(self.item("goal_ring", {"label": "Sessions this week", "done": 3, "goal": 3})), [])

    def test_goal_ring_counts_a_session_once(self):
        fit = package.load(ROOT / "agents" / "fitness-coach")
        prog = fit.programs["everyday-strength"]
        enr = program.enroll(prog, date(2026, 12, 7))
        twice = [{"session_id": "w1-a", "week": 1, "date": "2026-12-07"}] * 5
        self.assertEqual(kit.goal_ring(enr, prog, twice, date(2026, 12, 8))["data"]["done"], 1)

    def test_card_ids_are_stable(self):
        a = kit.flashcards("d", [{"front": "hola", "back": "hello"}, {"front": "adiós", "back": "bye"}], 1)
        b = kit.flashcards("d", [{"front": "adiós", "back": "goodbye"}], 2)
        self.assertEqual(a["data"]["cards"][1]["id"], b["data"]["cards"][0]["id"])
        self.assertNotEqual(kit.card_id("d", "hola"), kit.card_id("e", "hola"))
        self.assertRegex(kit.card_id("d", "hola"), r"^c[0-9a-f]{12}$")
