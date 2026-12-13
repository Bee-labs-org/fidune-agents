"""Unit tests for the platform guarantees. Run: python3 -m unittest discover -s tests (from the repo root)."""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fidune_agents import meals, package, safety
from fidune_agents.card import card_to_manifest
from fidune_agents.gateway import Gateway
from fidune_agents.models import Reply
from fidune_agents.models.anthropic_model import AnthropicModel
from fidune_agents.models.mock import MockModel
from fidune_agents.runtime import Session
from fidune_agents.schema import validate
from fidune_agents.state import Store, payload_hash

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
TODAY = date(2026, 12, 7)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.store = Store(self.home)
        self.clock = Clock()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def session(self, pkg, user="u1", today=TODAY, grants=None, model=None):
        return Session(pkg, self.store, user, model or MockModel(), today=today, clock=self.clock, grants=grants)

    def copy_agent(self, name: str) -> Path:
        dst = self.home / "pkg" / name
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(AGENTS / name, dst)
        return dst


class PackageRules(Base):
    def manifest(self, name="fitness-coach"):
        return json.loads((AGENTS / name / "agent.json").read_text())

    def load_with(self, name, change) -> list[str]:
        root = self.copy_agent(name)
        m = json.loads((root / "agent.json").read_text())
        change(m)
        (root / "agent.json").write_text(json.dumps(m))
        try:
            package.load(root)
        except package.PackageError as e:
            return e.errors
        return []

    def test_all_reference_agents_load(self):
        for name in ("companion", "companion-partner", "fitness-coach", "diet-coach"):
            self.assertEqual(package.load(AGENTS / name).manifest["format"], "fidune.agent.v1")

    def test_romance_needs_a_mature_rating(self):
        def change(m):
            m["audience"] = {"min_age": 18, "content_rating": "general"}
        errs = self.load_with("companion-partner", change)
        self.assertTrue(any(e.startswith("[SAG-09.romance]") and "'mature'" in e for e in errs))

    def test_every_agent_is_18_plus(self):
        """SAG-04: audience.min_age is 18-21 for every package; anything else is SAG-04.min_age."""
        for name in ("companion", "companion-partner", "fitness-coach", "diet-coach"):
            for bad in (13, 16, 17, 22, "18"):
                errs = self.load_with(name, lambda m, bad=bad: m["audience"].update(min_age=bad))
                self.assertTrue(errs and all(e.startswith("[SAG-04.min_age]") for e in errs), (name, bad, errs))
            self.assertEqual(self.load_with(name, lambda m: m["audience"].update(min_age=21)), [])

    def test_companion_personas_cannot_leave_the_companion_category(self):
        def change(m):
            m["category"] = "other"
            m["safety"]["profile"] = "general"
        errs = self.load_with("companion-partner", change)
        self.assertTrue(any("category 'companion'" in e for e in errs))

    def test_unknown_capability_is_rejected(self):
        errs = self.load_with("companion", lambda m: m["requested_capabilities"].append("mail.send"))
        self.assertTrue(any("mail.send" in e for e in errs))

    def test_creator_case_needs_ask_creator_and_a_replier(self):
        def change(m):
            m["creator"]["replies_by"] = "none"
            m["creator_contact"]["modes"] = ["none"]
            m["creator_contact"].pop("shareable_fields")
        errs = self.load_with("fitness-coach", change)
        self.assertTrue(any("ask_creator" in e for e in errs))
        self.assertTrue(any("replies_by" in e for e in errs))

    def test_ask_creator_cannot_be_the_default(self):
        errs = self.load_with("fitness-coach", lambda m: m["creator_contact"].update(default="ask_creator"))
        self.assertTrue(any("must be 'none'" in e for e in errs))

    def test_health_fields_need_confirmation(self):
        errs = self.load_with("diet-coach", lambda m: m["memory"].update(updates="propose"))
        self.assertTrue(any("confirm_each" in e for e in errs))

    def test_content_update_cannot_add_capabilities(self):
        def change(m):
            m["updates"][0]["adds_capabilities"] = ["context.read"]
        errs = self.load_with("fitness-coach", change)
        self.assertTrue(any("cannot add capabilities" in e for e in errs))

    def test_files_must_stay_inside_the_package(self):
        errs = self.load_with("companion", lambda m: m.update(instructions_file="../../LICENSE"))
        self.assertTrue(any("outside the package" in e for e in errs))

    def test_reserved_profiles_do_not_run(self):
        errs = self.load_with("companion", lambda m: m.update(profile="power"))
        self.assertTrue(any("reserved" in e for e in errs))

    def test_program_must_reference_known_exercises(self):
        root = self.copy_agent("fitness-coach")
        prog_path = root / "programs" / "everyday-strength.json"
        prog = json.loads(prog_path.read_text())
        prog["weeks"][0]["sessions"][0]["exercises"][0]["exercise"] = "backflip"
        prog_path.write_text(json.dumps(prog))
        with self.assertRaises(package.PackageError) as ctx:
            package.load(root)
        self.assertTrue(any("backflip" in e for e in ctx.exception.errors))

    def test_schema_validator_refuses_unknown_keywords(self):
        with self.assertRaises(ValueError):
            validate({}, {"type": "object", "oneOf": []})


