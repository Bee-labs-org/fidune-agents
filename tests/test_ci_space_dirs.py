"""The CI validate steps select Space example packages by manifest, and nothing with a manifest slips past them (D-115,
2026-12-22). Run: python3 -m unittest tests.test_ci_space_dirs"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "space-package-dirs.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"
MANIFESTS = ("agent.json", "experience.json", "space.json", "hosted.json")


def select(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(SCRIPT), str(root)], capture_output=True, text=True, timeout=60)


class SpacePackageDirs(unittest.TestCase):
    def test_every_manifest_under_examples_space_is_selected(self):
        out = select(ROOT / "examples" / "space")
        self.assertEqual(out.returncode, 0, out.stderr)
        got = {Path(line).name for line in out.stdout.split()}
        manifests = [p for m in MANIFESTS for p in (ROOT / "examples" / "space").rglob(m)]
        self.assertTrue(manifests)
        for p in manifests:
            self.assertEqual(p.parent.parent, ROOT / "examples" / "space", p)
            self.assertIn(p.parent.name, got, p)
        self.assertEqual(got, {p.parent.name for p in manifests})
        self.assertNotIn("beelabs", got, "pilot Space content, not a package")

    def test_a_manifest_the_steps_would_miss_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "experience.json").write_text("{}", encoding="utf-8")
            self.assertEqual(select(root).returncode, 0)
            nested = root / "content" / "drafts"
            nested.mkdir(parents=True)
            (nested / "experience.json").write_text("{}", encoding="utf-8")
            out = select(root)
            self.assertEqual(out.returncode, 1)
            self.assertIn("would not be validated", out.stderr)
            (nested / "experience.json").unlink()
            (root / "space.json").write_text("{}", encoding="utf-8")
            self.assertEqual(select(root).returncode, 1)

    def test_no_package_folder_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "content").mkdir()
            self.assertEqual(select(Path(tmp)).returncode, 1)

    def test_the_workflow_uses_the_selector_and_no_bare_glob(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("examples/space/*", text)
        self.assertEqual(text.count("sh .github/scripts/space-package-dirs.sh examples/space) || exit 1"), 2)


if __name__ == "__main__":
    unittest.main()
