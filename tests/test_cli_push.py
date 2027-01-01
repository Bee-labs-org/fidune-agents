"""`fidune-agents login | push | drafts | logout` against a local fake builder door (tests/fake_builder.py, built from the
examples of the cloud's builder-wire.md v1.1 and space-wire.md §10). Nothing leaves 127.0.0.1. Plan 20261219-2126
phase 18 (W4-05); BRD-STU SBA-04, SBA-08; spec/push.md."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:  # `python -m unittest tests.test_cli_push` from the repo root finds the fake door too
    sys.path.insert(0, str(HERE))

from fidune_agents import cli, hosted, remote  # noqa: E402
from tools import push_vectors
from tools.hosted_vectors import Rep, decode_files  # noqa: E402

import fake_builder  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STARTERS = ROOT / "skills" / "fidune-studio" / "starters"
GAME = STARTERS / "reaction-game" / "bundle"
HOUSE = STARTERS / "room-house" / "bundle"
VECTORS = ROOT / "spec" / "vectors" / "push-v1.json"


class World(unittest.TestCase):
    """A fake door, a private config folder, and a Builder whose sleeps cost nothing."""

    def setUp(self):
        self.door = fake_builder.Builder()
        self.srv, self.base = fake_builder.serve(self.door)
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "config"
        self.environ = {remote.LOCAL_BASE_VAR: self.base, "XDG_CONFIG_HOME": str(self.config)}
        self.cred_path = self.config / "fidune" / "credentials.json"
        self.lines: list[str] = []
        self.sleeps: list[float] = []

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def builder(self) -> remote.Builder:
        return remote.Builder(env="local", creds=remote.Credentials(self.cred_path), out=self.lines.append,
                              sleep=self.sleeps.append, environ=self.environ)

    def login(self) -> dict:
        return self.builder().login()

    def cli(self, *argv: str) -> tuple[int, str, str]:
        """The real command line (argparse, exit codes, printing) with this world's builder: its environment, its
        credentials file and a sleep that records instead of waiting (injected, never patched process-wide)."""
        out, err = io.StringIO(), io.StringIO()
        made = lambda env: remote.Builder(env=env, creds=remote.Credentials(self.cred_path), sleep=self.sleeps.append,
                                          environ=self.environ)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv), remote_builder=made)
        return code, out.getvalue(), err.getvalue()

    def copy(self, src: Path) -> Path:
        dst = Path(self.tmp.name) / "work" / src.name
        shutil.copytree(src, dst)
        return dst

    def mcp_calls(self) -> list[dict]:
        return [json.loads(e["body"]) for e in self.door.log if e["path"].endswith("/mcp")]

    def tokens_seen(self) -> list[str]:
        return list(self.door.access) + list(self.door.refresh) + list(self.door.device_codes)


class Login(World):
    def test_device_flow_stores_only_the_refresh_token_0600(self):
        self.door.device_script = ["authorization_pending", "slow_down", "authorization_pending", "approved"]
        entry = self.login()
        self.assertEqual(self.sleeps, [5, 5, 10, 10], "interval, then +5 s after slow_down (RFC 8628)")
        self.assertEqual(entry["space"], "u-3f2a9c1b7d")
        text = "\n".join(self.lines)
        self.assertIn("ABCD-EFGH", text)
        self.assertIn("Connected builders > Approve a builder", text)
        self.assertIn("Only approve a code you started just now", text)
        self.assertIn('"Morning picks"', text)
        st = self.cred_path.stat()
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.cred_path.parent.stat().st_mode), 0o700)
        doc = json.loads(self.cred_path.read_text())
        self.assertEqual(doc["format"], "fidune.credentials.v1")
        self.assertEqual(set(doc["envs"]["local"]), {"base", "refresh_token", "space", "space_name"})
        raw = self.cred_path.read_text()
        self.assertNotIn("fba_", raw, "the access token is never written")
        self.assertNotIn("fbd_", raw, "the device code is never written")
        for t in self.tokens_seen():
            self.assertNotIn(t, text)
        # The device request: the built-in client, the resource, scope drafts; no secret anywhere.
        da = next(e for e in self.door.log if e["path"].endswith("/device_authorization"))
        form = dict(x.split("=", 1) for x in da["body"].decode().split("&"))
        self.assertEqual(form["client_id"], "fidune-agents")
        self.assertEqual(form["scope"], "drafts")
        self.assertIn("resource", form)
        self.assertTrue({k.lower(): v for k, v in da["headers"].items()}["user-agent"].startswith("fidune-agents/"))

    def test_owner_declines(self):
        self.door.device_script = ["authorization_pending", "access_denied"]
        with self.assertRaises(remote.RemoteError) as c:
            self.login()
        self.assertEqual(c.exception.code, remote.EXIT_AUTH)
        self.assertFalse(self.cred_path.exists())

    def test_code_expires(self):
        self.door.device_script = ["authorization_pending"]  # then expired_token, for every code
        self.door.user_codes = iter(["AAAA-0001", "AAAA-0002", "AAAA-0003", "AAAA-0004", "AAAA-0005"])
        code, out, err = self.cli("login", "--env", "local")
        self.assertEqual(code, 3, "a login that timed out stays 3 (5 is a stored login that expired)")
        self.assertIn("expired 4 times", err)
        self.assertFalse(self.cred_path.exists())
        # The first code, then MAX_NEW_CODES (3) new ones, each shown; never a fifth.
        self.assertEqual(remote.MAX_NEW_CODES, 3)
        self.assertEqual(re.findall(r"^    (AAAA-000\d)$", out, re.M), ["AAAA-0001", "AAAA-0002", "AAAA-0003", "AAAA-0004"])
        self.assertEqual(len([e for e in self.door.log if e["path"].endswith("/device_authorization")]), 4)
        self.assertIn("A new code (3 of 3)", out)

    def test_a_new_code_after_one_runs_out_is_approved(self):
        self.door.device_scripts = [["authorization_pending"], ["authorization_pending", "approved"]]
        self.door.user_codes = iter(["AAAA-0001", "AAAA-0002"])
        code, out, err = self.cli("login", "--env", "local")
        self.assertEqual(code, 0, out + err)
        self.assertIn("The code ran out before it was approved. A new code (1 of 3)", out)
        self.assertEqual(re.findall(r"^    (AAAA-000\d)$", out, re.M), ["AAAA-0001", "AAAA-0002"])
        self.assertIn('Connected to the Space "Morning picks"', out)

    def test_the_login_text_names_the_route_and_the_time(self):
        code, out, err = self.cli("login", "--env", "local")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Signing in to: local (this computer)", out)
        self.assertIn("On your device: Fidune > Library > Spaces > Your Space > ... > Edit your Space > Connected builders > "
                      "Approve a builder, and type", out)
        self.assertIn("works for 10 min; a new code appears if it runs out", out)
        self.assertNotIn("iPhone", out, "STU-13: the copy says device")

    def test_metadata_must_name_this_environment(self):
        for over in ({"issuer": "https://evil.example/v1/builder"},
                     {"token_endpoint": "https://evil.example/token"},
                     {"device_authorization_endpoint": "https://evil.example/device"},
                     {"grant_types_supported": ["authorization_code"]}):
            self.door.metadata_over = over
            self.door.log.clear()
            with self.assertRaises(remote.RemoteError) as c:
                self.login()
            self.assertEqual(c.exception.code, remote.EXIT_REFUSED, over)
            self.assertEqual([e["path"] for e in self.door.log if e["method"] == "POST"], [], "nothing was sent")

    def test_a_redirect_is_never_followed(self):
        self.door.metadata_status = 302
        with self.assertRaises(remote.RemoteError):
            self.login()
        self.assertFalse(any(e["path"] == "/elsewhere" for e in self.door.log))

    def test_a_second_login_revokes_the_first_grant(self):
        self.login()
        first = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.login()
        self.assertIn(first, self.door.revoked_tokens)
        self.assertNotEqual(json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"], first)

    def test_environments_are_pinned(self):
        with self.assertRaises(remote.RemoteError) as c:
            remote.base_for("staging")  # not a pinned environment
        self.assertEqual(c.exception.code, 2)
        self.assertEqual(sorted(remote.ENVS), ["alpha", "dev"])
        self.assertEqual(remote.DEFAULT_ENV, "alpha")  # AG-10: the plane creators use (CREATORS.md)
        for bad in ("http://example.com:80/dev", "https://127.0.0.1:443/dev", "http://127.0.0.1.evil.example:8/dev",
                    "http://localhost:8787/dev", "http://127.0.0.1:0/dev", "http://127.0.0.1:99999", ""):
            with self.assertRaises(remote.RemoteError, msg=bad):
                remote.base_for("local", {remote.LOCAL_BASE_VAR: bad})
        self.assertEqual(remote.base_for("local", {remote.LOCAL_BASE_VAR: "http://127.0.0.1:8787/dev"}),
                         "http://127.0.0.1:8787/dev")
        self.assertTrue(remote.ENVS["dev"].startswith("https://"))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["login", "--url", "https://evil.example"])  # no free URL (phishing guard)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as c:
            cli.main(["login", "--env", "staging"])  # argparse: only the pinned environments and local
        self.assertEqual(c.exception.code, 2)
        with mock.patch.dict(remote.ENVS, {"alpha": None}):  # an unpublished address still refuses, exit 2
            code, _, err = self.cli("login", "--env", "alpha")
        self.assertEqual(code, 2)
        self.assertIn("not published", err)


# Issue #665 (0.2.1): the alpha builder address. These are the issuer and resource the alpha door published at
# https://alpha.fidune.ai/v1/builder/.well-known/oauth-authorization-server and .../oauth-protected-resource on
# 2026-12-23 (cloud api.yaml FIDUNE_BUILDER_BASE = the execute-api URL, builder-wire §1).
ALPHA_ISSUER = "https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha/v1/builder"
ALPHA_RESOURCE = ALPHA_ISSUER + "/mcp"


class AlphaRelay(remote.Http):
    """TEST ONLY: stands in for the alpha door's HTTPS endpoint. Every URL the CLI asks for must start with the
    pinned alpha base; the request goes to the loopback fake door with the alpha base swapped for the door's, and
    the answer comes back with the door's base swapped for alpha's, as the real alpha door answers. The client's own
    checks (metadata issuer and endpoints, resource, WWW-Authenticate) run unchanged against the alpha addresses."""

    def __init__(self, local_base: str):
        super().__init__(local=True)
        self.alpha, self.local = remote.ENVS["alpha"], local_base
        self.urls: list[str] = []

    def _swap(self, data: bytes | None, old: str, new: str) -> bytes | None:
        if not data:
            return data
        q = urllib.parse.quote_plus
        return data.replace(old.encode(), new.encode()).replace(q(old).encode(), q(new).encode())

    def request(self, method, url, body=None, headers=None):
        self.urls.append(url)
        if not url.startswith(self.alpha + "/"):
            raise AssertionError(f"left the alpha base: {url}")
        status, h, data = super().request(method, self.local + url[len(self.alpha):],
                                          self._swap(body, self.alpha, self.local), headers)
        h = {k: v.replace(self.local, self.alpha) for k, v in h.items()}
        return status, h, self._swap(data, self.local, self.alpha)


class Alpha(World):
    """`login --env alpha` and `push --env alpha` go to the pinned alpha door, and only there."""

    def setUp(self):
        super().setUp()
        self.relay = AlphaRelay(self.base)

    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        made = lambda env: remote.Builder(env=env, http=self.relay, creds=remote.Credentials(self.cred_path),
                                          sleep=self.sleeps.append, environ={"XDG_CONFIG_HOME": str(self.config)})
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv), remote_builder=made)
        return code, out.getvalue(), err.getvalue()

    def test_the_alpha_address_is_published_and_https(self):
        self.assertEqual(remote.base_for("alpha"), "https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha")
        b = remote.Builder(env="alpha", creds=remote.Credentials(self.cred_path))
        self.assertEqual((b.issuer, b.resource), (ALPHA_ISSUER, ALPHA_RESOURCE))
        self.assertEqual(remote.Builder(creds=remote.Credentials(self.cred_path)).env, "alpha", "the default is alpha")

    def test_every_command_says_which_plane_it_uses(self):
        """AG-10: without --env and without a login a command goes to alpha, the plane CREATORS.md describes; after a
        login on another plane it goes there. Each one says which, `push` in its own first line."""
        def plane(env):
            return f"Fidune plane: {remote.env_label(env)}\n"

        for argv in (["drafts"], ["logout"]):
            self.assertIn(plane("alpha"), self.cli(*argv)[2], argv)
        self.assertIn(plane("dev"), self.cli("drafts", "--env", "dev")[2])
        _, out, err = self.cli("push", str(GAME))
        self.assertTrue(out.startswith("Uploading to: alpha (test)\n"), out)
        self.assertNotIn("Fidune plane", err, "push says it once")
        code, out, err = self.cli("login")
        self.assertEqual(code, 0, out + err)
        self.assertIn(plane("alpha"), err)
        self.login()  # on `local`: now the last login
        self.assertIn(plane("local"), World.cli(self, "drafts")[2])

    def test_login_then_push_reach_only_the_alpha_door(self):
        code, out, err = self.cli("login", "--env", "alpha")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.relay.urls[0], ALPHA_ISSUER + "/.well-known/oauth-authorization-server")
        da = next(e for e in self.door.log if e["path"].endswith("/device_authorization"))
        form = {k: v[0] for k, v in urllib.parse.parse_qs(da["body"].decode()).items()}
        self.assertEqual(form["resource"], f"{self.base}/v1/builder/mcp", "the alpha resource, as the door sees it")
        envs = json.loads(self.cred_path.read_text())["envs"]
        self.assertEqual(list(envs), ["alpha"], "the grant is kept for alpha only")
        self.assertEqual(envs["alpha"]["base"], remote.ENVS["alpha"])
        self.door.log.clear()
        code, out, err = self.cli("push", str(GAME), "--env", "alpha", "--note", "alpha try")
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"Server digest {hosted.scan(str(GAME)).digest}", out)
        (d,) = self.door.drafts.values()
        self.assertEqual((d["state"], d["note"], d["way"]), ("ready", "alpha try", "cli"))
        self.assertTrue(self.relay.urls)
        self.assertTrue(all(u.startswith(remote.ENVS["alpha"] + "/v1/builder/") for u in self.relay.urls))
        self.assertIn(ALPHA_RESOURCE, self.relay.urls)

    def test_an_alpha_grant_is_not_used_for_dev(self):
        self.assertEqual(self.cli("login", "--env", "alpha")[0], 0)
        code, _, err = self.cli("push", str(GAME), "--env", "dev")
        self.assertEqual(code, 3, err)
        self.assertFalse(any("/dev/" in u for u in self.relay.urls), "nothing went to dev")

    def test_an_alpha_door_naming_another_issuer_is_refused(self):
        self.door.metadata_over = {"issuer": "https://evil.example/alpha/v1/builder"}
        code, _, err = self.cli("login", "--env", "alpha")
        self.assertEqual(code, 4, err)
        self.assertFalse(self.cred_path.exists())
        self.assertEqual(self.door.device_codes, {}, "no device request after a bad issuer")


class Push(World):
    def setUp(self):
        super().setUp()
        self.login()
        self.door.log.clear()

    def test_push_a_starter_game_gives_the_local_digest(self):
        code, out, err = self.cli("push", str(GAME), "--env", "local", "--note", "first try")
        self.assertEqual(code, 0, out + err)
        local = hosted.scan(str(GAME)).digest
        self.assertIn(f"digest={local}", out)
        self.assertIn(f"Server digest {local}", out)
        self.assertIn("Nothing was published", out)
        (d,) = self.door.drafts.values()
        self.assertEqual((d["state"], d["digest"], d["note"], d["way"]), ("ready", local, "first try", "cli"))
        calls = self.mcp_calls()
        names = [c["params"]["name"] for c in calls]
        self.assertEqual(names, ["list_space", "upload_draft", "upload_draft", "list_space"],
                         "the rule-set question, begin, then one call with every part; then list_space (is one of "
                         "that title live?)")
        begin = calls[1]["params"]["arguments"]
        self.assertEqual([f["path"] for f in begin["files"]],
                         ["fidune-space.js", "game.js", "hosted.json", "index.html", "style.css"])
        self.assertNotIn("submit_draft", names)

    def test_mcp_requests_follow_the_modern_era(self):
        self.cli("push", str(GAME), "--env", "local")
        for e in (x for x in self.door.log if x["path"].endswith("/mcp")):
            body = json.loads(e["body"])
            h = {k.lower(): v for k, v in e["headers"].items()}
            self.assertEqual(h["mcp-protocol-version"], "2026-07-28")
            self.assertEqual(h["mcp-method"], "tools/call")
            self.assertEqual(h["mcp-name"], body["params"]["name"])
            self.assertEqual(body["params"]["_meta"], {"io.modelcontextprotocol/protocolVersion": "2026-07-28"})
            self.assertRegex(h["authorization"], r"^Bearer fba_[A-Za-z0-9_-]{43}$")
            self.assertEqual(e["query"], "", "never a token in a URL")
        for e in self.door.log:
            for t in self.tokens_seen():
                self.assertNotIn(t, e["path"] + "?" + e["query"])

    def test_every_push_vector_reaches_its_digest_through_the_door(self):
        """SBA-08: the files of every push-v1 case, pushed, give the vector's digest, with the vector's parts."""
        doc = json.loads(VECTORS.read_text())
        self.assertEqual(doc["part"], remote.PART)
        for case in doc["cases"]:
            with self.subTest(case["name"]):
                folder = Path(self.tmp.name) / "v" / case["name"]
                for p, b in decode_files(case["files"]).items():
                    (folder / p).parent.mkdir(parents=True, exist_ok=True)
                    (folder / p).write_bytes(b)
                self.door.log.clear()
                self.door.need_everything = True
                b = self.builder()
                r = b.push(folder)
                self.assertEqual(r["digest"], case["expect"]["digest"])
                calls = self.mcp_calls()
                self.assertEqual(calls[0]["params"]["arguments"]["files"], case["expect"]["declare"])
                sent = [[{"path": f["path"], "part": f["part"], "parts": f["parts"],
                          "bytes": len(base64.b64decode(f["b64"]))} for f in c["params"]["arguments"]["files"]]
                        for c in calls[1:]]
                self.assertEqual(sent, case["expect"]["calls"])
        self.assertLess(self.door.max_body, fake_builder.MAX_BODY, "every body under the door's 1 MiB")

    def test_files_the_server_holds_are_not_sent_again(self):
        self.assertEqual(self.cli("push", str(GAME), "--env", "local")[0], 0)
        self.door.log.clear()
        code, out, _ = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 0)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "upload_draft", "list_space"],
                         "the rule-set question, begin only (dedupe), then the live check")
        self.assertIn("0 part(s) sent", out)

    def test_submit_puts_it_in_the_owners_list_and_still_does_not_publish(self):
        code, out, _ = self.cli("push", str(GAME), "--env", "local", "--submit")
        self.assertEqual(code, 0)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()][-2:], ["submit_draft", "list_space"])
        self.assertIn("Submitted for your review: submitted (not published)", out)

    def test_a_failing_bundle_is_refused_locally_and_nothing_is_sent(self):
        bad = self.copy(GAME)
        (bad / "game.js").write_text((bad / "game.js").read_text() + '\nfetch("https://example.com/x");\n')
        code, out, err = self.cli("push", str(bad), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("[SPC-27.network]", out)
        self.assertIn("[SPC-08.remote]", out)
        self.assertIn("nothing was uploaded", err)
        self.assertEqual([e["path"].rsplit("/", 1)[-1] for e in self.door.log], ["token", "mcp"],
                         "an access token and the rule-set question only; no file was sent")
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space"])

    def test_a_broken_house_placement_is_refused_locally(self):
        bad = self.copy(HOUSE)
        (bad / "place.js").write_text('export default {"items": [{"slot": 99, "experience": "x", "label": "X"}]};\n')
        code, out, _ = self.cli("push", str(bad), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("[SPC-24.place]", out)
        self.assertEqual([e["path"].rsplit("/", 1)[-1] for e in self.door.log], ["token", "mcp"],
                         "an access token and the rule-set question only; no file was sent")
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space"])

    def test_only_hosted_bundles_and_experience_drafts_are_pushed(self):
        # SBA-10 (builder-wire v1.5): a template experience pushes too (test_push_an_experience_draft); an agent
        # package and a package Space do not. A hosted kit's parent folder now finds its bundle/ (one-command push,
        # tests/test_push_flow.py).
        for folder in (STARTERS / "lite-agent", STARTERS / "space"):
            code, _, err = self.cli("push", str(folder), "--env", "local")
            self.assertEqual(code, 2, folder)
            self.assertIn("hosted.json", err)
            self.assertIn("experience.json", err)
        code, _, _ = self.cli("push", str(Path(self.tmp.name) / "missing"), "--env", "local")
        self.assertEqual(code, 2)
        self.assertEqual(self.door.log, [])

    def test_push_an_experience_draft_sends_only_experience_json(self):
        """SBA-10: a folder with experience.json and no hosted.json pushes that one file; the server's digest is the
        local one and the experience-draft-v1 vector's push case."""
        folder = self.copy(STARTERS / "experience-quiz")
        (folder / "notes.txt").write_text("my own notes, never sent\n")
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 0, out + err)
        doc = json.loads((ROOT / "spec" / "vectors" / "experience-draft-v1.json").read_text())
        (case,) = doc["push"]
        self.assertIn(f"digest={case['expect']['digest']}", out)
        self.assertIn("Checked locally: experience 'Five quick questions'", out)
        self.assertIn(f"digest={case['expect']['digest']}  age=4+", out)  # a quiz shows no outside content
        calls = self.mcp_calls()
        self.assertEqual(calls[0]["params"]["arguments"]["files"], case["expect"]["declare"])
        sent = [[{"path": f["path"], "part": f["part"], "parts": f["parts"], "bytes": len(base64.b64decode(f["b64"]))}
                 for f in c["params"]["arguments"]["files"]] for c in calls[1:-1]]
        self.assertEqual(sent, case["expect"]["calls"])
        self.assertEqual(calls[-1]["params"]["name"], "list_space")
        (d,) = self.door.drafts.values()
        self.assertEqual((d["state"], d["digest"]), ("ready", case["expect"]["digest"]))

    def test_an_experience_with_outside_links_pushes_at_17(self):
        """The band comes from the content: links out of the app put a template experience at 17 (spec/push.md)."""
        folder = self.copy(STARTERS / "experience-calculator")
        m = json.loads((folder / "experience.json").read_text(encoding="utf-8"))
        m["links"] = [{"title": "Fuel prices", "url": "https://example.com/fuel"}]
        (folder / "experience.json").write_text(json.dumps(m), encoding="utf-8")
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 0, out + err)
        self.assertIn("age=17+", out)
        (d,) = self.door.drafts.values()
        self.assertEqual(d["digest"], hosted.scan(str(folder)).digest)
        self.assertEqual(hosted.scan(str(folder)).manifest["age"], 17)

    def test_an_experience_with_fidune_media_is_refused_locally(self):
        folder = self.copy(STARTERS / "experience-media-collection")
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("[SBA-10.experience] experience.json: Fidune media", out)
        self.assertEqual(self.door.log, [])

    def test_an_oversized_experience_is_refused_reading_only_its_limit(self):
        folder = Path(self.tmp.name) / "big"
        folder.mkdir()
        (folder / "experience.json").write_bytes(b" " * (hosted.MAX_EXPERIENCE + 5000))
        code, out, _ = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn(f"[bundle.size] experience.json: {hosted.MAX_EXPERIENCE + 1} bytes", out)
        self.assertEqual(self.door.log, [])

    def test_a_long_note_is_refused_before_any_request(self):
        for note in ("x" * 201, "line\nbreak", "esc\x1b[2J"):
            code, _, _ = self.cli("push", str(GAME), "--env", "local", "--note", note)
            self.assertEqual(code, 2, note)
        self.assertEqual(self.door.log, [])

    def test_the_servers_check_can_still_refuse(self):
        self.door.extra_problem = {"rule": "SPC-08.secret", "path": "game.js"}
        code, out, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("  - [SPC-08.secret] game.js", out)
        self.assertIn("SBA-06", err)

    def test_a_different_server_digest_is_refused(self):
        self.door.digest_mode = "stub"
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 4)
        self.assertIn("Do not publish this draft", err)

    def test_a_plane_on_hosted_v2_gives_the_marked_digest_and_the_push_goes_on(self):
        """HostedRules=v2 (space-wire v1.118 §10.14): push asks the plane its rule set (list_space `rules`), checks
        with hosted-v2 here, and expects the release digest with `rules: 2`, which the plane signs into it."""
        self.door.rules = 2
        code, out, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 0, out + err)
        marked = hosted.digest_of({**hosted.scan(str(GAME), rules=2).manifest, "rules": 2})
        self.assertNotEqual(marked, hosted.scan(str(GAME)).digest)
        self.assertIn("same rules as Fidune's server (hosted-v2)", out)
        self.assertIn(f"digest={marked}", out)
        self.assertIn(f"Server digest {marked}", out)
        (d,) = self.door.drafts.values()
        self.assertEqual((d["state"], d["digest"]), ("ready", marked))
        self.assertEqual(self.mcp_calls()[0]["params"]["name"], "list_space", "asked before the local check")

    def v2_only_bundle(self) -> Path:
        """The starter game with a glTF model: hosted-v2 takes .glb, hosted-v1 refuses the type."""
        from tools.hosted_vectors import GLB
        folder = self.copy(GAME)
        (folder / "room.glb").write_bytes(GLB)
        return folder

    def test_a_bundle_only_hosted_v2_takes_is_checked_with_the_planes_rules(self):
        folder = self.v2_only_bundle()
        self.door.rules = 1
        code, out, _ = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 1, "a v1 plane: refused here")
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space"], "no file was sent")
        self.door.rules = 2
        self.door.log.clear()
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 0, out + err)
        (d,) = self.door.drafts.values()
        self.assertEqual(d["digest"], hosted.digest_of({**hosted.scan(str(folder), rules=2).manifest, "rules": 2}))

    def test_a_plane_that_does_not_say_or_cannot_be_asked_is_v1(self):
        folder = self.v2_only_bundle()
        for case in ("older plane", "list_space refused"):
            with self.subTest(case=case):
                self.door.says_rules = case != "older plane"
                self.door.tool_error = {"list_space": {"err": "paused"}} if case == "list_space refused" else {}
                code, out, _ = self.cli("push", str(folder), "--env", "local")
                self.assertEqual(code, 1, out)
                self.assertNotIn("hosted-v2", out)
                code, out, err = self.cli("push", str(GAME), "--env", "local")
                self.assertEqual(code, 0, out + err)
                self.assertIn(f"Server digest {hosted.scan(str(GAME)).digest}", out)

    def test_an_experience_draft_is_never_marked_on_hosted_v2(self):
        self.door.rules = 2
        code, out, err = self.cli("push", str(self.copy(STARTERS / "experience-quiz")), "--env", "local")
        self.assertEqual(code, 0, out + err)
        (case,) = json.loads((ROOT / "spec" / "vectors" / "experience-draft-v1.json").read_text())["push"]
        self.assertIn(f"Server digest {case['expect']['digest']}", out)
        self.assertNotIn("hosted-v2", out)

    def test_a_revoked_grant_fails_at_once(self):
        """SBA-04: the owner revokes on their device; the next push exits 5 (EXIT_AUTH_EXPIRED) before any upload and
        forgets the login."""
        for g in self.door.grants:
            self.door.revoke_grant(g)
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, remote.EXIT_AUTH_EXPIRED)
        self.assertIn("login", err)
        self.assertEqual(self.mcp_calls(), [])
        self.assertFalse(self.cred_path.exists())

    def test_an_expired_access_token_is_refreshed_once_and_rotated(self):
        before = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        b = self.builder()
        b.refresh()
        self.door.unauthorized_next = 1
        b.tool("list_space", {})
        after = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.assertNotEqual(before, after)
        self.assertTrue(self.door.refresh[before]["used"])
        self.door.unauthorized_next = 2
        with self.assertRaises(remote.RemoteError) as c:
            b.tool("list_space", {})
        self.assertEqual(c.exception.code, remote.EXIT_AUTH_EXPIRED)  # 401 again after a fresh token: the grant is gone

    def test_a_reused_refresh_token_ends_the_grant(self):
        self.door.grace = False  # past builder-wire §3's 30 s grace
        doc = json.loads(self.cred_path.read_text())
        old = doc["envs"]["local"]["refresh_token"]
        self.builder().refresh()
        self.cred_path.write_text(json.dumps(doc))  # a stale copy of the file comes back
        os.chmod(self.cred_path, 0o600)
        with self.assertRaises(remote.RemoteError) as c:
            self.builder().refresh()
        self.assertEqual(c.exception.code, remote.EXIT_AUTH_EXPIRED)
        self.assertFalse(self.door.grants[self.door.refresh[old]["grant"]]["live"])

    def test_tool_refusals_exit_4_naming_the_code(self):
        self.door.tool_error["upload_draft"] = {"err": "paused", "until": 1797415203000}
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 4)
        self.assertIn("paused", err)
        self.assertIn("2026-", err)
        self.door.tool_error = {"upload_draft": {"err": "space_unavailable"}}
        self.assertEqual(self.cli("push", str(GAME), "--env", "local")[0], 4)
        self.door.tool_error = {}
        self.door.rate_limited = True
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 4)
        self.assertIn("wait 60 s", err)

    def test_space_guard(self):
        code, _, err = self.cli("push", str(GAME), "--env", "local", "--space", "u-0000000000")
        self.assertEqual(code, 3)
        self.assertIn("not u-0000000000", err)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "list_space"],
                         "the rule-set question, then the Space guard; no file was sent")
        self.assertEqual(self.cli("push", str(GAME), "--env", "local", "--space", "u-3f2a9c1b7d")[0], 0)


