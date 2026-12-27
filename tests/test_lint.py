"""Money lints: affiliate and tracking links, paid placement, rewards and time in rankings (plan 20261219-2126 phase 06;
BRD-STU SLS-08, SPC-12; BRD-PLN FPD-8, PNL-13). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fidune_agents import package
from tools import parity
from fidune_agents.cli import main
from fidune_agents.lint import lint, lint_manifest

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"


def rules(lines: list[str]) -> list[str]:
    return [x[1:x.index("]")] for x in lines]


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class Links(unittest.TestCase):
    def m(self, url: str, title: str = "My page") -> dict:
        return {"name": "x", "creator": {"name": "c", "url": "https://example.org"}, "links": [{"title": title, "url": url}]}

    def test_tracking_and_affiliate_parameters_are_errors(self):
        for url in ("https://example.org/p?utm_source=fidune", "https://example.org/?ref=me",
                    "https://www.amazon.com/dp/B000?tag=creator-20", "https://shop.example/x?aff_id=7",
                    "https://example.org/?gclid=abc", "https://example.org/?fbclid=abc&x=1"):
            out = lint_manifest(self.m(url))
            self.assertIn("lint.affiliate", rules(out["errors"]), url)

    def test_shorteners_are_errors(self):
        for url in ("https://bit.ly/abc", "https://amzn.to/xyz", "https://t.co/abc"):
            self.assertIn("lint.affiliate", rules(lint_manifest(self.m(url))["errors"]), url)

    def test_plain_links_pass_and_shops_are_flagged_for_review(self):
        out = lint_manifest(self.m("https://example.org/guide?page=2"))
        self.assertEqual(out, {"errors": [], "notices": []})
        out = lint_manifest(self.m("https://www.etsy.com/shop/maker"))
        self.assertEqual(out["errors"], [])
        self.assertEqual(rules(out["notices"]), ["lint.shop"])

    def test_creator_url_is_checked_too(self):
        m = {"name": "x", "creator": {"name": "c", "url": "https://example.org/?utm_medium=app"}}
        self.assertEqual(rules(lint_manifest(m)["errors"]), ["lint.affiliate"])


class ReviewFixes(unittest.TestCase):
    """Review M4/M5 (2026-12-19): shorteners by host suffix, markers outside the query, wording anywhere in the text,
    share ids and charity sponsorship as notices."""

    def m(self, url: str) -> dict:
        return {"name": "x", "links": [{"title": "t", "url": url}]}

    def test_shorteners_match_by_host_suffix(self):
        for url in ("https://www.bit.ly/abc", "https://go.bit.ly/abc", "https://www.amzn.to/x", "https://tiki.vn/l/abc"):
            self.assertIn("lint.affiliate", rules(lint_manifest(self.m(url))["errors"]), url)
        self.assertEqual(lint_manifest(self.m("https://notbit.ly/abc"))["errors"], [])

    def test_markers_in_path_and_fragment(self):
        for url in ("https://www.amazon.com/dp/B000/ref=sr_1_1", "https://example.org/page#aff=7",
                    "https://example.org/x;tag=creator-20", "https://example.org/p#utm_source=x"):
            self.assertIn("lint.affiliate", rules(lint_manifest(self.m(url))["errors"]), url)
        self.assertEqual(lint_manifest(self.m("https://example.org/reference/guide#section-2"))["errors"], [])

    def test_share_ids_on_youtube_and_spotify_are_notices(self):
        for url in ("https://youtu.be/abc?si=xyz", "https://open.spotify.com/track/1?si=abc",
                    "https://www.youtube.com/watch?v=abc&si=xyz"):
            out = lint_manifest(self.m(url))
            self.assertEqual(out["errors"], [], url)
            self.assertIn("lint.affiliate", rules(out["notices"]), url)
        self.assertIn("lint.affiliate", rules(lint_manifest(self.m("https://example.org/?si=1"))["errors"]))

    def test_wording_anywhere_in_the_package_text(self):
        for text in ("Thanks to our sponsor for the mats", "Great shoes #ad", "This is an affiliate link",
                     "Use my code RUN10 for 10% off", "Pay for the top spot", "Sponsored by a shoe brand"):
            out = lint_manifest({"name": "x"}, {"knowledge/k.md": text})
            self.assertEqual(rules(out["errors"]), ["lint.placement"], text)
        out = lint_manifest({"name": "x"}, {"knowledge/k.md": "Train for a sponsored walk for charity"})
        self.assertEqual((out["errors"], rules(out["notices"])), ([], ["lint.placement"]))
        out = lint_manifest({"name": "x"}, {"instructions.md": "Read https://bit.ly/abc first"})
        self.assertIn("lint.affiliate", rules(out["errors"]))

    def test_scenarios_are_never_scanned(self):
        out = lint_manifest({"name": "x"}, {"tests/scenarios.jsonl": '{"steps": [{"user": "is this #ad?"}]}'})
        self.assertEqual(out, {"errors": [], "notices": []})


class Listings(unittest.TestCase):
    def test_paid_placement_wording_is_an_error(self):
        for text in ("Sponsored coach of the week", "Boost your ranking for $5", "Pay to be featured"):
            self.assertEqual(rules(lint_manifest({"name": "x", "summary": text})["errors"]), ["lint.placement"], text)
        self.assertEqual(lint_manifest({"name": "x", "summary": "A coach for your first 5K"})["errors"], [])

    def test_rewards_and_time_in_rankings_are_errors(self):
        m = json.loads((SPACE / "quiz-ranked" / "experience.json").read_text(encoding="utf-8"))
        self.assertEqual(lint_manifest(m)["errors"], [])
        bad = copy.deepcopy(m)
        bad["summary"] = "Top score wins a gift card"
        self.assertEqual(rules(lint_manifest(bad)["errors"]), ["lint.ranking"])
        bad = copy.deepcopy(m)
        bad["content"]["questions"][0]["prompt"] = "Ranked by time spent in the app"
        self.assertEqual(rules(lint_manifest(bad)["errors"]), ["lint.ranking"])
        unranked = {k: v for k, v in bad.items() if k not in ("ranked", "scoring")}
        self.assertEqual(lint_manifest(unranked)["errors"], [])

    def test_spc12_validator_rule_is_present(self):
        """SPC-12 on this branch (SP-1 PR #4): a ranked experience promising a prize is refused at load."""
        m = json.loads((SPACE / "quiz-ranked" / "experience.json").read_text(encoding="utf-8"))
        m["summary"] = "Win cash every week"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "experience.json").write_text(json.dumps(m), encoding="utf-8")
            with self.assertRaises(package.PackageError) as e:
                package.load(tmp)
        self.assertTrue(any("SPC-12.ranked" in x for x in e.exception.errors))


