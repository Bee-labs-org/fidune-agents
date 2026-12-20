"""Security review of the W4 hosted lane (2026-12-20): what the vectors cannot pin (messages, folders, crashes, the
preview's servers). Rule ids are pinned by spec/vectors/hosted-v1.json, space-sdk-v1.json and play-v1.json."""

from __future__ import annotations

import json
import os
import shutil
import socket
import tempfile
import unittest
import urllib.request
from pathlib import Path

from fidune_agents import experience, hosted, houses, package, play, preview, sdk_check
from fidune_agents.hosted_vectors import BASE, html, js, man
from fidune_agents.package import PackageError

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
GAME = ROOT / "examples" / "hosted" / "reaction-game"


def write(root: Path, files: dict) -> None:
    for p, b in files.items():
        f = root / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)


class Messages(unittest.TestCase):
    """M5: every problem message is printable ASCII, escaped once, at the end of scan."""

    def test_printable(self):
        self.assertEqual(hosted.printable("a\x1b[2J‮\U0001f3ae\\"), "a\\x1b[2J\\u202e\\U0001f3ae\\")
        self.assertEqual(hosted.printable("ok ~"), "ok ~")

    def test_scan_messages_are_printable(self):
        f = dict(BASE)
        f["a\x1b]0;x\x07.js"] = b"x"
        f["game.js"] = js(b'location = "about:\xe2\x80\xaeblank";')
        r = hosted.scan(f)
        self.assertTrue(r.problems)
        for line in r.problems:
            self.assertTrue(all(0x20 <= ord(c) <= 0x7E for c in line), line)

    def test_houses_messages_are_printable(self):
        r = houses.check({**BASE, "hosted.json": man(kind="house"), "place.js": b"export default {\x1b};\n"})
        for line in r.problems:
            self.assertTrue(all(0x20 <= ord(c) <= 0x7E for c in line), line)


class NeverCrash(unittest.TestCase):
    """L2: anything an upload or a folder holds is a problem, never an exception."""

    def test_odd_uploads(self):
        for f in ({**BASE, 7: b"x"}, {**BASE, "a.js": "text"}, {**BASE, "a.js": bytearray(b"x")},
                  {**BASE, "hosted.json": "{}"}, {**BASE, "hosted.json": None}, {"hosted.json": man(), b"x": b"y"}):
            r = hosted.scan(f)
            self.assertIsInstance(r, hosted.Result)
        self.assertTrue(hosted.scan({**BASE, "a.js": bytearray(b"1;\n")}).ok)

    def test_place_js(self):
        for text in (b"\xff\xfe", "export default " + "[" * 100000 + ";\n", 'export default {"items": [{"slot": [1], '
                     '"experience": "a", "label": "x"}]};\n', 'export default {"items": [{"slot": {}, "experience": '
                     '"a", "label": "x"}, {"slot": {}, "experience": "a", "label": "x"}]};\n', None, 5):
            out = houses.place_problems(text)
            self.assertTrue(out and all(x.startswith("[SPC-24.place]") for x in out), (text, out))

    def test_house_folder_with_odd_place(self):
        d = Path(tempfile.mkdtemp())
        try:
            write(d, {**{k: v for k, v in BASE.items()}, "hosted.json": man(kind="house")})
            (d / "place.js").write_bytes(b"\xff")
            self.assertIn("[SPC-24.place] place.js: not UTF-8", houses.check(d).problems)
            (d / "place.js").unlink()
            (d / "place.js").symlink_to(ROOT / "houses" / "room" / "place.js")  # never followed
            r = houses.check(d)
            self.assertIn("SPC-08.path", r.rules)
            self.assertIn("SPC-24.place", r.rules)
        finally:
            shutil.rmtree(d)

    @unittest.skipIf(not hasattr(os, "mkfifo"), "no FIFOs here")
    def test_fifo_and_unreadable(self):
        d = Path(tempfile.mkdtemp())
        try:
            write(d, BASE)
            os.mkfifo(d / "pipe.js")  # opening it would block: read_dir never opens it
            r = hosted.scan(d)
            self.assertEqual(r.rules, ["SPC-08.path"])
        finally:
            shutil.rmtree(d)


class Folders(unittest.TestCase):
    """L4: read_dir walks with os.walk and stops past the file limit; L1: a file that is also a folder."""

    def test_stops_early(self):
        d = Path(tempfile.mkdtemp())
        try:
            write(d, BASE)
            deep = d / "node_modules"
            for i in range(hosted.MAX_FILES + 50):
                (deep / f"p{i // 100}").mkdir(parents=True, exist_ok=True)
                (deep / f"p{i // 100}" / f"f{i}.js").write_bytes(b"1;\n")
            got = hosted.read_dir(d)
            self.assertLessEqual(len(got), hosted.MAX_FILES + 3)
            self.assertIn("SPC-08.size", hosted.scan(d).rules)
        finally:
            shutil.rmtree(d)

    def test_symlinked_folder_is_not_followed(self):
        d = Path(tempfile.mkdtemp())
        try:
            write(d, BASE)
            (d / "lib").symlink_to(ROOT / "sdk", target_is_directory=True)
            got = hosted.read_dir(d)
            self.assertIsNone(got["lib"])
            self.assertFalse(any(k.startswith("lib/") for k in got))
            self.assertEqual(hosted.scan(d).rules, ["SPC-08.path"])
        finally:
            shutil.rmtree(d)

    def test_same_order_as_upload(self):
        d = Path(tempfile.mkdtemp())
        try:
            write(d, BASE)
            self.assertEqual(hosted.scan(d).digest, hosted.scan(dict(BASE)).digest)
        finally:
            shutil.rmtree(d)