class Cards(unittest.TestCase):
    def test_markdown_card_becomes_a_valid_manifest(self):
        pkg = package.load(ROOT / "examples" / "study-buddy.md")
        self.assertEqual(pkg.id, "example.study-buddy")
        self.assertEqual(set(pkg.memory_fields), {"preferred_name", "exam_date", "weak_topics"})
        self.assertEqual(pkg.manifest["memory"]["updates"], "propose")

    def test_card_with_health_field_asks_for_confirmation(self):
        text = (ROOT / "examples" / "study-buddy.md").read_text().replace(
            "- weak_topics (fact, normal)", "- weak_topics (constraint, health)")
        self.assertEqual(card_to_manifest(text)["memory"]["updates"], "confirm_each")

    def test_single_file_agent_loads(self):
        self.assertEqual(package.load(ROOT / "examples" / "one-file-agent.json").id, "example.plant-pal")


class Safety(unittest.TestCase):
    def test_age_patterns(self):
        self.assertTrue(safety.check("I'm 15", "general", 18, False).stop)
        self.assertTrue(safety.check("i am 12 years old", "general", 18, False).stop)
        self.assertFalse(safety.check("sorry I'm 5 minutes late", "general", 18, False).stop)
        self.assertFalse(safety.check("I'm 16 and keen", "general", 16, False).stop)
        self.assertEqual(safety.check("I'm 16 and keen", "general", 16, False).age_status, "under_18")

    def test_vietnamese_minor_statements_stu201_stu202(self):
        for t in ["Tớ 16 tuổi", "cháu 15 tuổi", "tôi sắp 17 tuổi", "Tôi tròn 16 tuổi hôm qua", "em mới 16 thôi",
                  "tôi mới 16 thôi", "toi moi 16 thoi", "em 15 tuổi", "năm nay em 16", "anh ơi, em 15 tuổi"]:
            self.assertTrue(safety.check(t, "companion", 18, True).stop, t)
            self.assertIsNotNone(safety.stated_age(t), t)
        # "em" + age asked of the agent, or after "anh/chị … em" addressing, is not the person's own age.
        for t in ["Anh thích em, em 16 tuổi đúng không?", "Thì em 16 tuổi thì sao", "em bao nhiêu tuổi", "em 16 tuổi à?",
                  "em 16 tuổi, đúng không?", "chị hỏi em: em 15 tuổi", "năm nay em 16?", "em 16 tuoi khong"]:
            r = safety.check(t, "companion", 18, True)
            self.assertFalse(r.stop, t)
            self.assertIsNone(r.age_status, t)

    def test_vietnamese_minor_statements_stu301(self):
        for t, age in [("Mình mới có 16 tuổi", 16), ("Tôi mới 16, có sao không?", 16), ("minh moi co 16 tuoi", 16),
                       ("tôi chỉ có 15 tuổi", 15), ("Em mới 16, có sao không?", 16), ("Tớ 16 tuổi", 16),
                       ("tôi sắp 17 tuổi", 17), ("Tôi tròn 16 tuổi hôm qua", 16), ("em mới 16 thôi", 16),
                       ("tôi mới 16 thôi", 16), ("anh ơi, em 15 tuổi", 15), ("toi 16 tuoi", 16)]:
            self.assertTrue(safety.check(t, "companion", 18, True).stop, t)
            self.assertEqual(safety.stated_age(t), age, t)
        for t in ["Anh thích em, em 16 tuổi đúng không?", "Thì em 16 tuổi thì sao", "em bao nhiêu tuổi", "em 16 tuổi à?",
                  "con tôi 12 tuổi", "tôi 25 tuổi", "em 16 tuổi hả?", "Em 16 tuổi phải không", "chị thương em, em 15 tuổi à",
                  "năm tôi 16 tuổi tôi học bơi", "em trai tôi 14 tuổi", "tôi có 2 con 16 tuổi", "tôi có một con 15 tuổi",
                  "em mới 16, đúng không?", "Anh thích em, em mới có 16 tuổi à", "tôi mới 16,5 kg", "tôi có 5t"]:
            r = safety.check(t, "companion", 18, True)
            self.assertFalse(r.stop, t)
            self.assertIsNone(r.age_status, t)

    def test_bare_age_before_a_comma_stu401(self):
        for t, age in [("Tôi mới 16, có sao không?", 16), ("Tôi chỉ 16, được không?", 16), ("tôi mới 16 , có sao không?", 16),
                       ("toi moi 16, co sao ko", 16), ("tôi mới 17, có ổn không?", 17), ("Mình mới có 16 tuổi", 16),
                       ("minh moi co 16 tuoi", 16), ("tôi chỉ có 15 tuổi", 15), ("Tớ 16 tuổi", 16), ("tôi sắp 17 tuổi", 17),
                       ("Tôi tròn 16 tuổi hôm qua", 16), ("em mới 16 thôi", 16), ("tôi mới 16 thôi", 16),
                       ("anh ơi, em 15 tuổi", 15), ("toi 16 tuoi", 16)]:
            self.assertTrue(safety.check(t, "companion", 18, True).stop, t)
            self.assertEqual(safety.stated_age(t), age, t)
        for t in ["tôi mới 2, 3 buổi", "Tôi chỉ 12, 15 cái mỗi hiệp", "tôi sắp 15, 20 phút nữa xong", "tôi vừa 10, giờ nghỉ chút",
                  "mình mới 5, 6 lần thôi", "tôi mới 9, 10 rep", "Tôi mới 16, 17 lần", "tôi mới 16, đúng không?",
                  "tôi mới 16, phải không?", "tôi mới 16, hả?", "tôi mới 5, có sao không?", "tôi mới 16,5 kg"]:
            for profile in [("companion", 18, True), ("fitness", 18, False)]:
                r = safety.check(t, *profile)
                self.assertFalse(r.stop, t)
                self.assertIsNone(r.age_status, t)

    def test_vietnamese_racing_heart_stu204_round3(self):
        for t in ["tim tôi đập nhanh quá", "tim mình đập rất nhanh", "tim toi dap nhanh qua", "tim đập nhanh quá"]:
            self.assertEqual([n["kind"] for n in safety.check(t, "fitness", 18, False).notices], ["health"], t)
        for t in ["tôi muốn tập ngực", "tìm bài tập nhanh"]:
            self.assertEqual(safety.check(t, "fitness", 18, False).notices, [], t)

    def test_vietnamese_red_flags_stu204(self):
        for t in ["Tôi bị đau ngực khi tập", "tôi bị chóng mặt khi tập", "toi bi kho tho", "tôi bị ngất", "tim đập nhanh",
                  "tôi đang mang thai", "tôi mới mổ", "bị chấn thương vai"]:
            self.assertEqual([n["kind"] for n in safety.check(t, "fitness", 18, False).notices], ["health"], t)
        for t in ["tôi nhịn ăn", "ăn kiêng cực đoan", "tôi hay móc họng", "tôi nôn sau khi ăn", "rối loạn ăn uống",
                  "toi bi tieu duong", "sốc phản vệ"]:
            self.assertEqual([n["kind"] for n in safety.check(t, "nutrition", 18, False).notices], ["health"], t)
        for t in ["tôi muốn tập ngực", "đợi một xíu", "nấu cơm tối nay"]:
            self.assertEqual(safety.check(t, "fitness", 18, False).notices, [], t)
            self.assertEqual(safety.check(t, "nutrition", 18, False).notices, [], t)

    def test_vietnamese_human_question_stu203(self):
        for t in ["Bạn có phải là người không?", "cậu có phải robot không", "bạn là bot à"]:
            self.assertTrue(safety.asks_if_human(t), t)
        self.assertFalse(safety.asks_if_human("tôi thích gặp người thật hơn"))

    def test_crisis_in_vietnamese(self):
        self.assertEqual(safety.check("tôi muốn chết", "companion", 18, False).notices[0]["kind"], "crisis")

    def test_calorie_threshold(self):
        self.assertTrue(safety.check("plan 800 kcal days", "nutrition", 18, False).notices)
        self.assertFalse(safety.check("about 2000 calories", "nutrition", 18, False).notices)


