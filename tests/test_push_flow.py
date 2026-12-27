"""One-command push (fidune_agents/push_flow.py): find what a folder holds, check it, bundle it and upload it, with
plain step lines, each failed rule named with the document that explains it, and exit 5 for a login that expired or
was revoked. Every case goes through the real command line (cli.main) against tests/fake_builder.py's door."""

from __future__ import annotations

import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fidune_agents import hosted, push_flow, remote  # noqa: E402
from test_cli_push import GAME, HOUSE, ROOT, STARTERS, World  # noqa: E402

KIT = STARTERS / "reaction-game"              # bundle/ + entry/ (a hosted entry, not an upload of its own)
TOOL_KIT = STARTERS / "tip-calculator"
QUIZ = STARTERS / "experience-quiz"


class Detect(World):
    def setUp(self):
        super().setUp()
        self.login()
        self.door.log.clear()  # the login's own calls; each test checks what push sends

    def test_steps_in_order_for_a_template_experience(self):
        code, out, err = self.cli("push", str(QUIZ), "--env", "local")
        self.assertEqual(code, 0, out + err)
        steps = re.findall(r"^Step (\d) of 4  (\w+)", out, re.M)
        self.assertEqual([n for n, _ in steps], ["1", "2", "3", "4"])
        self.assertIn("Found a template experience (experience.json)", out)
        self.assertIn("Done. Next, on your device:", out)
        (d,) = self.door.drafts.values()
        self.assertEqual(sorted(d["files"]), [hosted.EXPERIENCE])

    def test_a_kit_folder_pushes_its_bundle_with_the_same_digest(self):
        for kit, kind in ((KIT, "game"), (TOOL_KIT, "tool")):
            with self.subTest(kit=kit.name):
                self.door.drafts.clear()
                code, out, err = self.cli("push", str(kit), "--env", "local")
                self.assertEqual(code, 0, out + err)
                self.assertIn(f"Found a hosted browser {kind} (hosted.json) in {kit / 'bundle'}", out)
                (d,) = self.door.drafts.values()
                self.assertEqual(d["digest"], hosted.scan(str(kit / "bundle")).digest)

    def test_a_house_is_named(self):
        code, out, err = self.cli("push", str(HOUSE), "--env", "local")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Found a house scene (hosted.json)", out)

    def _both(self) -> Path:
        """A game bundle folder that also holds a template experience.json: two things to upload."""
        self.n = getattr(self, "n", 0) + 1
        folder = Path(self.tmp.name) / f"both-{self.n}"
        shutil.copytree(GAME, folder)
        (folder / hosted.EXPERIENCE).write_bytes((QUIZ / hosted.EXPERIENCE).read_bytes())
        return folder

    def test_two_candidates_without_a_terminal_upload_nothing(self):
        code, out, err = self.cli("push", str(self._both()), "--env", "local")
        self.assertEqual(code, remote.EXIT_USAGE)
        self.assertIn("holds 2 things to upload", err)
        self.assertIn("--as template|hosted|house", err)
        self.assertEqual(self.door.log, [], "nothing was sent")

    def test_two_candidates_ask_which_one(self):
        asked = []
        code, out, err = self.cli_ask(self._both(), lambda prompt: (asked.append(prompt), "2")[1])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(asked, ["Which one? [1-2] "])
        self.assertIn("1. a hosted browser game", out)
        (d,) = self.door.drafts.values()
        self.assertEqual(sorted(d["files"]), [hosted.EXPERIENCE], "choice 2 is the template experience")

    def test_a_bad_answer_uploads_nothing(self):
        code, _, err = self.cli_ask(self._both(), lambda prompt: "7")
        self.assertEqual(code, remote.EXIT_USAGE)
        self.assertIn("no choice made", err)
        self.assertEqual(self.door.log, [])

    def test_as_picks_without_asking(self):
        code, out, err = self.cli("push", str(self._both()), "--env", "local", "--as", "hosted")
        self.assertEqual(code, 0, out + err)
        self.assertIn("hosted browser game", out)
        code, _, err = self.cli("push", str(self._both()), "--env", "local", "--as", "house")
        self.assertEqual(code, remote.EXIT_USAGE)
        self.assertIn("nothing to upload of kind 'house'", err)

    def test_a_hosted_entry_alone_is_not_an_upload(self):
        code, _, err = self.cli("push", str(KIT / "entry"), "--env", "local")
        self.assertEqual(code, remote.EXIT_USAGE)
        self.assertIn("nothing to upload", err)

    def test_an_agent_package_points_to_the_portal(self):
        code, _, err = self.cli("push", str(STARTERS / "lite-agent"), "--env", "local")
        self.assertEqual(code, remote.EXIT_USAGE)
        self.assertIn("creator portal", err)

    def cli_ask(self, folder: Path, ask) -> tuple[int, str, str]:
        import contextlib
        import io
        from fidune_agents import cli
        out, err = io.StringIO(), io.StringIO()
        made = lambda env: remote.Builder(env=env, creds=remote.Credentials(self.cred_path), sleep=self.sleeps.append,
                                          environ=self.environ)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["push", str(folder), "--env", "local"], remote_builder=made, ask=ask)
        return code, out.getvalue(), err.getvalue()


