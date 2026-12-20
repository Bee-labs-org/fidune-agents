"""`fidune-agents login | push | drafts | logout` against a local fake builder door (tests/fake_builder.py, built from the
examples of the cloud's builder-wire.md v1.1 and space-wire.md §10). Nothing leaves 127.0.0.1. Plan 20261219-2126
phase 18 (W4-05); BRD-STU SBA-04, SBA-08; spec/push.md."""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fidune_agents import cli, hosted, remote
from fidune_agents.hosted_vectors import decode_files

import fake_builder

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
        """The real command line (argparse, exit codes, printing) with this world's environment."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, self.environ), mock.patch.object(remote.time, "sleep", lambda s: None), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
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
        self.door.device_script = ["authorization_pending"]  # then expired_token
        code, out, err = self.cli("login", "--env", "local")
        self.assertEqual(code, 3)
        self.assertIn("expired", err)
        self.assertFalse(self.cred_path.exists())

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
            remote.base_for("alpha")
        self.assertEqual(c.exception.code, 2)
        for bad in ("http://example.com:80/dev", "https://127.0.0.1:443/dev", "http://127.0.0.1.evil.example:8/dev",
                    "http://localhost:8787/dev", "http://127.0.0.1:0/dev", "http://127.0.0.1:99999", ""):
            with self.assertRaises(remote.RemoteError, msg=bad):
                remote.base_for("local", {remote.LOCAL_BASE_VAR: bad})
        self.assertEqual(remote.base_for("local", {remote.LOCAL_BASE_VAR: "http://127.0.0.1:8787/dev"}),
                         "http://127.0.0.1:8787/dev")
        self.assertTrue(remote.ENVS["dev"].startswith("https://"))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["login", "--url", "https://evil.example"])  # no free URL (phishing guard)
        code, _, err = self.cli("login", "--env", "alpha")
        self.assertEqual(code, 2)
        self.assertIn("not published", err)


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
        self.assertEqual(names, ["upload_draft", "upload_draft"], "begin, then one call with every part")
        begin = calls[0]["params"]["arguments"]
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
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["upload_draft"], "begin only (dedupe)")
        self.assertIn("0 part(s) sent", out)

    def test_submit_puts_it_in_the_owners_list_and_still_does_not_publish(self):
        code, out, _ = self.cli("push", str(GAME), "--env", "local", "--submit")
        self.assertEqual(code, 0)
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()][-1], "submit_draft")
        self.assertIn("Submitted for your review: submitted (not published)", out)

    def test_a_failing_bundle_is_refused_locally_and_nothing_is_sent(self):
        bad = self.copy(GAME)
        (bad / "game.js").write_text((bad / "game.js").read_text() + '\nfetch("https://example.com/x");\n')
        code, out, err = self.cli("push", str(bad), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("[SPC-27.network]", out)
        self.assertIn("[SPC-08.remote]", out)
        self.assertIn("nothing was uploaded", err)
        self.assertEqual(self.door.log, [], "no request at all")

    def test_a_broken_house_placement_is_refused_locally(self):
        bad = self.copy(HOUSE)
        (bad / "place.js").write_text('export default {"items": [{"slot": 99, "experience": "x", "label": "X"}]};\n')
        code, out, _ = self.cli("push", str(bad), "--env", "local")
        self.assertEqual(code, 1)
        self.assertIn("[SPC-24.place]", out)
        self.assertEqual(self.door.log, [])

    def test_only_hosted_bundles_are_pushed(self):
        for folder in (STARTERS / "lite-agent", STARTERS / "experience-quiz", STARTERS / "reaction-game"):
            code, _, err = self.cli("push", str(folder), "--env", "local")
            self.assertEqual(code, 2, folder)
            self.assertIn("hosted.json", err)
        code, _, _ = self.cli("push", str(Path(self.tmp.name) / "missing"), "--env", "local")
        self.assertEqual(code, 2)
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

    def test_a_revoked_grant_fails_at_once(self):
        """SBA-04: the owner revokes on the iPhone; the next push exits 3 before any upload and forgets the login."""
        for g in self.door.grants:
            self.door.revoke_grant(g)
        code, _, err = self.cli("push", str(GAME), "--env", "local")
        self.assertEqual(code, 3)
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
        self.assertEqual(c.exception.code, 3)

    def test_a_reused_refresh_token_ends_the_grant(self):
        doc = json.loads(self.cred_path.read_text())
        old = doc["envs"]["local"]["refresh_token"]
        self.builder().refresh()
        self.cred_path.write_text(json.dumps(doc))  # a stale copy of the file comes back
        os.chmod(self.cred_path, 0o600)
        with self.assertRaises(remote.RemoteError) as c:
            self.builder().refresh()
        self.assertEqual(c.exception.code, 3)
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
        self.assertEqual([c["params"]["name"] for c in self.mcp_calls()], ["list_space"])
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
        self.login()
        self.srv.shutdown()
        self.srv.server_close()
        code, out, _ = self.cli("logout", "--env", "local")
        self.assertEqual(code, 2)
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
        """A full part, base64, inside the JSON-RPC envelope with 200 entries' overhead stays under 1 MiB."""
        b64 = len(base64.b64encode(b"x" * remote.PART))
        self.assertEqual(b64, 1_004_888)
        self.assertLess(b64 + 200 * 120 + 512, 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