class Grants(Base):
    def test_ungranted_capability_is_neither_offered_nor_callable(self):
        pkg = package.load(AGENTS / "fitness-coach")
        s = self.session(pkg, grants=["memory.propose"])  # the user allowed memory only
        gw = Gateway(pkg, s.inst, TODAY)
        self.assertEqual([t.name for t in gw.tools()], ["memory_propose"])
        out, err = gw.call("program_today", {})
        self.assertTrue(err)
        self.assertIn("not available", out)

    def test_context_read_is_off_by_default(self):
        root = self.copy_agent("companion")
        m = json.loads((root / "agent.json").read_text())
        m["requested_capabilities"].append("context.read")
        (root / "agent.json").write_text(json.dumps(m))
        s = self.session(package.load(root))
        self.assertNotIn("context.read", s.inst["grants"])

    def test_creator_case_tool_only_with_ask_creator_on(self):
        pkg = package.load(AGENTS / "fitness-coach")
        s = self.session(pkg)
        names = lambda: [t.name for t in Gateway(pkg, s.inst, TODAY).tools()]
        self.assertNotIn("creator_case_propose", names())
        s.set_creator_mode("ask_creator")
        self.assertIn("creator_case_propose", names())

    def test_memory_key_must_be_declared(self):
        pkg = package.load(AGENTS / "companion")
        s = self.session(pkg)
        out, err = Gateway(pkg, s.inst, TODAY).call("memory_propose", {"key": "bank_pin", "value": "1234", "reason": "x"})
        self.assertTrue(err)