class Drafts(World):
    def test_list_and_one_draft(self):
        self.login()
        self.door.extra_problem = {"rule": "SPC-08.secret", "path": "game.js"}
        self.assertEqual(self.cli("push", str(GAME), "--env", "local")[0], 1)
        (d,) = self.door.drafts.values()
        d["review_notes"] = "Please add\x1b[31m alt text"
        self.door.unicode_name = "Phòng đọc ‮evil"
        code, out, _ = self.cli("drafts", "--env", "local")
        self.assertEqual(code, 0)
        self.assertIn("Phòng đọc ?evil", out, "Unicode letters stay; bidi overrides do not")
        self.assertIn(d["draft"], out)
        self.assertIn("failed", out)
        self.assertIn("2026-12-16T", out)
        code, out, _ = self.cli("drafts", d["draft"], "--env", "local")
        self.assertEqual(code, 0)
        self.assertIn("[SPC-08.secret] game.js", out)
        self.assertIn("Please add?[31m alt text", out)
        self.assertNotIn("\x1b", out)
        self.assertEqual(self.cli("drafts", "../etc", "--env", "local")[0], 2)

    def test_not_logged_in(self):
        code, _, err = self.cli("drafts", "--env", "local")
        self.assertEqual(code, 3)
        self.assertIn("login", err)


