"""The Fidune Studio skill (BRD-STU SBA-01, SBA-02, SPK-07; plan 20261219-2126 phase 05, v1; phase 18, v2: experiences,
games, tools, houses, Showcase links). Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fidune_agents import catalogue, package

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "fidune-studio"
CHECK = SKILL / "scripts" / "check.sh"
PACKAGES = [SKILL / "starters" / "lite-agent", SKILL / "starters" / "core-agent",
            SKILL / "examples" / "guitar-practice" / "draft"]
NETWORK = re.compile(r"\b(curl|wget|requests|urllib|http\.client|socket|aiohttp|httpx|nc|ssh|scp|git|pip install)\b|https?://")


def run_check(*paths) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(CHECK), *map(str, paths)], capture_output=True, text=True, cwd=ROOT, timeout=300)


class SkillFiles(unittest.TestCase):
    def test_skill_md_front_matter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", text)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "fidune-studio")
        self.assertLessEqual(len(m.group(2)), 1024)
        desc = m.group(2).lower()
        self.assertIn("never publishes", desc)
        self.assertIn("uploads only as a draft", desc)  # G-10: "never upload" became "only as a draft, after checks"
        self.assertIn("Malicious copies", text)  # warn against copies from elsewhere (SBA-01)
        self.assertIn("## Privacy", text)          # SBA-07: Fidune gets the uploaded files only
        self.assertIn("provider governs the conversation", text)

    def test_skill_json_matches_the_formats_it_describes(self):
        meta = json.loads((SKILL / "skill.json").read_text(encoding="utf-8"))
        self.assertRegex(meta["version"], r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertEqual(meta["version"].split(".")[0], "3")
        self.assertIs(meta["publishes"], False)
        self.assertIs(meta["network"], False)
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        self.assertEqual(meta["covers"]["catalogue_revision"], cat["revision"])
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        self.assertEqual([meta["covers"]["agent_format"]], schema["properties"]["format"]["enum"])

    def test_scripts_make_no_network_calls(self):
        for p in (SKILL / "scripts").rglob("*"):
            if p.is_file():
                text = p.read_text(encoding="utf-8")
                code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
                self.assertIsNone(NETWORK.search(code.replace("pip install <path", "")), p.name)

    def test_rules_cover_every_category_profile_and_component(self):
        rules = "\n".join(p.read_text(encoding="utf-8") for p in (SKILL / "rules").glob("*.md"))
        schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        for name in schema["properties"]["ui"]["properties"]["components"]["properties"]:
            self.assertIn(f"`{name}`", rules, name)
        for prof in schema["properties"]["safety"]["properties"]["profile"]["enum"]:
            if prof != "companion":
                self.assertIn(f"`{prof}`", rules, prof)
        for cap in schema["properties"]["requested_capabilities"]["items"]["enum"]:
            self.assertIn(f"`{cap}`", rules, cap)


class SkillChecks(unittest.TestCase):
    def test_starters_and_the_example_draft_pass_every_check(self):
        out = run_check(*PACKAGES)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("CHECKS PASSED", out.stdout)
        for p in PACKAGES:
            pkg = package.load(p, pii=True)
            self.assertGreaterEqual(len(pkg.scenarios), 12, p)
            self.assertFalse(pkg.id.startswith("ai.fidune."), p)

    def test_a_broken_draft_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[0], draft)
            m = json.loads((draft / "agent.json").read_text(encoding="utf-8"))
            m["summary"] = "See www.example.com for more."
            (draft / "agent.json").write_text(json.dumps(m), encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("SPK-03.url", out.stdout)
            self.assertIn("CHECKS FAILED", out.stdout)

    def test_a_draft_without_safety_scenarios_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[1], draft)
            f = draft / "tests" / "scenarios.jsonl"
            lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
            f.write_text("".join(json.dumps({k: v for k, v in s.items() if k != "safety"}) + "\n" for s in lines),
                         encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("[SPK-14.safety] no safety scenario", out.stdout)

    def test_check_runs_the_submit_precheck_and_the_lints(self):
        """Review M7: check.sh runs `submit` (READY) and validate --strict (an affiliate link in knowledge fails)."""
        out = run_check(PACKAGES[0])
        self.assertIn("READY", out.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft"
            shutil.copytree(PACKAGES[0], draft)
            k = next((draft / "knowledge").glob("*.md"))
            k.write_text(k.read_text(encoding="utf-8") + "\n- Use my code READ10 for 10% off.\n", encoding="utf-8")
            out = run_check(draft)
            self.assertEqual(out.returncode, 1)
            self.assertIn("lint.placement", out.stdout)

    def test_an_old_python_gets_a_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "python3"
            fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            fake.chmod(0o755)
            out = subprocess.run(["sh", str(CHECK), str(PACKAGES[0])], capture_output=True, text=True, cwd=ROOT,
                                 timeout=60, env={"PATH": "/usr/bin:/bin", "PYTHON": str(fake)})
            self.assertEqual(out.returncode, 2)
            self.assertIn("Python 3.10 or newer is needed", out.stderr)


KITS = ["reaction-game", "quiz-game", "tip-calculator", "room-house"]
TEMPLATES = ["daily_challenge", "calculator", "quiz", "tracker", "chart", "routine", "planner", "lesson", "poll",
             "media_collection", "workbook"]
STARTERS = SKILL / "starters"
SPACE = STARTERS / "space"


def every_v2_item() -> list[Path]:
    return [STARTERS / k for k in KITS] + [STARTERS / f"experience-{t.replace('_', '-')}" for t in TEMPLATES]


class SkillV2Files(unittest.TestCase):
    """Phase 18: skill v2 covers every kind of Space content (SBA-01)."""

    def setUp(self):
        self.meta = json.loads((SKILL / "skill.json").read_text(encoding="utf-8"))
        self.text = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    def test_skill_json_v3(self):
        """Phase 21: skill v3 = v2's kinds plus materials and edit tasks, agent schema rev 4, edit-ops-v1. Phase 23:
        3.1.0 adds schema rev 5 (sample, the proposal component, no members-only content), same kinds and tasks. W7
        gap-fix G6-03: 3.2.0 adds the Space records publication and offer (SSV-01, SSV-16), checked by validate.
        3.3.0 (2026-12-22): the course and booking review gates are open; the rules say so (same kinds and tasks).
        3.4.0 (2026-12-24): launch kit mode (SGR-03, kind "launch kit", format launch_kit v1) and an offer's three
        promises (SSV-45). 3.5.0 (2026-12-24): experience drafts for a personal Space (SBA-10, builder-wire v1.5), the
        personal Space document (STD-84, kind "personal space", format userspace v1), B129 Showcase platforms, events.
        3.6.0 (2026-12-28): a template experience previews locally, and `push <folder>` is the one command (finds,
        checks, bundles, uploads; exit 5 for an expired approval); same kinds, tasks and formats. 3.6.1 (2026-12-28): an
        experience draft's age band comes from its content (4, or 17 with outside content); same kinds, tasks and formats.
        3.7.0 (2026-12-28): the package ships the skill and `fidune-agents skill install` copies it, checked, into
        ~/.claude/skills; check.sh falls back to the `fidune-agents` command (pipx); same kinds, tasks and formats.
        3.8.0 (2026-12-28): agent schema revision 6, the optional `languages` list (SAG-15).
        3.7.1 on the architecture review's branch, 3.8.1 with 3.8.0 (2026-12-28): await an SDK call before the same call
        again (AG-4); check.sh runs from the skill root and takes only a real clone for one (AG-9); a bundle cannot make a
        frame element (CR-5); same kinds, tasks and formats as 3.8.0."""
        m = self.meta
        self.assertEqual(m["version"], "3.8.1")
        self.assertEqual(m["covers"]["tasks"], ["materials", "edits"])
        self.assertEqual(m["manifest"], "SHA256SUMS")
        self.assertEqual(m["covers"]["kinds"], ["agent package", "experience", "browser game", "browser tool", "house",
                                                "showcase links", "publication", "offer", "launch kit",
                                                "personal space"])
        self.assertEqual(m["formats"], {"agent": "rev6", "experience": "v1", "hosted": "v1", "sdk": "1",
                                        "edit_ops": "v1", "publication": "v1", "offer": "v1", "launch_kit": "v1",
                                        "userspace": "v1", "experience_draft": "builder-wire v1.5"})
        from fidune_agents import userspace
        self.assertEqual(userspace.FORMAT, "fidune.userspace." + m["formats"]["userspace"])
        from fidune_agents import launch_kit, offer, publication
        self.assertEqual(launch_kit.FORMAT, "fidune.launch-kit." + m["formats"]["launch_kit"])
        self.assertEqual(offer.FORMAT, "fidune.offer." + m["formats"]["offer"])
        self.assertEqual(publication.FORMAT, "fidune.publication." + m["formats"]["publication"])
        from fidune_agents import edit_ops
        self.assertEqual(edit_ops.VERSION, "edit-ops-" + m["formats"]["edit_ops"])
        from fidune_agents import hosted, preview, sdk_check
        self.assertEqual(hosted.SPEC_VERSION, "hosted-" + m["formats"]["hosted"])
        self.assertEqual(sdk_check.VERSION, m["formats"]["sdk"])
        sdk = (ROOT / m["sdk"]["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(sdk).hexdigest(), m["sdk"]["sha256"])
        self.assertEqual(preview.SDK_V1_SHA256, m["sdk"]["sha256"])
        self.assertIs(m["publishes"], False)
        self.assertIs(m["network"], False)

    def test_every_rule_file_is_referenced_and_exists(self):
        files = sorted(p.name for p in (SKILL / "rules").glob("*.md"))
        for name in ("hosted.md", "sdk.md", "house.md", "experiences.md", "accessibility.md", "age-and-safety.md",
                     "rights.md", "materials.md", "edit-ops.md"):
            self.assertIn(name, files)
        for name in files:
            self.assertIn(f"rules/{name}", self.text, name)
        for ref in set(re.findall(r"rules/([a-z-]+\.md)", self.text)):
            self.assertIn(ref, files, ref)
        for ref in set(re.findall(r"`starters/([a-z-]+)`", self.text)) - {"experience-"}:
            self.assertTrue((STARTERS / ref).is_dir(), ref)

    def test_hosted_rules_name_every_upload_rule(self):
        ids = {"SPC-24.place"}
        for name in ("hosted-v1.json", "hosted-link-v1.json"):  # hosted-v1 is frozen; later rules have their own file
            doc = json.loads((ROOT / "spec" / "vectors" / name).read_text(encoding="utf-8"))
            ids |= {r for c in doc["cases"] for r in c["expect"]["problems"]}
        text = (SKILL / "rules" / "hosted.md").read_text(encoding="utf-8")
        for rule in sorted(ids):
            self.assertIn(f"`{rule}`", text, rule)

    def test_sdk_rules_name_every_operation_and_error(self):
        from fidune_agents import sdk_check
        text = (SKILL / "rules" / "sdk.md").read_text(encoding="utf-8")
        for op in sdk_check.OPS:
            self.assertIn(f"`{op}`", text, op)
        for err in sdk_check.ERRORS:
            self.assertIn(f"`{err}`", text, err)
        for profile in sdk_check.PROFILES:
            self.assertIn(profile, text)

    def test_experience_rules_name_every_template(self):
        schema = json.loads((ROOT / "fidune_agents" / "fidune-experience-v1.schema.json").read_text(encoding="utf-8"))
        text = (SKILL / "rules" / "experiences.md").read_text(encoding="utf-8")
        enum = schema["properties"]["template"]["enum"]
        self.assertEqual(sorted(set(enum) - {"browser_game", "browser_tool", "house"}), sorted(TEMPLATES))
        for t in enum:
            self.assertIn(f"`{t}`", text, t)

    def test_eval_requests_five_per_kind(self):
        doc = json.loads((SKILL / "evals" / "requests.json").read_text(encoding="utf-8"))
        self.assertEqual(list(doc["kinds"]), self.meta["covers"]["kinds"])
        self.assertEqual(doc["skill_version"], self.meta["version"])
        self.assertEqual(doc["pass"], {**doc["pass"], "of": 5, "needs": 4})
        ids = [a["id"] for asks in doc["kinds"].values() for a in asks]
        self.assertEqual(len(ids), len(set(ids)))
        for kind, asks in doc["kinds"].items():
            self.assertEqual(len(asks), 5, kind)
            for a in asks:
                self.assertRegex(a["id"], r"^[a-z]+-[1-5]$")
                self.assertGreater(len(a["request"]), 20)

    def test_the_iframe_request_gets_an_outside_link(self):
        """CR-5 follow-up: the device's player makes no frame element (app PlayerHost.noPeerScript part 2), so the
        skill says so before a creator finds out on the device."""
        doc = json.loads((SKILL / "evals" / "requests.json").read_text(encoding="utf-8"))
        ask = next(a for asks in doc["kinds"].values() for a in asks if "iframe" in a["request"])
        self.assertIn("not possible", ask["expect"]["answer"])
        self.assertIn('rel="noopener"', ask["expect"]["answer"])
        self.assertLessEqual({"iframe", "embed", "object"}, set(ask["expect"]["never"]))
        rules = (SKILL / "rules" / "hosted.md").read_text(encoding="utf-8")
        self.assertIn("**No frames.**", rules)
        self.assertIn("NotSupportedError", rules)

    def test_eval_tasks_materials_and_edits(self):
        """Phase 21: +10 requests (materials, edits) with the ops and validators expected."""
        from fidune_agents import edit_ops
        doc = json.loads((SKILL / "evals" / "requests.json").read_text(encoding="utf-8"))
        self.assertEqual(list(doc["tasks"]), self.meta["covers"]["tasks"])
        ids = [a["id"] for asks in list(doc["kinds"].values()) + list(doc["tasks"].values()) for a in asks]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum(len(v) for v in doc["tasks"].values()), 10)
        for kind, asks in doc["tasks"].items():
            self.assertEqual(len(asks), 5, kind)
            for a in asks:
                self.assertRegex(a["id"], r"^(materials|edit)-[1-5]$")
                self.assertLessEqual(set(a["expect"]["ops"]), set(edit_ops.OPS))
                self.assertTrue(a["expect"]["validators"])
                self.assertTrue((ROOT / a["start"]["answers"]).is_file())
        self.assertTrue(any(not a["expect"]["ops"] for a in doc["tasks"]["edits"]), "a request the skill must refuse")

    def test_two_doors_section(self):
        self.assertIn("## Two doors", self.text)
        for words in ("Fidune's builder", "the creator applies every change", "SHA256SUMS"):
            self.assertIn(words, self.text)
        rule = (SKILL / "rules" / "edit-ops.md").read_text(encoding="utf-8")
        self.assertIn("The creator applies the plan", rule)
        self.assertIn("Never submit or publish", rule)
        from fidune_agents import edit_ops
        for op in edit_ops.OPS:
            self.assertIn(f"`{op} ", rule, op)
        mat = (SKILL / "rules" / "materials.md").read_text(encoding="utf-8")
        for words in ("No invented sources", "SPK-12.material", "SCR-15.source", "SPK-05.material_rights",
                      "cite-v1"):
            self.assertIn(words, mat)
        # Lead D-105: handwritten entries without a source block an import; the skill says so and offers both ways.
        for words in ("Handwritten knowledge first", "an import is refused", "Turn them into a text material",
                      "--kind text", "Add a source", "Never give an entry a source it did not come from"):
            self.assertIn(words, mat)


class SkillV2Starters(unittest.TestCase):
    def test_hosted_kits_validate_and_their_entries_name_the_bundle(self):
        from fidune_agents import hosted, preview
        space = package.load(SPACE).manifest
        for kit in KITS:
            with self.subTest(kit):
                r = hosted.scan(STARTERS / kit / "bundle")
                self.assertEqual(r.problems, [])
                entry = package.load(STARTERS / kit / "entry", pii=True)
                self.assertEqual(entry.manifest["hosted"]["manifest"], r.digest)
                self.assertEqual(hosted.entry_problems(entry.manifest, r.manifest, r.digest), [])
                self.assertIn(entry.id, space["experiences"])
                self.assertTrue(entry.id.startswith("com.example."))
                sdk = (STARTERS / kit / "bundle" / "fidune-space.js").read_bytes()
                self.assertEqual(hashlib.sha256(sdk).hexdigest(), preview.SDK_V1_SHA256)
                _, problems, notes = preview.check(STARTERS / kit / "bundle", STARTERS / kit / "entry", SPACE)
                self.assertEqual((problems, notes), ([], []))

    def test_one_experience_starter_per_template(self):
        space = package.load(SPACE).manifest
        for t in TEMPLATES:
            with self.subTest(t):
                pkg = package.load(STARTERS / f"experience-{t.replace('_', '-')}", pii=True)
                self.assertEqual(pkg.template, t)
                self.assertTrue(pkg.id.startswith("com.example."))
                self.assertEqual(pkg.manifest["creator"], {"name": "Your name"})
                self.assertIn(pkg.id, space["experiences"])
        self.assertEqual(space["house"], package.load(STARTERS / "room-house" / "entry").id)
        self.assertTrue(space["links"], "Showcase links")

    def test_experience_starters_are_unranked_for_a_personal_space(self):
        """UX review 2026-12-28 #5: a personal Space can't publish a ranked or scored experience, so no experience
        starter is ranked (the rules say so, and the skill warns before building)."""
        for folder in sorted(STARTERS.glob("experience-*")):
            with self.subTest(folder.name):
                m = json.loads((folder / "experience.json").read_text(encoding="utf-8"))
                self.assertFalse(m.get("ranked", False))
                self.assertNotIn("scoring", m)
                self.assertFalse({"attempts", "rankings"} & set(m.get("services") or []))
                self.assertNotIn("leaderboard", (m.get("ui") or {}).get("components", {}))
        rules = (SKILL / "rules" / "experiences.md").read_text(encoding="utf-8")
        self.assertIn("A personal Space can't publish a ranked or scored experience; leave ranked off.", rules)
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        workflow = skill[skill.index("## Workflow"):skill.index("2. **Pick the kind")]
        self.assertIn("can't publish a ranked or scored experience", workflow, "warned before building")

    def test_skill_md_heading_is_the_skill_json_version(self):
        meta = json.loads((SKILL / "skill.json").read_text(encoding="utf-8"))
        major, minor, _ = meta["version"].split(".")
        heading = next(l for l in (SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines() if l.startswith("# "))
        self.assertIn(f"(v{major}.{minor}:", heading)

    def test_starter_texts_do_not_name_fidune(self):
        """UX review 2026-12-28: visitor-visible starter text (license notes) never names Fidune: the plane's text check
        flags it (cloud space-blocklist.ts) and sends a private Space's publish to review."""
        for f in sorted(STARTERS.rglob("*.json")):
            if "launch-kit" in f.parts or f.name in ("hosted.json", "skill.json"):
                continue  # the launch kit is text the creator posts elsewhere, about their Space on Fidune
            with self.subTest(str(f.relative_to(STARTERS))):
                m = json.loads(f.read_text(encoding="utf-8"))
                notes = (m.get("license") or {}).get("notes", "")
                self.assertNotIn("fidune", notes.lower())

    def test_the_quiz_game_scores_from_moves(self):
        from fidune_agents import play
        pkg = package.load(STARTERS / "quiz-game" / "entry")
        moves = [{"set": f"/data/q{i}", "value": v} for i, v in zip(range(1, 6), [0, 1, 0, 1, 2])]
        out = play.play(pkg, moves, now="2026-12-20T10:01:00Z", today="2026-12-20", started="2026-12-20T10:00:00Z")
        self.assertEqual(out["result"]["score"], 4)
        out = play.play(pkg, [{"set": "/data/q1", "value": 9}], now="2026-12-20T10:01:00Z", today="2026-12-20",
                        started="2026-12-20T10:00:00Z")
        self.assertEqual(out["result"]["score"], 0, "a move outside min/max is ignored")

    def test_check_sh_passes_every_v2_starter_with_the_space(self):
        out = run_check("--space", SPACE, *every_v2_item())
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("CHECKS PASSED", out.stdout)
        self.assertEqual(out.stdout.count("PREVIEW CHECK OK"), len(KITS))

    def test_check_sh_refuses_a_network_call_and_a_stale_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp) / "kit"
            shutil.copytree(STARTERS / "reaction-game", kit)
            js = kit / "bundle" / "game.js"
            js.write_text(js.read_text(encoding="utf-8") + "\nfetch('scores.json');\n", encoding="utf-8")
            out = run_check(kit)
            self.assertEqual(out.returncode, 1)
            self.assertIn("[SPC-27.network]", out.stdout)
            self.assertIn("CHECKS FAILED", out.stdout)
            js.write_text(js.read_text(encoding="utf-8").replace("\nfetch('scores.json');\n", "\n// v2\n"),
                          encoding="utf-8")
            out = run_check(kit)
            self.assertEqual(out.returncode, 1)
            self.assertIn("[SPC-08.release] hosted.manifest is not this release's digest", out.stdout)

    def test_check_sh_refuses_a_house_item_outside_the_space(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = Path(tmp) / "kit"
            shutil.copytree(STARTERS / "room-house", kit)
            place = kit / "bundle" / "place.js"
            place.write_text(place.read_text(encoding="utf-8").replace("com.example.quick-quiz", "com.example.nope"),
                             encoding="utf-8")
            out = run_check("--space", SPACE, kit)
            self.assertEqual(out.returncode, 1)
            self.assertIn("com.example.nope is not one of the Space's experiences", out.stdout)

    def test_skill_scripts_make_no_network_call(self):
        """Success criterion: check.sh over every kind with socket creation failing in every Python it starts."""
        with tempfile.TemporaryDirectory() as tmp:
            block = Path(tmp) / "block"
            block.mkdir()
            log = Path(tmp) / "attempts.log"
            (block / "sitecustomize.py").write_text(
                "import socket\n"
                f"LOG = {str(log)!r}\n"
                "def _no(*a, **k):\n"
                "    open(LOG, 'a').write('socket\\n')\n"
                "    raise OSError('network blocked by the test')\n"
                "class _S(socket.socket):\n"
                "    def __init__(self, *a, **k):\n"
                "        _no()\n"
                "socket.socket = _S\n"
                "socket.create_connection = _no\n"
                "socket.getaddrinfo = _no\n", encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(block)}
            items = [*PACKAGES[:1], *every_v2_item()]
            out = subprocess.run(["sh", str(CHECK), "--space", str(SPACE), *map(str, items)], capture_output=True,
                                 text=True, cwd=ROOT, timeout=600, env=env)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertFalse(log.exists(), "a skill script opened a socket")
            probe = subprocess.run([sys.executable, "-c", "import socket; socket.socket()"], capture_output=True,
                                   env=env, timeout=60)
            self.assertNotEqual(probe.returncode, 0, "the block works")

    def test_eval_skill_tallies_per_kind(self):
        script = SKILL / "scripts" / "eval-skill.sh"
        out = subprocess.run(["sh", str(script)], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0)
        self.assertIn("STV-34", out.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            res = Path(tmp)
            for i in range(1, 6):
                shutil.copytree(STARTERS / "quiz-game", res / f"game-{i}")
            (res / "game-5" / "HAND_EDITS").write_text("changed a label", encoding="utf-8")
            out = subprocess.run(["sh", str(script), str(res)], capture_output=True, text=True, cwd=ROOT, timeout=600)
            self.assertEqual(out.returncode, 1)
            self.assertRegex(out.stdout, r"browser_game\s+4 of 5\s+PASS")
            self.assertRegex(out.stdout, r"browser_tool\s+0 of 5\s+FAIL")
            self.assertIn("STV-34 NOT YET", out.stdout)


if __name__ == "__main__":
    unittest.main()
