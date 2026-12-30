"""Phase 20 (W5-01a) materials structuring: materials.py, its vectors and `import-material`. Literal expectations."""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from fidune_agents import cli, materials as M, package as pkgmod, passages, rules
from tools import materials_vectors as MV, vectors
from fidune_agents.materials import MergeError, merge_into, structure, structure_bytes

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "materials-v1.json"
AGENT = ROOT / "agents" / "interview-coach"
# Under rev 4, SCR-15.source: once a package has materials, every knowledge entry names its source. interview-coach's
# written entries have none, so an import into it is refused; the import paths run against phase 19's sourced sample.
SOURCED = ROOT / "templates" / "ask-my-expertise" / "examples" / "materials"
SHA = "ab" * 32
RIGHTS = {"owner": "The creator", "licence": "own"}
REV4 = "materials" in json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text())["properties"]


def sample_pdf(n: int = 40) -> list[str]:
    """A 40-page course: running header and page-number footer, a chapter heading every 10 pages."""
    pages = []
    for p in range(1, n + 1):
        head = f"Chapter {p // 10 + 1}\n" if p % 10 == 1 else ""
        body = f"Lesson text for page {p}. " * 20
        pages.append(f"Strength Basics, a course\n{head}{body.strip()}\n{p}")
    return pages


class Vectors(unittest.TestCase):
    def test_file_is_current(self):
        self.assertEqual(VECTORS.read_bytes(), vectors._dump(MV.doc(), ascii_only=True))
        line = f"  materials-v1.json\n"
        sums = (ROOT / "spec" / "vectors" / "SHA256SUMS").read_text()
        import hashlib
        self.assertIn(hashlib.sha256(VECTORS.read_bytes()).hexdigest() + line, sums)

    def test_replay_like_the_twin(self):
        doc = json.loads(VECTORS.read_text())
        self.assertEqual(doc["format"], "fidune.materials-vectors.v1")
        self.assertGreaterEqual(len(doc["cases"]), 60)
        kinds = {c["kind"] for c in doc["cases"]}
        self.assertEqual(kinds, set(M.KINDS))
        for c in doc["cases"]:
            with self.subTest(c["name"]):
                inp = c["input"]
                if "data_hex" in inp:
                    got = structure_bytes(c["kind"], bytes.fromhex(inp["data_hex"]), c["material_id"], c["title"],
                                          c.get("taken", []))
                else:
                    if "repeat" in inp:
                        r = inp["repeat"]
                        data = [r["unit"]] * r["times"] if c["kind"] == "pdf" else r["unit"] * r["times"]
                    else:
                        data = inp["data"]
                    got = structure(c["kind"], data, c["material_id"], c["title"], c.get("taken", []))
                if c.get("compare") == "flags":
                    self.assertEqual(got["flags"], c["expect"]["flags"])
                    self.assertEqual(got["material"], c["expect"]["material"])
                    self.assertEqual(len(got["entries"]), c["entry_count"])
                else:
                    self.assertEqual(got, c["expect"])

    def test_constants_frozen(self):
        doc = json.loads(VECTORS.read_text())
        self.assertEqual(doc["constants"], {"MAX_BYTES": 2097152, "MAX_PAGES": 500, "MAX_ENTRIES": 200,
                                            "MAX_FLAGS": 100, "ENTRY_CHARS": 2400, "CUE_WINDOW": 120,
                                            "TITLE_MAX": 120, "SECTION_MAX": 80, "HEADING_MAX": 80,
                                            "REPEAT_MIN_PAGES": 3, "REPEAT_SHARE": [3, 5]})


