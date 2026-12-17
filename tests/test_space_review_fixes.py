"""Review fixes 2026-12-17 for fidune.experience.v1 (plan 20261216-2115, phases 02-04): huge integers, deep nesting,
the play budget, non-finite and malformed env, Unicode text, link hardening, strict `now`, checked rule writes,
duplicate keys, normalised defaults and explicit input-control fields. Expected values are literals."""

from __future__ import annotations

import copy
import json
import tempfile
import time
import unittest
from pathlib import Path

from fidune_agents import experience, expr, package, play as playmod, rules
from fidune_agents.bundle import load_bundle
from fidune_agents.play import MAX_EVALS, PlayError, play

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
NOW, TODAY = "2026-12-16T09:30:00Z", "2026-12-16"
V = lambda p, *d: {"var": [p, *d]}  # noqa: E731


def manifest(name: str) -> dict:
    folder = SPACE / name
    f = folder / ("space.json" if (folder / "space.json").is_file() else "experience.json")
    return json.loads(f.read_text(encoding="utf-8"))


def refusals(m: dict) -> set[str]:
    try:
        experience.build_experience(m)
    except package.PackageError as e:
        return {err[1:err.index("]")] for err in e.errors}
    return set()


def changed(name: str, change) -> dict:
    m = copy.deepcopy(manifest(name))
    change(m)
    return m


def exp(**fields) -> dict:
    m = {"format": "fidune.experience.v1", "kind": "experience", "id": "test.fixes", "version": "1.0.0",
         "name": "Fixes", "summary": "A test.", "creator": {"name": "BeeLabs"},
         "license": {"code": "Apache-2.0", "content": "CC-BY-4.0"}, "audience": {"min_age": 18},
         "template": "calculator",
         "ui": {"catalog": "fidune.native.v1", "components": {"form": {"version": 1}, "stat_tile": {"version": 1}},
                "fallback": "update"},
         "data": [{"id": "n", "type": "number", "scope": "session", "input": True, "min": 0, "max": 10},
                  {"id": "s", "type": "string", "scope": "session", "input": True}],
         "formulas": [{"id": "double", "expr": {"*": [V("/data/n"), 2]}}],
         "steps": [{"id": "a", "show": [{"c": "form", "bind": []}]}, {"id": "b", "show": [{"c": "form", "bind": []}]}]}
    m.update(fields)
    return experience.build_experience(m).manifest


def deep(n: int) -> dict:
    e: object = True
    for _ in range(n):  # built iteratively: json.dumps / repr of this would recurse
        e = {"not": [e]}
    return e  # type: ignore[return-value]


def bundle_text(manifest_text: str) -> bytes:
    return ('{"files":{},"format":"fidune.bundle.v1","manifest":' + manifest_text + "}").encode()


class HugeIntegers(unittest.TestCase):  # finding 1
    def test_validation_never_converts_to_float(self):
        self.assertEqual(expr.validate(10**400), ["[SPC-05.number] $: number outside -1e15..1e15"])
        self.assertEqual(expr.validate(-10**15), [])
        self.assertEqual(refusals(changed("calculator", lambda m: m["data"][0].update(default=10**400))),
                         {"SPC-04.kind"})  # "default is not a number within its bounds"
        self.assertEqual(refusals(changed("tracker", lambda m: m["data"][0].update(max=10**400))),
                         {"SPK-02.schema"})  # the schema bound ±1e15, compared as integers
        errors: list[str] = []
        rules.bounded_numbers({"a": [10**400, -10**400, 10**15]}, "m", errors)
        self.assertEqual(len(errors), 2)

    def test_values(self):
        number = {"type": "number"}
        self.assertEqual(experience.value_problem(number, 10**400), "range")
        self.assertEqual(experience.value_problem({"type": "list"}, [10**400]), "type")
        self.assertEqual(expr.run({"+": [V("/data/x"), 1]}, {"data": {"x": 10**400}}), (None, "range"))
        self.assertEqual(expr.run({"==": [V("/data/x"), V("/data/x")]}, {"data": {"x": 10**400}}), (False, None))
        self.assertEqual(expr.run({"concat": [V("/data/x")]}, {"data": {"x": 10**400}}), (None, "type"))


