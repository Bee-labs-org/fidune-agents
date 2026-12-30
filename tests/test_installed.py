"""The installed checker (review A-F3, 2026-12-27): `pip install <clone>` is how creators get `fidune-agents`
(CREATORS.md "C1. Install", "A1", skills/fidune-studio/SKILL.md "Before you start"). This test builds the sdist and
the wheel from it, as `python -m build` does, installs the wheel into a new venv in a temporary folder outside the
clone, and runs, from another folder, the commands those docs give a creator on copies of a reference agent, an agent
with a form, an experience, Space records and the hosted starters, then the skill's scripts/check.sh with that
Python (the skill copied outside the clone, so the script cannot find the clone's runner).

Network: none for the package. The build calls setuptools' build backend in this Python (pyproject.toml pins
setuptools>=77,<85; CI installs it with pip, which is the only download), the venv gets pip from ensurepip, and the
wheel is installed with --no-index --no-deps. Without setuptools here the build test skips, except in CI (CI set),
where it fails. Run: python3 -m unittest discover -s tests.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from fidune_agents import (a2ui, catalogue, cli, paths, publication, report, schema_revs, skill_files, template_lint,
                           templates)

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ("pyproject.toml", "README.md", "LICENSE", "NOTICE", "fidune_agents", "spec", "templates", "skills")
STARTERS = ROOT / "skills" / "fidune-studio" / "starters"
COPIES = {"companion": ROOT / "agents" / "companion", "intake-coach": ROOT / "examples" / "intake-coach",
          **{s: STARTERS / s for s in ("tip-calculator", "room-house", "experience-quiz", "publication", "offer",
                                       "launch-kit", "personal-space", "space")},
          "morning-pages.answers.json": ROOT / "templates" / "habit-buddy" / "examples" / "morning-pages.answers.json"}
CLONE_ONLY = (["vectors", "--check"], ["parity", "--check"], ["rules", "--check"], ["catalogue", "--check"],
              ["suite"])


def _read_files() -> list[Path]:
    """Every data file the runner reads through paths.SPEC / paths.TEMPLATES."""
    out = [schema_revs.path(rev, name) for rev in schema_revs.REVISIONS for name in schema_revs.FILES]
    out += [cli.FLOOR_PENDING, cli.REVIEW_GATES, report.SCHEMA_PATH, report.SCHEMA_V2_PATH, template_lint.SCHEMA,
            publication.CHART_SPEC, a2ui.MAP_FILE, catalogue.COMPONENTS / "ui-item.schema.json"]
    out += sorted(catalogue.COMPONENTS.glob("*.schema.json"))
    out += [templates.TEMPLATES / job / "template.json" for job in templates.JOBS]
    return out


class InTheClone(unittest.TestCase):
    def test_the_clone_reads_its_own_folders(self):
        self.assertEqual(paths.SPEC, ROOT / "spec")
        self.assertEqual(paths.TEMPLATES, ROOT / "templates")
        self.assertEqual(paths.in_clone(), ROOT)
        for p in _read_files():
            self.assertTrue(p.is_file(), p)

    def test_no_module_reads_above_the_package_but_paths(self):
        # A module that joins `parent.parent` itself reads the clone and breaks installed (review A-F3); the ones
        # left are clone-only and checked by paths.need_clone (catalogue OUT, registry, skill_files).
        allowed = {"paths.py", "catalogue.py", "registry.py", "skill_files.py"}
        for f in sorted((ROOT / "fidune_agents").rglob("*.py")):
            if f.name not in allowed:
                self.assertNotIn("parent.parent", f.read_text(encoding="utf-8"), f)


def _env(home: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
    env.update(PYTHONNOUSERSITE="1", XDG_CONFIG_HOME=str(home / "config"),
               FIDUNE_AGENTS_LOCAL_BASE="http://127.0.0.1:9/test")
    return env


class Installed(unittest.TestCase):
    tmp: Path
    py: Path
    exe: Path
    run_dir: Path
    build_log: str

    @classmethod
    def setUpClass(cls):
        if subprocess.run([sys.executable, "-c", "import setuptools.build_meta"], capture_output=True).returncode:
            if os.environ.get("CI"):
                raise AssertionError("setuptools is needed to build the wheel (CI installs setuptools>=77,<85)")
            raise unittest.SkipTest("setuptools is not installed in this Python; the wheel cannot be built here")
        cls.tmp = Path(tempfile.mkdtemp(prefix="fidune-installed-"))
        try:
            cls._build_and_install()
        except BaseException:
            shutil.rmtree(cls.tmp, ignore_errors=True)
            raise

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def _build_and_install(cls):
        src = cls.tmp / "src"
        src.mkdir()
        skip = shutil.ignore_patterns("__pycache__", "*.pyc", ".*")
        for name in SOURCES:
            p = ROOT / name
            (shutil.copytree(p, src / name, ignore=skip) if p.is_dir() else shutil.copy2(p, src / name))
        dist = cls.tmp / "dist"
        logs = []

        def backend(call: str, cwd: Path) -> str:
            out = subprocess.run([sys.executable, "-c", f"from setuptools import build_meta as b; print(b.{call})"],
                                 cwd=cwd, capture_output=True, text=True, env=_env(cls.tmp))
            logs.append(out.stdout + out.stderr)
            if out.returncode:
                raise AssertionError(f"{call} failed:\n{out.stdout}\n{out.stderr}")
            return out.stdout.strip().splitlines()[-1]

        sdist = backend(f"build_sdist({str(dist)!r})", src)
        with tarfile.open(dist / sdist) as t:
            if hasattr(tarfile, "data_filter"):  # Python 3.10.12+; our own sdist either way
                t.extractall(cls.tmp / "sdist", filter="data")
            else:
                t.extractall(cls.tmp / "sdist")
        unpacked = next((cls.tmp / "sdist").iterdir())
        wheel = backend(f"build_wheel({str(dist)!r})", unpacked)
        cls.build_log = "\n".join(logs)
        venv = cls.tmp / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True)
        bindir = venv / ("Scripts" if os.name == "nt" else "bin")
        cls.py, cls.exe = bindir / "python", bindir / "fidune-agents"
        out = subprocess.run([str(cls.py), "-m", "pip", "install", "--quiet", "--no-index", "--no-deps",
                              str(dist / wheel)], capture_output=True, text=True, env=_env(cls.tmp))
        if out.returncode:
            raise AssertionError(f"pip install failed:\n{out.stdout}\n{out.stderr}")
        cls.run_dir = cls.tmp / "work"
        cls.run_dir.mkdir()
        for name, p in COPIES.items():
            (shutil.copytree(p, cls.run_dir / name) if p.is_dir() else shutil.copy2(p, cls.run_dir / name))
        shutil.copytree(ROOT / "skills" / "fidune-studio", cls.tmp / "skill-home" / "skills" / "fidune-studio")

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.exe), *args], cwd=self.run_dir, capture_output=True, text=True,
                              env=_env(self.tmp), timeout=300)

    def ok(self, *args: str) -> str:
        out = self.run_cli(*args)
        self.assertEqual(out.returncode, 0, [*args, out.stdout, out.stderr])
        self.assertNotIn("Traceback", out.stdout + out.stderr, args)
        return out.stdout

    def test_the_build_lists_every_data_folder(self):
        # setuptools warns (and copies nothing it is not told about) when a data folder is not in `packages`.
        self.assertNotIn("is absent from the `packages` configuration", self.build_log)

    def test_the_runner_is_the_installed_one(self):
        out = subprocess.run([str(self.py), "-c", "import fidune_agents, fidune_agents.paths as p; "
                              "print(fidune_agents.__file__); print(p.SPEC); print(p.in_clone())"],
                             cwd=self.run_dir, capture_output=True, text=True, env=_env(self.tmp))
        lines = out.stdout.splitlines()
        self.assertTrue(lines[0].startswith(str(self.tmp / "venv")), out)
        self.assertTrue(lines[1].endswith("_spec") and lines[1].startswith(str(self.tmp / "venv")), out)
        self.assertEqual(lines[2], "None")

    def test_every_file_the_runner_reads_is_installed(self):
        site = Path(subprocess.run([str(self.py), "-c", "import fidune_agents, os; "
                                    "print(os.path.dirname(fidune_agents.__file__))"], capture_output=True,
                                   text=True, cwd=self.run_dir, env=_env(self.tmp)).stdout.strip())
        for p in _read_files():
            for top, packaged in ((ROOT / "spec", "_spec"), (ROOT / "templates", "_templates")):
                if p.is_relative_to(top):
                    copy = site / packaged / p.relative_to(top)
                    self.assertTrue(copy.is_file(), copy)
                    self.assertEqual(copy.read_bytes(), p.read_bytes(), copy)

    def test_the_wheel_holds_no_other_code(self):
        # AG-10: the generators (tools/) and the tests are a clone's, not the package's
        import zipfile
        with zipfile.ZipFile(next((self.tmp / "dist").glob("*.whl"))) as z:
            names = z.namelist()
        code = sorted({n.rsplit("/", 1)[0] for n in names if n.endswith(".py")})
        self.assertEqual(code, ["fidune_agents", "fidune_agents/models"])
        self.assertFalse([n for n in names if n.startswith(("tools/", "tests/", "spec/", "templates/", "skills/"))])
        # The skill (3.7.0): exactly the files its SHA256SUMS lists and the list itself, although its package folder is
        # the repository's root ("." in package-dir).
        data = "fidune_agents/skill_data/"
        self.assertEqual({n[len(data):] for n in names if n.startswith(data) and not n.endswith("/")},
                         set(skill_files.files(ROOT)) | {skill_files.SUMS.as_posix()})

    def test_help(self):
        self.assertIn("validate", self.ok("--help"))

    def test_validate_each_format(self):
        out = self.ok("validate", "companion")
        self.assertIn("schema revision: 6", out)
        self.assertIn("languages: en", out)
        self.assertIn("schema revision: 2", self.ok("validate", "--strict", "--pii", "intake-coach"))  # with a form
        self.assertIn("kind=experience", self.ok("validate", "--strict", "--pii", "experience-quiz"))
        self.ok("validate", "--strict", "--pii", "publication", "offer", "launch-kit", "personal-space", "space")
        self.assertIn("OK  hosted tool", self.ok("validate", "tip-calculator/bundle"))
        self.assertIn("OK  hosted house", self.ok("validate", "room-house/bundle"))
        self.ok("validate", "--strict", "--pii", "tip-calculator/entry")

    def test_fit_test_submit(self):
        self.ok("fit", "companion")
        self.assertIn("scenarios passed", self.ok("test", "intake-coach"))
        self.assertIn("READY", self.ok("submit", "companion"))

    def test_preview_check_and_bundles(self):
        self.assertIn("PREVIEW CHECK OK", self.ok("preview", "--check", "tip-calculator/bundle", "--experience",
                                                  "tip-calculator/entry"))
        installed = self.ok("bundle", "--hosted", "tip-calculator/bundle").splitlines()[-1].split()[0]
        clone = subprocess.run([sys.executable, "-m", "fidune_agents", "bundle", "--hosted",
                                str(STARTERS / "tip-calculator" / "bundle")], cwd=ROOT, capture_output=True,
                               text=True).stdout.splitlines()[-1].split()[0]
        self.assertRegex(installed, r"^[0-9a-f]{64}$")
        self.assertEqual(installed, clone)
        self.assertIn("companion.bundle.json", self.ok("bundle", "companion", "--out", "companion.bundle.json"))

    def test_from_template(self):
        out = self.ok("from-template", "habit-buddy", "morning-pages.answers.json", "--out", "morning-pages")
        self.assertIn("FIT", out)
        self.ok("validate", "morning-pages")
        self.assertIn('"category"', self.ok("to-answers", "habit-buddy", "morning-pages"))

    def test_push_checks_locally_then_asks_for_a_login(self):
        # Up to the network: the local checks run, then no stored login (exit 3); nothing is sent.
        out = self.run_cli("push", "tip-calculator/bundle", "--env", "local")
        self.assertEqual(out.returncode, 3, [out.stdout, out.stderr])
        self.assertIn("Checked locally: tool 'Tip splitter'", out.stdout)
        self.assertIn("not logged in", out.stderr)

    def test_clone_only_commands_say_so(self):
        for cmd in CLONE_ONLY:
            out = self.run_cli(*cmd)
            self.assertEqual(out.returncode, 2, [cmd, out.stdout, out.stderr])
            self.assertIn("run it in a clone of fidune-agents", out.stderr, cmd)
            self.assertNotIn("Traceback", out.stderr, cmd)
        out = subprocess.run([str(self.py), "-m", "fidune_agents.skill_files", "sums", "--check"], cwd=self.run_dir,
                             capture_output=True, text=True, env=_env(self.tmp))
        self.assertEqual(out.returncode, 2, [out.stdout, out.stderr])
        self.assertIn("run it in a clone of fidune-agents", out.stderr)

    def test_the_skill_check_script(self):
        check = self.tmp / "skill-home" / "skills" / "fidune-studio" / "scripts" / "check.sh"
        out = subprocess.run(["sh", str(check), "--space", "space", "companion", "intake-coach", "tip-calculator",
                              "room-house", "experience-quiz", "publication", "offer", "launch-kit",
                              "personal-space"], cwd=self.run_dir, capture_output=True, text=True,
                             env={**_env(self.tmp), "PYTHON": str(self.py)}, timeout=600)
        self.assertEqual(out.returncode, 0, out.stdout[-3000:] + out.stderr[-3000:])
        self.assertIn("CHECKS PASSED", out.stdout)
        self.assertNotIn("Traceback", out.stdout + out.stderr)

    def test_skill_install_from_the_wheel_then_its_check_script(self):
        # CREATORS.md step 0 with pipx: the installed command copies the skill it ships, then the copy's check.sh finds
        # no Python with the runner on PATH and uses that command.
        skills = self.tmp / "pipx-home" / "skills"
        self.assertIn("Installed the Fidune Studio skill v", self.ok("skill", "install", "--dir", str(skills)))
        skill = skills / "fidune-studio"
        for rel in skill_files.files(ROOT):
            inside = rel.removeprefix(skill_files.SKILL.as_posix() + "/")
            self.assertEqual((skill / inside).read_bytes(), (ROOT / rel).read_bytes(), rel)
        pipx_bin = self.tmp / "pipx-bin"
        pipx_bin.mkdir()
        (pipx_bin / "fidune-agents").symlink_to(self.exe)
        (pipx_bin / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (pipx_bin / "python3").chmod(0o755)
        out = subprocess.run(["sh", str(skill / "scripts" / "check.sh"), "experience-quiz", "tip-calculator"],
                             cwd=self.run_dir, capture_output=True, text=True, timeout=600,
                             env={**_env(self.tmp), "PATH": f"{pipx_bin}:/usr/bin:/bin"})
        self.assertEqual(out.returncode, 0, out.stdout[-3000:] + out.stderr[-3000:])
        self.assertIn("CHECKS PASSED", out.stdout)

    def test_a_missing_floor_list_refuses_submit(self):
        # An unread spec/floor-pending.json is not an empty one: submit refuses (it passed before, review A-F3).
        site = Path(subprocess.run([str(self.py), "-c", "import fidune_agents.paths as p; print(p.SPEC)"],
                                   capture_output=True, text=True, cwd=self.run_dir, env=_env(self.tmp)).stdout.strip())
        f = site / "floor-pending.json"
        moved = f.with_name("floor-pending.json.moved")
        f.rename(moved)
        try:
            out = self.run_cli("submit", "companion")
        finally:
            moved.rename(f)
        self.assertEqual(out.returncode, 1, [out.stdout, out.stderr])
        self.assertIn("[W2-04.floor]", out.stdout)
        self.assertRegex(out.stdout, re.compile(r"floor-pending\.json could not be read"))


if __name__ == "__main__":
    unittest.main()
