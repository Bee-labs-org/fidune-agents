"""P5 (audit8, 2026-12-28): a file field with U+0000 or another C0 control in it is refused as SPK-05.file by validate,
fit, submit and bundle, never a traceback. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from fidune_agents import cli, package

ROOT = Path(__file__).resolve().parent.parent
FITNESS = ROOT / "agents" / "fitness-coach"


def _run(argv: list[str]) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as e:  # argparse or a command's own exit
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue() + err.getvalue()


class ControlInPath(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _package(self, field: str, value: str) -> Path:
        root = self.tmp / "pkg"
        shutil.copytree(FITNESS, root)
        m = json.loads((root / "agent.json").read_text(encoding="utf-8"))
        if field == "instructions_file":
            m["instructions_file"] = value
        elif field == "knowledge":
            m["knowledge"][0]["file"] = value
        else:
            m["programs"][0]["file"] = value
        (root / "agent.json").write_text(json.dumps(m), encoding="utf-8")
        return root

    def test_every_command_refuses_a_control_in_each_file_field(self):
        for field in ("instructions_file", "knowledge", "programs"):
            for ch in ("\x00", "\x01", "\x1f", "\x7f"):
                root = self._package(field, f"bad{ch}.md")
                for argv in (["validate", str(root)], ["fit", str(root)], ["submit", str(root)],
                             ["bundle", str(root), "--out", str(self.tmp / "out.bundle.json")]):
                    code, text = _run(argv)
                    self.assertNotEqual(code, 0, (field, repr(ch), argv[0], text))
                    self.assertIn("[SPK-05.file]", text, (field, repr(ch), argv[0], text))
                    self.assertIn("holds a control character", text, (field, repr(ch), argv[0], text))
                    self.assertNotIn("Traceback", text)
                shutil.rmtree(root)

    def test_load_names_the_field_and_escapes_it(self):
        root = self._package("instructions_file", "instr\x00uctions.md")
        with self.assertRaises(package.PackageError) as e:
            package.load(root)
        self.assertIn("[SPK-05.file] file 'instr\\x00uctions.md' holds a control character", e.exception.errors)

    def test_a_bundle_file_name_with_a_control(self):
        root = self._package("knowledge", "knowledge/training-basics.md")
        code, text = _run(["bundle", str(root), "--out", str(self.tmp / "ok.bundle.json")])
        self.assertEqual(code, 0, text)
        doc = json.loads((self.tmp / "ok.bundle.json").read_text(encoding="utf-8"))
        doc["manifest"]["knowledge"][0]["file"] = "knowledge/x\x00.md"
        doc["files"]["knowledge/x\x00.md"] = "text"
        bad = self.tmp / "bad.bundle.json"
        bad.write_text(json.dumps(doc), encoding="utf-8")
        code, text = _run(["validate", str(bad)])
        self.assertNotEqual(code, 0, text)
        self.assertIn("[SPK-05.file]", text)
        self.assertNotIn("Traceback", text)

    def test_an_ordinary_path_still_loads(self):
        package.load(self._package("instructions_file", "instructions.md"))


if __name__ == "__main__":
    unittest.main()