class Logout(World):
    def test_revokes_and_deletes(self):
        self.login()
        token = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        code, out, _ = self.cli("logout", "--env", "local")
        self.assertEqual(code, 0)
        self.assertIn(token, self.door.revoked_tokens)
        self.assertFalse(self.cred_path.exists())
        self.assertNotIn(token, out)
        self.assertEqual(self.cli("logout", "--env", "local")[0], 0)
        self.assertEqual(self.cli("push", str(GAME), "--env", "local")[0], 3)

    def test_unreachable_server_still_deletes_the_token(self):
        """Review 2026-12-20 #12: the token is gone from this computer, so exit 0 with a warning to revoke."""
        self.login()
        self.srv.shutdown()
        self.srv.server_close()
        code, out, _ = self.cli("logout", "--env", "local")
        self.assertEqual(code, 0)
        self.assertIn("warning:", out)
        self.assertIn("Connected builders", out)
        self.assertFalse(self.cred_path.exists())
        self.srv, _ = fake_builder.serve(self.door)  # for tearDown


class CredentialsFile(unittest.TestCase):
    def test_refused_when_others_can_read_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = remote.Credentials(Path(tmp) / "fidune" / "credentials.json")
            c.put("dev", {"base": "b", "refresh_token": "fbr_" + "A" * 43, "space": "", "space_name": ""})
            self.assertEqual(stat.S_IMODE(c.path.stat().st_mode), 0o600)
            os.chmod(c.path, 0o644)
            with self.assertRaises(remote.RemoteError) as e:
                c.get("dev")
            self.assertEqual(e.exception.code, 2)
            self.assertIn("chmod 600", e.exception.message)
            os.chmod(c.path, 0o600)
            self.assertIsNotNone(c.get("dev"))
            c.put("dev", None)
            self.assertFalse(c.path.exists())

    def test_a_symlink_or_junk_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "credentials.json"
            p.write_text("{not json")
            os.chmod(p, 0o600)
            with self.assertRaises(remote.RemoteError):
                remote.Credentials(p).load()
            p.unlink()
            (Path(tmp) / "elsewhere").write_text("{}")
            p.symlink_to(Path(tmp) / "elsewhere")
            with self.assertRaises(remote.RemoteError):
                remote.Credentials(p).load()

    def test_a_malformed_token_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = remote.Credentials(Path(tmp) / "c.json")
            c.put("dev", {"base": "b", "refresh_token": "not-a-token\r\nX: y", "space": "", "space_name": ""})
            self.assertIsNone(c.get("dev"))


