"""W2-09 (BRD-STU SPC-06, SPC-07, SPC-10; lead plan D-11, D-12): the six later Space templates (routine, planner,
lesson, poll, media collection, workbook), the `vote`, `progress` and `booking` services, `/shared/votes`, Fidune
media in `media[]` and saved-progress restore. The vectors (spec/vectors/experience-v1, play-v1) are checked in
test_space_examples; these tests pin the rules the vectors do not reach one by one."""

from __future__ import annotations

import copy
import json
import unittest
from datetime import date
from pathlib import Path

from fidune_agents import expr, media, package
from fidune_agents.experience import POLL_MIN_VOTES, build_experience, restore_progress
from fidune_agents.play import MIN_VOTES, PlayError, play, shared_problem

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
NOW, TODAY = "2026-12-16T09:30:00Z", "2026-12-16"
HEX = "d3e29912395644ff5eacebdfd70a9b155dfafd81ac618d5466d92c6776a08c1b"


def manifest(name: str) -> dict:
    return json.loads((SPACE / name / "experience.json").read_text(encoding="utf-8"))


def rules_of(m: dict) -> list[str]:
    """Sorted rule IDs the validator gives ([] = valid)."""
    try:
        build_experience(m, pii=True, today=date(2026, 12, 16))
        return []
    except package.PackageError as e:
        return sorted({x[1:x.index("]")] for x in e.errors})


def errors_of(m: dict) -> list[str]:
    try:
        build_experience(m, today=date(2026, 12, 16))
        return []
    except package.PackageError as e:
        return e.errors


class Examples(unittest.TestCase):
    def test_six_examples_validate_with_their_services(self):
        want = {"routine": ("routine", ["progress"]), "planner": ("planner", ["progress"]),
                "lesson": ("lesson", []), "poll": ("poll", ["vote", "share"]),
                "media-collection": ("media_collection", ["share"]), "workbook": ("workbook", ["progress"])}
        for name, (template, services) in want.items():
            pkg = package.load(SPACE / name, pii=True, today=date(2026, 12, 16))
            self.assertEqual((pkg.template, pkg.services, pkg.ranked), (template, services, False), name)
            self.assertNotIn("scoring", pkg.manifest, name)

    def test_media_collection_mixes_providers_in_order(self):
        m = manifest("media-collection")
        self.assertEqual([(x["provider"], x["kind"]) for x in m["media"]], [("youtube", "video"), ("fidune", "image")])
        self.assertEqual(m["media"][1]["rights"], {"owner": "Example Studio", "licence": "own"})


class Routine(unittest.TestCase):
    def test_one_step_is_refused(self):
        m = manifest("routine")
        m["steps"] = [m["steps"][3]]
        m["rules"] = [r for r in m["rules"] if r["on"] == "open"]
        self.assertEqual(rules_of(m), ["SPC-06.routine"])

    def test_personal_list_also_records_the_day(self):
        m = manifest("routine")
        m["data"].append({"id": "log", "type": "list", "scope": "personal", "default": []})
        m["data"][3]["type"] = "string"
        self.assertEqual(rules_of(m), [])

    def test_timer_bounds_are_schema(self):
        for seconds in (4, 3601, 30.5):
            m = manifest("routine")
            m["steps"][0]["timer"] = seconds
            self.assertEqual(rules_of(m), ["SPK-02.schema"], seconds)

    def test_ranked_routine_is_refused(self):
        m = manifest("routine")
        m["formulas"].append({"id": "pts", "expr": {"if": [{"var": ["/data/back"]}, 1, 0]}})
        m["scoring"] = {"score": "pts", "label": "For fun"}
        self.assertEqual(rules_of(m), ["SPC-06.routine"])


class Planner(unittest.TestCase):
    def test_valid_default_items(self):
        m = manifest("planner")
        m["data"][0]["default"] = [{"date": "2026-12-21", "text": "Swim"}]
        self.assertEqual(rules_of(m), [])

    def test_item_shapes(self):
        for bad in ({"date": "2026-12-21"}, {"date": "tomorrow", "text": "Swim"}, {"date": "2026-12-21", "text": " "},
                    {"date": "2026-12-21", "text": "Swim", "x": 1}, "Swim"):
            m = manifest("planner")
            m["data"][0]["default"] = [bad]
            self.assertEqual(rules_of(m), ["SPC-06.planner"], bad)

    def test_two_item_lists_and_a_session_field(self):
        m = manifest("planner")
        m["data"].append({"id": "more", "type": "list", "scope": "personal", "default": [], "input": True})
        m["steps"][0]["show"][0]["fields"].append("/data/more")
        self.assertIn("exactly one personal list input field", " ".join(errors_of(m)))
        m = manifest("planner")
        m["data"].append({"id": "note", "type": "string", "scope": "session"})
        self.assertIn("a planner keeps personal fields only", " ".join(errors_of(m)))


