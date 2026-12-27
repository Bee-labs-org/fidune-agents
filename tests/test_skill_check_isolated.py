"""The skill's scripts/check.sh runs Python from the skill's own folder (AG-9, architecture review 2026-12-25): a
module-named file in the creator's folder never runs. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
CHECK = SKILL / "scripts" / "check.sh"
MARK = "SHADOW-RAN"


class CheckShIsolated(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        # What a creator's folder might hold, by accident or not: files named like the modules Python imports.
        (self.dir / "fidune_agents").mkdir()
        (self.dir / "fidune_agents" / "__init__.py").write_text(f"print('{MARK}')\nraise SystemExit(3)\n")
        (self.dir / "fidune_agents" / "__main__.py").write_text(f"print('{MARK}')\nraise SystemExit(3)\n")
        (self.dir / "json.py").write_text(f"print('{MARK}')\nraise SystemExit(3)\n")
        shutil.copytree(SKILL / "starters" / "personal-space", self.dir / "personal-space")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_check(self, *items: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", str(CHECK), *items], capture_output=True, text=True, cwd=self.dir, timeout=300,
                              env=env)

    def test_a_relative_item_from_the_creators_folder(self):
        r = self.run_check("personal-space")
        self.assertNotIn(MARK, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CHECKS PASSED", r.stdout)
        self.assertIn(str(self.dir / "personal-space"), r.stdout)

    def test_a_relative_space_and_python(self):
        python = shutil.which("python3")
        rel = os.path.relpath(python, self.dir)
        r = self.run_check("personal-space", env={**os.environ, "PYTHON": rel})
        self.assertNotIn(MARK, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_refusal_is_still_a_refusal(self):
        bad = self.dir / "bad.json"
        bad.write_text('{"format": "fidune.userspace.v1"}')
        r = self.run_check("bad.json")
        self.assertNotIn(MARK, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("CHECKS FAILED", r.stdout)


if __name__ == "__main__":
    unittest.main()