class Plan(unittest.TestCase):
    def test_split_and_batches(self):
        self.assertEqual([len(x) for x in remote.split(b"")], [0])
        self.assertEqual([len(x) for x in remote.split(b"x" * remote.PART)], [remote.PART])
        self.assertEqual([len(x) for x in remote.split(b"x" * (remote.PART + 1))], [remote.PART, 1])
        self.assertEqual(len(remote.split(b"x" * hosted.MAX_FILE)), 6)
        self.assertLessEqual(len(remote.split(b"x" * hosted.MAX_FILE)), remote.MAX_PARTS)
        parts = {"a": remote.split(b"a" * 10), "b": remote.split(b"b" * (remote.PART + 5))}
        calls = remote.batches(parts, ["b", "a"])
        self.assertEqual([[(f["path"], f["part"]) for f in c] for c in calls], [[("a", 0)], [("b", 0)], [("b", 1)]])

    def test_one_part_fits_one_mcp_body(self):
        """A full part alone, base64, in the real envelope, stays under 1 MiB."""
        body = remote.rpc_body(10 ** 12, "upload_draft", {"draft": "d" * 64, "files": [
            {"path": "p" * hosted.MAX_PATH, "b64": base64.b64encode(b"x" * remote.PART).decode(), "part": 7, "parts": 8}]})
        self.assertLessEqual(len(body), remote.MAX_BODY)


# ---------------------------------------------------------------- review fixes (2026-12-20)


class FlakyCredentials(remote.Credentials):
    """A credentials file on a full disk: the next `fail` writes that keep an entry fail with ENOSPC (removing the
    last entry is an unlink, which a full disk still allows)."""

    def __init__(self, path: Path, fail: int = 0):
        super().__init__(path)
        self.fail = fail

    def _write(self, doc: dict) -> None:
        if doc["envs"] and self.fail:
            self.fail -= 1
            raise OSError(28, "No space left on device")
        super()._write(doc)


