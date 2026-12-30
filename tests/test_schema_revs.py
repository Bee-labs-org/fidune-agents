"""Frozen schema revisions and min_schema_rev (AG-2, architecture review 2026-12-25): spec/schemas/rev<N>/ and
spec/vectors/schema-revs-v1.json. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from fidune_agents import schema_revs
from tools import schema_revs_vectors

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "spec" / "vectors" / "schema-revs-v1.json"


class SchemaRevsFile(unittest.TestCase):
    def doc(self):
        doc = json.loads(FILE.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-revs-vectors.v1")
        return doc

    def test_every_case_from_the_file(self):
        for c in self.doc()["cases"]:
            got = schema_revs.min_schema_rev(schema_revs_vectors._manifest(c["bundle"]))
            self.assertEqual(got, c["expect"], c["name"])

    def test_every_revision_and_none_appear(self):
        want = {c["expect"] for c in self.doc()["cases"]}
        self.assertEqual(want, {2, 3, 4, 5, 6, None})

    def test_frozen_copies_are_the_tagged_files(self):
        doc = self.doc()
        self.assertEqual(doc["present"], schema_revs.PRESENT)
        for r in doc["revisions"]:
            for name, sha in r["files"].items():
                self.assertEqual(hashlib.sha256(schema_revs.path(r["rev"], name).read_bytes()).hexdigest(), sha)
            data = schema_revs.path(r["rev"]).read_bytes()
            self.assertEqual(hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), r["git_blob"], r["tag"])

    def test_vectors_command_writes_this_file(self):
        out = checks_once.command("vectors", "--check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class PresentRevision(unittest.TestCase):
    def test_the_live_schema_is_the_present_revision(self):
        # A change to the live schema needs spec/schemas/rev<N+1>/ and PRESENT = N+1 (spec/FORMAT.md, AG-2).
        for name in schema_revs.FILES:
            live = (ROOT / "fidune_agents" / name).read_bytes()
            self.assertEqual(live, schema_revs.path(schema_revs.PRESENT, name).read_bytes(), name)

    def test_the_form_schema_is_the_same_in_every_revision(self):
        # min_schema_rev reads the manifest only; a revision that changes the form schema must read forms too.
        forms = {schema_revs.path(r, "fidune-form-v1.schema.json").read_bytes() for r in schema_revs.REVISIONS}
        self.assertEqual(len(forms), 1)

    def test_only_agent_manifests(self):
        exp = json.loads(sorted((ROOT / "spec" / "vectors" / "experience-v1" / "valid").glob("*.bundle.json"))[0]
                         .read_text(encoding="utf-8"))["manifest"]
        with self.assertRaises(ValueError):
            schema_revs.min_schema_rev(exp)


class ThroughValidate(unittest.TestCase):
    """The entry point: `validate` prints the revision a package needs."""

    def run_validate(self, path: str) -> str:
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "validate", path], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return out.stdout

    def test_a_reference_agent_needs_revision_6(self):
        self.assertIn("schema revision: 6 ", self.run_validate("agents/companion"))  # `languages`

    def test_a_revision_1_example_needs_revision_2(self):
        self.assertIn("schema revision: 2 ", self.run_validate("examples/intake-coach"))


if __name__ == "__main__":
    unittest.main()
