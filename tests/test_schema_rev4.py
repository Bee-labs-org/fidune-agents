"""Package schema revision 4 (W5-01a, plan 20261219-2126 phase 19): materials, knowledge sources, rules, vectors,
compatibility. Run: python3 -m unittest tests.test_schema_rev4"""

from __future__ import annotations

import copy
import hashlib
import json
import unittest
from pathlib import Path

from fidune_agents import lint, package
from tools import schema_rev4_vectors, schema_vectors
from fidune_agents.bundle import load_bundle, make_bundle

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "schema-rev4-v1.json"
SAMPLE = ROOT / "templates" / "ask-my-expertise" / "examples" / "materials"
FROZEN = {"schema-rev2-v1.json": "ae27d6a00d357f9e41fd27a96e7e73161c9b91483894fa230b08a2fcc36d9ef3",
          "schema-rev3-v1.json": "374a39e857ec3d13f1d1c4c9d2c219cbfe7458df11e2461c771f71fd8c472acd"}


def rules_of(manifest: dict) -> list[str]:
    return schema_vectors.got_rules(schema_rev4_vectors.bundle_doc(manifest, {}))


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-rev4-vectors.v1")
        self.assertEqual(doc["supersedes"], {})
        self.assertGreaterEqual(len(doc["cases"]), 40)
        for case in doc["cases"]:
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual([c["name"] for c in json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]],
                         [c["name"] for c in schema_rev4_vectors.cases()])

    def test_each_new_rule_has_valid_and_invalid_vectors(self):
        cases = schema_rev4_vectors.cases()
        got = {r for c in cases for r in c["expect"]["rules"]}
        for r in ("SPK-12.material", "SCR-15.source", "SPK-05.material_rights", "SPK-02.schema"):
            self.assertIn(r, got)
        self.assertGreaterEqual(sum(1 for c in cases if not c["expect"]["rules"]), 15)
        self.assertNotIn("SPK-12.unused", got)  # a lint notice, never a package rule

    def test_valid_vectors_round_trip_through_a_bundle(self):
        for c in schema_rev4_vectors.cases():
            if not c["expect"]["rules"]:
                data = schema_vectors.bundle_bytes(c["bundle"])
                self.assertEqual(make_bundle(load_bundle(data)), data, c["name"])

    def test_success_criteria_of_the_phase(self):
        by = {c["name"]: c["expect"]["rules"] for c in schema_rev4_vectors.cases()}
        self.assertEqual(by["source-undeclared-material"], ["SPK-12.material"])  # an undeclared material is refused
        self.assertEqual(by["entry-without-source"], ["SCR-15.source"])          # an uncited entry is refused


class Rules(unittest.TestCase):
    BASE = schema_rev4_vectors.pkg(schema_rev4_vectors.PDF, [schema_rev4_vectors.entry(page=2)])

    def test_messages_name_the_rule_and_the_place(self):
        bad = copy.deepcopy(self.BASE)
        bad["knowledge"][0]["source"] = {"material": "workbook", "at": 3}
        with self.assertRaises(package.PackageError) as e:
            load_bundle(schema_vectors.bundle_bytes(schema_rev4_vectors.bundle_doc(bad, {})))
        self.assertTrue(any(x.startswith("[SPK-12.material] knowledge[0] 'workbook-001'.source: a pdf material")
                            for x in e.exception.errors), e.exception.errors)

    def test_every_kind_needs_its_locator_only(self):
        for kind, loc in package.MATERIAL_LOCATOR.items():
            for other in package.LOCATORS:
                value = "Intro" if other == "section" else 3
                man = schema_rev4_vectors.pkg([schema_rev4_vectors.mat(kind=kind)],
                                              [schema_rev4_vectors.entry(**{other: value})])
                self.assertEqual(rules_of(man), [] if other == loc else ["SPK-12.material"], (kind, other))

    def test_unused_material_is_a_lint_notice(self):
        man = schema_rev4_vectors.pkg([schema_rev4_vectors.mat(), schema_rev4_vectors.mat("video", "captions",
                                                                                           schema_rev4_vectors.SHA_B)],
                                      [schema_rev4_vectors.entry(page=1)])
        self.assertEqual(rules_of(man), [])
        self.assertEqual(package.unused_materials(man), ["video"])
        out = lint.lint_manifest(man)
        self.assertEqual(out["errors"], [])
        self.assertEqual([n for n in out["notices"] if n.startswith("[SPK-12.unused]")],
                         ["[SPK-12.unused] materials 'video': no knowledge entry cites it; remove it or add entries"])
        self.assertEqual(lint.lint_manifest(self.BASE)["notices"], [])

    def test_schema_names_are_frozen(self):
        schema = json.loads(package.SPEC.read_text(encoding="utf-8"))
        mat = schema["properties"]["materials"]
        self.assertEqual(mat["maxItems"], 50)
        self.assertEqual(sorted(mat["items"]["properties"]), ["id", "kind", "rights", "sha256", "title"])
        self.assertEqual(mat["items"]["properties"]["kind"]["enum"], ["pdf", "captions", "sheet", "text"])
        src = schema["properties"]["knowledge"]["items"]["properties"]["source"]
        self.assertEqual(sorted(src["properties"]), ["at", "material", "page", "row", "section", "to"])
        self.assertIs(src["additionalProperties"], False)


class Compatibility(unittest.TestCase):
    def test_earlier_vector_files_are_frozen_and_still_pass(self):
        for name, sha in FROZEN.items():
            path = ROOT / "spec" / "vectors" / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), sha, name)
        rev3 = json.loads((ROOT / "spec" / "vectors" / "schema-rev3-v1.json").read_text(encoding="utf-8"))
        rev5 = json.loads((ROOT / "spec" / "vectors" / "schema-rev5-v1.json").read_text(encoding="utf-8"))
        skip3 = set(rev5["supersedes"]["schema-rev3-v1.json"])  # revision 5 (phase 23): min_catalogue 6 is valid
        for case in rev3["cases"]:
            if case["name"] not in skip3:
                self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])
        rev2 = json.loads((ROOT / "spec" / "vectors" / "schema-rev2-v1.json").read_text(encoding="utf-8"))
        skip = set(rev3["supersedes"]["schema-rev2-v1.json"])
        for case in rev2["cases"]:
            if case["name"] not in skip:
                self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_every_reference_agent_and_example_still_loads(self):
        paths = sorted(p for p in (ROOT / "agents").iterdir() if (p / "agent.json").is_file())
        paths += [ROOT / "examples" / "one-file-agent.json", ROOT / "examples" / "study-buddy.md",
                  ROOT / "examples" / "intake-coach", SAMPLE]
        for p in paths:
            package.load(p)  # raises PackageError on any rule

    def test_the_sample_is_a_rev4_package(self):
        pkg = package.load(SAMPLE)
        self.assertEqual([m["kind"] for m in pkg.manifest["materials"]], ["pdf", "captions"])
        self.assertTrue(all("source" in k for k in pkg.manifest["knowledge"]))
        self.assertEqual(lint.lint(pkg), {"errors": [], "notices": []})


if __name__ == "__main__":
    unittest.main()