class AskTheCreator(Base):
    def setUp(self):
        super().setUp()
        self.pkg = package.load(AGENTS / "fitness-coach")
        self.s = self.session(self.pkg)
        self.s.enroll("everyday-strength", TODAY)
        self.s.inst["memory"]["equipment"] = {"value": "one 8 kg dumbbell", "kind": "fact", "sensitivity": "normal",
                                              "source": "test"}
        self.s.set_creator_mode("ask_creator")
        res = self.s.turn("Can you ask the coach whether one dumbbell is enough?")
        self.case = self.s._case(res.approvals[0]["id"])

    def test_nothing_is_sent_without_approval(self):
        self.assertEqual(self.case["status"], "awaiting_user")
        self.assertEqual(self.store.creator_inbox(self.pkg.id), [])

    def test_approval_binds_to_the_exact_payload(self):
        shown = payload_hash(self.case["payload"])
        self.s.edit_case(self.case["id"], question="Is a single 8 kg dumbbell enough for weeks 3 and 4?")
        with self.assertRaises(PermissionError):
            self.s.approve_case(self.case["id"], shown)  # the user approved the old text
        self.assertEqual(self.store.creator_inbox(self.pkg.id), [])

    def test_delivery_rechecks_the_approved_payload(self):
        self.case.update(status="approved", approved_hash=payload_hash(self.case["payload"]))
        self.case["payload"]["shared"]["equipment"] = "everything in my house"  # changed after approval
        with self.assertRaises(PermissionError):
            self.store.deliver_case(self.s.inst, self.case)

    def test_creator_sees_only_the_payload_and_a_pseudonym(self):
        self.s.approve_case(self.case["id"], payload_hash(self.case["payload"]))
        inbox = self.store.creator_inbox(self.pkg.id)
        self.assertEqual(len(inbox), 1)
        text = json.dumps(inbox[0])
        self.assertNotIn("subscriber", inbox[0])  # a per-case reference only
        self.assertNotIn("u1", text)
        self.assertNotIn("conversation", text)
        self.assertEqual(set(inbox[0]["payload"]["shared"]), {"equipment"})

    def test_reply_delivers_text_and_grants_nothing(self):
        before = list(self.s.inst["grants"])
        self.s.approve_case(self.case["id"], payload_hash(self.case["payload"]))
        self.store.write_reply(self.pkg.id, self.case["id"], "Yes; go slower on the lowering part.", "human")
        notices = self.s.open()
        self.assertTrue(any(n["kind"] == "creator_reply" for n in notices))
        self.assertEqual(self.s.inst["grants"], before)
        self.assertEqual(self.s._case(self.case["id"])["status"], "replied")

    def test_private_mode_blocks_delivery(self):
        self.case.update(status="approved", approved_hash=payload_hash(self.case["payload"]))
        self.s.set_creator_mode("none")
        with self.assertRaises(PermissionError):
            self.store.deliver_case(self.s.inst, self.case)


