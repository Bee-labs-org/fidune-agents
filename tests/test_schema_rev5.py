"""Package schema revision 5 (W6-01, plan 20261219-2126 phase 23): sample, catalogue revision 6 `proposal`, the
STD-43.no_members_only lint, vectors, compatibility. Run: python3 -m unittest tests.test_schema_rev5"""

from __future__ import annotations

import copy
import hashlib
import json
import unittest
from pathlib import Path

from fidune_agents import catalogue, lint, package
from tools import schema_rev3_vectors, schema_rev5_vectors, schema_vectors
from fidune_agents.bundle import load_bundle, make_bundle

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors"
VECTORS = VEC / "schema-rev5-v1.json"
FROZEN = {"schema-rev2-v1.json": "ae27d6a00d357f9e41fd27a96e7e73161c9b91483894fa230b08a2fcc36d9ef3",
          "schema-rev3-v1.json": "374a39e857ec3d13f1d1c4c9d2c219cbfe7458df11e2461c771f71fd8c472acd",
          "schema-rev4-v1.json": "9f175ee42696c9bec431e7090ad5ccc5635d518f69f4566ce3c45f8017d52695",
          "cite-v1.json": "50876f606bc88ee39c4063277a7752d48114e4f36a7d7d5afd827c281ce33b60",
          "materials-v1.json": "27a4d7267530d8a2fa972d014735949fdbc410eca038db1ac83160704c1f154d",
          "hosted-v1.json": "bbdd22f30f52fc85344c8860b304927d326039159ffc0b053acbcd5b57ea9499",
          "space-sdk-v1.json": "192d88aa71c1334ec6c3ccde0bac92752a4d798db1de11a9d57c9ec4829ec88f",
          "push-v1.json": "d7b1fc95600c66e4b9ae48f3aa239cc84dab62cb4c89d4cd2f563e3ba81d9069",
          "push-v2.json": "fa3c6ba8203b314c31e5576b5de22e2c9baab229ad40786c9b89e8a59b0391c8",
          "edit-ops-v1.json": "fb1005248ace34cd6dfcf61e4a0cab5331d4124fcb284e2fcbb7a3c2aa8b1aa0"}


def rules_of(manifest: dict, files: dict | None = None) -> list[str]:
    return schema_vectors.got_rules(schema_rev3_vectors.bundle_doc(manifest, files or {}))


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-rev5-vectors.v1")
        self.assertEqual(doc["supersedes"], {"schema-rev3-v1.json": ["min-catalogue-6"]})
        self.assertGreaterEqual(len(doc["cases"]), 30)
        for case in doc["cases"]:
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual(json.loads(VECTORS.read_text(encoding="utf-8"))["cases"], schema_rev5_vectors.cases())

    def test_each_new_rule_has_valid_and_invalid_vectors(self):
        cases = schema_rev5_vectors.cases()
        got = {r for c in cases for r in c["expect"]["rules"]}
        for r in ("SDS-15.sample", "SUI-06.min", "SPK-02.schema"):
            self.assertIn(r, got)
        self.assertGreaterEqual(sum(1 for c in cases if not c["expect"]["rules"]), 12)
        self.assertNotIn("STD-43.no_members_only", got)  # a lint, never a package rule

    def test_valid_vectors_round_trip_through_a_bundle(self):
        for c in schema_rev5_vectors.cases():
            if not c["expect"]["rules"]:
                data = schema_vectors.bundle_bytes(c["bundle"])
                self.assertEqual(make_bundle(load_bundle(data)), data, c["name"])


class Sample(unittest.TestCase):
    def test_messages_name_the_rule_and_the_place(self):
        with self.assertRaises(package.PackageError) as e:
            load_bundle(schema_vectors.bundle_bytes(schema_rev3_vectors.bundle_doc(
                schema_vectors.m(sample={"days": 2, "levels": 1}), {})))
        got = [x for x in e.exception.errors if x.startswith("[SDS-15.sample]")]
        self.assertEqual(got, ["[SDS-15.sample] sample.days: a sample of days needs a program",
                               "[SDS-15.sample] sample.levels: a sample of levels needs content.course"])

    def test_every_bound(self):
        for key, hi in (("questions", 5), ("days", 7), ("levels", 3)):
            base = schema_rev3_vectors.prog(content={"course": schema_rev5_vectors.COURSE3})
            files = schema_rev3_vectors.PROGRAM_FILES
            for v in range(0, hi + 2):
                man = copy.deepcopy(base)
                man["sample"] = {key: v}
                want = [] if 1 <= v <= hi else ["SPK-02.schema"]
                self.assertEqual(rules_of(man, files), want, (key, v))

    def test_schema_names_are_frozen(self):
        schema = json.loads(package.SPEC.read_text(encoding="utf-8"))
        s = schema["properties"]["sample"]
        self.assertIs(s["additionalProperties"], False)
        self.assertEqual({k: (v["minimum"], v["maximum"]) for k, v in s["properties"].items()},
                         {"questions": (1, 5), "days": (1, 7), "levels": (1, 3)})
        self.assertEqual(schema["properties"]["min_catalogue"]["maximum"], 6)
        prop = schema["properties"]["ui"]["properties"]["components"]["properties"]["proposal"]
        self.assertEqual(prop["properties"], {"version": {"type": "integer", "minimum": 1, "maximum": 1}})
        self.assertIs(prop["additionalProperties"], False)


