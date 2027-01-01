"""Local preview of a hosted bundle with the player's CSP and a mock Fidune host (spec/space-sdk.md, SBA-02).

    python3 -m fidune_agents preview <bundle-dir> [--port 8787] [--frame-port N] [--device se|pro-max]
                                     [--experience <entry>] [--space <space>] [--anyway]

Two stdlib HTTP servers on 127.0.0.1 only (two origins, like the player's `fidune-host://player/` and
`fidune-exp://<release>/`):
  host   :port      GET /  the host page (preview_host.html), /__host.js, /__mock.js;  POST /__log, /__csp
  frame  :port+1    GET /<path> for every file in the release manifest, with the player CSP; nothing else
`hosted.scan` runs first; a failing bundle is not served unless --anyway. Each refused SDK message (the host page
posts it) and each CSP violation (the frame's report-uri) is printed with its rule. No network, no telemetry.
"""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from . import hosted, paths

PLAYER_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
              "media-src 'self' blob:; font-src 'self'; connect-src 'none'; frame-ancestors <host>; "
              "form-action 'none'; base-uri 'none'")
# hosted-v2 (B159, SPC-56): the player's CSP once the app lane gives it `connect-src 'self' blob: data:` (a game reads
# its own level, model and data files; every other address stays closed). `preview --rules 2` serves this one.
PLAYER_CSP_V2 = PLAYER_CSP.replace("connect-src 'none'", "connect-src 'self' blob: data:")
#: The vendored engines: a clone's fidune_agents/engines/<name>-<version>/files/<sha256> (named by hash, so no folder
#: name git leaves out, such as build/ or dist/). An installed kit has only their hashes, fidune_agents/engines.json, so
#: its preview serves no named engine and the game shows what fails.
_CLONE = paths.in_clone()
ENGINES_ROOT = Path(__file__).resolve().parent / "engines" if _CLONE is not None else None
HOST_CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-src <frame>; "
            "base-uri 'none'; form-action 'none'")
DEVICES = ("se", "pro-max")
MAX_POST = 16 * 1024
MAX_PLAY_POST = 256 * 1024  # a template experience's /__play body: 200 moves of the longest strings, with JSON
HERE = Path(__file__).resolve().parent
# What a CSP violation means, as the upload rule that names it (SBA-02: the same rule locally and on the server).
DIRECTIVE_RULE = {"connect-src": "SPC-27.network", "script-src": "SPC-08.remote", "script-src-elem": "SPC-08.remote",
                  "script-src-attr": "SPC-09.inline", "worker-src": "SPC-08.worker", "form-action": "SPC-08.remote",
                  "frame-src": "SPC-08.remote", "child-src": "SPC-08.remote", "base-uri": "SPC-08.remote"}
DEFAULT_SERVICES = {"local": ["share", "progress", "checkin"],
                    "ranked": ["attempts", "rankings", "share", "progress", "checkin"],
                    "friend_challenge": ["attempts", "rankings", "share", "progress", "checkin"]}


def _safe(v, limit: int) -> str:
    """A value for the terminal: printable ASCII only (no escape sequences), cut to `limit`."""
    return "".join(c if " " <= c <= "~" else "?" for c in str(v))[:limit]


def player_csp(host_origin: str, rules: int = 1) -> str:
    return (PLAYER_CSP_V2 if rules == 2 else PLAYER_CSP).replace("<host>", host_origin)


def engine_files(manifest: dict) -> dict[str, tuple[bytes, str]]:
    """hosted-v2: the files of the engines the release names, at the paths the player serves them (from ENGINES_ROOT,
    each checked against engines.json; a missing or changed file is left out, so the game shows what fails)."""
    out: dict[str, tuple[bytes, str]] = {}
    if ENGINES_ROOT is None:
        return out
    for eid in manifest.get("engines", ()):
        e = hosted.ENGINE_IDS.get(eid)
        if e is None:
            continue
        for f in e["files"]:
            src = ENGINES_ROOT / f"{e['name']}-{e['version']}" / "files" / f["sha256"]
            try:
                b = src.read_bytes()
            except OSError:
                continue
            if hashlib.sha256(b).hexdigest() == f["sha256"]:
                out[hosted.engine_path(e, f["path"])] = (b, "text/javascript")
    return out


