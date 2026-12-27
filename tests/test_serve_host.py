"""`serve` on a creator's machine (AG-9, architecture review 2026-12-25): the Host check and the cross-site POST refusal.
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import http.client
import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from fidune_agents import package
from fidune_agents.serve import make_handler
from fidune_agents.state import Store

ROOT = Path(__file__).resolve().parent.parent


class ServeHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        cls.pkg = package.load(ROOT / "agents" / "companion")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler({cls.pkg.id: cls.pkg}, Store(cls.home), "mock"))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.home, ignore_errors=True)

    def request(self, method: str, path: str, headers: dict, body: dict | None = None) -> int:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            data = json.dumps(body).encode() if body is not None else None
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for k, v in headers.items():
                c.putheader(k, v)
            if data is not None:
                c.putheader("Content-Length", str(len(data)))
            c.endheaders(data)
            r = c.getresponse()
            r.read()
            return r.status
        finally:
            c.close()

    def post_open(self, **headers) -> int:
        h = {"Host": f"127.0.0.1:{self.port}", "X-Fidune-User": "u1", **headers}
        return self.request("POST", "/open", h, {"agent": self.pkg.id})

    def test_own_host_names_are_served(self):
        self.assertEqual(self.request("GET", "/health", {"Host": f"127.0.0.1:{self.port}"}), 200)
        self.assertEqual(self.request("GET", "/agents", {"Host": f"localhost:{self.port}"}), 200)
        self.assertEqual(self.post_open(), 200)

    def test_another_host_is_refused(self):
        # DNS rebinding: a page at attacker.example resolves its name to 127.0.0.1; the browser sends its own Host.
        for host in (f"attacker.example:{self.port}", "127.0.0.1", f"127.0.0.1:{self.port + 1}", ""):
            self.assertEqual(self.request("GET", "/agents", {"Host": host}), 421, host)
            self.assertEqual(self.post_open(Host=host), 421, host)
        self.assertEqual(self.request("GET", "/agents", {}), 421)

    def test_a_browser_cross_site_post_is_refused(self):
        self.assertEqual(self.post_open(Origin="https://attacker.example"), 403)
        self.assertEqual(self.post_open(Origin="null"), 403)
        self.assertEqual(self.post_open(**{"Sec-Fetch-Site": "cross-site"}), 403)
        self.assertEqual(self.post_open(**{"Sec-Fetch-Site": "same-site"}), 403)

    def test_same_origin_and_non_browser_posts_pass(self):
        self.assertEqual(self.post_open(Origin=f"http://127.0.0.1:{self.port}"), 200)
        self.assertEqual(self.post_open(Origin=f"http://localhost:{self.port}", **{"Sec-Fetch-Site": "same-origin"}), 200)
        self.assertEqual(self.post_open(**{"Sec-Fetch-Site": "none"}), 200)

    def test_the_user_header_is_still_needed(self):
        h = {"Host": f"127.0.0.1:{self.port}"}
        self.assertEqual(self.request("POST", "/open", h, {"agent": self.pkg.id}), 401)


if __name__ == "__main__":
    unittest.main()
