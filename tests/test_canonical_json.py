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

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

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

# A-S3: the reference agents' package fingerprints and bundle digests as main writes them (computed with the code of
# main 7fbdf30, which has the writers from before A-S3; the three examples are as at 060330c).
# The fingerprint stays on its own writer (package.build: printed and recorded), the bundle on canonical.py.
REFERENCE_DIGESTS = {
    "agents/companion": ("059ae230657ec458", "5aa0a3c84f1454413e35e4b0247becc49262c7a5d4ce7062c443239bd636ca08"),
    "agents/companion-partner": ("14de3bb17203b1bf", "519909cdd67ed91f093455c3a85e1fcd18d7da9e3b8aa311b017b14dbecf96ea"),
    "agents/conversation-coach-es": ("a1bad1efce80b473", "0fb40849e50f28a549ad6f2375a60d331b81370d93d129ebd3bc29992ec0b088"),
    "agents/diet-coach": ("1de04e5574965abd", "f79ff99e1736ed04d788df0b870f04c3b59e7afdd4f60bcc04ba66f21a335184"),
    "agents/fitness-coach": ("001c38b5b1a57b9d", "95ba229ccdfde28ef951371396b90da4a41353124b4f6deac756b14a1854fc12"),
    "agents/interview-coach": ("165e801ae33e6866", "849f9b00da271fe44135223c76a446778637369ee2c5a72b2864386e18fc4cd5"),
    "agents/meal-prep-coach": ("73280f5cac8c0d39", "c0a08834beb51d488fcc04ff9d56d1d7aa8ff47ba422fbecefacb5a2cd304bee"),
    "agents/pilates-coach": ("b8ab306d0e1fa5ab", "9f7870ce443289b44df9c43ece9554b7188f338246ff06298fbd235d30dc87a2"),
    "agents/running-coach": ("9d6ba25f80ad76ce", "a297ba8f2191cf15ce94972e1a7c5dea575563235b0bc69d6243f8c3ada71b09"),
    # SRA-07: creator.name "Fidune examples" -> "Studio examples" (reserved outside ai.fidune.*);
    # the content changed, not the writers (at 060330c it was 89c86281b790a938 / 68663b8e...).
    "examples/intake-coach": ("da287810b7f040d3", "b7a6db299bf9641584dad2e507d0d4791cc7b312286b81c47608877497d41fb8"),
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
        out = checks_once.command("vectors", "--check")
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
