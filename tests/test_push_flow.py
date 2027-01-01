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
        self.assertIn("Done. Draft 'Five quick questions' is in your Space.", out)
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
        self.assertEqual([e["path"].rsplit("/", 1)[-1] for e in self.door.log], ["token", "mcp"],
                         "an access token and the rule-set question only: nothing of a failing bundle was sent")
        self.assertEqual([json.loads(e["body"])["params"]["name"] for e in self.door.log if e["path"].endswith("/mcp")],
                         ["list_space"])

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


class DocLinks(unittest.TestCase):
    def test_doc_links_name_the_skill_tag_not_main(self):
        meta = json.loads((ROOT / "skills" / "fidune-studio" / "skill.json").read_text(encoding="utf-8"))
        self.assertEqual(push_flow.SKILL_TAG, f"skill-v{meta['version']}")
        self.assertIn(f"/blob/{push_flow.SKILL_TAG}/", push_flow.DOCS_BASE)
        for guide in ("CREATORS.md", "CREATORS.vi.md"):
            self.assertNotIn("fidune-agents/blob/main/", (ROOT / guide).read_text(encoding="utf-8"), guide)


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


def run_cli(world: World, argv: list[str], interactive: bool | None = None) -> tuple[int, str, str]:
    """The real command line with this world's door and credentials; `interactive` as a terminal would set it."""
    import contextlib
    import io
    from fidune_agents import cli
    out, err = io.StringIO(), io.StringIO()
    made = lambda env: remote.Builder(env=env, creds=remote.Credentials(world.cred_path), sleep=world.sleeps.append,
                                      environ=world.environ)
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, remote_builder=made, interactive=interactive)
    return code, out.getvalue(), err.getvalue()


class InlineLogin(World):
    """UX review 2026-12-28 #3: push when not signed in signs in on a terminal, then uploads."""

    def test_on_a_terminal_push_signs_in_then_uploads(self):
        code, out, err = run_cli(self, ["push", str(QUIZ), "--env", "local"], interactive=True)
        self.assertEqual(code, 0, out + err)
        self.assertLess(out.index("Step 3 of 4"), out.index("Not signed in to local yet"), "checks first")
        self.assertLess(out.index("ABCD-EFGH"), out.index("Step 4 of 4"))
        self.assertIn('Connected to the Space "Morning picks"', out)
        (d,) = self.door.drafts.values()
        self.assertEqual(d["state"], "ready")
        self.assertTrue(self.cred_path.exists(), "the login is kept for the next push")

    def test_signing_in_to_a_hosted_v2_plane_checks_again_with_its_rules(self):
        """Not signed in, the plane's rule set is unknown: checked with v1. Once signed in, the plane says `rules: 2`:
        checked again with hosted-v2 before any file goes, and the marked digest is the one expected."""
        self.door.rules = 2
        code, out, err = run_cli(self, ["push", str(GAME), "--env", "local"], interactive=True)
        self.assertEqual(code, 0, out + err)
        marked = hosted.digest_of({**hosted.scan(str(GAME), rules=2).manifest, "rules": 2})
        self.assertLess(out.index("ABCD-EFGH"), out.index("checks with hosted-v2: checking again"))
        self.assertLess(out.index(f"passed, digest={marked}"), out.index("Step 4 of 4"))
        (d,) = self.door.drafts.values()
        self.assertEqual((d["state"], d["digest"]), ("ready", marked))

    def test_signed_in_on_a_terminal_asks_for_no_code(self):
        self.login()
        self.door.log.clear()
        code, out, err = run_cli(self, ["push", str(QUIZ), "--env", "local"], interactive=True)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Not signed in", out)
        self.assertEqual([e for e in self.door.log if e["path"].endswith("/device_authorization")], [])

    def test_no_login_or_no_terminal_keeps_exit_3(self):
        for argv, interactive in ((["--no-login"], True), ([], False)):
            with self.subTest(argv=argv, interactive=interactive):
                code, out, err = run_cli(self, ["push", str(QUIZ), "--env", "local", *argv], interactive=interactive)
                self.assertEqual(code, remote.EXIT_AUTH)
                self.assertNotIn("ABCD-EFGH", out)
                self.assertEqual([e for e in self.door.log if e["path"].endswith("/device_authorization")], [])
                self.assertEqual(self.door.drafts, {})

    def test_a_failing_folder_never_asks_to_sign_in(self):
        bad = Path(self.tmp.name) / "bad"
        shutil.copytree(QUIZ, bad)
        (bad / hosted.EXPERIENCE).write_text("{}", encoding="utf-8")
        code, out, _ = run_cli(self, ["push", str(bad), "--env", "local"], interactive=True)
        self.assertEqual(code, remote.EXIT_CHECKS)
        self.assertEqual(self.door.log, [], "nothing sent, no code asked for")


