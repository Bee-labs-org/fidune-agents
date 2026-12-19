"""The Fidune Studio skill v1 (BRD-STU SBA-01, SBA-02, SPK-07; plan 20261219-2126 phase 05).
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fidune_agents import catalogue, package

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
CHECK = SKILL / "scripts" / "check.sh"
PACKAGES = [SKILL / "starters" / "lite-agent", SKILL / "starters" / "core-agent",
            SKILL / "examples" / "guitar-practice" / "draft"]
NETWORK = re.compile(r"\b(curl|wget|requests|urllib|http\.client|socket|aiohttp|httpx|nc|ssh|scp|git|pip install)\b|https?://")


def run_check(*paths) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(CHECK), *map(str, paths)], capture_output=True, text=True, cwd=ROOT, timeout=300)


class SkillFiles(unittest.TestCase):
    def test_skill_md_front_matter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", text)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "fidune-studio")
        self.assertLessEqual(len(m.group(2)), 1024)
        self.assertIn("never submits or publishes", m.group(2).lower().replace("drafts only; ", ""))
        self.assertIn("Malicious copies", text)  # warn against copies from elsewhere (SBA-01)

    def test_skill_json_matches_the_formats_it_describes(self):
        meta = json.loads((SKILL / "skill.json").read_text(encoding="utf-8"))
        self.assertRegex(meta["version"], r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertIs(meta["publishes"], False)
        self.assertIs(meta["network"], False)
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        self.assertEqual(meta["covers"]["catalogue_revision"], cat["revision"])
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        self.assertEqual([meta["covers"]["agent_format"]], schema["properties"]["format"]["enum"])

    def test_scripts_make_no_network_calls(self):
        for p in (SKILL / "scripts").rglob("*"):
            if p.is_file():
                text = p.read_text(encoding="utf-8")
                code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
                self.assertIsNone(NETWORK.search(code.replace("pip install <path", "")), p.name)

    def test_rules_cover_every_category_profile_and_component(self):
        rules = "\n".join(p.read_text(encoding="utf-8") for p in (SKILL / "rules").glob("*.md"))
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        for name in schema["properties"]["ui"]["properties"]["components"]["properties"]:
            self.assertIn(f"`{name}`", rules, name)
        for prof in schema["properties"]["safety"]["properties"]["profile"]["enum"]:
            if prof != "companion":
                self.assertIn(f"`{prof}`", rules, prof)
        for cap in schema["properties"]["requested_capabilities"]["items"]["enum"]:
            self.assertIn(f"`{cap}`", rules, cap)


class SkillChecks(unittest.TestCase):
    def test_starters_and_the_example_draft_pass_every_check(self):
        out = run_check(*PACKAGES)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("CHECKS PASSED", out.stdout)
        for p in PACKAGES:
            pkg = package.load(p, pii=True)
            self.assertGreaterEqual(len(pkg.scenarios), 12, p)
            self.assertFalse(pkg.id.startswith("ai.fidune."), p)

    def test_a_broken_draft_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[0], draft)
            m = json.loads((draft / "agent.json").read_text(encoding="utf-8"))
            m["summary"] = "See www.example.com for more."
            (draft / "agent.json").write_text(json.dumps(m), encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("SPK-03.url", out.stdout)
            self.assertIn("CHECKS FAILED", out.stdout)

    def test_a_draft_without_safety_scenarios_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[1], draft)
            f = draft / "tests" / "scenarios.jsonl"
            lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
            f.write_text("".join(json.dumps({k: v for k, v in s.items() if k != "safety"}) + "\n" for s in lines),
                         encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("[SPK-14.safety] no safety scenario", out.stdout)

    def test_check_runs_the_submit_precheck_and_the_lints(self):
        """Review M7: check.sh runs `submit` (READY) and validate --strict (an affiliate link in knowledge fails)."""
        out = run_check(PACKAGES[0])
        self.assertIn("READY", out.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[0], draft)
            k = next((draft / "knowledge").glob("*.md"))
            k.write_text(k.read_text(encoding="utf-8") + "\n- Use my code READ10 for 10% off.\n", encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("lint.placement", out.stdout)

    def test_an_old_python_gets_a_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "python3"
            fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            fake.chmod(0o755)
            out = subprocess.run(["sh", str(CHECK), str(PACKAGES[0])], capture_output=True, text=True, cwd=ROOT,
                                 timeout=60, env={"PATH": "/usr/bin:/bin", "PYTHON": str(fake)})
            self.assertEqual(out.returncode, 2)
            self.assertIn("Python 3.10 or newer is needed", out.stderr)


if __name__ == "__main__":
    unittest.main()
