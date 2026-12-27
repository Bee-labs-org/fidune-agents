"""The runtime rule proposal-v1 (W6-01, plan 20261219-2126 phase 23; SSV-06, D-78): emit, stale marks, vectors, the
ui_show path. Run: python3 -m unittest tests.test_proposal"""

from __future__ import annotations

import copy
import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

from fidune_agents import catalogue, kit, proposal
from tools import proposal_vectors, schema_vectors
from fidune_agents.bundle import load_bundle
from tools.schema_rev3_vectors import bundle_doc

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "spec" / "vectors" / "proposal-v1.json"
NOW = proposal_vectors.NOW


def frozen_id(data: dict) -> str:
    """The id formula from spec/frozen-names-w6.md, written out here (not proposal.proposal_id)."""
    body = {k: data[k] for k in ("title", "items", "expires_at", "based_on")}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "p" + hashlib.sha256(raw).hexdigest()[:12]


class VectorFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(VECTORS.read_text(encoding="utf-8"))

    def test_header(self):
        d = self.doc
        self.assertEqual(d["format"], "fidune.proposal-vectors.v1")
        self.assertEqual((d["rule"], d["stale"], d["max_items"], d["max_days"]),
                         ("SSV-06.proposal", "SSV-06.stale", 20, 90))
        self.assertGreaterEqual(len(d["emit"]), 60)
        self.assertGreaterEqual(len(d["mark"]), 8)
        self.assertNotIn("cases", d)

    def test_every_emit_case(self):
        for c in self.doc["emit"]:
            try:
                got = {"item": proposal.emit(copy.deepcopy(c["args"]), self.doc["package"], c["now"], 1)}
            except proposal.ProposalError as e:
                got = {"rules": [e.rule]}
            self.assertEqual(got, c["expect"], c["name"])

    def test_accepted_items_are_valid_catalogue_items_with_the_frozen_id(self):
        n = 0
        for c in self.doc["emit"]:
            if "item" in c["expect"]:
                item = c["expect"]["item"]
                self.assertEqual(catalogue.validate_item(item), [], c["name"])
                self.assertEqual(item["data"]["id"], frozen_id(item["data"]), c["name"])
                self.assertEqual(item["data"]["made_by"], {"creator": "Example Creator",
                                                           "agent": "ai.fidune.example.run-coach"})
                self.assertLessEqual(kit.item_bytes(item), kit.MAX_ITEM_BYTES)
                n += 1
        self.assertGreaterEqual(n, 15)

    def test_every_mark_case(self):
        for c in self.doc["mark"]:
            got, notices = proposal.mark(c["item"], c["current"])
            self.assertEqual(got["data"].get("out_of_date", False), c["expect"]["out_of_date"], c["name"])
            self.assertEqual(notices, c["expect"]["notices"], c["name"])
            rest = {k: v for k, v in got["data"].items() if k != "out_of_date"}
            self.assertEqual(rest, {k: v for k, v in c["item"]["data"].items() if k != "out_of_date"}, c["name"])

    def test_the_file_is_what_the_code_writes(self):
        built = proposal_vectors.doc()
        self.assertEqual(self.doc["emit"], built["cases"])
        self.assertEqual(self.doc["mark"], built["mark"])


