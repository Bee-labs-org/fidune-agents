"""SRA-04 / SCA-09 (STQ-44): BeeLabs-authored agents carry CC BY 4.0 and a "not reviewed" label in agent.json, and
`validate` refuses one without it. Every case goes through the command line (cli.main), on copies of the real agents."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fidune_agents import cli  # noqa: E402

RUNNING = ROOT / "agents" / "running-coach"
COMPANION = ROOT / "agents" / "companion"


def validate(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["validate", *argv])
    return code, out.getvalue()


class _Copies(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def copy(self, src: Path, name: str) -> Path:
        dst = self.tmp / name
        shutil.copytree(src, dst)
        return dst

    @staticmethod
    def edit(pkg: Path, f) -> None:
        p = pkg / "agent.json"
        m = json.loads(p.read_text(encoding="utf-8"))
        f(m)
        p.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class NotReviewedLabel(_Copies):
    def test_every_beelabs_agent_and_example_passes(self):
        pkgs = sorted(p for p in (ROOT / "agents").iterdir() if (p / "agent.json").is_file())
        pkgs.append(ROOT / "examples" / "intake-coach")
        for pkg in pkgs:
            m = json.loads((pkg / "agent.json").read_text(encoding="utf-8"))
            with self.subTest(pkg=pkg.name):
                self.assertEqual(m["license"]["content"], "CC-BY-4.0")
                self.assertRegex(m["license"]["notes"].lower(), r"\bnot reviewed\b")
                code, out = validate(str(pkg))
                self.assertEqual(code, 0, out)

    def test_missing_label_is_refused(self):
        pkg = self.copy(COMPANION, "mira")
        self.edit(pkg, lambda m: m["license"].update(notes="Original persona text."))
        code, out = validate(str(pkg))
        self.assertEqual(code, 1)
        self.assertIn("[SRA-04.label]", out)
        self.assertIn("not reviewed", out)

    def test_other_content_licence_is_refused(self):
        pkg = self.copy(RUNNING, "run")
        self.edit(pkg, lambda m: m["license"].update(content="All rights reserved"))
        code, out = validate(str(pkg))
        self.assertEqual(code, 1)
        self.assertIn("[SRA-04.label] a BeeLabs example agent's content is CC-BY-4.0", out)

    def test_fidune_creator_name_counts_as_beelabs(self):
        pkg = self.copy(RUNNING, "run")
        self.edit(pkg, lambda m: (m.update(id="example.run-coach"), m["creator"].update(name="Fidune examples"),
                                  m["license"].pop("notes")))
        code, out = validate(str(pkg))
        self.assertEqual(code, 1)
        self.assertIn("[SRA-04.label]", out)

    def test_a_creators_own_package_needs_no_label(self):
        pkg = self.copy(RUNNING, "run")
        self.edit(pkg, lambda m: (m.update(id="com.example.run-coach"), m["creator"].update(name="Sam Runs"),
                                  m["license"].update(content="All rights reserved"), m["license"].pop("notes")))
        code, out = validate(str(pkg))
        self.assertEqual(code, 0, out)

    def test_fidune_inside_a_word_is_not_beelabs(self):
        pkg = self.copy(RUNNING, "run")
        self.edit(pkg, lambda m: (m.update(id="com.example.run-coach"), m["creator"].update(name="Fidunesque Runs"),
                                  m["license"].pop("notes")))
        code, out = validate(str(pkg))
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
