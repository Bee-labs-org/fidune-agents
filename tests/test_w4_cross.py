"""W4 cross-lane checks: hosted v1 and the Space SDK (spec/hosted.md, spec/space-sdk.md) against schema revision 3 and
catalogue revision 5 (spec/FORMAT.md, spec/surface.md). Each lane tests its own rules; these pin where they meet."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from fidune_agents import experience, hosted, package, surface
from fidune_agents.hosted_vectors import BASE, man
from fidune_agents.package import PackageError

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
SCHEMAS = ROOT / "fidune_agents"
BIDI = [chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))]
MARKS = ["‎", "‏", "؜"]  # LRM, RLM, ALM: right-to-left text needs them


def scan_title(title: str) -> hosted.Result:
    files = dict(BASE)
    files["hosted.json"] = man(title=title)
    return hosted.scan(files)


def load_experience(manifest: dict):
    d = Path(tempfile.mkdtemp())
    try:
        (d / "experience.json").write_text(json.dumps(manifest), encoding="utf-8")
        return package.load(d)
    finally:
        shutil.rmtree(d)


class HostedTitleBidi(unittest.TestCase):
    """Revision 3 refuses bidi embeddings, overrides and isolates in every string Fidune shows (surface.clean_text);
    the hosted title is one, so it refuses the same set and keeps the same marks."""

    def test_title_refuses_what_clean_text_refuses(self):
        for ch in BIDI:
            self.assertFalse(surface.clean_text(f"Test {ch}game"), hex(ord(ch)))
            r = scan_title(f"Test {ch}game")
            self.assertEqual(r.rules, ["SPC-08.manifest"], hex(ord(ch)))
            self.assertIsNone(r.digest)

    def test_title_keeps_the_marks_clean_text_keeps(self):
        for ch in MARKS:
            self.assertTrue(surface.clean_text(f"משחק {ch}2"), hex(ord(ch)))
            self.assertTrue(scan_title(f"משחק {ch}2").ok, hex(ord(ch)))

    def test_one_bidi_set(self):
        self.assertIs(hosted._BIDI, surface.BIDI)
        self.assertEqual([ch for ch in map(chr, range(0x2000, 0x2100)) if re.search(surface.BIDI, ch)], BIDI)


class ChallengeOpensADailyChallenge(unittest.TestCase):
    """STL-08, D-35: a challenge version 2 card opens a Space daily_challenge experience, never a hosted bundle."""

    def test_experience_ids_share_one_pattern(self):
        agent = json.loads((SCHEMAS / "fidune-agent-v1.schema.json").read_text())
        exp = json.loads((SCHEMAS / "fidune-experience-v1.schema.json").read_text())
        card = json.loads((ROOT / "spec" / "components" / "challenge.v2.schema.json").read_text())
        want = exp["properties"]["id"]["pattern"]
        tools = agent["properties"]["tools"]["properties"]
        self.assertEqual(tools["challenges"]["properties"]["experiences"]["items"]["pattern"], want)
        self.assertEqual(card["properties"]["experience"]["pattern"], want)
        self.assertEqual(exp["properties"]["experiences"]["items"]["pattern"], want)
        # the reference daily challenge's id fits a tools.challenges.experiences entry
        daily = json.loads((SPACE / "daily-challenge" / "experience.json").read_text())
        self.assertEqual(daily["template"], "daily_challenge")
        self.assertRegex(daily["id"], want)

    def test_a_daily_challenge_carries_no_hosted_bundle(self):
        daily = json.loads((SPACE / "daily-challenge" / "experience.json").read_text())
        self.assertIsInstance(load_experience(daily), experience.Experience)
        daily["hosted"] = {"manifest": "0" * 64, "profile": "local", "level": "basic"}
        with self.assertRaises(PackageError) as cm:
            load_experience(daily)
        self.assertTrue(any(e.startswith("[SPC-04.kind]") and "'hosted'" in e for e in cm.exception.errors),
                        cm.exception.errors)

    def test_hosted_templates_are_not_daily_challenges(self):
        self.assertNotIn("daily_challenge", experience.HOSTED_TEMPLATES)
        self.assertEqual(set(hosted.KIND_TEMPLATE.values()), set(experience.HOSTED_TEMPLATES))


if __name__ == "__main__":
    unittest.main()
