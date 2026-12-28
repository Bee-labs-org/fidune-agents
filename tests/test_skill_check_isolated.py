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
        self.dir = Path(tempfile.mkdtemp()).resolve()  # macOS: /var is a link, and a relative path counts from the real one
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


class NotAClone(unittest.TestCase):
    """Audit13 B6: the skill installed into a creator's project (`fidune-agents skill install --dir <project>/skills`)
    whose own `fidune_agents/` folder sits three levels above scripts/: check.sh does not take it for a clone."""

    def setUp(self):
        self.project = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.project, True)
        (self.project / "fidune_agents").mkdir()
        (self.project / "fidune_agents" / "__init__.py").write_text(f"print('{MARK}')\nraise SystemExit(3)\n")
        (self.project / "fidune_agents" / "__main__.py").write_text(f"print('{MARK}')\nraise SystemExit(3)\n")
        (self.project / "pyproject.toml").write_text('[project]\nname = "my-space"\n')
        r = subprocess.run([shutil.which("python3") or "python3", "-m", "fidune_agents", "skill", "install", "--dir",
                            str(self.project / "skills")], capture_output=True, text=True, cwd=ROOT, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        shutil.copytree(SKILL / "starters" / "personal-space", self.project / "personal-space")

    def test_a_creators_fidune_agents_folder_does_not_run(self):
        check = self.project / "skills" / "fidune-studio" / "scripts" / "check.sh"
        # the real runner comes from this clone on PYTHONPATH, as an installed one would come from site-packages
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        r = subprocess.run(["sh", str(check), "personal-space"], capture_output=True, text=True, cwd=self.project,
                           timeout=300, env=env)
        self.assertNotIn(MARK, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CHECKS PASSED", r.stdout)

    def test_the_name_counts_in_the_project_table_only(self):
        """Audit14 C2: a package source of the creator's project may be called fidune-agents too."""
        (self.project / "pyproject.toml").write_text(
            '[[tool.poetry.source]]\nname = "fidune-agents"\n\n[project]\nname = "my-space"\n\n[tool.x]\nname = "fidune-agents"\n')
        self.test_a_creators_fidune_agents_folder_does_not_run()

    def test_a_clone_is_still_a_clone(self):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        r = subprocess.run(["sh", str(CHECK), str(SKILL / "starters" / "personal-space")], capture_output=True,
                           text=True, cwd=self.project, timeout=300, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CHECKS PASSED", r.stdout)


if __name__ == "__main__":
    unittest.main()
