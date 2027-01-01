"""The builder client behind `fidune-agents login | logout | push | drafts` (plan 20261219-2126 phase 18, W4-05;
BRD-STU SBA-04, SBA-08). Contract: cloud `docs/api/builder-wire.md` v1.1 (OAuth 2.1 device grant, RFC 8628; the
MCP endpoint and its six tools) and `space-wire.md` §10 (the hosted pipeline `upload_draft` wraps). This repo's
notes: [spec/push.md](../spec/push.md).

    login    device code (RFC 8628) typed into the owner's device; the refresh token is kept in a 0600 file
    push     a hosted bundle folder -> local checks -> upload_draft (declare, then parts) -> a draft; never publishes
             (`--resume <draft>`: get_review_status `need`, then only the parts it names, the same digest check;
             builder-wire v1.4 `parts: true` names parts `path#<n>`, a v1.3 server whole files)
    drafts   list_space / get_review_status
    logout   RFC 7009 revocation of the grant, then the stored token is deleted

Standard library only. Nothing else in `fidune_agents` imports this module: the runner, the checks and the skill's
scripts stay offline. Only the env table below names a server (no free URL: a phishing guard); `local` is a loopback
plane for development (`http://127.0.0.1:<port>/<stage>`, from FIDUNE_AGENTS_LOCAL_BASE). Tokens are never printed,
logged, put in a URL or in argv; the access token lives in memory only.
"""

from __future__ import annotations

import base64
import contextlib
import errno
import hashlib
import http.client
import json
import math
import os
import re
import shlex
import ssl
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterator

try:
    import fcntl
except ImportError:  # not on Windows: the credentials lock is then a no-op
    fcntl = None  # type: ignore[assignment]

from . import __version__, hosted

CLIENT_ID = "fidune-agents"          # builder-wire §2: the built-in public client (device grant + refresh only)
CLIENT_NAME = "Fidune agents CLI"
SCOPE = "drafts"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
MCP_VERSION = "2026-07-28"           # builder-wire §7, the modern era (headers mirror the body)
# Pinned planes (phase 18: `--env` picks one, never a free URL). `dev` is the public API of the dev stack (cloud
# docs/release/dev-env.md). `alpha` (0.2.1, issue #665) is the alpha stack's public API: the issuer and resource its
# builder door publishes (https://alpha.fidune.ai/v1/builder/.well-known/oauth-authorization-server and
# .../oauth-protected-resource, read 2026-12-23; cloud api.yaml sets them from the execute-api URL, never a custom
# domain, builder-wire §1), recorded in cloud docs/runbooks/builder-clients.md. A `None` here would refuse the env.
ENVS: dict[str, str | None] = {
    "dev": "https://wbro4j0hhk.execute-api.us-east-1.amazonaws.com/dev",
    "alpha": "https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha",
}
#: The env a command uses when `--env` is not given and no login names one (credentials.json `default`): alpha, while
#: only alpha takes creators (UX review 2026-12-28). An explicit `--env` always wins.
DEFAULT_CREATOR_ENV = "alpha"
#: A Builder made without an env: the same plane (AG-10; it was `dev` until 2026-12-27, where no creator's Space is).
DEFAULT_ENV = DEFAULT_CREATOR_ENV
#: How each env is named on screen ("Uploading to: alpha (test)").
ENV_LABELS = {"alpha": "alpha (test)", "dev": "dev (development)", "local": "local (this computer)"}
#: Where the owner approves a code in the app. One string: when the one-tap "Approve a builder" row on the Your Space
#: page ships (w7-loading), this becomes "Your Space > Approve a builder". Shown after "Fidune > ".
APPROVE_ROUTE = "Library > Spaces > Your Space > ... > Edit your Space > Connected builders > Approve a builder"
#: Where the owner finds a draft in the app (then the draft, Preview, Publish). Shown after "In Fidune: ".
DRAFTS_ROUTE = "Library > Spaces > Your Space > ... > Edit your Space > Drafts"
#: A device code that runs out unapproved is replaced by a new one this many times, then login stops (exit 3).
MAX_NEW_CODES = 3
LOCAL_ENV = "local"
LOCAL_BASE_VAR = "FIDUNE_AGENTS_LOCAL_BASE"
_LOCAL_BASE = re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})(/[A-Za-z0-9_-]{1,32})?")
# One upload part: space-wire §10 / creator-wire §8 `PART` = 736 KiB. The hosted pipeline requires
# parts = max(1, ceil(bytes / PART)) with every part but the last exactly PART, and the builder door caps a part at
# 768 KiB and a body at 1 MiB; 736 KiB keeps one part per call under that body with its JSON around it.
PART = 753_664
MAX_PARTS = 8                        # builder-wire upload_draft `parts` maximum, per file (a 4 MiB file is 6 parts)
MAX_FILES = hosted.MAX_FILES + 1     # builder-wire: a bundle is <= 201 files, hosted.json included (`files` maxItems)
MAX_CALL_FILES = 200                 # entries this client packs into one continue call (<= MAX_FILES; vectors push-v1)
MAX_BODY = 1024 * 1024               # builder-wire §7: an MCP request body is at most 1 MiB
MAX_NOTE = 200                       # builder-wire upload_draft `note` = hosted_begin's: <= 200 characters
MAX_RESPONSE = 4 * 1024 * 1024
MAX_CRED_FILE = 64 * 1024
TIMEOUT = 30                         # per socket operation (connect, one read)
DEADLINE = 120                       # one whole request: connect, send, every read of the answer
POLL_TRANSIENT = 3                   # device poll: consecutive network / 5xx failures tolerated
POLL_MAX_INTERVAL = 60
ROUNDS = 3                           # upload rounds while the server still names files it needs
RPC_BAD_ARGUMENTS = -32602           # builder-wire §7.2: unknown tool or bad arguments (a v1.3 door and `parts`)
_PART_NO = re.compile(r"0|[1-9][0-9]{0,2}")  # builder-wire v1.4 `path#<part>`: decimal, no leading zeros
# need_parts refusals (exit 4); push-v2 vectors name them `malformed`, `undeclared`, `no_part`
NEED_MALFORMED = "the server's list of needed files is malformed"
NEED_UNDECLARED = "the server asked for a file that was not declared (resume from the folder the draft was pushed from)"
NEED_NO_PART = "the server asked for a part that does not exist"
ACCESS = re.compile(r"fba_[A-Za-z0-9_-]{43}")   # = the WAF rule `builder-mcp-bearer` (builder-wire §10)
REFRESH = re.compile(r"fbr_[A-Za-z0-9_-]{43}")
DEVICE_CODE = re.compile(r"fbd_[A-Za-z0-9_-]{43}")
USER_CODE = re.compile(r"[0-9A-Z]{4}-[0-9A-Z]{4}")
DRAFT = re.compile(r"[A-Za-z0-9_-]{8,64}")       # mcp.ts DRAFT (space-wire: 32 lowercase hex)
DIGEST = re.compile(r"[0-9a-f]{64}")
# get_review_status states (builder-wire §7.1, space-wire §10): still uploading, being checked, finished, gone.
UPLOADING = ("open",)
CHECKED = ("ready", "submitted", "published")
CRED_FORMAT = "fidune.credentials.v1"
EXIT_OK, EXIT_CHECKS, EXIT_USAGE, EXIT_AUTH, EXIT_REFUSED = 0, 1, 2, 3, 4
# The stored login no longer works: its grant expired (30 days) or was revoked on the device, or the refresh token was
# reused (which ends the grant). 3 stays for "never signed in here" and a login that was declined or timed out.
EXIT_AUTH_EXPIRED = 5


