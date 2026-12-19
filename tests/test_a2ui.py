"""A2UI and surface robustness (review 2026-12-19: H4, L1, L7, M2, M5). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import unittest

from fidune_agents import a2ui, kit, surface

DECL4 = {"components": {"checklist": 1, "slider": 1, "media_card": 1}, "actions": []}


def a2(components, root="root"):
    return [{"surfaceUpdate": {"surfaceId": "s", "components": [{"id": i, "component": c} for i, c in components]}},
            {"beginRendering": {"surfaceId": "s", "root": root}}]


class NoCrash(unittest.TestCase):
    def test_huge_integer_slider_bound(self):
        out = a2ui.to_surface(a2([("root", {"Slider": {"minValue": 0, "maxValue": 10 ** 400}})]), 4, DECL4)
        self.assertFalse(out["ok"])
        self.assertIn("SUI-01.surface", [r["rule"] for r in out["refusals"]])

    def test_nan_and_infinite_bounds(self):
        for v in (float("nan"), float("inf"), -float("inf")):
            out = a2ui.to_surface(a2([("root", {"Slider": {"minValue": 0, "maxValue": v}})]), 4, DECL4)
            self.assertFalse(out["ok"])

    def test_a_10000_deep_a2ui_chain(self):
        comps = [("root" if i == 0 else f"c{i}", {"Column": {"children": {"explicitList": [f"c{i + 1}"]}}})
                 for i in range(10000)] + [("c10000", {"Text": {"text": {"literalString": "x"}}})]
        out = a2ui.to_surface(a2(comps), 1, DECL4)
        self.assertFalse(out["ok"])

    def test_a_5000_deep_surface(self):
        node = {"text": "leaf"}
        for _ in range(5000):
            node = {"layout": "stack", "children": [node]}
        out = surface.check({"surface": 1, "root": node}, 1, DECL4)
        self.assertFalse(out["ok"])
        self.assertLessEqual(len(out["refusals"]), surface.MAX_REFUSALS + 1)
        self.assertEqual(surface.fallback_text(node), "")

    def test_unhashable_c_and_v(self):
        for bad in ({"c": ["x"], "v": 1}, {"c": {"x": 1}, "v": 1}, {"c": "button", "v": [1]}, {"c": "button", "v": 1.5}):
            item = {**bad, "id": "x", "data": {}, "fallback": "f"}
            out = surface.check({"surface": 1, "root": {"layout": "stack", "children": [item]}}, 4, DECL4)
            self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.surface"], bad)

    def test_wide_fan_out_is_bounded(self):
        out = surface.check({"surface": 1, "root": {"layout": "stack", "children": [7] * 100000}}, 1, DECL4)
        self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.caps"])  # over MAX_INPUT_BYTES (EIF-B H2)
        out = surface.check({"surface": 1, "root": {"layout": "stack", "children": [7] * 30000}}, 1, DECL4)
        self.assertEqual(len(out["refusals"]), surface.MAX_REFUSALS + 1)
        out = a2ui.to_surface([{"bogus": {}}] * 100000, 1, DECL4)
        self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.caps"])
        out = a2ui.to_surface([{"bogus": {}}] * 5000, 1, DECL4)
        self.assertLessEqual(len(out["refusals"]), 2 * surface.MAX_REFUSALS + 2)

    def test_bool_columns(self):
        out = surface.check({"surface": 1, "root": {"layout": "grid", "columns": True, "children": [{"text": "a"}]}}, 1, DECL4)
        self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.surface"])


class CheckBox(unittest.TestCase):
    def test_checkbox_is_a_checklist(self):
        out = a2ui.to_surface(a2([("root", {"CheckBox": {"label": {"literalString": "Stretch"},
                                                          "value": {"literalBoolean": False}}})]), 4, DECL4)
        self.assertTrue(out["ok"], out["refusals"])
        item = out["surface"]["root"]["children"][0]
        self.assertEqual((item["c"], item["data"]["items"]), ("checklist", [{"id": "i1", "label": "Stretch", "done": False}]))

    def test_bound_label_is_refused(self):
        out = a2ui.to_surface(a2([("root", {"CheckBox": {"label": {"path": "/l"}}})]), 4, DECL4)
        self.assertIn("SUI-02.binding", [r["rule"] for r in out["refusals"]])


class Links(unittest.TestCase):
    def test_links_are_refused(self):
        for t in ("mailto:a@b.c", "call tel:123", "sms:+15551234", "go foo://x", "[here](x)", "visit example.com",
                  "exa​mple.com", "&#x3c;b&#x3e;", "fidune.ai/x", "javascript:alert(1)"):
            self.assertFalse(surface.clean_text(t), t)
        for t in ("Node.js is fine", "3.5 km", "e.g. today", "Hotel: room 3", "data: 5 sessions", "Week 1: 2 of 3"):
            self.assertTrue(surface.clean_text(t), t)


class MediaCard(unittest.TestCase):
    MEDIA = {"id": "ab" * 32, "kind": "video", "title": "Squat demo", "rights": {"owner": "The creator", "licence": "own"}}

    def test_only_package_media_with_package_text(self):
        manifest = {"ui": {"components": {"media_card": {"version": 1}}}, "content": {"media": [self.MEDIA]}}
        decl = surface.declared_of(manifest)
        good = {"c": "media_card", "v": 1, "id": "m", "data": kit.media_card_data(self.MEDIA), "fallback": "Squat demo"}
        root = {"layout": "stack", "children": [good]}
        self.assertTrue(surface.check({"surface": 1, "root": root}, 4, decl)["ok"])
        for change in ({"title": "Free money"}, {"rights": "mine"}, {"media": "cd" * 32}):
            bad = {**good, "data": {**good["data"], **change}}
            out = surface.check({"surface": 1, "root": {"layout": "stack", "children": [bad]}}, 4, decl)
            self.assertEqual([r["rule"] for r in out["refusals"]], ["SNX-05.media"], change)

    def test_builder_refuses_an_unknown_id(self):
        class P:
            manifest = {"content": {"media": [MediaCard.MEDIA]}}
        self.assertEqual(kit.media_card(P, "ab" * 32, 1)["data"]["title"], "Squat demo")
        with self.assertRaises(kit.UIError):
            kit.media_card(P, "cd" * 32, 1)


if __name__ == "__main__":
    unittest.main()
