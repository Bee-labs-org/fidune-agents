"""Space SDK v1 (spec/space-sdk.md): host checks, vectors, the reference client file and the house templates."""

import json
import re
import unittest
from pathlib import Path

from fidune_agents import hosted, houses, sdk_check
from fidune_agents.sdk_check import Host

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors" / "space-sdk-v1.json"
SDK = ROOT / "sdk" / "fidune-space.js"


def msg(i: int, op: str, args=None) -> dict:
    return {"fidune": "1", "id": i, "op": op, "args": {} if args is None else args}


class HostChecks(unittest.TestCase):
    def test_success_criteria(self):
        # a finish carrying a score is refused bad_args (D-27)
        h = Host("ranked", services=["attempts", "rankings"])
        self.assertTrue(h.handle(msg(1, "start"))["ok"])
        self.assertEqual(h.handle(msg(2, "finish", {"moves": [], "score": 5}))["err"], "bad_args")
        # a local game calling start gets budget (SPC-11)
        self.assertEqual(Host("local").handle(msg(1, "start"))["err"], "budget")
        # a house opens an experience only by open_experience
        house = Host("local", kind="house", index=["a.b"])
        self.assertTrue(house.handle(msg(1, "open_experience", {"id": "a.b"}))["ok"])
        for i, op in enumerate(o for o in sdk_check.OPS if o not in ("ready", "open_experience")):
            self.assertEqual(house.handle(msg(10 + i, op))["err"], "unsupported", op)

    def test_reply_shape(self):
        h = Host("local", services=["share"])
        self.assertEqual(h.handle(msg(3, "share")), {"fidune": "1", "re": 3, "ok": True})
        self.assertEqual(h.handle(msg(4, "best")), {"fidune": "1", "re": 4, "ok": False, "err": "budget"})

    def test_nan_and_infinity_are_not_json(self):
        h = Host("local", services=["progress"])
        self.assertEqual(h.handle(msg(1, "save", {"data": float("nan")}))["err"], "bad_args")
        self.assertEqual(h.handle(msg(2, "save", {"data": [float("inf")]}))["err"], "bad_args")

    def test_errors_are_the_spec_list(self):
        text = (ROOT / "spec" / "space-sdk.md").read_text()
        for code in sdk_check.ERRORS:
            self.assertIn(f"`{code}`", text)
        for op in sdk_check.OPS:
            self.assertIn(f"| `{op}` |", text)


class Vectors(unittest.TestCase):
    def test_replay(self):
        doc = json.loads(VEC.read_text())
        self.assertEqual(doc["format"], "fidune.space-sdk-vectors.v1")
        self.assertGreaterEqual(len(doc["cases"]), 50)
        seen = set()
        for case in doc["cases"]:
            h = Host(**case["host"])
            got = []
            for m in case["msgs"]:
                if m in ("pause", "resume", "load"):
                    getattr(h, m)()
                    continue
                if isinstance(m, str) and m.startswith("wait:"):
                    h.wait(int(m[5:]))
                    continue
                r = h.handle(m)
                got.append("ignored" if r is None else "ok" if r["ok"] else {"err": r["err"]})
            self.assertEqual(got, case["expect"], case["name"])
            seen |= {e["err"] for e in got if isinstance(e, dict)}
        # every error the host itself decides has a vector (stopped, offline, consent_needed come from the plane/app)
        self.assertEqual(seen, {"bad_args", "budget", "paused", "not_joined", "unsupported", "rate_limited",
                                "cancelled"})
        names = {c["name"] for c in doc["cases"]}
        for must in ("finish-carries-score", "args-over-16-kib", "unknown-op", "version-2", "id-reused"):
            self.assertIn(must, names)