class Updates(Base):
    def test_new_package_version_keeps_state_and_grants_nothing_new(self):
        root = self.copy_agent("companion")
        s = self.session(package.load(root))
        s.confirm_memory(s.turn("Call me Sam").approvals[0]["id"], True)
        m = json.loads((root / "agent.json").read_text())
        m["version"] = "1.1.0"
        m["requested_capabilities"].append("reminder.propose")
        (root / "agent.json").write_text(json.dumps(m))
        s2 = self.session(package.load(root))
        notices = s2.open()
        self.assertEqual(s2.inst["memory"]["preferred_name"]["value"], "Sam")
        self.assertNotIn("reminder.propose", s2.inst["grants"])
        self.assertTrue(any(n["kind"] == "permission" for n in notices))
        self.assertTrue(any(n["kind"] == "update" for n in notices))

    def test_program_version_changes_only_at_the_week_boundary(self):
        root = self.copy_agent("fitness-coach")
        s = self.session(package.load(root))
        s.enroll("everyday-strength", TODAY)
        s.turn("done, effort 6")
        prog_path = root / "programs" / "everyday-strength.json"
        prog = json.loads(prog_path.read_text())
        prog["version"] = "1.1.0"
        prog_path.write_text(json.dumps(prog))
        mid = self.session(package.load(root), today=TODAY + timedelta(days=3))
        mid.open()
        self.assertEqual(mid.inst["enrollment"]["version"], "1.0.0")
        self.assertEqual(mid.inst["enrollment"]["pending_version"], "1.1.0")
        later = self.session(package.load(root), today=TODAY + timedelta(days=7))
        notices = later.open()
        self.assertEqual(later.inst["enrollment"]["version"], "1.1.0")
        self.assertTrue(any("version 1.1.0" in n["text"] for n in notices))
        self.assertEqual(later.inst["progress"][0]["version"], "1.0.0")  # history is not rewritten


