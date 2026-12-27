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

from fidune_agents import bundle, canonical, experience, hosted, package, proposal, publication, report, surface, templates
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
    ("report.dumps", report.dumps, lambda t: t.encode("utf-8"), ValueError),          # A-S3
    ("surface.canonical", surface.canonical, lambda t: t.encode("utf-8"), ValueError),  # A-S3
]

# A-S3: the reference agents' package fingerprints and bundle digests at 060330c, before the A-S3 writers changed.
# The fingerprint stays on its own writer (package.build: printed and recorded), the bundle on canonical.py.
REFERENCE_DIGESTS = {
    "agents/companion": ("021efafbeb600a9a", "fcb29b85f7c5e3677ec0227903441e1a72ce4b5f1af2d4805c3cb03eb8cd39ea"),
    "agents/companion-partner": ("31875c3638441a42", "b5a74759318fc784e943078753be6e8372b3ac28bc3a1abf532f101e26f736ac"),
    "agents/conversation-coach-es": ("7c1a5f31b7b4223c", "c571b34a0ac451961cd8ae0ce654deac4a2227168d8bf9c0151eb8182d526885"),
    "agents/diet-coach": ("866492952f96874d", "e64b48de7d9674a4082ae451c366251c3b8f663034222b7bdfe3fb4dc24ad86c"),
    "agents/fitness-coach": ("32911f5628a926cb", "3c13f79419270b295bc75c27fba394dfd9715160b90267721a14cd946617b575"),
    "agents/interview-coach": ("8d74d4921be195ef", "909dfca8c0c1e370063527e7bb7ed4f7ab15a12cc98667f56850660c177149c1"),
    "agents/meal-prep-coach": ("d957c2c2b861a911", "29da6c847864c55bc504c8418a65ee267f04334a54894e9779d59332400d8fe8"),
    "agents/pilates-coach": ("4a25c0f8e289f03e", "241085de70dcc724974ca78f298445a43c01c21e37fecbbd8d2e60b609298a66"),
    "agents/running-coach": ("a399ec46bf361151", "68fb89315204f3a32332d3f7d20ef3aecc45cbbda084b6828bfda210afde602f"),
    "examples/intake-coach": ("89c86281b790a938", "68663b8e1a0af5cb627df8626ea47cfe4121f59839f2adb7157eaee5e2fc6cae"),
    "examples/one-file-agent.json": ("02f6dc1ee8c699ba", "be2f1378d64c52efd1e83f55bd61dfabb35032115046e1d9b0ea59fa9f48b541"),
    "examples/study-buddy.md": ("892bf8bf229bec5a", "ea3c31619ab6eb240a55ab288c243319de3ac8030208f209b3ce8a221dd74081"),
}


def _old_compact(value) -> bytes:
    """The bytes report.dumps and surface.canonical wrote before A-S3."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class OneWriterSameBytes(unittest.TestCase):
    """A-S3: report.dumps and surface.canonical moved to canonical.py without changing a byte of today's data; the
    package fingerprint and payload_hash stay on their own writers (their bytes are recorded or stored)."""

    def test_every_reference_agent_keeps_its_digests(self):
        import glob
        paths = sorted(glob.glob("agents/*", root_dir=ROOT)) + ["examples/intake-coach", "examples/one-file-agent.json",
                                                                "examples/study-buddy.md"]
        self.assertEqual(sorted(paths), sorted(REFERENCE_DIGESTS))
        for p in paths:
            pkg = package.load(ROOT / p)
            self.assertEqual((pkg.fingerprint, bundle.digest(bundle.make_bundle(pkg))), REFERENCE_DIGESTS[p], p)

    def test_the_fingerprint_command_prints_the_same(self):
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "validate", "agents/companion"], cwd=ROOT,
                             capture_output=True, text=True).stdout
        self.assertIn("fingerprint: " + REFERENCE_DIGESTS["agents/companion"][0], out)

    def test_every_report_in_the_vectors_is_written_as_before(self):
        n = 0
        for f in sorted((ROOT / "spec" / "vectors").glob("scenario-report-v*/**/*.report.json")):
            try:
                doc = json.loads(f.read_bytes().decode("utf-8"))
            except ValueError:
                continue
            try:
                old = _old_compact(doc)
            except UnicodeEncodeError:
                self.assertRaises(ValueError, report.dumps, doc)
                continue
            if any(isinstance(v, float) for v in _walk(doc)):
                continue  # an integral float is written as an integer now; no report this runner writes has one
            self.assertEqual(report.dumps(doc), old, f.name)
            n += 1
        self.assertGreater(n, 40)

    def test_every_surface_in_the_vectors_measures_as_before(self):
        cases = json.loads((ROOT / "spec" / "vectors" / "surface-v1.json").read_text(encoding="utf-8"))["cases"]
        for c in cases:
            if any(isinstance(v, float) for v in _walk(c["input"])):
                continue
            self.assertEqual(surface.canonical(c["input"]), _old_compact(c["input"]), c["name"])


def _walk(v):
    stack = [v]
    while stack:
        x = stack.pop()
        yield x
        if isinstance(x, dict):
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)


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
