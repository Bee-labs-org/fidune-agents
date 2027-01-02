"""Spec 141-ip AC02 (BRD-STU SNX-01, SUI-01): component data in a package holds no HTML, script or other markup.
The data the native components draw (programs, exercises, recipes, forms) is refused at validation with
`SPK-03.markup`, the same id the Rust crate answers (tests/parity invalid bundles).
A URL there is SPK-03.url as before; a web view is SNX-01 (unknown component) and a downloaded view field is
SPK-02.schema. Run: python3 -m unittest tests.test_component_markup"""

from __future__ import annotations

import io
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


class MarkupInComponentData(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _copy(self, agent: str) -> Path:
        d = Path(tempfile.mkdtemp(dir=self.tmp)) / agent.replace("/", "-")
        shutil.copytree(ROOT / agent, d)
        return d

    def _swap(self, f: Path, old: str, new: str) -> None:
        t = f.read_text(encoding="utf-8")
        self.assertEqual(t.count(old), 1, old)
        f.write_text(t.replace(old, new), encoding="utf-8")

    def test_a_script_in_a_program_session_title_is_refused_and_named(self):
        d = self._copy("agents/fitness-coach")
        self._swap(d / "programs" / "everyday-strength.json", '{"id": "w1-a", "title": "Full body A"',
                   '{"id": "w1-a", "title": "<script>alert(1)</script>"')
        code, ids, out = validate(d)
        self.assertEqual(code, 1, out)
        self.assertIn(("SPK-03.markup", "programs/everyday-strength.json.weeks[0].sessions[0].title"), ids, out)

    def test_tags_in_exercises_and_recipes_are_refused(self):
        for agent, rel, old, new in (
                ("agents/fitness-coach", "content/exercises.json", '"name": "March in place"',
                 '"name": "<div>Rest</div>"'),
                ("agents/fitness-coach", "content/exercises.json", '"name": "March in place"',
                 '"name": "<b>Squat</b>"'),
                ("agents/diet-coach", "content/recipes.json", '"title": "Chickpea and spinach curry"',
                 '"title": "Chickpea &amp; spinach"'),
                ("agents/fitness-coach", "content/exercises.json", '"name": "March in place"',
                 '"name": "< iframe src=x>"'),
                # A hidden mark between < and the tag name: either text view finds it (spec/surface.md).
                ("agents/fitness-coach", "content/exercises.json", '"name": "March in place"',
                 '"name": "<\\u200bimg src=x>"')):
            with self.subTest(new=new):
                d = self._copy(agent)
                self._swap(d / rel, old, new)
                code, ids, out = validate(d)
                self.assertEqual(code, 1, out)
                self.assertEqual([i for i, _ in ids], ["SPK-03.markup"], out)
                self.assertTrue(ids[0][1].startswith(rel), out)

    def test_a_form_label_with_markup_is_refused(self):
        d = self._copy("examples/intake-coach")
        t = (d / "content" / "forms.json").read_text(encoding="utf-8")
        m = re.search(r'"label": "([^"]+)"', t)
        self._swap(d / "content" / "forms.json", m.group(0), '"label": "<i>Age</i>"')
        code, ids, out = validate(d)
        self.assertEqual(code, 1, out)
        self.assertIn("SPK-03.markup", [i for i, _ in ids], out)

    def test_plain_text_with_signs_passes(self):
        """TC045: fixed text passes again; a lone < or & that starts no tag or entity is plain text."""
        d = self._copy("agents/fitness-coach")
        self._swap(d / "programs" / "everyday-strength.json", '{"id": "w1-a", "title": "Full body A"',
                   '{"id": "w1-a", "title": "Squat 3 × 8, rest < 2 min & breathe"')
        code, ids, out = validate(d)
        self.assertEqual((code, ids), (0, []), out)

    def test_every_reference_agent_and_example_still_passes(self):
        for agent in ("agents/fitness-coach", "agents/diet-coach", "examples/intake-coach", "agents/running-coach",
                      "agents/pilates-coach", "agents/meal-prep-coach", "agents/interview-coach"):
            with self.subTest(agent=agent):
                code, ids, out = validate(ROOT / agent)
                self.assertEqual((code, ids), (0, []), out)


if __name__ == "__main__":
    unittest.main()
