"""Package schema revision 2 (W2-04, plan 20261219-2126 phase 08): new fields, rules and vectors.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fidune_agents import package
from tools import parity, schema_vectors
from fidune_agents.bundle import load_bundle, make_bundle
from fidune_agents.catalogue import REV4
from fidune_agents.cli import main

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "schema-rev2-v1.json"


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class Vectors(unittest.TestCase):
    def test_every_vector_from_the_file(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-rev2-vectors.v1")
        # Frozen at tag schema-rev2; schema-rev3-v1.json `supersedes` names the cases revision 3 changed on purpose.
        skip = schema_vectors.superseded()
        self.assertEqual(skip, ("min-catalogue-5",))
        for case in doc["cases"]:
            if case["name"] in skip:
                continue
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_each_new_rule_has_an_invalid_vector(self):
        rules = {r for c in schema_vectors.cases() for r in c["expect"]["rules"]}
        for r in ("SNX-05.rights", "SAG-11.release", "SNX-05.media", "SUI-04.name", "SUI-04.callers", "SUI-04.spend",
                  "SUI-04.fields", "SUI-06.min", "STL-01.tool", "SCA-08.profile", "SCA-08.typed_only", "SNX-02.muscles"):
            self.assertIn(r, rules)

    def test_valid_vectors_round_trip_through_a_bundle(self):
        for c in schema_vectors.cases():
            if not c["expect"]["rules"]:
                pkg = load_bundle(schema_vectors.bundle_bytes(c["bundle"]))
                self.assertEqual(make_bundle(pkg), schema_vectors.bundle_bytes(c["bundle"]), c["name"])


class Compatibility(unittest.TestCase):
    def test_reference_bundles_are_unchanged(self):
        """Revision 2 is additive: every reference agent and example gives the same bundle bytes."""
        self.assertEqual(parity.check(), [])

    def test_rev4_names_are_in_the_schema(self):
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        comps = schema["properties"]["ui"]["properties"]["components"]["properties"]
        for name, version in REV4:
            self.assertIn(name, comps)
            v = comps[name]["properties"]["version"]
            self.assertTrue(v["minimum"] <= version <= v["maximum"], name)  # revision 3 adds challenge version 2
        self.assertEqual(len(REV4), 20)


class Submit(unittest.TestCase):
    def copy_with(self, **changes) -> Path:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        dst = Path(tmp) / "pkg"
        shutil.copytree(ROOT / "agents" / "interview-coach", dst)
        m = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
        m.update(changes)
        (dst / "agent.json").write_text(json.dumps(m), encoding="utf-8")
        return dst

    def test_tools_and_spend_actions_are_refused_at_submit(self):
        dst = self.copy_with(tools={"reminders": {"max_per_week": 2}})
        package.load(dst)
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[STL-01.reserved]", out)
        dst = self.copy_with(actions=[{"name": "unlock_more", "kind": "spend", "callers": ["choice_chips"],
                                       "approval": "always", "price_ref": "drill.unlock"}])
        package.load(dst)
        code, out = run_cli("submit", str(dst))
        self.assertEqual(code, 1, out)
        self.assertIn("[SUI-04.spend]", out)


if __name__ == "__main__":
    unittest.main()