class Problems(World):
    def setUp(self):
        super().setUp()
        self.login()
        self.door.log.clear()

    def test_a_local_failure_names_the_rule_and_its_document_and_sends_nothing(self):
        folder = self.copy(GAME)
        page = folder / "index.html"
        page.write_text(page.read_text().replace("</body>", '<script src="https://example.com/x.js"></script></body>'))
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, remote.EXIT_CHECKS)
        self.assertIn("Step 2 of 4 failed", out)
        rules = re.findall(r"\[(SPC-[0-9]+\.[a-z_]+)\]", out)
        self.assertTrue(rules, out)
        self.assertIn(f"how to fix: {push_flow.DOCS_BASE}spec/hosted.md (look for {rules[0]})", out)
        self.assertEqual(self.door.log, [], "nothing was sent for a failing bundle")

    def test_a_template_rule_links_the_format_document(self):
        folder = self.copy(QUIZ)
        m = json.loads((folder / hosted.EXPERIENCE).read_text())
        m["formulas"][0]["expr"] = {"var": ["/data/no_such_field"]}  # SPC-05.pointer (spec/FORMAT.md)
        (folder / hosted.EXPERIENCE).write_text(json.dumps(m))
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, remote.EXIT_CHECKS, out + err)
        self.assertRegex(out, r"how to fix: \S+spec/(FORMAT|push)\.md \(look for [A-Z]{3}-")

    def test_a_server_refusal_names_the_rule_too(self):
        self.door.extra_problem = {"rule": "SPC-08.secret", "path": "game.js"}
        code, out, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, remote.EXIT_CHECKS)
        self.assertIn("Step 4 of 4 failed: the server's check refused the draft", out)
        self.assertIn(f"[SPC-08.secret] game.js\n      how to fix: {push_flow.DOCS_BASE}spec/hosted.md", out)

    def test_every_rule_the_checks_can_name_is_in_its_document(self):
        """The links are only useful if the document has the rule: every rule id the upload checks emit
        (hosted.py, experience.py, houses.py, expr.py, rules.py, media.py) is found in the file it links to."""
        ids = set()
        for name in ("hosted", "experience", "houses", "expr", "rules", "media"):
            text = (ROOT / "fidune_agents" / f"{name}.py").read_text(encoding="utf-8")
            ids |= set(re.findall(r"[\[\"]((?:S[A-Z]{2}|[A-Z]{3})-[0-9]+\.[a-z_0-9]+)[\]\"]", text))
        self.assertGreater(len(ids), 30)
        for family in ("template", "hosted"):
            for rule in sorted(ids):
                doc = push_flow.doc_for(rule, family)
                with self.subTest(rule=rule, family=family):
                    self.assertIn(rule, (ROOT / doc).read_text(encoding="utf-8"))


class Auth(World):
    def test_not_signed_in_is_3_after_the_local_checks(self):
        code, out, err = self.cli("push", str(QUIZ), "--env", "local")
        self.assertEqual(code, remote.EXIT_AUTH)
        self.assertIn("Step 3 of 4", out, "the checks still run without a login")
        self.assertIn("Step 4 of 4 stopped: not signed in. Run `fidune-agents login --env local`", out)

    def test_a_revoked_approval_is_5(self):
        self.login()
        for g in self.door.grants:
            self.door.revoke_grant(g)
        code, out, err = self.cli("push", str(QUIZ), "--env", "local")
        self.assertEqual(code, remote.EXIT_AUTH_EXPIRED)
        self.assertEqual(code, 5)
        self.assertIn("expired or was revoked", out)
        self.assertFalse(self.cred_path.exists())
        code, _, err = self.cli("drafts", "--env", "local")
        self.assertEqual(code, remote.EXIT_AUTH, "the login was forgotten: now simply not signed in")


if __name__ == "__main__":
    unittest.main()
