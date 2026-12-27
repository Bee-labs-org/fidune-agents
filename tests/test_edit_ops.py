"""Typed edit ops for the builder assistant (plan 20261219-2126 phase 21; D-50..D-52; SPK-11, SPK-13, CAS-02/03/05/09).
Run: python3 -m unittest tests.test_edit_ops"""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import edit_ops as E, templates as T
from tools import edit_ops_vectors as V, vectors

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors" / "edit-ops-v1.json"


def made(job: str, example: str) -> tuple[dict, dict]:
    t = T.load(job)
    return t, T.apply(t, T.load_example(job, f"examples/{example}.answers.json"))


def sha(pkg: dict) -> str:
    return hashlib.sha256(T.canonical(pkg)).hexdigest()


class Vectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(VEC.read_text(encoding="utf-8"))

    def test_file_is_what_the_code_writes_and_is_summed(self):
        data = vectors._dump(V.doc(), ascii_only=True)
        self.assertEqual(VEC.read_bytes(), data, "run the vectors writer")
        line = f"{hashlib.sha256(data).hexdigest()}  edit-ops-v1.json"
        self.assertIn(line, (ROOT / "spec" / "vectors" / "SHA256SUMS").read_text().splitlines())

    def test_at_least_80_cases_covering_every_op_and_rule(self):
        cases = self.doc["cases"]
        self.assertGreaterEqual(len(cases), 80)
        self.assertEqual(self.doc["format"], "fidune.edit-ops-vectors.v1")
        ok_ops = {op["op"] for c in cases if c["kind"] == "apply" and c["expect"]["applied"] for op in c["ops"]}
        self.assertEqual(ok_ops, set(E.OPS))
        rules = {p["rule"] for c in cases if c["kind"] == "apply" for p in c["expect"]["problems"]}
        self.assertEqual(rules, {"EDIT-01.pointer", "EDIT-01.allow", "EDIT-01.path", "EDIT-02.op", "EDIT-02.count",
                                 "EDIT-03.value", "EDIT-03.target", "EDIT-03.id", "EDIT-03.source",
                                 "EDIT-04.validate"})
        self.assertGreaterEqual(sum(c["kind"] == "cas09" for c in cases), 8)
        self.assertGreaterEqual(sum(c["kind"] == "describe" for c in cases), 30)
        self.assertEqual({c["start"] for c in cases if c["kind"] == "cas09"}, set(V.EXAMPLES))

    def test_replay_from_the_file(self):
        """The file alone decides: replay every case from its JSON, as the cloud twin does."""
        pk = self.doc["packages"]
        for c in self.doc["cases"]:
            with self.subTest(c["name"]):
                start = pk[c["start"]]
                t = T.load(start["job"]) if start["job"] else None
                pkg = start["package"]
                if c["kind"] == "apply":
                    got = E.run(pkg, c["ops"], t)
                    self.assertEqual(got["applied"], c["expect"]["applied"])
                    self.assertEqual([{"op": r["op"], "rule": r["rule"], "causes": r["causes"]}
                                      for r in got["refusals"]], c["expect"]["problems"])
                    if "words" in c["expect"]:
                        self.assertEqual(E.plan_words(pkg, c["ops"], t), c["expect"]["words"])
                    if got["applied"]:
                        self.assertEqual(sha(got["package"]), c["expect"]["packageSha256"])
                        self.assertEqual(E.diff(pkg, got["package"]), c["expect"]["diff"])
                    else:
                        self.assertEqual(sha(got["package"]), sha(pkg), "rollback gives the original")
                elif c["kind"] == "cas09":
                    job, ex = V.EXAMPLES[c["start"]]
                    answers = {**T.load_example(job, f"examples/{ex}.answers.json"), **c["answers"]}
                    self.assertEqual(sha(T.apply(t, answers)), c["expect"]["packageSha256"])
                    got = E.run(pkg, c["ops"], t)
                    self.assertEqual(got["refusals"], [])
                    self.assertEqual(sha(got["package"]), c["expect"]["packageSha256"])
                else:
                    p = copy.deepcopy(pkg)
                    for ptr, v in c.get("patch", {}).items():
                        T.ptr_set(p["manifest"], T.parse_pointer(ptr), v) if v is not None else \
                            T.ptr_remove(p["manifest"], T.parse_pointer(ptr))
                    self.assertEqual(E.describe(c["op"], t, p), c["expect"]["words"])

    def test_every_never_pointer_has_a_refusal_vector(self):
        refused = [c["ops"] for c in self.doc["cases"] if c["kind"] == "apply"
                   and any(p["rule"] == "EDIT-01.pointer" for p in c["expect"]["problems"])]
        pointers = {op.get("pointer") for ops in refused for op in ops if isinstance(op, dict)}
        for n in E.NEVER:
            if n in ("/creator_contact", "/profile"):
                continue
            self.assertTrue(any(isinstance(p, str) and (p == n or p.startswith(n + "/")) for p in pointers), n)


