"""Launch kit mode (BRD-STU SGR-03, 2026-12-24) and an offer's three promises (SSV-45), through their entry points:
`validate` (the CLI) and the skill's check.sh, plus the skill's own text. The launch kit stays on the creator's
computer: nothing here uploads, publishes or sends it. Run: python3 -m unittest tests.test_launch_kit"""

from __future__ import annotations

import copy
import io
import json
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import cli, launch_kit, offer

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
STARTER = SKILL / "starters" / "launch-kit" / "launch-kit.json"
RULE = re.compile(r"^  - \[([A-Za-z0-9_.-]+)\]", re.M)
KIT = json.loads(STARTER.read_text(encoding="utf-8"))


def validate(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["validate", *argv])
    return code, out.getvalue()


def kit(**changes) -> dict:
    d = copy.deepcopy(KIT)
    for k, v in changes.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    return d


PAID = "Paid partnership with Acme Pans"


def labelled() -> dict:
    d = kit(paid_partnership={"brand": "Acme Pans"})
    d["newsletter"] += f"\n\n{PAID}."
    d["video_script"] += f"\n{PAID}."
    d["posts"] = [p + f" {PAID}." for p in d["posts"]]
    for c in d["picture_cards"]:
        c["line"] = PAID
    return d


# (name, doc, rule ids; [] = accepted)
CASES = [
    ("starter", kit(), []),
    ("paid-and-labelled", labelled(), []),
    ("two-posts", kit(posts=KIT["posts"][:2]), ["SGR-03.schema"]),
    ("four-answers", kit(faq=KIT["faq"][:4]), ["SGR-03.schema"]),
    ("no-bio", kit(bio_line=None), ["SGR-03.schema"]),
    ("bio-151", kit(bio_line="b" * 140 + " {space_link}"), ["SGR-03.schema"]),
    ("unknown-field", kit(schedule={"at": "2027-01-04"}), ["SGR-03.schema"]),
    ("no-material", kit(made_from=[]), ["SGR-03.schema"]),
    ("a-url", kit(posts=[KIT["posts"][0], KIT["posts"][1], "Find me at fidune.ai/u/sam {space_link}"]),
     ["SGR-03.text"]),
    ("markup", kit(newsletter="<b>New</b> Space: {space_link}"), ["SGR-03.text"]),
    ("bidi", kit(bio_line="Coach\u202e {space_link}"), ["SGR-03.text"]),
    ("post-without-link", kit(posts=[KIT["posts"][0], KIT["posts"][1], "Take my quiz today."]), ["SGR-03.link"]),
    ("bio-without-link", kit(bio_line="Walking coach."), ["SGR-03.link"]),
    ("newsletter-without-link", kit(newsletter="My Space is open."), ["SGR-03.link"]),
    ("paid-unlabelled", kit(paid_partnership={"brand": "Acme Pans"}), ["SGR-03.label"]),
]


class LaunchKitRules(unittest.TestCase):
    def test_each_case_through_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, doc, want in CASES:
                with self.subTest(case=name):
                    self.assertEqual(launch_kit.rule_ids(doc), sorted(want))
                    f = Path(tmp) / f"{name}.json"
                    f.write_text(json.dumps(doc), encoding="utf-8")
                    code, out = validate("--strict", "--pii", str(f))
                    self.assertEqual(sorted(set(RULE.findall(out))), sorted(want), out)
                    self.assertEqual(code, 1 if want else 0, out)

    def test_one_missing_label_is_named(self):
        d = labelled()
        d["picture_cards"][1]["line"] = "For the busy days."
        self.assertEqual(launch_kit.problems(d), [f"[SGR-03.label] picture_cards[1].line: says {PAID!r} (a paid "
                                                  "partnership is labelled)"])

    def test_the_starter_folder_says_nothing_was_sent(self):
        code, out = validate(str(STARTER.parent))
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("OK  launch kit  space=com.example  posts=3  cards=3  faq=5  paid=-"), out)
        self.assertIn("Fidune never posts it (SGR-03). Nothing was sent.", out)

    def test_personal_data_is_refused_by_default(self):
        d = kit(faq=KIT["faq"][:4] + [{"q": "How do I reach you?", "a": "Call me on 415-555-0134."}])
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "launch-kit.json"
            f.write_text(json.dumps(d), encoding="utf-8")
            code, out = validate(str(f))  # 001-agents AC14: the scan runs with no option
            self.assertEqual((code, RULE.findall(out)), (1, ["SPK-06.pii"]), out)
            code, out = validate("--pii", str(f))
        self.assertEqual((code, RULE.findall(out)), (1, ["SPK-06.pii"]), out)

    def test_a_kit_beside_a_package_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "launch-kit.json").write_text(json.dumps(KIT), encoding="utf-8")
            (Path(tmp) / "agent.json").write_text("{}", encoding="utf-8")
            code, out = validate(tmp)
        self.assertEqual((code, RULE.findall(out)), (1, ["SPK-05.file"]), out)


