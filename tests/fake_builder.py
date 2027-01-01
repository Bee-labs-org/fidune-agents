"""TEST ONLY: a builder door on 127.0.0.1 built from the examples of the cloud's docs/api/builder-wire.md v1.1 (RFC 8414
metadata, the RFC 8628 device grant, rotating refresh tokens, RFC 7009 revocation, the MCP endpoint in the modern
era with its six tools) and space-wire.md §10 (the hosted pipeline behind `upload_draft`: declare, parts of 736 KiB,
sha checks, the check at the end), v1.2 behaviour as the cloud's `mcp.ts` / `hosted.ts` have it: files are held once
by sha, so a path is `need`ed only while no file of its bytes is stored (also within one draft); a continue call to a
draft that is no longer open writes nothing and answers the draft, except a discarded one (`draft_state`); the last
part of a file whose earlier parts are missing is `incomplete`; `get_review_status` answers `need`. The check is
`hosted.scan`, as the deployed door runs its TypeScript twin. Never reaches anything but the loopback interface; no
person's data.

builder-wire v1.4 (W5 phase 31, D-63), the default here (`wire = "1.3"` turns it off): `parts: true` on
`upload_draft` or `get_review_status` answers `need` per part. For a file the store does not hold: `path` when it is
one part or no part of it is held for this draft, else `path#<part>` (0-based) for every part not held plus always
the last part; sorted by path bytes, then part. Held parts are the draft's marks (the first declared file with that
sha; a part older than 23 h is not held, the sweep drops part bytes after 24 h); a last part that finds an earlier
part gone answers `incomplete` and clears that part's mark; an assembled file drops its marks. `parts` with any other
value is `bad_request`; a v1.3 door refuses the argument as bad arguments (JSON-RPC -32602, `additionalProperties:
false`), as it refuses any argument a tool's input schema does not list.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fidune_agents import hosted

STAGE = "/dev"
PART = 753_664
MAX_BODY = 1024 * 1024
TOOLS = ("list_space", "check_bundle", "upload_draft", "get_preview_link", "get_review_status", "submit_draft")
# builder-wire §7.1: every input schema has `additionalProperties: false`; v1.4 adds `parts` to two tools.
ARGS_V13 = {"list_space": set(), "check_bundle": {"files"}, "upload_draft": {"draft", "files", "note"},
            "get_preview_link": {"draft"}, "get_review_status": {"draft"}, "submit_draft": {"draft"}}
PARTS_TOOLS = ("upload_draft", "get_review_status")
HOUR = 3600.0
PART_HELD_S = 23 * HOUR                  # a part mark older than this is not held (v1.4)
PART_KEEP_S = 24 * HOUR                  # hosted-sweep.ts PART_KEEP_MS: part bytes older than this are removed


class BadArguments(Exception):
    """JSON-RPC -32602: unknown tool or bad arguments (builder-wire §7.2); the tool is not run."""


def tok(prefix: str) -> str:
    return prefix + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


class Builder:
    """State and knobs. `device_script` is what successive device polls answer ("approved" mints the grant);
    `device_scripts`, when set, gives each new device code its own script in turn (a code that runs out, then the next
    one). `experiences` is what list_space lists as live in the Space."""

    def __init__(self):
        self.lock = threading.Lock()
        self.log: list[dict] = []
        self.device_script = ["authorization_pending", "approved"]
        self.device_scripts: list[list[str]] = []
        self.experiences: list[dict] = []
        self.user_codes = iter(())  # each new code's user_code; ABCD-EFGH when none is left
        self.device_codes: dict[str, dict] = {}
        self.grants: dict[str, dict] = {}
        self.access: dict[str, str] = {}      # access token -> grant
        self.refresh: dict[str, dict] = {}    # refresh token -> {grant, used}
        self.space = {"id": "u-3f2a9c1b7d", "name": "Morning picks"}
        self.drafts: dict[str, dict] = {}
        self.blobs: dict[str, bytes] = {}
        self.max_body = 0
        self.metadata_over: dict = {}
        self.metadata_status = 200
        self.unauthorized_next = 0            # MCP 401s to answer before serving (an expired access token)
        self.tool_error: dict[str, dict] = {}  # tool -> structuredContent of a refusal
        self.rate_limited = False
        self.digest_mode = "hosted"            # "stub": the pre-merge memory port's digest (a different definition)
        self.rules = 1                         # the plane's HostedRules: 2 checks hosted-v2 and marks the release
        self.says_rules = True                 # list_space answers `rules` (False: an older plane that does not)
        self.extra_problem: dict | None = None
        self.need_everything = False           # ignore what the store held before a draft began (a fresh owner)
        self.before_tool = None                # (name, args) -> None, run before a tool (a discard racing a call)
        self.revoked_tokens: list[str] = []
        self.unicode_name = None
        # Faults, consumed one per request: an int answers that status; "drop" closes the connection without an
        # answer; "short" promises more bytes than it sends (http.client.IncompleteRead); "lost" does the work, then
        # drops the answer (a refresh whose answer never arrived).
        self.token_faults: list = []
        self.mcp_faults: list = []
        self.revoke_faults: list = []
        self.rpc_id_shift = 0                  # answer MCP calls with another id
        self.device_interval = 5
        self.grace = True                      # builder-wire §3: the previous refresh token's 30 s grace
        self.wire = "1.4"                      # "1.3": no `parts` argument (refused as bad arguments)
        self.skew = 0.0                        # seconds added to the clock (`later`): part marks and the sweep

    # ------------------------------------------------------------ OAuth

    def mint(self) -> tuple[str, str]:
        grant = secrets.token_hex(8)
        self.grants[grant] = {"live": True}
        a, r = tok("fba_"), tok("fbr_")
        self.access[a] = grant
        self.refresh[r] = {"grant": grant, "used": False}
        return a, r

    def token_answer(self, a: str, r: str) -> dict:
        return {"access_token": a, "token_type": "Bearer", "expires_in": 3600, "refresh_token": r, "scope": "drafts"}

    def revoke_grant(self, grant: str) -> None:
        self.grants[grant]["live"] = False

    def grant_of(self, header: str | None) -> str | None:
        if not header or not header.startswith("Bearer "):
            return None
        g = self.access.get(header[7:])
        return g if g and self.grants[g]["live"] else None

    # ------------------------------------------------------------ the hosted pipeline (space-wire §10)

    def digest_of(self, d: dict) -> tuple[str | None, list[dict]]:
        files = {p: self.blobs[f["sha"]] for p, f in d["files"].items()}
        if self.digest_mode == "stub":
            canon = json.dumps({"files": {p: f["sha"] for p, f in d["files"].items()}}, sort_keys=True,
                               separators=(",", ":")).encode()
            return hashlib.sha256(canon).hexdigest(), []
        v2 = self.rules == 2 and hosted.MANIFEST in files
        r = hosted.scan(files, rules=2) if v2 else hosted.scan(files)
        problems = [{"rule": p[1:p.index("]")], "path": p[p.index("]") + 2:].split(":", 1)[0]} for p in r.problems]
        if self.extra_problem:
            problems.append(self.extra_problem)
        if problems:
            return None, problems
        # space-wire v1.118 §10.14 (hosted-check.ts scanUpload): under HostedRules=v2 the signed release manifest
        # carries `rules: 2`, so its digest covers the mark; a template experience is never marked.
        return (hosted.digest_of({**r.manifest, "rules": 2}) if v2 else r.digest), []

    def held(self, d: dict, f: dict) -> bool:
        """hosted.ts `#need`: a file is held when the store has its sha (`h/<sha>`), whichever draft or path stored
        it; `need_everything` hides what was stored before this draft began (`stale`) until this draft stores it."""
        return f["sha"] in self.blobs and f["sha"] not in d["stale"]

    def now(self) -> float:
        return time.time() + self.skew

    def later(self, hours: float) -> None:
        """Move the door's clock on (part marks age; `sweep` then removes old part bytes)."""
        self.skew += hours * HOUR

    def sweep(self) -> None:
        """hosted-sweep.ts: part bytes stored more than 24 h ago are removed; the marks stay (the builder role may not
        list the bucket, so the draft row still says the part was stored)."""
        t = self.now()
        for d in self.drafts.values():
            for f in d["files"].values():
                for i, at in f["marks"].items():
                    if t - at > PART_KEEP_S:
                        f["parts"].pop(i, None)

    def need(self, d: dict, parts: bool = False) -> list[str]:
        """builder-hosted.ts `get`: what an open (or checking) draft still needs; [] otherwise. v1.3: the paths,
        sorted. v1.4 with `parts`: a partly held multi-part file as `path#<part>` entries (every part not held, plus
        always the last), sorted by path bytes, then part number."""
        if d["state"] not in ("open", "checking"):
            return []
        out: list[str] = []
        t = self.now()
        for p in sorted(d["files"], key=lambda x: x.encode()):
            f = d["files"][p]
            if self.held(d, f):
                continue
            n = max(1, math.ceil(f["bytes"] / PART))
            held = {i for i, at in f["marks"].items() if t - at <= PART_HELD_S}
            if not parts or n == 1 or not held:
                out.append(p)
            else:
                out.extend(f"{p}#{i}" for i in range(n) if i not in held or i == n - 1)
        return out

    def view(self, d: dict, parts: bool = False) -> dict:
        return {"draft": d["draft"], "state": d["state"], "need": self.need(d, parts), "digest": d["digest"],
                "problems": d["problems"]}

    def check_args(self, name: str, a: dict) -> bool:
        """The tool's input schema (`additionalProperties: false`); answers whether `parts: true` was sent. Raises
        BadArguments for an argument the schema does not list, or a v1.4 `parts` that is not `true` (`bad_request`,
        as ValueError)."""
        allowed = ARGS_V13[name] | ({"parts"} if self.wire == "1.4" and name in PARTS_TOOLS else set())
        if not isinstance(a, dict) or set(a) - allowed:
            raise BadArguments(name)
        if "parts" in a and a["parts"] is not True:
            raise ValueError("bad_request")
        return "parts" in a

    def discard(self, draft: str) -> None:
        """The owner discards the draft in the app (space-wire §10; the builder door itself never deletes)."""
        self.drafts[draft]["state"] = "discarded"

    def finish_if_complete(self, d: dict) -> None:
        if d["state"] == "open" and all(self.held(d, f) for f in d["files"].values()):
            d["digest"], d["problems"] = self.digest_of(d)
            d["state"] = "failed" if d["problems"] else "ready"

    def upload(self, grant: str, a: dict, per_part: bool = False) -> dict:
        if not isinstance(a.get("files"), list) or not 1 <= len(a["files"]) <= 201:
            return {"err": "bad_files"}
        if "draft" not in a:
            files = {}
            by_sha: dict[str, tuple[dict, dict]] = {}  # the parts and marks of the first declared file with a sha
            for f in a["files"]:
                if set(f) != {"path", "sha", "bytes"} or f["path"] in files:
                    return {"err": "bad_files"}
                held, marks = by_sha.setdefault(f["sha"], ({}, {}))
                files[f["path"]] = {"sha": f["sha"], "bytes": f["bytes"], "parts": held, "marks": marks}
            draft = secrets.token_hex(16)
            d = {"draft": draft, "grant": grant, "state": "open", "files": files, "digest": None, "problems": [],
                 "note": a.get("note"), "review_notes": None, "way": "cli",
                 "stale": set(self.blobs) if self.need_everything else set()}
            self.drafts[draft] = d
        else:
            d = self.drafts.get(a["draft"])
            if d is None:
                return {"err": "not_found"}
            if d["grant"] != grant:
                return {"err": "not_yours"}
            for f in a["files"]:
                if set(f) != {"path", "b64", "part", "parts"} or not 1 <= f.get("parts", 0) <= 8:
                    return {"err": "bad_files"}
            # mcp.ts: a discarded draft stays refused; any other draft that is no longer open (made whole and checked
            # before this call, by files of the same bytes) writes nothing and answers the draft as it is.
            if d["state"] == "discarded":
                return {"err": "draft_state"}
            for f in (a["files"] if d["state"] == "open" else []):
                if f["path"] not in d["files"]:
                    return {"err": "bad_files"}
                decl = d["files"][f["path"]]
                parts = max(1, math.ceil(decl["bytes"] / PART))
                raw = base64.b64decode(f["b64"], validate=True)
                last = f["part"] == parts - 1
                want = PART if not last else decl["bytes"] - PART * (parts - 1)
                if f["parts"] != parts or not 0 <= f["part"] < parts or len(raw) != want:
                    return {"err": "bad_request"}  # hosted.ts put: parts = ceil(bytes / PART), exact cuts
                if self.held(d, decl):
                    continue  # hosted.ts put: a stored sha answers `have` and keeps nothing
                decl["parts"][f["part"]] = raw  # the last copy of a part wins (a part sent again after a stop)
                decl["marks"][f["part"]] = self.now()  # v1.4: the draft row's `hp<i>x<part>`
                if not last:
                    continue
                missing = [i for i in range(parts - 1) if i not in decl["parts"]]
                if missing:
                    for i in missing:  # v1.4: a part found gone loses its mark, so the next `need` lists it
                        decl["marks"].pop(i, None)
                    return {"err": "incomplete"}  # hosted.ts keeps this part too; the file assembles on a last part
                whole = b"".join(decl["parts"][i] for i in range(parts))
                decl["parts"].clear()
                decl["marks"].clear()  # v1.4: an assembled file drops its marks
                if hashlib.sha256(whole).hexdigest() != decl["sha"] or len(whole) != decl["bytes"]:
                    return {"err": "bad_files"}
                self.blobs[decl["sha"]] = whole
                d["stale"].discard(decl["sha"])
        self.finish_if_complete(d)
        return self.view(d, per_part)

    def call_tool(self, grant: str, name: str, a: dict) -> tuple[dict, bool]:
        if self.before_tool:
            self.before_tool(name, a)
        if name in self.tool_error:
            return self.tool_error[name], True
        if name not in ARGS_V13:
            raise BadArguments(name)
        try:
            parts = self.check_args(name, a)
        except ValueError:
            return {"err": "bad_request"}, True
        if name == "list_space":
            ds = [{"draft": d["draft"], "state": d["state"], "digest": d["digest"], "way": d["way"],
                   "updated_at": 1797411603000} for d in self.drafts.values() if d["state"] != "discarded"]
            said = {"rules": self.rules} if self.says_rules else {}
            return {"id": self.space["id"], "name": self.unicode_name or self.space["name"],
                    "experiences": list(self.experiences), "drafts": ds, **said}, False
        if name == "upload_draft":
            out = self.upload(grant, a, parts)
            return out, "err" in out
        d = self.drafts.get(a.get("draft", ""))
        if d is None:
            return {"err": "not_found"}, True
        if name == "get_review_status":
            return {"draft": d["draft"], "state": d["state"], "digest": d["digest"], "need": self.need(d, parts),
                    "problems": d["problems"], "review_notes": d["review_notes"]}, False
        if name == "submit_draft":
            if d["state"] not in ("ready", "submitted"):
                return {"err": "draft_state"}, True
            d["state"] = "submitted"
            return {"draft": d["draft"], "state": "submitted"}, False
        return {"err": "bad_request"}, True


