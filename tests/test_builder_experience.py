"""2026-12-24 SDK gap fixes (BRD-STU v0.17b audit): experience drafts (SBA-10, builder-wire v1.5), the personal Space
document `fidune.userspace.v1` (STD-84), B129 Showcase platforms (SPC-37..45), `launch-kit --link` (SGR-01, SGR-03)
and the skill's rules for them. Each through its entry point: hosted.scan, the CLI (`validate`, `media`,
`launch-kit`), and the skill's scripts/check.sh."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import cli, hosted, social, userspace

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
STARTERS = SKILL / "starters"
QUIZ = STARTERS / "experience-quiz" / "experience.json"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "uspace-refusals-v1.json"


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def quiz(**over) -> bytes:
    m = json.loads(QUIZ.read_text(encoding="utf-8"))
    m.update(over)
    return json.dumps(m).encode("utf-8")


class ExperienceDraftScan(unittest.TestCase):
    def test_a_starter_gives_the_experience_release(self):
        raw = QUIZ.read_bytes()
        r = hosted.scan({"experience.json": raw})
        self.assertEqual(r.problems, [])
        self.assertEqual(r.manifest, {"age": 4, "entry": "experience.json", "files": [
            {"bytes": len(raw), "path": "experience.json", "sha256": hashlib.sha256(raw).hexdigest(),
             "type": "application/json"}], "format": "fidune.hosted.v1", "kind": "experience", "level": "basic",
            "profile": "local", "sdk": "1", "title": "Five quick questions"})
        self.assertEqual(r.digest, hashlib.sha256(hosted.canonical(r.manifest)).hexdigest())

    def test_the_band_comes_from_the_template_and_the_content(self):
        """spec/push.md "Experience drafts": 4 unless the experience shows outside content or names an audience above
        18; each signal alone raises it to 17."""
        base = json.loads(QUIZ.read_text(encoding="utf-8"))
        self.assertEqual(base["audience"], {"min_age": 18})
        self.assertEqual(hosted.experience_age(base), 4)
        for name, over, want in [
                ("media_collection template", {"template": "media_collection"}, 17),
                ("youtube media", {"media": [{"provider": "youtube", "kind": "video", "id": "aqz-KE-bpKQ", "title": "A"}]}, 17),
                ("empty media", {"media": []}, 4),
                ("links", {"links": [{"title": "More", "url": "https://example.com"}]}, 17),
                ("empty links", {"links": []}, 4),
                ("creator url", {"creator": {"name": "Ex", "url": "https://example.com"}}, 17),
                ("creator without url", {"creator": {"name": "Ex"}}, 4),
                ("audience 19", {"audience": {"min_age": 19}}, 17),
                ("audience 21", {"audience": {"min_age": 21}}, 17),
                ("audience 18", {"audience": {"min_age": 18}}, 4)]:
            with self.subTest(name):
                m = dict(base, **over)
                self.assertEqual(hosted.experience_age(m), want)
                if "template" in over:
                    continue  # a quiz is no media collection; the vector valid-media-collection-youtube scans one
                r = hosted.scan_experience(json.dumps(m).encode("utf-8"))  # through the scan: valid, same band
                self.assertEqual((r.problems, r.manifest["age"]), ([], want))

    def test_each_starter_band(self):
        for folder in sorted(STARTERS.glob("experience-*")):
            if folder.name == "experience-media-collection":
                continue
            with self.subTest(folder.name):
                self.assertEqual(hosted.scan(str(folder)).manifest["age"], 4)

    def test_every_template_starter_but_fidune_media_passes(self):
        for folder in sorted(STARTERS.glob("experience-*")):
            with self.subTest(folder.name):
                r = hosted.scan(str(folder))
                if folder.name == "experience-media-collection":
                    self.assertEqual(r.rules, ["SBA-10.experience"])
                else:
                    self.assertEqual(r.problems, [], r.problems)

    def test_order_the_first_of_size_json_kind_ends_the_scan(self):
        self.assertEqual(hosted.scan({"experience.json": b"{" + b" " * 70000}).rules, ["bundle.size"])
        self.assertEqual(hosted.scan({"experience.json": b'{"a": 1,'}).rules, ["SPK-02.schema"])
        self.assertEqual(hosted.scan({"experience.json": quiz(template="house")}).rules, ["SBA-10.experience"])
        self.assertEqual(hosted.scan({"experience.json": quiz(kind="space")}).rules, ["SBA-10.experience"])

    def test_experience_rules_and_secrets_are_named_on_experience_json(self):
        r = hosted.scan({"experience.json": quiz(audience={"min_age": 12}, summary="key AKIAIOSFODNN7EXAMPLE here")})
        self.assertIn("SAG-04.min_age", r.rules)
        self.assertIn("SPC-08.secret", r.rules)
        self.assertTrue(all(p.split("] ", 1)[1].startswith("experience.json: ") for p in r.problems), r.problems)
        self.assertIsNone(r.digest)

    def test_duplicate_keys_are_refused(self):
        raw = QUIZ.read_bytes().replace(b'"format"', b'"version": "1.0.0", "format"', 1)
        self.assertIn("SPK-02.schema", hosted.scan({"experience.json": raw}).rules)

    def test_another_file_beside_it_is_a_hosted_bundle_without_its_manifest(self):
        self.assertIn("SPC-08.manifest", hosted.scan({"experience.json": QUIZ.read_bytes(), "a.txt": b"x"}).rules)


class ExperienceDraftVectors(unittest.TestCase):
    def test_every_case_replays_and_push_matches(self):
        from fidune_agents import remote
        doc = json.loads((ROOT / "spec" / "vectors" / "experience-draft-v1.json").read_text(encoding="utf-8"))
        self.assertEqual((doc["format"], doc["wire"], doc["max_bytes"]),
                         ("fidune.experience-draft-vectors.v1", "builder-wire v1.5", hosted.MAX_EXPERIENCE))
        self.assertEqual(len(doc["templates"]), 11)
        rules = set()
        for c in doc["cases"]:
            with self.subTest(c["name"]):
                files = {p: base64.b64decode(b) for p, b in c["files"].items()}
                r = hosted.scan(files)
                self.assertEqual(r.rules, c["expect"]["problems"])
                rules |= set(r.rules)
                if not r.rules:
                    self.assertEqual((r.digest, r.manifest), (c["expect"]["digest"], c["expect"]["manifest"]))
        self.assertEqual(rules, {"bundle.size", "SPK-02.schema", "SBA-10.experience", "SPC-08.secret", "SPC-08.manifest"})
        self.assertEqual(sum(1 for c in doc["cases"] if not c["expect"]["problems"]), 16,
                         "ten templates + the limit + five content-band cases")
        ages = {c["name"]: c["expect"]["manifest"]["age"] for c in doc["cases"] if not c["expect"]["problems"]}
        self.assertEqual(sorted(n for n, a in ages.items() if a == 17), [
            "valid-media-collection-youtube", "valid-quiz-audience-21", "valid-quiz-with-creator-url",
            "valid-quiz-with-links"])
        self.assertEqual(set(ages.values()), {4, 17})
        (p,) = doc["push"]
        plan = remote.plan_of({k: base64.b64decode(v) for k, v in p["files"].items()})
        self.assertEqual((plan["declare"], plan["digest"]), (p["expect"]["declare"], p["expect"]["digest"]))


class PersonalSpace(unittest.TestCase):
    def test_the_cloud_golden_refusals(self):
        """Every case of the cloud's uspace-refusals-v1.json (readUserDoc): the same rule, or accepted."""
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(doc["doc_format"], userspace.FORMAT)
        self.assertGreater(len(doc["cases"]), 100)
        for c in doc["cases"]:
            with self.subTest(c["name"]):
                self.assertEqual(userspace.rule_of(c["doc"]), c.get("rule"))

    def test_rule_names_are_the_servers(self):
        self.assertEqual(set(userspace.MESSAGES), set(userspace.DOC_RULES))

    def test_validate_the_starter_and_a_refusal(self):
        code, out, _ = run("validate", "--strict", "--pii", str(STARTERS / "personal-space"))
        self.assertEqual(code, 0, out)
        self.assertIn("Enter it in the Fidune app", out)
        with tempfile.TemporaryDirectory() as t:
            doc = json.loads((STARTERS / "personal-space" / "userspace.json").read_text())
            doc["showcase"]["media"][0]["provider"] = "myspace"
            p = Path(t) / "mine.json"
            p.write_text(json.dumps(doc))
            code, out, _ = run("validate", str(p))
            self.assertEqual(code, 1)
            self.assertIn("[userspace.media] userspace.json:", out)
            doc = json.loads((STARTERS / "personal-space" / "userspace.json").read_text())
            doc["about"] = "Write to me at sam.lee@example.com"
            p.write_text(json.dumps(doc))
            code, out, _ = run("validate", "--pii", str(p))
            self.assertEqual(code, 1)
            self.assertIn("[SPK-06.pii] about", out)

    def test_check_sh_takes_a_personal_space(self):
        r = subprocess.run(["sh", str(SKILL / "scripts" / "check.sh"), str(STARTERS / "personal-space")],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("(personal Space: the owner enters it in the Fidune app; nothing is uploaded)", r.stdout)


class Showcase(unittest.TestCase):
    def test_the_list_is_the_vector_and_the_clouds(self):
        data = social.FILE.read_bytes()
        self.assertEqual((ROOT / "spec" / "vectors" / "social-platforms-v1.json").read_bytes(), data)

    def test_media_showcase_takes_every_platform_in_force(self):
        for url, want in [
            ("https://x.com/fidune/status/1234567890", {"provider": "x", "kind": "post", "id": "1234567890"}),
            ("https://www.youtube.com/channel/UC1234567890123456789012",
             {"provider": "youtube", "kind": "channel", "id": "UC1234567890123456789012"}),
            ("https://www.instagram.com/p/Cabcdef123/", {"provider": "instagram", "kind": "post", "id": "Cabcdef123"}),
            ("https://youtu.be/aqz-KE-bpKQ", {"provider": "youtube", "kind": "video", "id": "aqz-KE-bpKQ"}),
        ]:
            with self.subTest(url):
                code, out, _ = run("media", "--showcase", url)
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out), want)
                self.assertTrue(social.id_ok(want["provider"], want["kind"], want["id"]))

    def test_media_refuses_embed_code_and_unknown_sites(self):
        code, out, _ = run("media", "--showcase", '<blockquote class="twitter-tweet">')
        self.assertEqual((code, "embed code" in out), (1, True))
        code, out, _ = run("media", "--showcase", "https://example.com/post/1")
        self.assertEqual(code, 1)
        self.assertIn("showcase.links", out)

    def test_package_media_stays_youtube_and_tiktok(self):
        code, out, _ = run("media", "https://x.com/fidune/status/1234567890")
        self.assertEqual(code, 1)
        self.assertIn("Showcase only", out)

    def test_platforms_switched_off_are_refused(self):
        off = [p for p in social.platforms() if not p["on"] and p["kinds"]]
        self.assertTrue(off)
        for p in off:
            kind = next(iter(p["kinds"]))
            self.assertFalse(social.id_ok(p["id"], kind, "abc"))


