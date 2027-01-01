"""Spec 001-agents AC14: the open validator runs every check by default, the SPK-06 personal-data scan of AC13
included, so no option is needed to get the server's verdict. `--pii` is still accepted (old scripts) and changes
nothing; `--names FILE` (the staff list of real names, which only the server holds) works without it.
Run: python3 -m unittest tests.test_validate_default_scan"""

from __future__ import annotations

import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli, rules

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
RULE = re.compile(r"^  - \[([A-Za-z0-9_.-]+)\]", re.M)


def validate(*argv: str) -> tuple[int, list[str], str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["validate", *argv])
    return code, RULE.findall(out.getvalue()), out.getvalue()


class DefaultScan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(rules.DENIED_NAMES.clear)

    def _agent(self, instructions: str) -> Path:
        d = self.tmp / "agent"
        shutil.copytree(ROOT / "agents" / "fitness-coach", d)
        (d / "instructions.md").write_text(instructions, encoding="utf-8")
        return d

    def test_an_agent_with_an_email_is_refused_with_no_option(self):
        d = self._agent("Coach people kindly. Write to coach.jane@example.org for help.\n")
        code, ids, out = validate(str(d))
        self.assertEqual((code, ids), (1, ["SPK-06.pii"]), out)
        self.assertEqual(validate("--pii", str(d))[:2], (1, ["SPK-06.pii"]))  # the old option changes nothing

    def test_a_clean_agent_passes_with_and_without_the_old_option(self):
        d = self._agent("Coach people kindly. Ask about their week.\n")
        self.assertEqual(validate(str(d))[:2], (0, []))
        self.assertEqual(validate("--pii", str(d))[:2], (0, []))

    def test_an_experience_and_a_record_are_scanned_by_default(self):
        exp = self.tmp / "exp"
        shutil.copytree(SKILL / "starters" / "experience-poll", exp)
        m = json.loads((exp / "experience.json").read_text(encoding="utf-8"))
        m["summary"] = "Call 415-555-0134 to vote."
        (exp / "experience.json").write_text(json.dumps(m), encoding="utf-8")
        code, ids, out = validate(str(exp))
        self.assertEqual((code, ids), (1, ["SPK-06.pii"]), out)
        pub = json.loads((SKILL / "starters" / "publication" / "publication.json").read_text(encoding="utf-8"))
        pub["blocks"][1]["text"] = "Ring 415-555-0134 for more."
        f = self.tmp / "p.json"
        f.write_text(json.dumps(pub), encoding="utf-8")
        code, ids, out = validate(str(f))
        self.assertEqual((code, ids), (1, ["SPK-06.pii"]), out)

    def test_a_personal_space_doc_is_scanned_by_default(self):
        doc = json.loads((SKILL / "starters" / "personal-space" / "userspace.json").read_text(encoding="utf-8"))
        doc["about"] = "Mail me at sam.lee@example.org"
        f = self.tmp / "userspace.json"
        f.write_text(json.dumps(doc), encoding="utf-8")
        code, ids, out = validate(str(f))
        self.assertIn("SPK-06.pii", ids, out)
        self.assertEqual(code, 1)

    def test_names_need_the_staff_list_and_no_other_option(self):
        """The one exception of AC14: a real name is refused only against the list (the server's); given with --names,
        the list is used without --pii."""
        d = self._agent("Coach people kindly. Say hello from Quillon Marbeck.\n")
        self.assertEqual(validate(str(d))[:2], (0, []))
        names = self.tmp / "names.txt"
        names.write_text("Quillon Marbeck\n", encoding="utf-8")
        code, ids, out = validate("--names", str(names), str(d))
        self.assertEqual((code, ids), (1, ["SPK-06.pii"]), out)


if __name__ == "__main__":
    unittest.main()
