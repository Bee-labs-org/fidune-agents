"""`preview` (spec/space-sdk.md "Local preview", SBA-02): two localhost origins, the player CSP, only manifest files,
the refusal log. No browser: the served headers and bodies are checked over HTTP; the mock host and the client are
checked under Node when it is installed (tests/node/sdk_test.js)."""

import io
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import preview
from fidune_agents.cli import main
from fidune_agents.hosted_vectors import BASE, js

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "examples" / "hosted" / "reaction-game"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "media-src 'self' blob:; font-src 'self'; connect-src 'none'; frame-ancestors <host>; form-action 'none'; "
       "base-uri 'none'")


def get(url: str):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, dict(e.headers), e.read()


def post(url: str, body: dict, origin: str | None = "", **headers) -> int:
    """POST as the host page would (Origin = the URL's own origin) unless `origin` says otherwise (None: no Origin)."""
    h = {"Content-Type": "application/json", **headers}
    if origin is not None:
        h["Origin"] = origin or url.split("/__", 1)[0]
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        with e:
            return e.code


class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = []
        cls.p = preview.Preview(GAME, port=0, experience=ROOT / "examples" / "space" / "reaction-game",
                                space=ROOT / "examples" / "space" / "beelabs-space", out=cls.lines.append)
        cls.p.start()

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()

    def test_two_localhost_origins(self):
        self.assertTrue(self.p.host_origin.startswith("http://127.0.0.1:"))
        self.assertTrue(self.p.frame_origin.startswith("http://127.0.0.1:"))
        self.assertNotEqual(self.p.host_origin, self.p.frame_origin)
        self.assertEqual(self.p.host_server.server_address[0], "127.0.0.1")
        self.assertEqual(self.p.frame_server.server_address[0], "127.0.0.1")

    def test_bundle_files_carry_the_player_csp(self):
        status, headers, body = get(self.p.frame_origin + "/index.html")
        self.assertEqual(status, 200)
        self.assertEqual(body, (GAME / "index.html").read_bytes())
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")
        want = CSP.replace("<host>", self.p.host_origin) + f"; report-uri {self.p.host_origin}/__csp"
        self.assertEqual(headers["Content-Security-Policy"], want)
        # the pinned string in the spec and in preview.py
        self.assertEqual(preview.PLAYER_CSP, CSP)
        self.assertIn(CSP, (ROOT / "spec" / "space-sdk.md").read_text())

    def test_only_manifest_files(self):
        for path in ("/", "/hosted.json", "/../README.md", "/missing.js", "/%2e%2e/README.md"):
            status, headers, _ = get(self.p.frame_origin + path)
            self.assertEqual(status, 404, path)
            self.assertIn("Content-Security-Policy", headers)
        status, headers, _ = get(self.p.frame_origin + "/game.js?v=1")
        self.assertEqual((status, headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))

    def test_host_page(self):
        status, headers, body = get(self.p.host_origin + "/")
        self.assertEqual(status, 200)
        page = body.decode()
        cfg = json.loads(page.split('<script id="cfg" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(cfg["profile"], "ranked")
        self.assertEqual(cfg["frameOrigin"], self.p.frame_origin)
        self.assertEqual(cfg["entry"], "index.html")
        self.assertEqual(cfg["services"], ["attempts", "rankings", "share"])
        self.assertIn("beelabs.quick-quiz", cfg["index"])
        self.assertIn(f"frame-src {self.p.frame_origin}", headers["Content-Security-Policy"])
        for path in ("/__host.js", "/__mock.js"):
            self.assertEqual(get(self.p.host_origin + path)[0], 200)
        self.assertEqual(get(self.p.host_origin + "/preview.py")[0], 404)

    def test_refusals_and_csp_reports_are_printed_with_their_rule(self):
        self.assertEqual(post(self.p.host_origin + "/__log", {"op": "start", "err": "budget", "rule": "SPC-11.profile"}), 204)
        self.assertEqual(post(self.p.host_origin + "/__csp", {"csp-report": {
            "document-uri": self.p.frame_origin + "/index.html", "effective-directive": "connect-src",
            "blocked-uri": "https://x.example/level.json"}}, origin=self.p.frame_origin), 204)
        self.assertIn("REFUSED  start  budget  SPC-11.profile", self.lines)
        self.assertIn("BLOCKED  SPC-27.network  connect-src  https://x.example/level.json", self.lines)

    def test_other_hosts_and_origins_are_refused(self):
        # DNS rebinding: a page on another name that resolves to 127.0.0.1 sends its own Host header.
        req = urllib.request.Request(self.p.frame_origin + "/index.html", headers={"Host": "evil.example"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            with e:
                code = e.code
        self.assertEqual(code, 421)
        port = self.p.host_origin.rsplit(":", 1)[1]
        self.assertEqual(get(f"http://localhost:{port}/")[0], 200)
        # Only the host page may write the refusal log; only the frame's origin sends CSP reports (review L5: the
        # exact Origin; the sandboxed frame keeps its own origin).
        self.assertEqual(post(self.p.host_origin + "/__log", {"op": "x"}, origin=self.p.frame_origin), 403)
        self.assertEqual(post(self.p.host_origin + "/__log", {"op": "x"}, origin="http://evil.example"), 403)
        self.assertEqual(post(self.p.host_origin + "/__log", {"op": "x"}, origin=None), 403)
        self.assertEqual(post(self.p.host_origin + "/__csp", {"csp-report": "x"}, origin=self.p.frame_origin), 204)
        for origin in (None, "null", self.p.host_origin, "http://evil.example", self.p.frame_origin + "/"):
            self.assertEqual(post(self.p.host_origin + "/__csp", {}, origin=origin), 403, origin)

    def test_bad_lengths_are_refused(self):
        import http.client
        port = int(self.p.host_origin.rsplit(":", 1)[1])
        for headers, code in [({"Content-Length": "abc"}, 413), ({"Content-Length": "-1"}, 413),
                              ({"Content-Length": str(preview.MAX_POST + 1)}, 413),
                              ({"Transfer-Encoding": "chunked"}, 411)]:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                c.putrequest("POST", "/__csp", skip_accept_encoding=True)
                c.putheader("Origin", self.p.frame_origin)
                for k, v in headers.items():
                    c.putheader(k, v)
                c.endheaders()
                self.assertEqual(c.getresponse().status, code, headers)
            finally:
                c.close()

    def test_log_output_is_printable_ascii(self):
        self.assertEqual(post(self.p.host_origin + "/__log", {"op": "\x1b]0;pwn\x07", "err": "b\u00e9"}), 204)
        self.assertIn("REFUSED  ?]0;pwn?  b?  ", self.lines)

    def test_csp_rule(self):
        for directive, blocked, rule in [("connect-src", "https://x", "SPC-27.network"),
                                         ("script-src-elem", "https://x/a.js", "SPC-08.remote"),
                                         ("script-src-elem", "inline", "SPC-09.inline"),
                                         ("script-src", "eval", "SPC-27.eval"),
                                         ("img-src", "https://x/p.gif", "SPC-08.remote")]:
            self.assertEqual(preview.csp_rule({"csp-report": {"effective-directive": directive, "blocked-uri": blocked}}),
                             rule, directive)


class Refused(unittest.TestCase):
    def _bundle(self, d: str, **over) -> None:
        for name, data in {**BASE, **over}.items():
            p = Path(d) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

    def test_failing_bundle_is_not_served_unless_anyway(self):
        with tempfile.TemporaryDirectory() as d:
            self._bundle(d, **{"game.js": js(b'fetch("https://x.example/level.json");')})
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["preview", d, "--port", "0"]), 1)
            self.assertIn("[SPC-27.network] game.js", out.getvalue())
            p = preview.Preview(d, port=0, anyway=True, out=lambda s: None)
            try:
                p.start()
                self.assertEqual(get(p.frame_origin + "/game.js")[0], 200)
                self.assertTrue(any("SPC-27.network" in x for x in p.problems))
            finally:
                p.stop()

    def test_unusable_manifest_is_never_served(self):
        with tempfile.TemporaryDirectory() as d:
            self._bundle(d, **{"hosted.json": b"{}"})
            with self.assertRaises(preview.PreviewRefused):
                preview.Preview(d, port=0, anyway=True)


class SdkCopyAndAi(unittest.TestCase):
    def test_a_changed_client_is_noted_and_the_released_ones_are_not(self):
        _, _, notes = preview.check(GAME)
        self.assertFalse(any("not the SDK v1 file" in n for n in notes), notes)
        # the first v1 client (before Fidune.ai, 2026-12-28) stays a released v1 copy: bundles made with it pass
        self.assertEqual(preview.SDK_V1_SHA256S,
                         (preview.SDK_V1_SHA256, "6a8bd8d1ce396c4d2aaafdaa3af2109d712c191c0b2e1c63e5d84235689909e2"))
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(GAME, d, dirs_exist_ok=True)
            p = Path(d) / "fidune-space.js"
            p.write_bytes(p.read_bytes() + b"\n")
            _, _, notes = preview.check(d)
            self.assertTrue(any("not the SDK v1 file" in n for n in notes), notes)

    def test_the_preview_has_no_ai_behind_it(self):
        # SPC-36: the mock host gets the entry's ai declaration and answers a well-formed ai_text not_available
        entry = json.loads((ROOT / "examples" / "space" / "reaction-game" / "experience.json").read_text())
        entry["services"].append("ai")
        entry["ai"] = {"classes": ["text.fast"], "payer": "creator"}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "experience.json").write_text(json.dumps(entry))
            p = preview.Preview(GAME, port=0, experience=Path(d), out=lambda s: None)
            try:
                p.start()
                self.assertEqual(p.cfg["ai"], entry["ai"])
                self.assertIs(p.cfg["ai_offline"], True)
                self.assertIn("ai", p.cfg["services"])
            finally:
                p.stop()


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class MockHostAndClientUnderNode(unittest.TestCase):
    def test_vectors_and_client(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "node" / "sdk_test.js")], capture_output=True, text=True,
                             timeout=60, check=True)
        result = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(result["failures"], [])
        self.assertTrue(result["ok"])


if __name__ == "__main__":
    unittest.main()