class LaunchKitLink(unittest.TestCase):
    KIT = STARTERS / "launch-kit"

    def test_fills_every_link_with_the_permanent_link(self):
        code, out, _ = run("launch-kit", str(self.KIT), "--link", "https://fidune.ai/s/u-abcdefghijklmn")
        self.assertEqual(code, 0)
        self.assertNotIn("{space_link}", out)
        self.assertGreaterEqual(out.count("https://fidune.ai/s/u-abcdefghijklmn"), 5)  # newsletter, 3 posts, bio
        self.assertIn("Fidune never posts for you", out)

    def test_refuses_a_username_address_and_other_links(self):
        for link in ("https://fidune.ai/s/@walks", "https://example.com/s/u-abcdefghijklmn",
                     "https://fidune.ai/s/u-abcdefghijklmn?x=1", "http://fidune.ai/s/u-abcdefghijklmn"):
            with self.subTest(link):
                code, _, err = run("launch-kit", str(self.KIT), "--link", link)
                self.assertEqual(code, 1)
                self.assertIn("--link", err)

    def test_a_failing_kit_is_not_filled(self):
        with tempfile.TemporaryDirectory() as t:
            doc = json.loads((self.KIT / "launch-kit.json").read_text())
            doc["bio_line"] = doc["bio_line"].replace("{space_link}", "")
            p = Path(t) / "launch-kit.json"
            p.write_text(json.dumps(doc))
            code, _, err = run("launch-kit", str(p), "--link", "https://fidune.ai/s/u-abcdefghijklmn")
            self.assertEqual(code, 1)
            self.assertIn("[SGR-03.link] bio_line", err)


class SkillRules(unittest.TestCase):
    def setUp(self):
        self.skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    def test_skill_says_how_each_new_thing_is_made(self):
        for words in ("experience.json", "personal Space", "about 1 MiB", "No local preview of a template experience",
                      "rules/personal-space.md", "rules/events.md", "starters/personal-space"):
            self.assertIn(words, self.skill)
        events = (SKILL / "rules" / "events.md").read_text(encoding="utf-8")
        for words in ("creator_event_put", "creator_drop_put", "two different admins", "tools.challenges.experiences"):
            self.assertIn(words, events)
        ps = (SKILL / "rules" / "personal-space.md").read_text(encoding="utf-8")
        for words in ("edited in the Fidune app", "<space id>.h<n>", "Follower numbers", "media --showcase"):
            self.assertIn(words, ps)


if __name__ == "__main__":
    unittest.main()
