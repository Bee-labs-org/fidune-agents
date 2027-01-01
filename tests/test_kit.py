"""The native component kit's data (BRD-STU v0.2 SNX-01..04). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import copy
import json
import unittest
from datetime import date
from pathlib import Path

from fidune_agents import kit, package, program

ROOT = Path(__file__).resolve().parent.parent
FITNESS = ROOT / "agents" / "fitness-coach"
START = date(2026, 12, 7)
RUN = "f" * 32


def op(n: int) -> str:
    return f"{n:032x}"


class KitTest(unittest.TestCase):
    def setUp(self):
        self.pkg = package.load(FITNESS)
        self.prog = self.pkg.programs["everyday-strength"]
        self.enr = program.enroll(self.prog, START)
        self.progress: list[dict] = []
        self.state = kit.new_state()

    def session(self, today=START, sid=None):
        return kit.kit_session(self.pkg, self.enr, self.progress, today, sid)

    def ev(self, n, kind, **kw):
        base = {"op": op(n), "run": RUN, "seq": n, "session": "w1-a", "version": "1.0.0", "week": 1, "kind": kind}
        base.update(kw)
        return base

    def uc9(self):
        """UC-9: three sets of 8, a swap the coach allows, finish with effort 7."""
        return [self.ev(1, "start"),
                self.ev(2, "set", step=1, set=1, reps=8),
                self.ev(3, "set", step=1, set=2, reps=8),
                self.ev(4, "set", step=1, set=3, reps=8, weight="0"),
                self.ev(5, "swap", step=2, to="wall-push-up"),
                self.ev(6, "finish", date="2026-12-07", effort=7)]

    # -- the session the player shows ---------------------------------------------------------------

    def test_kit_session_has_the_creators_steps_and_the_kit_settings(self):
        s = self.session()
        self.assertEqual(s["format"], "fidune.kit-session.v1")
        self.assertEqual((s["session"], s["week"], s["version"]), ("w1-a", 1, "1.0.0"))
        squat = s["steps"][1]
        self.assertEqual((squat["name"], squat["sets"], squat["reps"], squat["rest_seconds"]),
                         ("Bodyweight squat", 2, "8-10", 60))
        self.assertEqual(squat["alternatives"], [{"exercise": "chair-squat", "name": "Sit-to-stand from a chair"}])
        self.assertEqual(s["steps"][0]["minutes"], 3)
        self.assertEqual(sorted(s["kit"]), ["rest_timer", "set_logger"])
        self.assertEqual(s["kit"]["set_logger"]["weight_step"], "2.5")
        json.dumps(s)  # plain data only

    def test_kit_session_skips_done_sessions_and_refuses_an_unknown_one(self):
        self.progress.append({"session_id": "w1-a", "week": 1, "effort": 6})
        self.assertEqual(self.session()["session"], "w1-b")
        self.assertEqual(self.session(sid="w1-a")["session"], "w1-a")
        with self.assertRaises(ValueError):
            self.session(sid="w9-z")
        self.assertIsNone(self.session(today=date(2026, 12, 1)))

    def held(self):
        """SCR-02: the version the person still follows while 1.0.0 waits for their next week (week 1 holds one
        session, and its squat step is gone)."""
        h = copy.deepcopy(self.prog)
        h["version"] = "0.9.0"
        w1 = h["weeks"][0]
        w1["sessions"] = [copy.deepcopy(s) for s in w1["sessions"] if s["id"] == "w1-b"]
        w1["sessions"][0]["title"] = "Held full body B"
        return h

    def test_the_player_serves_the_version_the_person_follows(self):
        held = self.held()
        enr = program.enroll(held, START)
        s = kit.kit_session(self.pkg, enr, [], START, program=held)
        self.assertEqual((s["session"], s["version"], s["title"]), ("w1-b", "0.9.0", "Held full body B"))
        self.assertEqual([x["exercise"] for x in s["steps"]],
                         [x["exercise"] for x in held["weeks"][0]["sessions"][0]["exercises"]])
        # No program: the package's own version, as before.
        self.assertEqual(kit.kit_session(self.pkg, enr, [], START)["session"], "w1-a")
        self.assertEqual(kit.kit_session(self.pkg, enr, [], START, program=None), kit.kit_session(self.pkg, enr, [], START))

    def test_a_program_of_another_id_changes_nothing(self):
        other = self.held()
        other["id"] = "another-program"
        self.assertEqual(kit.kit_session(self.pkg, self.enr, [], START, program=other), self.session())

    def test_a_package_without_a_session_player_has_no_kit_session(self):
        pkg = copy.deepcopy(self.pkg)
        pkg.manifest["ui"].pop("components")
        with self.assertRaises(ValueError):
            kit.kit_session(pkg, self.enr, [], START)

    # -- the session log, exactly once and in order (SNX-03) ------------------------------------------

    def test_uc9_log_is_applied_once_and_records_the_session(self):
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, self.uc9())
        self.assertEqual(r["applied"], [op(n) for n in range(1, 7)])
        self.assertEqual((r["duplicate"], r["refused"]), ([], []))
        self.assertEqual(len(self.progress), 1)
        rec = self.progress[0]
        self.assertEqual((rec["session_id"], rec["effort"], rec["version"]), ("w1-a", 7, "1.0.0"))
        self.assertEqual([x["reps"] for x in rec["sets"]], [8, 8, 8])
        self.assertEqual(rec["swaps"], {"2": "wall-push-up"})
        self.assertEqual(program.summary(self.enr, self.prog, self.progress, START)["weeks"][0]["sessions_done"], 1)

    def test_a_replayed_upload_changes_nothing(self):
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, self.uc9())
        before = (copy.deepcopy(self.state), copy.deepcopy(self.progress))
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, self.uc9())
        self.assertEqual(r["applied"], [])
        self.assertEqual(r["duplicate"], [op(n) for n in range(1, 7)])
        self.assertEqual((self.state, self.progress), before)

    def test_a_partial_upload_then_a_retry_applies_the_rest_once(self):
        events = self.uc9()
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, events[:3])
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, events)
        self.assertEqual(r["duplicate"], [op(1), op(2), op(3)])
        self.assertEqual(r["applied"], [op(4), op(5), op(6)])
        self.assertEqual(len(self.progress), 1)

    def test_a_gap_or_a_reused_seq_is_refused_so_the_phone_resends(self):
        events = self.uc9()
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, [events[0], events[2]])
        self.assertEqual(r["applied"], [op(1)])
        self.assertEqual(r["refused"], [{"op": op(3), "rule": "SNX-03.order"}])
        again = dict(events[1], op=op(99), seq=1)
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, [again])
        self.assertEqual(r["refused"], [{"op": op(99), "rule": "SNX-03.order"}])

    def test_bad_values_are_refused_with_their_rule(self):
        bad = {
            "SNX-03.op": self.ev(1, "start", op="not-an-op-id"),
            "SNX-03.kind": self.ev(1, "dance"),
            "SNX-03.session": self.ev(1, "start", session="w9-z"),
            "SNX-03.step": self.ev(1, "set", step=9, set=1, reps=8),
            "SNX-03.set": self.ev(1, "set", step=1, set=0, reps=8),
            "SNX-03.reps": self.ev(1, "set", step=1, set=1, reps=51),
            "SNX-03.weight": self.ev(1, "set", step=1, set=1, reps=8, weight="3.3"),
            "SNX-03.swap": self.ev(1, "swap", step=1, to="goblet-squat"),
            "SNX-03.effort": self.ev(1, "finish", date="2026-12-07", effort=11),
            "SNX-03.date": self.ev(1, "finish", date="yesterday"),
        }
        for rule, event in bad.items():
            with self.subTest(rule=rule):
                state, progress = kit.new_state(), []
                r = kit.apply_log(state, self.pkg, self.enr, progress, [event])
                self.assertEqual([x["rule"] for x in r["refused"]], [rule])
                self.assertEqual((state, progress), (kit.new_state(), []))
        both = self.ev(1, "set", step=1, set=1, reps=8, seconds=30)
        self.assertEqual(kit.apply_log(kit.new_state(), self.pkg, self.enr, [], [both])["refused"][0]["rule"], "SNX-03.reps")
        ok = self.ev(1, "set", step=1, set=1, seconds=30, weight="22.5")
        self.assertEqual(kit.apply_log(kit.new_state(), self.pkg, self.enr, [], [ok])["applied"], [op(1)])

    def test_the_same_session_played_again_is_a_new_run(self):
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, self.uc9())
        again = [dict(e, op=op(100 + i), run="e" * 32) for i, e in enumerate(self.uc9())]
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, again)
        self.assertEqual((len(r["applied"]), r["refused"]), (6, []))
        self.assertEqual([p["run"] for p in self.progress], [RUN, "e" * 32])

    def test_a_run_keeps_one_session_and_needs_a_run_id(self):
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, [self.ev(1, "start", run="nope")])
        self.assertEqual(r["refused"], [{"op": op(1), "rule": "SNX-03.run"}])
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, [self.ev(1, "start")])
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, [self.ev(2, "set", session="w1-b", step=1, set=1, reps=8)])
        self.assertEqual(r["refused"], [{"op": op(2), "rule": "SNX-03.session"}])

    def test_nothing_is_applied_after_finish(self):
        events = self.uc9()
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, events)
        late = self.ev(7, "set", step=1, set=4, reps=8)
        r = kit.apply_log(self.state, self.pkg, self.enr, self.progress, [late])
        self.assertEqual(r["refused"], [{"op": op(7), "rule": "SNX-03.finished"}])

    def test_a_new_program_version_mid_session_keeps_the_started_version(self):
        events = self.uc9()
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, events[:3])
        self.enr["version"] = "1.1.0"  # the creator released an update while the person trained offline
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, events)
        self.assertEqual(self.progress[0]["version"], "1.0.0")

    def test_summary_tolerates_a_session_without_effort(self):
        events = self.uc9()
        events[-1].pop("effort")
        kit.apply_log(self.state, self.pkg, self.enr, self.progress, events)
        week = program.summary(self.enr, self.prog, self.progress, START)["weeks"][0]
        self.assertEqual((week["sessions_done"], week["average_effort"]), (1, None))


if __name__ == "__main__":
    unittest.main()
