"""Obfuscated network access in hosted bundles (CR-5, architecture review 2026-12-25): spec/vectors/hosted-network-v1.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import hosted
from fidune_agents.hosted_vectors import decode_files

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "spec" / "vectors" / "hosted-network-v1.json"
LAYERS = {"scan", "csp-connect-src", "csp-img-src", "csp-script-src", "rule-list", "navigation", "peer-removed"}


def doc() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


class HostedNetworkFile(unittest.TestCase):
    def test_every_case_from_the_file(self):
        d = doc()
        self.assertEqual(d["format"], "fidune.hosted-network-vectors.v1")
        self.assertEqual(d["version"], hosted.SPEC_VERSION)
        for c in d["cases"]:
            r = hosted.scan(decode_files(c["files"]))
            self.assertEqual(r.rules, c["expect"]["problems"], c["name"])
            if not c["expect"]["problems"]:
                self.assertEqual(r.digest, c["expect"]["digest"], c["name"])

    def test_each_case_names_what_stops_it(self):
        for c in doc()["cases"]:
            self.assertTrue(c["stopped_by"], c["name"])
            self.assertLessEqual(set(c["stopped_by"]), LAYERS, c["name"])
            self.assertEqual("scan" in c["stopped_by"], bool(c["expect"]["problems"]), c["name"])
            if "RTC" in c["name"].upper() or "webrtc" in c["name"]:
                self.assertIn("peer-removed", c["stopped_by"], c["name"])

    def test_the_forms_the_review_named(self):
        names = " ".join(c["name"] for c in doc()["cases"])
        for form in ("computed-name", "reflect-get", "globalthis", "built", "webrtc", "webtransport"):
            self.assertIn(form, names)
        self.assertTrue(any(not c["expect"]["problems"] for c in doc()["cases"]), "the misses are written down")

    def test_vectors_command_writes_this_file(self):
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "vectors", "--check"], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class ThroughValidate(unittest.TestCase):
    """The entry point a creator runs: `validate <folder>` on a hosted bundle answers as the file says."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def validate(self, name: str) -> subprocess.CompletedProcess:
        case = next(c for c in doc()["cases"] if c["name"] == name)
        root = self.dir / name
        for p, data in decode_files(case["files"]).items():
            (root / p).parent.mkdir(parents=True, exist_ok=True)
            (root / p).write_bytes(data)
        return subprocess.run([sys.executable, "-m", "fidune_agents", "validate", str(root)], cwd=ROOT,
                              capture_output=True, text=True)

    def test_a_literal_name_is_refused(self):
        out = self.validate("globalthis-literal")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("SPC-27.network", out.stdout)

    def test_a_built_name_passes_the_check(self):
        out = self.validate("webrtc-computed")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