PROBE = "__probe.js"


def with_probe(html: bytes, host_origin: str) -> bytes:
    """The entry with preview_probe.js first in its <head> (preview --try only)."""
    tag = f'<script src="{PROBE}" data-host="{host_origin}"></script>'.encode()
    low = html.lower()
    i = low.find(b"<head")
    if i >= 0:
        j = html.find(b">", i)
        if j >= 0:
            return html[:j + 1] + tag + html[j + 1:]
    return tag + html


def csp_rule(report: dict) -> str:
    r = report.get("csp-report", report) if isinstance(report, dict) else {}
    r = r if isinstance(r, dict) else {}
    directive = str(r.get("effective-directive") or r.get("violated-directive") or "").split(" ")[0]
    blocked = str(r.get("blocked-uri", ""))
    if directive.startswith("script-src") and blocked in ("inline", "eval"):
        return "SPC-27.eval" if blocked == "eval" else "SPC-09.inline"
    return DIRECTIVE_RULE.get(directive, "SPC-08.remote")


def is_template_experience(path: str | Path) -> bool:
    """A folder with an experience.json and no hosted.json (or that file itself): a template experience, previewed
    by experience_preview.py. A hosted bundle always has hosted.json."""
    p = Path(path)
    if p.is_dir():
        return (p / hosted.EXPERIENCE).is_file() and not (p / hosted.MANIFEST).exists()
    return p.name == hosted.EXPERIENCE and p.is_file()


