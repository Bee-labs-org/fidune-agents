"""The builder client behind `fidune-agents login | logout | push | drafts` (plan 20261219-2126 phase 18, W4-05;
BRD-STU SBA-04, SBA-08). Contract: cloud `docs/api/builder-wire.md` v1.1 (OAuth 2.1 device grant, RFC 8628; the
MCP endpoint and its six tools) and `space-wire.md` §10 (the hosted pipeline `upload_draft` wraps). This repo's
notes: [spec/push.md](../spec/push.md).

    login    device code (RFC 8628) typed into the owner's iPhone; the refresh token is kept in a 0600 file
    push     a hosted bundle folder -> local checks -> upload_draft (declare, then parts) -> a draft; never publishes
    drafts   list_space / get_review_status
    logout   RFC 7009 revocation of the grant, then the stored token is deleted

Standard library only. Nothing else in `fidune_agents` imports this module: the runner, the checks and the skill's
scripts stay offline. Only the env table below names a server (no free URL: a phishing guard); `local` is a loopback
plane for development (`http://127.0.0.1:<port>/<stage>`, from FIDUNE_AGENTS_LOCAL_BASE). Tokens are never printed,
logged, put in a URL or in argv; the access token lives in memory only.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import __version__, hosted

CLIENT_ID = "fidune-agents"          # builder-wire §2: the built-in public client (device grant + refresh only)
CLIENT_NAME = "Fidune agents CLI"
SCOPE = "drafts"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
MCP_VERSION = "2026-07-28"           # builder-wire §7, the modern era (headers mirror the body)
# Pinned planes (phase 18: `--env` picks one, never a free URL). `dev` is the public API of the dev stack (cloud
# docs/release/dev-env.md); the alpha stack's public API id is not in a committed document yet, so `alpha` says so.
ENVS: dict[str, str | None] = {
    "dev": "https://wbro4j0hhk.execute-api.us-east-1.amazonaws.com/dev",
    "alpha": None,
}
DEFAULT_ENV = "dev"
LOCAL_ENV = "local"
LOCAL_BASE_VAR = "FIDUNE_AGENTS_LOCAL_BASE"
_LOCAL_BASE = re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})(/[A-Za-z0-9_-]{1,32})?")
# One upload part: space-wire §10 / creator-wire §8 `PART` = 736 KiB. The hosted pipeline requires
# parts = max(1, ceil(bytes / PART)) with every part but the last exactly PART, and the builder door caps a part at
# 768 KiB and a body at 1 MiB; 736 KiB keeps one part per call under that body with its JSON around it.
PART = 753_664
MAX_PARTS = 8                        # builder-wire upload_draft `parts` maximum (a 4 MiB file is 6 parts)
MAX_CALL_FILES = 200                 # upload_draft `files` maxItems
MAX_NOTE = 200                       # creator-wire §8 hosted_begin `note` (the builder door allows 500)
MAX_RESPONSE = 4 * 1024 * 1024
TIMEOUT = 30
ROUNDS = 3                           # upload rounds while the server still names files it needs
ACCESS = re.compile(r"fba_[A-Za-z0-9_-]{43}")   # = the WAF rule `builder-mcp-bearer` (builder-wire §10)
REFRESH = re.compile(r"fbr_[A-Za-z0-9_-]{43}")
DEVICE_CODE = re.compile(r"fbd_[A-Za-z0-9_-]{43}")
USER_CODE = re.compile(r"[0-9A-Z]{4}-[0-9A-Z]{4}")
DRAFT = re.compile(r"[A-Za-z0-9_-]{8,64}")       # mcp.ts DRAFT (space-wire: 32 lowercase hex)
DIGEST = re.compile(r"[0-9a-f]{64}")
CRED_FORMAT = "fidune.credentials.v1"
EXIT_OK, EXIT_CHECKS, EXIT_USAGE, EXIT_AUTH, EXIT_REFUSED = 0, 1, 2, 3, 4
TOOL_ERRORS = {
    "not_found": "not found (another Space's draft, or an expired one)",
    "bad_files": "the file list or a file's bytes do not match what was declared",
    "too_large": "the bundle is over a size limit",
    "draft_state": "the draft is past that step",
    "limit_reached": "a daily upload limit or the open-draft limit is reached",
    "paused": "uploads are paused after repeated failed checks",
    "level_unavailable": "only the Basic level can be uploaded",
    "not_yours": "this draft was started by another connection",
    "space_unavailable": "the Space is held, deleted or stopped",
    "unavailable": "the server could not do it now; try again later",
    "bad_request": "the server did not accept the request",
}


class RemoteError(Exception):
    """A refusal with its exit code (0 ok, 1 checks failed, 2 usage/IO, 3 auth, 4 server refused)."""

    def __init__(self, code: int, message: str, lines: list[str] | None = None):
        super().__init__(message)
        self.code, self.message, self.lines = code, message, list(lines or [])


def shown(v: Any, limit: int = 120) -> str:
    """Server text for the terminal: no control, bidi or escape characters (Unicode letters stay), cut to `limit`."""
    out = []
    for c in str(v):
        o = ord(c)
        if o < 0x20 or 0x7F <= o < 0xA0 or 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069 or o in (0x200E, 0x200F, 0x061C):
            out.append("?")
        else:
            out.append(c)
    return "".join(out)[:limit]


# ---------------------------------------------------------------- where the plane is


def base_for(env: str, environ: dict | None = None) -> str:
    environ = os.environ if environ is None else environ
    if env == LOCAL_ENV:
        v = environ.get(LOCAL_BASE_VAR, "")
        m = _LOCAL_BASE.fullmatch(v)
        if not m or not 1 <= int(m.group(1)) <= 65535:
            raise RemoteError(EXIT_USAGE, f"--env local needs {LOCAL_BASE_VAR}=http://127.0.0.1:<port>[/<stage>] "
                                          "(a plane on this computer only)")
        return v
    if env not in ENVS:
        raise RemoteError(EXIT_USAGE, f"unknown environment {env!r}; one of {', '.join(sorted(ENVS))}")
    b = ENVS[env]
    if b is None:
        raise RemoteError(EXIT_USAGE, f"the {env} builder address is not published in this version of fidune-agents; "
                                      "update fidune-agents, or use another --env")
    return b


# ---------------------------------------------------------------- HTTP (stdlib)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an error: a token or a form is never sent to a second address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


class Http:
    """JSON over HTTPS (default certificate checks) or, for `local`, plain HTTP on 127.0.0.1. No redirects, no
    cookies, bounded answers. `request` returns (status, headers, body bytes); network failures raise RemoteError 2."""

    def __init__(self, local: bool = False, timeout: float = TIMEOUT):
        handlers: list = [_NoRedirect()]
        if local:
            handlers.append(urllib.request.ProxyHandler({}))  # loopback never goes through a proxy
        handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self.opener = urllib.request.build_opener(*handlers)
        self.timeout = timeout
        self.agent = f"fidune-agents/{__version__} (cli)"

    def request(self, method: str, url: str, body: bytes | None = None,
                headers: dict | None = None) -> tuple[int, dict, bytes]:
        h = {"User-Agent": self.agent, "Accept": "application/json", **(headers or {})}
        req = urllib.request.Request(url, data=body, method=method, headers=h)
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(MAX_RESPONSE + 1)[:MAX_RESPONSE]
        except urllib.error.HTTPError as e:
            with e:
                data = e.read(MAX_RESPONSE + 1)[:MAX_RESPONSE] if e.fp is not None else b""
                return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, data
        except (urllib.error.URLError, OSError, ValueError) as e:
            reason = getattr(e, "reason", e)
            raise RemoteError(EXIT_USAGE, f"could not reach {urllib.parse.urlsplit(url).netloc}: {shown(reason, 160)}")

    def form(self, url: str, fields: dict) -> tuple[int, dict, Any]:
        status, headers, data = self.request("POST", url, urllib.parse.urlencode(fields).encode("ascii"),
                                             {"Content-Type": "application/x-www-form-urlencoded"})
        return status, headers, _json(data)

    def get_json(self, url: str) -> tuple[int, Any]:
        status, _, data = self.request("GET", url)
        return status, _json(data)


def _json(data: bytes) -> Any:
    try:
        return json.loads(data.decode("utf-8")) if data else None
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None


# ---------------------------------------------------------------- the credentials file (0600, refresh token only)


def config_dir(environ: dict | None = None) -> Path:
    environ = os.environ if environ is None else environ
    root = environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(root) / "fidune"


class Credentials:
    """`<config>/fidune/credentials.json`: {"format", "envs": {env: {base, refresh_token, space, space_name}}}.
    Written atomically with mode 0600 in a 0700 folder; refused when others can read it (as ssh refuses a key)."""

    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "credentials.json"

    def _check_mode(self) -> None:
        if os.name == "posix":
            st = self.path.stat()
            if st.st_mode & 0o077:
                raise RemoteError(EXIT_USAGE, f"{self.path} can be read by other users; run `chmod 600 {self.path}` "
                                              "(or `fidune-agents logout` and log in again)")
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                raise RemoteError(EXIT_USAGE, f"{self.path} belongs to another user")

    def load(self) -> dict:
        if not self.path.exists():
            return {"format": CRED_FORMAT, "envs": {}}
        if self.path.is_symlink() or not self.path.is_file():
            raise RemoteError(EXIT_USAGE, f"{self.path} is not a plain file")
        self._check_mode()
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise RemoteError(EXIT_USAGE, f"{self.path} is unreadable ({type(e).__name__}); "
                                          "delete it and run `fidune-agents login`")
        if not isinstance(doc, dict) or doc.get("format") != CRED_FORMAT or not isinstance(doc.get("envs"), dict):
            raise RemoteError(EXIT_USAGE, f"{self.path} is not a fidune credentials file")
        return doc

    def get(self, env: str) -> dict | None:
        e = self.load()["envs"].get(env)
        if not isinstance(e, dict) or not isinstance(e.get("refresh_token"), str) or not REFRESH.fullmatch(e["refresh_token"]):
            return None
        return e

    def put(self, env: str, entry: dict | None) -> None:
        doc = self.load()
        if entry is None:
            if env not in doc["envs"]:
                return
            doc["envs"].pop(env)
        else:
            doc["envs"][env] = entry
        folder = self.path.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=".credentials-", dir=str(folder))  # mkstemp: O_EXCL, mode 0600
        try:
            if os.name == "posix":
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        if not doc["envs"]:
            self.path.unlink(missing_ok=True)


# ---------------------------------------------------------------- the upload plan (local, deterministic)


def upload_plan(folder: str | Path) -> dict:
    """Read the bundle once, run the same checks as `validate` / `preview --check` (hosted.scan, plus place.js for a
    Fidune house template) and build what `upload_draft` sends (`plan_of`). The bytes uploaded are the bytes checked.
    Raises RemoteError 1 with the problems when a check fails, 2 when the folder is not a hosted bundle."""
    folder = Path(folder)
    if not folder.is_dir():
        raise RemoteError(EXIT_USAGE, f"{folder} is not a folder")
    if not (folder / hosted.MANIFEST).is_file():
        raise RemoteError(EXIT_USAGE, f"{folder} has no {hosted.MANIFEST}: `push` uploads hosted bundles (a game, a tool "
                                      "or a house; spec/hosted.md). Agent packages and experiences go through the portal")
    return plan_of(hosted.read_dir(folder))


def plan_of(files: dict) -> dict:
    """{path: bytes} (hosted.json included) -> {declare, parts, digest, manifest, bytes}: `declare` lists every file
    `{path, sha, bytes}` sorted by path (bytewise), `parts` cuts each file at PART (spec/push.md; vectors push-v1)."""
    result = hosted.scan(files)
    if isinstance(files.get("place.js"), bytes) and result.manifest and result.manifest.get("kind") == "house":
        from .houses import place_problems
        extra = [hosted.printable(x) for x in place_problems(files["place.js"])]
        if extra:
            result.problems.extend(x for x in extra if x not in result.problems)
            result.digest = None
    if result.problems or result.digest is None:
        raise RemoteError(EXIT_CHECKS, "the bundle fails its checks; nothing was uploaded",
                          result.problems or ["[SPC-08.manifest] hosted.json: unusable"])
    data = {p: b for p, b in files.items() if isinstance(b, bytes)}
    order = sorted(data, key=lambda s: s.encode("utf-8"))
    declare = [{"path": p, "sha": hashlib.sha256(data[p]).hexdigest(), "bytes": len(data[p])} for p in order]
    return {"declare": declare, "parts": {p: split(data[p]) for p in order}, "digest": result.digest,
            "manifest": result.manifest, "bytes": sum(len(b) for b in data.values())}


def split(b: bytes) -> list[bytes]:
    """parts = max(1, ceil(len / PART)); every part but the last is exactly PART bytes (creator-wire §8)."""
    n = max(1, math.ceil(len(b) / PART))
    return [b[i * PART:(i + 1) * PART] for i in range(n)]


def batches(parts: dict[str, list[bytes]], need: list[str]) -> list[list[dict]]:
    """The continue calls for the files the server still needs: whole parts, in path then part order, packed so one
    call carries at most PART raw bytes (one 1 MiB body) and at most MAX_CALL_FILES entries."""
    out: list[list[dict]] = []
    cur: list[dict] = []
    size = 0
    for path in sorted(need, key=lambda s: s.encode("utf-8")):
        chunks = parts[path]
        for i, c in enumerate(chunks):
            if cur and (size + len(c) > PART or len(cur) >= MAX_CALL_FILES):
                out.append(cur)
                cur, size = [], 0
            cur.append({"path": path, "b64": base64.b64encode(c).decode("ascii"), "part": i, "parts": len(chunks)})
            size += len(c)
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------- the builder session


class Builder:
    """One environment's builder door: OAuth endpoints under the issuer I = B/v1/builder and the MCP endpoint
    R = B/v1/builder/mcp (builder-wire §1). `out` prints a line; `sleep`/`clock` are injected for tests."""

    def __init__(self, env: str = DEFAULT_ENV, http: Http | None = None, creds: Credentials | None = None,
                 out: Callable[[str], None] = print, sleep: Callable[[float], None] | None = None,
                 clock: Callable[[], float] | None = None, environ: dict | None = None):
        self.env = env
        self.base = base_for(env, environ)
        self.issuer = f"{self.base}/v1/builder"
        self.resource = f"{self.issuer}/mcp"
        self.http = http or Http(local=env == LOCAL_ENV)
        self.creds = creds or Credentials()
        self.out, self.sleep, self.clock = out, sleep or time.sleep, clock or time.monotonic
        self.access: str | None = None
        self._rpc_id = 0

    # ------------------------------------------------------------ OAuth

    def metadata(self) -> dict:
        """RFC 8414 metadata at I/.well-known/oauth-authorization-server; every endpoint must be the one this client
        derives from the pinned base (so a changed document cannot send the device code or a token elsewhere)."""
        status, doc = self.http.get_json(f"{self.issuer}/.well-known/oauth-authorization-server")
        if status == 404:
            raise RemoteError(EXIT_REFUSED, f"the builder door is not on in {self.env} (404)")
        if status != 200 or not isinstance(doc, dict):
            raise RemoteError(EXIT_REFUSED, f"the builder metadata answered {status}")
        want = {"issuer": self.issuer, "token_endpoint": f"{self.issuer}/oauth/token",
                "device_authorization_endpoint": f"{self.issuer}/oauth/device_authorization",
                "revocation_endpoint": f"{self.issuer}/oauth/revoke"}
        for k, v in want.items():
            if doc.get(k) != v:
                raise RemoteError(EXIT_REFUSED, f"the builder metadata's {k} is not this environment's; nothing was sent")
        if DEVICE_GRANT not in (doc.get("grant_types_supported") or []):
            raise RemoteError(EXIT_REFUSED, "the builder door does not offer the device grant")
        return doc

    def _token_answer(self, doc: Any) -> tuple[str, str]:
        if not isinstance(doc, dict) or doc.get("token_type", "").lower() != "bearer" \
                or not isinstance(doc.get("access_token"), str) or not ACCESS.fullmatch(doc["access_token"]) \
                or not isinstance(doc.get("refresh_token"), str) or not REFRESH.fullmatch(doc["refresh_token"]):
            raise RemoteError(EXIT_AUTH, "the token answer is not a builder token; run `fidune-agents login` again")
        return doc["access_token"], doc["refresh_token"]

    def login(self) -> dict:
        """RFC 8628: device authorization, the code shown, polling until the owner approves on the iPhone. Keeps the
        refresh token (0600), then names the Space the owner picked (list_space). An earlier login is revoked."""
        self.metadata()
        status, _, doc = self.http.form(f"{self.issuer}/oauth/device_authorization",
                                        {"client_id": CLIENT_ID, "resource": self.resource, "scope": SCOPE})
        if status != 200 or not isinstance(doc, dict):
            err = doc.get("error") if isinstance(doc, dict) else None
            raise RemoteError(EXIT_REFUSED, f"device authorization refused ({status} {shown(err or '', 40)})".rstrip())
        code, user = doc.get("device_code"), doc.get("user_code")
        if not isinstance(code, str) or not DEVICE_CODE.fullmatch(code) or not isinstance(user, str) \
                or not USER_CODE.fullmatch(user):
            raise RemoteError(EXIT_REFUSED, "the device authorization answer is malformed")
        expires = doc.get("expires_in")
        interval = doc.get("interval", 5)
        expires = expires if isinstance(expires, int) and not isinstance(expires, bool) and 0 < expires <= 3600 else 600
        interval = interval if isinstance(interval, int) and not isinstance(interval, bool) and 1 <= interval <= 60 else 5
        self.out("To approve, open Fidune on your iPhone: Space > Connected builders > Approve a builder, and type")
        self.out("")
        self.out(f"    {user}")
        self.out("")
        self.out(f"{CLIENT_NAME} ({CLIENT_ID}) asks to put drafts into one of your Spaces. It cannot publish, delete, change")
        self.out("who sees your Space or set prices. Only approve a code you started just now.")
        self.out(f"Waiting for the approval (the code works for {expires // 60} minutes; Ctrl-C stops)...")
        deadline = self.clock() + expires
        while True:
            self.sleep(interval)
            if self.clock() > deadline + interval:
                raise RemoteError(EXIT_AUTH, "the code expired before it was approved; run `fidune-agents login` again")
            status, _, doc = self.http.form(f"{self.issuer}/oauth/token", {
                "grant_type": DEVICE_GRANT, "device_code": code, "client_id": CLIENT_ID, "resource": self.resource})
            if status == 200:
                access, refresh = self._token_answer(doc)
                break
            err = doc.get("error") if isinstance(doc, dict) else None
            if err == "authorization_pending":
                continue
            if err == "slow_down":
                interval += 5
                continue
            if err == "access_denied":
                raise RemoteError(EXIT_AUTH, "the owner declined on the iPhone; nothing was connected")
            if err == "expired_token":
                raise RemoteError(EXIT_AUTH, "the code expired before it was approved; run `fidune-agents login` again")
            if status >= 500 or status == 429:
                raise RemoteError(EXIT_REFUSED, f"the token endpoint answered {status}; try `fidune-agents login` again later")
            raise RemoteError(EXIT_AUTH, f"login refused ({shown(err or status, 40)}); run `fidune-agents login` again")
        old = self.creds.get(self.env)
        self.access = access
        self._store(refresh, {})
        space = self.tool("list_space", {})
        entry = self._store(refresh, {"space": shown(space.get("id", ""), 80), "space_name": shown(space.get("name", ""), 80)})
        if old and old.get("refresh_token") != refresh:
            self._revoke(old["refresh_token"])  # best effort: the earlier grant ends
        self.out(f"Connected to the Space \"{entry['space_name']}\" ({entry['space']}) in {self.env}, drafts only.")
        self.out("Revoke it any time on the iPhone (Connected builders) or with `fidune-agents logout`.")
        return entry

    def _store(self, refresh: str, extra: dict) -> dict:
        cur = self.creds.get(self.env) or {}
        entry = {"base": self.base, "refresh_token": refresh,
                 "space": extra.get("space", cur.get("space", "")), "space_name": extra.get("space_name", cur.get("space_name", ""))}
        self.creds.put(self.env, entry)
        return entry

    def _stored(self) -> dict:
        e = self.creds.get(self.env)
        if e is None:
            raise RemoteError(EXIT_AUTH, f"not logged in to {self.env}; run `fidune-agents login --env {self.env}`")
        if e.get("base") != self.base:
            raise RemoteError(EXIT_AUTH, f"the stored login is for another {self.env} address; run `fidune-agents login "
                                         f"--env {self.env}` again")
        return e

    def refresh(self) -> None:
        """A new access token (1 h) from the stored refresh token; the rotated refresh token is saved before the access
        token is used. A dead grant (revoked, expired, reused) removes the stored login: exit 3."""
        e = self._stored()
        status, _, doc = self.http.form(f"{self.issuer}/oauth/token", {
            "grant_type": "refresh_token", "refresh_token": e["refresh_token"], "client_id": CLIENT_ID,
            "resource": self.resource})
        if status == 200:
            access, refresh = self._token_answer(doc)
            self._store(refresh, {})
            self.access = access
            return
        err = doc.get("error") if isinstance(doc, dict) else None
        if err in ("invalid_grant", "invalid_client"):
            self.creds.put(self.env, None)
            raise RemoteError(EXIT_AUTH, "the grant was revoked or has expired; run `fidune-agents login` again")
        if status >= 500 or status == 429:
            raise RemoteError(EXIT_REFUSED, f"the token endpoint answered {status}; try again later")
        raise RemoteError(EXIT_AUTH, f"refresh refused ({shown(err or status, 40)}); run `fidune-agents login` again")

    def _revoke(self, token: str) -> bool:
        try:
            status, _, _ = self.http.form(f"{self.issuer}/oauth/revoke",
                                          {"token": token, "token_type_hint": "refresh_token", "client_id": CLIENT_ID})
        except RemoteError:
            return False
        return status == 200

    def logout(self) -> bool:
        """RFC 7009 revocation (ends the whole grant), then the stored token is deleted whatever the answer."""
        e = self.creds.get(self.env)
        if e is None:
            self.out(f"Not logged in to {self.env}.")
            return True
        ok = self._revoke(e["refresh_token"])
        self.creds.put(self.env, None)
        if ok:
            self.out(f"Logged out of {self.env}: the grant is revoked and the stored token deleted.")
        else:
            self.out(f"The stored token for {self.env} is deleted, but the server could not be told. Revoke the grant on "
                     "the iPhone: Space > Connected builders.")
        return ok

    # ------------------------------------------------------------ MCP

    def tool(self, name: str, args: dict) -> dict:
        """tools/call over the modern era; one refresh and retry on 401. Answers `structuredContent`; a tool refusal is
        RemoteError 4 naming the code."""
        if self.access is None:
            self.refresh()
        status, headers, doc = self._post_tool(name, args)
        if status == 401:
            self.access = None
            self.refresh()
            status, headers, doc = self._post_tool(name, args)
            if status == 401:
                raise RemoteError(EXIT_AUTH, "the grant was revoked or has expired; run `fidune-agents login` again")
        if status == 429:
            wait = shown(headers.get("retry-after", "60"), 8)
            raise RemoteError(EXIT_REFUSED, f"too many calls for this grant; wait {wait} s and run it again")
        if status == 404 and not (isinstance(doc, dict) and "error" in doc):
            raise RemoteError(EXIT_REFUSED, f"the builder door is not on in {self.env} (404)")
        if not isinstance(doc, dict):
            raise RemoteError(EXIT_REFUSED, f"the builder endpoint answered {status} without JSON")
        if "error" in doc:
            err = doc["error"] if isinstance(doc["error"], dict) else {}
            raise RemoteError(EXIT_REFUSED, f"{name} refused: JSON-RPC {shown(err.get('code'), 12)} "
                                            f"{shown(err.get('message', ''), 80)}")
        res = doc.get("result")
        if status != 200 or not isinstance(res, dict) or not isinstance(res.get("structuredContent"), dict):
            raise RemoteError(EXIT_REFUSED, f"{name}: unexpected answer ({status})")
        sc = res["structuredContent"]
        if res.get("isError"):
            code = sc.get("err") if isinstance(sc.get("err"), str) else "error"
            msg = TOOL_ERRORS.get(code, "refused")
            if code == "paused" and sc.get("until") is not None:
                msg += f" until {shown(_when(sc['until']), 40)}"
            raise RemoteError(EXIT_REFUSED, f"{name} refused: {shown(code, 40)} ({msg})")
        return sc

    def _post_tool(self, name: str, args: dict) -> tuple[int, dict, Any]:
        self._rpc_id += 1
        body = {"jsonrpc": "2.0", "id": self._rpc_id, "method": "tools/call",
                "params": {"name": name, "arguments": args, "_meta": {"io.modelcontextprotocol/protocolVersion": MCP_VERSION}}}
        if not self.access or not ACCESS.fullmatch(self.access):
            raise RemoteError(EXIT_AUTH, "no access token; run `fidune-agents login` again")
        status, headers, data = self.http.request("POST", self.resource, json.dumps(body, separators=(",", ":")).encode(), {
            "Content-Type": "application/json", "Accept": "application/json", "MCP-Protocol-Version": MCP_VERSION,
            "Mcp-Method": "tools/call", "Mcp-Name": name, "Authorization": f"Bearer {self.access}"})
        return status, headers, _json(data)

    # ------------------------------------------------------------ push and drafts

    def space(self, want: str | None = None) -> dict:
        s = self.tool("list_space", {})
        if want is not None and s.get("id") != want:
            raise RemoteError(EXIT_AUTH, f"this login is for the Space \"{shown(s.get('name', ''), 60)}\" "
                                         f"({shown(s.get('id', ''), 64)}), not {shown(want, 64)}; run `fidune-agents login` "
                                         "and approve it for that Space")
        return s

    def push(self, folder: str | Path, note: str | None = None, submit: bool = False, space: str | None = None) -> dict:
        plan = upload_plan(folder)  # local checks first: nothing is sent for a failing bundle
        if note is not None and (len(note) > MAX_NOTE or any(ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0 for c in note)):
            raise RemoteError(EXIT_USAGE, f"--note is at most {MAX_NOTE} characters, without control characters")
        m = plan["manifest"]
        self.out(f"Checked locally: {m['kind']} '{shown(m['title'], 60)}'  files={len(plan['declare'])}  "
                 f"bytes={plan['bytes']}  digest={plan['digest']}")
        if space is not None:
            self.space(space)
        begin: dict = {"files": plan["declare"]}
        if note:
            begin["note"] = note
        r = self.tool("upload_draft", begin)
        draft = r.get("draft")
        if not isinstance(draft, str) or not DRAFT.fullmatch(draft):
            raise RemoteError(EXIT_REFUSED, "upload_draft answered without a draft id")
        declared = {f["path"] for f in plan["declare"]}
        sent = 0
        for _ in range(ROUNDS):
            need = r.get("need") or []
            if not need:
                break
            if not isinstance(need, list) or any(not isinstance(p, str) or p not in declared for p in need):
                raise RemoteError(EXIT_REFUSED, "the server asked for a file that was not declared")
            for batch in batches(plan["parts"], need):
                r = self.tool("upload_draft", {"draft": draft, "files": batch})
                if r.get("draft") != draft:
                    raise RemoteError(EXIT_REFUSED, "upload_draft answered another draft")
                sent += len(batch)
        if r.get("need"):
            raise RemoteError(EXIT_REFUSED, f"the server still needs {len(r['need'])} file(s) after {ROUNDS} rounds; "
                                            f"the draft {draft} stays open (it is deleted after 30 days)")
        state, digest = r.get("state"), r.get("digest")
        self.out(f"Draft {draft}: {shown(state, 20)}  ({sent} part(s) sent; files the server already had were not)")
        if state == "failed":
            lines = [f"[{shown(p.get('rule'), 40)}] {shown(p.get('path'), 160)}" for p in (r.get("problems") or [])
                     if isinstance(p, dict)]
            raise RemoteError(EXIT_CHECKS, f"the server's check refused the draft {draft} (SBA-06: it re-runs every "
                                           "check); fix the bundle and push again", lines)
        if state != "ready":
            raise RemoteError(EXIT_REFUSED, f"the draft {draft} is {shown(state, 20)}, not ready")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise RemoteError(EXIT_REFUSED, f"the draft {draft} is ready without a digest")
        self.out(f"Server digest {digest}")
        if digest != plan["digest"]:
            raise RemoteError(EXIT_REFUSED, f"the server's digest differs from the local one ({plan['digest']}): the "
                                            "server checks with another version of the format. Do not publish this draft; "
                                            "update fidune-agents and push again")
        if submit:
            s = self.tool("submit_draft", {"draft": draft})
            state = s.get("state")
            self.out(f"Submitted for your review: {shown(state, 20)} (not published)")
        self.out("Open Fidune on your iPhone to preview the draft and publish it. Nothing was published.")
        return {"draft": draft, "state": state, "digest": digest}

    def drafts(self, draft: str | None = None, space: str | None = None) -> dict:
        if draft is not None:
            if not DRAFT.fullmatch(draft):
                raise RemoteError(EXIT_USAGE, "a draft id is 8..64 of A-Z a-z 0-9 _ -")
            if space is not None:
                self.space(space)
            r = self.tool("get_review_status", {"draft": draft})
            self.out(f"Draft {shown(r.get('draft'), 64)}: {shown(r.get('state'), 20)}  digest={shown(r.get('digest') or '-', 64)}")
            for p in r.get("problems") or []:
                if isinstance(p, dict):
                    self.out(f"  - [{shown(p.get('rule'), 40)}] {shown(p.get('path'), 160)}")
            if r.get("review_notes"):
                self.out(f"  review notes: {shown(r['review_notes'], 600)}")
            return r
        s = self.space(space)
        self.out(f"Space \"{shown(s.get('name', ''), 60)}\" ({shown(s.get('id', ''), 64)}) in {self.env}")
        exps = s.get("experiences") or []
        self.out(f"Published hosted experiences: {len(exps)}")
        for x in exps:
            if isinstance(x, dict):
                self.out(f"  {shown(x.get('id'), 64)}  {shown(x.get('kind'), 10)}  {shown(x.get('title'), 60)}  "
                         f"{shown(x.get('digest'), 64)}")
        ds = s.get("drafts") or []
        self.out(f"Drafts: {len(ds)}" + ("" if ds else " (push one with `fidune-agents push <folder>`)"))
        for d in ds:
            if isinstance(d, dict):
                self.out(f"  {shown(d.get('draft'), 64)}  {shown(d.get('state'), 12):<10}  {shown(d.get('way'), 10):<9}  "
                         f"{shown(_when(d.get('updated_at')), 25)}  {shown(d.get('digest') or '-', 64)}")
        return s


def _when(v: Any) -> str:
    """ms since the epoch (builder-wire times) as ISO 8601 UTC; anything else as it is."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e14:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(v / 1000))
    return str(v)