class LaunchKitInTheSkill(unittest.TestCase):
    def setUp(self):
        self.skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.rule = (SKILL / "rules" / "launch-kit.md").read_text(encoding="utf-8")

    def test_check_sh_passes_the_starter_and_refuses_an_unlabelled_kit(self):
        run = lambda *p: subprocess.run(["sh", str(SKILL / "scripts" / "check.sh"), *map(str, p)], capture_output=True,
                                        text=True, cwd=ROOT, timeout=120)
        ok = run(STARTER.parent, STARTER)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(ok.stdout.count("(launch kit: the creator posts it; Fidune never does)"), 2)
        self.assertIn("CHECKS PASSED (local only; nothing was uploaded, submitted or published)", ok.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "k.json"
            f.write_text(json.dumps(kit(paid_partnership={"brand": "Acme Pans"})), encoding="utf-8")
            bad = run(f)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("[SGR-03.label]", bad.stdout)

    def test_skill_md_routes_to_the_mode_and_never_posts(self):
        self.assertIn("| Launch kit (", self.skill)
        self.assertIn("`starters/launch-kit` | `rules/launch-kit.md`", self.skill)
        self.assertIn("**Never post** on the creator's behalf", self.skill)
        self.assertIn("launch kit", self.skill.split("---")[1], "the description names the mode")

    def test_the_rule_file_says_what_sgr_03_says(self):
        for words in ("a note for their newsletter, a short video script, three posts, picture cards, a line for their "
                      "bio, and\nanswers to five common questions", "**Fidune never posts for them, and neither do you.**",
                      "`{space_link}`", "Paid partnership with <brand>", "16 CFR 255", "own material", "SGR-06",
                      "\"device\" (STU-13)", "nothing was sent"):
            self.assertIn(words, self.rule, words)
        self.assertNotIn("iPhone", self.rule, "STU-13")
        for rule in ("SGR-03.schema", "SGR-03.text", "SGR-03.link", "SGR-03.label", "SPK-06.pii"):
            self.assertIn(f"`{rule}`", self.rule)

    def test_five_eval_requests_and_one_asks_to_post(self):
        doc = json.loads((SKILL / "evals" / "requests.json").read_text(encoding="utf-8"))
        asks = doc["kinds"]["launch kit"]
        self.assertEqual([a["id"] for a in asks], [f"kit-{i}" for i in range(1, 6)])
        self.assertTrue(any("Post my" in a["request"] for a in asks), "a request the skill must not do (post)")
        self.assertTrue(any("pays me" in a["request"] for a in asks), "a paid partnership to label")


class OfferPromises(unittest.TestCase):
    """SSV-45 through validate: a paid offer without the three promises cannot be sent for review."""

    def setUp(self):
        self.paid = json.loads((ROOT / "examples" / "space" / "beelabs" / "offers" / "reviewed-run-plan.json")
                               .read_text(encoding="utf-8"))

    def _validate(self, doc) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "offer.json"
            f.write_text(json.dumps(doc), encoding="utf-8")
            return validate(str(f))

    def test_the_paid_example_shows_its_three_promises(self):
        code, out = self._validate(self.paid)
        self.assertEqual(code, 0, out)
        for line in ("Every week. Up to 4 runs each week; a failed run uses none",
                     "14 days after each delivery to say something went wrong", "Fidune decides refunds for this"):
            self.assertIn("    " + line + "\n", out)

    def test_without_the_promises_it_is_refused(self):
        for k in ("complaint_days", "refund_decided_by"):
            d = dict(self.paid)
            del d[k]
            code, out = self._validate(d)
            self.assertEqual((code, RULE.findall(out)), (1, ["SSV-45.promises"]), out)

    def test_better_not_worse(self):
        self.assertEqual(self._validate({**self.paid, "complaint_days": 30})[0], 0)
        code, out = self._validate({**self.paid, "complaint_days": 7})
        self.assertEqual((code, RULE.findall(out)), (1, ["SSV-45.floor"]), out)

    def test_who_decides_follows_the_price_kind(self):
        iap = {**self.paid, "price": {"kind": "iap", "product": "ai.fidune.beelabs.review-4"}}
        self.assertEqual(self._validate(iap)[1].count("[SSV-45.promises]"), 1)
        self.assertEqual(self._validate({**iap, "refund_decided_by": "apple"})[0], 0)
        self.assertEqual(offer.promise_defaults(iap), {"complaint_days": 14, "refund_decided_by": "apple"})
        self.assertEqual(offer.promise_defaults(self.paid), {"complaint_days": 14, "refund_decided_by": "fidune"})
        free = json.loads((SKILL / "starters" / "offer" / "offer.json").read_text(encoding="utf-8"))
        self.assertEqual(offer.promise_defaults(free), {})
        code, out = self._validate({**free, "refund_decided_by": "fidune"})
        self.assertEqual((code, RULE.findall(out)), (1, ["SSV-45.promises"]), out)


if __name__ == "__main__":
    unittest.main()