class Emit(unittest.TestCase):
    PKG = proposal_vectors.PACKAGE

    def test_the_model_cannot_name_the_maker_or_the_version(self):
        for k, v in (("made_by", {"creator": "A Famous Coach", "agent": "x.y"}), ("based_on", {"package_version": "9.0.0"}),
                     ("id", "pdeadbeef0000"), ("material_sha256", "00" * 32)):
            with self.assertRaises(proposal.ProposalError) as e:
                proposal.emit(proposal_vectors.args(**{k: v}), self.PKG, NOW, 1)
            self.assertIn("code sets id, based_on and made_by", str(e.exception))

    def test_stamps_come_from_the_package(self):
        man = {**copy.deepcopy(self.PKG), "version": "4.0.1", "creator": {"name": "Coach Linh"}, "id": "ai.linh.coach"}
        item = proposal.emit(proposal_vectors.args(material="video"), man, NOW, 2)
        self.assertEqual(item["id"], "proposal:2")
        self.assertEqual(item["data"]["based_on"], {"package_version": "4.0.1", "material": "video",
                                                    "material_sha256": proposal_vectors.SHA_V})
        self.assertEqual(item["data"]["made_by"], {"creator": "Coach Linh", "agent": "ai.linh.coach"})

    def test_same_proposal_same_id_and_a_change_changes_it(self):
        a = proposal.emit(proposal_vectors.args(), self.PKG, NOW, 1)
        b = proposal.emit(proposal_vectors.args(), self.PKG, "2026-12-22T09:00:00Z", 3)
        self.assertEqual(a["data"]["id"], b["data"]["id"])
        c = proposal.emit(proposal_vectors.args(), {**self.PKG, "version": "1.2.1"}, NOW, 1)
        self.assertNotEqual(a["data"]["id"], c["data"]["id"])

    def test_bad_now_is_the_callers_fault(self):
        with self.assertRaises(ValueError) as e:
            proposal.emit(proposal_vectors.args(), self.PKG, "2026-12-21 09:00", 1)
        self.assertNotIsInstance(e.exception, proposal.ProposalError)

    def test_fallback(self):
        item = proposal.emit(proposal_vectors.args(items=proposal_vectors.TWENTY), self.PKG, NOW, 1)
        self.assertEqual(item["fallback"], "Your first week: 20 items, until 2026-12-28")

    def test_a_stale_mark_never_refuses(self):
        item = proposal.emit(proposal_vectors.args(material="workbook"), self.PKG, NOW, 1)
        out, notices = proposal.mark(item, {"package_version": "9.9.9", "materials": {}})
        self.assertEqual((out["data"]["out_of_date"], notices), (True, ["SSV-06.stale"]))
        self.assertEqual(catalogue.validate_item(out), [])
        self.assertNotIn("out_of_date", item["data"])  # the input is not changed


class UIShow(unittest.TestCase):
    """The harness path: a package that declares `proposal` gets it through ui_show; others are unchanged."""

    @classmethod
    def setUpClass(cls):
        man = schema_vectors.m(min_catalogue=6, ui=schema_vectors.ui(proposal={"version": 1}))
        cls.pkg = load_bundle(schema_vectors.bundle_bytes(bundle_doc(man, {})))

    def test_declared_proposal_is_drawn(self):
        item = kit.ui_show(self.pkg, {}, date(2026, 12, 21), "proposal", proposal_vectors.args(), 1, {"card.show"},
                           now=NOW)
        self.assertEqual(item["c"], "proposal")
        self.assertEqual(item["data"]["made_by"], {"creator": "Example Creator", "agent": "example.rev2-base"})
        self.assertEqual(catalogue.validate_item(item), [])

    def test_a_refusal_names_the_rule(self):
        with self.assertRaises(kit.UIError) as e:
            kit.ui_show(self.pkg, {}, date(2026, 12, 21), "proposal", proposal_vectors.args(items=[]), 1,
                        {"card.show"}, now=NOW)
        self.assertEqual(e.exception.rule, "SSV-06.proposal")

    def test_without_now_the_day_starts_at_midnight_utc(self):
        with self.assertRaises(kit.UIError):
            kit.ui_show(self.pkg, {}, date(2026, 12, 29), "proposal", proposal_vectors.args(), 1, {"card.show"})
        self.assertEqual(kit.ui_show(self.pkg, {}, date(2026, 12, 27), "proposal", proposal_vectors.args(), 1,
                                     {"card.show"})["c"], "proposal")

    def test_tool_text_names_proposal_only_when_declared(self):
        self.assertIn("proposal {title, items", kit.ui_show_extra({"proposal": {"version": 1}}))
        self.assertEqual(kit.ui_show_extra({"button": {"version": 1}}), "")
        self.assertNotIn("proposal", kit.ui_show_extra({"flashcards": {"version": 1}}))

    def test_undeclared_proposal_is_refused(self):
        man = schema_vectors.m()
        pkg = load_bundle(schema_vectors.bundle_bytes(bundle_doc(man, {})))
        with self.assertRaises(kit.UIError) as e:
            kit.ui_show(pkg, {}, date(2026, 12, 21), "proposal", proposal_vectors.args(), 1, {"card.show"}, now=NOW)
        self.assertEqual(e.exception.rule, "SUI-01.cards")


if __name__ == "__main__":
    unittest.main()