class Preview:
    """The two servers and what they serve. `start()` runs them in threads; `stop()` shuts them down."""

    def __init__(self, bundle: str | Path, port: int = 8787, frame_port: int | None = None, device: str = "se",
                 experience: str | Path | None = None, space: str | Path | None = None, anyway: bool = False,
                 out: Callable[[str], None] = print, today: str | None = None, rules: int = 1, probe: bool = False):
        self.out = out
        self.rules = rules
        self.probe = probe
        self.hints: list[str] = []
        self.template: dict | None = None  # a template experience's manifest (experience_preview.py), else None
        self.today = today
        if is_template_experience(bundle):
            from . import experience_preview as xp
            doc, tm, problems, scanned = xp.read(bundle)
            self.problems = problems
            if problems and not anyway:
                raise PreviewRefused(problems)
            if not tm:
                raise PreviewRefused(problems or [f"[SPK-02.json] {hosted.EXPERIENCE} is not JSON"])
            self.template = tm
            self.digest = scanned.digest or hashlib.sha256(doc).hexdigest()
            self.manifest = {"kind": "template experience", "title": tm.get("name", tm.get("id", "?")),
                             "profile": xp.profile(tm), "files": [{"path": hosted.EXPERIENCE}]}
            cfg = {**xp.config(tm), "device": device, "seed": int(self.digest[:8], 16)}
            self.files = {xp.SCRIPT: (xp.script(), "text/javascript")}
        else:
            raw = hosted.read_dir(bundle)  # read once: the bytes served are the bytes scanned (review L3)
            result = hosted.scan(raw, rules=rules)
            self.problems = result.problems
            self.hints = result.hints
            if result.manifest is None or (result.problems and not anyway):
                raise PreviewRefused(result.problems)
            m = result.manifest
            for note in hosted.frame_notes(raw):
                out(f"note  {note}")
            self.files = {f["path"]: (raw[f["path"]], f["type"]) for f in m["files"]}
            if rules == 2:
                self.files.update(engine_files(m))
            self.manifest = m
            self.digest = result.digest or hashlib.sha256(hosted.canonical(m)).hexdigest()
            cfg = {"profile": m["profile"], "kind": m["kind"], "entry": m["entry"], "device": device,
                   "services": list(DEFAULT_SERVICES[m["profile"]]) if m["kind"] != "house" else [],
                   "index": None, "agents": None, "options": 0, "seed": int(self.digest[:8], 16)}
        if experience and self.template is None:
            from . import package
            entry = package.load(experience).manifest
            for p in hosted.entry_problems(entry, m, self.digest):
                out(f"note  {p}")
            if rules == 2:
                for h in hosted.entry_hints(entry, result.calls):
                    out(f"hint  {h}")
            cfg["services"] = list(entry.get("services", []))
            options = entry.get("content", {}).get("options")
            cfg["options"] = len(options) if isinstance(options, list) else 0
        if space:
            from . import package
            sm = package.load(space).manifest
            cfg["index"], cfg["agents"] = list(sm.get("experiences", [])), list(sm.get("agents", []))
        self.cfg = cfg
        self.host_server = _BoundedServer(("127.0.0.1", port), self._host_handler())
        self.host_origin = f"http://127.0.0.1:{self.host_server.server_address[1]}"
        hport = self.host_server.server_address[1]
        fport = frame_port if frame_port is not None else (hport + 1 if port and hport < 65535 else 0)
        self.frame_server = _BoundedServer(("127.0.0.1", fport), self._frame_handler())
        self.frame_origin = f"http://127.0.0.1:{self.frame_server.server_address[1]}"
        cfg["frameOrigin"] = self.frame_origin
        if self.template is not None:  # the frame's page names the host origin it answers, so it is built now
            from . import experience_preview as xp
            self.files[xp.PAGE] = (xp.page(self.host_origin, cfg["services"]), "text/html")
        self.csp = player_csp(self.host_origin, rules) + f"; report-uri {self.host_origin}/__csp"
        if probe and self.template is None:
            entry = self.manifest["entry"]
            data, ctype = self.files[entry]
            self.files[entry] = (with_probe(data, self.host_origin), ctype)
            self.files[PROBE] = ((HERE / "preview_probe.js").read_bytes(), "text/javascript")
            cfg["probe"] = True
        self.threads: list[threading.Thread] = []

    # ---------------------------------------------------------------- frame origin: the bundle's files only

    def _frame_handler(self):
        preview = self

        class Frame(BaseHTTPRequestHandler):
            timeout = SOCKET_TIMEOUT

            def log_message(self, fmt, *args):
                pass

            def _serve(self, body: bool) -> None:
                if not preview.host_ok(self.headers.get("Host"), preview.frame_origin):
                    return self._plain(421, b"wrong host\n", body)
                path = self.path.split("?", 1)[0].split("#", 1)[0].lstrip("/")
                hit = preview.files.get(path)
                if hit is None:
                    data = b"not in the release manifest\n"
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                else:
                    data, ctype = hit
                    self.send_response(200)
                    text = ctype.startswith("text/") or ctype == "application/json"
                    self.send_header("Content-Type", ctype + ("; charset=utf-8" if text else ""))
                self.send_header("Content-Security-Policy", preview.csp)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if body:
                    self.wfile.write(data)

            def _plain(self, code: int, data: bytes, body: bool) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if body:
                    self.wfile.write(data)

            def do_GET(self):
                self._serve(True)

            def do_HEAD(self):
                self._serve(False)

        return Frame

    # ---------------------------------------------------------------- host origin: Fidune's page and the log

    def _host_page(self) -> bytes:
        page = (HERE / "preview_host.html").read_text(encoding="utf-8")
        # Every <, > and & as a JSON escape: the config can never end its <script> element (review L5).
        cfg = json.dumps(self.cfg, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e") \
            .replace("&", "\\u0026")
        return page.replace("__CONFIG__", cfg).encode("utf-8")

    def _host_handler(self):
        preview = self
        static = {"/__host.js": "preview_host.js", "/__mock.js": "preview_mock.js"}

        class Host(BaseHTTPRequestHandler):
            timeout = SOCKET_TIMEOUT

            def log_message(self, fmt, *args):
                pass

            def _send(self, code: int, data: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", HOST_CSP.replace("<frame>", preview.frame_origin))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if not preview.host_ok(self.headers.get("Host"), preview.host_origin):
                    return self._send(421, b"wrong host\n", "text/plain; charset=utf-8")
                path = self.path.split("?", 1)[0]
                if path == "/":
                    return self._send(200, preview._host_page(), "text/html; charset=utf-8")
                if path in static:
                    return self._send(200, (HERE / static[path]).read_bytes(), "text/javascript; charset=utf-8")
                self._send(404, b"not found\n", "text/plain; charset=utf-8")

            def do_POST(self):
                if not preview.host_ok(self.headers.get("Host"), preview.host_origin):
                    return self._send(421, b"wrong host\n", "text/plain; charset=utf-8")
                origin = self.headers.get("Origin")
                # Review L5: the exact Origin. The host page posts its log; the frame's CSP reports come from the frame
                # (sandbox allow-scripts allow-same-origin keeps its origin; it is another port, so not the host's).
                # /__play (a template experience only) is posted by the host page, like its log.
                allowed = preview.host_origin if self.path in ("/__log", "/__play") else preview.frame_origin
                if origin != allowed:
                    return self._send(403, b"wrong origin\n", "text/plain; charset=utf-8")
                if self.headers.get("Transfer-Encoding"):
                    return self._send(411, b"length required\n", "text/plain; charset=utf-8")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                limit = MAX_PLAY_POST if self.path == "/__play" else MAX_POST
                if not 0 <= n <= limit:
                    return self._send(413, b"too large\n", "text/plain; charset=utf-8")
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    return self._send(400, b"not JSON\n", "text/plain; charset=utf-8")
                if self.path == "/__play":
                    if preview.template is None:
                        return self._send(404, b"not found\n", "text/plain; charset=utf-8")
                    from . import experience_preview as xp
                    answer = xp.handle_play(preview.template, body, today=preview.today)
                    if "error" in answer:
                        preview.out(f"REFUSED  play  {_safe(answer['error'], 20)}  {_safe(answer['message'], 120)}")
                    else:
                        for ev in answer["events"]:
                            if ev.get("type") == "ignored":
                                preview.out(f"note  a move or rule was ignored: {_safe(ev.get('reason'), 20)}")
                    return self._send(200, json.dumps(answer).encode("utf-8"), "application/json")
                if self.path == "/__log" and isinstance(body, dict) and "probe" in body:
                    preview.out(f"TRY  {_safe(body.get('probe'), 20)}  {_safe(body.get('text'), 200)}")
                elif self.path == "/__log" and isinstance(body, dict):
                    preview.out(f"REFUSED  {_safe(body.get('op'), 40)}  {_safe(body.get('err'), 20)}  "
                                f"{_safe(body.get('rule') or '', 30)}")
                elif self.path == "/__csp":
                    r = body.get("csp-report", body) if isinstance(body, dict) else {}
                    r = r if isinstance(r, dict) else {}
                    directive = _safe(r.get("effective-directive") or r.get("violated-directive") or "?", 40)
                    preview.out(f"BLOCKED  {csp_rule(body)}  {directive}  {_safe(r.get('blocked-uri', ''), 80)}")
                else:
                    return self._send(404, b"not found\n", "text/plain; charset=utf-8")
                self._send(204, b"", "text/plain; charset=utf-8")

        return Host

    @staticmethod
    def host_ok(host: str | None, origin: str) -> bool:
        """The Host header names this server (127.0.0.1 or localhost and its port): a page elsewhere cannot reach
        it by DNS rebinding."""
        port = origin.rsplit(":", 1)[1]
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def start(self) -> None:
        for server in (self.host_server, self.frame_server):
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            self.threads.append(t)

    def stop(self) -> None:
        for server in (self.host_server, self.frame_server):
            server.shutdown()
            server.server_close()


SOCKET_TIMEOUT = 10   # seconds a connection may sit idle (review L5)
MAX_CONNECTIONS = 16  # requests served at once per server; more wait in the accept queue


class _BoundedServer(ThreadingHTTPServer):
    """A thread per request, at most MAX_CONNECTIONS at once (review L5: a bounded pool)."""
    daemon_threads = True

    def __init__(self, *a, **kw):
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(*a, **kw)

    def process_request(self, request, client_address):
        self._slots.acquire()
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


# sha256 of sdk/fidune-space.js, SDK v1 (tag space-sdk-v1); starters and templates carry this exact copy.
SDK_V1_SHA256 = "6a8bd8d1ce396c4d2aaafdaa3af2109d712c191c0b2e1c63e5d84235689909e2"


def check(bundle: str | Path, experience: str | Path | None = None,
          space: str | Path | None = None, rules: int = 1) -> tuple[hosted.Result, list[str], list[str]]:
    """What `preview` checks before it serves, without serving (`preview --check`, the skill's check.sh): the hosted
    scan, a Fidune house template's place.js, the experience entry against this release (SPC-08.release) and, with a
    Space, that the entry and every placed item are in its experiences. Returns (scan result, problems, notes)."""
    from . import houses, package
    if is_template_experience(bundle):
        from . import experience_preview as xp
        r = xp.read(bundle)[3]
        return r, list(r.problems), ["a template experience: preview draws it with the reference player and the mock host; "
                             "the device's look differs"]
    files = hosted.read_dir(bundle)
    r = hosted.scan(files, rules=rules)
    problems = list(r.problems)
    notes: list[str] = hosted.frame_notes(files)

    def add(line: str) -> None:
        line = hosted.printable(line)
        if line not in problems:
            problems.append(line)
    m = r.manifest
    items: list[dict] = []
    place = files.get("place.js")
    if m and m.get("kind") == "house" and isinstance(place, bytes):
        for line in houses.place_problems(place):
            add(line)
        try:
            text = place.decode("utf-8")
            items = json.loads(text[len(houses.PREFIX):-len(houses.SUFFIX)]).get("items", [])
        except (UnicodeDecodeError, ValueError, AttributeError):
            items = []
    sdk = files.get("fidune-space.js")
    if isinstance(sdk, bytes) and hashlib.sha256(sdk).hexdigest() != SDK_V1_SHA256:
        notes.append("fidune-space.js is not the SDK v1 file (sdk/fidune-space.js); copy it again unchanged")
    digest = r.digest
    entry_id = None
    if experience is not None:
        try:
            entry = package.load(experience).manifest
        except package.PackageError as e:
            for err in e.errors:
                add(f"[entry] {err}")
            entry = None
        if entry is not None:
            entry_id = entry.get("id")
            if m is not None and digest is not None:
                for line in hosted.entry_problems(entry, m, digest):
                    add(line)
            if m is not None and rules == 2:
                r.hints.extend(h for h in hosted.entry_hints(entry, r.calls) if h not in r.hints)
    if space is not None:
        try:
            sm = package.load(space).manifest
        except package.PackageError as e:
            for err in e.errors:
                add(f"[space] {err}")
            sm = None
        if sm is not None:
            listed = sm.get("experiences", [])
            if entry_id is not None and entry_id not in listed:
                notes.append(f"the Space does not list {entry_id} in its experiences yet")
            for it in items if isinstance(items, list) else []:
                exp = it.get("experience") if isinstance(it, dict) else None
                if isinstance(exp, str) and exp not in listed:
                    add(f"[SPC-24.place] place.js: {exp} is not one of the Space's experiences (open_experience would fail)")
    return r, problems, notes


def run_check(args) -> int:
    r, problems, notes = check(args.bundle, experience=args.experience, space=args.space,
                               rules=getattr(args, "rules", 1))
    m = r.manifest
    if m:
        print(f"PREVIEW CHECK  {m['kind']} '{m['title']}'  profile={m['profile']}  files={len(m['files'])}  "
              f"digest={r.digest or '-'}")
    else:
        print("PREVIEW CHECK  (hosted.json unusable)")
    for line in problems:
        print("  - " + line)
    for line in notes:
        print("  note " + line)
    for line in r.hints:
        print("  hint " + line)
    print("PREVIEW CHECK FAILED" if problems else "PREVIEW CHECK OK (nothing served, nothing sent)")
    return 1 if problems else 0


# ---------------------------------------------------------------- preview --try (B159, SPC-57)

BROWSER_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
BROWSER_PATHS = ("/opt/google/chrome/chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Chromium.app/Contents/MacOS/Chromium")


def find_browser() -> str | None:
    """Chrome or Chromium for --try: FIDUNE_TEST_BROWSER, then the usual names and places."""
    import os
    import shutil
    env = os.environ.get("FIDUNE_TEST_BROWSER")
    if env:
        return env if Path(env).is_file() else shutil.which(env)
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return next((p for p in BROWSER_PATHS if Path(p).is_file()), None)


def trial(bundle: str | Path, browser: str, experience: str | Path | None = None, space: str | Path | None = None,
          rules: int = 1, seconds: int = 5) -> tuple[Preview, list[str]]:
    """Opens the bundle in a headless browser under the preview's player CSP and mock host for `seconds` (virtual
    time), with preview_probe.js first. Returns the preview and what it printed: TRY (an error, a dead button),
    REFUSED (an SDK call the phone refuses), BLOCKED (a CSP violation). Raises PreviewRefused like preview."""
    import subprocess
    import tempfile
    lines: list[str] = []
    lock = threading.Lock()

    def out(line: str) -> None:
        with lock:
            lines.append(line)
    p = Preview(bundle, port=0, frame_port=0, experience=experience, space=space, out=out, rules=rules, probe=True)
    p.start()
    try:
        with tempfile.TemporaryDirectory(prefix="fidune-try-") as profile:
            subprocess.run([browser, "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-gpu",
                            "--disable-extensions", "--disable-background-networking", "--disable-sync",
                            "--disable-component-update", f"--user-data-dir={profile}",
                            f"--virtual-time-budget={seconds * 1000}", "--dump-dom", p.host_origin + "/"],
                           capture_output=True, timeout=seconds + 90, check=False)
    finally:
        p.stop()
    with lock:
        return p, list(lines)


def run_try(args) -> int:
    browser = find_browser()
    if browser is None:
        print("preview --try needs Chrome or Chromium (or FIDUNE_TEST_BROWSER=<path>); nothing was run")
        return 2
    try:
        p, lines = trial(args.bundle, browser, experience=args.experience, space=args.space,
                         rules=getattr(args, "rules", 1), seconds=getattr(args, "seconds", 5) or 5)
    except PreviewRefused as e:
        print("Not tried: the bundle fails its checks.")
        for line in e.problems or ["[SPC-08.manifest] hosted.json is unusable"]:
            print("  - " + line)
        return 1
    m = p.manifest
    print(f"TRY  {m['kind']} '{m['title']}' in a desktop engine under the player's rules (rules v{p.rules})")
    found = [x for x in lines if x.startswith(("TRY ", "REFUSED ", "BLOCKED "))]
    for line in lines:
        print("  " + line)
    for h in p.hints:
        print("  hint " + h)
    print(f"TRY FOUND {len(found)} thing(s) that will not work on the phone" if found else
          "TRY OK: no error, no dead button, no refused call while it ran (a phone may still differ)")
    return 1 if found else 0


class PreviewRefused(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("the bundle fails its checks")
        self.problems = problems


def run(args) -> int:
    try:
        p = Preview(args.bundle, port=args.port, frame_port=args.frame_port, device=args.device,
                    experience=args.experience, space=args.space, anyway=args.anyway,
                    today=getattr(args, "today", None), rules=getattr(args, "rules", 1))
    except PreviewRefused as e:
        print("Not served: the bundle fails its checks (preview --anyway serves it to see the CSP at work).")
        for line in e.problems or ["[SPC-08.manifest] hosted.json is unusable"]:
            print("  - " + line)
        return 1
    for line in p.problems:
        print("  - " + line)
    m = p.manifest
    print(f"Preview  {m['kind']} '{m['title']}'  profile={m['profile']}  files={len(m['files'])}")
    print(f"  open {p.host_origin}/   (bundle origin {p.frame_origin}; 127.0.0.1 only; Ctrl-C stops)")
    print("  close to, not equal to, the device: same CSP string and messages, a desktop engine")
    print("  not copied here: the device makes no iframe, frame, frameset, object or embed (spec/hosted.md \"No frames\")")
    p.start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        p.stop()
    return 0