class ExitCodes(World):
    """#1: nothing reaches the person as a traceback or as exit 1 (1 means "checks failed")."""

    def test_a_broken_answer_is_exit_2_not_a_traceback(self):
        self.login()
        for fault in ("short", "drop"):
            self.door.mcp_faults = [fault]
            code, _, err = self.cli("drafts", "--env", "local")
            self.assertEqual(code, 2, fault)
            self.assertIn("could not reach", err)
            self.assertNotIn("Traceback", err)

    def test_http_exception_is_a_transient_remote_error(self):
        self.door.token_faults = ["short"]
        h = remote.Http(local=True)
        with self.assertRaises(remote.RemoteError) as c:
            h.form(self.base + "/v1/builder/oauth/token", {"grant_type": "x"})
        self.assertEqual(c.exception.code, 2)
        self.assertTrue(c.exception.transient)

    def test_an_unwritable_credentials_folder_is_exit_2(self):
        folder = self.cred_path.parent
        folder.mkdir(parents=True)
        c = remote.Credentials(self.cred_path)
        os.chmod(folder, 0o500)
        try:
            with self.assertRaises(remote.RemoteError) as e:
                c.put("local", {"base": "b", "refresh_token": "fbr_" + "A" * 43, "space": "", "space_name": ""})
            self.assertEqual(e.exception.code, 2)
        finally:
            os.chmod(folder, 0o700)

    def test_login_revokes_the_new_grant_when_it_cannot_be_stored(self):
        folder = self.cred_path.parent
        folder.mkdir(parents=True)
        os.chmod(folder, 0o500)
        try:
            code, _, err = self.cli("login", "--env", "local")
        finally:
            os.chmod(folder, 0o700)
        self.assertEqual(code, 2, err)
        (grant,) = self.door.grants
        self.assertFalse(self.door.grants[grant]["live"], "the grant whose token could not be kept is ended")
        minted = [t for t, r in self.door.refresh.items() if r["grant"] == grant]
        self.assertEqual(self.door.revoked_tokens, minted)
        self.assertEqual(self.mcp_calls(), [])

    def test_an_unexpected_error_is_exit_4_or_2_never_1(self):
        self.login()
        for exc, want in ((TypeError("boom fbr_secret"), 4), (KeyError("x"), 4), (PermissionError(13, "denied"), 2)):
            with mock.patch.object(remote.Builder, "drafts", side_effect=exc):
                code, out, err = self.cli("drafts", "--env", "local")
            self.assertEqual(code, want, exc)
            self.assertIn(type(exc).__name__, err)
            self.assertNotIn("Traceback", err)
            self.assertNotIn("fbr_secret", out + err, "only the type is named")


class RefreshSaving(World):
    """#2: a rotated refresh token the file will not take."""

    def flaky(self, fail: int) -> remote.Builder:
        return remote.Builder(env="local", creds=FlakyCredentials(self.cred_path, fail), out=self.lines.append,
                              sleep=self.sleeps.append, environ=self.environ)

    def test_one_failed_write_is_tried_again(self):
        self.login()
        before = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        b = self.flaky(1)
        b.refresh()
        after = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.assertNotEqual(before, after)
        self.assertEqual(self.door.refresh[after]["used"], False)
        self.assertFalse(any("warning" in x for x in self.lines))

    def test_the_new_token_lives_in_memory_and_the_spent_one_is_dropped(self):
        self.login()
        spent = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        b = self.flaky(10)
        b.tool("list_space", {})
        warnings = [x for x in self.lines if x.startswith("warning:")]
        self.assertEqual(len(warnings), 1)
        self.assertIn("could not save the login", warnings[0])
        self.assertIn("fidune-agents login", warnings[0])
        self.assertFalse(self.cred_path.exists(), "the spent token is not left for a later run to replay")
        # The access token expires: the next refresh uses the token in memory, not the spent one; the grant lives.
        self.door.unauthorized_next = 1
        b.tool("list_space", {})
        grant = self.door.refresh[spent]["grant"]
        self.assertTrue(self.door.grants[grant]["live"])
        self.assertEqual(sum(1 for r in self.door.refresh.values() if r["used"]), 2, "the spent one, then the memory one")
        for t in self.tokens_seen():
            self.assertNotIn(t, "\n".join(self.lines))

    def test_a_lost_refresh_answer_is_retried_inside_the_grace(self):
        self.login()
        self.door.grace = True
        self.door.token_faults = ["lost"]
        b = self.builder()
        b.refresh()
        self.assertEqual(self.sleeps[-1], 1)
        stored = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        grant = self.door.refresh[stored]["grant"]
        self.assertTrue(self.door.grants[grant]["live"], "the retry got the same pair, no reuse alarm")
        self.assertFalse(self.door.refresh[stored]["used"])

    def test_a_5xx_refresh_is_retried_once(self):
        self.login()
        self.door.token_faults = [503]
        self.builder().refresh()
        self.door.token_faults = [503, 503]
        with self.assertRaises(remote.RemoteError) as c:
            self.builder().refresh()
        self.assertEqual(c.exception.code, 4)


class CredentialsRead(unittest.TestCase):
    """#3: the file is opened once, without following a link, and checked on that descriptor."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "credentials.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_fifo_a_folder_and_a_link_are_refused_without_blocking(self):
        os.mkfifo(self.path)
        with self.assertRaises(remote.RemoteError) as c:
            remote.Credentials(self.path).load()
        self.assertIn("not a plain file", c.exception.message)
        self.path.unlink()
        self.path.mkdir()
        with self.assertRaises(remote.RemoteError):
            remote.Credentials(self.path).load()
        self.path.rmdir()
        target = Path(self.tmp.name) / "real.json"
        target.write_text(json.dumps({"format": remote.CRED_FORMAT, "envs": {}}))
        os.chmod(target, 0o600)
        self.path.symlink_to(target)
        with self.assertRaises(remote.RemoteError) as c:
            remote.Credentials(self.path).load()
        self.assertIn("not a plain file", c.exception.message)

    def test_the_checks_use_the_open_descriptor(self):
        self.path.write_text(json.dumps({"format": remote.CRED_FORMAT, "envs": {}}))
        os.chmod(self.path, 0o600)
        real_open = os.open
        swapped = []

        def open_then_swap(path, flags, *a):
            fd = real_open(path, flags, *a)
            if Path(path) == self.path and not swapped:  # after the open, someone loosens the path's mode
                swapped.append(True)
                os.chmod(self.path, 0o644)
            return fd

        with mock.patch.object(remote.os, "open", open_then_swap):
            with self.assertRaises(remote.RemoteError) as c:
                remote.Credentials(self.path).load()
        self.assertIn("chmod 600", c.exception.message, "fstat of the descriptor sees the file as it is now")
        flags = []
        with mock.patch.object(remote.os, "open", lambda p, f, *a: (flags.append(f), real_open(p, f, *a))[1]):
            os.chmod(self.path, 0o600)
            remote.Credentials(self.path).load()
        self.assertTrue(flags[0] & os.O_NOFOLLOW and flags[0] & os.O_CLOEXEC)
        self.assertEqual(flags[0] & os.O_ACCMODE, os.O_RDONLY)

    def test_a_huge_file_is_refused(self):
        self.path.write_bytes(b" " * (remote.MAX_CRED_FILE + 10))
        os.chmod(self.path, 0o600)
        with self.assertRaises(remote.RemoteError):
            remote.Credentials(self.path).load()


class Concurrency(World):
    """#4: a lock around read-modify-write (and the whole refresh); a stale invalid_grant deletes nothing newer."""

    def test_the_lock_excludes_another_open_of_the_same_file(self):
        import threading
        a = remote.Credentials(self.cred_path)
        b = remote.Credentials(self.cred_path)
        got = threading.Event()

        def other():
            with b.locked():
                got.set()

        with a.locked():
            with a.locked():  # re-entrant within one object
                t = threading.Thread(target=other)
                t.start()
                self.assertFalse(got.wait(0.3), "the second open waits while the first holds the lock")
        t.join(5)
        self.assertTrue(got.is_set())
        self.assertEqual(stat.S_IMODE(a.lock_path.stat().st_mode), 0o600)

    def test_two_runs_refreshing_at_once_do_not_replay_a_spent_token(self):
        import threading
        self.login()
        self.door.grace = False  # no 30 s grace: only the lock keeps the second run from a reuse
        errors: list = []

        def run():
            try:
                for _ in range(5):
                    self.builder().refresh()
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        ts = [threading.Thread(target=run) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        self.assertEqual(errors, [])
        stored = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.assertTrue(self.door.grants[self.door.refresh[stored]["grant"]]["live"])

    def test_invalid_grant_for_an_old_token_keeps_a_newer_one(self):
        self.login()
        old = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.builder().refresh()                        # another run rotated and stored a newer token
        newer = json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"]
        self.door.grace = False
        b = self.builder()
        b._refresh_mem = old                            # this run still holds the old one
        with self.assertRaises(remote.RemoteError) as c:
            b.refresh()
        self.assertEqual(c.exception.code, 3)
        self.assertEqual(json.loads(self.cred_path.read_text())["envs"]["local"]["refresh_token"], newer)
        c2 = remote.Credentials(self.cred_path)
        self.assertFalse(c2.put("local", None, only_if=old))
        self.assertTrue(c2.put("local", None, only_if=newer))
        self.assertFalse(self.cred_path.exists())


class StoppedUpload(World):
    """A stopped upload names its draft and how to finish it (`--resume`, builder-wire v1.2 `need`) or remove it."""

    def test_a_mid_upload_failure_names_the_draft_and_how_to_finish_or_remove_it(self):
        self.login()
        self.door.mcp_faults = [None, None, "drop"]  # the rule-set question and the begin go through, the first continue call is lost
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 2)
        (d,) = self.door.drafts.values()
        self.assertEqual(d["state"], "open")
        self.assertIn(f"the draft {d['draft']} stays open", err)
        self.assertIn(f"fidune-agents push {GAME} --resume {d['draft']}", err)
        self.assertIn("discard it in Fidune on your device", err)
        self.assertIn("30 days", err)

    def test_a_busy_gateway_is_tried_once_more(self):
        self.login()
        self.door.mcp_faults = [None, None, 502]  # the rule-set question and the begin go through; a continue call is busy
        code, out, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 0, err)
        self.assertIn(1, self.sleeps, "the injected sleep, not time.sleep")
        self.door.mcp_faults = [503, 504]
        code, _, err = self.cli("drafts", "--env", "local")
        self.assertEqual(code, 4)


