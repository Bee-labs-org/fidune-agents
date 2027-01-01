"""BRD-STU SRA-07, spec 099-ip AC06 and AC14: `validate` refuses, by default, a package whose "by" name
(creator.name), or an agent's own name, is reserved for Fidune, with `SRA-07.reserved_name`: the verdict the server's
submit check gives (`reserved_name`), and the id the Rust crate answers (tests/parity invalid bundles sra07-*). A
package whose id is under `ai.fidune` is exempt: the server refuses that id prefix from every creator (`reserved_id`).
Run: python3 -m unittest tests.test_reserved_name"""

from __future__ import annotations

import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli

ROOT = Path(__file__).resolve().parent.parent
RULE = re.compile(r"^  - \[([A-Za-z0-9_.-]+)\] ([^:]*)", re.M)


def validate(path: Path) -> tuple[int, list[tuple[str, str]], str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["validate", str(path)])
    return code, RULE.findall(out.getvalue()), out.getvalue()


class ReservedName(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _copy(self, rel: str, **changes) -> Path:
        d = Path(tempfile.mkdtemp(dir=self.tmp)) / Path(rel).name
        shutil.copytree(ROOT / rel, d)
        f = next(d / n for n in ("agent.json", "experience.json", "space.json") if (d / n).is_file())
        m = json.loads(f.read_text(encoding="utf-8"))
        for k, v in changes.items():
            if k == "by":
                m["creator"]["name"] = v
            else:
                m[k] = v
        f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return d

    def assert_refused(self, d: Path, field: str, why: str) -> None:
        code, ids, out = validate(d)
        self.assertEqual(code, 1, f"{why}: {out}")
        self.assertIn(("SRA-07.reserved_name", field), ids, f"{why}: {out}")

    def assert_passes(self, d: Path, why: str) -> None:
        code, ids, out = validate(d)
        self.assertEqual(code, 0, f"{why}: {out}")
        self.assertNotIn("SRA-07", out, why)

    # "a creator named "Fidune Fitness" or "Support Team" is refused reserved_name".
    def test_a_reserved_by_name_is_refused_by_default(self):
        for by in ("Fidune Fitness", "Support Team", "Official Yoga", "Customer Care"):
            self.assert_refused(self._copy("examples/intake-coach", by=by), "manifest.creator.name", by)

    # "an agent name with Fidune, official or a support-desk sound is refused, look-alike letters too".
    def test_a_reserved_agent_name_is_refused_look_alikes_too(self):
        for name in ("Fidune Fitness", "FiduneFit Coach", "F\u0456dune Coach", "F I D U N E coach", "F\u00edd\u00fane Run",
                     "The Official Running Coach", "Support Team", "Customer Support", "Help Desk", "Fidune Support",
                     "Support", "Customer Care", "Care Team", "Customer Service", "The Help Center",
                     "Our Support Services", "Fid\u200bune Coach", "\uff26\uff49\uff44\uff55\uff4e\uff45 Coach"):
            self.assert_refused(self._copy("examples/intake-coach", name=name), "manifest.name", name)

    # "\"Grief Support Circle\" and other plain names pass"; "a support word with a topic keeps it fine".
    def test_plain_names_and_a_support_word_with_a_topic_pass(self):
        for name in ("Grief Support Circle", "First 5K Coach", "Mira, a friendly companion", "Peer support for new parents",
                     "Skin Care Coach", "Plant Care", "Service Dog Training", "Supportive Sleep Coach", "Dune Walker",
                     "Fi Dune", "Unofficially Yours", "Help with Spanish"):
            self.assert_passes(self._copy("examples/intake-coach", name=name), name)

    def test_an_experience_or_a_space_by_a_reserved_name_is_refused_its_own_name_is_not_checked(self):
        # The server's submit check: the "by" name for every kind; a Space's or experience's own name goes to a
        # person through the Space review instead.
        self.assert_refused(self._copy("examples/space/calculator", by="Fidune"), "manifest.creator.name", "experience")
        self.assert_refused(self._copy("examples/space/beelabs-space", by="Help Desk"), "manifest.creator.name", "space")
        self.assert_passes(self._copy("examples/space/calculator", name="Support Team"), "experience name")

    def test_an_id_under_ai_fidune_is_exempt_and_only_that_prefix(self):
        self.assert_passes(ROOT / "agents" / "fitness-coach", "reference agent, by Fidune reference agents")
        self.assert_passes(self._copy("examples/intake-coach", id="ai.fidune.example.intake", by="Fidune examples"),
                           "ai.fidune.*")
        for pid in ("ai.fidunefit.intake", "example.ai.fidune.intake", "ai.samlift.intake"):
            self.assert_refused(self._copy("examples/intake-coach", id=pid, by="Fidune examples"),
                                "manifest.creator.name", pid)

    def test_a_bundle_gets_the_same_verdict(self):
        b = self.tmp / "intake.bundle.json"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["bundle", str(ROOT / "examples" / "intake-coach"), "--out", str(b)]), 0)
        doc = json.loads(b.read_text(encoding="utf-8"))
        doc["manifest"]["creator"]["name"] = "Support Team"
        b.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        self.assert_refused(b, "manifest.creator.name", "bundle")

    def test_fidune_own_examples_validate(self):
        for rel in ("examples/intake-coach", *(f"examples/space/{p.name}" for p in sorted((ROOT / "examples" / "space").iterdir())
                                               if (p / "experience.json").is_file() or (p / "space.json").is_file())):
            code, _, out = validate(ROOT / rel)
            self.assertEqual(code, 0, f"{rel}: {out}")

    # The rule itself: each name with the answer of the server's check, run on these exact strings.
    CLOUD = [
        ("Fidune Fitness", True),
        ("Customer Care", True),
        ("Tech Support Line", True),
        ("The Official Walking Coach", True),
        ("F\u0456d\u00fane Coach", True),
        ("\uff26 \u0131 D U N E", True),
        ("Studio examples", False),
        ("Fidune reference agents", True),
        ("Intake Coach", False),
        ("Grief Support Circle", False),
        ("Skin Care Coach", False),
        ("Fid\u200bune Coach", True),
        ("\uff26\uff49\uff44\uff55\uff4e\uff45 Coach", True),
        ("Our Support Services", True),
        ("Help with Spanish", False),
        ("Fi Dune", False),
        ("\u1d00\u0299 Fidune", True),
        ("\u1d1b\u1d07\u1d00\u1d0d support", True),
        ("Support", True),
        ("H E L P desk", True),
        ("\U0001f175\U0001f178\U0001f173\U0001f184\U0001f17d\U0001f174", True),
        ("\u03bf\u0493ficial", False),
        ("Offi\u0441ial Coach", True),
        ("IT support", True),
        ("It Support", True),
        ("care", True),
        ("Service", True),
        ("the and", False),
        ("Help Center", True),
        ("Care\u00a0Team", True),
        ("Fidune\u00adCare", True),
        ("Fi\u115fdune", True),
        ("\u0131\u0307t support", True),
        ("Studio reference", False),
        ("FIDUNE", True),
        ("f.i.d.u.n.e", True),
        ("Help Desk 2", True),
        ("Customer  Care!!", True),
        ("\uff2f\uff26\uff26\uff29\uff23\uff29\uff21\uff2c", True),
        ("\uff33upport", True),
        ("S\u00fbpport Team", True),
        ("Fi\u0336dune", True),
    ]

    def test_the_rule_answers_as_the_cloud(self):
        from fidune_agents.names import reserved_name
        for name, want in self.CLOUD:
            self.assertEqual(reserved_name(name), want, ascii(name))


if __name__ == "__main__":
    unittest.main()