class Env(World):
    """UX review 2026-12-28 #4: the env of the last login is the default; else alpha; --env wins; always printed."""

    def test_the_last_login_env_is_the_default(self):
        self.assertEqual(run_cli(self, ["login", "--env", "local"])[0], 0)
        self.assertEqual(json.loads(self.cred_path.read_text())["default"], "local")
        self.door.log.clear()
        code, out, err = run_cli(self, ["push", str(QUIZ)])
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.startswith("Uploading to: local (this computer)\n"))
        self.assertEqual(len(self.door.drafts), 1)
        code, out, _ = run_cli(self, ["drafts"])
        self.assertEqual(code, 0)
        self.assertIn("in local", out)

    def test_nothing_stored_is_alpha(self):
        code, out, err = run_cli(self, ["push", str(QUIZ)], interactive=False)
        self.assertEqual(code, remote.EXIT_AUTH)
        self.assertIn("Uploading to: alpha (test)", out)
        self.assertIn("login --env alpha", out)
        self.assertEqual(self.door.log, [], "nothing went anywhere")
        self.assertEqual(remote.Builder(env=None, creds=remote.Credentials(self.cred_path)).env, "alpha")

    def test_an_explicit_env_wins_and_a_logout_forgets_the_default(self):
        self.assertEqual(run_cli(self, ["login", "--env", "local"])[0], 0)
        code, out, _ = run_cli(self, ["push", str(QUIZ), "--env", "dev"], interactive=False)
        self.assertEqual(code, remote.EXIT_AUTH)
        self.assertIn("Uploading to: dev (development)", out)
        self.assertEqual(self.door.drafts, {})
        self.assertEqual(run_cli(self, ["logout"])[0], 0, "logout without --env: the default, local")
        self.assertFalse(self.cred_path.exists())
        self.assertEqual(remote.Builder(env=None, creds=remote.Credentials(self.cred_path)).env, "alpha")


class AfterPush(World):
    """UX review 2026-12-28 #7: the title, where it is in the app, and whether publishing updates a live one."""

    def setUp(self):
        super().setUp()
        self.login()

    def test_the_title_and_the_route(self):
        code, out, err = run_cli(self, ["push", str(QUIZ), "--env", "local"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Done. Draft 'Five quick questions' is in your Space. Nothing was published.", out)
        self.assertIn("In Fidune: Library > Spaces > Your Space > ... > Edit your Space > Drafts > "
                      "'Five quick questions' > Preview > Publish", out)
        self.assertNotIn("Publishing will update", out)
        self.assertNotIn("Open Fidune on your device to preview", out, "said once, with the route")

    def test_a_live_one_of_that_kind_and_title_is_named(self):
        self.door.experiences = [{"id": "u-3f2a9c1b7d.h1", "kind": "experience", "title": "Five quick questions",
                                  "digest": "0" * 64}]
        code, out, err = run_cli(self, ["push", str(QUIZ), "--env", "local"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Publishing will update 'Five quick questions'", out)
        # Another kind with that title is not the same experience.
        self.door.experiences = [{"id": "u-3f2a9c1b7d.h1", "kind": "tool", "title": "Five quick questions",
                                  "digest": "0" * 64}]
        code, out, _ = run_cli(self, ["push", str(QUIZ), "--env", "local"])
        self.assertEqual(code, 0)
        self.assertNotIn("Publishing will update", out)


if __name__ == "__main__":
    unittest.main()