class ApplyOps(unittest.TestCase):
    def setUp(self):
        self.t, self.pkg = made("program-coach", "strength")

    def test_a_plan_touching_creator_or_a_price_is_refused_whole(self):
        for bad in ({"op": "set_field", "pointer": "/creator/name", "value": "X"},
                    {"op": "set_field", "pointer": "/tools", "value": {"booking": {"PriceCents": 1}}},
                    {"op": "add_item", "pointer": "content/exercises.json#/exercises",
                     "value": {"id": "x", "name": "X", "price": 1}}):
            ops = [{"op": "set_field", "pointer": "/name", "value": "Fine name"}, bad]
            got = E.apply_ops(self.pkg, ops, self.t)
            self.assertEqual(got["applied"], 0)
            self.assertEqual(got["package"], self.pkg)
            self.assertTrue(got["problems"][0].startswith("[EDIT-01.pointer] op 2:"), got["problems"])

    def test_input_is_not_mutated_and_rollback_is_whole(self):
        before = copy.deepcopy(self.pkg)
        ops = [{"op": "set_field", "pointer": "/name", "value": "Changed"},
               {"op": "set_field", "pointer": "/ui/accent", "value": "nope"}]
        got = E.apply_ops(self.pkg, ops, self.t)
        self.assertEqual(self.pkg, before)
        self.assertEqual(got["package"], before)
        self.assertEqual(got["applied"], 0)
        self.assertRegex(got["problems"][0], r"^\[EDIT-03\.value\] op 2: .*\(TPL-02\.choice\)$")

    def test_untouched_files_keep_their_bytes(self):
        t, pkg = made("planner", "weeknight-dinners")
        pretty = json.dumps(json.loads(pkg["files"]["content/recipes.json"]), indent=2)
        pkg = {"manifest": pkg["manifest"], "files": {**pkg["files"], "content/recipes.json": pretty}}
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "/name", "value": "Dinners"}], t)
        self.assertEqual(got["applied"], 1)
        self.assertEqual(got["package"]["files"]["content/recipes.json"], pretty)
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "content/recipes.json#/recipes/0/minutes",
                                 "value": 40}], t)
        self.assertEqual(got["package"]["files"]["content/recipes.json"],
                         T.dump_json(json.loads(got["package"]["files"]["content/recipes.json"])))

    def test_validation_is_relative_so_a_broken_draft_can_be_fixed(self):
        pkg = copy.deepcopy(self.pkg)
        pkg["manifest"]["summary"] = "Mail me at coach@example.com"
        self.assertTrue(E.validation_errors(pkg))
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "/name", "value": "Still broken summary"}], self.t)
        self.assertEqual(got["applied"], 1, got["problems"])
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "/summary", "value": "Three short sessions."}], self.t)
        self.assertEqual(E.validation_errors(got["package"]), [])

    def test_values_are_normalised_like_the_screens(self):
        got = E.apply_ops(self.pkg, [{"op": "set_field", "pointer": "programs/program.json#/sessions_per_week",
                                      "value": " \uff14 "}], self.t)
        self.assertEqual(json.loads(got["package"]["files"]["programs/program.json"])["sessions_per_week"], 4)
        got = E.apply_ops(self.pkg, [{"op": "set_field", "pointer": "/name", "value": "Vie\u0323\u0302t"}], self.t)
        self.assertEqual(got["package"]["manifest"]["name"], "Vi\u1ec7t")

    def test_add_knowledge_never_makes_a_lesson_redistributable(self):
        t, pkg = made("tutor", "music-theory")
        got = E.apply_ops(pkg, [{"op": "add_knowledge", "id": "chords", "title": "Triads", "text": "Two thirds."}], t)
        entry = got["package"]["manifest"]["knowledge"][-1]
        self.assertEqual(entry, {"id": "chords", "title": "Triads", "file": "knowledge/chords.md",
                                 "redistributable": False})
        self.assertEqual(got["package"]["files"]["knowledge/chords.md"], "Two thirds.")
        got = E.apply_ops(got["package"], [{"op": "remove_knowledge", "id": "chords"}], t)
        self.assertNotIn("knowledge/chords.md", got["package"]["files"])

    @unittest.skipUnless("materials" in json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json")
                                                   .read_text(encoding="utf-8"))["properties"],
                         "schema rev 4 (phase 19) is not merged into this lane yet")
    def test_a_cited_lesson_validates_under_rev_4(self):
        t, pkg = made("tutor", "music-theory")
        pkg["manifest"]["materials"] = [{"id": "book", "title": "Theory Book", "kind": "pdf", "sha256": "a" * 64,
                                         "rights": {"owner": "Example Creator", "licence": "own"}}]
        for k in pkg["manifest"]["knowledge"]:
            k["source"] = {"material": "book", "page": 1}
        got = E.apply_ops(pkg, [{"op": "add_knowledge", "id": "chords", "title": "Triads", "text": "Two thirds.",
                                 "source": {"material": "book", "page": 12, "to": 13}}], t)
        self.assertEqual(got["problems"], [])
        self.assertEqual(E.plan_words(pkg, [{"op": "add_knowledge", "id": "chords", "title": "Triads", "text": "x",
                                             "source": {"material": "book", "page": 12}}], t),
                         ["Add lesson 'Triads', from Theory Book p. 12"])

    def test_no_template_uses_the_common_fields(self):
        pkg = T.package_from_dir(ROOT / "skills" / "fidune-studio" / "starters" / "lite-agent")
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "/persona/display_name", "value": "Reader"}])
        self.assertEqual(got["applied"], 1, got["problems"])
        got = E.apply_ops(pkg, [{"op": "set_field", "pointer": "programs/program.json#/title", "value": "x"}])
        self.assertTrue(got["problems"][0].startswith("[EDIT-01.allow]"))


