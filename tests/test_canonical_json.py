"""One canonical JSON (AG-6, architecture review 2026-12-25): spec/vectors/canonical-json-v1.json, replayed by every
writer of this package that hashes or compares JSON bytes. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from fidune_agents import bundle, canonical, experience, hosted, proposal, publication, templates
from tools import parity
from fidune_agents.package import PackageError

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "spec" / "vectors" / "canonical-json-v1.json"


def _wrapped(text: str) -> bytes:
    return ('{"files":{},"format":"fidune.bundle.v1","manifest":' + text + "}").encode("utf-8")


# (name, writer(value) -> bytes, expected bytes from the canonical text, what a refusal raises)
WRITERS = [
    ("canonical.encode", canonical.encode, lambda t: t.encode("utf-8"), ValueError),
    ("bundle.make_bundle", lambda v: bundle.make_bundle(SimpleNamespace(files={}, manifest=v)), _wrapped, PackageError),
    ("experience.canonical_bundle", experience.canonical_bundle, _wrapped, ValueError),
    ("hosted.canonical", hosted.canonical, lambda t: t.encode("utf-8"), ValueError),
    ("templates.dump_json", lambda v: templates.dump_json(v).encode("utf-8"), lambda t: t.encode("utf-8"), ValueError),
    ("publication.canonical", publication.canonical, lambda t: t.encode("utf-8"), ValueError),
    ("proposal.canonical", proposal.canonical, lambda t: t.encode("utf-8"), ValueError),
    ("parity._canon", parity._canon, lambda t: t.encode("utf-8"), ValueError),
]


class CanonicalJsonFile(unittest.TestCase):
    def cases(self):
        doc = json.loads(FILE.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.canonical-json-vectors.v1")
        return doc["cases"]

    def test_every_writer_replays_the_file(self):
        for wname, write, want, raises in WRITERS:
            for c in self.cases():
                with self.subTest(writer=wname, case=c["name"]):
                    try:
                        value = json.loads(c["json"])
                    except ValueError:
                        self.assertTrue(c["expect"].get("refused"))
                        continue
                    if c["expect"].get("refused"):
                        with self.assertRaises(raises):
                            write(value)
                    else:
                        self.assertEqual(write(value), want(c["expect"]["canonical"]))

    def test_sha256_is_of_the_utf8_bytes(self):
        for c in self.cases():
            if "canonical" in c["expect"]:
                self.assertEqual(hashlib.sha256(c["expect"]["canonical"].encode("utf-8")).hexdigest(),
                                 c["expect"]["sha256"], c["name"])

    def test_each_part_is_covered(self):
        names = " ".join(c["name"] for c in self.cases())
        for part in ("integral", "fraction", "controls", "surrogate", "lone", "key-order", "depth", "nan"):
            self.assertIn(part, names)

    def test_vectors_command_writes_this_file(self):
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "vectors", "--check"], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class WrittenAgainGivesTheSameBytes(unittest.TestCase):
    """Through the bundle entry points: a bundle with an integral float, written, loaded and written again, keeps its
    digest (until 2026-12-27 this package wrote 1.0 and the portal 1)."""

    def test_experience_digest_of_the_portal_spelling(self):
        first = sorted((ROOT / "spec" / "vectors" / "experience-v1" / "valid").glob("*.bundle.json"))[0]
        manifest = json.loads(first.read_text(encoding="utf-8"))["manifest"]
        data = experience.canonical_bundle(manifest)
        exp = bundle.load_bundle(data, today=None)
        self.assertEqual(exp.digest, hashlib.sha256(data).hexdigest()[:16])
        self.assertEqual(experience.canonical_bundle(json.loads(data)["manifest"]), data)

    def test_integral_float_is_written_as_an_integer(self):
        self.assertEqual(canonical.dumps({"b": 2.0, "a": [1.0, -0.0, 1.5]}), '{"a":[1,0,1.5],"b":2}')
        self.assertEqual(bundle.make_bundle(SimpleNamespace(files={}, manifest={"n": 3.0})),
                         b'{"files":{},"format":"fidune.bundle.v1","manifest":{"n":3}}')

    def test_make_bundle_refuses_nan_with_a_rule(self):
        with self.assertRaises(PackageError) as e:
            bundle.make_bundle(SimpleNamespace(files={}, manifest={"n": float("nan")}))
        self.assertTrue(e.exception.errors[0].startswith("[bundle.format]"))


if __name__ == "__main__":
    unittest.main()
