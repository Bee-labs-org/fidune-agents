"""Package schema revision 3 and catalogue revision 5 (W4-04, plan 20261219-2126 phase 17): new fields, rules, review
gates and vectors. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fidune_agents import catalogue, cli, package, parity, schema_rev3_vectors, schema_vectors, surface, surface_vectors
from fidune_agents.bundle import load_bundle, make_bundle
from fidune_agents.cli import main

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "schema-rev3-v1.json"
REV2_VECTORS = ROOT / "spec" / "vectors" / "schema-rev2-v1.json"
FORBIDDEN_FIELDS = re.compile(r"url|href|link|html|markup|price|cost|credit|start_time|bytes|base64", re.I)


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-rev3-vectors.v1")
        self.assertGreaterEqual(len(doc["cases"]), 40)
        for case in doc["cases"]:
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_each_new_rule_has_a_valid_and_an_invalid_vector(self):
        cases = schema_rev3_vectors.cases()
        rules = {r for c in cases for r in c["expect"]["rules"]}
        for r in ("SNX-16.tool", "SNX-13.files", "STL-10.course", "STL-08.link", "SRT-19.caps", "SRT-19.job",
                  "SUI-06.min", "SPK-02.schema"):
            self.assertIn(r, rules)
        self.assertGreaterEqual(sum(1 for c in cases if not c["expect"]["rules"]), 15)

    def test_valid_vectors_round_trip_through_a_bundle(self):
        for c in schema_rev3_vectors.cases():
            if not c["expect"]["rules"]:
                pkg = load_bundle(schema_vectors.bundle_bytes(c["bundle"]))
                self.assertEqual(make_bundle(pkg), schema_vectors.bundle_bytes(c["bundle"]), c["name"])

    def test_success_criteria_of_the_phase(self):
        by = {c["name"]: c["expect"]["rules"] for c in schema_rev3_vectors.cases()}
        self.assertEqual(by["doc-viewer-no-files-tool"], ["SNX-13.files"])
        self.assertEqual(by["job-creator-case"], ["SRT-19.caps"])


class Compatibility(unittest.TestCase):
    def test_revision_2_vectors_still_give_the_same_rules(self):
        """Revision 3 is a superset: every revision 2 case keeps its rules. The one case that named revision 5 as
        too new now names revision 6 (min-catalogue-6)."""
        doc = json.loads(REV2_VECTORS.read_text(encoding="utf-8"))
        names = {c["name"] for c in doc["cases"]}
        self.assertIn("min-catalogue-6", names)
        self.assertNotIn("min-catalogue-5", names)
        for case in doc["cases"]:
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_reference_bundles_are_unchanged(self):
        self.assertEqual(parity.check(), [])
        expected = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))
        for name, entry in expected["bundles"].items():
            self.assertEqual(entry.get("rules", []), [], name)

    def test_rev5_names_are_in_the_schema(self):
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        comps = schema["properties"]["ui"]["properties"]["components"]["properties"]
        for name, version in catalogue.REV5:
            v = comps[name]["properties"]["version"]
            self.assertTrue(v["minimum"] <= version <= v["maximum"], name)
        self.assertEqual(schema["properties"]["min_catalogue"]["maximum"], 5)
        self.assertEqual(len(catalogue.REV5), 5)


class Catalogue(unittest.TestCase):
    def test_revision_5_lists_the_new_entries(self):
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        self.assertEqual(cat["revision"], 5)
        new = [(c["name"], c["version"]) for c in cat["components"] if c["since"] == 5]
        self.assertEqual(new, catalogue.REV5)
        rev5 = next(r for r in cat["revisions"] if r["revision"] == 5)
        listed = {(c["name"], c["version"]) for c in rev5["components"]}
        self.assertTrue(set(catalogue.REV5) <= listed)
        self.assertIn(("challenge", 1), listed)  # version 1 stays

    def test_every_new_schema_is_closed_and_carries_no_time_price_or_link(self):
        for name, version in catalogue.REV5:
            schema = catalogue.load_schema(name, version)
            self.assertIn("Fallback", schema["description"], name)
            self.assertIn(" Source:", schema["description"], name)

            def walk(node, path="$"):
                if isinstance(node, dict):
                    if node.get("type") == "object":
                        self.assertIs(node.get("additionalProperties"), False, f"{name} {path}")
                    for k, v in (node.get("properties") or {}).items():
                        self.assertIsNone(FORBIDDEN_FIELDS.search(k), f"{name} {path}.{k}")
                    for k, v in node.items():
                        walk(v, f"{path}.{k}")
                elif isinstance(node, list):
                    for v in node:
                        walk(v, path)
            walk(schema)

    def test_examples_validate(self):
        doc = json.loads((ROOT / "spec" / "catalogue-examples.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["revision"], 5)
        for x in doc["items"]:
            if (x["c"], x["v"]) in catalogue.REV5:
                self.assertEqual(catalogue.validate_item(x), [], x["c"])

    def test_semantic_rules(self):
        lesson = {"c": "lesson", "v": 1, "id": "l", "fallback": "x",
                  "data": {"title": "A", "body_md": "b", "source": {"file": "a" * 64, "page": 1, "minute": 1}}}
        self.assertEqual(catalogue.validate_item(lesson), ["$.data.source: a page or a minute, not both"])
        ch = {"c": "challenge", "v": 2, "id": "c", "fallback": "x",
              "data": {"title": "A", "start": "2026-02-30", "end": "2026-03-01", "goal": "g", "joined": True,
                       "experience": "a.b"}}
        self.assertEqual(catalogue.validate_item(ch), ["$.data.start: a real calendar date"])


class Surface(unittest.TestCase):
    def test_rev5_surface_cases_are_in_the_file(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "surface-v1.json").read_text(encoding="utf-8"))
        names = {c["name"] for c in doc["cases"]}
        rev5 = [c[0] for c in surface_vectors.REV5_CASES]
        self.assertGreaterEqual(len(rev5), 20)
        self.assertTrue(set(rev5) <= names)
        rules = {r for c in doc["cases"] if c["name"] in rev5 for r in c["expect"]["rules"]}
        self.assertTrue({"STL-08.link", "SNX-13.files", "SNX-05.media", "STL-10.course"} <= rules)

    def test_declared_of_reads_the_package(self):
        man = schema_rev3_vectors.CASES[[c[0] for c in schema_rev3_vectors.CASES].index("rev3-everything-valid")][1]
        d = surface.declared_of(man)
        self.assertEqual(d["experiences"], ["beelabs.daily-walk", "beelabs.stretch"])
        self.assertEqual(d["lessons"], {"breathing": "Breathing", "posture": "Posture"})
        self.assertEqual(d["components"]["challenge"], 2)
        self.assertEqual(surface.declared_of(schema_vectors.m())["experiences"], [])

    def test_declared_package_card_passes_end_to_end(self):
        man = schema_rev3_vectors.CASES[[c[0] for c in schema_rev3_vectors.CASES].index("rev3-everything-valid")][1]
        doc_id = man["content"]["media"][0]["id"]
        s = {"surface": 1, "root": {"layout": "stack", "children": [
            {"c": "doc_viewer", "v": 1, "id": "d", "data": {"file": doc_id, "title": "Workbook"}, "fallback": "Workbook"},
            {"c": "challenge", "v": 2, "id": "c", "fallback": "Walk",
             "data": {"title": "Walk", "start": "2026-12-21", "end": "2026-12-27", "goal": "Walk", "joined": False,
                      "experience": "beelabs.stretch"}}]}}
        got = surface.check(s, 5, surface.declared_of(man))
        self.assertTrue(got["ok"], got["refusals"])


class Submit(unittest.TestCase):
    def copy_with(self, **changes) -> Path:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        dst = Path(tmp) / "pkg"
        shutil.copytree(ROOT / "agents" / "interview-coach", dst)
        m = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
        m.update(changes)
        (dst / "agent.json").write_text(json.dumps(m), encoding="utf-8")
        package.load(dst)
        return dst

    def gates(self, gates) -> None:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        path = Path(tmp) / "review-gates.json"
        path.write_text(gates if isinstance(gates, str) else json.dumps(
            {"format": "fidune.review-gates.v1", "gates": gates}), encoding="utf-8")
        patcher = mock.patch.object(cli, "REVIEW_GATES", path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_shipped_gates_are_all_closed(self):
        doc = json.loads(cli.REVIEW_GATES.read_text(encoding="utf-8"))
        self.assertEqual(doc["gates"], {"money": False, "credit_actions": False, "tools": {
            "booking": False, "drops": False, "challenges": False, "events": False, "files": False, "reminders": False}})
        for tool in ("booking", "drops", "challenges", "events", "files", "reminders"):
            self.assertFalse(cli.tool_gate_open(tool))
        self.assertFalse(cli.credit_actions_open())

    def test_a_tool_is_refused_until_its_gate_opens(self):
        dst = self.copy_with(tools={"booking": {"slot_minutes": 30}})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[STL-01.reserved] tool 'booking'", out)
        self.gates({"money": False, "tools": {"booking": True}, "credit_actions": False})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 0, out)

    def test_an_open_gate_opens_only_its_own_tool(self):
        self.gates({"tools": {"booking": True}})
        dst = self.copy_with(tools={"booking": {}, "files": {"max_files": 2}})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[STL-01.reserved] tool 'files'", out)
        self.assertNotIn("tool 'booking'", out)

    def test_gates_fail_closed(self):
        dst = self.copy_with(tools={"booking": {}})
        for bad in ("not json", json.dumps({"gates": []}), json.dumps({"gates": {"tools": ["booking"]}}),
                    json.dumps({"gates": {"tools": {"booking": "true"}}}), json.dumps({"gates": {"tools": {"booking": 1}}})):
            with self.subTest(bad=bad):
                self.gates(bad)
                self.assertFalse(cli.tool_gate_open("booking"))
                self.assertFalse(cli.credit_actions_open())
                code, out = run_cli("submit", str(dst))
                self.assertEqual(code, 1, out)

    def test_spend_waits_for_credit_actions(self):
        dst = self.copy_with(actions=[{"name": "unlock_more", "kind": "spend", "callers": ["choice_chips"],
                                       "approval": "always", "price_ref": "drill.unlock"}])
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[SUI-04.spend]", out)
        self.gates({"credit_actions": True})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 0, out)

    def test_challenges_name_an_experience_at_submit(self):
        self.gates({"tools": {"challenges": True}})
        dst = self.copy_with(tools={"challenges": {"max_days": 30}})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[STL-08.link]", out)
        dst = self.copy_with(tools={"challenges": {"max_days": 30, "experiences": ["beelabs.daily-walk"]}})
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 0, out)

    def test_money_gate_reads_the_new_file_shape(self):
        self.assertFalse(cli.review_gate_open("money"))
        self.assertTrue(cli.review_gate_open("fitness"))


if __name__ == "__main__":
    unittest.main()