def serve(state: Builder) -> tuple[ThreadingHTTPServer, str]:
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, status: int, body, headers: dict | None = None):
            data = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _fault(self, fault):
            if isinstance(fault, int):
                return self._send(fault, {"message": "fault"} if fault != 429 else {"err": "throttled"})
            if fault == "short":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b'{"partial":')
                self.wfile.flush()
            self.close_connection = True
            try:
                self.connection.shutdown(2)
            except OSError:
                pass

        def _answer(self, status: int, body, fault):
            if fault == "lost":
                return self._fault("drop")
            return self._send(status, body)

        def _record(self, body: bytes) -> dict:
            u = urllib.parse.urlsplit(self.path)
            entry = {"method": self.command, "path": u.path, "query": u.query, "headers": dict(self.headers.items()),
                     "body": body}
            state.log.append(entry)
            return entry

        def do_GET(self):
            e = self._record(b"")
            issuer = f"http://{self.headers['Host']}{STAGE}/v1/builder"
            with state.lock:
                if e["path"] == f"{STAGE}/v1/builder/.well-known/oauth-authorization-server":
                    if state.metadata_status == 302:
                        return self._send(302, None, {"Location": f"http://{self.headers['Host']}/elsewhere"})
                    doc = {"issuer": issuer, "authorization_endpoint": f"{issuer}/oauth/authorize",
                           "token_endpoint": f"{issuer}/oauth/token",
                           "device_authorization_endpoint": f"{issuer}/oauth/device_authorization",
                           "revocation_endpoint": f"{issuer}/oauth/revoke", "response_types_supported": ["code"],
                           "grant_types_supported": ["authorization_code", "refresh_token",
                                                     "urn:ietf:params:oauth:grant-type:device_code"],
                           "code_challenge_methods_supported": ["S256"],
                           "token_endpoint_auth_methods_supported": ["none"], "scopes_supported": ["drafts"],
                           "client_id_metadata_document_supported": False,
                           "authorization_response_iss_parameter_supported": True, **state.metadata_over}
                    return self._send(state.metadata_status, doc)
            return self._send(404, {"err": "not_found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(n)
            e = self._record(body)
            host = self.headers["Host"]
            issuer = f"http://{host}{STAGE}/v1/builder"
            resource = f"{issuer}/mcp"
            with state.lock:
                state.max_body = max(state.max_body, n)
                p = e["path"]
                if p.startswith(f"{STAGE}/v1/builder/oauth/"):
                    form = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode(), keep_blank_values=True).items()}
                    op = p.rsplit("/", 1)[1]
                    if op == "device_authorization":
                        if form.get("client_id") != "fidune-agents":
                            return self._send(401, {"error": "invalid_client"})
                        if form.get("resource") != resource:
                            return self._send(400, {"error": "invalid_target"})
                        dc = tok("fbd_")
                        script = state.device_scripts.pop(0) if state.device_scripts else state.device_script
                        state.device_codes[dc] = {"script": list(script), "done": False}
                        return self._send(200, {"device_code": dc, "user_code": next(state.user_codes, "ABCD-EFGH"),
                                                "verification_uri": f"{issuer}/oauth/device", "expires_in": 600,
                                                "interval": state.device_interval})
                    if op == "token":
                        fault = state.token_faults.pop(0) if state.token_faults else None
                        if fault is not None and fault != "lost":  # None: this request goes through
                            return self._fault(fault)
                        gt = form.get("grant_type")
                        if form.get("client_id") != "fidune-agents":
                            return self._send(401, {"error": "invalid_client"})
                        if gt == "urn:ietf:params:oauth:grant-type:device_code":
                            d = state.device_codes.get(form.get("device_code", ""))
                            if d is None or d["done"] or form.get("resource", resource) != resource:
                                return self._send(400, {"error": "invalid_grant"})
                            step = d["script"].pop(0) if d["script"] else "expired_token"
                            if step != "approved":
                                return self._send(400, {"error": step})
                            d["done"] = True
                            return self._send(200, state.token_answer(*state.mint()))
                        if gt == "refresh_token":
                            r = state.refresh.get(form.get("refresh_token", ""))
                            if r is None:
                                return self._send(400, {"error": "invalid_grant"})
                            if r["used"]:
                                nxt = r.get("next")
                                if state.grace and nxt and not state.refresh[nxt[1]]["used"] and time.monotonic() < r["at"] + 30 \
                                        and state.grants[r["grant"]]["live"]:
                                    return self._answer(200, state.token_answer(*nxt), fault)  # the 30 s grace
                                state.revoke_grant(r["grant"])
                                return self._send(400, {"error": "invalid_grant"})
                            if not state.grants[r["grant"]]["live"]:
                                return self._send(400, {"error": "invalid_grant"})
                            r["used"] = True
                            a, nr = tok("fba_"), tok("fbr_")
                            state.access[a] = r["grant"]
                            state.refresh[nr] = {"grant": r["grant"], "used": False}
                            r["next"], r["at"] = (a, nr), time.monotonic()
                            return self._answer(200, state.token_answer(a, nr), fault)
                        return self._send(400, {"error": "unsupported_grant_type"})
                    if op == "revoke":
                        if state.revoke_faults:
                            return self._fault(state.revoke_faults.pop(0))
                        t = form.get("token", "")
                        state.revoked_tokens.append(t)
                        g = state.refresh.get(t, {}).get("grant") or state.access.get(t)
                        if g:
                            state.revoke_grant(g)
                        return self._send(200, None)
                    return self._send(404, {"err": "not_found"})
                if p == f"{STAGE}/v1/builder/mcp":
                    if n > MAX_BODY:
                        return self._send(413, {"err": "too_large"})
                    wa = {"WWW-Authenticate": f'Bearer resource_metadata="{issuer}/.well-known/oauth-protected-'
                                              f'resource", scope="drafts"'}
                    fault = state.mcp_faults.pop(0) if state.mcp_faults else None
                    if fault is not None and fault != "lost":  # None: this request goes through
                        return self._fault(fault)
                    grant = state.grant_of(self.headers.get("Authorization"))
                    if grant is None or state.unauthorized_next > 0:
                        state.unauthorized_next = max(0, state.unauthorized_next - 1)
                        return self._send(401, {"err": "unauthorized"}, wa)
                    if state.rate_limited:
                        return self._send(429, {"jsonrpc": "2.0", "id": None,
                                                "error": {"code": -32029, "message": "rate_limited"}},
                                          {"Retry-After": "60"})
                    msg = json.loads(body)
                    ver = self.headers.get("MCP-Protocol-Version")
                    params = msg.get("params", {})
                    if ver != "2026-07-28" or params.get("_meta", {}).get("io.modelcontextprotocol/protocolVersion") != ver \
                            or self.headers.get("Mcp-Method") != msg.get("method") \
                            or self.headers.get("Mcp-Name") != params.get("name"):
                        return self._send(400, {"jsonrpc": "2.0", "id": msg.get("id"),
                                                "error": {"code": -32020, "message": "Header mismatch"}})
                    if msg.get("method") != "tools/call" or params.get("name") not in TOOLS:
                        return self._send(200, {"jsonrpc": "2.0", "id": msg.get("id"),
                                                "error": {"code": -32602, "message": "Unknown tool or bad arguments"}})
                    try:
                        sc, is_error = state.call_tool(grant, params["name"], params.get("arguments", {}))
                    except BadArguments:
                        return self._send(200, {"jsonrpc": "2.0", "id": msg.get("id"),
                                                "error": {"code": -32602, "message": "Unknown tool or bad arguments"}})
                    if fault == "lost":  # the call was done; its answer never arrives
                        return self._fault("drop")
                    return self._send(200, {"jsonrpc": "2.0", "id": msg["id"] + state.rpc_id_shift, "result": {
                        "resultType": "complete", "content": [{"type": "text", "text": json.dumps(sc)}],
                        "structuredContent": sc, "isError": is_error}})
            return self._send(404, {"err": "not_found"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.handle_error = lambda request, client_address: None  # a dropped connection (a fault) is not news
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}{STAGE}"