class DeepNesting(unittest.TestCase):  # finding 2
    def test_validate_and_walk_any_depth(self):
        e = deep(3000)
        self.assertEqual(expr.validate(e), ["[SPC-05.expr] deeper than 16 levels"])
        self.assertEqual(expr.run(e, {}), (None, "invalid"))
        self.assertEqual(expr.walk(e), [])
        self.assertEqual(expr.walk({"+": [V("/data/a"), [V("/data/b", V("/data/c"))], V("/data/a")]}),
                         ["/data/a", "/data/b", "/data/c"])

    def test_package_with_a_3000_deep_expression(self):
        m = changed("calculator", lambda m: m["formulas"][0].update(expr=deep(3000)))
        with self.assertRaises(package.PackageError) as e:
            experience.build_experience(m)
        self.assertEqual(e.exception.errors, ["[SPC-05.expr] formulas[0].expr: deeper than 16 levels"])
        text = json.dumps(manifest("calculator"))
        first = json.dumps(manifest("calculator")["formulas"][0]["expr"])
        deep_text = text.replace(first, '{"not":[' * 3000 + "true" + "]}" * 3000, 1)
        with self.assertRaises(package.PackageError) as e:
            load_bundle(bundle_text(deep_text))
        self.assertEqual(e.exception.errors, ["[SPC-05.expr] formulas[0].expr: deeper than 16 levels"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "experience.json").write_text(deep_text)
            with self.assertRaises(package.PackageError) as e:
                package.load(d)
            self.assertEqual(e.exception.errors, ["[SPC-05.expr] formulas[0].expr: deeper than 16 levels"])

    def test_deep_content_is_a_schema_error(self):
        value: object = "x"
        for _ in range(70):
            value = [value]
        m = changed("calculator", lambda m: m["content"].update(tree=value))
        with self.assertRaises(package.PackageError) as e:
            experience.build_experience(m)
        self.assertEqual(len(e.exception.errors), 1)
        self.assertTrue(e.exception.errors[0].startswith("[SPK-02.schema] $.content.tree[0][0]"), e.exception.errors)

    def test_depth_scan_skips_strings(self):
        tricky = '{"a": "[[[{{{\\"[[[", "b": [[1]]}'
        self.assertIsNone(experience._too_deep(tricky, 3))
        self.assertEqual(experience._too_deep(tricky, 2), ["b", 0])  # the path of the container that is too deep
        self.assertEqual(experience._too_deep('{"a": [1, {"b": [[2]]}]}', 4), ["a", 1, "b", 0])


class Budget(unittest.TestCase):  # finding 3
    def test_counting(self):
        def cost(e, model=None):
            b = expr.Budget(10**6)
            expr.run(e, model or {}, budget=b)
            return 10**6 - b.left
        self.assertEqual(cost({"+": [1, 2]}), 3)
        self.assertEqual(cost(V("/data/x")), 1)  # the pointer is not evaluated
        self.assertEqual(cost(V("/data/x", {"+": [1, 2]})), 4)  # the default is, when used
        self.assertEqual(cost({"and": [False, {"+": [1, 2]}]}), 2)  # skipped by short-circuiting
        self.assertEqual(cost({"in": [1, [1, 2]]}), 5)  # an array literal and each item
        with self.assertRaises(expr.BudgetExceeded):
            expr.run({"+": [1, 2]}, {}, budget=expr.Budget(2))

    def worst_case(self) -> dict:
        big = lambda src: {"+": [src] + [1] * 253}  # noqa: E731  256 nodes
        formulas = [{"id": f"f{i}", "expr": big(V("/data/n") if i == 0 else V(f"/formulas/f{i - 1}"))}
                    for i in range(64)]
        when = {">": [V("/formulas/f63"), 0]}
        return exp(formulas=formulas, rules=[{"on": "input", "when": when, "do": [{"set": "/data/s", "value": "x"}]}])

    def test_stress_refused_quickly(self):
        m = self.worst_case()
        start = time.monotonic()
        with self.assertRaises(PlayError) as e:
            play(m, [{"set": "/data/n", "value": i % 10} for i in range(200)], NOW, TODAY)
        self.assertEqual(e.exception.code, "budget")
        self.assertLess(time.monotonic() - start, 5.0)  # bounded by 200,000 node evaluations, not by the package
        self.assertEqual(MAX_EVALS, 200_000)

    def test_incremental_recompute_equals_full_recompute(self):
        m = exp(data=[{"id": "n", "type": "number", "scope": "session", "input": True, "min": 0, "max": 10},
                      {"id": "s", "type": "string", "scope": "session", "input": True},
                      {"id": "k", "type": "number", "scope": "session", "default": 0}],
                formulas=[{"id": "where", "expr": {"concat": [V("/step"), "-", V("/data/k")]}},
                          {"id": "double", "expr": {"*": [V("/data/n"), 2]}},
                          {"id": "both", "expr": {"concat": [V("/formulas/where"), V("/data/s", "")]}}],
                rules=[{"on": "input", "when": {">": [V("/data/n"), 3]}, "do": [{"goto": "b"}]},
                       {"on": "step", "do": [{"set": "/data/k", "value": {"+": [V("/data/k"), 1]}}]}])
        moves = [{"set": "/data/n", "value": 1}, {"set": "/data/s", "value": "x"}, {"set": "/data/n", "value": 5},
                 {"set": "/data/s", "value": "y"}]
        fast = play(m, moves, NOW, TODAY)
        original = playmod._Attempt.write

        def full(self, fid, value):  # the definition: every formula recomputed after every write
            self.stale = set(self.order)
            original(self, fid, value)
        playmod._Attempt.write = full
        try:
            slow = play(m, moves, NOW, TODAY)
        finally:
            playmod._Attempt.write = original
        self.assertEqual(fast, slow)
        self.assertEqual(fast["model"]["formulas"], {"where": "b-1", "double": 10, "both": "b-1y"})


class Env(unittest.TestCase):  # findings 4 and 10
    def setUp(self):
        self.m = manifest("quiz-ranked")
        self.daily = manifest("daily-challenge")

    def refused(self, m, **env):
        with self.assertRaises(PlayError) as e:
            play(m, [], **{"now": NOW, "today": TODAY, **env})
        self.assertEqual(e.exception.code, "env", env)

    def test_non_finite_never_crashes(self):
        inf = float("inf")
        self.assertEqual(expr.run({"<": [V("/data/x"), 1]}, {"data": {"x": inf}}), (None, "range"))
        self.assertEqual(expr.run({"==": [V("/data/x"), V("/data/x")]}, {"data": {"x": inf}}), (False, None))
        self.assertEqual(expr.run({"in": [V("/data/x"), [1]]}, {"data": {"x": float("nan")}}), (False, None))
        self.refused(self.m, shared={"best": inf})
        self.refused(self.daily, personal={"streak": inf})

    def test_shared_shape(self):
        row = {"rank": 1, "alias": "otter", "score": 10}
        ok = {"best": None, "rank": 2, "checkins": 0, "board": {"rows": [row] * 50, "you": None, "joined": False}}
        self.assertEqual(play(self.m, [], NOW, TODAY, shared=ok)["result"]["finished"], False)
        for bad in ({"best": 1.5}, {"best": -1}, {"rank": 0}, {"checkins": None}, {"board": None},
                    {"board": {**ok["board"], "rows": [row] * 51}},
                    {"board": {**ok["board"], "rows": [{**row, "extra": 1}]}},
                    {"board": {**ok["board"], "you": {"rank": 1}}}, {"board": {**ok["board"], "joined": 1}},
                    {"board": {**ok["board"], "rows": [{**row, "alias": "\ud800"}]}}, [], {"me": 1}):
            self.refused(self.m, shared=bad)

    def test_now_and_today_are_real(self):
        for now in ("2026-02-30T00:00:00Z", "2026-12-16T09:60:00Z", "2026-12-16T09:30:60Z", "2026-12-16T09:30:00.5Z",
                    "2026-12-16t09:30:00z", "2200-01-01T00:00:00Z", "２０２６-12-16T09:30:00Z", 1):
            self.refused(self.m, now=now)
        for today in ("2200-01-01", "2026-12-16T00:00:00Z", None):
            self.refused(self.m, today=today)
        self.assertEqual(play(self.m, [], "2024-02-29T23:59:59Z", "2024-02-29")["model"]["step"], "q1")

    def test_personal_values(self):
        self.refused(self.daily, personal={"last_day": "2026-02-30"})
        self.refused(self.daily, personal={"done": True})  # a session field
        out = play(self.daily, [], NOW, TODAY, personal={"streak": None, "last_day": None})
        self.assertEqual(out["model"]["data"], {"done": False, "streak": 0, "last_day": None})  # null keeps default


class UnicodeText(unittest.TestCase):  # finding 5
    def test_lone_surrogates(self):
        self.assertEqual(expr.validate("a\ud800"), ["[SPC-05.expr] $: string holds a lone surrogate (not Unicode text)"])
        self.assertEqual(refusals(changed("calculator", lambda m: m["content"].update(note="\udfff"))),
                         {"SPK-02.schema"})
        m = manifest("quiz-ranked")
        out = play(m, [{"set": "/data/a1", "value": "b\ud83d"}], NOW, TODAY)
        self.assertEqual(out["events"], [{"type": "ignored", "move": 0, "reason": "type"}])

    def test_scalar_comparison(self):
        self.assertEqual(expr.evaluate({"<": ["｡", "\U0001F600"]}, {}), True)
        self.assertEqual(expr.evaluate({"==": ["é", "é"]}, {}), False)
        self.assertEqual(expr.evaluate({"in": ["́", "é"]}, {}), True)


class Links(unittest.TestCase):  # finding 9
    def test_url_problems(self):
        for url in ("https://fidune.ai\\@example.com", "https://fidune.ai/a b", "https://fidune.ai/\t",
                    "https://fidune.ai/‮gpj.exe", "https://fidune.ai/‏", "https://fidune.ai/\x7f",
                    "https://192.168.1.10/admin", "https://10.0.0.1", "https://127.1", "https://[::1]/",
                    "https://localhost/x", "https://app.localhost/", "https://user@fidune.ai",
                    "https://user:pw@fidune.ai", "https://fidune.ai:8443/", "https://fidune.ai:443/",
                    "https://Fidune.ai/", "https://bücher.de/", "https://fidune..ai/", "https://-x.ai/",
                    "https://fidune.ai./", "http://fidune.ai", "https:fidune.ai", "https://fidune"):
            self.assertIsNotNone(experience.url_problem(url), url)
        for url in ("https://fidune.ai", "https://fidune.ai/path?q=1#top", "https://xn--bcher-kva.de/",
                    "https://creativecommons.org/licenses/by/4.0/", "https://a-b.c0.io/é"):
            self.assertIsNone(experience.url_problem(url), url)

    def test_creator_url_and_links(self):
        self.assertEqual(refusals(changed("calculator", lambda m: m["creator"].update(url="https://192.168.0.1/"))),
                         {"SPC-14.links"})
        self.assertEqual(refusals(changed("beelabs-space", lambda m: m["links"][0].update(url="https://x.ai‮/"))),
                         {"SPC-14.links"})


class RuleWrites(unittest.TestCase):  # findings 8, 11 and 13
    def test_set_checked_like_a_move(self):
        m = exp(data=[{"id": "n", "type": "number", "scope": "session", "input": True, "min": 0, "max": 10},
                      {"id": "s", "type": "string", "scope": "session", "default": "keep"},
                      {"id": "d", "type": "date", "scope": "session"}],
                rules=[{"on": "input", "do": [{"set": "/data/s", "value": V("/data/d")}]},  # d is null
                       {"on": "input", "do": [{"set": "/data/d", "value": "2026-12-16T00:00:00Z"}]},
                       {"on": "input", "do": [{"set": "/data/n", "value": 11}]},
                       {"on": "input", "when": {"+": ["a", 1]}, "do": [{"set": "/data/s", "value": "when"}]},
                       {"on": "input", "do": [{"set": "/data/d", "value": {"add_days": [V("/today"), 1]}}]}])
        out = play(m, [{"set": "/data/n", "value": 1}], NOW, TODAY)
        self.assertEqual(out["model"]["data"], {"n": 1, "s": "keep", "d": "2026-12-17"})
        self.assertEqual(out["events"], [{"type": "ignored", "rule": 0, "reason": "type"},
                                         {"type": "ignored", "rule": 1, "reason": "type"},
                                         {"type": "ignored", "rule": 2, "reason": "range"}])

    def test_defaults_are_normalised(self):
        m = exp(data=[{"id": "n", "type": "number", "scope": "session", "input": True, "default": 2.0},
                      {"id": "l", "type": "list", "scope": "session", "default": [1.0, {"v": -0.0}]}])
        data = play(m, [], NOW, TODAY)["model"]["data"]
        self.assertEqual(data, {"n": 2, "l": [1, {"v": 0}]})
        self.assertIs(type(data["n"]), int)
        self.assertIs(type(data["l"][1]["v"]), int)

    def test_today_coerced(self):
        m = manifest("daily-challenge")
        m["today"] = {"available": V("/content/prompt"), "progress": {"-": [0, 0.5]}, "next_step": V("/today"),
                      "deadline": V("/now")}
        m = experience.build_experience(m).manifest
        self.assertEqual(play(m, [], NOW, TODAY)["result"]["today"],
                         {"available": None, "progress": None, "next_step": TODAY, "deadline": None})


class DuplicateKeys(unittest.TestCase):  # finding 12
    def test_refused_anywhere_in_an_experience(self):
        text = json.dumps(manifest("calculator")).replace('"note": ', '"note": "a", "note": ', 1)
        with self.assertRaises(package.PackageError) as e:
            load_bundle(bundle_text(text))
        self.assertEqual(e.exception.errors,
                         ["[SPK-02.schema] the key 'note' appears twice in one JSON object (parsers must refuse "
                          "duplicates)"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "experience.json").write_text(text)
            with self.assertRaises(package.PackageError):
                package.load(d)
            (Path(d) / "experience.json").unlink()
            (Path(d) / "x.json").write_text(text)
            with self.assertRaises(package.PackageError):
                package.load(Path(d) / "x.json")


class InputControls(unittest.TestCase):  # extra: explicit `field`, document-order convention, slots
    def test_field_checks(self):
        show = lambda **kw: lambda m: m["steps"][0]["show"][0].update(**kw)  # noqa: E731
        for change in (show(field="/data/streak"), show(field="/data/nope"), show(fields=["/data/done"]),
                       lambda m: m["steps"][0]["show"][1].update(field="/data/done"),
                       lambda m: m["steps"][1]["show"].append({"c": "check_in", "field": "/data/done", "bind": []})):
            self.assertEqual(refusals(changed("daily-challenge", change)), {"SPC-04.kind"})
        self.assertEqual(refusals(changed("quiz-ranked", lambda m: m["steps"][0]["show"][0].update(field="/data/a2"))),
                         {"SPC-04.kind"})  # a2 is then written by two controls
        self.assertEqual(refusals(changed("calculator", lambda m: m["steps"][0]["show"][0].update(
            fields=["/data/distance", "/data/distance"]))), {"SPK-02.schema"})

    def test_slots(self):
        self.assertEqual(refusals(changed("calculator", lambda m: m["steps"][0]["show"][1]["bind"].append(
            {"slot": "colour", "value": "red"}))), {"SPC-04.kind"})

    def test_document_order_convention(self):
        d = lambda i, t: {"id": i, "type": t, "scope": "session", "input": True}  # noqa: E731
        m = {"data": [d("x", "number"), d("q1", "string"), d("q2", "string"), d("ok", "bool"), d("y", "number"),
                      {"id": "z", "type": "number", "scope": "session"}],
             "steps": [{"id": "s1", "show": [{"c": "form", "bind": []}, {"c": "choice_chips", "bind": []},
                                             {"c": "stat_tile", "bind": []}]},
                       {"id": "s2", "show": [{"c": "choice_chips", "field": "/data/q1", "bind": []},
                                             {"c": "button", "hidden": True, "id": "b", "bind": []},
                                             {"c": "check_in", "bind": []}, {"c": "form", "bind": []}]}]}
        self.assertEqual(experience.input_bindings(m), {
            "steps[0].show[0]": ["x", "y"],  # the first form takes every input left over
            "steps[0].show[1]": ["q2"],  # q1 is claimed explicitly by a later control
            "steps[1].show[0]": ["q1"],
            "steps[1].show[1]": ["ok"],  # hidden items count
            "steps[1].show[2]": [],
            "steps[1].show[3]": []})

    def test_templates_name_their_fields(self):
        for name in ("calculator", "daily-challenge", "quiz-ranked", "tracker", "research-chart"):
            m = manifest(name)
            controls = [item for s in m["steps"] for item in s["show"]
                        if item["c"] in ("choice_chips", "button", "check_in", "form")]
            self.assertTrue(controls and all("field" in c or "fields" in c for c in controls), name)
            explicit = experience.input_bindings(m)
            for item in controls:
                item.pop("field", None)
                item.pop("fields", None)
            self.assertEqual(experience.input_bindings(m), explicit, name)  # the convention agrees


if __name__ == "__main__":
    unittest.main()
