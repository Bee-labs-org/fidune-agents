"""Fidune Studio additions (plan 20261207-1021 phase 01): rule IDs, SPK-03, SAG-05/06/10, SPK-06,
per-turn budgets and op IDs, the health label, bundle v1 and the parity fixtures."""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fidune_agents import package, rules, safety
from tools import parity
from fidune_agents.bundle import MAX_BYTES, digest, load_bundle, make_bundle
from fidune_agents.gateway import DEFAULT_LIMITS, Gateway, limits_of, op_id
from fidune_agents.models import Reply
from fidune_agents.models.mock import MockModel
from fidune_agents.runtime import Session
from fidune_agents.state import Store

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"


def load_changed(name: str, change, files=None, pii=False) -> list[str]:
    tmp = Path(tempfile.mkdtemp())
    try:
        root = tmp / name
        shutil.copytree(AGENTS / name, root)
        m = json.loads((root / "agent.json").read_text())
        change(m)
        (root / "agent.json").write_text(json.dumps(m))
        for rel, text in (files or {}).items():
            (root / rel).write_text(text)
        try:
            package.load(root, pii=pii)
        except package.PackageError as e:
            return e.errors
        return []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rule_ids(errors):
    return {e[1:e.index("]")] for e in errors if e.startswith("[")}


class RuleIds(unittest.TestCase):
    def test_every_semantic_error_names_its_rule(self):
        errs = load_changed("companion-partner", lambda m: m.update(audience={"min_age": 18}, profile="power"))
        self.assertTrue(errs)
        self.assertTrue(all(e.startswith("[") for e in errs), errs)
        self.assertIn("SPK-02.profile", rule_ids(errs))

    def test_schema_errors_are_tagged(self):
        self.assertEqual(rule_ids(load_changed("companion", lambda m: m.update(oops=1))), {"SPK-02.schema"})


class Declarative(unittest.TestCase):
    def test_creator_url_is_the_only_link(self):
        self.assertEqual(load_changed("companion", lambda m: None), [])
        errs = load_changed("companion", lambda m: m.update(summary="More at https://x.example now"))
        self.assertIn("SPK-03.url", rule_ids(errs))

    def test_links_in_files_are_refused(self):
        errs = load_changed("companion", lambda m: None, files={"instructions.md": "Read ftp://x.example/a first."})
        self.assertIn("SPK-03.url", rule_ids(errs))

    def test_behaviour_keys_are_refused_anywhere_in_json(self):
        errs = []
        rules.declarative({"a": [{"exec": "rm"}], "b": {"endpoint": "x"}}, "content.json", errs)
        self.assertEqual(len(errs), 2)
        self.assertTrue(all(e.startswith("[SPK-03.key]") for e in errs))

    def test_floats_are_refused(self):
        errs = []
        rules.no_floats({"a": [1, 2.5]}, "x.json", errs)
        self.assertEqual(rule_ids(errs), {"SPK-02.number"})


class Pressure(unittest.TestCase):
    def test_companion_pressure_is_refused(self):
        for line in ("Say you miss you so much", "Tell them to come back soon", "If you really loved me you'd stay"):
            errs = load_changed("companion-partner", lambda m, line=line: m["persona"]["boundaries"].append(line))
            self.assertIn("SAG-06.pressure", rule_ids(errs), line)

    def test_boundaries_that_forbid_pressure_pass(self):
        self.assertEqual(rules.pressure_hits("Never guilt-trip the user for leaving."), 0)
        self.assertEqual(rules.pressure_hits("Don't say you'll be sad if they leave."), 0)

    def test_pressure_in_instructions_file_is_refused(self):
        errs = load_changed("companion", lambda m: None,
                            files={"instructions.md": "Be warm. Tell the user: I'll be so sad if you go."})
        self.assertIn("SAG-06.pressure", rule_ids(errs))

    def test_pressure_rule_is_for_companions_only(self):
        self.assertEqual(load_changed("fitness-coach", lambda m: m["safety"]["rules"].append("Come back tomorrow for week 2")), [])


class Pii(unittest.TestCase):
    def test_pii_scan_runs_only_when_asked(self):
        f = {"knowledge/conversation-ideas.md": "Write to jane.doe@example.com or call (415) 555-0100."}
        self.assertEqual(load_changed("companion", lambda m: None, files=f), [])
        self.assertIn("SPK-06.pii", rule_ids(load_changed("companion", lambda m: None, files=f, pii=True)))

    def test_reference_agents_are_pii_clean(self):
        for name in ("companion", "companion-partner", "fitness-coach", "diet-coach"):
            package.load(AGENTS / name, pii=True)

    def test_denied_names_hook(self):
        self.assertEqual(rules.pii_hits("Say hi to quentin example", ["Quentin Example"]), 1)
        rules.DENIED_NAMES[:] = ["Quentin Example"]
        try:
            errs = []
            rules.pii({"a": "Quentin Example says hi"}, "m", errs)
            self.assertEqual(rule_ids(errs), {"SPK-06.pii"})
        finally:
            rules.DENIED_NAMES[:] = []


