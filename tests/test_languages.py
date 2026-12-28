"""Package `languages` (schema revision 6, 2026-12-24; BRD-STU SAG-15, BRD-MDL AIS-21): through the CLI (`validate`,
`submit`), the vectors file, the reference agents, the Markdown card and the skill text.
Run: python3 -m unittest tests.test_languages"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli, package
from fidune_agents.card import card_to_manifest
from tools import schema_rev6_vectors, schema_vectors

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
SKILL = ROOT / "skills" / "fidune-studio"
WARNING = "  warning [SAG-15.languages_untested] languages: "


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class ThroughTheCli(unittest.TestCase):
    """A copy of the fitness coach with `languages` changed, through `validate`."""

    def validate_with(self, languages) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fitness-coach"
            shutil.copytree(AGENTS / "fitness-coach", path)
            f = path / "agent.json"
            m = json.loads(f.read_text(encoding="utf-8"))
            if languages is None:
                m.pop("languages", None)
            else:
                m["languages"] = languages
            f.write_text(json.dumps(m), encoding="utf-8")
            return run("validate", str(path))

    def test_absent_is_ok_and_says_not_declared(self):
        code, out = self.validate_with(None)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("OK  ai.fidune.reference.fitness-coach "), out)
        self.assertIn("    languages: not declared\n", out)
        self.assertNotIn("warning", out)

    def test_tested_list_is_ok_without_warning(self):
        for langs in (["en"], ["vi"], ["en", "vi"], ["vi", "en"]):
            code, out = self.validate_with(langs)
            self.assertEqual(code, 0, out)
            self.assertIn(f"    languages: {', '.join(langs)}\n", out)
            self.assertNotIn("warning", out, langs)

    def test_bad_codes_are_refused(self):
        for langs in ([], ["EN"], ["en-US"], ["e"], ["engl"], ["english"], ["en", "en"], "en", [1], [None],
                      ["en\n"], ["en", "vi", "es", "fr", "de", "pt"]):
            code, out = self.validate_with(langs)
            self.assertEqual(code, 1, (langs, out))
            self.assertTrue(out.startswith("INVALID\n"), out)
            self.assertIn("  - [SPK-02.schema] $.languages", out, langs)

    def test_untested_language_warns_and_still_passes(self):
        code, out = self.validate_with(["es", "en", "fr"])
        self.assertEqual(code, 0, out)
        self.assertIn("    languages: es, en, fr\n", out)
        self.assertIn(WARNING + "es, fr not in the tested list (en, vi)", out)
        self.assertEqual(out.count("warning"), 1)

    def test_strict_and_pii_keep_the_warning(self):
        code, out = run("validate", "--strict", "--pii", str(AGENTS / "conversation-coach-es"))
        self.assertEqual(code, 0, out)
        self.assertIn(WARNING + "es not in the tested list", out)

    def test_submit_prints_the_warning_and_stays_ready(self):
        code, out = run("submit", str(AGENTS / "conversation-coach-es"))
        self.assertEqual(code, 0, out)
        self.assertIn(WARNING + "es ", out)
        self.assertIn("READY  ai.fidune.reference.conversation-coach-es ", out)


class ReferenceAgents(unittest.TestCase):
    def test_every_reference_agent_declares_its_languages(self):
        want = {p.name: ["en"] for p in AGENTS.iterdir() if (p / "agent.json").is_file()}
        want["conversation-coach-es"] = ["es", "en"]
        for name, langs in want.items():
            self.assertEqual(package.load(AGENTS / name).manifest.get("languages"), langs, name)

    def test_only_the_spanish_coach_warns(self):
        for p in sorted(AGENTS.iterdir()):
            warnings = package.language_warnings(package.load(p).manifest)
            self.assertEqual(bool(warnings), p.name == "conversation-coach-es", p.name)


class Vectors(unittest.TestCase):
    def test_file_matches_the_code(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "schema-rev6-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.schema-rev6-vectors.v1")
        self.assertEqual(doc["tested_languages"], ["en", "vi"])
        self.assertEqual(doc["supersedes"], {})
        self.assertEqual(doc["cases"], schema_rev6_vectors.cases())
        for case in doc["cases"]:
            self.assertEqual(schema_vectors.got_rules(case["bundle"]), case["expect"]["rules"], case["name"])

    def test_tested_list_is_the_planes(self):
        # cloud control-plane/src/space-catalogue.ts TESTED_LANGUAGES (2026-12-24)
        self.assertEqual(package.TESTED_LANGUAGES, ("en", "vi"))
        schema = json.loads(package.SPEC.read_text(encoding="utf-8"))["properties"]["languages"]
        self.assertEqual((schema["minItems"], schema["maxItems"], schema["items"]["pattern"]), (1, 5, "^[a-z]{2,3}$"))
        self.assertTrue(schema["uniqueItems"])
        self.assertNotIn("languages", json.loads(package.SPEC.read_text(encoding="utf-8"))["required"])


class Card(unittest.TestCase):
    CARD = """---
id: example.lang-card
name: Lang Card
summary: A card that speaks two languages.
profile: lite
category: learning
creator: Example
min_age: 18
ai_label: This is an AI.
{extra}---

## Instructions
Help the user practise.
"""

    def test_languages_from_front_matter(self):
        self.assertEqual(card_to_manifest(self.CARD.format(extra="languages: vi, en\n"))["languages"], ["vi", "en"])
        self.assertNotIn("languages", card_to_manifest(self.CARD.format(extra="")))


class Skill(unittest.TestCase):
    def test_rules_name_the_field_and_the_warning(self):
        pkg = (SKILL / "rules" / "package.md").read_text(encoding="utf-8")
        self.assertIn("| `languages` |", pkg)
        self.assertIn("SAG-15.languages_untested", pkg)
        self.assertIn("SAG-15.languages_untested", (SKILL / "rules" / "safety.md").read_text(encoding="utf-8"))

    def test_check_sh_passes_the_spanish_coach_with_the_warning(self):
        r = subprocess.run(["sh", str(SKILL / "scripts" / "check.sh"), str(AGENTS / "conversation-coach-es")],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SAG-15.languages_untested", r.stdout)


if __name__ == "__main__":
    unittest.main()