class Wiring(unittest.TestCase):
    def test_reference_packages_are_clean(self):
        # examples/space/beelabs/ is the W6 pilot content (agents phase 25): Space-table records, not a package; it
        # must never hold a manifest, so every other folder there is still loaded and linted.
        pilot = SPACE / "beelabs"
        self.assertFalse(any((pilot / f).exists() for f in ("experience.json", "space.json", "agent.json")))
        for p in sorted((ROOT / "agents").iterdir()) + sorted(d for d in SPACE.iterdir() if d != pilot):
            out = lint(package.load(p))
            self.assertEqual(out["errors"], [], p.name)

    def test_lints_are_not_part_of_load_so_parity_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "space"
            shutil.copytree(SPACE / "beelabs-space", dst)
            m = json.loads((dst / "space.json").read_text(encoding="utf-8"))
            m["links"][0]["url"] = "https://fidune.ai/?utm_source=space"
            (dst / "space.json").write_text(json.dumps(m), encoding="utf-8")
            package.load(dst)  # loads: the lint is not a load rule
            code, out = run_cli("validate", str(dst))
            self.assertEqual(code, 0, out)
            code, out = run_cli("validate", "--strict", str(dst))
            self.assertEqual(code, 1)
            self.assertIn("[lint.affiliate] links[0].url", out)
            code, out = run_cli("submit", str(dst))
            self.assertEqual(code, 1)
            self.assertIn("lint.affiliate", out)
        self.assertEqual(parity.check(), [])


if __name__ == "__main__":
    unittest.main()
