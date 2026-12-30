"""A minimal JSON-over-HTTP server around the runner, for trying a deployment.

    python -m fidune_agents serve agents/companion agents/fitness-coach --port 8787 [--model anthropic]

It has NO authentication. It listens on 127.0.0.1 only and reads the user id from the
X-Fidune-User header, which your own gateway or proxy must set after signing the user in.
Never expose it directly to the internet. Review AG-9: it answers only a Host header that names it
(127.0.0.1:<port> or localhost:<port>, `preview.Preview.host_ok`), so a web page cannot reach it by DNS
rebinding (a proxy in front must send that Host), and it refuses a browser's cross-site POST (an Origin other
than its own, or Sec-Fetch-Site cross-site or same-site).

Endpoints (POST bodies and responses are JSON):
  GET  /health
  GET  /agents                                   -> [{id, name, version, profile}]
  POST /open            {agent}                  -> {notices, ui}
  POST /form/submit     {agent, form, answers}   -> {notices, ui}   (contract 2026-12-14 §G3; code only, no model)
  POST /turn            {agent, text}            -> {notices, reply, cards, approvals}
  POST /memory/confirm  {agent, id, keep}
  POST /case/approve    {agent, case_id, hash}   (hash = the payload_hash the user was shown)
  POST /case/decline    {agent, case_id}
  POST /creator-mode    {agent, mode}            (none | ask_creator)
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import models, package
from .preview import Preview
from .runtime import Session
from .state import Store, payload_hash

MAX_BODY = 64_000
_USER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def make_handler(packages: dict, store: Store, model_name: str):
    lock = threading.Lock()  # one turn at a time: instances are plain files

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):  # keep request bodies out of logs
            pass

        def _own(self) -> tuple[str, str]:
            port = self.server.server_address[1]
            return f"http://127.0.0.1:{port}", f"http://localhost:{port}"

        def _wrong_host(self) -> bool:
            """AG-9: the Host header must name this server (DNS rebinding), as the preview's servers check."""
            if Preview.host_ok(self.headers.get("Host"), self._own()[0]):
                return False
            self._send(421, {"error": "wrong host"})
            return True

        def _cross_site(self) -> bool:
            """AG-9: a browser's POST from another site (Origin, Sec-Fetch-Site). A client that is not a browser
            sends neither and is not refused here."""
            origin = self.headers.get("Origin")
            site = (self.headers.get("Sec-Fetch-Site") or "").lower()
            if (origin is not None and origin not in self._own()) or site in ("cross-site", "same-site"):
                self._send(403, {"error": "cross-site request"})
                return True
            return False

        def do_GET(self):
            if self._wrong_host():
                return
            if self.path == "/health":
                return self._send(200, {"ok": True})
            if self.path == "/agents":
                return self._send(200, [{"id": p.id, "name": p.manifest["name"], "version": p.version,
                                         "profile": p.manifest["profile"]} for p in packages.values()])
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self._wrong_host() or self._cross_site():
                return
            user = self.headers.get("X-Fidune-User", "")
            if not _USER.match(user):
                return self._send(401, {"error": "missing or invalid X-Fidune-User header"})
            raw_length = self.headers.get("Content-Length", "0").strip()
            if not (raw_length.isascii() and raw_length.isdigit()):  # negative, signed or not a number: never read to EOF
                return self._send(400, {"error": "invalid Content-Length"})
            length = int(raw_length)
            if length > MAX_BODY:
                return self._send(413, {"error": f"body over {MAX_BODY} bytes"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                pkg = packages[body["agent"]]
            except (ValueError, KeyError, TypeError):
                return self._send(400, {"error": "send JSON with a known 'agent' id"})
            with lock:
                model = models.get(model_name, **({"effort": pkg.manifest.get("model", {}).get("effort", "medium")}
                                                 if model_name == "anthropic" else {}))
                s = Session(pkg, store, user, model)
                try:
                    if self.path == "/open":
                        return self._send(200, {"notices": s.open(), "ui": s.open_ui()})
                    if self.path == "/form/submit":
                        return self._send(200, s.form_submit(body["form"], body["answers"]))
                    if self.path == "/turn":
                        return self._send(200, asdict(s.turn(str(body["text"])[:8000])))
                    if self.path == "/memory/confirm":
                        s.confirm_memory(body["id"], bool(body["keep"]))
                        return self._send(200, {"ok": True})
                    if self.path == "/case/approve":
                        case = s.approve_case(body["case_id"], body["hash"])
                        return self._send(200, {"status": case["status"]})
                    if self.path == "/case/decline":
                        s.decline_case(body["case_id"])
                        return self._send(200, {"ok": True})
                    if self.path == "/creator-mode":
                        s.set_creator_mode(body["mode"])
                        return self._send(200, {"ok": True})
                except PermissionError as e:
                    return self._send(403, {"error": str(e)})
                except (KeyError, ValueError, StopIteration) as e:
                    return self._send(400, {"error": f"bad request: {e}"})
            self._send(404, {"error": "not found"})

    return Handler


def serve(paths: list[str], home: str, port: int, model_name: str) -> None:
    packages = {}
    for path in paths:
        pkg = package.load(path)
        packages[pkg.id] = pkg
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(packages, Store(home), model_name))
    print(f"Serving {', '.join(packages)} on http://127.0.0.1:{port} (no authentication; see serve.py)")
    server.serve_forever()


__all__ = ["serve", "make_handler", "payload_hash"]