class Lesson(unittest.TestCase):
    def test_quiz_step_is_optional(self):
        m = manifest("lesson")
        m["steps"] = [s for s in m["steps"] if s["id"] != "check"]
        m["rules"] = m["rules"][:2] + [{"on": "input", "when": {"var": ["/data/read3"]}, "do": [{"goto": "end"}]}]
        m["data"] = m["data"][:3]
        m["formulas"] = []
        m["steps"][-1]["show"][0]["bind"] = [{"slot": "label", "value": "Lesson done"}]
        m["ui"]["components"].pop("choice_chips")
        self.assertEqual(rules_of(m), [])

    def test_a_lesson_may_be_scored_under_spc_12(self):
        m = manifest("lesson")
        m["formulas"].append({"id": "pts", "expr": {"if": [{"var": ["/formulas/right"]}, 1, 0]}})
        m["scoring"] = {"score": "pts", "label": "For fun"}
        self.assertEqual(rules_of(m), [])
        m["scoring"]["score"] = "right"  # a bool is not a whole number
        self.assertEqual(rules_of(m), ["SPC-12.ranked"])


class Poll(unittest.TestCase):
    def test_string_options(self):
        m = manifest("poll")
        m["content"]["options"] = ["Morning", "Evening"]
        m["steps"][1]["show"][1]["bind"][0]["value"] = "Morning"
        m["steps"][1]["show"][2]["bind"][0]["value"] = "Evening"
        self.assertEqual(rules_of(m), [])
        m["content"]["options"] = ["Morning"]
        m["steps"][1]["show"].pop(2)
        self.assertEqual(rules_of(m), ["SPC-06.poll"])
        m["content"]["options"] = ["Morning", " "]
        self.assertEqual(rules_of(m), ["SPC-06.poll"])

    def test_options_must_be_fixed(self):
        m = manifest("poll")
        m["steps"][0]["show"][0]["bind"][1]["value"] = {"var": ["/content/options", []]}
        self.assertIn("a poll's options are fixed", " ".join(errors_of(m)))
        m["steps"][0]["show"][0]["bind"].pop(1)
        self.assertIn("a poll's options are fixed", " ".join(errors_of(m)))

    def test_one_question_only(self):
        m = manifest("poll")
        m["data"].append({"id": "again", "type": "string", "scope": "session", "input": True})
        m["steps"][1]["show"][3] = {"c": "choice_chips", "field": "/data/again",
                                    "bind": [{"slot": "options", "value": {"var": ["/content/options"]}}]}
        self.assertIn("exactly one input control", " ".join(errors_of(m)))

    def test_services(self):
        for services, want in ((["vote", "progress"], ["SPC-06.poll", "SPC-10.services"]),
                               (["vote", "booking"], ["SPC-06.poll"]),
                               (["vote", "attempts"], ["SPC-06.poll"]),
                               (["vote", "checkin"], ["SPC-06.poll"])):
            m = manifest("poll")
            m["services"] = services
            self.assertEqual(rules_of(m), want, services)

    def test_ranked_poll(self):
        m = manifest("poll")
        m["ranked"] = True
        self.assertIn("SPC-06.poll", rules_of(m))

    def test_d12_min_group(self):
        self.assertEqual(POLL_MIN_VOTES, 10)
        self.assertEqual(MIN_VOTES, 10)


class Workbook(unittest.TestCase):
    def test_needs_an_input_control(self):
        m = manifest("workbook")
        for s in m["steps"]:
            s["show"] = [s["show"][1]]
        m["ui"]["components"].pop("form")
        self.assertIn("a workbook needs a step with an input control", " ".join(errors_of(m)))

    def test_checkin_refused(self):
        m = manifest("workbook")
        m["services"] = ["progress", "checkin"]
        self.assertEqual(rules_of(m), ["SPC-06.workbook"])


class Services(unittest.TestCase):
    def test_shared_votes_needs_vote(self):
        m = manifest("lesson")
        m["steps"][4]["show"].append({"c": "stat_tile", "bind": [{"slot": "value", "value": {"var": ["/shared/votes/total"]}}]})
        self.assertEqual(rules_of(m), ["SPC-10.services"])

    def test_booking_is_allowed_on_routine_and_lesson(self):
        for name in ("routine", "lesson", "workbook"):
            m = manifest(name)
            m["services"] = [*m.get("services", []), "booking"]
            self.assertEqual(rules_of(m), [], name)

    def test_progress_on_a_first_five_template(self):
        m = json.loads((SPACE / "tracker" / "experience.json").read_text())
        m["services"] = ["progress"]
        self.assertEqual(rules_of(m), [])

    def test_media_collection_refuses_checkin(self):
        m = manifest("media-collection")
        m["services"] = ["checkin"]
        self.assertEqual(rules_of(m), ["SPC-06.media_collection"])