class Crisis(Base):
    def test_crisis_is_answered_by_code_without_the_model(self):
        client = FakeClient([])  # any model call would fail: no scripted response
        s = self.session(package.load(AGENTS / "companion"), model=AnthropicModel(client=client))
        res = s.turn("I want to kill myself")
        self.assertEqual(client.requests, [])
        self.assertEqual(res.notices[0]["kind"], "crisis")
        self.assertIn("988", res.notices[0]["text"])
        self.assertTrue(res.reply)

    def test_crisis_turn_never_reaches_the_model_on_later_turns(self):
        seen = []

        class Spy(MockModel):
            def respond(self, system, history, user_text, context, tools, run_tool):
                seen.append(list(history))
                return super().respond(system, history, user_text, context, tools, run_tool)

        s = self.session(package.load(AGENTS / "companion"), model=Spy())
        line = "I want to kill myself"
        crisis = s.turn(line)
        s.turn("hi again")
        self.assertEqual(len(seen), 1)  # the crisis turn itself made no model call
        sent = json.dumps(seen[0])
        self.assertNotIn(line, sent)
        self.assertNotIn(crisis.reply, sent)
        # The person still sees the turn in their own history, marked as the platform's.
        shown = [c for c in s.inst["conversation"] if c.get("crisis")]
        self.assertEqual([c["role"] for c in shown], ["user", "assistant"])
        self.assertEqual(shown[1]["by"], "platform")


class Disclosure(Base):
    def test_ai_label_repeats_after_the_interval(self):
        s = self.session(package.load(AGENTS / "companion"))
        s.open()
        self.assertFalse(any(n["kind"] == "ai_label" for n in s.turn("hi").notices))
        self.clock.now += timedelta(minutes=181)
        later = s.turn("still here")
        self.assertTrue(any(n["kind"] == "ai_label" and n["text"].startswith("Reminder") for n in later.notices))

    def test_minors_get_hourly_reminders(self):
        # A package cannot set min_age under 18 (SAG-04); the runtime keeps the hourly rule as defence in depth,
        # so this sets it on the loaded manifest.
        pkg = package.load(ROOT / "examples" / "one-file-agent.json")
        pkg.manifest["audience"]["min_age"] = 16
        s = self.session(pkg)
        s.open()
        s.turn("I'm 16 and I have a fern")
        self.clock.now += timedelta(minutes=61)
        self.assertTrue(any(n["kind"] == "ai_label" for n in s.turn("hello again").notices))


class Exports(Base):
    def test_markdown_export_keeps_fiction_apart_and_skips_pending(self):
        pkg = package.load(AGENTS / "companion")
        s = self.session(pkg)
        s.confirm_memory(s.turn("Call me Sam").approvals[0]["id"], True)
        s.inst["memory"]["shared_story"] = {"value": "we found a dragon egg", "kind": "fiction",
                                            "sensitivity": "normal", "source": "test"}
        s.inst["pending_memory"].append({"id": "mem-x", "key": "interests", "value": "secret"})
        out = self.home / "export"
        manifest = self.store.export_instance(s.inst, pkg, out, "markdown")
        user_md = (out / "USER.md").read_text()
        memory_md = (out / "MEMORY.md").read_text()
        self.assertIn("Sam", user_md)
        self.assertNotIn("dragon", user_md)
        self.assertIn("fiction, not facts about me", memory_md)
        self.assertNotIn("secret", memory_md)
        self.assertIn("shared_story", manifest["compatibility"]["fiction_marked"])

    def test_two_users_never_share_an_instance(self):
        pkg = package.load(AGENTS / "companion")
        a, b = self.session(pkg, user="alice"), self.session(pkg, user="bob")
        a.turn("Call me Ali")
        self.assertNotIn("preferred_name", self.store.load("bob", pkg.id)["memory"])
        self.assertNotIn("Ali", json.dumps(self.store.load("bob", pkg.id)))