class NoFallbackType(unittest.TestCase):
    def test_refused_manifest_lists_known_types_only(self):
        r = hosted.scan({**BASE, "notes.md": b"x"})
        self.assertEqual(r.rules, ["SPC-08.type"])
        self.assertNotIn("notes.md", [f["path"] for f in r.manifest["files"]])


class ExperienceBidi(unittest.TestCase):
    """SPK-03.bidi: display strings refuse surface.BIDI; LRM, RLM and ALM stay allowed."""

    def load(self, m: dict):
        d = Path(tempfile.mkdtemp())
        try:
            (d / ("space.json" if m["kind"] == "space" else "experience.json")).write_text(json.dumps(m))
            return package.load(d)
        finally:
            shutil.rmtree(d)

    def test_marks_allowed(self):
        m = json.loads((SPACE / "quiz-ranked" / "experience.json").read_text())
        m["name"] = "חידון ‏1"
        m["summary"] = m["summary"] + " ‎؜"
        self.assertIsInstance(self.load(m), experience.Experience)

    def test_each_display_string(self):
        m = json.loads((SPACE / "beelabs-space" / "space.json").read_text())
        for ch in ("‪", "‮", "⁦", "⁩"):
            m2 = json.loads(json.dumps(m))
            m2["summary"] = f"x{ch}y"
            with self.assertRaises(PackageError) as cm:
                self.load(m2)
            self.assertTrue(any(e.startswith("[SPK-03.bidi] manifest.summary") for e in cm.exception.errors))


class Plausibility(unittest.TestCase):
    def test_window_constant_in_spec(self):
        self.assertEqual(play.ATTEMPT_WINDOW_S, 1800)
        self.assertIn("ATTEMPT_WINDOW_S` = 1800", (ROOT / "spec" / "hosted.md").read_text())

    def test_rate_limits_in_spec(self):
        text = (ROOT / "spec" / "space-sdk.md").read_text()
        self.assertEqual((sdk_check.MSG_LIMIT, sdk_check.MSG_WINDOW_MS), (50, 1000))
        self.assertEqual(sdk_check.OP_EVERY_MS, {"save": 10_000, "vote": 10_000, "checkin": 60_000})
        for needle in ("50 messages in a window of 1000 ms", "once per 10 s", "`checkin` once per 60 s"):
            self.assertIn(needle, text)


class PreviewServers(unittest.TestCase):
    """L3 (the served bytes are the scanned bytes), L5 (sandbox, escaped config, idle timeout)."""

    def test_serves_the_scanned_bytes(self):
        d = Path(tempfile.mkdtemp())
        try:
            shutil.copytree(GAME, d / "g")
            p = preview.Preview(d / "g", port=0, out=lambda line: None)
            (d / "g" / "game.js").write_bytes(b'fetch("https://x.example");\n')  # changed after the scan
            p.start()
            try:
                with urllib.request.urlopen(p.frame_origin + "/game.js", timeout=5) as r:
                    self.assertEqual(r.read(), (GAME / "game.js").read_bytes())
            finally:
                p.stop()
        finally:
            shutil.rmtree(d)

    def test_host_page_config_is_escaped_and_frame_sandboxed(self):
        p = preview.Preview(GAME, port=0, out=lambda line: None)
        try:
            p.cfg["entry"] = "</script><script>x()</script>&"
            page = p._host_page().decode()
            cfg_text = page.split('<script id="cfg" type="application/json">')[1].split("</script>")[0]
            self.assertNotIn("<", cfg_text)
            self.assertNotIn(">", cfg_text)
            self.assertEqual(json.loads(cfg_text)["entry"], "</script><script>x()</script>&")
            self.assertIn('sandbox="allow-scripts allow-same-origin"', page)
        finally:
            p.host_server.server_close()
            p.frame_server.server_close()

    def test_idle_connection_is_dropped(self):
        self.assertEqual(preview.SOCKET_TIMEOUT, 10)
        old, preview.SOCKET_TIMEOUT = preview.SOCKET_TIMEOUT, 0.5
        try:
            p = preview.Preview(GAME, port=0, out=lambda line: None)
        finally:
            preview.SOCKET_TIMEOUT = old
        p.start()
        try:
            port = int(p.frame_origin.rsplit(":", 1)[1])
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            s.sendall(b"GET /index.html HTTP/1.1\r\n")  # never finishes the request
            s.settimeout(5)
            self.assertEqual(s.recv(100), b"")  # the server closed it
            s.close()
        finally:
            p.stop()


if __name__ == "__main__":
    unittest.main()