def env_label(env: str) -> str:
    return ENV_LABELS.get(env, env)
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
    """A refusal with its exit code (0 ok, 1 checks failed, 2 usage/IO, 3 auth, 4 server refused, 5 the stored login
    expired or was revoked). `transient` marks
    a failure to reach the server (network, TLS, a broken or slow answer) that may pass when tried again."""

    def __init__(self, code: int, message: str, lines: list[str] | None = None, transient: bool = False,
                 rpc: int | None = None):
        super().__init__(message)
        self.code, self.message, self.lines, self.transient = code, message, list(lines or []), transient
        self.rpc = rpc  # the JSON-RPC error code of a protocol refusal, else None


def shown(v: Any, limit: int = 120) -> str:
    """Server text for the terminal: no control, bidi, line/paragraph separator, BOM or escape characters (Unicode
    letters stay), cut to `limit`."""
    out = []
    for c in str(v):
        o = ord(c)
        if o < 0x20 or 0x7F <= o < 0xA0 or 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069 \
                or o in (0x200E, 0x200F, 0x061C, 0x2028, 0x2029, 0xFEFF):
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
    cookies, bounded answers: at most MAX_RESPONSE bytes, `timeout` per socket operation and `deadline` for the whole
    request (a server that drips its answer cannot hold the CLI). `request` returns (status, headers, body bytes);
    every failure to get an answer raises RemoteError 2, `transient`."""

    def __init__(self, local: bool = False, timeout: float = TIMEOUT, deadline: float = DEADLINE,
                 clock: Callable[[], float] | None = None):
        handlers: list = [_NoRedirect()]
        if local:
            handlers.append(urllib.request.ProxyHandler({}))  # loopback never goes through a proxy
        handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self.opener = urllib.request.build_opener(*handlers)
        self.timeout, self.deadline = timeout, deadline
        self.clock = clock or time.monotonic
        self.agent = f"fidune-agents/{__version__} (cli)"

    def _read(self, stream: Any, until: float) -> bytes:
        """Read up to MAX_RESPONSE + 1 bytes, one buffer at a time (`read1` returns what has arrived instead of
        waiting for a full buffer), and stop at the deadline."""
        read = getattr(stream, "read1", None) or stream.read
        out = bytearray()
        while len(out) <= MAX_RESPONSE:
            if self.clock() > until:
                raise TimeoutError(f"no complete answer within {self.deadline:g} s")
            chunk = read(min(65536, MAX_RESPONSE + 1 - len(out)))
            if not chunk:
                left = getattr(stream, "length", None)  # http.client: bytes the Content-Length still promises
                if isinstance(left, int) and left > 0:
                    raise http.client.IncompleteRead(bytes(out), left)
                break
            out += chunk
        return bytes(out[:MAX_RESPONSE])

    def request(self, method: str, url: str, body: bytes | None = None,
                headers: dict | None = None) -> tuple[int, dict, bytes]:
        h = {"User-Agent": self.agent, "Accept": "application/json", **(headers or {})}
        req = urllib.request.Request(url, data=body, method=method, headers=h)
        until = self.clock() + self.deadline
        try:
            try:
                with self.opener.open(req, timeout=max(0.001, min(self.timeout, until - self.clock()))) as r:
                    return r.status, {k.lower(): v for k, v in r.headers.items()}, self._read(r, until)
            except urllib.error.HTTPError as e:
                with e:
                    data = self._read(e, until) if e.fp is not None else b""
                    return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, data
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            reason = getattr(e, "reason", None) or e
            raise RemoteError(EXIT_USAGE, f"could not reach {urllib.parse.urlsplit(url).netloc}: "
                                          f"{shown(reason, 160) or type(e).__name__}", transient=True)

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
    """XDG: `$XDG_CONFIG_HOME/fidune` when it is an absolute path (a relative one is ignored, as the XDG spec says),
    else `~/.config/fidune`."""
    environ = os.environ if environ is None else environ
    root = environ.get("XDG_CONFIG_HOME") or ""
    if not os.path.isabs(root):
        root = str(Path.home() / ".config")
    return Path(root) / "fidune"


_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)  # a FIFO planted at the path must not block the open


class Credentials:
    """`<config>/fidune/credentials.json`: {"format", "envs": {env: {base, refresh_token, space, space_name}},
    "default"?: the env of the last login, used when a command has no `--env`}.
    Written atomically with mode 0600 in a 0700 folder; refused when others can read it (as ssh refuses a key).
    Read through one descriptor opened without following a link, checked with fstat (no check-then-open race).
    Read-modify-write (and a whole refresh, `Builder.refresh`) runs under an exclusive `flock` on the sibling
    `credentials.json.lock`, so two runs at once do not lose a rotated token. Every IO failure is RemoteError 2."""

    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "credentials.json"
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self._depth = 0
        self._lock_fd: int | None = None

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        """An exclusive lock for this file, re-entrant within the process (flock locks per open file, so a second
        open here would wait on ourselves)."""
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        fd = None
        if fcntl is not None:
            try:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | _O_NOFOLLOW | _O_CLOEXEC, 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError as e:
                if fd is not None:
                    os.close(fd)
                raise RemoteError(EXIT_USAGE, f"cannot lock {self.lock_path} ({_os_reason(e)})")
        self._depth, self._lock_fd = 1, fd
        try:
            yield
        finally:
            self._depth, self._lock_fd = 0, None
            if fd is not None:
                os.close(fd)  # closing the descriptor releases the lock

    def _read(self) -> bytes | None:
        """The file's bytes, or None when there is none. Refuses a link, a non-file, a file others can read and one
        another user owns, all checked on the open descriptor."""
        try:
            fd = os.open(self.path, os.O_RDONLY | _O_NOFOLLOW | _O_CLOEXEC | _O_NONBLOCK)
        except FileNotFoundError:
            return None
        except OSError as e:
            if e.errno == errno.ELOOP:
                raise RemoteError(EXIT_USAGE, f"{self.path} is not a plain file")
            raise RemoteError(EXIT_USAGE, f"cannot read {self.path} ({_os_reason(e)})")
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise RemoteError(EXIT_USAGE, f"{self.path} is not a plain file")
            if os.name == "posix":
                if st.st_mode & 0o077:
                    raise RemoteError(EXIT_USAGE, f"{self.path} can be read by other users; run `chmod 600 {self.path}` "
                                                  "(or `fidune-agents logout` and log in again)")
                if hasattr(os, "getuid") and st.st_uid != os.getuid():
                    raise RemoteError(EXIT_USAGE, f"{self.path} belongs to another user")
            chunks, size = [], 0
            while size <= MAX_CRED_FILE:
                b = os.read(fd, 65536)
                if not b:
                    break
                chunks.append(b)
                size += len(b)
            if size > MAX_CRED_FILE:
                raise RemoteError(EXIT_USAGE, f"{self.path} is not a fidune credentials file (too large)")
            return b"".join(chunks)
        except OSError as e:
            raise RemoteError(EXIT_USAGE, f"cannot read {self.path} ({_os_reason(e)})")
        finally:
            os.close(fd)

    def load(self) -> dict:
        raw = self._read()
        if raw is None:
            return {"format": CRED_FORMAT, "envs": {}}
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as e:
            raise RemoteError(EXIT_USAGE, f"{self.path} is unreadable ({type(e).__name__}); "
                                          "delete it and run `fidune-agents login`")
        if not isinstance(doc, dict) or doc.get("format") != CRED_FORMAT or not isinstance(doc.get("envs"), dict):
            raise RemoteError(EXIT_USAGE, f"{self.path} is not a fidune credentials file")
        return doc

    def default_env(self) -> str | None:
        """The env of the last login (`default`), while its login is still stored; else None."""
        doc = self.load()
        env = doc.get("default")
        if isinstance(env, str) and env in doc["envs"] and self.get(env) is not None:
            return env
        return None

    def remember(self, env: str) -> None:
        """Make `env` the default for commands run without `--env` (the last login's)."""
        with self.locked():
            doc = self.load()
            if env not in doc["envs"] or doc.get("default") == env:
                return
            doc["default"] = env
            try:
                self._write(doc)
            except OSError as e:
                raise RemoteError(EXIT_USAGE, f"cannot write {self.path} ({_os_reason(e)})")

    def get(self, env: str) -> dict | None:
        e = self.load()["envs"].get(env)
        if not isinstance(e, dict) or not isinstance(e.get("refresh_token"), str) or not REFRESH.fullmatch(e["refresh_token"]):
            return None
        return e

    def put(self, env: str, entry: dict | None, only_if: str | None = None) -> bool:
        """Set (or, with None, remove) one environment's entry under the lock. `only_if`: remove only while the
        stored refresh token is still that one (another run may have stored a newer one). True when it changed."""
        with self.locked():
            doc = self.load()
            if entry is None:
                cur = doc["envs"].get(env)
                if cur is None:
                    return False
                if only_if is not None and (not isinstance(cur, dict) or cur.get("refresh_token") != only_if):
                    return False
                doc["envs"].pop(env)
            else:
                doc["envs"][env] = entry
            try:
                self._write(doc)
            except OSError as e:
                raise RemoteError(EXIT_USAGE, f"cannot write {self.path} ({_os_reason(e)})")
            return True

    def _write(self, doc: dict) -> None:
        folder = self.path.parent
        if not doc["envs"]:
            self.path.unlink(missing_ok=True)  # nothing left: no rewrite (also works on a full disk)
            _fsync_dir(folder)
            return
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
        _fsync_dir(folder)


def _fsync_dir(folder: Path) -> None:
    """Make a rename or unlink in `folder` durable (POSIX; a no-op where a folder cannot be opened)."""
    if os.name != "posix":
        return
    try:
        fd = os.open(folder, os.O_RDONLY | _O_CLOEXEC)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _os_reason(e: OSError) -> str:
    return shown(e.strerror or type(e).__name__, 60)


# ---------------------------------------------------------------- the upload plan (local, deterministic)


def upload_plan(folder: str | Path, template: bool | None = None, rules: int = 1) -> dict:
    """Read the bundle once, run the same checks as `validate` / `preview --check` (hosted.scan, plus place.js for a
    Fidune house template) and build what `upload_draft` sends (`plan_of`). The bytes uploaded are the bytes checked.
    Raises RemoteError 1 with the problems when a check fails, 2 when the folder is not a hosted bundle.
    `template`: True sends only experience.json (a template experience) even when hosted.json is there too, False
    only the hosted bundle; None (default) takes hosted.json when present (push_flow.py asks the person first).
    `rules`: the plane's rule set (`Builder.rule_set`), 1 when unknown; a template experience is checked alike."""
    folder = Path(folder)
    if not folder.is_dir():
        raise RemoteError(EXIT_USAGE, f"{folder} is not a folder")
    if template is False and not (folder / hosted.MANIFEST).is_file():
        raise RemoteError(EXIT_USAGE, f"{folder} has no {hosted.MANIFEST}")
    if template is True or not (folder / hosted.MANIFEST).is_file():
        exp = folder / hosted.EXPERIENCE
        if exp.is_file() and not exp.is_symlink():
            # SBA-10 (builder-wire v1.5, spec/push.md "Experience drafts"): a template experience for a personal Space;
            # only experience.json is read and sent, whatever else the folder holds.
            try:
                with exp.open("rb") as f:
                    raw = f.read(hosted.MAX_EXPERIENCE + 1)  # bounded: one byte over is enough to refuse bundle.size
            except OSError:
                raise RemoteError(EXIT_USAGE, f"{exp} could not be read as a plain file") from None
            return plan_of({hosted.EXPERIENCE: raw})
        raise RemoteError(EXIT_USAGE, f"{folder} has no {hosted.MANIFEST} or {hosted.EXPERIENCE}: `push` uploads hosted "
                                      "bundles (a game, a tool or a house; spec/hosted.md) and template experiences for a "
                                      "personal Space (spec/push.md). Agent packages go through the portal")
    return plan_of(hosted.read_dir(folder), rules=rules)


def check_push_args(note: str | None, resume: str | None) -> None:
    """`--note` and `--resume` as the wire takes them, before any request (exit 2)."""
    if resume is not None:
        if not DRAFT.fullmatch(resume):
            raise RemoteError(EXIT_USAGE, "a draft id is 8..64 of A-Z a-z 0-9 _ -")
        if note is not None:
            raise RemoteError(EXIT_USAGE, "--note goes with a new draft only (a continue call carries no note)")
    if note is not None and (len(note) > MAX_NOTE or any(ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0 for c in note)):
        raise RemoteError(EXIT_USAGE, f"--note is at most {MAX_NOTE} characters, without control characters")


def plan_of(files: dict, rules: int = 1) -> dict:
    """{path: bytes} (hosted.json included) -> {declare, parts, digest, manifest, bytes, rules}: `declare` lists every
    file `{path, sha, bytes}` sorted by path (bytewise), `parts` cuts each file at PART (spec/push.md; vectors push-v1).
    `rules` 2 (a plane on rule set 2): a hosted bundle is checked with hosted-v2, and its digest is the release
    manifest's with `rules: 2`, which the plane signs into it (space-wire v1.118 §10.14). A template experience is
    never marked."""
    v2 = rules == 2 and hosted.MANIFEST in files
    result = hosted.scan(files, rules=2) if v2 else hosted.scan(files)
    if isinstance(files.get("place.js"), bytes) and result.manifest and result.manifest.get("kind") == "house":
        from .houses import place_problems
        extra = [hosted.printable(x) for x in place_problems(files["place.js"])]
        if extra:
            result.problems.extend(x for x in extra if x not in result.problems)
            result.digest = None
    if result.problems or result.digest is None or result.manifest is None:
        raise RemoteError(EXIT_CHECKS, "the bundle fails its checks; nothing was uploaded",
                          result.problems or [f"[SPC-08.manifest] {hosted.MANIFEST}: unusable"])
    data = {p: b for p, b in files.items() if isinstance(b, bytes)}
    order = sorted(data, key=lambda s: s.encode("utf-8"))
    declare = [{"path": p, "sha": hashlib.sha256(data[p]).hexdigest(), "bytes": len(data[p])} for p in order]
    digest = hosted.digest_of({**result.manifest, "rules": 2}) if v2 else result.digest
    return {"declare": declare, "parts": {p: split(data[p]) for p in order}, "digest": digest,
            "manifest": result.manifest, "bytes": sum(len(b) for b in data.values()), "rules": 2 if v2 else 1}


def split(b: bytes) -> list[bytes]:
    """parts = max(1, ceil(len / PART)); every part but the last is exactly PART bytes (creator-wire §8)."""
    n = max(1, math.ceil(len(b) / PART))
    return [b[i * PART:(i + 1) * PART] for i in range(n)]


def rpc_body(rpc_id: int, name: str, args: dict) -> bytes:
    """The exact bytes of one tools/call request (modern era: the version also in `_meta`)."""
    body = {"jsonrpc": "2.0", "id": rpc_id, "method": "tools/call",
            "params": {"name": name, "arguments": args, "_meta": {"io.modelcontextprotocol/protocolVersion": MCP_VERSION}}}
    return json.dumps(body, separators=(",", ":")).encode()


def call_raw_cap(max_body: int = MAX_BODY, files: int = MAX_CALL_FILES) -> int:
    """The most raw part bytes one continue call may carry so its body stays <= `max_body` in the worst case: the
    envelope with a 64-character draft id, a 13-digit request id and `parts: true` (builder-wire v1.4), `files`
    entries each with a MAX_PATH path and
    two-digit part numbers (paths are ASCII, hosted.py `_PATH`: no JSON escaping), and base64 padding on every entry
    (b64(n) = 4 * ceil(n / 3) <= (4n + 8) / 3)."""
    envelope = len(rpc_body(10 ** 12, "upload_draft", {"draft": "d" * 64, "files": [], "parts": True}))
    entry = len(json.dumps({"path": "p" * hosted.MAX_PATH, "b64": "", "part": 10, "parts": 10},
                           separators=(",", ":"))) + 1  # + the comma between entries
    return (3 * (max_body - envelope - files * entry) - 8 * files) // 4


# One call's raw bytes: PART (one whole part must fit a call alone; the vectors' `call_raw_bytes`), and never more
# than the worst-case cap (tests/test_cli_push.py builds that worst case and encodes it).
CALL_RAW = min(PART, call_raw_cap())


def need_parts(parts: dict[str, list[bytes]], need: Any) -> dict[str, list[int]]:
    """The server's `need` as {path: [part, ...]}, paths sorted bytewise, parts ascending, duplicates dropped.
    builder-wire v1.4 §7.1: an entry is a declared `path` (every part of that file) or `path#<part>` (one 0-based
    part, decimal without leading zeros; bundle paths never hold `#`, so the last `#` splits it). A bare path and
    parts of the same file mean the whole file. An entry naming no declared file, or a part outside the file's
    `0 <= part < len(parts[path])`, is RemoteError 4: nothing outside the planned folder is read or sent."""
    if not isinstance(need, list):
        raise RemoteError(EXIT_REFUSED, NEED_MALFORMED)
    want: dict[str, set[int]] = {}
    for e in need:
        if not isinstance(e, str):
            raise RemoteError(EXIT_REFUSED, NEED_MALFORMED)
        if e in parts:
            want.setdefault(e, set()).update(range(len(parts[e])))
            continue
        path, hash_, no = e.rpartition("#")
        if not hash_ or path not in parts:
            raise RemoteError(EXIT_REFUSED, NEED_UNDECLARED)
        if not _PART_NO.fullmatch(no) or int(no) >= len(parts[path]):
            raise RemoteError(EXIT_REFUSED, f"{NEED_NO_PART} ({shown(e, 180)}: {len(parts[path])} part(s))")
        want.setdefault(path, set()).add(int(no))
    return {p: sorted(want[p]) for p in sorted(want, key=lambda s: s.encode("utf-8"))}


def batches(parts: dict[str, list[bytes]], need: list[str]) -> list[list[dict]]:
    """The continue calls for what the server still needs (`need_parts`: whole files and, builder-wire v1.4, single
    parts): in path then part order, packed so one call carries at most CALL_RAW raw bytes (one body <= 1 MiB,
    `call_raw_cap`) and at most MAX_CALL_FILES entries."""
    out: list[list[dict]] = []
    cur: list[dict] = []
    size = 0
    for path, wanted in need_parts(parts, need).items():
        chunks = parts[path]
        for i in wanted:
            c = chunks[i]
            if cur and (size + len(c) > CALL_RAW or len(cur) >= MAX_CALL_FILES):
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

    def __init__(self, env: str | None = DEFAULT_ENV, http: Http | None = None, creds: Credentials | None = None,
                 out: Callable[[str], None] = print, sleep: Callable[[float], None] | None = None,
                 clock: Callable[[], float] | None = None, environ: dict | None = None):
        """`env` None (no `--env` on the command line): the last login's env, else DEFAULT_CREATOR_ENV."""
        self.creds = creds or Credentials()
        if env is None:
            env = self.creds.default_env() or DEFAULT_CREATOR_ENV
        self.env = env
        self.base = base_for(env, environ)
        self.issuer = f"{self.base}/v1/builder"
        self.resource = f"{self.issuer}/mcp"
        self.http = http or Http(local=env == LOCAL_ENV)
        self.out, self.sleep, self.clock = out, sleep or time.sleep, clock or time.monotonic
        self.access: str | None = None
        self._refresh_mem: str | None = None  # a rotated refresh token the file would not take (see refresh)
        self._rpc_id = 0
        # builder-wire v1.4 per-part `need` (`parts: true`): None until a door answers a call that carried it, then
        # True; False once a v1.3 door refused the argument (JSON-RPC -32602), so whole files are needed and sent.
        self.per_part: bool | None = None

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

    def _device_code(self) -> tuple[str, str, int, int]:
        """A new device code: (device_code, user_code, expires_in, interval), each checked."""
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
        interval = min(interval, POLL_MAX_INTERVAL) if isinstance(interval, int) and not isinstance(interval, bool) \
            and interval >= 1 else 5
        return code, user, expires, interval

    def _poll(self, code: str, expires: int, interval: int) -> tuple[str, str] | None:
        """Poll the token endpoint for one device code: (access, refresh) once approved, None when the code ran out
        (its time passed or `expired_token`). Declined, refused and server failures raise."""
        deadline = self.clock() + expires
        failures = 0  # consecutive transient failures (network, 5xx): POLL_TRANSIENT are tolerated
        while True:
            self.sleep(interval)
            if self.clock() > deadline + interval:
                return None
            try:
                status, _, doc = self.http.form(f"{self.issuer}/oauth/token", {
                    "grant_type": DEVICE_GRANT, "device_code": code, "client_id": CLIENT_ID, "resource": self.resource})
            except RemoteError as e:
                if not e.transient or failures >= POLL_TRANSIENT:
                    raise
                failures += 1
                continue
            if status == 200:
                return self._token_answer(doc)
            err = doc.get("error") if isinstance(doc, dict) else None
            if status >= 500 and err is None:
                if failures >= POLL_TRANSIENT:
                    raise RemoteError(EXIT_REFUSED, f"the token endpoint answered {status}; try `fidune-agents login` "
                                                    "again later")
                failures += 1
                continue
            failures = 0
            if err == "authorization_pending":
                continue
            if err == "slow_down" or status == 429:  # a gateway throttle means the same: poll slower
                interval = min(interval + 5, POLL_MAX_INTERVAL)
                continue
            if err == "access_denied":
                raise RemoteError(EXIT_AUTH, "the owner declined on their device; nothing was connected")
            if err == "expired_token":
                return None
            if status >= 500:
                raise RemoteError(EXIT_REFUSED, f"the token endpoint answered {status}; try `fidune-agents login` again later")
            raise RemoteError(EXIT_AUTH, f"login refused ({shown(err or status, 40)}); run `fidune-agents login` again")

    def login(self) -> dict:
        """RFC 8628: device authorization, the code shown, polling until the owner approves on their device. A code
        that runs out unapproved is replaced by a new one, MAX_NEW_CODES times; then exit 3. Keeps the refresh token
        (0600), then names the Space the owner picked (list_space) and makes this env the default. An earlier login is
        revoked."""
        self.metadata()
        self.out(f"Signing in to: {env_label(self.env)}")
        for n in range(MAX_NEW_CODES + 1):
            code, user, expires, interval = self._device_code()
            if n == 0:
                self.out(f"On your device: Fidune > {APPROVE_ROUTE}, and type")
            else:
                self.out(f"The code ran out before it was approved. A new code ({n} of {MAX_NEW_CODES}); type this one "
                         "instead:")
            self.out("")
            self.out(f"    {user}")
            self.out("")
            if n == 0:
                self.out(f"{CLIENT_NAME} ({CLIENT_ID}) asks to put drafts into one of your Spaces. It cannot publish, "
                         "delete, change")
                self.out("who sees your Space or set prices. Only approve a code you started just now.")
            self.out(f"Waiting for the approval (works for {max(1, expires // 60)} min; a new code appears if it runs "
                     "out; Ctrl-C stops)...")
            got = self._poll(code, expires, interval)
            if got is not None:
                access, refresh = got
                break
        else:
            raise RemoteError(EXIT_AUTH, f"the code expired {MAX_NEW_CODES + 1} times before it was approved (a new "
                                         "code each time); run `fidune-agents login` again")
        old = self.creds.get(self.env)
        self.access = access
        try:
            self._store(refresh, {})
        except RemoteError:
            self.access = None
            self._revoke(refresh)  # best effort: a grant whose token could not be kept ends now
            raise
        space = self.tool("list_space", {})
        entry = self._store(refresh, {"space": shown(space.get("id", ""), 80), "space_name": shown(space.get("name", ""), 80)})
        self.creds.remember(self.env)
        if old and old.get("refresh_token") != refresh:
            self._revoke(old["refresh_token"])  # best effort: the earlier grant ends
        self.out(f"Connected to the Space \"{entry['space_name']}\" ({entry['space']}) in {self.env}, drafts only.")
        self.out("Revoke it any time on your device (Connected builders) or with `fidune-agents logout`.")
        return entry

    def _store(self, refresh: str, extra: dict) -> dict:
        with self.creds.locked():
            cur = self.creds.get(self.env) or {}
            entry = {"base": self.base, "refresh_token": refresh,
                     "space": extra.get("space", cur.get("space", "")),
                     "space_name": extra.get("space_name", cur.get("space_name", ""))}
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
        token is used. The whole read-refresh-write holds the credentials lock, so a second run at the same time waits
        and then uses the rotated token instead of replaying the spent one (a reuse revokes the grant).

        - A lost answer (network failure, 5xx) is retried once at once: within builder-wire §3's 30 s grace the
          same refresh token gets the same pair again.
        - A rotated token the file will not take (disk full, permissions) is written once more; failing that, it is
          kept in memory for the rest of this run, the spent stored token is removed if possible (presented after
          the 30 s grace it would revoke the grant), and one line says to log in again.
        - A dead grant (`invalid_grant` / `invalid_client`: revoked, expired, reused) removes the stored login, but
          only while it still holds the token this run sent; exit 5 (EXIT_AUTH_EXPIRED)."""
        with self.creds.locked():
            sent = self._refresh_mem or self._stored()["refresh_token"]
            form = {"grant_type": "refresh_token", "refresh_token": sent, "client_id": CLIENT_ID,
                    "resource": self.resource}
            for attempt in (0, 1):
                try:
                    status, _, doc = self.http.form(f"{self.issuer}/oauth/token", form)
                except RemoteError as e:
                    if not e.transient or attempt:
                        raise
                    self.sleep(1)
                    continue
                if status >= 500 and not attempt:
                    self.sleep(1)
                    continue
                break
            if status == 200:
                access, refresh = self._token_answer(doc)
                self._keep(refresh, sent)
                self.access = access
                return
            err = doc.get("error") if isinstance(doc, dict) else None
            if err in ("invalid_grant", "invalid_client"):
                self._refresh_mem = None
                stored = self.creds.get(self.env)
                if stored is not None and stored.get("refresh_token") != sent:
                    # Another run already rotated the login: the stored one is newer and still works.
                    raise RemoteError(EXIT_AUTH, "this run's token was spent by another run at the same time; run it "
                                                 "again (the stored login is newer)")
                self.creds.put(self.env, None, only_if=sent)
                raise RemoteError(EXIT_AUTH_EXPIRED, "the approval has expired or was revoked on the device; run "
                                                     f"`fidune-agents login --env {self.env}` again")
            if status >= 500 or status == 429:
                raise RemoteError(EXIT_REFUSED, f"the token endpoint answered {status}; try again later")
            raise RemoteError(EXIT_AUTH, f"refresh refused ({shown(err or status, 40)}); run `fidune-agents login` again")

    def _keep(self, refresh: str, spent: str) -> None:
        """Save the rotated refresh token (two tries); else keep it in memory for this run (see refresh)."""
        why = ""
        for _ in range(2):
            try:
                self._store(refresh, {})
                self._refresh_mem = None
                return
            except RemoteError as e:
                why = e.message
        self._refresh_mem = refresh
        try:
            self.creds.put(self.env, None, only_if=spent)
        except RemoteError:
            pass
        self.out(f"warning: could not save the login ({shown(why, 120)}); this run continues, then run "
                 f"`fidune-agents login --env {self.env}` again")

    def _revoke(self, token: str) -> bool:
        try:
            status, _, _ = self.http.form(f"{self.issuer}/oauth/revoke",
                                          {"token": token, "token_type_hint": "refresh_token", "client_id": CLIENT_ID})
        except RemoteError:
            return False
        return status == 200

    def logout(self) -> bool:
        """RFC 7009 revocation (ends the whole grant), then the stored token is deleted whatever the answer. False
        when the server could not be told (a warning; the exit is still 0: this computer holds no token any more)."""
        e = self.creds.get(self.env)
        if e is None:
            self.out(f"Not logged in to {self.env}.")
            return True
        ok = self._revoke(e["refresh_token"])
        self.creds.put(self.env, None)
        if ok:
            self.out(f"Logged out of {self.env}: the grant is revoked and the stored token deleted.")
        else:
            self.out(f"warning: the stored token for {self.env} is deleted, but the server could not be told. Revoke the "
                     "grant on your device: Space > Connected builders.")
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
                raise RemoteError(EXIT_AUTH_EXPIRED, "the approval has expired or was revoked on the device; run "
                                                     f"`fidune-agents login --env {self.env}` again")
        if status in (502, 503, 504):  # the gateway's busy answers (builder-wire §10.1): one more try
            self.sleep(1)
            status, headers, doc = self._post_tool(name, args)
        if status == 429:
            wait = shown(headers.get("retry-after", "60"), 8)
            raise RemoteError(EXIT_REFUSED, f"too many calls for this grant; wait {wait} s and run it again")
        if status == 404 and not (isinstance(doc, dict) and "error" in doc):
            raise RemoteError(EXIT_REFUSED, f"the builder door is not on in {self.env} (404)")
        if not isinstance(doc, dict):
            raise RemoteError(EXIT_REFUSED, f"the builder endpoint answered {status} without JSON")
        if "error" in doc:
            err = doc["error"] if isinstance(doc["error"], dict) else {}
            code = err.get("code")
            raise RemoteError(EXIT_REFUSED, f"{name} refused: JSON-RPC {shown(code, 12)} "
                                            f"{shown(err.get('message', ''), 80)}",
                              rpc=code if type(code) is int else None)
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

    def tool_parts(self, name: str, args: dict) -> dict:
        """`upload_draft` / `get_review_status` with `parts: true` (builder-wire v1.4: `need` per part). A door that
        refuses the argument as bad arguments (JSON-RPC -32602, a v1.3 door's `additionalProperties: false`) before
        it ever took it is asked again without it, and this session stays on whole files (v1.3 answers, byte for
        byte); such a refusal does nothing (builder-wire §7.2), so the call is not done twice."""
        if self.per_part is not False:
            try:
                r = self.tool(name, {**args, "parts": True})
            except RemoteError as e:
                if e.rpc != RPC_BAD_ARGUMENTS or self.per_part is True:
                    raise
                self.per_part = False
            else:
                self.per_part = True
                return r
        return self.tool(name, args)

    def _post_tool(self, name: str, args: dict) -> tuple[int, dict, Any]:
        """One tools/call. A JSON-RPC answer must carry this request's `id` (an error about an unparsable request
        may carry null, JSON-RPC 2.0 §5)."""
        self._rpc_id += 1
        rid = self._rpc_id
        if not self.access or not ACCESS.fullmatch(self.access):
            raise RemoteError(EXIT_AUTH, "no access token; run `fidune-agents login` again")
        status, headers, data = self.http.request("POST", self.resource, rpc_body(rid, name, args), {
            "Content-Type": "application/json", "Accept": "application/json", "MCP-Protocol-Version": MCP_VERSION,
            "Mcp-Method": "tools/call", "Mcp-Name": name, "Authorization": f"Bearer {self.access}"})
        doc = _json(data)
        if isinstance(doc, dict) and ("result" in doc or "error" in doc):
            got = doc.get("id")
            if not (type(got) is int and got == rid) and not ("result" not in doc and got is None):
                raise RemoteError(EXIT_REFUSED, f"{name}: the answer is for another request (JSON-RPC id)")
        return status, headers, doc

    # ------------------------------------------------------------ push and drafts

    def space(self, want: str | None = None) -> dict:
        s = self.tool("list_space", {})
        if want is not None and s.get("id") != want:
            raise RemoteError(EXIT_AUTH, f"this login is for the Space \"{shown(s.get('name', ''), 60)}\" "
                                         f"({shown(s.get('id', ''), 64)}), not {shown(want, 64)}; run `fidune-agents login` "
                                         "and approve it for that Space")
        return s

    def rule_set(self) -> int:
        """The rule set the plane checks with: `list_space` `rules`, 1 or 2. 1 when this env has no
        login, the plane does not say (an older plane), says something else, or cannot be asked. An approval that
        expired or was revoked is not "cannot be asked": that RemoteError (3 or 5) goes to the caller."""
        if self.creds.get(self.env) is None:
            return 1
        try:
            r = self.tool("list_space", {}).get("rules")
        except RemoteError as e:
            if e.code in (EXIT_AUTH, EXIT_AUTH_EXPIRED):
                raise
            return 1
        return r if type(r) is int and r in (1, 2) else 1

    def push(self, folder: str | Path, note: str | None = None, submit: bool = False, space: str | None = None,
             resume: str | None = None, plan: dict | None = None, hint: bool = True) -> dict:
        """Upload `folder` as a draft. `plan` is upload_plan(folder) already made and shown by the caller
        (push_flow.py: the bytes uploaded are the bytes it checked); without it the folder is read and checked here.
        `hint` False: the caller says where the draft is in the app (push_flow.py), so the generic line is left out."""
        check_push_args(note, resume)
        shown_plan = plan is not None
        # Local checks first: nothing is sent for a failing bundle. push_flow.py (the CLI) makes the plan with the
        # plane's rule set (rule_set); this fallback checks with hosted-v1.
        plan = plan or upload_plan(folder)
        if len(plan["declare"]) > MAX_FILES:  # hosted.scan already refuses this; the wire's own bound, kept explicit
            raise RemoteError(EXIT_CHECKS, f"a bundle is at most {MAX_FILES} files, {hosted.MANIFEST} included")
        m = plan["manifest"]
        if not shown_plan:
            self.out(f"Checked locally: {m['kind']} '{shown(m['title'], 60)}'  files={len(plan['declare'])}  "
                     f"bytes={plan['bytes']}  digest={plan['digest']}  age={m['age']}+")
        if space is not None:
            self.space(space)
        if resume is not None:
            draft = resume
            r = self.tool_parts("get_review_status", {"draft": draft})
            if r.get("draft") != draft:
                raise RemoteError(EXIT_REFUSED, "get_review_status answered another draft")
            state = r.get("state")
            want = need_parts(plan["parts"], r.get("need") or [])  # bounds-checked before anything is sent
            self.out(f"Draft {draft}: {shown(state, 20)}, the server still needs {len(want)} file(s), "
                     f"{sum(len(v) for v in want.values())} part(s)")
            if state == "discarded":
                raise RemoteError(EXIT_REFUSED, f"the draft {draft} was discarded; run `fidune-agents push {shlex.quote(str(folder))}` "
                                                "for a new draft")
            if state == "checking":
                raise RemoteError(EXIT_REFUSED, f"the server is checking the draft {draft} now; see "
                                                f"`fidune-agents drafts {draft}` in a minute")
            if state in UPLOADING and not r.get("need"):
                # Every file is held (by sha, perhaps from another draft) but the check never ran (the call that
                # would have run it stopped). A continue call that writes nothing runs it: one file the server
                # holds, whole (a held file's part is answered `have` before any byte is counted, space-wire §10).
                one = min((f for f in plan["declare"] if f["bytes"] <= PART), key=lambda f: f["bytes"], default=None)
                if one is None:
                    raise RemoteError(EXIT_REFUSED, f"the draft {draft} is open with nothing needed; push again")
                r = {**r, "need": [one["path"]]}
        else:
            begin: dict = {"files": plan["declare"]}
            if note:
                begin["note"] = note
            r = self.tool_parts("upload_draft", begin)
            draft = r.get("draft")
            if not isinstance(draft, str) or not DRAFT.fullmatch(draft):
                raise RemoteError(EXIT_REFUSED, "upload_draft answered without a draft id")
        sent = 0
        if resume is None or r.get("state") in UPLOADING:
            r, sent = self._upload_needed(draft, plan, r, folder)
        return self._conclude(draft, plan, r, sent, submit, resumed=resume is not None, hint=hint)

    def _upload_needed(self, draft: str, plan: dict, r: dict, folder: str | Path) -> tuple[dict, int]:
        """Continue calls for what the server `need`s, up to ROUNDS rounds. A v1.4 door (`parts: true`) names the
        parts of a partly held file (`path#<n>`, always with its last part, which assembles it), so only those are
        sent; a bare path, and every entry of a v1.3 door, is the whole file (the store keeps the last copy of each
        part). Every packed call is sent, even when an earlier one made the draft whole (files of the same bytes,
        held once by sha): such a call writes nothing and answers the draft."""
        sent = 0
        try:
            for _ in range(ROUNDS):
                need = r.get("need") or []
                if not need:
                    break
                for batch in batches(plan["parts"], need):  # need_parts: declared files and existing parts only
                    r = self.tool_parts("upload_draft", {"draft": draft, "files": batch})
                    if r.get("draft") != draft:
                        raise RemoteError(EXIT_REFUSED, "upload_draft answered another draft")
                    sent += len(batch)
                if r.get("state") not in UPLOADING:
                    break
            if r.get("need"):
                raise RemoteError(EXIT_REFUSED, f"the server still needs {len(r['need'])} file(s) or part(s) after "
                                                f"{ROUNDS} rounds")
        except (RemoteError, KeyboardInterrupt) as e:
            base = e if isinstance(e, RemoteError) else RemoteError(EXIT_USAGE, "stopped")
            raise RemoteError(base.code, f"{base.message}. The upload stopped: {stopped_draft(draft, folder)}",
                              base.lines)
        return r, sent

    def _conclude(self, draft: str, plan: dict, r: dict, sent: int, submit: bool, resumed: bool, hint: bool = True) -> dict:
        """The checked draft: a `failed` one prints the server's problems (exit 1); a checked one must carry this
        folder's digest (else exit 4: do not publish) before any submit."""
        state, digest = r.get("state"), r.get("digest")
        self.out(f"Draft {draft}: {shown(state, 20)}  ({sent} part(s) sent; files the server already had were not)")
        if state == "failed":
            lines = [f"[{shown(p.get('rule'), 40)}] {shown(p.get('path'), 160)}" for p in (r.get("problems") or [])
                     if isinstance(p, dict)]
            raise RemoteError(EXIT_CHECKS, f"the server's check refused the draft {draft} (SBA-06: it re-runs every "
                                           "check); fix the bundle and push again", lines)
        if state != "ready" and not (resumed and state in CHECKED):
            raise RemoteError(EXIT_REFUSED, f"the draft {draft} is {shown(state, 20)}, not ready")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise RemoteError(EXIT_REFUSED, f"the draft {draft} is {shown(state, 20)} without a digest")
        self.out(f"Server digest {digest}")
        if digest != plan["digest"]:
            why = ("this folder changed since the draft began, or the server checks with another version of the "
                   "format" if resumed else "the server checks with another version of the format")
            raise RemoteError(EXIT_REFUSED, f"the server's digest differs from the local one ({plan['digest']}): {why}. "
                                            "Do not publish this draft; update fidune-agents and push again")
        if state == "published":
            self.out("This draft is already published; nothing to submit.")
            return {"draft": draft, "state": state, "digest": digest}
        if submit:
            s = self.tool("submit_draft", {"draft": draft})
            state = s.get("state")
            self.out(f"Submitted for your review: {shown(state, 20)} (not published)")
        if hint:
            self.out("Open Fidune on your device to preview the draft and publish it. Nothing was published.")
        return {"draft": draft, "state": state, "digest": digest}

    def drafts(self, draft: str | None = None, space: str | None = None) -> dict:
        if draft is not None:
            if not DRAFT.fullmatch(draft):
                raise RemoteError(EXIT_USAGE, "a draft id is 8..64 of A-Z a-z 0-9 _ -")
            if space is not None:
                self.space(space)
            r = self.tool("get_review_status", {"draft": draft})
            self.out(f"Draft {shown(r.get('draft'), 64)}: {shown(r.get('state'), 20)}  digest={shown(r.get('digest') or '-', 64)}")
            need = r.get("need")
            if r.get("state") in UPLOADING and isinstance(need, list) and need:
                self.out(f"  the upload stopped; the server still needs {len(need)} file(s): finish it with "
                         f"`fidune-agents push <folder> --resume {shown(r.get('draft'), 64)}`")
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


def stopped_draft(draft: str, folder: str | Path = "<folder>") -> str:
    """What to say about a draft left open by a stopped upload (the builder door never deletes, SBA-03)."""
    return (f"the draft {draft} stays open and counts toward the open-draft limit. Finish it with "
            f"`fidune-agents push {shlex.quote(str(folder))} --resume {draft}` (only the files, or parts of files, the server still needs are sent), or "
            f"push again for a new draft. To remove {draft}, discard it in "
            "Fidune on your device; else it is deleted after 30 days")


def _when(v: Any) -> str:
    """ms since the epoch (builder-wire times) as ISO 8601 UTC; anything else as it is."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e14:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(v / 1000))
    return str(v)
