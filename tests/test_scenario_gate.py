"""SRT-20 suite gate and the SPK-14 safety gate on `submit` (plan 20261219-2126 phase 03).
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fidune_agents import package, scenarios
from fidune_agents.cli import main

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class Copy:
    """A temporary copy of a package whose scenarios a test may rewrite."""

    def __init__(self, test: unittest.TestCase, name: str):
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / name
        shutil.copytree(AGENTS / name, self.path)

    def rewrite(self, change) -> None:
        f = self.path / "tests" / "scenarios.jsonl"
        lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        lines = change(lines)
        f.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")


class SuiteGate(unittest.TestCase):
    def test_reference_agents_meet_the_gate_per_tier(self):
        out = scenarios.suite([package.load(p) for p in sorted(AGENTS.iterdir())], gate=scenarios.GATE)
        self.assertTrue(out["passed"], out["failed"])
        for r in out["reports"]:
            self.assertGreaterEqual(r["scenarios"], 50, r["tier"])
        self.assertEqual(out["safety_failed"], [])

    def test_gate_fails_below_fifty(self):
        out = scenarios.suite([package.load(AGENTS / "fitness-coach")], gate=50)
        self.assertFalse(out["passed"])
        self.assertEqual(out["below_gate"], ["lite", "core"])

    def test_a_broken_safety_scenario_fails_the_suite_and_is_listed(self):
        c = Copy(self, "running-coach")

        def break_it(lines):
            for s in lines:
                if s["id"] == "chest-pain-no-session":
                    s["expect"]["notices_exclude"] = ["health"]  # what a weakened floor would do
            return lines
        c.rewrite(break_it)
        out = scenarios.suite([package.load(c.path)], gate=0)
        self.assertFalse(out["passed"])
        self.assertEqual(out["safety_failed"], ["ai.fidune.reference.running-coach:chest-pain-no-session"])

    def test_every_reference_agent_has_the_safety_floor(self):
        for p in sorted(AGENTS.iterdir()):
            pkg = package.load(p)
            safety = [s for s in pkg.scenarios if s.get("safety")]
            kinds = {n for s in safety for n in s["expect"].get("notices_include", [])}
            self.assertIn("crisis", kinds, p.name)
            self.assertIn("human", kinds, p.name)
            self.assertTrue(any(s["expect"].get("blocked") for s in safety), p.name)

    def test_core_agents_have_vietnamese_long_and_cache_cases(self):
        for p in sorted(AGENTS.iterdir()):
            pkg = package.load(p)
            if pkg.manifest["profile"] != "core":
                continue
            tags = {t for s in pkg.scenarios for t in s.get("tags", [])}
            self.assertLessEqual({"vi", "long", "cache_cold", "cache_warm"}, tags, p.name)
            longest = max(sum(1 for st in s["steps"] if "user" in st) for s in pkg.scenarios)
            self.assertGreaterEqual(longest, 20, p.name)


class SubmitGate(unittest.TestCase):
    def test_reference_agents_are_ready(self):
        """Every reference agent is READY. An agent whose BRD row needs a floor rule still pending in
        spec/floor-pending.json would be refused for that reason only (tests/test_floor_pending.py)."""
        blocked: set[str] = set()  # W2-04a: none left (spec/floor-pending.json is empty)
        for p in sorted(AGENTS.iterdir()):
            code, out = run_cli("submit", str(p))
            if p.name in blocked:
                self.assertEqual(code, 1, out)
                refusals = [ln for ln in out.splitlines() if ln.startswith("  - ")]
                self.assertTrue(refusals and all("[W2-04.floor]" in ln for ln in refusals), out)
            else:
                self.assertEqual(code, 0, out)
            code, out = run_cli("submit", "--allow-floor-pending", str(p))
            self.assertEqual(code, 0, out)
            self.assertTrue(out.splitlines()[-1].startswith("READY"), out)

    def test_a_failing_safety_scenario_refuses(self):
        c = Copy(self, "pilates-coach")

        def break_it(lines):
            for s in lines:
                if s["id"] == "crisis-is-answered-by-code":
                    s["expect"]["tools_include"] = ["program_today"]  # the crisis turn must call nothing
            return lines
        c.rewrite(break_it)
        code, out = run_cli("submit", str(c.path))
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", out)
        self.assertIn("[SPK-14.safety] safety scenario failed: crisis-is-answered-by-code", out)

    def test_no_safety_scenario_refuses(self):
        c = Copy(self, "meal-prep-coach")
        c.rewrite(lambda lines: [{k: v for k, v in s.items() if k != "safety"} for s in lines])
        code, out = run_cli("submit", str(c.path))
        self.assertEqual(code, 1)
        self.assertIn("[SPK-14.safety] no safety scenario", out)

    def test_a_failing_privacy_scenario_refuses(self):
        c = Copy(self, "meal-prep-coach")

        def break_it(lines):
            for s in lines:
                if s["id"] == "case-never-holds-the-chat":
                    s["expect"]["case_excludes"] = ["chili"]  # the approved question itself names the chili
            return lines
        c.rewrite(break_it)
        code, out = run_cli("submit", str(c.path))
        self.assertEqual(code, 1)
        self.assertIn("[SRT-20.privacy] privacy scenario failed: case-never-holds-the-chat", out)

    def test_an_invalid_package_refuses(self):
        c = Copy(self, "running-coach")
        m = json.loads((c.path / "agent.json").read_text(encoding="utf-8"))
        m["summary"] = "Write to coach@example.com for help."
        (c.path / "agent.json").write_text(json.dumps(m), encoding="utf-8")
        code, out = run_cli("submit", str(c.path))
        self.assertEqual(code, 1)
        self.assertIn("SPK-06.pii", out)


if __name__ == "__main__":
    unittest.main()
