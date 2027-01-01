"""`validate` on Space records (W7 gap-fix G6-03; BRD-STU SBA-01, SBA-02, SSV-01, SSV-16; lead D-70, D-80): a
publication or an offer is checked on the creator's computer with the plane's and the app's rule IDs, through the CLI
and through the skill's check.sh. Run: python3 -m unittest tests.test_cli_space_records"""

from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors"
PILOT = ROOT / "examples" / "space" / "beelabs"
SKILL = ROOT / "skills" / "fidune-studio"
RULE = re.compile(r"^  - \[([A-Za-z0-9_.-]+)\]", re.M)


def validate(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["validate", *argv])
    return code, out.getvalue()


def write(folder: Path, name: str, doc) -> Path:
    p = folder / name
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return p


class VectorsThroughTheCli(unittest.TestCase):
    """Every publication and offer vector, run through `validate`: the rule IDs it prints are the vector's."""

    def _replay(self, name: str):
        doc = json.loads((VEC / name).read_text(encoding="utf-8"))
        fmt = doc["cases"][0]["doc"]["format"]
        with tempfile.TemporaryDirectory() as tmp:
            for c in doc["cases"]:
                if not isinstance(c["doc"], dict) or c["doc"].get("format") != fmt:
                    continue  # a doc without the format is not detected as a record; the loader owns it
                with self.subTest(case=c["name"]):
                    code, out = validate(str(write(Path(tmp), c["name"] + ".json", c["doc"])))
                    self.assertEqual(sorted(set(RULE.findall(out))), c["expect"]["rules"], out)
                    self.assertEqual(code, 1 if c["expect"]["rules"] else 0, out)

    def test_publication_vectors(self):
        self._replay("publication-v1.json")

    def test_offer_vectors(self):
        self._replay("offer-v1.json")