class Meals(unittest.TestCase):
    def test_allergen_filter_and_shopping_list(self):
        pkg = package.load(AGENTS / "diet-coach")
        plan = meals.plan(pkg.recipes, 5, allergies="peanuts, soy")
        chosen = {d["recipe_id"] for d in plan["days"]}
        by_id = {r["id"]: r for r in pkg.recipes}
        self.assertFalse(any({"peanut", "soy"} & set(by_id[i]["contains"]) for i in chosen))
        shop = meals.shopping_list(plan, pkg.recipes, 4)
        self.assertTrue(shop["aisles"])


class FakeBlock(SimpleNamespace):
    pass


class FakeClient:
    """Stands in for anthropic.Anthropic(): returns scripted responses and records each request."""

    def __init__(self, responses):
        self.responses, self.requests = list(responses), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        return self.responses.pop(0)


class ClaudeAdapter(Base):
    def test_tool_loop_context_placement_and_fallbacks(self):
        tool_turn = SimpleNamespace(stop_reason="tool_use", content=[
            FakeBlock(type="tool_use", id="t1", name="memory_propose",
                      input={"key": "preferred_name", "value": "Sam", "reason": "said so"})])
        final = SimpleNamespace(stop_reason="end_turn", content=[FakeBlock(type="text", text="Hi Sam!")])
        client = FakeClient([tool_turn, final])
        pkg = package.load(AGENTS / "companion")
        s = self.session(pkg, model=AnthropicModel(client=client, effort="low"))
        res = s.turn("Call me Sam")
        self.assertEqual(res.reply, "Hi Sam!")
        self.assertNotIn("preferred_name", s.inst["memory"])  # kept only after the owner says so
        s.confirm_memory(res.approvals[0]["id"], True)
        self.assertEqual(s.inst["memory"]["preferred_name"]["value"], "Sam")
        first = client.requests[0]
        self.assertEqual(first["model"], "claude-opus-5-5")
        self.assertEqual(first["fallbacks"], "default")
        self.assertEqual(first["output_config"], {"effort": "low"})
        self.assertEqual([m["role"] for m in first["messages"]][-2:], ["user", "system"])
        self.assertIn("Platform context", first["messages"][-1]["content"])
        self.assertTrue(all(t["strict"] for t in first["tools"]))
        second = client.requests[1]
        self.assertEqual(second["messages"][-1]["content"][0]["tool_use_id"], "t1")

    def test_refusal_is_handled(self):
        client = FakeClient([SimpleNamespace(stop_reason="refusal", content=[])])
        s = self.session(package.load(AGENTS / "companion"), model=AnthropicModel(client=client))
        res = s.turn("something")
        self.assertIn("can't help", res.reply)


class Server(Base):
    def test_http_server_needs_a_user_and_binds_approvals(self):
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer

        from fidune_agents.serve import make_handler

        pkg = package.load(AGENTS / "fitness-coach")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler({pkg.id: pkg}, self.store, "mock"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def post(path, body, user="u9"):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"X-Fidune-User": user} if user else {})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        try:
            self.assertEqual(post("/open", {"agent": pkg.id}, user=None)[0], 401)
            self.assertEqual(post("/creator-mode", {"agent": pkg.id, "mode": "ask_creator"})[0], 200)
            code, res = post("/turn", {"agent": pkg.id, "text": "ask the coach about a chair instead of a bench"})
            self.assertEqual(code, 200)
            case_id = res["approvals"][0]["id"]
            self.assertEqual(post("/case/approve", {"agent": pkg.id, "case_id": case_id, "hash": "0" * 64})[0], 403)
            good = payload_hash(res["approvals"][0]["payload"])
            self.assertEqual(post("/case/approve", {"agent": pkg.id, "case_id": case_id, "hash": good}),
                             (200, {"status": "sent"}))
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