class CatalogueRevision6(unittest.TestCase):
    def test_proposal_is_revision_6_for_agents(self):
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        self.assertEqual(cat["revision"], 6)
        entry = [c for c in cat["components"] if c["name"] == "proposal"]
        self.assertEqual(len(entry), 1)
        self.assertEqual((entry[0]["version"], entry[0]["since"], entry[0]["used_by"]), (1, 6, ["agents"]))
        rev6 = cat["revisions"][-1]
        rev5 = cat["revisions"][-2]
        self.assertEqual(rev6["components"], rev5["components"] + [{"name": "proposal", "version": 1}])
        self.assertEqual(catalogue.check(), [])
        self.assertEqual(package.component_since("proposal", 1), 6)

    def test_component_schema_frozen_fields(self):
        s = catalogue.load_schema("proposal", 1)
        self.assertEqual(sorted(s["properties"]),
                         ["based_on", "expires_at", "id", "items", "made_by", "out_of_date", "title"])
        self.assertEqual(sorted(s["required"]), ["based_on", "expires_at", "id", "items", "made_by", "title"])
        item = s["properties"]["items"]
        self.assertEqual((item["minItems"], item["maxItems"]), (1, 20))
        self.assertEqual(item["items"]["properties"]["kind"]["enum"], ["session", "task", "meal", "reminder"])
        self.assertEqual(item["items"]["properties"]["duration_min"]["maximum"], 600)
        self.assertEqual(sorted(s["properties"]["based_on"]["properties"]),
                         ["material", "material_sha256", "package_version"])
        self.assertEqual(sorted(s["properties"]["made_by"]["properties"]), ["agent", "creator"])


class MembersOnlyLint(unittest.TestCase):
    BASE = schema_vectors.m(category="nutrition", safety={"profile": "nutrition"})

    def lint_content(self, content) -> list[str]:
        man = copy.deepcopy(self.BASE)
        man["content"] = content
        return [e for e in lint.lint_manifest(man)["errors"] if e.startswith("[STD-43.no_members_only]")]

    def test_marked_items_are_refused(self):
        for item in ({"id": "dal", "members_only": True}, {"id": "dal", "members_only": "yes"},
                     {"id": "dal", "members_only": None}, {"id": "dal", "access": "members"},
                     {"id": "dal", "visibility": "Members-Only"}, {"id": "dal", "access": " members_only "}):
            self.assertEqual(self.lint_content({"recipes": [item]}),
                             ["[STD-43.no_members_only] content.recipes[0]: members-only items live in the Space "
                              "table behind an entitlement, never in a package"], item)

    def test_nested_and_several(self):
        got = self.lint_content({"exercises": {"squat": {"cues": [{"members_only": True}]}},
                                 "recipes": [{"id": "a"}, {"id": "b", "access": "members"}]})
        self.assertEqual([g.split("] ", 1)[1].split(":")[0] for g in got],
                         ["content.exercises.squat.cues[0]", "content.recipes[1]"])

    def test_unmarked_items_pass(self):
        for item in ({"id": "dal"}, {"id": "dal", "members_only": False}, {"id": "dal", "access": "public"},
                     {"id": "dal", "visibility": "everyone"}, {"id": "dal", "title": "members_only"}):
            self.assertEqual(self.lint_content({"recipes": [item]}), [], item)

    def test_only_agent_packages_and_only_content(self):
        exp = {"format": "fidune.experience.v1", "content": {"items": [{"members_only": True}]}}
        self.assertEqual(lint.lint_manifest(exp)["errors"], [])
        man = copy.deepcopy(self.BASE)
        man["memory"]["fields"][0]["description"] = "members_only"
        self.assertEqual(lint.lint_manifest(man)["errors"], [])

    def test_it_is_not_a_package_rule(self):
        # The schema keeps recipes open, so the package loads; only the lint (validate --strict, submit) refuses.
        man = schema_rev3_vectors.meals()
        recipes = json.dumps({"format": "fidune.recipes.v1",
                              "recipes": [{"id": "dal", "title": "Dal", "members_only": True}]}, sort_keys=True)
        self.assertEqual(rules_of(man, {"content/recipes.json": recipes}), [])


class Compatibility(unittest.TestCase):
    def test_earlier_vector_files_are_frozen(self):
        for name, sha in FROZEN.items():
            self.assertEqual(hashlib.sha256((VEC / name).read_bytes()).hexdigest(), sha, name)

    def test_earlier_cases_keep_their_rules_except_the_superseded(self):
        skip = {k: set(v) for k, v in json.loads(VECTORS.read_text(encoding="utf-8"))["supersedes"].items()}
        skip.setdefault("schema-rev2-v1.json", set()).update(
            json.loads((VEC / "schema-rev3-v1.json").read_text(encoding="utf-8"))["supersedes"]["schema-rev2-v1.json"])
        skipped = []
        for name in ("schema-rev2-v1.json", "schema-rev3-v1.json", "schema-rev4-v1.json"):
            for case in json.loads((VEC / name).read_text(encoding="utf-8"))["cases"]:
                got = schema_vectors.got_rules(case["bundle"])
                if case["name"] in skip.get(name, ()):
                    skipped.append(case["name"])
                    self.assertNotEqual(got, case["expect"]["rules"], case["name"])  # changed on purpose
                else:
                    self.assertEqual(got, case["expect"]["rules"], (name, case["name"]))
        self.assertEqual(sorted(skipped), ["min-catalogue-5", "min-catalogue-6"])

    def test_every_reference_agent_and_example_still_loads(self):
        paths = sorted(p for p in (ROOT / "agents").iterdir() if (p / "agent.json").is_file())
        paths += [ROOT / "examples" / "one-file-agent.json", ROOT / "examples" / "study-buddy.md",
                  ROOT / "examples" / "intake-coach", ROOT / "templates" / "ask-my-expertise" / "examples" / "materials"]
        for p in paths:
            package.load(p)


if __name__ == "__main__":
    unittest.main()