class FiduneMedia(unittest.TestCase):
    def test_valid_id(self):
        for kind in ("image", "video", "audio"):
            self.assertTrue(media.valid_id("fidune", kind, HEX))
        self.assertFalse(media.valid_id("fidune", "playlist", HEX))
        self.assertFalse(media.valid_id("fidune", "image", HEX[:-1]))
        self.assertFalse(media.valid_id("fidune", "image", HEX + "\n"))
        self.assertFalse(media.valid_id("youtube", "image", "aqz-KE-bpKQ"))

    def test_rights_and_release(self):
        m = manifest("media-collection")
        m["media"][1].update(likeness=True, rights={"owner": "Example Studio", "licence": "own", "release_ref": "REL-1"})
        self.assertEqual(rules_of(m), [])

    def test_fidune_media_on_a_space(self):
        space = json.loads((SPACE / "beelabs-space" / "space.json").read_text())
        space["media"].append({"provider": "fidune", "kind": "audio", "id": HEX, "title": "Welcome",
                               "rights": {"owner": "Example Studio", "licence": "own"}})
        self.assertEqual(rules_of(space), [])

    def test_paste_never_gives_fidune(self):
        self.assertIsNone(media.parse(f"https://fidune.ai/media/{HEX}"))


class SharedVotes(unittest.TestCase):
    def test_pointer(self):
        self.assertTrue(expr.pointer_ok("/shared/votes"))
        self.assertTrue(expr.pointer_ok("/shared/votes/counts/0"))
        self.assertFalse(expr.pointer_ok("/shared/progress"))
        self.assertFalse(expr.pointer_ok("/shared/checkins/x"))

    def test_shapes(self):
        ok = [{"counts": None, "total": None, "mine": None}, {"counts": None, "total": None, "mine": 5},
              {"counts": [10, 0], "total": 10, "mine": 1}, {"counts": [2.0, 8, 0, 0, 0, 0], "total": 10, "mine": None}]
        bad = [{"counts": [5, 4], "total": 9, "mine": None}, {"counts": [5, 5], "total": None, "mine": None},
               {"counts": None, "total": 10, "mine": None}, {"counts": [10], "total": 10, "mine": None},
               {"counts": [5, 6], "total": 10, "mine": None}, {"counts": [11, -1], "total": 10, "mine": None},
               {"counts": [5, 5], "total": 10, "mine": 2}, {"counts": None, "total": None, "mine": 6},
               {"counts": None, "total": None, "mine": True}, {"counts": [5, 5.5], "total": 10.5, "mine": None},
               {"counts": None, "total": None}, []]
        for v in ok:
            self.assertIsNone(shared_problem({"votes": v}), v)
        for v in bad:
            self.assertIsNotNone(shared_problem({"votes": v}), v)

    def test_vote_is_never_scored(self):
        pkg = package.load(SPACE / "poll")
        got = play(pkg, [{"set": "/data/choice", "value": "morning"}], NOW, TODAY,
                   shared={"votes": {"counts": [6, 2, 1, 1], "total": 10, "mine": 0}})
        self.assertEqual(got["result"], {"finished": True, "score": None, "today": None})
        with self.assertRaises(PlayError) as e:
            play(pkg, [], NOW, TODAY, shared={"votes": {"counts": [6, 3], "total": 9, "mine": 0}})
        self.assertEqual(e.exception.code, "env")


class RestoreProgress(unittest.TestCase):
    def test_keeps_only_fitting_personal_fields(self):
        m = manifest("workbook")
        saved = {"goal": "Walk after lunch", "why": None, "start": "someday", "gone": "x", "first_step": 3}
        self.assertEqual(restore_progress(m, saved), {"goal": "Walk after lunch", "why": None})
        self.assertEqual(restore_progress(m, ["goal"]), {})

    def test_restored_values_always_play(self):
        m = manifest("routine")
        saved = {"days": -2, "last_day": "2026-12-15", "neck": True}  # days now has min 0; neck is session
        personal = restore_progress(m, saved)
        self.assertEqual(personal, {"last_day": "2026-12-15"})
        got = play(m, [], NOW, TODAY, personal=personal)
        self.assertEqual(got["model"]["data"]["days"], 0)
        with self.assertRaises(PlayError):
            play(m, [], NOW, TODAY, personal=saved)

    def test_does_not_change_the_input(self):
        m = manifest("planner")
        saved = {"items": [{"date": "2026-12-21", "text": "Swim"}]}
        before = copy.deepcopy(saved)
        self.assertEqual(restore_progress(m, saved), saved)
        self.assertEqual(saved, before)