class Structure(unittest.TestCase):
    def test_bad_arguments_raise(self):
        with self.assertRaises(ValueError):
            structure("video", "x", "m", "T")
        for mid in ("", "Bad", "-a", "a_b", "a" * 41, 3):
            with self.assertRaises(ValueError, msg=mid):
                structure("text", "x", mid, "T")
        with self.assertRaises(ValueError):
            structure("pdf", "one page", "m", "T")
        with self.assertRaises(ValueError):
            structure("pdf", ["a", 1], "m", "T")
        with self.assertRaises(ValueError):
            structure("text", b"x", "m", "T")
        with self.assertRaises(ValueError):
            structure("text", "x", "m", None)
        with self.assertRaises(ValueError):
            structure_bytes("pdf", b"%PDF-1.7", "m", "T")
        with self.assertRaises(ValueError):
            structure_bytes("text", "x", "m", "T")
        self.assertEqual(len(structure("text", "x", "a" * 40, "T")["entries"]), 1)

    def test_heading_like(self):
        for line in ("Chapter 3", "LESSON 2: Squats", "Appendix A.", "2.1 Methods", "10. Rest", "# Two",
                     "PART TWO", "BÀI MỘT"):
            self.assertTrue(M.heading_like(line), line)
        for line in ("", "Chapter two", "Part of it", "2 apples", "OK then.", "Abc", "X" * 81, "#Two", "Chapters 1"):
            self.assertFalse(M.heading_like(line), line)

    def test_timestamps(self):
        self.assertEqual(M._timing("00:00:01.000 --> 00:00:02.500"), (1.0, 2.5))
        self.assertEqual(M._timing("01:00.000 --> 01:01,000 line:0"), (60.0, 61.0))
        self.assertEqual(M._timing("100:00:00.000 --> 100:00:01.000"), None)  # past a day
        for bad in ("00:00:01.000 -> 00:00:02.000", "0:0:1.000 --> 0:0:2.000", "00:00:01 --> 00:00:02",
                    "00:00:02.000 --> 00:00:01.000", "aa:00:01.000 --> 00:00:02.000", "--> 00:00:02.000"):
            self.assertIsNone(M._timing(bad), bad)

    def test_review_required_and_no_original_bytes(self):
        data = "tip,detail\nA,B\n".encode()
        for res in (structure_bytes("sheet", data, "m", "T"), structure_bytes("sheet", b"\xff", "m", "T"),
                    structure("pdf", ["a"], "m", "T")):
            self.assertIs(res["review_required"], True)
            self.assertEqual(set(res), {"material", "entries", "flags", "review_required"})
            self.assertNotIn("sha256", res["material"])
            self.assertTrue(all(isinstance(v, (str, int)) for e in res["entries"] for v in e["source"].values()))
            json.dumps(res)  # plain JSON: no bytes anywhere

    def test_forty_page_pdf(self):
        res = structure("pdf", sample_pdf(), "strength", "Strength Basics")
        self.assertEqual(res["flags"], [{"code": "materials.repeated", "where": 0}])
        entries = res["entries"]
        self.assertLessEqual(len(entries), 40)
        self.assertGreaterEqual(len(entries), 4)  # four chapters
        pages = []
        for e in entries:
            src = e["source"]
            want = f"Strength Basics, p. {src['page']}" + (f"\u2013{src['to']}" if "to" in src else "")
            self.assertEqual(e["title"], want)
            self.assertLessEqual(len(e["text"]), M.ENTRY_CHARS)
            self.assertNotIn("Strength Basics, a course", e["text"])
            pages += list(range(src["page"], src.get("to", src["page"]) + 1))
        self.assertEqual(pages, list(range(1, 41)))
        self.assertEqual([e["source"]["page"] for e in entries if e["text"].startswith("Chapter")], [1, 11, 21, 31])
        self.assertEqual([e["id"] for e in entries][:2], ["strength-001", "strength-002"])

    def test_entries_meet_package_text_rules(self):
        text = "Intro https://x.example\n\u0007ctrl \u202eflip www.example.org\n# Two\nB\u0000."
        for kind, data in (("text", text), ("pdf", [text]), ("captions", "00:00:01.000 --> 00:00:02.000\n" + text),
                           ("sheet", "a,b\n\"" + text.replace('"', "") + "\",x\n")):
            res = structure(kind, data, "m", "T")
            self.assertTrue(res["entries"], kind)
            for e in res["entries"]:
                errors: list[str] = []
                rules.text_rules(e["text"], e["id"], errors, False)
                self.assertEqual(errors, [], (kind, e))
                self.assertFalse(re.search(r"[\u202a-\u202e\u2066-\u2069]", e["text"] + e["title"]))

    def test_passages_inherit_entry_ids(self):
        res = structure("text", "# One\n" + "Sentence here. " * 80 + "\n# Two\nB.", "m", "T")
        pkg = type("P", (), {"knowledge": [{"id": e["id"], "title": e["title"], "text": e["text"]}
                                           for e in res["entries"]]})()
        ids = [p["id"] for p in passages.split(pkg)]
        self.assertEqual(ids[0], "m-001#1")
        self.assertIn("m-001#2", ids)
        self.assertEqual(ids[-1], "m-002#1")

    def test_adversarial_two_mib_is_linear(self):
        # No regex with catastrophic backtracking: the worst single-line inputs at the size limit stay fast.
        for kind, data in (("captions", "<" * (M.MAX_BYTES - 1)), ("text", "# " + "#" * (M.MAX_BYTES - 3))):
            t = time.monotonic()
            res = structure(kind, data, "m", "T")
            self.assertLess(time.monotonic() - t, 20, kind)
            self.assertIs(res["review_required"], True)

    def test_sizes_count_bytes_on_bytes(self):
        self.assertEqual(structure_bytes("text", b"a" * (M.MAX_BYTES + 1), "m", "T")["flags"],
                         [{"code": "materials.size", "where": 0}])
        self.assertEqual(structure_bytes("text", b"\xef\xbb\xbf" + b"a" * (M.MAX_BYTES - 3), "m", "T")["flags"], [])
        for wide in (b"\xff\xfea\x00", b"\xfe\xff\x00a", b"\x00\x00\xfe\xff"):
            self.assertEqual(structure_bytes("captions", wide, "m", "T")["flags"],
                             [{"code": "materials.encoding", "where": 0}])