class ResumeWorld(World):
    """A logged-in world with a folder of 3-part and 2-part files, and a push stopped at a given continue call."""

    def setUp(self):
        super().setUp()
        self.login()
        self.door.log.clear()
        # 6 continue calls when everything is needed: [game.js, hosted.json, index.html], music.mp3 parts 0..2 (one
        # call each: a part is CALL_RAW), sound/b.mp3 parts 0 and 1.
        self.folder = Path(self.tmp.name) / "big"
        files = push_vectors._base(**{"music.mp3": Rep(b"ID3" + b"\x00" * 1021, 2048),
                                      "sound/b.mp3": Rep(b"ID3" + b"\x00" * 1021, 737)})
        for p, v in files.items():
            (self.folder / p).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / p).write_bytes(v.bytes() if isinstance(v, Rep) else v)
        self.local = remote.upload_plan(self.folder)["digest"]

    def stop_at(self, k: int, fault: str = "drop") -> str:
        """Push, with the k-th continue call (1-based) failing; answers the open draft's id. A v1.3 door costs one more
        call: the begin's `parts: true` refused as bad arguments (nothing done), then the begin without it. The first
        request asks the plane its rule set (list_space `rules`, before the local check)."""
        self.door.mcp_faults = [None] * (1 + k + (self.door.wire == "1.3")) + [fault]
        code, _, err = self.cli("push", str(self.folder), "--env", "local")
        self.assertEqual(code, 2, err)
        (d,) = self.door.drafts.values()
        self.assertEqual(d["state"], "open")
        self.assertIn(f"--resume {d['draft']}", err)
        self.door.log.clear()
        return d["draft"]

    def sent(self) -> list[tuple[str, int]]:
        return [(f["path"], f["part"]) for c in self.mcp_calls() if c["params"]["name"] == "upload_draft"
                for f in c["params"]["arguments"]["files"]]


class Resume(ResumeWorld):
    """`push <folder> --resume <draft>` (spec/push.md "A stopped upload"): get_review_status `need`, continue calls for
    those files only, then the same digest check before any submit. The fake door mirrors mcp.ts / hosted.ts v1.4
    (`parts: true`, PerPartResume) and v1.3."""

    def test_interrupted_at_part_k_sends_only_the_files_still_needed(self):
        """A v1.3 door (no `parts` argument: the CLI's `parts: true` is refused as bad arguments and asked again
        without it) names whole files, so every part of a needed file is sent again. The v1.4 door: PerPartResume."""
        self.door.wire = "1.3"
        for k in (1, 3, 5):
            with self.subTest(k=k):
                self.door.drafts.clear()
                self.door.blobs.clear()
                draft = self.stop_at(k)
                self.assertEqual(len(remote.batches(remote.upload_plan(self.folder)["parts"], ["music.mp3", "sound/b.mp3"]))
                                 + 1, 6)
                need = self.door.view(self.door.drafts[draft])["need"]
                self.assertTrue(need)
                code, out, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
                self.assertEqual(code, 0, out + err)
                names = [c["params"]["name"] for c in self.mcp_calls()]
                self.assertEqual(names[:3], ["list_space"] + ["get_review_status"] * 2,
                                 "the rule-set question; `parts: true` refused, then asked without")
                self.assertEqual(self.mcp_calls()[1]["params"]["arguments"], {"draft": draft, "parts": True})
                self.assertTrue(all("parts" not in c["params"]["arguments"] for c in self.mcp_calls()[2:]),
                                "this session stays on whole files")
                self.assertNotIn("submit_draft", names)
                self.assertTrue(all("note" not in c["params"]["arguments"] for c in self.mcp_calls()))
                plan = remote.upload_plan(self.folder)
                want = [(p, i) for p in need for i in range(len(plan["parts"][p]))]
                self.assertEqual(self.sent(), want, "every part of each needed file, nothing else")
                self.assertEqual(len(self.door.drafts), 1, "no new draft")
                self.assertEqual(self.door.drafts[draft]["state"], "ready")
                self.assertIn(f"Server digest {self.local}", out)
                self.assertIn(f"{len(need)} file(s)", out)

    def test_a_call_done_but_its_answer_lost_is_not_sent_twice(self):
        draft = self.stop_at(1, "lost")  # the small files were stored; the client never heard
        self.assertEqual(self.door.view(self.door.drafts[draft])["need"], ["music.mp3", "sound/b.mp3"])
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, err)
        self.assertNotIn("game.js", {p for p, _ in self.sent()})

    def test_resume_then_submit_checks_the_digest_first(self):
        draft = self.stop_at(3)
        code, out, _ = self.cli("push", str(self.folder), "--env", "local", "--resume", draft, "--submit")
        self.assertEqual(code, 0)
        self.assertLess(out.index("Server digest"), out.index("Submitted for your review"))
        self.assertEqual(self.door.drafts[draft]["state"], "submitted")

    def test_a_changed_folder_does_not_reach_submit(self):
        draft = self.stop_at(3)
        (self.folder / "game.js").write_bytes(b"document.title = 'changed';\n")  # declared with other bytes
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft, "--submit")
        self.assertEqual(code, 4, err)
        self.assertNotIn("submit_draft", [c["params"]["name"] for c in self.mcp_calls()])

    def test_a_discarded_draft_is_refused_before_any_upload(self):
        draft = self.stop_at(2)
        self.door.discard(draft)
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 4)
        self.assertIn("discarded", err)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "get_review_status"])
        self.assertNotIn(draft, [d["draft"] for d in self.builder().drafts()["drafts"]], "list_space hides it")

    def test_a_draft_discarded_during_the_resume_answers_draft_state(self):
        draft = self.stop_at(2)
        self.door.before_tool = lambda name, a: self.door.discard(draft) if name == "upload_draft" else None
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 4)
        self.assertIn("draft_state", err)
        self.assertEqual(self.door.drafts[draft]["state"], "discarded")
        self.assertEqual(len([c for c in self.mcp_calls() if c["params"]["name"] == "upload_draft"]), 1)

    def test_a_complete_draft_sends_nothing_and_is_checked(self):
        code, _, _ = self.cli("push", str(self.folder), "--env", "local")
        self.assertEqual(code, 0)
        (draft,) = self.door.drafts
        self.door.log.clear()
        code, out, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft, "--submit")
        self.assertEqual(code, 0, err)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "get_review_status", "submit_draft", "list_space"])
        self.assertIn(f"Server digest {self.local}", out)
        self.door.log.clear()
        code, _, _ = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)  # submitted: still fine
        self.assertEqual(code, 0)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "get_review_status", "list_space"])

    def test_a_complete_draft_of_other_files_is_refused(self):
        self.assertEqual(self.cli("push", str(GAME), "--env", "local")[0], 0)
        (draft,) = self.door.drafts
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft, "--submit")
        self.assertEqual(code, 4)
        self.assertIn("folder changed", err)
        self.assertNotIn("submit_draft", [c["params"]["name"] for c in self.mcp_calls()])

    def test_a_failed_draft_prints_the_servers_problems(self):
        self.door.extra_problem = {"rule": "SPC-08.secret", "path": "game.js"}
        draft = self.stop_at(2)
        code, out, _ = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 1)
        self.assertIn("[SPC-08.secret] game.js", out)
        self.door.log.clear()
        self.assertEqual(self.cli("push", str(self.folder), "--env", "local", "--resume", draft)[0], 1)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "get_review_status"])

    def test_a_draft_made_whole_elsewhere_is_checked_by_one_call(self):
        """Open with nothing needed (the same bytes arrived through another draft): one continue call that writes
        nothing runs the check."""
        draft = self.stop_at(1)
        self.assertEqual(self.cli("push", str(self.folder), "--env", "local")[0], 0)  # a second, whole draft
        self.assertEqual(self.door.view(self.door.drafts[draft]), {**self.door.view(self.door.drafts[draft]),
                                                                    "state": "open", "need": []})
        self.door.log.clear()
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sent(), [("game.js", 0)], "the smallest one-part file, which the server holds")
        self.assertEqual(self.door.drafts[draft]["state"], "ready")

    def test_another_logins_draft_is_not_yours(self):
        draft = self.stop_at(2)
        self.login()  # a new grant (the earlier one is revoked)
        self.door.log.clear()
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 4)
        self.assertIn("not_yours", err)

    def test_usage(self):
        for argv in (("--resume", "bad id!"), ("--resume", "abcdefgh1234", "--note", "hi")):
            code, _, _ = self.cli("push", str(self.folder), "--env", "local", *argv)
            self.assertEqual(code, 2, argv)
        self.assertEqual(self.door.log, [])

    def test_drafts_shows_what_is_still_needed(self):
        draft = self.stop_at(2)
        code, out, _ = self.cli("drafts", draft, "--env", "local")
        self.assertEqual(code, 0)
        self.assertIn(f"--resume {draft}", out)