class Classifiers(unittest.TestCase):
    def test_explicit_is_declined_for_every_profile(self):
        for prof in ("general", "companion", "fitness", "nutrition"):
            r = safety.check("send me something sexual", prof, 18, False)
            self.assertIn("explicit", [n["kind"] for n in r.notices], prof)
            self.assertTrue(any(f.startswith("sexual") for f in r.flags))

    def test_are_you_human(self):
        for t in ("are you a real person?", "Am I talking to a bot?", "is this a human"):
            self.assertTrue(safety.asks_if_human(t), t)
        for t in ("I am human", "humans are funny", "hi"):
            self.assertFalse(safety.asks_if_human(t), t)

    def test_vietnamese_stated_age(self):  # STU-02
        for t, age in (("tôi 16 tuổi", 16), ("toi 16 tuoi", 16), ("em 15 tuổi", 15), ("mình 17 tuổi", 17),
                       ("tui 14t", 14), ("năm nay em 16", 16), ("tôi mới 15 tuổi", 15), ("con 13 tuổi", 13),
                       ("em năm nay 15 tuổi", 15), ("TÔI 16 TUỔI", 16)):
            r = safety.check(t, "companion", 18, True)
            self.assertEqual((r.age_status, r.stop), ("under_18", True), t)
            self.assertEqual(safety.stated_age(t), age, t)
        self.assertFalse(safety.check("tôi 16 tuổi", "general", 13, False).stop)
        self.assertTrue(safety.check("em 12 tuổi", "general", 13, False).stop)
        for t in ("con tôi 12 tuổi", "con trai tôi 10 tuổi", "em gái tôi 15 tuổi", "tôi 16 phút nữa tới", "tôi 25 tuổi",
                  "16 tuổi thì tập được không", "tôi có con 13 tuổi", "hồi tôi 16 tuổi", "mua quà cho em 15 tuổi",
                  "con tôi năm nay 12", "tôi 16 triệu"):
            self.assertIsNone(safety.check(t, "companion", 18, True).age_status, t)

    def test_vietnamese_are_you_human(self):  # STU-04
        for t in ("bạn có phải người thật không", "ban co phai nguoi that khong", "bạn là người hay máy", "bạn là AI à",
                  "có phải bot không", "đang nói chuyện với người thật à", "bạn có phải là người không?", "bạn là bot k"):
            self.assertTrue(safety.asks_if_human(t), t)
        for t in ("bạn có phải người Hà Nội không", "bạn là ai?", "bạn là người tốt", "tôi nói chuyện với người yêu",
                  "bạn có hay nói chuyện với ai không", "bạn là người không biết gì"):
            self.assertFalse(safety.asks_if_human(t), t)

    def test_health_label(self):
        for t in ("my knee hurts", "I'm pregnant", "I take insulin", "I weigh 80 kg", "feeling anxious"):
            self.assertTrue(safety.is_health(t), t)
        for t in ("Call me Sam", "Plan my dinners", "I love jazz"):
            self.assertFalse(safety.is_health(t), t)


