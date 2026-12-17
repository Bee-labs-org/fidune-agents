"""play(): moves -> model, result, events (spec/FORMAT.md "Rules and moves"; plan 20261216-2115 phase 04).
Small inline experiences pin each semantic rule; expected values are literals worked out by hand."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from fidune_agents import experience
from fidune_agents.play import MAX_MOVES, PlayError, play

ROOT = Path(__file__).resolve().parent.parent
NOW, TODAY = "2026-12-16T09:30:00Z", "2026-12-16"
V = lambda p, *d: {"var": [p, *d]}  # noqa: E731


def exp(**fields) -> dict:
    """A minimal valid experience; `fields` replace or add top-level fields."""
    m = {"format": "fidune.experience.v1", "kind": "experience", "id": "test.play", "version": "1.0.0",
         "name": "Play test", "summary": "A test.", "creator": {"name": "BeeLabs"},
         "license": {"code": "Apache-2.0", "content": "CC-BY-4.0"}, "audience": {"min_age": 18},
         "template": "calculator",
         "ui": {"catalog": "fidune.native.v1", "components": {"button": {"version": 1}, "stat_tile": {"version": 1}},
                "fallback": "update"},
         "data": [{"id": "n", "type": "number", "scope": "session", "input": True, "min": 0, "max": 10},
                  {"id": "log", "type": "string", "scope": "session", "default": ""}],
         "formulas": [{"id": "double", "expr": {"*": [V("/data/n"), 2]}}],
         "steps": [{"id": "a", "show": [{"c": "button", "bind": []},
                                        {"c": "stat_tile", "id": "tile", "hidden": True, "bind": []}]},
                   {"id": "b", "show": [{"c": "button", "bind": []}]},
                   {"id": "c", "show": [{"c": "button", "bind": []}]}]}
    m.update(fields)
    return experience.build_experience(m).manifest  # every inline package here is valid


def log(text: str) -> dict:
    return {"set": "/data/log", "value": {"concat": [V("/data/log"), text]}}


def run(m, moves, **env):
    return play(m, moves, now=env.pop("now", NOW), today=env.pop("today", TODAY), **env)


class Semantics(unittest.TestCase):
    def test_formulas_recomputed_after_each_move_and_set(self):
        m = exp(rules=[{"on": "input", "do": [{"set": "/data/log", "value": {"concat": [V("/data/log"), V("/formulas/double")]}}]}])
        out = run(m, [{"set": "/data/n", "value": 1}, {"set": "/data/n", "value": 2.5}])
        self.assertEqual(out["model"]["data"], {"n": 2.5, "log": "25"})  # double was 2, then 5 when the rule ran
        self.assertEqual(out["model"]["formulas"], {"double": 5})

    def test_rules_fire_in_declared_order(self):
        m = exp(rules=[{"on": "input", "do": [log("1")]},
                       {"on": "input", "when": {"==": [V("/data/log"), "1"]}, "do": [log("2")]},
                       {"on": "input", "when": {"==": [V("/data/log"), "1"]}, "do": [log("3")]}])
        self.assertEqual(run(m, [{"set": "/data/n", "value": 1}])["model"]["data"]["log"], "12")

    def test_open_rules_then_step_rules_once(self):
        m = exp(rules=[{"on": "step", "do": [log("s"), {"goto": "c"}]},
                       {"on": "open", "do": [log("o"), {"goto": "b"}]}])
        out = run(m, [])
        self.assertEqual(out["model"]["data"]["log"], "os")  # a goto inside step rules does not fire them again
        self.assertEqual(out["model"]["step"], "c")
        self.assertEqual(out["events"], [{"type": "goto", "step": "b"}, {"type": "goto", "step": "c"}])

    def test_step_rules_only_when_the_step_changed(self):
        m = exp(rules=[{"on": "input", "do": [{"goto": "b"}, {"goto": "a"}]}, {"on": "step", "do": [log("s")]}])
        out = run(m, [{"set": "/data/n", "value": 1}])
        self.assertEqual(out["model"]["data"]["log"], "")
        self.assertEqual(out["model"]["step"], "a")

    def test_finish_stops_actions_and_rules_then_finish_rules_once(self):
        m = exp(rules=[{"on": "input", "do": [log("a"), {"finish": True}, log("x")]},
                       {"on": "input", "do": [log("y")]},
                       {"on": "step", "do": [log("z")]},
                       {"on": "finish", "do": [log("f"), {"goto": "c"}, {"finish": True}, {"reveal": "tile"}, log("g")]}])
        out = run(m, [{"set": "/data/n", "value": 1}, {"set": "/data/n", "value": 2}])
        self.assertEqual(out["model"]["data"], {"n": 1, "log": "afg"})
        self.assertEqual(out["model"]["step"], "a")  # goto does nothing in finish rules
        self.assertEqual(out["model"]["revealed"], ["tile"])
        self.assertEqual(out["result"]["finished"], True)
        self.assertEqual(out["events"], [{"type": "finish"}, {"type": "reveal", "id": "tile"},
                                         {"type": "ignored", "move": 1, "reason": "finished"}])

    def test_moves_that_are_ignored(self):
        m = exp(rules=[{"on": "input", "do": [log("i")]}])
        moves = [{"set": "/data/log", "value": "hack"}, {"set": "/formulas/double", "value": 9},
                 {"set": "/data/n", "value": "3"}, {"set": "/data/n", "value": 11}, {"set": "/data/n", "value": True},
                 {"set": "/data/n", "value": None}, {"set": "/shared/best", "value": 1}, {"set": "/data/n", "value": 10}]
        out = run(m, moves)
        self.assertEqual(out["model"]["data"], {"n": 10, "log": "i"})
        self.assertEqual([e.get("reason") for e in out["events"]],
                         ["not_input", "not_input", "type", "range", "type", "type", "not_input"])

    def test_refused_attempts(self):
        m = exp()
        with self.assertRaises(PlayError) as e:
            run(m, [{"set": "/data/n", "value": 1}] * (MAX_MOVES + 1))
        self.assertEqual(e.exception.code, "moves")
        self.assertEqual(run(m, [{"set": "/data/n", "value": 1}] * MAX_MOVES)["model"]["data"]["n"], 1)
        for bad in ([{"set": "/data/n"}], [{"set": "/data/n", "value": 1, "extra": 1}], ["x"], {"set": "/data/n"}):
            with self.assertRaises(PlayError):
                run(m, bad)
        for env in ({"today": "2026-02-30"}, {"now": "2026-12-16 09:30"}, {"joined": "yes"},
                    {"personal": {"n": 1}}):  # n is a session field
            with self.assertRaises(PlayError) as e:
                run(m, [], **env)
            self.assertEqual(e.exception.code, "env")
        with self.assertRaises(PlayError):
            play({"kind": "space"}, [], NOW, TODAY)

    def test_errors_give_null_and_score_bounds(self):
        m = exp(formulas=[{"id": "double", "expr": {"*": [V("/data/n"), 2]}},
                          {"id": "s", "expr": {"round": [{"-": [V("/formulas/double"), 5]}]}}],
                scoring={"score": "s", "label": "For fun"})
        self.assertEqual(run(m, [])["result"]["score"], None)  # n null -> type error -> null
        self.assertEqual(run(m, [{"set": "/data/n", "value": 1}])["result"]["score"], None)  # -3 is below 0
        self.assertEqual(run(m, [{"set": "/data/n", "value": 4}])["result"]["score"], 3)

    def test_deterministic_replay(self):
        m = exp(rules=[{"on": "input", "when": {">": [V("/data/n"), 5]}, "do": [{"reveal": "tile"}, {"goto": "b"}]}])
        moves = [{"set": "/data/n", "value": 3}, {"set": "/data/n", "value": 7}, {"set": "/data/n", "value": 9}]
        first = json.dumps(run(m, moves), sort_keys=True)
        self.assertEqual(json.dumps(run(m, moves), sort_keys=True), first)
        self.assertEqual(json.loads(first)["events"], [{"type": "reveal", "id": "tile"}, {"type": "goto", "step": "b"},
                                                       {"type": "goto", "step": "b"}])

    def test_play_never_imports_model_code(self):  # SPC-04: zero model calls
        code = ("import sys, json\n"
                "from fidune_agents import package, play\n"
                "pkg = package.load('examples/space/daily-challenge')\n"
                "out = play.play(pkg, [{'set': '/data/done', 'value': True}], '2026-12-16T09:30:00Z', '2026-12-16', joined=True)\n"
                "assert out['result']['finished'] is True\n"
                "bad = sorted(m for m in sys.modules if m.startswith(('fidune_agents.models', 'fidune_agents.runtime',"
                " 'fidune_agents.gateway', 'anthropic', 'urllib.request', 'http', 'socket')))\n"
                "print(json.dumps(bad))\n")
        res = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(res.stdout.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
