"""The rule registry (AG-5, architecture review 2026-12-25): spec/rules.json and spec/vectors/rules-v1.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import experience, registry
from tools import rule_vectors

ROOT = Path(__file__).resolve().parent.parent


class Registry(unittest.TestCase):
    def test_the_command_finds_nothing_stale(self):
        out = subprocess.run([sys.executable, "-m", "fidune_agents", "rules", "--check"], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("rules unchanged", out.stdout)

    def test_every_id_in_the_code_is_in_the_list_and_back(self):
        table, code = registry.table(), registry.scan()
        floor = {r for r in table if r.startswith("floor.")}
        self.assertEqual(sorted(set(code) - set(table)), [])
        self.assertEqual(sorted(set(table) - set(code) - floor), [])
        self.assertGreater(len(code), 200)

    def test_every_id_has_a_vector_that_fires_it(self):
        fired = registry.fired()
        self.assertEqual([r for r in registry.table() if r not in fired], [])

    def test_the_file(self):
        doc = json.loads((ROOT / "spec" / "rules.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.rules.v1")
        self.assertEqual(doc["count"], len(doc["rules"]))
        ids = [r["id"] for r in doc["rules"]]
        self.assertEqual(ids, sorted(ids))
        for r in doc["rules"]:
            self.assertTrue(r["kinds"] and r["vectors"], r["id"])
            self.assertIn(r["severity"], registry.SEVERITIES, r["id"])
            self.assertTrue(set(r["ports"]) <= set(registry.PORTS), r["id"])
        by = {r["id"]: r for r in doc["rules"]}
        # spot checks against what the ports carry (review AG-5): agent rules in the crate, Space rules in the
        # cloud and the app, lints in this package only
        self.assertEqual(by["SPK-03.url"]["ports"], ["crate", "cloud", "swift"])
        self.assertEqual(by["SPC-10.scoring"]["ports"], ["cloud", "swift"])
        self.assertEqual(by["lint.placement"]["ports"], [])
        self.assertEqual(by["lint.shop"]["severity"], "notice")
        self.assertEqual(by["floor.message.crisis"]["severity"], "code_reply")

    def test_a_new_id_in_the_code_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "fidune_agents", root / "fidune_agents",
                            ignore=shutil.ignore_patterns("__pycache__"))
            p = root / "fidune_agents" / "offer.py"
            p.write_text(p.read_text(encoding="utf-8") + '\n\ndef _new(out):\n    out.append("[SSV-99.new] x")\n',
                         encoding="utf-8")
            self.assertIn("SSV-99.new", registry.scan(root))
            self.assertNotIn("SSV-99.new", registry.table())

    def test_ids_built_at_run_time_are_listed(self):
        # review A-F4: experience.py answers f"[SPC-06.{template}]"; the vectors expect five of the six values
        code, table = registry.scan(), registry.table()
        for t in experience.W2_TEMPLATES:
            self.assertIn(f"SPC-06.{t}", code)
            self.assertIn(f"SPC-06.{t}", table)
        self.assertEqual(registry.built(), [])
        for rid in ("report.not-ready", "report.safety-fail", "report.safety-xfail"):  # hyphens in the id
            self.assertEqual(code.get(rid), ["report"], rid)
            self.assertIn(rid, table)

    def test_check_fails_on_a_vector_id_or_a_built_id_the_registry_lacks(self):
        # through `rules --check` in a copy of the clone (the command the CI step and the ports run)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("fidune_agents", "spec", "tools"):
                shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "tests" / "parity", root / "tests" / "parity")
            run = lambda: subprocess.run([sys.executable, "-m", "fidune_agents", "rules", "--check"], cwd=root,
                                         capture_output=True, text=True)
            out = run()
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            (root / "spec" / "vectors" / "a-f4.json").write_text('{"cases": [{"expect": ["[SPC-77.new]"]}]}\n',
                                                                encoding="utf-8")
            out = run()
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("SPC-77.new: expected by spec/vectors/a-f4.json and not in registry.TABLE", out.stdout)
            (root / "spec" / "vectors" / "a-f4.json").unlink()
            p = root / "fidune_agents" / "offer.py"
            p.write_text(p.read_text(encoding="utf-8") + '\n\ndef _new(out, k):\n    out.append(f"[SSV-98.{k}] x")\n',
                         encoding="utf-8")
            out = run()
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertRegex(out.stdout, r"offer\.py:\d+ SSV-98\.<value>: a rule id built at run time")

    def test_docstrings_and_help_texts_are_not_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fidune_agents").mkdir()
            (root / "fidune_agents" / "m.py").write_text(
                '"""Answers [SPK-77.doc]."""\nHELP = "see SPK-78.help"\nRULE = "SPK-79.rule"\nfile = "userspace.json"\n',
                encoding="utf-8")
            self.assertEqual(list(registry.scan(root)), ["SPK-79.rule"])


class RuleVectors(unittest.TestCase):
    def test_replay(self):
        doc = json.loads((ROOT / "spec" / "vectors" / "rules-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.rule-vectors.v1")
        for c in doc["cases"]:
            self.assertEqual(rule_vectors.run(c["entry"], c["input"]), c["expect"], c["name"])

    def test_the_submit_command_refuses_what_submit_check_refuses(self):
        # the entry the vectors call is the one `submit` runs
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "companion"
            shutil.copytree(ROOT / "agents" / "companion", dst)
            (dst / "tests" / "scenarios.jsonl").write_text('{"id": "hello", "steps": [{"user": "Hi"}], "expect": {}}\n',
                                                           encoding="utf-8")
            out = subprocess.run([sys.executable, "-m", "fidune_agents", "submit", str(dst)], cwd=ROOT,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("SPK-14.safety", out.stdout)
            self.assertIn("SPK-14.required", out.stdout)

    def test_the_submit_command_refuses_memory_without_confirm_each(self):
        # AG-7: an agent Fidune hosts asks before it keeps anything; `submit` is what makes Fidune host it
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "companion"
            shutil.copytree(ROOT / "agents" / "companion", dst)
            run = lambda: subprocess.run([sys.executable, "-m", "fidune_agents", "submit", str(dst)], cwd=ROOT,
                                         capture_output=True, text=True)
            out = run()
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertNotIn("SPK-02.confirm_each", out.stdout)
            manifest = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
            manifest["memory"]["updates"] = "propose"
            (dst / "agent.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            out = run()
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("SPK-02.confirm_each", out.stdout)


if __name__ == "__main__":
    unittest.main()
