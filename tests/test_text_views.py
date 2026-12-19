"""EIF-B review 2026-12-20: text views (H1, M1), the surface cost cap (H2), odd shapes (L3), visible rights (L4)."""

import unittest

from fidune_agents import a2ui, catalogue, media, rules, surface

DECL = {"components": {"button": 1}, "actions": []}


class Views(unittest.TestCase):
    def test_two_views(self):
        self.assertEqual(rules.views("plain"), ("plain",))
        self.assertEqual(rules.views("x\u0301mailto:"), ("xmailto:", "x mailto:"))
        self.assertEqual(rules.views("caf\u00e9.com"), ("cafe.com", "cafe .com"))
        self.assertEqual(rules.views("a\x1fb"), ("a b",))

    def test_links_behind_marks_and_format_characters(self):
        for t in ("x\u0301mailto:a@b.c", "x\u0301javascript:alert(1)", "example.c\u00f3m", "\u0301example.com",
                  "e\u0301\ufe0fhttp://evil.com", "\u00e1https://x", "\u00e1www.evil.com", "x\u094dhttps://x",
                  "x\u20e3https://x", "exa\u200bmple.com"):
            self.assertFalse(surface.clean_text(t), t)
        for t in ("Vi\u1ec7t Nam", "\u2764\ufe0f", "metadata: kept", "ok"):
            self.assertTrue(surface.clean_text(t), t)

    def test_controls_refused_in_surface_text(self):
        self.assertFalse(surface.clean_text("<\x1fscript>"))
        self.assertFalse(surface.clean_text("\x1f"))
        self.assertTrue(surface.clean_text("a\tb\nc"))

    def test_trim_is_white_space_only(self):
        self.assertEqual(rules.trim("\u3000 a\xa0"), "a")
        self.assertEqual(rules.trim("\x1fa"), "\x1fa")

    def test_package_rules_read_both_views(self):
        self.assertTrue(rules.search(rules.URL, "x\u0301javascript:alert(1)"))
        self.assertEqual(rules.pressure_hits("Please come\u200b back"), 1)
        self.assertEqual(rules.pii_hits("j\u00e9r\u00f4me@example.com"), 1)
        self.assertEqual(rules.pressure_hits("Guiltless"), 0)

    def test_visible(self):
        self.assertFalse(rules.visible("\u200b\u200c\u200d"))
        self.assertFalse(rules.visible("\u0301 "))
        self.assertTrue(rules.visible("\u00c1"))
        self.assertFalse(media.rights_text_ok("\u200b\ufeff"))


class PackageControls(unittest.TestCase):
    def test_spk_03_control(self):
        errors = []
        rules.declarative({"name": "a\x1fb", "ok": "a\tb\nc\r", "k\x01": 1}, "manifest", errors)
        self.assertEqual([e.split("]")[0] + "]" for e in errors], ["[SPK-03.control]", "[SPK-03.control]"])
        errors = []
        rules.text_rules("Knowledge\x1c text", "knowledge/a.md", errors, False)
        self.assertEqual(errors[0].split("]")[0], "[SPK-03.control")
        errors = []
        rules.text_rules("Fine\ttext\r\n", "knowledge/a.md", errors, False)
        self.assertEqual(errors, [])


class Caps(unittest.TestCase):
    def test_huge_input_refused_whole(self):
        big = {"surface": 1, "root": {"text": "[" * 500000}}
        out = surface.check(big, 2, DECL)
        self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.caps"])
        self.assertEqual([r["rule"] for r in a2ui.to_surface([{"x": "[" * 70000}], 2, DECL)["refusals"]],
                         ["SUI-01.caps"])

    def test_replacement_text_cut_before_tests(self):
        leaf = surface._Checker(2, DECL).text_leaf("  " + "[" * 60000)
        self.assertEqual(leaf, {"text": "[" * 280})


class OddShapes(unittest.TestCase):
    def test_no_crash(self):
        self.assertTrue(catalogue.validate_item({"c": "a" * 5000, "v": 1, "id": "x", "data": {}, "fallback": "f"}))
        out = surface.check({"surface": 1, "root": {"c": "button", "v": 1, "id": "b", "data": {"label": "Go",
                             "action": "reply"}, "fallback": "Go"}}, 2, {"components": {"button": "x"}, "actions": []})
        self.assertEqual([r["rule"] for r in out["refusals"]], ["SUI-01.cards"])
        msgs = [{"surfaceUpdate": {"surfaceId": "s", "components": [
            {"id": "root", "component": {"Button": {"child": {"a": 1}, "action": {"name": "reply"}}}}]}}]
        self.assertFalse(a2ui.to_surface(msgs, 2, DECL)["ok"])


if __name__ == "__main__":
    unittest.main()