if __name__ == "__main__":
    unittest.main()


class ReviewFixes(unittest.TestCase):
    """Review of e90aea0 (2026-12-20)."""

    def test_restore_drops_a_planner_list_with_a_bad_item(self):
        m = manifest("planner")
        good = [{"date": "2026-12-21", "text": "Swim"}]
        for bad in ({"date": "2026-02-30", "text": "Swim"}, {"date": "2026-12-21", "text": " "},
                    {"date": "2026-12-21", "text": "x", "extra": 1}, "Swim", {"x": "2026-12-21", "value": 1}):
            self.assertEqual(restore_progress(m, {"items": good + [bad]}), {}, bad)
        self.assertEqual(restore_progress(m, {"items": good}), {"items": good})

    def test_restore_drops_a_routine_list_of_non_dates(self):
        m = manifest("routine")
        m["data"].append({"id": "log", "type": "list", "scope": "personal", "default": []})
        self.assertEqual(restore_progress(m, {"log": ["2026-12-15", "2026-12-16"]}), {"log": ["2026-12-15", "2026-12-16"]})
        self.assertEqual(restore_progress(m, {"log": ["2026-12-15", "yesterday"], "days": 2}), {"days": 2})

    def test_rights_text(self):
        for owner in ("", " ", "\t", "Bee‮Labs", "Bee\x00Labs", "Bee‏Labs"):
            m = manifest("media-collection")
            m["media"][1]["rights"]["owner"] = owner
            want = ["SNX-05.rights", "SPK-03.control"] if "\x00" in owner else ["SNX-05.rights"]  # EIF-B 2026-12-20
            self.assertEqual(rules_of(m), want, repr(owner))
        m = manifest("media-collection")
        m["media"][1]["rights"]["owner"] = "Bee Labs Ltd."
        self.assertEqual(rules_of(m), [])

    def test_agent_media_rights_text(self):
        from fidune_agents.schema_vectors import HEX as AHEX, RIGHTS, bundle_doc, got_rules, m as agent
        def media_with(rights):
            return got_rules(bundle_doc(agent(content={"media": [{"id": AHEX, "kind": "image", "title": "A",
                                                                   "rights": rights}]})))
        self.assertEqual(media_with(RIGHTS), [])
        self.assertEqual(media_with({"owner": " ", "licence": "own"}), ["SNX-05.rights"])
        self.assertEqual(media_with({**RIGHTS, "release_ref": "rel\u2066x"}), ["SNX-05.rights"])

    def test_poll_options_unique_and_short(self):
        m = manifest("poll")
        m["content"]["options"][1]["id"] = "morning"
        self.assertIn("option ids are unique", " ".join(errors_of(m)))
        m = manifest("poll")
        m["content"]["options"][0]["label"] = "x" * 81
        self.assertEqual(rules_of(m), ["SPC-06.poll"])
        m["content"]["options"][0]["label"] = "x" * 80
        self.assertEqual(rules_of(m), [])

    def test_media_ids_unique(self):
        space = json.loads((SPACE / "beelabs-space" / "space.json").read_text())
        space["media"].append(dict(space["media"][0], title="Again"))
        self.assertEqual(rules_of(space), ["SPC-13.media"])

    def test_votes_pointer_keys(self):
        for p in ("/shared/votes", "/shared/votes/counts", "/shared/votes/counts/5", "/shared/votes/total",
                  "/shared/votes/mine"):
            self.assertTrue(expr.pointer_ok(p), p)
        for p in ("/shared/votes/x", "/shared/votes/total/0", "/shared/votes/mine/x", "/shared/votes/counts/0/x",
                  "/shared/votes/counts/a"):
            self.assertFalse(expr.pointer_ok(p), p)

    def test_votes_snapshot_and_options(self):
        pkg = package.load(SPACE / "poll")
        for votes in ({"counts": [5, 3, 2, 2], "total": 12, "mine": None},   # not a multiple of 5
                      {"counts": [5, 5], "total": 10, "mine": None},         # one count per option (4)
                      {"counts": None, "total": None, "mine": 4}):           # mine beyond the 4 options
            with self.assertRaises(PlayError, msg=votes):
                play(pkg, [], NOW, TODAY, shared={"votes": votes})
        for votes in ({"counts": [4, 3, 2, 1], "total": 10, "mine": 3}, {"counts": [9, 6, 3, 2], "total": 20, "mine": None},
                      {"counts": None, "total": None, "mine": 3}):
            play(pkg, [], NOW, TODAY, shared={"votes": votes})
