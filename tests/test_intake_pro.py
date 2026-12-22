"""Intake Coach offers Pro like the reference coaches (Dat 2026-12-22): levels [basic, pro], basic first (every
package runs on the device; Pro uses the cloud, never a Pro-only agent). Checked through the CLI entry points the
staff use (`fit`, `submit` pre-check, `bundle`). Run: python3 -m unittest tests.test_intake_pro"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli
from fidune_agents.bundle import load_bundle

ROOT = Path(__file__).resolve().parent.parent
INTAKE = ROOT / "examples" / "intake-coach"


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class IntakePro(unittest.TestCase):
    def test_levels_match_the_reference_coaches(self):
        mine = json.loads((INTAKE / "agent.json").read_text(encoding="utf-8"))["levels"]
        self.assertEqual(mine, ["basic", "pro"])
        for coach in ("fitness-coach", "running-coach", "diet-coach"):
            ref = json.loads((ROOT / "agents" / coach / "agent.json").read_text(encoding="utf-8"))["levels"]
            self.assertEqual(mine, ref, coach)

    def test_fit_reports_basic_and_pro(self):
        code, out = run("fit", str(INTAKE))
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"^FIT  example\.intake-coach 0\.1\.1  profile=core  levels=basic,pro\n")

    def test_submit_precheck_and_bundle_carry_pro(self):
        code, out = run("submit", str(INTAKE))
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("READY  example.intake-coach 0.1.1  "), out)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "b.json"
            self.assertEqual(run("bundle", str(INTAKE), "--out", str(f))[0], 0)
            self.assertEqual(load_bundle(f.read_bytes()).manifest["levels"], ["basic", "pro"])


if __name__ == "__main__":
    unittest.main()