class PlainWords(unittest.TestCase):
    def test_words_follow_the_ops_before_them(self):
        t, pkg = made("program-coach", "strength")
        ops = [{"op": "set_field", "pointer": "/name", "value": "A"},
               {"op": "set_field", "pointer": "/name", "value": "B"}]
        self.assertEqual(E.plan_words(pkg, ops, t), ["Change 'Name' from 'Home Strength Basics' to 'A'",
                                                     "Change 'Name' from 'A' to 'B'"])

    def test_words_are_short_and_cannot_be_reordered(self):
        t, pkg = made("ask-my-expertise", "balcony-garden")
        nasty = ["\u202e" * 300, "'" * 500, "\n" * 50 + "x", "\U0001F469\u200D\U0001F33E" * 60, "\u2066a\u2069",
                 "a\u0000b", "\ud800", "x" * 10000]
        for v in nasty:
            for op in ({"op": "set_field", "pointer": "/name", "value": v},
                       {"op": "add_knowledge", "id": "x", "title": v, "text": v,
                        "source": {"material": v, "section": v}},
                       {"op": "set_starters", "starters": [v] * 6},
                       {"op": "set_field", "pointer": v, "value": v}):
                w = E.describe(op, t, pkg)
                self.assertLessEqual(len(w), E.MAX_WORDS)
                self.assertFalse(any(ord(c) in (0x202E, 0x2066, 0x2069, 0, 0xD800) or c == "\n" for c in w), w)

    def test_diff_lists_added_and_removed(self):
        t, pkg = made("tutor", "music-theory")
        got = E.apply_ops(pkg, [{"op": "remove_knowledge", "id": "notes"}], t)
        d = E.diff(pkg, got["package"])
        self.assertIn({"pointer": "knowledge/notes.md#", "old": pkg["files"]["knowledge/notes.md"]}, d)
        self.assertEqual(d[0]["pointer"], "/knowledge")


class CommandLine(unittest.TestCase):
    def test_words_and_apply_write_a_new_draft_only(self):
        t, pkg = made("ask-my-expertise", "balcony-garden")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            E._write_package(pkg, tmp / "draft")
            plan = tmp / "plan.json"
            plan.write_text(json.dumps({"format": "fidune.edit-plan.v1", "job": "ask-my-expertise", "ops": [
                {"op": "set_field", "pointer": "/name", "value": "Balcony Answers"}]}), encoding="utf-8")
            cmd = [sys.executable, "-m", "fidune_agents.edit_ops"]
            out = subprocess.run(cmd + ["words", str(tmp / "draft"), str(plan)], capture_output=True, text=True,
                                 cwd=ROOT, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("- Change 'Name' from 'Balcony Garden Answers' to 'Balcony Answers'", out.stdout)
            out = subprocess.run(cmd + ["apply", str(tmp / "draft"), str(plan), "--out", str(tmp / "new")],
                                 capture_output=True, text=True, cwd=ROOT, timeout=60)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("PLAN APPLIED", out.stdout)
            self.assertEqual(T.package_from_dir(tmp / "new")["manifest"]["name"], "Balcony Answers")
            self.assertEqual(T.package_from_dir(tmp / "draft")["manifest"]["name"], "Balcony Garden Answers")
            plan.write_text(json.dumps({"format": "fidune.edit-plan.v1", "ops": [
                {"op": "set_field", "pointer": "/category", "value": "money"}]}), encoding="utf-8")
            out = subprocess.run(cmd + ["apply", str(tmp / "draft"), str(plan), "--out", str(tmp / "x")],
                                 capture_output=True, text=True, cwd=ROOT, timeout=60)
            self.assertEqual(out.returncode, 1)
            self.assertIn("[EDIT-01.pointer]", out.stdout)
            self.assertFalse((tmp / "x").exists())


if __name__ == "__main__":
    unittest.main()
