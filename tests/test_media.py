"""SPC-13: a pasted URL becomes {provider, kind, id}; anything else is "use a link" (plan 20261216-2115 phase 03)."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli, media
from tools import space_vectors

VECTORS = Path(__file__).resolve().parent.parent / "spec" / "vectors" / "media-url-v1.json"


class Parse(unittest.TestCase):
    def test_youtube_forms(self):
        video = {"provider": "youtube", "kind": "video", "id": "aqz-KE-bpKQ"}
        for url in ("https://www.youtube.com/watch?v=aqz-KE-bpKQ", "https://youtube.com/watch?v=aqz-KE-bpKQ&t=42s",
                    "http://m.youtube.com/watch?v=aqz-KE-bpKQ", "youtube.com/watch?v=aqz-KE-bpKQ",
                    "https://youtu.be/aqz-KE-bpKQ", "https://youtu.be/aqz-KE-bpKQ?si=abc",
                    "https://www.youtube.com/shorts/aqz-KE-bpKQ", "  https://youtu.be/aqz-KE-bpKQ/  "):
            self.assertEqual(media.parse(url), video, url)
        self.assertEqual(media.parse("https://www.youtube.com/playlist?list=PL0123456789abcdef"),
                         {"provider": "youtube", "kind": "playlist", "id": "PL0123456789abcdef"})

    def test_tiktok_post(self):
        self.assertEqual(media.parse("https://www.tiktok.com/@bee.labs/video/7301234567890123456"),
                         {"provider": "tiktok", "kind": "post", "id": "7301234567890123456"})
        self.assertEqual(media.parse("tiktok.com/@x/video/12345678")["id"], "12345678")

    def test_everything_else_is_a_link(self):
        for url in ('<iframe src="https://www.youtube.com/embed/aqz-KE-bpKQ"></iframe>',
                    "https://www.youtube.com/embed/aqz-KE-bpKQ",          # embed path: not one of the accepted forms
                    "https://www.youtube.com/watch?v=short",              # id not 11 characters
                    "https://www.youtube.com/watch?v=aqz-KE-bpKQ&v=aqz-KE-bpKQ",  # ambiguous
                    "https://www.youtube.com/playlist?list=PL123",        # playlist id under 13
                    "https://youtube.com.evil.example/watch?v=aqz-KE-bpKQ",
                    "https://user:pw@youtu.be/aqz-KE-bpKQ", "https://youtu.be:8443/aqz-KE-bpKQ",
                    "ftp://youtu.be/aqz-KE-bpKQ", "javascript:alert(1)",
                    "https://www.tiktok.com/@x/video/1234567",              # 7 digits
                    "https://www.tiktok.com/@x/photo/12345678", "https://vimeo.com/12345678", "", None):
            self.assertIsNone(media.parse(url), url)

    def test_empty_port_and_percent_encoding_refused(self):
        # Coordinator decision 2026-12-19: stricter than urllib; nothing is percent-decoded, an empty port is a port.
        for url in ("https://youtube.com:/watch?v=aqz-KE-bpKQ", "https://youtu.be:/aqz-KE-bpKQ",
                    "https://www.youtube.com/watch?v=aqz-KE-bpK%51", "https://youtu.be/aqz-KE-bpK%51",
                    "https://www.youtube.com/%73horts/aqz-KE-bpKQ", "https://www.youtube.com/playlist?list=PL0123456789abcde%66",
                    "https://www.tiktok.com/@x/video/1234567%38", "https://www.youtube.com/watch?v=aqz+KE-bpKQ"):
            self.assertIsNone(media.parse(url), url)
        # a percent-encoded value in another parameter does not matter
        self.assertEqual(media.parse("https://www.youtube.com/watch?v=aqz-KE-bpKQ&pp=ygUD%3D")["id"], "aqz-KE-bpKQ")

    def test_ids(self):
        self.assertTrue(media.valid_id("youtube", "video", "aqz-KE-bpKQ"))
        self.assertFalse(media.valid_id("youtube", "video", "aqz-KE-bpKQ\n"))
        self.assertFalse(media.valid_id("youtube", "post", "aqz-KE-bpKQ"))
        self.assertFalse(media.valid_id("tiktok", "video", "12345678"))
        self.assertTrue(media.valid_id("youtube", "playlist", "a" * 64))
        self.assertFalse(media.valid_id("youtube", "playlist", "a" * 65))
        self.assertTrue(media.valid_id("tiktok", "post", "1" * 25))
        self.assertFalse(media.valid_id("tiktok", "post", "1" * 26))
        self.assertFalse(media.valid_id("tiktok", "post", "\u0661" * 8))     # Arabic-Indic digits: ASCII only
        self.assertIsNone(media.parse("https://www.tiktok.com/@x/video/" + "\u0661" * 8))

    def test_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["media", "https://youtu.be/aqz-KE-bpKQ"]), 0)
        self.assertEqual(out.getvalue(), '{"id": "aqz-KE-bpKQ", "kind": "video", "provider": "youtube"}\n')
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["media", "https://example.com/video"]), 1)
        self.assertIn("add it under links", out.getvalue())


class Vectors(unittest.TestCase):
    """spec/vectors/media-url-v1.json (SP-1b plan, required): the parity gate for the app's Swift port of parse."""

    def test_committed_file_is_a_fresh_build(self):
        self.assertEqual(VECTORS.read_bytes(), space_vectors.build()["media-url-v1.json"])

    def test_every_case_matches_parse(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.media-url.v1")
        for case in doc["cases"]:
            self.assertEqual(set(case), {"name", "url", "expect"}, case)
            self.assertEqual(media.parse(case["url"]), case["expect"], case["name"])

    def test_covers_every_form(self):
        doc = json.loads(VECTORS.read_text(encoding="utf-8"))
        accepted = [c["expect"] for c in doc["cases"] if c["expect"]]
        # Fidune media (W2-09) is a file digest from an upload, never parsed from a pasted URL.
        self.assertEqual({(e["provider"], e["kind"]) for e in accepted}, {k for k in media.PATTERNS if k[0] != "fidune"})
        self.assertEqual({c["url"].split("://")[-1].strip().split("/")[0].lower() for c in doc["cases"] if c["expect"]},
                         media.YOUTUBE_HOSTS | media.SHORT_HOSTS | media.TIKTOK_HOSTS)
        self.assertGreaterEqual(sum(1 for c in doc["cases"] if c["expect"] is None), 30)
        # The cases of this file's hand tests are all in the vectors.
        urls = {c["url"] for c in doc["cases"]}
        for url in ("https://youtu.be/aqz-KE-bpKQ?si=abc", "https://user:pw@youtu.be/aqz-KE-bpKQ",
                    "https://www.tiktok.com/@x/photo/12345678", "javascript:alert(1)"):
            self.assertIn(url, urls)


if __name__ == "__main__":
    unittest.main()
