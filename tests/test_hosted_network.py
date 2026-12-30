"""Obfuscated network access in hosted bundles (CR-5, architecture review 2026-12-25): spec/vectors/hosted-network-v1.json.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import hosted
from tools.hosted_vectors import decode_files

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python -m unittest tests.<name>` from the root finds it too
import checks_once  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "spec" / "vectors" / "hosted-network-v1.json"
LAYERS = {"scan", "csp-connect-src", "csp-img-src", "csp-script-src", "rule-list", "navigation", "peer-removed",
          "no-frames"}


def doc() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


class HostedNetworkFile(unittest.TestCase):
    def test_every_case_from_the_file(self):
        d = doc()
        self.assertEqual(d["format"], "fidune.hosted-network-vectors.v1")
        self.assertEqual(d["version"], hosted.SPEC_VERSION)
        for c in d["cases"]:
            r = hosted.scan(decode_files(c["files"]))
            self.assertEqual(r.rules, c["expect"]["problems"], c["name"])
            if not c["expect"]["problems"]:
                self.assertEqual(r.digest, c["expect"]["digest"], c["name"])

    def test_each_case_names_what_stops_it(self):
        for c in doc()["cases"]:
            self.assertTrue(c["stopped_by"], c["name"])
            self.assertLessEqual(set(c["stopped_by"]), LAYERS, c["name"])
            self.assertEqual("scan" in c["stopped_by"], bool(c["expect"]["problems"]), c["name"])
            # A bundle that makes a frame is stopped by no-frames: the fresh frame gets no player script, so the
            # removed constructors are back there (app PlayerHost.noPeerScript part 2). The warning sees the same.
            frames = bool(hosted.frame_notes(decode_files(c["files"])))
            self.assertEqual("no-frames" in c["stopped_by"], frames, c["name"])
            if "webrtc" in c["name"]:
                self.assertIn("no-frames" if frames else "peer-removed", c["stopped_by"], c["name"])
                self.assertEqual("peer-removed" in c["stopped_by"], not frames, c["name"])

    def test_the_forms_the_review_named(self):
        names = " ".join(c["name"] for c in doc()["cases"])
        for form in ("computed-name", "reflect-get", "globalthis", "built", "webrtc", "webtransport", "frame"):
            self.assertIn(form, names)
        self.assertTrue(any(not c["expect"]["problems"] for c in doc()["cases"]), "the misses are written down")

    def test_vectors_command_writes_this_file(self):
        out = checks_once.command("vectors", "--check")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class ThroughValidate(unittest.TestCase):
    """The entry point a creator runs: `validate <folder>` on a hosted bundle answers as the file says."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def validate(self, name: str) -> subprocess.CompletedProcess:
        case = next(c for c in doc()["cases"] if c["name"] == name)
        root = self.dir / name
        for p, data in decode_files(case["files"]).items():
            (root / p).parent.mkdir(parents=True, exist_ok=True)
            (root / p).write_bytes(data)
        return subprocess.run([sys.executable, "-m", "fidune_agents", "validate", str(root)], cwd=ROOT,
                              capture_output=True, text=True)

    def test_a_literal_name_is_refused(self):
        out = self.validate("globalthis-literal")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("SPC-27.network", out.stdout)

    def test_a_built_name_passes_the_check(self):
        out = self.validate("webrtc-computed")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