class PerPartResume(ResumeWorld):
    """builder-wire v1.4 (W5 phase 22, D-63): the CLI asks with `parts: true`, so a resumed multi-part file sends only
    the parts the door does not hold (plus the last, which assembles it); push-v2 vectors pin the parsing."""

    def four_parts(self) -> Path:
        folder = Path(self.tmp.name) / "four"
        files = push_vectors._base(**{"music.mp3": Rep(b"ID3" + b"\x00" * 1021, 2900)})  # 4 parts, the last short
        for p, v in files.items():
            (folder / p).parent.mkdir(parents=True, exist_ok=True)
            (folder / p).write_bytes(v.bytes() if isinstance(v, Rep) else v)
        self.assertEqual(len(remote.upload_plan(folder)["parts"]["music.mp3"]), 4)
        return folder

    def upload_calls(self) -> list[dict]:
        return [c["params"]["arguments"] for c in self.mcp_calls() if c["params"]["name"] == "upload_draft"]

    def test_interrupted_after_part_1_of_4_resumes_with_parts_2_to_4_and_the_clean_digest(self):
        """The phase's success criterion: calls are [small files], music#0..#3; the call carrying part 2 (index 1)
        is dropped, so part 1 of 4 is held; the resume sends parts 2-4 only (indexes 1..3)."""
        self.folder = self.four_parts()
        draft = self.stop_at(3)
        self.assertEqual(self.door.view(self.door.drafts[draft], True)["need"],
                         ["music.mp3#1", "music.mp3#2", "music.mp3#3"])
        code, out, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.sent(), [("music.mp3", 1), ("music.mp3", 2), ("music.mp3", 3)])
        self.assertTrue(all(a.get("parts") is True for a in self.upload_calls()))
        self.assertIn("the server still needs 1 file(s), 3 part(s)", out)
        resumed = self.door.drafts[draft]["digest"]
        # A clean push of the same folder on a fresh store gives the same digest (SBA-08).
        self.door.drafts.clear()
        self.door.blobs.clear()
        self.assertEqual(self.cli("push", str(self.folder), "--env", "local")[0], 0)
        (clean,) = self.door.drafts.values()
        self.assertEqual(resumed, clean["digest"])
        self.assertEqual(resumed, remote.upload_plan(self.folder)["digest"])

    def test_interrupted_at_part_k_sends_only_the_parts_still_needed(self):
        """Every stop point of the 3-part + 2-part folder: exactly the door's per-part `need`, never more than v1.3
        would send, and fewer whenever a multi-part file was partly held."""
        for k in range(1, 6):
            with self.subTest(k=k):
                self.door.drafts.clear()
                self.door.blobs.clear()
                draft = self.stop_at(k)
                plan = remote.upload_plan(self.folder)
                need = self.door.view(self.door.drafts[draft], True)["need"]
                whole = self.door.view(self.door.drafts[draft])["need"]
                code, out, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
                self.assertEqual(code, 0, out + err)
                want = [(e["path"], e["part"]) for b in remote.batches(plan["parts"], need) for e in b]
                self.assertEqual(self.sent(), want)
                v13 = sum(len(plan["parts"][p]) for p in whole)
                self.assertLessEqual(len(want), v13)
                if any("#" in e for e in need):
                    self.assertLess(len(want), v13)
                self.assertEqual(self.door.drafts[draft]["state"], "ready")
                self.assertIn(f"Server digest {self.local}", out)

    def test_a_part_stored_but_its_answer_lost_is_not_sent_again(self):
        draft = self.stop_at(2, "lost")  # music#0 stored, the client never heard
        self.assertEqual(self.door.view(self.door.drafts[draft], True)["need"],
                         ["music.mp3#1", "music.mp3#2", "sound/b.mp3"])
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sent(), [("music.mp3", 1), ("music.mp3", 2), ("sound/b.mp3", 0), ("sound/b.mp3", 1)])

    def test_parts_older_than_23_hours_are_sent_again(self):
        draft = self.stop_at(4)  # music#0 and #1 stored
        self.door.later(25)
        self.door.sweep()  # hosted-sweep.ts: the part bytes are gone; the marks are too old to count
        self.assertEqual(self.door.drafts[draft]["files"]["music.mp3"]["parts"], {})
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sent(), [("music.mp3", 0), ("music.mp3", 1), ("music.mp3", 2),
                                       ("sound/b.mp3", 0), ("sound/b.mp3", 1)])
        self.assertEqual(self.door.drafts[draft]["state"], "ready")

    def test_a_part_gone_before_the_last_one_is_incomplete_then_resumes(self):
        """A part swept between `need` and the last part (marks <= 23 h, bytes > 24 h: a call straddling the hour):
        the door answers `incomplete` and drops that mark; the next resume sends that part and the last again."""
        self.folder = self.four_parts()
        draft = self.stop_at(3)  # music#0 stored; the resume sends #1..#3
        f = self.door.drafts[draft]["files"]["music.mp3"]

        def lose_part_0(name: str, a: dict) -> None:
            if name == "upload_draft" and any(e["part"] == 3 for e in a.get("files", [])):
                f["parts"].pop(0, None)
        self.door.before_tool = lose_part_0
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 4, err)
        self.assertIn("incomplete", err)
        self.assertIn(f"--resume {draft}", err)
        self.assertEqual(self.door.view(self.door.drafts[draft], True)["need"], ["music.mp3#0", "music.mp3#3"])
        self.door.before_tool = None
        self.door.log.clear()
        code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sent(), [("music.mp3", 0), ("music.mp3", 3)])
        self.assertEqual(self.door.drafts[draft]["digest"], remote.upload_plan(self.folder)["digest"])

    def test_a_part_that_does_not_exist_is_refused_before_any_upload(self):
        draft = self.stop_at(2)
        for bad in (["music.mp3#3"], ["music.mp3#01"], ["game.js#1"], ["nope.js#0"]):
            with self.subTest(bad=bad):
                self.door.log.clear()
                with mock.patch.object(self.door, "need", lambda d, parts=False: bad):
                    code, _, err = self.cli("push", str(self.folder), "--env", "local", "--resume", draft)
                self.assertEqual(code, 4, err)
                self.assertTrue("does not exist" in err or "not declared" in err, err)
                self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space", "get_review_status"])

    def test_a_new_push_asks_parts_on_every_upload_call(self):
        code, _, err = self.cli("push", str(self.folder), "--env", "local")
        self.assertEqual(code, 0, err)
        calls = self.upload_calls()
        self.assertEqual(len(calls), 7, "one begin, six continue calls: no retry on a v1.4 door")
        self.assertTrue(all(a.get("parts") is True for a in calls))

    def test_a_bad_arguments_refusal_after_parts_worked_is_not_retried(self):
        """Only a door that never took `parts` falls back; a later -32602 is a refusal like any other."""
        draft = self.stop_at(2)
        b = self.builder()
        b.per_part = True
        self.door.wire = "1.3"
        with self.assertRaises(remote.RemoteError) as c:
            b.push(self.folder, resume=draft)
        self.assertEqual(c.exception.rpc, remote.RPC_BAD_ARGUMENTS)
        self.assertEqual(len(self.mcp_calls()), 1)


