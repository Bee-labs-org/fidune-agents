"""STD-10 (STQ-13): `validate NEW --content-release-of OLD` refuses a content release that changes permissions, tools
or behaviour. Every case goes through the command line (cli.main), on copies of the real reference agents."""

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

    def release(self, src: Path = RUNNING) -> tuple[Path, Path]:
        old, new = self.copy(src, "old"), self.copy(src, "new")
        self.edit(new, lambda m: m.update(version="1.0.9"))
        return old, new


class ContentRelease(_Copies):
    def test_new_program_week_knowledge_and_content_update_pass(self):
        old, new = self.release()
        prog = new / "programs" / "first-5k.json"
        doc = json.loads(prog.read_text(encoding="utf-8"))
        doc["title"] = doc["title"] + " (January)"
        prog.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        with open(new / "knowledge" / "running-basics.md", "a", encoding="utf-8") as fh:
            fh.write("\nA seasonal note: run early on hot days.\n")
        (new / "updates").mkdir()
        (new / "updates" / "january.md").write_text("January: three easy runs a week.\n", encoding="utf-8")
        self.edit(new, lambda m: m.setdefault("updates", []).append(
            {"id": "january", "kind": "content", "effective": "2027-01-01", "summary": "January plan",
             "file": "updates/january.md"}))
        self.edit(new, lambda m: m["license"].update(notes=m["license"]["notes"] + " Updated for January."))
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 0, out)
        self.assertIn("OK  ai.fidune.reference.running-coach 1.0.9", out)

    def test_instructions_change_is_refused(self):
        old, new = self.release()
        with open(new / "instructions.md", "a", encoding="utf-8") as fh:
            fh.write("\nPush them to run every day.\n")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1)
        self.assertIn("[STD-10.content_release]", out)
        self.assertIn("instructions.md#", out)
        self.assertIn("CPK-02", out)

    def test_permission_tool_and_behaviour_fields_are_refused(self):
        cases = {
            "/requested_capabilities": lambda m: m["requested_capabilities"].remove("card.show"),
            "/safety": lambda m: m["safety"].setdefault("rules", []).append("Never mention rest days."),
            "/creator_contact": lambda m: m["creator_contact"]["shareable_fields"].pop(),
            "/ui": lambda m: m["ui"]["starters"].append("Run now?"),
            "/name": lambda m: m.update(name="Fast 5K Coach"),
            "/tools": lambda m: m.update(tools={"files": {"max_files": 1}}),
        }
        for pointer, change in cases.items():
            with self.subTest(pointer=pointer):
                old, new = self.release()
                self.edit(new, change)
                code, out = validate(str(new), "--content-release-of", str(old))
                self.assertEqual(code, 1, out)
                self.assertIn("[STD-10.content_release]", out)
                self.assertIn(pointer, out)
                shutil.rmtree(old)
                shutil.rmtree(new)

    def test_behaviour_or_permission_update_is_refused(self):
        for kind, extra in (("behavior", {}), ("permission", {"adds_capabilities": ["memory.propose"]})):
            with self.subTest(kind=kind):
                old, new = self.release()
                self.edit(new, lambda m: m.setdefault("updates", []).append(
                    {"id": "feb", "kind": kind, "effective": "2027-02-01", "summary": "February", "text": "Be firmer.",
                     **extra}))
                code, out = validate(str(new), "--content-release-of", str(old))
                self.assertEqual(code, 1, out)
                self.assertIn("/updates", out)
                shutil.rmtree(old)
                shutil.rmtree(new)

    def test_editing_a_file_a_behaviour_update_names_is_refused(self):
        old, new = self.copy(RUNNING, "old"), self.copy(RUNNING, "new")
        for pkg in (old, new):
            (pkg / "updates").mkdir()
            (pkg / "updates" / "tone.md").write_text("Speak gently.\n", encoding="utf-8")
            self.edit(pkg, lambda m: m.setdefault("updates", []).append(
                {"id": "tone", "kind": "behavior", "effective": "2027-01-01", "summary": "Tone", "file": "updates/tone.md"}))
        self.edit(new, lambda m: m.update(version="1.0.9"))
        (new / "updates" / "tone.md").write_text("Speak firmly.\n", encoding="utf-8")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1, out)
        self.assertIn("updates/tone.md#", out)

    def test_same_or_lower_version_and_other_id_are_refused(self):
        old, new = self.copy(RUNNING, "old"), self.copy(RUNNING, "new")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1)
        self.assertIn("[STD-10.release] a content release raises the version", out)
        self.edit(new, lambda m: m.update(version="1.0.9", id="ai.fidune.reference.other-coach"))
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1)
        self.assertIn("[STD-10.release] a content release keeps the id", out)

    def test_instructions_file_also_named_as_knowledge_is_behaviour(self):
        old, new = self.copy(RUNNING, "old"), self.copy(RUNNING, "new")
        for pkg in (old, new):
            self.edit(pkg, lambda m: m["knowledge"].append(
                {"id": "how-i-coach", "title": "How I coach", "file": "instructions.md", "redistributable": True}))
        self.edit(new, lambda m: m.update(version="1.0.9"))
        with open(new / "instructions.md", "a", encoding="utf-8") as fh:
            fh.write("\nSkip the warm-up.\n")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1, out)
        self.assertIn("instructions.md#", out)

    def test_one_file_package(self):
        src = json.loads((ROOT / "examples" / "one-file-agent.json").read_text(encoding="utf-8"))
        old, new = self.tmp / "old.json", self.tmp / "new.json"
        old.write_text(json.dumps(src), encoding="utf-8")
        bumped = dict(src, version="9.0.0")
        new.write_text(json.dumps(bumped), encoding="utf-8")
        self.assertEqual(validate(str(new), "--content-release-of", str(old))[0], 0)
        key = "instructions" if "instructions" in src else "summary"
        new.write_text(json.dumps(dict(bumped, **{key: src[key] + " Be strict."})), encoding="utf-8")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1, out)
        self.assertIn(f"/{key}", out)

    def test_unnamed_file_is_not_behaviour(self):
        old, new = self.release()
        (new / "NOTES.txt").write_text("Draft ideas for March.\n", encoding="utf-8")
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 0, out)

    def test_previous_release_must_be_a_valid_agent_package(self):
        old, new = self.release()
        (old / "instructions.md").unlink()
        code, out = validate(str(new), "--content-release-of", str(old))
        self.assertEqual(code, 1)
        self.assertIn("[STD-10.release] the previous release", out)

    def test_experience_is_refused(self):
        exp = ROOT / "skills" / "fidune-studio" / "starters" / "experience-quiz"
        code, out = validate(str(exp), "--content-release-of", str(RUNNING))
        self.assertEqual(code, 1)
        self.assertIn("[STD-10.release]", out)


if __name__ == "__main__":
    unittest.main()