class NoFramesWarning(unittest.TestCase):
    """CR-5 follow-up: the device's player makes no frame element (spec/hosted.md "No frames"). The upload check passes
    such a bundle (hosted-v1 is frozen); every local entry point prints a warning line instead."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.root = self.dir / "game"
        shutil.copytree(ROOT / "examples" / "hosted" / "reaction-game", self.root)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "fidune_agents", *args], cwd=ROOT, capture_output=True, text=True)

    def add_frame(self, markup: str) -> None:
        page = self.root / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace("</body>", markup + "</body>"), encoding="utf-8")

    def test_relative_frames_pass_the_check_and_are_named(self):
        for markup in ('<iframe src="page2.html"></iframe>', '<object data="game.js"></object>',
                       '<embed src="style.css">'):
            with self.subTest(markup):
                shutil.rmtree(self.root)
                shutil.copytree(ROOT / "examples" / "hosted" / "reaction-game", self.root)
                self.add_frame(markup)
                tag = markup[1:markup.index(" ")]
                v = self.cli("validate", str(self.root))
                self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
                self.assertIn(f"note index.html: <{tag}> shows nothing on the device", v.stdout)
                b = self.cli("bundle", "--hosted", str(self.root))
                self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
                self.assertIn(f"<{tag}> shows nothing on the device", b.stderr)
                c = self.cli("preview", "--check", str(self.root))
                self.assertEqual(c.returncode, 0, c.stdout + c.stderr)
                self.assertIn(f"note index.html: <{tag}> shows nothing", c.stdout)

    def test_a_bundle_without_frames_gets_no_note(self):
        for args in (("validate",), ("bundle", "--hosted"), ("preview", "--check")):
            out = self.cli(*args, str(self.root))
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertNotIn("shows nothing", out.stdout + out.stderr)

    def test_the_preview_server_names_it(self):
        from fidune_agents import preview
        self.add_frame("<iframe></iframe>")
        lines: list[str] = []
        p = preview.Preview(self.root, port=0, out=lines.append)
        p.host_server.server_close()
        p.frame_server.server_close()
        self.assertTrue(any(line.startswith("note  index.html: <iframe> shows nothing") for line in lines), lines)

    def test_what_the_player_treats_as_a_frame(self):
        def note(path: str, text: str) -> bool:
            return bool(hosted.frame_notes({path: text.encode("utf-8")}))
        # HTML: the tag rule of PlayerSchemeHandler.inertHTML (after < or </, ASCII case-insensitive, then the end of
        # the name: space, tab, LF, FF, CR, /, > or the end of the file).
        for t in ("<IFRAME src=a.html>", "</frame>", "<frameset\n>", "<object/>", "<embed", "x <Embed\tsrc=a>"):
            self.assertTrue(note("a.html", t), t)
        for t in ("<embed-card></embed-card>", "<iframes>", "<p>an iframe</p>", "<objects>", "< iframe>"):
            self.assertFalse(note("a.html", t), t)
        # JS: only where a frame is made (PlayerHost.noPeerScript part 2 throws there): markup holding a frame tag, or
        # createElement / createElementNS with a frame name in quotes.
        for t in ('el.innerHTML = "<iframe>";', 'document.createElement("iframe")', "document . createElement ( 'EMBED' )",
                  'document.createElementNS(ns, "svg:object")', "createElementNS( NS ,\n `frameset`)",
                  "createElement(`frame`)", "x.insertAdjacentHTML('beforeend', '<x:frame/>')"):
            self.assertTrue(note("a.js", t), t)
            self.assertTrue(note("a.mjs", t), t)
        # A quoted frame name that makes nothing, and names built at run time, get no note.
        for t in ('typeof x === "object"', "const kind = 'frame';", 'el.setAttribute("embed", 1);',
                  'if (typeof m === `object`) {}', 'createElement("embed-card")', 'createElement("div", "iframe")',
                  'createElement("if" + "rame")', 'createElementNS("iframe")', '"frame-rate"', "// draw a frame",
                  'const frame = 1;'):
            self.assertFalse(note("a.js", t), t)
        self.assertFalse(note("a.css", "iframe { border: 0 }"))
        self.assertFalse(note("a.txt", "<iframe>"))

    def test_no_shipped_script_gets_a_note(self):
        # A warning that fires on ordinary code teaches creators to skip it: no .js file of the examples, the skill's
        # starters or the preview makes a frame, so none gets one.
        roots = [ROOT / "examples", ROOT / "skills" / "fidune-studio" / "starters", ROOT / "fidune_agents", ROOT / "sdk"]
        scripts = {str(f.relative_to(ROOT)): f.read_bytes() for r in roots if r.is_dir() for f in sorted(r.rglob("*"))
                   if f.suffix in (".js", ".mjs") and f.is_file()}
        self.assertGreater(len(scripts), 10)
        self.assertEqual(hosted.frame_notes(scripts), [])


if __name__ == "__main__":
    unittest.main()