class RunningOperations(unittest.TestCase):
    """AG-4: a second call of an operation whose reply has not been sent is `budget` (spec/space-sdk.md step 15)."""

    def test_replay_v2(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "space-sdk-v2.json").read_text())
        self.assertEqual(doc["format"], "fidune.space-sdk-vectors.v2")
        self.assertEqual(doc["version"], "1")
        v1 = json.loads(VEC.read_text())["cases"]
        self.assertEqual(doc["cases"][:len(v1)], v1)
        held = 0
        for case in doc["cases"]:
            h = Host(**case["host"])
            got = []
            for m in case["msgs"]:
                if m in ("pause", "resume", "load"):
                    getattr(h, m)()
                elif isinstance(m, str) and m.startswith("wait:"):
                    h.wait(int(m[5:]))
                elif isinstance(m, str) and m.startswith("done:"):
                    h.done(m[5:])
                else:
                    hold = isinstance(m, dict) and set(m) == {"hold"}
                    held += hold
                    r = h.handle(m["hold"], hold=True) if hold else h.handle(m)
                    got.append("ignored" if r is None else "ok" if r["ok"] else {"err": r["err"]})
            self.assertEqual(got, case["expect"], case["name"])
        self.assertGreater(held, 10)

    def test_burst_of_saves_before_the_first_reply(self):
        # the per-operation limit counts a success, so without the running rule a burst before the first reply would
        # pass it; with it the second call is refused at once and the first may run again only after its reply
        h = Host("ranked", services=["attempts", "rankings"])
        self.assertTrue(h.handle(msg(1, "board"), hold=True)["ok"])
        self.assertEqual([h.handle(msg(i, "board"))["err"] for i in range(2, 6)], ["budget"] * 4)
        self.assertTrue(h.handle(msg(6, "best"))["ok"])
        h.done("board")
        self.assertTrue(h.handle(msg(7, "board"))["ok"])

    def test_the_spec_names_the_step(self):
        text = (ROOT / "spec" / "space-sdk.md").read_text()
        self.assertIn("still running", text)
        self.assertIn("space-sdk-v2.json", text)


class Client(unittest.TestCase):
    def test_small_and_clean(self):
        code = "\n".join(line for line in SDK.read_text().splitlines() if not line.strip().startswith("//"))
        self.assertLessEqual(len(code.encode()), 4096)
        # the client itself passes every content rule, also inside a house (no Fidune.<op> text, no op literal)
        t = SDK.read_bytes().decode("latin-1")
        self.assertEqual(hosted.js_problems(t, "fidune-space.js", house=True), [])
        self.assertNotIn("Fidune.", SDK.read_text())
        # every op of the spec is a method
        for op in sdk_check.OPS:
            method = re.sub(r"_([a-z])", lambda m: m.group(1).upper(), op)
            self.assertIn(f'{method}: "{op}"', SDK.read_text())

    def test_bundles_carry_the_same_client(self):
        copies = list((ROOT / "examples" / "hosted").glob("*/fidune-space.js")) + \
            list((ROOT / "houses").glob("*/fidune-space.js"))
        self.assertEqual(len(copies), 5)
        for c in copies:
            self.assertEqual(c.read_bytes(), SDK.read_bytes(), c)


class Houses(unittest.TestCase):
    def test_templates_pass(self):
        for name in ("room", "shelf"):
            r = houses.check(ROOT / "houses" / name)
            self.assertEqual(r.problems, [], name)
            self.assertEqual(r.manifest["kind"], "house")
            self.assertLessEqual(sum(f["bytes"] for f in r.manifest["files"]), 2 * 1024 * 1024)  # STV-30
            js = (ROOT / "houses" / name / "house.js").read_text()
            self.assertNotRegex(js, r"setTimeout|setInterval|requestAnimationFrame")       # no timers
            self.assertIn("Fidune.openExperience(", js)

    def test_place(self):
        ok = 'export default {"items": [{"slot": 1, "experience": "a.b", "label": "A"}]};\n'
        self.assertEqual(houses.place_problems(ok), [])
        bad = {
            "no-prefix": '{"items": []}\n',
            "not-json": "export default {items: []};\n",
            "slot-twice": ok.replace("]}", ', {"slot": 1, "experience": "c", "label": "C"}]}'),
            "slot-25": ok.replace('"slot": 1', '"slot": 25'),
            "label-41": ok.replace('"A"', '"' + "x" * 41 + '"'),
            "experience-url": ok.replace('"a.b"', '"https://x"'),
            "extra-key": ok.replace('"label": "A"', '"label": "A", "url": "x"'),
            "25-items": "export default " + json.dumps(
                {"items": [{"slot": i % 24 + 1, "experience": "a", "label": "x"} for i in range(25)]}) + ";\n",
        }
        for name, text in bad.items():
            problems = houses.place_problems(text)
            self.assertTrue(problems, name)
            self.assertTrue(all(p.startswith("[SPC-24.place]") for p in problems), name)


if __name__ == "__main__":
    unittest.main()