class RecordsOnTheCli(unittest.TestCase):
    def test_pilot_records_pass_strict_and_pii(self):
        files = sorted((PILOT / "publications").glob("*.json")) + sorted((PILOT / "offers").glob("*.json")) + \
            [PILOT / "sponsor-example.json"]
        code, out = validate("--strict", "--pii", *map(str, files))
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("OK  publication "), 4)
        self.assertEqual(out.count("OK  offer "), 2)
        self.assertIn("Ready when you next open Fidune", out)
        self.assertIn("Made by Fidune · Reviewed by Fidune Studio staff", out)
        self.assertIn("sponsor=Example Brand", out)

    def test_a_folder_with_one_record(self):
        for name in ("publication", "offer"):
            code, out = validate(str(SKILL / "starters" / name))
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith(f"OK  {name} "), out)

    def test_a_dataset_without_rights_is_refused(self):
        doc = json.loads((PILOT / "publications" / "active-minutes-winter.v1.json").read_text(encoding="utf-8"))
        del doc["datasets"][0]["rights"]
        with tempfile.TemporaryDirectory() as tmp:
            code, out = validate(str(write(Path(tmp), "p.json", doc)))
        self.assertEqual((code, RULE.findall(out)), (1, ["SSV-01.rights"]), out)  # SSV-01 acceptance

    def test_a_basic_offer_with_a_time_is_refused(self):
        doc = json.loads((PILOT / "offers" / "weekly-run-plan.json").read_text(encoding="utf-8"))
        doc["missing_info"] = "Your plan is ready every Monday at 7:00."
        with tempfile.TemporaryDirectory() as tmp:
            code, out = validate(str(write(Path(tmp), "offer.json", doc)))
        self.assertEqual((code, RULE.findall(out)), (1, ["SSV-16.basic_time"]), out)

    def test_duplicate_keys_are_refused_under_the_schema_rule(self):
        text = (SKILL / "starters" / "offer" / "offer.json").read_text(encoding="utf-8")
        text = text.replace('"version": 1,', '"version": 1, "version": 2,', 1)
        with tempfile.TemporaryDirectory() as tmp:
            code, out = validate(str(write(Path(tmp), "offer.json", text)))
        self.assertEqual((code, RULE.findall(out)), (1, ["SSV-16.schema"]), out)
        self.assertIn("appears twice", out)

    def test_two_records_or_a_record_beside_a_package_are_refused(self):
        offer = json.loads((SKILL / "starters" / "offer" / "offer.json").read_text(encoding="utf-8"))
        pub = json.loads((SKILL / "starters" / "publication" / "publication.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            a.mkdir(), b.mkdir()
            write(a, "offer.json", offer), write(a, "publication.json", pub)
            write(b, "offer.json", offer), write(b, "agent.json", {"format": "fidune.agent.v1"})
            for d in (a, b):
                code, out = validate(str(d))
                self.assertEqual((code, RULE.findall(out)), (1, ["SPK-05.file"]), out)

    def test_pii_and_strict_run_on_record_texts(self):
        doc = json.loads((SKILL / "starters" / "publication" / "publication.json").read_text(encoding="utf-8"))
        doc["blocks"][1]["text"] = "Ring 415-555-0134 for more."
        with tempfile.TemporaryDirectory() as tmp:
            f = write(Path(tmp), "p.json", doc)
            code, out = validate(str(f))  # 001-agents AC14: the scan runs with no option
            self.assertEqual((code, RULE.findall(out)), (1, ["SPK-06.pii"]), out)
            code, out = validate("--pii", str(f))  # still accepted, same verdict
            self.assertEqual((code, RULE.findall(out)), (1, ["SPK-06.pii"]), out)
            doc["blocks"][1]["text"] = "Use my code WALK10 at the shop."
            write(Path(tmp), "p.json", doc)
            self.assertEqual(validate(str(f))[0], 0)
            code, out = validate("--strict", str(f))
            self.assertEqual((code, RULE.findall(out)), (1, ["lint.placement"]), out)

    def test_packages_and_non_record_json_are_unchanged(self):
        code, out = validate(str(ROOT / "examples" / "one-file-agent.json"), str(ROOT / "examples" / "space" / "quiz-ranked"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("publication", out)
        with tempfile.TemporaryDirectory() as tmp:
            code, out = validate(str(write(Path(tmp), "x.json", {"format": "fidune.sponsor.v1"})))
        self.assertEqual(code, 1)  # not a record format: the package loader refuses it, as before
        self.assertNotIn("SSV-", out)


class RecordsInTheSkill(unittest.TestCase):
    def test_check_sh_passes_the_starters_and_refuses_a_broken_record(self):
        run = lambda *p: subprocess.run(["sh", str(SKILL / "scripts" / "check.sh"), *map(str, p)], capture_output=True,
                                        text=True, cwd=ROOT, timeout=120)
        ok = run(SKILL / "starters" / "publication", SKILL / "starters" / "offer" / "offer.json")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(ok.stdout.count("(Space record)"), 2)
        self.assertIn("CHECKS PASSED", ok.stdout)
        doc = json.loads((SKILL / "starters" / "offer" / "offer.json").read_text(encoding="utf-8"))
        doc["recurs"]["weekday"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            bad = run(write(Path(tmp), "offer.json", doc))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("[SSV-16.basic_time]", bad.stdout)
        self.assertIn("CHECKS FAILED", bad.stdout)

    def test_rules_name_every_rule_the_vectors_use(self):
        for vec, rules in (("publication-v1.json", "publications.md"), ("offer-v1.json", "offers.md")):
            doc = json.loads((VEC / vec).read_text(encoding="utf-8"))
            ids = {r for c in doc["cases"] for r in c["expect"]["rules"]}
            text = (SKILL / "rules" / rules).read_text(encoding="utf-8")
            for rule in sorted(ids):
                self.assertIn(f"`{rule}`", text, f"{rules}: {rule}")


if __name__ == "__main__":
    unittest.main()