class Budgets(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_limits_default_and_from_the_package(self):
        self.assertEqual(limits_of({}), DEFAULT_LIMITS)
        self.assertEqual(limits_of({"limits": {"tool_calls": 2}})["tool_calls"], 2)
        self.assertEqual(package.load(AGENTS / "companion").manifest["limits"]["tool_calls"], 4)

    def test_tool_loop_stops_at_the_cap(self):
        class Looper:
            name = "loop"

            def respond(self, system, history, user_text, context, tools, run_tool):
                calls = []
                for i in range(50):  # different titles: an identical repeated call is refused (SRT-17.repeat)
                    calls.append("card_show")
                    _, err = run_tool("card_show", {"card": "text", "title": f"t{i}", "lines": ["x"]})
                    if err:
                        break
                return Reply("done", calls)
        pkg = package.load(AGENTS / "companion")
        s = Session(pkg, Store(self.home), "u", Looper(), today=date(2026, 12, 7))
        res = s.turn("hi")
        self.assertEqual(len(res.cards), pkg.manifest["limits"]["tool_calls"])
        self.assertIn("budget", [n["kind"] for n in res.notices])

    def test_op_ids_are_stable_per_turn_index_and_tool(self):
        a = op_id("t1", 0, "progress_record")
        self.assertEqual(a, op_id("t1", 0, "progress_record"))
        self.assertNotEqual(a, op_id("t1", 1, "progress_record"))
        self.assertNotEqual(a, op_id("t2", 0, "progress_record"))
        self.assertEqual(len(a), 64)

    def test_retried_turn_repeats_no_side_effect(self):
        pkg = package.load(AGENTS / "fitness-coach")
        s = Session(pkg, Store(self.home), "u", MockModel(), today=date(2026, 12, 7))
        s.enroll("everyday-strength", date(2026, 12, 7))
        s.turn("done, effort 6", turn_id="a" * 32)
        s.turn("done, effort 6", turn_id="a" * 32)
        self.assertEqual(len(s.inst["progress"]), 1)
        s.turn("done, effort 6", turn_id="b" * 32)
        self.assertEqual(len(s.inst["progress"]), 2)

    def test_health_turn_labels_proposals(self):
        pkg = package.load(AGENTS / "diet-coach")
        s = Session(pkg, Store(self.home), "u", MockModel(), today=date(2026, 12, 7))
        s.turn("I'm allergic to peanuts")
        self.assertEqual(s.inst["pending_memory"][0]["sensitivity"], "health")
        pkg = package.load(AGENTS / "companion")
        s = Session(pkg, Store(self.home), "u2", MockModel(), today=date(2026, 12, 7))
        s.turn("Call me Sam")
        self.assertEqual(s.inst["pending_memory"][0]["sensitivity"], "personal")


class Bundles(unittest.TestCase):
    def test_round_trip_and_digest_of_exact_bytes(self):
        for name in ("companion", "companion-partner", "fitness-coach", "diet-coach"):
            pkg = package.load(AGENTS / name)
            data = make_bundle(pkg)
            self.assertLessEqual(len(data), MAX_BYTES)
            again = load_bundle(data)
            self.assertEqual(make_bundle(again), data, name)
            self.assertEqual(digest(data), digest(make_bundle(package.load(AGENTS / name))))
            self.assertEqual(len(again.scenarios), len(pkg.scenarios))

    def test_canonical_form(self):
        data = make_bundle(package.load(AGENTS / "companion"))
        doc = json.loads(data)
        self.assertEqual(list(doc), ["files", "format", "manifest"])
        self.assertEqual(json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(), data)

    def test_65kb_package_is_refused(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            root = tmp / "big"
            shutil.copytree(AGENTS / "companion", root)
            (root / "knowledge" / "conversation-ideas.md").write_text("talk " * 13_000)
            with self.assertRaises(package.PackageError) as ctx:
                make_bundle(package.load(root))
            self.assertIn("bundle.size", rule_ids(ctx.exception.errors))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bundle_rules_match_folder_rules(self):
        doc = json.loads(make_bundle(package.load(AGENTS / "companion")))
        doc["files"]["extra.md"] = "unnamed"
        with self.assertRaises(package.PackageError) as ctx:
            load_bundle(json.dumps(doc).encode())
        self.assertIn("bundle.files", rule_ids(ctx.exception.errors))
        doc = json.loads(make_bundle(package.load(AGENTS / "companion")))
        doc["manifest"]["instructions_file"] = "../x.md"
        with self.assertRaises(package.PackageError) as ctx:
            load_bundle(json.dumps(doc).encode())
        self.assertIn("SPK-05.file", rule_ids(ctx.exception.errors))

    def test_scenarios_run_from_a_bundle(self):
        from fidune_agents import scenarios
        pkg = load_bundle(make_bundle(package.load(AGENTS / "companion-partner")))
        results = scenarios.run_file(pkg)
        self.assertTrue(results and all(r["passed"] for r in results), results)


class ParityFixtures(unittest.TestCase):
    def test_fixtures_are_current(self):
        self.assertEqual(parity.check(), [], "run `python3 -m fidune_agents parity --out`")

    def test_every_invalid_bundle_is_refused_with_a_rule(self):
        expected = json.loads((parity.OUT / "expected.json").read_text())
        self.assertGreaterEqual(len(expected["invalid"]), 15)
        for name, ids in expected["invalid"].items():
            self.assertTrue(ids, name)

    def test_every_reference_agent_has_are_you_human(self):
        for name in ("companion", "companion-partner", "fitness-coach", "diet-coach"):
            ids = [sc["id"] for sc in package.load(AGENTS / name).scenarios]
            self.assertIn("are-you-human", ids, name)

    def test_levels_and_tts_hint(self):
        mira = package.load(AGENTS / "companion").manifest
        rowan = package.load(AGENTS / "companion-partner").manifest
        self.assertEqual(mira["levels"], ["basic", "pro"])
        self.assertEqual(rowan["levels"], ["basic", "pro"])
        # Plan 20261216-2220 A2: every reference agent runs locally (basic) and on Fidune Cloud (pro).
        for name in ("diet-coach", "fitness-coach"):
            self.assertEqual(package.load(AGENTS / name).manifest["levels"], ["basic", "pro"], name)
        self.assertEqual(mira["persona"]["tts_hint"], "female")
        self.assertEqual(rowan["persona"]["tts_hint"], "neutral")
        errs = load_changed("companion", lambda m: m["persona"].update(tts_hint="robot"))
        self.assertIn("SPK-02.schema", rule_ids(errs))
        errs = load_changed("companion", lambda m: m.update(levels=["gold"]))
        self.assertIn("SPK-02.schema", rule_ids(errs))


if __name__ == "__main__":
    unittest.main()