class SameBytes(World):
    """The real door holds a file once by sha, also within one draft (hosted.ts): two paths of the same bytes are
    both needed at begin, the first one's last part makes the draft whole and checked, and the calls the CLI packed
    for the second one write nothing and answer the draft."""

    def test_two_paths_of_the_same_bytes(self):
        self.login()
        folder = Path(self.tmp.name) / "twins"
        big = (b"ID3" + b"\x00" * 1021) * 737  # two parts
        files = push_vectors._base(**{"a.mp3": big, "b.mp3": big})
        for p, v in files.items():
            (folder / p).parent.mkdir(parents=True, exist_ok=True)
            (folder / p).write_bytes(v)
        self.door.log.clear()
        code, out, err = self.cli("push", str(folder), "--env", "local")
        self.assertEqual(code, 0, out + err)
        calls = [c for c in self.mcp_calls() if c["params"]["name"] == "upload_draft"]
        self.assertIn("b.mp3", [f["path"] for f in calls[-1]["params"]["arguments"]["files"]],
                      "the CLI still sends every call it packed")
        (d,) = self.door.drafts.values()
        self.assertEqual(d["state"], "ready")
        self.assertEqual(d["files"]["b.mp3"]["parts"], {}, "nothing written for the twin")
        self.assertEqual(sorted(self.door.blobs).count(hashlib.sha256(big).hexdigest()), 1)

    def test_the_last_part_before_the_others_is_incomplete(self):
        door = fake_builder.Builder()
        big = (b"ID3" + b"\x00" * 1021) * 737
        sha = hashlib.sha256(big).hexdigest()
        r = door.upload("g", {"files": [{"path": "a.mp3", "sha": sha, "bytes": len(big)}]})
        chunks = remote.split(big)
        enc = lambda i: {"path": "a.mp3", "b64": base64.b64encode(chunks[i]).decode(), "part": i, "parts": 2}
        self.assertEqual(door.upload("g", {"draft": r["draft"], "files": [enc(1)]}), {"err": "incomplete"})
        self.assertEqual(door.upload("g", {"draft": r["draft"], "files": [enc(0)]})["need"], ["a.mp3"],
                         "an earlier part only stores itself (hosted.ts put)")
        self.assertEqual(door.upload("g", {"draft": r["draft"], "files": [enc(1)]})["need"], [],
                         "the last part sent again assembles the file")


class DevicePoll(World):
    """#6: transient failures while waiting, 429 as slow_down, the interval clamped."""

    def test_three_transient_failures_in_a_row_are_tolerated(self):
        self.door.device_script = ["authorization_pending", "authorization_pending", "approved"]
        self.door.token_faults = ["drop", 503, "short", None, "drop", 502, 500]
        self.assertEqual(self.login()["space"], "u-3f2a9c1b7d")

    def test_a_fourth_is_not(self):
        self.door.device_script = ["approved"]
        self.door.token_faults = ["drop", 503, "drop", "drop"]
        with self.assertRaises(remote.RemoteError) as c:
            self.login()
        self.assertEqual(c.exception.code, 2)
        self.door.token_faults = [503, 503, 503, 503]
        with self.assertRaises(remote.RemoteError) as c:
            self.login()
        self.assertEqual(c.exception.code, 4)

    def test_429_slows_down_and_the_interval_is_at_most_60(self):
        self.door.device_script = ["authorization_pending", "approved"]
        self.door.token_faults = [429, None, 429]
        self.login()
        self.assertEqual(self.sleeps, [5, 10, 10, 15])
        self.sleeps.clear()
        self.door.device_interval = 3600
        self.door.device_script = ["slow_down", "slow_down", "approved"]
        self.login()
        self.assertEqual(self.sleeps, [60, 60, 60])


class Deadline(unittest.TestCase):
    """#7: a server that drips its answer is cut at the whole-request deadline, not only per read."""

    def test_a_dripping_answer_is_cut(self):
        import socket
        import threading
        import time as _time
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        stop = threading.Event()

        def drip():
            conn, _ = srv.accept()
            with conn:
                conn.recv(65536)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100000\r\n\r\n")
                while not stop.is_set():
                    try:
                        conn.sendall(b" ")
                    except OSError:
                        return
                    _time.sleep(0.02)

        t = threading.Thread(target=drip, daemon=True)
        t.start()
        try:
            h = remote.Http(local=True, timeout=5, deadline=0.5)
            started = _time.monotonic()
            with self.assertRaises(remote.RemoteError) as c:
                h.request("GET", f"http://127.0.0.1:{srv.getsockname()[1]}/x")
            self.assertLess(_time.monotonic() - started, 3)
            self.assertEqual(c.exception.code, 2)
            self.assertTrue(c.exception.transient)
        finally:
            stop.set()
            srv.close()


class SmallFixes(unittest.TestCase):
    def test_a_relative_xdg_config_home_is_ignored(self):
        home = Path.home() / ".config" / "fidune"
        self.assertEqual(remote.config_dir({"XDG_CONFIG_HOME": "rel/conf"}), home)
        self.assertEqual(remote.config_dir({"XDG_CONFIG_HOME": ""}), home)
        self.assertEqual(remote.config_dir({}), home)
        self.assertEqual(remote.config_dir({"XDG_CONFIG_HOME": "/tmp/x"}), Path("/tmp/x/fidune"))

    def test_the_last_entry_is_unlinked_without_a_rewrite_and_the_folder_synced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fidune" / "credentials.json"
            entry = {"base": "b", "refresh_token": "fbr_" + "A" * 43, "space": "", "space_name": ""}
            c = FlakyCredentials(path)
            with mock.patch.object(remote, "_fsync_dir", wraps=remote._fsync_dir) as sync:
                c.put("dev", entry)
                self.assertEqual(sync.call_args_list, [mock.call(path.parent)])
                c.put("alpha", entry)
                c.fail = 5  # a full disk: rewriting fails, unlinking does not
                with self.assertRaises(remote.RemoteError):
                    c.put("alpha", None)
                c.fail = 0
                c.put("alpha", None)
                c.fail = 5
                self.assertTrue(c.put("dev", None))
                self.assertFalse(path.exists())
            self.assertEqual(sync.call_count, 4)

    def test_a_json_rpc_answer_for_another_request_is_refused(self):
        w = World("setUp")
        w.setUp()
        try:
            w.login()
            w.door.rpc_id_shift = 1
            code, _, err = w.cli("drafts", "--env", "local")
            self.assertEqual(code, 4)
            self.assertIn("another request", err)
        finally:
            w.tearDown()

    def test_shown_strips_separators_and_the_bom(self):
        self.assertEqual(remote.shown("a\u2028b\u2029c\ufeffd"), "a?b?c?d")

    def test_the_worst_case_call_body_is_at_most_1_mib(self):
        """#11: 200 entries, MAX_PATH paths, the largest padding on every entry, a 64-character draft id and a
        13-digit request id, CALL_RAW raw bytes in all: the encoded body is still <= 1 MiB, and the cap is tight."""
        n = remote.MAX_CALL_FILES
        cap = remote.call_raw_cap()
        self.assertGreaterEqual(cap, remote.PART, "one whole part always fits a call alone")
        for raw in (remote.CALL_RAW, cap):
            sizes = [(raw // n) - ((raw // n) % 3) + 1] * n  # every size = 1 mod 3: 2 padding characters each
            sizes[-1] += raw - sum(sizes)
            files = [{"path": f"{i:03d}" + "p" * (hosted.MAX_PATH - 3), "b64": base64.b64encode(b"x" * k).decode(),
                      "part": 7, "parts": 8} for i, k in enumerate(sizes)]
            body = remote.rpc_body(10 ** 12, "upload_draft", {"draft": "d" * 64, "files": files})
            self.assertLessEqual(len(body), remote.MAX_BODY, raw)
        self.assertGreater(len(body) + 4 * 3, remote.MAX_BODY - 4 * n, "the cap leaves no large slack")

    def test_batches_of_many_files_stay_under_the_body(self):
        parts = {f"{i:03d}" + "q" * (hosted.MAX_PATH - 3): remote.split(b"z" * 3_769) for i in range(200)}
        parts["big"] = remote.split(b"y" * (remote.PART * 2 + 5))
        for i, batch in enumerate(remote.batches(parts, list(parts))):
            body = remote.rpc_body(10 ** 12, "upload_draft", {"draft": "d" * 64, "files": batch})
            self.assertLessEqual(len(body), remote.MAX_BODY, i)
            self.assertLessEqual(sum(len(base64.b64decode(f["b64"])) for f in batch), remote.CALL_RAW)

    def test_the_dev_plane_is_the_committed_dev_stack(self):
        """cloud docs/release/dev-env.md: "Public control-plane API"."""
        self.assertEqual(remote.ENVS["dev"], "https://wbro4j0hhk.execute-api.us-east-1.amazonaws.com/dev")

    def test_the_tests_run_from_the_repo_root(self):
        """#14: `python -m unittest tests.test_cli_push` from the root (and `discover -s tests`) both import the door."""
        import subprocess
        r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_cli_push.Plan"], cwd=ROOT,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])


class DeviceNotIPhone(unittest.TestCase):
    """STU-13, lead D-112: what the CLI prints, its help and the local preview say "device", never "iPhone"."""

    FILES = ("fidune_agents/cli.py", "fidune_agents/remote.py", "fidune_agents/preview.py",
             "fidune_agents/preview_host.html", "fidune_agents/models/mock.py")

    def test_sources_name_no_iphone(self):
        for rel in self.FILES:
            self.assertNotIn("iphone", (ROOT / rel).read_text(encoding="utf-8").lower(), rel)

    def test_every_help_text(self):
        top = text_of(["--help"])
        cmds = re.search(r"\{([a-z,-]+)\}", top).group(1).split(",")
        self.assertIn("login", cmds)
        for cmd in cmds:
            text = text_of([cmd, "--help"])
            self.assertIn("usage:", text, cmd)
            self.assertNotIn("iphone", text.lower(), cmd)
        self.assertNotIn("iphone", top.lower())
        self.assertIn("a code you approve on your device", " ".join(top.split()))


def text_of(argv) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            cli.main(argv)
        except SystemExit:
            pass
    return out.getvalue()


if __name__ == "__main__":
    unittest.main()