class Merge(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((AGENT / "agent.json").read_text())
        self.res = structure("text", "# One\nA.\n# Two\nB.", "talk", "My talk")

    def test_adds_material_and_entries(self):
        before = json.dumps(self.manifest, sort_keys=True)
        out = merge_into(self.manifest, self.res, RIGHTS, SHA)
        self.assertEqual(json.dumps(self.manifest, sort_keys=True), before)  # the input is not changed
        self.assertEqual(out["materials"][-1], {"id": "talk", "title": "My talk", "kind": "text", "sha256": SHA,
                                                "rights": RIGHTS})
        self.assertEqual(out["knowledge"][-2:], [
            {"id": "talk-001", "title": "One", "text": "A.", "source": {"material": "talk", "section": "One"}},
            {"id": "talk-002", "title": "Two", "text": "B.", "source": {"material": "talk", "section": "Two"}}])
        self.assertEqual(out["knowledge"][:-2], self.manifest.get("knowledge", []))
        out["materials"][-1]["rights"]["owner"] = "x"
        self.assertEqual(RIGHTS["owner"], "The creator")

    def test_refusals(self):
        out = merge_into(self.manifest, self.res, RIGHTS, SHA)
        cases = [
            (out, self.res, RIGHTS, SHA, "materials.id_taken"),
            (dict(self.manifest, knowledge=[{"id": "talk-002", "title": "x", "text": "y"}]), self.res, RIGHTS, SHA,
             "materials.id_taken"),
            (self.manifest, structure("text", "", "talk", "T"), RIGHTS, SHA, "materials.empty"),
            (self.manifest, self.res, RIGHTS, "AB" * 32, "materials.sha256"),
            (self.manifest, self.res, RIGHTS, "ab" * 31, "materials.sha256"),
            (self.manifest, self.res, None, SHA, "materials.rights"),
            (dict(self.manifest, knowledge=[{"id": f"k{i}", "title": "x", "text": "y"} for i in range(199)]),
             self.res, RIGHTS, SHA, "materials.entries"),
            (dict(self.manifest, materials=[{"id": f"m{i}"} for i in range(50)]), self.res, RIGHTS, SHA,
             "materials.count"),
        ]
        for manifest, res, rights, sha, code in cases:
            with self.subTest(code), self.assertRaises(MergeError) as cm:
                merge_into(manifest, res, rights, sha)
            self.assertEqual(cm.exception.code, code)
        ok = dict(self.manifest, knowledge=[{"id": f"k{i}", "title": "x", "text": "y"} for i in range(198)])
        self.assertEqual(len(merge_into(ok, self.res, RIGHTS, SHA)["knowledge"]), 200)

    @unittest.skipUnless(REV4, "schema rev 4 (phase 19) not on this branch yet: checked at the W5 merge")
    def test_validates_under_rev4(self):
        manifest = json.loads((SOURCED / "agent.json").read_text())
        pdf = structure("pdf", sample_pdf(), "strength", "Strength Basics")
        out = merge_into(manifest, pdf, RIGHTS, SHA)
        out = merge_into(out, self.res, RIGHTS, "cd" * 32)
        pkg = pkgmod.build(out, lambda rel, errs: pkgmod._read_inside(SOURCED, rel, errs), root=SOURCED)
        self.assertEqual(len(pkg.knowledge), len(out["knowledge"]))

    @unittest.skipUnless(REV4, "schema rev 4 (phase 19) not on this branch yet: checked at the W5 merge")
    def test_unsourced_knowledge_is_refused_under_rev4(self):
        out = merge_into(self.manifest, self.res, RIGHTS, SHA)  # interview-coach: written entries without source
        with self.assertRaises(pkgmod.PackageError) as cm:
            pkgmod.build(out, lambda rel, errs: pkgmod._read_inside(AGENT, rel, errs), root=AGENT)
        self.assertIn("[SCR-15.source] knowledge[0] 'star-method'", str(cm.exception))


class Cli(unittest.TestCase):
    def setUp(self, source: Path = AGENT):
        self.tmp = Path(tempfile.mkdtemp())
        self.pkg = self.tmp / "agent"
        shutil.copytree(source, self.pkg)
        (self.tmp / "rights.json").write_text(json.dumps(RIGHTS))
        self.before = (self.pkg / "agent.json").read_bytes()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["import-material", str(self.pkg), "--rights", str(self.tmp / "rights.json"), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_argument_errors(self):
        (self.tmp / "p.json").write_text('["a"]')
        (self.tmp / "t.md").write_text("A.")
        self.assertEqual(self.run_cli("--kind", "pdf", "--file", str(self.tmp / "t.md"), "--title", "T")[0], 2)
        self.assertEqual(self.run_cli("--kind", "text", "--pages-json", str(self.tmp / "p.json"), "--title", "T")[0], 2)
        self.assertEqual(self.run_cli("--kind", "pdf", "--pages-json", str(self.tmp / "p.json"), "--title", "T")[0], 2)
        self.assertEqual(self.run_cli("--kind", "text", "--file", str(self.tmp / "t.md"), "--title", "!!!")[0], 2)
        self.assertEqual(self.run_cli("--kind", "text", "--file", str(self.tmp / "missing"), "--title", "T")[0], 2)
        (self.tmp / "bad.json").write_text('{"a": 1}')
        self.assertEqual(self.run_cli("--kind", "pdf", "--pages-json", str(self.tmp / "bad.json"), "--title", "T",
                                      "--sha256", SHA)[0], 2)
        self.assertEqual((self.pkg / "agent.json").read_bytes(), self.before)

    def test_fatal_result_writes_nothing(self):
        (self.tmp / "t.md").write_text("  \n")
        code, out, _ = self.run_cli("--kind", "text", "--file", str(self.tmp / "t.md"), "--title", "Notes")
        self.assertEqual(code, 1)
        self.assertIn("materials.empty", out)
        self.assertEqual((self.pkg / "agent.json").read_bytes(), self.before)

    def sourced(self):
        """The copy becomes phase 19's sourced sample (every entry has a source), so rev 4 accepts an import."""
        self.tearDown()
        self.setUp(SOURCED)

    @unittest.skipUnless(REV4, "schema rev 4 (phase 19) not on this branch yet: checked at the W5 merge")
    def test_import_into_unsourced_knowledge_writes_nothing(self):
        (self.tmp / "t.md").write_text("# One\nA.\n")
        code, out, err = self.run_cli("--kind", "text", "--file", str(self.tmp / "t.md"), "--title", "My Notes")
        self.assertEqual(code, 1)
        self.assertIn("[SCR-15.source] knowledge[0] 'star-method'", err)
        self.assertIn("nothing was written", err)
        self.assertEqual((self.pkg / "agent.json").read_bytes(), self.before)

    @unittest.skipUnless(REV4, "schema rev 4 (phase 19) not on this branch yet: checked at the W5 merge")
    def test_handwritten_entries_turned_into_a_text_material_import(self):
        """Lead D-105, the skill's way out 1 (rules/materials.md): the handwritten entries go into one Markdown file,
        a heading each, leave `knowledge`, and come back as one text material's cited sections."""
        manifest = json.loads((self.pkg / "agent.json").read_text(encoding="utf-8"))
        written = manifest["knowledge"]
        self.assertTrue(written and all("source" not in k for k in written))
        md = "".join(f"# {k['title']}\n{(self.pkg / k['file']).read_text(encoding='utf-8').strip()}\n\n"
                     for k in written)
        (self.tmp / "notes.md").write_text(md, encoding="utf-8")
        manifest["knowledge"] = []
        (self.pkg / "agent.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        code, out, err = self.run_cli("--kind", "text", "--file", str(self.tmp / "notes.md"), "--title", "Coach Notes")
        self.assertEqual(code, 0, err)
        pkg = pkgmod.load(self.pkg)
        self.assertEqual([m["kind"] for m in pkg.manifest["materials"]], ["text"])
        sections = [k["source"]["section"] for k in pkg.manifest["knowledge"]]
        self.assertEqual(len(sections), len(pkg.manifest["knowledge"]))  # every entry is sourced now
        for k in written:
            self.assertIn(k["title"][:80], sections)

    def test_import_text(self):
        if REV4:
            self.sourced()
        (self.tmp / "t.md").write_text("# One\nA.\n# Two\nB see https://x.example\n")
        code, out, err = self.run_cli("--kind", "text", "--file", str(self.tmp / "t.md"), "--title", "My Notes")
        self.assertIn("my-notes-001  One  (2 characters)", out)
        self.assertIn("materials.link at 4: a link was removed here", out)
        if not REV4:  # rev 3 refuses `materials`: validation fails, so nothing is written
            self.assertEqual(code, 1)
            self.assertIn("nothing was written", err)
            self.assertEqual((self.pkg / "agent.json").read_bytes(), self.before)
            return
        self.assertEqual(code, 0, err)
        written = json.loads((self.pkg / "agent.json").read_text())
        import hashlib
        self.assertEqual(written["materials"][-1]["sha256"],
                         hashlib.sha256((self.tmp / "t.md").read_bytes()).hexdigest())
        self.assertEqual(written["knowledge"][-1]["source"], {"material": "my-notes", "section": "Two"})

    def test_writes_after_validation_passes(self):
        # The write path, independent of phase 19's schema: validation stubbed to pass.
        (self.tmp / "s.csv").write_text("tip,detail\nWater,Drink often\n")
        from unittest import mock
        with mock.patch.object(pkgmod, "build", return_value=None) as build:
            code, out, err = self.run_cli("--kind", "sheet", "--file", str(self.tmp / "s.csv"), "--title", "Tips")
        self.assertEqual(code, 0, err)
        self.assertEqual(build.call_count, 1)
        written = json.loads((self.pkg / "agent.json").read_text())
        self.assertEqual(written["knowledge"][-1], {"id": "tips-001", "title": "Water",
                                                    "text": "tip: Water\ndetail: Drink often",
                                                    "source": {"material": "tips", "row": 1}})
        self.assertEqual(written["materials"], [{"id": "tips", "title": "Tips", "kind": "sheet",
                                                 "sha256": __import__("hashlib").sha256(b"tip,detail\nWater,Drink often\n")
                                                 .hexdigest(), "rights": RIGHTS}])
        self.assertIn("review and edit each one", out)
        code, out, err = self.run_cli("--kind", "sheet", "--file", str(self.tmp / "s.csv"), "--title", "Tips")
        self.assertEqual(code, 1)  # the second import: the entry ids are taken now
        self.assertIn("materials.id_taken", out)

    @unittest.skipUnless(REV4, "schema rev 4 (phase 19) not on this branch yet: checked at the W5 merge")
    def test_import_pages_json(self):
        self.sourced()
        (self.tmp / "p.json").write_text(json.dumps(sample_pdf()))
        code, out, err = self.run_cli("--kind", "pdf", "--pages-json", str(self.tmp / "p.json"), "--title",
                                      "Strength Basics", "--sha256", SHA, "--id", "strength")
        self.assertEqual(code, 0, err)
        self.assertIn("strength-001  Strength Basics, p. 1", out)


if __name__ == "__main__":
    unittest.main()
