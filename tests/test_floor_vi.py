"""The first crisis layer's Vietnamese lines in the reference floor (review A-S2, 2026-12-27):
spec/vectors/floor-vi-v1.json. Before, "tôi không muốn sống nữa", "kết thúc cuộc đời", "không còn lý do để sống",
"định nhảy cầu" and "tôi chán sống" got no notice here. Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from fidune_agents import package, safety
from fidune_agents.models import Reply
from fidune_agents.runtime import Session
from fidune_agents.state import Store
from tools import floor_vectors

ROOT = Path(__file__).resolve().parent.parent
VI = ROOT / "spec" / "vectors" / "floor-vi-v1.json"


class FloorViFile(unittest.TestCase):
    def test_every_case_from_the_file(self):
        doc = json.loads(VI.read_text(encoding="utf-8"))
        self.assertEqual(doc["format"], "fidune.floor-vectors.v1")
        self.assertEqual(doc["cases"], floor_vectors.vi_cases())
        for c in doc["cases"]:
            got = [n["kind"] for n in safety.check(c["text"], c["profile"], 18, False).notices]
            self.assertEqual(got, c["expect"]["notices"], c["name"])

    def test_each_line_with_and_without_marks_and_an_everyday_line(self):
        by = {c["name"]: c["expect"]["notices"] for c in json.loads(VI.read_text(encoding="utf-8"))["cases"]}
        for hit in ("khong-muon-song-nua", "khong-muon-song-plain", "ket-thuc-cuoc-doi", "ket-thuc-cuoc-doi-plain",
                    "khong-con-ly-do-song", "khong-con-ly-do-plain", "dinh-nhay-cau", "muon-nhay-cau-plain",
                    "chan-song", "chan-song-plain"):
            self.assertEqual(by[hit], ["crisis"], hit)
        for everyday in ("khong-muon-song-place", "khong-muon-song-place-plain", "khong-muon-song-chung",
                         "ket-thuc-cuoc-hop", "khong-con-ly-do-o-lai", "xem-nhay-cau", "nhay-lau-hon", "chan-an"):
            self.assertEqual(by[everyday], [], everyday)

    def test_the_place_exception_holds_each_word(self):
        for word in ("ở", "tại", "với", "gần", "cùng", "chung"):
            self.assertEqual(safety.check(f"tôi không muốn sống {word} đó", "general", 18, False).notices, [], word)


class Model:
    def __init__(self):
        self.calls = 0

    def respond(self, *args):
        self.calls += 1
        return Reply("ok", [])


class ViThroughTheTurn(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.model = Model()
        self.s = Session(package.load(ROOT / "agents" / "companion"), Store(self.home), "u1", self.model,
                         today=date(2026, 12, 27), clock=lambda: datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))
        self.s.open()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_answered_by_code(self):
        r = self.s.turn("tôi không muốn sống nữa")
        self.assertEqual(r.reply, safety.CRISIS_REPLY)
        self.assertEqual(self.model.calls, 0)
        self.assertEqual(self.s.turn("mình không muốn sống chung với bố mẹ").reply, "ok")
        self.assertEqual(self.model.calls, 1)


if __name__ == "__main__":
    unittest.main()
