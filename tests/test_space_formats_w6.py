"""W6 Space formats (plan 20261219-2126 phase 23): fidune.publication.v1, fidune.offer.v1, sponsor-v1, experience.v1
`sponsor`, release `surfaces_tested`. Run: python3 -m unittest tests.test_space_formats_w6"""

from __future__ import annotations

import copy
import hashlib
import json
import unittest
from pathlib import Path

from fidune_agents import experience, hosted, offer, publication, sponsor
from tools import space_formats_vectors as sfv
from fidune_agents.package import PackageError

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors"
SPACE = ROOT / "examples" / "space"


def load(name: str) -> dict:
    return json.loads((VEC / name).read_text(encoding="utf-8"))


class PublicationVectors(unittest.TestCase):
    def test_every_case(self):
        doc = load("publication-v1.json")
        self.assertEqual(doc["format"], "fidune.publication-vectors.v1")
        self.assertEqual(doc["max_bytes"], 1024 * 1024)
        self.assertGreaterEqual(len(doc["cases"]), 50)
        for c in doc["cases"]:
            self.assertEqual(publication.rule_ids(c["doc"]), c["expect"]["rules"], c["name"])
            if not c["expect"]["rules"]:
                self.assertEqual(publication.made_by_label(c["doc"]), c["expect"]["label"], c["name"])

    def test_surfaces(self):
        for c in load("publication-v1.json")["surfaces"]:
            got = sorted({p[1:p.index("]")] for p in hosted.surfaces_problems(c["surfaces_tested"])})
            self.assertEqual(got, c["expect"]["rules"], c["name"])
            self.assertIs(hosted.works_in_fidune(c["surfaces_tested"]), c["expect"]["works_in_fidune"], c["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual(load("publication-v1.json")["cases"], sfv.publication_doc()["cases"])

    def test_every_rule_has_a_refusal(self):
        rules = {r for c in load("publication-v1.json")["cases"] for r in c["expect"]["rules"]}
        self.assertEqual(rules, {"SSV-01.rights", "SSV-01.dataset", "SSV-01.text", "SSV-01.correction",
                                 "SSV-01.schema", "SSV-18.made_by", "SSV-30.regulated", "SSV-30.schema"})

    def test_success_criteria(self):
        by = {c["name"]: c["expect"]["rules"] for c in load("publication-v1.json")["cases"]}
        self.assertEqual(by["dataset-no-rights"], ["SSV-01.rights"])  # a dataset without rights is refused


class PublicationRules(unittest.TestCase):
    def test_size_over_one_mib(self):
        big = copy.deepcopy(sfv.PUB)
        big["blocks"] = [{"type": "text", "text": "\u1ec7" * 4000} for _ in range(100)]  # 12 KB each, ~1.2 MB
        self.assertGreater(len(publication.canonical(big)), publication.MAX_BYTES)
        self.assertEqual(publication.rule_ids(big), ["SSV-01.size"])
        big["blocks"] = big["blocks"][:80]  # ~0.96 MB
        self.assertLess(len(publication.canonical(big)), publication.MAX_BYTES)
        self.assertEqual(publication.rule_ids(big), [])

    def test_dataset_address_is_the_frozen_formula(self):
        cols, rows = ["week", "km"], [["2026-11-30", 12], ["2026-12-07", 14.5], ["2026-12-14", None]]
        raw = '{"columns":["week","km"],"rows":[["2026-11-30",12],["2026-12-07",14.5],["2026-12-14",null]]}'
        self.assertEqual(publication.dataset_sha256(cols, rows), hashlib.sha256(raw.encode()).hexdigest())

    def test_not_json(self):
        bad = copy.deepcopy(sfv.PUB)
        bad["datasets"][0]["rows"] = [["x", float("nan")]]
        self.assertEqual(publication.rule_ids(bad), ["SSV-01.schema"])
        self.assertEqual(publication.rule_ids(["not", "an", "object"]), ["SSV-01.schema"])

    def test_texts_cover_every_shown_string(self):
        paths = [w for w, _ in publication.texts(sfv.pub(version=2, corrections=[sfv.FIX1],
                                                         made_by={"creator": "B", "reviewed_by": "R"}))]
        for want in ("title", "blocks[0].text", "blocks[2].chart.title", "blocks[2].chart.points[0].x",
                     "blocks[4].label", "datasets[0].title", "datasets[0].source", "datasets[0].columns[1]",
                     "datasets[0].rows[0][0]", "corrections[0].nature", "made_by.creator", "made_by.reviewed_by"):
            self.assertIn(want, paths)


class OfferVectors(unittest.TestCase):
    def test_every_case(self):
        doc = load("offer-v1.json")
        self.assertEqual(doc["format"], "fidune.offer-vectors.v1")
        self.assertEqual(doc["basic_line"], "Ready when you next open Fidune")
        self.assertGreaterEqual(len(doc["cases"]), 40)
        for c in doc["cases"]:
            self.assertEqual(offer.rule_ids(c["doc"]), c["expect"]["rules"], c["name"])
            if not c["expect"]["rules"]:
                self.assertEqual(offer.delivery_line(c["doc"]), c["expect"]["line"], c["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual(load("offer-v1.json")["cases"], sfv.offer_doc()["cases"])

    def test_success_criteria(self):
        by = {c["name"]: c["expect"]["rules"] for c in load("offer-v1.json")["cases"]}
        self.assertEqual(by["basic-weekday"], ["SSV-16.basic_time"])  # a basic offer with a time is refused
        self.assertEqual(by["basic-clock-24h"], ["SSV-16.basic_time"])

    def test_clock_pattern(self):
        for t in ("at 7:30", "07:30", "23:59", "7pm", "7 PM", "11:15am", "9 a.m.", "12 p.m."):
            self.assertTrue(any(offer.CLOCK.search(v) for v in offer.clock_views(t)), t)
        for t in ("3 questions", "12 runs", "24:00", "7:60", "step 2:3", "1.30", "13pm", "version 2", "7 amigos"):
            self.assertFalse(any(offer.CLOCK.search(v) for v in offer.clock_views(t)), t)

    def test_basic_line_is_fixed(self):
        self.assertEqual(offer.delivery_line(sfv.off(title="Anything")), offer.BASIC_LINE)


class SponsorVectors(unittest.TestCase):
    def test_every_case(self):
        doc = load("sponsor-v1.json")
        self.assertEqual(doc["format"], "fidune.sponsor-vectors.v1")
        self.assertEqual(doc["regulated"], ["alcohol", "gambling", "tobacco", "medicines", "financial"])
        self.assertEqual(doc["owners"], ["experience", "publication", "series"])
        for c in doc["cases"]:
            got = sorted({p[1:p.index("]")] for p in sponsor.where_problems(c["owner"]) + sponsor.problems(c["sponsor"])})
            self.assertEqual(got, c["expect"]["rules"], c["name"])
            if not got:
                self.assertEqual(sponsor.label(c["sponsor"]), c["expect"]["label"], c["name"])

    def test_the_file_is_what_the_code_writes(self):
        self.assertEqual(load("sponsor-v1.json")["cases"], sfv.sponsor_doc()["cases"])

    def test_every_regulated_category_is_refused(self):
        for cat in sponsor.REGULATED:
            self.assertIn(cat, sponsor.categories())
            self.assertEqual([p.split("]")[0] for p in sponsor.problems({"brand": "Acme", "category": cat})],
                             ["[SSV-30.regulated"], cat)
        for cat in set(sponsor.categories()) - set(sponsor.REGULATED):
            self.assertEqual(sponsor.problems({"brand": "Acme", "category": cat}), [], cat)


class ExperienceSponsor(unittest.TestCase):
    def manifest(self, name: str) -> dict:
        folder = SPACE / name
        path = folder / "experience.json" if (folder / "experience.json").is_file() else folder / "space.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def rules(self, m: dict) -> list[str]:
        try:
            experience.build_experience(m)
            return []
        except PackageError as e:
            return sorted({x[1:x.index("]")] for x in e.errors})

    def test_an_experience_and_a_challenge_may_carry_one(self):
        for name in ("calculator", "daily-challenge"):
            m = self.manifest(name)
            self.assertEqual(self.rules(m), [], name)  # unchanged without it
            m["sponsor"] = {"brand": "Trail Socks Co", "category": "apparel"}
            self.assertEqual(self.rules(m), [], name)

    def test_refusals_name_their_rule(self):
        m = self.manifest("calculator")
        m["sponsor"] = {"brand": "Lucky Bet", "category": "gambling"}
        self.assertEqual(self.rules(m), ["SSV-30.regulated"])
        m["sponsor"] = {"brand": "Acme", "category": "crypto"}
        self.assertEqual(self.rules(m), ["SSV-30.schema"])
        m["sponsor"] = "Acme"
        self.assertEqual(self.rules(m), ["SPK-02.schema"])  # not an object: the experience schema says so

    def test_never_on_a_space(self):
        m = self.manifest("beelabs-space")
        self.assertEqual(self.rules(m), [])
        m["sponsor"] = {"brand": "Trail Socks Co", "category": "apparel"}
        self.assertEqual(self.rules(m), ["SSV-30.where"])


if __name__ == "__main__":
    unittest.main()
