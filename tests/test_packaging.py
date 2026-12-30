"""Packaging and naming (AG-10, architecture review 2026-12-25): generators outside the package, the package's own
fingerprint, the default plane. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

from fidune_agents import cli, package, remote

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Generators(unittest.TestCase):
    def test_no_generator_ships_in_the_package(self):
        names = {p.name for p in (ROOT / "fidune_agents").glob("*.py")}
        self.assertFalse({n for n in names if n.endswith("_vectors.py")} | ({"vectors.py", "parity.py"} & names))
        self.assertTrue((ROOT / "tools" / "vectors.py").is_file())
        self.assertTrue((ROOT / "tools" / "parity.py").is_file())

    def test_the_wheel_lists_only_the_package(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        m = re.search(r'^packages = \[(.*?)\]$', text, re.M | re.S)
        listed = [x.strip().strip('"') for x in m.group(1).split(",")]
        # Code: the package and its models. The rest are the data folders mapped from spec/ and templates/ (review
        # A-F3, fidune_agents/paths.py) and the skill's files (fidune_agents.skill_data, `skill install`);
        # tests/test_installed.py checks the built wheel holds no other code.
        data = ("fidune_agents._spec", "fidune_agents._templates", "fidune_agents.skill_data")
        self.assertEqual([p for p in listed if not p.startswith(data)], ["fidune_agents", "fidune_agents.models"])

    def test_the_commands_ci_and_the_ports_call_still_work(self):
        for cmd in (["vectors", "--check"], ["parity", "--check"], ["rules", "--check"]):
            out = checks_once.command(*cmd)
            self.assertEqual(out.returncode, 0, cmd + [out.stdout, out.stderr])

    def test_without_tools_the_command_says_so(self):
        with self.assertRaises(SystemExit) as e:
            cli._tool("no_such_generator")
        self.assertEqual(e.exception.code, 2)


class Fingerprint(unittest.TestCase):
    def test_a_package_has_a_fingerprint_not_a_digest(self):
        pkg = package.load(ROOT / "agents" / "companion")
        self.assertRegex(pkg.fingerprint, r"^[0-9a-f]{16}$")
        self.assertFalse(hasattr(pkg, "digest"))

    def test_validate_and_submit_print_it_by_that_name(self):
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "validate", "agents/companion"], cwd=ROOT,
                             capture_output=True, text=True).stdout
        self.assertIn("fingerprint: ", out)
        self.assertNotIn("digest", out)


class DefaultPlane(unittest.TestCase):
    def test_the_default_is_the_plane_creators_md_describes(self):
        self.assertEqual(remote.DEFAULT_CREATOR_ENV, "alpha")
        self.assertEqual(remote.DEFAULT_ENV, remote.DEFAULT_CREATOR_ENV)
        self.assertIn("Without `--env`, a command uses the environment you last logged in to, and alpha when you haven't "
                      "logged in yet", (ROOT / "CREATORS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
