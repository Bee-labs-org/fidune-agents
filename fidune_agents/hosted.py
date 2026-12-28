"""Check an uploaded, finished browser bundle: `fidune.hosted.v1` (spec/hosted.md; BRD-STU SPC-08, SPC-24, SPC-27,
SBA-02, SBA-06, SBA-10; lead plan D-19, D-21, D-23, D-24).

    scan(files_or_dir) -> Result(manifest, digest, problems)

`files` is {path: bytes} (what an upload sends) or a folder. The bundle's own `hosted.json` holds the creator's
fields; the checker computes `files` [{path, sha256, bytes, type}] (sorted by path) and never trusts a list from the
upload. Release digest = sha256 of the canonical release manifest (sorted keys, "," ":" separators, UTF-8), so the
same files give the same digest whatever way they came in (SBA-08). `digest` is set only when `problems` is empty.

This is an early refusal that names the rule, locally and on the server (the cloud's `hosted-check.ts` twin replays
spec/vectors/hosted-v1.json). It is **not** the sandbox: the player's CSP and content rule list stop network at run
time (spec/space-sdk.md). Obfuscated code beats any scan. The checker never runs bundle code.

Port notes (spec/hosted.md "Port notes"): every text rule runs over the file's bytes read as Latin-1 (one character
per byte; JS `buffer.toString("latin1")`), every pattern is ASCII with explicit classes (no \\w \\s \\d \\b), so
Python `re` and JavaScript `RegExp` (no `u` flag) match the same spans.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import expr, rules
from .schema import validate as schema_validate
from .surface import BIDI as _BIDI

FORMAT = "fidune.hosted.v1"
SPEC_VERSION = "hosted-v1"
MANIFEST = "hosted.json"
SPEC = Path(__file__).resolve().parent / "fidune-hosted-v1.schema.json"

# Limits (D-23; config defaults, founder confirms). Bytes.
MIB = 1024 * 1024
MAX_TOTAL = 10 * MIB
MAX_TOTAL_HOUSE = 15 * MIB
MAX_FILE = 4 * MIB
MAX_FILES = 200
MAX_MANIFEST = 16 * 1024
MAX_PATH = 160
MAX_DEPTH = 8
# Folder litter a desktop adds without asking; `scan(<folder>)` leaves these out (an upload never carries them).
OS_LITTER = (".DS_Store", "Thumbs.db", "desktop.ini")
# A path `read_dir` could not read (a socket, a FIFO, no permission): refused as SPC-08.path, never a crash (review L2).
UNREADABLE = object()

TEXT_TYPES = {"html": "text/html", "css": "text/css", "js": "text/javascript", "mjs": "text/javascript",
              "json": "application/json", "txt": "text/plain"}
BINARY_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
                "gif": "image/gif", "woff2": "font/woff2", "m4a": "audio/mp4", "mp3": "audio/mpeg"}
TYPES = {**TEXT_TYPES, **BINARY_TYPES}
REFUSED_AT_BASIC = {"svg": "SVG can carry script", "svgz": "SVG can carry script",
                    "wasm": "WebAssembly is opaque code (SPC-31)"}

KIND_TEMPLATE = {"game": "browser_game", "tool": "browser_tool", "house": "house"}
# The SDK methods a frame can call (spec/space-sdk.md); a house may call only these two (and listen with on/off).
SDK_METHODS = ("ready", "start", "finish", "best", "board", "save", "load", "join", "checkin", "vote", "share",
               "challenge", "openAgent", "openBooking", "openExperience")
SDK_OPS = ("ready", "start", "finish", "best", "board", "save", "load", "join", "checkin", "vote", "share",
           "challenge", "open_agent", "open_booking", "open_experience")
HOUSE_METHODS = ("ready", "openExperience", "on", "off")
HOUSE_OPS = ("ready", "open_experience")


@dataclass
class Result:
    manifest: dict | None              # the release manifest (with `files`), or None when hosted.json is unusable
    digest: str | None                 # sha256 hex of canonical(manifest), only when problems == []
    problems: list[str] = field(default_factory=list)  # "[RULE] path: message", in check order, no duplicates

    @property
    def rules(self) -> list[str]:
        return sorted({p[1:p.index("]")] for p in self.problems})

    @property
    def ok(self) -> bool:
        return not self.problems


def canonical(manifest: dict) -> bytes:
    """Canonical JSON bytes of a manifest (`canonical.py`: sorted keys by code point, "," ":" separators, UTF-8,
    integral numbers as integers, no NaN)."""
    from . import canonical as canon
    return canon.encode(manifest)


def digest_of(manifest: dict) -> str:
    return hashlib.sha256(canonical(manifest)).hexdigest()


# ---------------------------------------------------------------- reading a folder


def read_dir(root: str | Path) -> dict[str, bytes]:
    """Every regular file under `root` as {POSIX relative path: bytes}, OS litter left out. A symbolic link is never
    followed: it is kept as a path with no bytes (None) so `scan` refuses it. Memory is bounded: past the limits
    (a file over MAX_FILE, more than MAX_TOTAL_HOUSE in all, more than MAX_FILES + 1 files) only enough is read for
    `scan` to refuse with SPC-08.size, so a folder holding a dependency tree or a video is never read whole."""
    root = Path(root)
    out: dict[str, Any] = {}
    total = 0
    # os.walk, not rglob: the walk stops as soon as there are more files than any bundle may hold (review L4), so a
    # folder with a dependency tree is never listed whole. Sorted names keep the order deterministic.
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        dirnames.sort()
        for name in [d for d in dirnames if (here / d).is_symlink()]:
            dirnames.remove(name)
            out[(here / name).relative_to(root).as_posix()] = None  # a link to a folder: refused, never followed
        for name in sorted(filenames):
            if len(out) > MAX_FILES + 1:
                return out
            if name in OS_LITTER:
                continue
            p = here / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = None
                continue
            if not p.is_file():
                out[rel] = UNREADABLE  # a socket, a FIFO or a device: never opened
                continue
            budget = max(0, min(MAX_FILE + 1, MAX_TOTAL_HOUSE + 1 - total))
            try:
                with p.open("rb") as f:
                    out[rel] = f.read(budget)
            except OSError:
                out[rel] = UNREADABLE
                continue
            total += len(out[rel])
        if len(out) > MAX_FILES + 1:
            return out
    return out


# ---------------------------------------------------------------- manifest


def _load_schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _json_number(text: str) -> Any:
    """A number with a fraction or exponent: integral -> int (as every JavaScript parser reads 4.0), else float."""
    f = float(text)
    return int(f) if f.is_integer() and abs(f) <= 2 ** 53 else f


def _read_manifest(raw: bytes, problems: list[str]) -> dict | None:
    def bad(msg: str) -> None:
        problems.append(f"[SPC-08.manifest] {MANIFEST}: {msg}")
    if len(raw) > MAX_MANIFEST:
        bad(f"{len(raw)} bytes; at most {MAX_MANIFEST}")
        return None
    if raw.startswith(b"\xef\xbb\xbf"):  # the BOM's bytes EF BB BF, checked before decoding (port note)
        bad("a byte-order mark")
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        bad("not UTF-8")
        return None
    from .experience import _too_deep
    if _too_deep(text, 8) is not None:
        bad("JSON nested deeper than 8 levels")
        return None
    dups: list[str] = []

    def pairs(items: list) -> dict:
        d: dict = {}
        for k, v in items:
            if k in d:
                dups.append(k)
            d[k] = v
        return d
    try:
        m = json.loads(text, object_pairs_hook=pairs, parse_float=_json_number,
                       parse_constant=lambda c: float(c))
    except ValueError:
        bad("not JSON")
        return None
    if dups:
        bad(f"the key {dups[0]!r} appears twice in one object")
        return None
    if not isinstance(m, dict):
        bad("not a JSON object")
        return None
    if "files" in m:
        bad("'files' is computed by the checker from the bundle; leave it out")
        return None
    errors = schema_validate(m, _load_schema())
    for e in errors:
        bad(e)
    if errors:
        return None
    if m["level"] != "basic":
        problems.append(f"[SBA-10.level] {MANIFEST}: level '{m['level']}' is not open; upload at level 'basic' (D-24)")
    # Schema revision 3 (review 2026-12-20): bidi embeddings, overrides and isolates are refused in every string Fidune
    # shows, as surface.clean_text refuses them; the title is one (LRM, RLM and ALM stay allowed).
    if not expr.text_ok(m["title"]) or re.search(rules.CONTROL, m["title"]) or re.search(_BIDI, m["title"]):
        bad("the title holds a lone surrogate, a control or a bidi embedding, override or isolate character")
        return None
    if "perf" in m and m["kind"] != "house":
        bad("'perf' is for a house only")
    if m["kind"] in ("tool", "house") and m["profile"] != "local":
        problems.append(f"[SPC-11.profile] {MANIFEST}: a {m['kind']} is profile 'local' (only a game ranks)")
    return m


# ---------------------------------------------------------------- paths, types, sizes, signatures

_PATH = re.compile(r"[A-Za-z0-9._/-]+")


def path_problem(p: str) -> str | None:
    """Why `p` cannot be a bundle path, or None (SPC-08.path)."""
    if not isinstance(p, str) or not p:
        return "an empty path"
    if len(p) > MAX_PATH:
        return f"longer than {MAX_PATH} characters"
    if not _PATH.fullmatch(p):
        return "only A-Z a-z 0-9 . _ - and / (relative POSIX paths, no spaces, no %, no other script)"
    segs = p.split("/")
    if any(s == "" for s in segs):
        return "an empty segment (a leading or doubled '/')"
    if any(s.startswith(".") for s in segs):
        return "a segment starts with '.' (no '..', no hidden files)"
    if len(segs) > MAX_DEPTH:
        return f"more than {MAX_DEPTH} segments deep"
    return None


def extension(p: str) -> str:
    name = p.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[1] if "." in name else ""


def _signature_ok(ext: str, b: bytes) -> bool:
    if ext == "png":
        return b.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return b.startswith(b"\xff\xd8\xff")
    if ext == "gif":
        return b.startswith(b"GIF87a") or b.startswith(b"GIF89a")
    if ext == "webp":
        return len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP"
    if ext == "woff2":
        return b.startswith(b"wOF2")
    if ext == "mp3":
        return b.startswith(b"ID3") or (len(b) >= 2 and b[0] == 0xFF and (b[1] & 0xE0) == 0xE0)
    if ext == "m4a":
        return len(b) >= 8 and b[4:8] == b"ftyp"
    # text: strict UTF-8 (a byte-order mark is fine), no NUL
    if b"\x00" in b:
        return False
    try:
        b.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


# ---------------------------------------------------------------- text scans (Latin-1 view of the bytes)

ID = "A-Za-z0-9_$"
WS = "[ \\t\\r\\n\\f]"
SECRET_PATTERNS = [
    ("AWS access key id", re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])")),
    ("private key", re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY-----")),
    ("JSON Web Token", re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("API key (sk-)", re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}")),
    ("Stripe live key", re.compile(r"(?<![A-Za-z0-9_])[sr]k_live_[A-Za-z0-9]{16,}")),
    ("GitHub token", re.compile(r"(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36,}")),
    ("Slack token", re.compile(r"(?<![A-Za-z0-9_])xox[bpas]-[A-Za-z0-9-]{10,}")),
]
# A long base64-ish value right after a key/secret/token name: `apiKey = "…"`, "client_secret": "…".
SECRET_ASSIGN = re.compile(r"(?ia)(?:key|secret|token)[A-Za-z0-9_-]{0,20}[\"']?[ \t]{0,4}[:=][ \t]{0,4}[\"'`]?"
                           r"([A-Za-z0-9+/_=-]{40,})")


def _high_entropy(v: str) -> bool:
    """Integer-only test (no floating point, so every port agrees): ≥ 16 distinct characters with a digit, a lowercase
    and an uppercase letter."""
    return len(set(v)) >= 16 and bool(re.search("[0-9]", v)) and bool(re.search("[a-z]", v)) \
        and bool(re.search("[A-Z]", v))


def secret_hit(t: str) -> str | None:
    for name, pat in SECRET_PATTERNS:
        if pat.search(t):
            return name
    for m in SECRET_ASSIGN.finditer(t):
        if _high_entropy(m.group(1)):
            return "a long random value named key, secret or token"
    return None


# One left-to-right pass, each backslash taking what follows it: \uXXXX, \u{0…X} (≤ 6 digits after leading zeros),
# \xXX, the short escapes \b \t \n \v \f \r \0, and any other character as itself (`\/`, `htt\ps`, `\\`).
_JS_ESCAPES = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|u\{0*([0-9A-Fa-f]{1,6})\}|x([0-9A-Fa-f]{2})|([^\r\n]))")
_JS_SHORT = {"b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r", "0": "\x00"}


def js_unescape(t: str) -> str:
    """JS escapes that spell an ASCII character (`f\\u0065tch`, `"\\x66etch"`, `"\\/\\/host"`) as that character, for
    scanning only. An escape of a non-ASCII code point stays as written."""
    def sub(m: re.Match) -> str:
        if m.group(4) is not None:
            c = m.group(4)
            return _JS_SHORT.get(c, c)
        n = int(m.group(1) or m.group(2) or m.group(3), 16)
        return chr(n) if n < 0x80 else m.group(0)
    return _JS_ESCAPES.sub(sub, t)


def _w(word: str) -> str:
    return f"(?<![{ID}]){word}(?![{ID}])"


NETWORK = [re.compile(_w("fetch")), re.compile("XMLHttpRequest"), re.compile("WebSocket"),
           re.compile("EventSource"), re.compile("sendBeacon"), re.compile("RTCPeerConnection"),
           re.compile("WebTransport"), re.compile(f"navigator{WS}*\\.{WS}*connection(?![{ID}])")]
# `Function` and the timers also run a template literal: Function`code` and setTimeout`code` (review M1).
# WebAssembly compiles code from bytes; the player CSP has no 'wasm-unsafe-eval', which is the real boundary (M2).
EVAL = [re.compile(_w("eval")), re.compile(f"(?<![{ID}])Function{WS}*[(`]"),
        re.compile(f"(?<![{ID}])set(?:Timeout|Interval){WS}*(?:\\({WS}*[\"'`]|`)"),
        re.compile(f"(?<![{ID}])document{WS}*\\.{WS}*write(?:ln)?(?![{ID}])"), re.compile("WebAssembly")]
STORAGE = [re.compile("[Ii]ndexedDB"), re.compile("localStorage"), re.compile("sessionStorage"),
           re.compile(f"(?<![{ID}])document{WS}*\\.{WS}*cookie(?![{ID}])")]
SERVICE_WORKER = [re.compile("serviceWorker"), re.compile("importScripts")]
_LIT = "(?:\"([^\"\\\\\\n]*)\"|'([^'\\\\\\n]*)'|`([^`\\\\$]*)`)"
# A template literal right after Worker or import is a computed specifier (review M1): `[(`]`.
WORKER = re.compile(f"(?<![{ID}])(?:Shared)?Worker{WS}*(?:`|\\({WS}*(?:new{WS}+URL{WS}*\\({WS}*)?(?:{_LIT})?)")
IMPORT_FROM = re.compile(f"(?<![{ID}.])(?:from|import){WS}*{_LIT}")
IMPORT_CALL = re.compile(f"(?<![{ID}.])import{WS}*(?:`|\\({WS}*(?:{_LIT})?)")
# An absolute URL as the start of a JS string: "https://…", '//cdn…', `wss://…`.
JS_URL = re.compile(f"[\"'`]{WS}*(?:(?:https?|wss?|ftp):|[/\\\\]{{2}}[A-Za-z0-9])", re.I | re.A)
# Other schemes at the start of a JS string, as the HTML attribute check reads them (review M4): code or a document
# inline (data:, blob:, javascript:, vbscript:) is SPC-09.inline; a way out of the bundle (file:, about:, Fidune's own
# fidune: and fidune-exp: schemes) is SPC-08.remote. A data: URL of one of the bundle's own media types is fine.
JS_SCHEME = re.compile(f"[\"'`]{WS}*(data|blob|javascript|vbscript|file|about|fidune-exp|fidune):", re.I | re.A)
JS_DATA_MEDIA = re.compile(f"[\"'`]{WS}*data:(?:image/(?:png|jpeg|gif|webp)|audio/(?:mp4|mpeg)|font/woff2)[;,]",
                           re.I | re.A)
# Namespace names that are never fetched (createElementNS, setAttributeNS).
JS_URL_OK = re.compile(r"[\"'`]http://www\.w3\.org/(?:1999/xhtml|2000/svg|1998/Math/MathML|1999/xlink|"
                       r"XML/1998/namespace|2000/xmlns/)[\"'`]")
SDK_CALL = re.compile(f"(?<![{ID}])Fidune{WS}*\\.{WS}*([A-Za-z_$][{ID}]*)")
SDK_OP = re.compile(f"(?<![{ID}])[\"']?op[\"']?{WS}*:{WS}*[\"']([a-z_]+)[\"']")

_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):")


def url_kind(v: str) -> str:
    """How a URL in markup or CSS resolves: 'relative', 'data' (data: or blob:), 'script' (javascript:, vbscript:)
    or 'remote' (any other scheme, or a protocol-relative //host; a backslash counts as a slash, as browsers read
    it). Tabs and line breaks inside the value are dropped first, as browsers do."""
    v = re.sub("[\t\n\r]", "", v)
    v = re.sub("^[\x00-\x20]+", "", v)
    if re.match(r"[/\\]{2}", v):
        return "remote"
    m = _SCHEME.match(v)
    if not m:
        return "relative"
    scheme = m.group(1).lower()
    if scheme in ("data", "blob"):
        return "data"
    if scheme in ("javascript", "vbscript"):
        return "script"
    return "remote"


def _first(pats: list, t: str) -> re.Match | None:
    hits = [m for m in (p.search(t) for p in pats) if m]
    return min(hits, key=lambda m: m.start()) if hits else None


_JS_LINE_END = re.compile("[\r\n]")


def js_blank_comments(t: str) -> str:
    """`/* … */` and `// …` (to the line end, which stays) replaced by one space; an unclosed `/*` drops the rest. A
    linear scan, as css_strip_comments. It does not know strings or regular expressions: it only ever removes text,
    and the as-written view is scanned too (review M1)."""
    out, i, n = [], 0, len(t)
    while True:
        j = t.find("/", i)
        if j < 0 or j + 1 >= n:
            out.append(t[i:])
            return "".join(out)
        c = t[j + 1]
        if c == "*":
            out.append(t[i:j])
            k = t.find("*/", j + 2)
            if k < 0:
                return "".join(out)
            out.append(" ")
            i = k + 2
        elif c == "/":
            out.append(t[i:j])
            out.append(" ")
            e = _JS_LINE_END.search(t, j + 2)
            if not e:
                return "".join(out)
            i = e.start()
        else:
            out.append(t[i:j + 1])
            i = j + 1


SCRIPT_EXT = (".js", ".mjs")


def _url_path(u: str) -> str:
    """A relative URL's path as a browser resolves it: tabs and line breaks dropped, the query and fragment cut."""
    v = re.sub("[\t\n\r]", "", u).strip(" \t\n\r\f")
    return v.split("#", 1)[0].split("?", 1)[0]


def script_url_problem(u: str, exts: tuple = SCRIPT_EXT) -> bool:
    """H1: a relative URL loaded as a script (or, with exts=(".css",), a stylesheet) names a file of that type, so the
    host's exact Content-Type and nosniff (spec/hosted.md "Serving") make every other file fail to load as code."""
    return url_kind(u) == "relative" and not _url_path(u).endswith(exts)


def _module_specifier(lit: str) -> bool:
    """A module specifier that names a bundle file: ./x, ../x or /x. A bare specifier (`"lodash"`, or prose such as
    `"made from 'scratch'"`) never resolves: there is no import map (an inline one is SPC-09.inline)."""
    return lit.startswith(("./", "../", "/")) and not lit.startswith("//")


def js_problems(t: str, where: str, house: bool, inline: bool = False) -> list[str]:
    """SPC-27.network / .eval / .storage, SPC-08.worker / .remote, SPC-09.inline / .type and (house) SPC-24.sdk over JS
    text (`t` is the Latin-1 view). `inline` = a script or handler inside HTML (same rules). Read twice, as written and
    with comments blanked (`import/**/("//host")`, review M1); a problem in either reading counts, one per rule."""
    t = js_unescape(t)
    out: list[str] = []
    # A comment cannot split a string, so the string rules (JS_URL, JS_SCHEME) read only the as-written view: in the
    # blanked view a "//" inside a string ("http://www.w3.org/2000/svg") would look like a comment.
    for view, strings in ((t, True), (js_blank_comments(t), False)):
        for line in _js_view(view, where, house, strings):
            if not any(o.split("]")[0] == line.split("]")[0] for o in out):
                out.append(line)
    return out


def _js_view(t: str, where: str, house: bool, strings: bool) -> list[str]:
    out: list[str] = []
    for rule, pats, what in (("SPC-27.network", NETWORK, "network access (Basic has none; the SDK is the only way out)"),
                             ("SPC-27.eval", EVAL, "code made from text or bytes"),
                             ("SPC-27.storage", STORAGE, "browser storage (save progress through the SDK)")):
        m = _first(pats, t)
        if m:
            out.append(f"[{rule}] {where}: '{m.group(0)}': {what}")
    m = _first(SERVICE_WORKER, t)
    if m:
        out.append(f"[SPC-08.worker] {where}: '{m.group(0)}' (no service workers or imported scripts)")
    typed = None
    for m in WORKER.finditer(t):
        lit = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
        if lit is None or url_kind(lit) != "relative":
            out.append(f"[SPC-08.worker] {where}: a worker from a computed, data or remote URL (name a bundle file)")
            break
        if typed is None and script_url_problem(lit):
            typed = f"a worker from '{lit[:60]}'"
    remote = None
    for m in IMPORT_FROM.finditer(t):
        lit = next(g for g in m.groups() if g is not None)
        if url_kind(lit) in ("remote", "data", "script"):
            remote = f"imports '{lit[:60]}'"
            break
        if typed is None and _module_specifier(lit) and script_url_problem(lit):
            typed = f"imports '{lit[:60]}'"
    if remote is None:
        for m in IMPORT_CALL.finditer(t):
            lit = next((g for g in m.groups() if g is not None), None)
            if lit is None or url_kind(lit) != "relative":
                remote = "a dynamic import of a computed or remote URL"
                break
            if typed is None and _module_specifier(lit) and script_url_problem(lit):
                typed = f"imports '{lit[:60]}'"
    if remote is None and strings:
        for m in JS_URL.finditer(t):
            if not JS_URL_OK.match(t, m.start()):
                remote = "an absolute URL in a string"
                break
    inline = None
    for m in (JS_SCHEME.finditer(t) if strings else ()):
        scheme = m.group(1).lower()
        if scheme == "data" and JS_DATA_MEDIA.match(t, m.start()):
            continue  # an image, a sound or a font of the bundle's own types
        if scheme in ("data", "blob", "javascript", "vbscript"):
            inline = inline or f"a {scheme}: URL in a string (code or a document inline)"
        elif remote is None:
            remote = f"a {scheme}: URL in a string (it leads out of the bundle)"
    if remote:
        out.append(f"[SPC-08.remote] {where}: {remote} (every file comes from the bundle)")
    if inline:
        out.append(f"[SPC-09.inline] {where}: {inline}")
    if typed:
        out.append(f"[SPC-09.type] {where}: {typed}: a script is a .js or .mjs file")
    if house:
        out.extend(_sdk_problems(t, where))
    return out


def _sdk_problems(t: str, where: str) -> list[str]:
    for m in SDK_CALL.finditer(t):
        if m.group(1) in SDK_METHODS and m.group(1) not in HOUSE_METHODS:
            return [f"[SPC-24.sdk] {where}: a house calls only Fidune.ready and Fidune.openExperience, not "
                    f"Fidune.{m.group(1)}"]
    for m in SDK_OP.finditer(t):
        if m.group(1) in SDK_OPS and m.group(1) not in HOUSE_OPS:
            return [f"[SPC-24.sdk] {where}: a house sends only 'ready' and 'open_experience', not '{m.group(1)}'"]
    return []


_CSS_ESC = re.compile(r"\\([0-9A-Fa-f]{1,6})[ \t\r\n\f]?|\\([^0-9A-Fa-f\r\n\f])")
CSS_URL = re.compile(f"(?<![A-Za-z0-9_-])url{WS}*\\({WS}*(?:\"([^\"]*)\"|'([^']*)'|([^)]*))", re.I | re.A)
# `@import "x"`, `@import 'x'` and `@import url(x)` (quoted or not; review L7).
CSS_IMPORT = re.compile(f"@import{WS}*(?:\"([^\"]*)\"|'([^']*)'|url{WS}*\\({WS}*(?:\"([^\"]*)\"|'([^']*)'|([^)]*)))",
                        re.I | re.A)
CSS_IMAGE_SET = re.compile(r"image-set\(([^)]*)", re.I | re.A)  # no closing ")" needed: never a failing long scan
_CSS_STR = re.compile("\"([^\"]*)\"|'([^']*)'")


def css_unescape(t: str) -> str:
    def sub(m: re.Match) -> str:
        if m.group(1):
            n = int(m.group(1), 16)
            return chr(n) if n < 0x80 else m.group(0)
        return m.group(2)
    return _CSS_ESC.sub(sub, t)


def css_strip_comments(t: str) -> str:
    """`/* … */` replaced by one space; an unclosed `/*` drops the rest. A linear loop (no lazy regex)."""
    out, i = [], 0
    while True:
        j = t.find("/*", i)
        if j < 0:
            out.append(t[i:])
            return "".join(out)
        out.append(t[i:j])
        k = t.find("*/", j + 2)
        if k < 0:
            return "".join(out)
        out.append(" ")
        i = k + 2


def css_problems(t: str, where: str) -> list[str]:
    """Read twice, as written and without comments: `@import/**/"//host"` hides behind a comment, and a string such
    as `content: "/*"` would hide a URL from the comment-free view only."""
    t = css_unescape(t)
    return _css_values(t, where) or _css_values(css_strip_comments(t), where)


def _css_values(t: str, where: str) -> list[str]:
    values = [next(g for g in m.groups() if g is not None).strip(" \t\r\n\f") for m in CSS_URL.finditer(t)]
    imports = [next(g for g in m.groups() if g is not None).strip(" \t\r\n\f") for m in CSS_IMPORT.finditer(t)]
    for m in CSS_IMAGE_SET.finditer(t):
        values += [next(g for g in s.groups() if g is not None) for s in _CSS_STR.finditer(m.group(1))]
    for v in imports:
        if url_kind(v) == "data":
            return [f"[SPC-09.inline] {where}: @import of a data: stylesheet (import bundle files)"]
    for v in values + imports:
        k = url_kind(v)
        if k == "remote":
            return [f"[SPC-08.remote] {where}: CSS loads '{v[:60]}' (every file comes from the bundle)"]
        if k == "script":
            return [f"[SPC-09.inline] {where}: a javascript: URL in CSS"]
    for v in imports:
        if script_url_problem(v, (".css",)):
            return [f"[SPC-09.type] {where}: @import of '{v[:60]}': a stylesheet is a .css file"]
    return []


# ---------------------------------------------------------------- HTML (a tolerant tokeniser, a review aid)

# Where a data: or blob: URL is only media (an image, a sound, a video frame); anywhere else it carries a script, a
# stylesheet or a document inline (SPC-09.inline).
DATA_OK = {("img", "src"), ("img", "srcset"), ("source", "src"), ("source", "srcset"), ("audio", "src"),
           ("video", "src"), ("video", "poster"), ("track", "src"), ("input", "src"), ("image", "href"),
           ("image", "xlink:href")}
URL_ATTRS = {"src", "href", "poster", "action", "formaction", "data", "background", "manifest", "xlink:href",
             "cite", "longdesc", "codebase", "archive", "icon", "lowsrc", "dynsrc", "profile", "ping",
             "srcset", "imagesrcset"}
RAW_TEXT = ("script", "style", "textarea", "title", "xmp", "noembed", "noframes", "iframe", "noscript", "plaintext")
# A <script type> that runs (the empty type and every JavaScript MIME type, modules, import maps, speculation rules).
_RUNS = ("", "module", "importmap", "speculationrules")
_RUNS_IN = ("javascript", "ecmascript", "jscript", "livescript")


def _attr(v: str) -> str:
    """An attribute value as compared: references decoded, ASCII white space trimmed, ASCII lowercase."""
    return html_unescape(v).strip(" \t\n\r\f").translate(_LOWER)


def script_runs(type_attr: str) -> bool:
    """Does a <script type=…> run? The empty type and every JavaScript MIME type, modules, import maps and
    speculation rules do; application/json and other data types do not."""
    t = _attr(type_attr)
    return t in _RUNS or any(w in t for w in _RUNS_IN)
CREDENTIAL_AUTOCOMPLETE = re.compile(r"(?<![A-Za-z0-9-])(?:username|current-password|new-password|one-time-code|"
                                     r"cc-[a-z-]+|webauthn)(?![A-Za-z0-9-])", re.I | re.A)
_ENTITY = re.compile(r"&#0*([0-9]+);?|&#[xX]0*([0-9A-Fa-f]+);?|&(colon|sol|period|Tab|NewLine|amp|quot|apos|lt|gt);")
_NAMED = {"colon": ":", "sol": "/", "period": ".", "Tab": "\t", "NewLine": "\n", "amp": "&", "quot": '"',
          "apos": "'", "lt": "<", "gt": ">"}


def html_unescape(v: str) -> str:
    """Character references that spell an ASCII character (`&#104;`, `&#x68`, `&#0000000116;`, `&colon;`) as that
    character. Leading zeros are dropped before the 8-digit cap, as browsers read any number of them."""
    def sub(m: re.Match) -> str:
        if m.group(3):
            return _NAMED[m.group(3)]
        digits = m.group(1) or m.group(2)
        if len(digits) > 8:
            return m.group(0)
        n = int(digits, 10 if m.group(1) else 16)
        return chr(n) if 0 < n < 0x80 else m.group(0)
    return _ENTITY.sub(sub, v)


_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_TAG_NAME = re.compile(r"[A-Za-z][A-Za-z0-9:-]*")
_ATTR_NAME = re.compile(r"[^\t\n\f\r />][^\t\n\f\r /=>]*")
_SPACE = "\t\n\f\r /"
_UNQUOTED = re.compile(r"[^\t\n\f\r >]*")
_COMMENT_END = re.compile("--!?>")


def tags(t: str) -> list[tuple[str, list[tuple[str, str]], str | None]]:
    """Start tags as (name, [(attr name, raw value)], raw text of a script/style/… element or None). Comments
    (`<!-- … -->`, and the short `<!-->`, `<!--->`), doctypes and end tags are skipped as a browser does."""
    out = []
    i, n = 0, len(t)
    while True:
        i = t.find("<", i)
        if i < 0 or i + 1 >= n:
            return out
        if t.startswith("<!--", i):
            j = i + 4
            if t.startswith(">", j) or t.startswith("->", j):
                i = t.find(">", j) + 1
                continue
            e = _COMMENT_END.search(t, j)  # the first "-->" or "--!>", one scan (never one search per end form)
            if not e:
                return out
            i = e.end()
            continue
        c = t[i + 1]
        if c in "!?" or (c == "/" and i + 2 < n and t[i + 2].isascii() and t[i + 2].isalpha()):
            j = t.find(">", i + 1)
            if j < 0:
                return out
            i = j + 1
            continue
        m = _TAG_NAME.match(t, i + 1)
        if not m:
            i += 1
            continue
        name = m.group(0).translate(_LOWER)
        j = m.end()
        attrs: list[tuple[str, str]] = []
        while j < n:
            while j < n and t[j] in _SPACE:
                j += 1
            if j >= n or t[j] == ">":
                break
            am = _ATTR_NAME.match(t, j)
            if not am:
                j += 1
                continue
            aname = am.group(0).translate(_LOWER)
            j = am.end()
            while j < n and t[j] in "\t\n\f\r ":
                j += 1
            value = ""
            if j < n and t[j] == "=":
                j += 1
                while j < n and t[j] in "\t\n\f\r ":
                    j += 1
                if j < n and t[j] in "\"'":
                    q = t[j]
                    e = t.find(q, j + 1)
                    e = n if e < 0 else e
                    value = t[j + 1:e]
                    j = e + 1
                else:
                    vm = _UNQUOTED.match(t, j)
                    value = vm.group(0)
                    j = vm.end()
            attrs.append((aname, value))
        j = min(j + 1, n)
        raw = None
        if name in RAW_TEXT:
            if name == "plaintext":
                raw, j = t[j:], n
            else:
                close = re.compile(f"</{name}(?=[{_SPACE}>])", re.I | re.A).search(t, j)
                e = close.start() if close else n
                raw = t[j:e]
                j = e
        out.append((name, attrs, raw))
        i = j


def _rel_tokens(rel: str | None) -> list[str]:
    return [x for x in re.split("[ \t\n\r\f]+", _attr(rel or "")) if x]


def outside_link_ok(u: str, rel: str | None) -> bool:
    """Review M8: an outside link is `<a href="https:…" rel="… noopener …">`; the host's navigation delegate cancels
    the frame's navigation to it and opens the system browser after a confirmation (spec/space-sdk.md)."""
    v = re.sub("[\t\n\r]", "", u)
    v = re.sub("^[\x00-\x20]+", "", v)
    return v[:6].translate(_LOWER) == "https:" and "noopener" in _rel_tokens(rel)


def _link_type(a: dict) -> tuple | None:
    """The file type a <link> loads as code: a stylesheet (.css), or a module or script preload (.js, .mjs)."""
    rel = _rel_tokens(a.get("rel"))
    as_ = _attr(a.get("as", ""))
    if "stylesheet" in rel or ("preload" in rel and as_ == "style"):
        return (".css",)
    if "modulepreload" in rel or ("preload" in rel and as_ in ("script", "worker", "sharedworker", "serviceworker")):
        return SCRIPT_EXT
    return None


def html_problems(t: str, where: str, house: bool) -> list[str]:
    out: list[str] = []

    def add(line: str) -> None:  # one line per rule per file
        if not any(o.split("]")[0] == line.split("]")[0] for o in out):
            out.append(line)
    for name, attrs, raw in tags(t):
        a = {}
        for k, v in attrs:
            a.setdefault(k, v)  # a browser keeps the first of a repeated attribute
        if name in ("svg", "math"):
            # Review M3: inline SVG and MathML are refused at Basic, as .svg files are (SVG carries script, and a
            # browser parses foreign content differently from this tokeniser). An SVG image in <img src> (a file is
            # refused; a data:image/svg+xml URL is fine) runs no script: an image context never does.
            add(f"[SPC-09.inline] {where}: inline <{name}> (SVG and MathML are refused at Basic; use a PNG, WebP or "
                "an <img> of a data:image/svg+xml URL)")
        if name == "meta":
            equiv = _attr(a.get("http-equiv", ""))
            if equiv.startswith("content-security-policy"):
                add(f"[SPC-08.entry] {where}: a <meta> CSP (the player sets the policy; leave it out)")
            elif equiv == "refresh":
                add(f"[SPC-08.remote] {where}: <meta http-equiv=refresh> navigates away")
        for k, v in attrs:
            v = html_unescape(v)
            if k.startswith("on") and len(k) > 2:
                add(f"[SPC-09.inline] {where}: <{name} {k}=…> inline handler (the player's CSP blocks it; "
                    "use addEventListener in a .js file)")
            if k == "srcdoc":
                add(f"[SPC-09.inline] {where}: <{name} srcdoc> inline document")
            if k == "style":
                for line in css_problems(v, where):
                    add(line)
            if k not in URL_ATTRS:
                continue
            if k in ("srcset", "imagesrcset"):
                urls = [c.strip(" \t\r\n\f").split(" ")[0] for c in v.split(",")]
            elif k == "ping":
                urls = [u for u in re.split("[ \t\r\n\f]+", v) if u]
            else:
                urls = [v]
            for u in urls:
                kind = url_kind(u)
                if kind == "script":
                    add(f"[SPC-09.inline] {where}: <{name} {k}=\"javascript:…\">")
                elif kind == "data" and (name, k) not in DATA_OK:
                    add(f"[SPC-09.inline] {where}: <{name} {k}=\"data:…\"> carries code or a document inline "
                        "(data: URLs are for images and sounds)")
                elif kind == "remote" and not (name == "a" and k == "href" and outside_link_ok(u, a.get("rel"))):
                    add(f"[SPC-08.remote] {where}: <{name} {k}=\"{u[:60]}\"> (every file comes from the bundle; "
                        "an outside link is <a href=\"https:…\" rel=\"noopener\">)")
                elif kind == "relative" and k == "src" and name == "script" and script_url_problem(u):
                    add(f"[SPC-09.type] {where}: <script src=\"{u[:60]}\">: a script is a .js or .mjs file")
                elif kind == "relative" and k == "href" and name == "link":
                    want = _link_type(a)
                    if want and script_url_problem(u, want):
                        add(f"[SPC-09.type] {where}: <link href=\"{u[:60]}\">: a {'stylesheet is a .css' if want == ('.css',) else 'script is a .js or .mjs'} file")
        if name == "script" and raw is not None and raw.strip(" \t\r\n\f") \
                and script_runs(a.get("type", "")):
            add(f"[SPC-09.inline] {where}: an inline <script> (the player's CSP runs only bundle .js files)")
        if name == "script" and raw is not None:
            for line in js_problems(raw, where, house):
                add(line)
        if name == "style" and raw is not None:
            for line in css_problems(raw, where):
                add(line)
        if house:
            if name == "input" and _attr(a.get("type", "")) == "password":
                add(f"[SPC-24.secure_input] {where}: a house has no password field")
            if "autocomplete" in a and CREDENTIAL_AUTOCOMPLETE.search(html_unescape(a["autocomplete"])):
                add(f"[SPC-24.secure_input] {where}: a house asks for no credentials (autocomplete)")
            if name == "form" and "action" in a:
                add(f"[SPC-24.secure_input] {where}: a house posts no form (<form action>)")
    # The script rules also read the whole file, so markup a browser parses differently from this tokeniser (an
    # escaped script, a broken comment) cannot hide a call. Prose that says "fetch" is refused too (spec/hosted.md).
    for line in js_problems(t, where, house):
        rule = line.split("]")[0]
        if rule in ("[SPC-27.network", "[SPC-27.eval", "[SPC-27.storage", "[SPC-08.worker", "[SPC-24.sdk"):
            add(line)
    return out


# ---------------------------------------------------------------- the scan


def printable(s: str) -> str:
    """A problem message with every code point outside printable ASCII (0x20..0x7E) written as Python's repr writes
    it: \\xNN up to 0xFF, \\uNNNN up to 0xFFFF, else \\UNNNNNNNN (review M5; one place, `scan`'s end). A bundle's bytes
    then never reach a terminal or a log as control sequences or bidi overrides. The TS port does the same."""
    out = []
    for c in s:
        n = ord(c)
        if 0x20 <= n <= 0x7E:
            out.append(c)
        elif n <= 0xFF:
            out.append(f"\\x{n:02x}")
        elif n <= 0xFFFF:
            out.append(f"\\u{n:04x}")
        else:
            out.append(f"\\U{n:08x}")
    return "".join(out)


def _files_in(source: str | Path | dict, problems: list[str]) -> dict:
    """{path: bytes | None (a symbolic link)}; anything else in an upload is a problem, never a crash (review L2)."""
    raw = read_dir(source) if isinstance(source, (str, Path)) else dict(source)
    files: dict[str, Any] = {}
    for p, b in raw.items():
        if not isinstance(p, str):
            problems.append(f"[SPC-08.path] {p!r}: a path is text")
        elif isinstance(b, (bytearray, memoryview)):
            files[p] = bytes(b)
        elif b is None or isinstance(b, bytes):
            files[p] = b
        else:
            problems.append(f"[SPC-08.path] {p!r}: could not be read as a plain file")
    return files


def scan(source: str | Path | dict) -> Result:
    problems: list[str] = []
    files = _files_in(source, problems)

    def add(line: str) -> None:
        if line not in problems:
            problems.append(line)
    raw_manifest = files.pop(MANIFEST, None)
    if raw_manifest is None and list(files) == [EXPERIENCE] and isinstance(files[EXPERIENCE], bytes):
        return scan_experience(files[EXPERIENCE])
    if raw_manifest is None:
        add(f"[SPC-08.manifest] {MANIFEST}: missing (a bundle names its kind, entry, profile and age there)")
        m = None
    else:
        m = _read_manifest(raw_manifest, problems)
    house = bool(m) and m["kind"] == "house"
    # paths, links, types
    folded: dict[str, str] = {MANIFEST: MANIFEST}
    for p in sorted(files, key=lambda s: s.encode("utf-8", "surrogatepass")):
        if files[p] is None:
            add(f"[SPC-08.path] {p}: a symbolic link (bundle files are plain files)")
            continue
        problem = path_problem(p)
        if problem:
            add(f"[SPC-08.path] {p!r}: {problem}")
            continue
        key = p.lower()
        if key in folded:
            add(f"[SPC-08.path] {p}: the same name as {folded[key]} on a case-insensitive file system")
        folded.setdefault(key, p)
        ext = extension(p)
        if ext.lower() in REFUSED_AT_BASIC:
            add(f"[SPC-08.type] {p}: .{ext} is refused at Basic ({REFUSED_AT_BASIC[ext.lower()]})")
        elif ext not in TYPES:
            add(f"[SPC-08.type] {p}: .{ext or '(none)'} is not an allowed type "
                f"({' '.join(sorted(TYPES))}; lowercase extensions)")
    # Review L1: a path that is also a folder of another path ("a" and "a/b.js") cannot be stored on any file system.
    for p in sorted(files, key=lambda s: s.encode("utf-8", "surrogatepass")):
        if files[p] is None or path_problem(p):
            continue
        segs = p.lower().split("/")
        for i in range(1, len(segs)):
            prefix = "/".join(segs[:i])
            if prefix in folded:
                add(f"[SPC-08.path] {p}: '{folded[prefix]}' is a file, so it cannot also be a folder")
                break
    # sizes, before any content scan (bounded work)
    data = {p: b for p, b in files.items() if isinstance(b, bytes)}
    total = sum(len(b) for b in data.values())
    cap = MAX_TOTAL_HOUSE if house else MAX_TOTAL
    sized = True
    if len(files) > MAX_FILES:
        add(f"[SPC-08.size] {len(files)} files; at most {MAX_FILES} (besides {MANIFEST})")
        sized = False
    if total > cap:
        add(f"[SPC-08.size] {total} bytes in all; at most {cap} ({'house' if house else 'game or tool'})")
        sized = False
    for p in sorted(data, key=lambda s: s.encode("utf-8", "surrogatepass")):
        if len(data[p]) > MAX_FILE:
            add(f"[SPC-08.size] {p}: {len(data[p])} bytes; one file is at most {MAX_FILE}")
            sized = False
    if m:
        entry = m["entry"]
        if entry not in data:
            add(f"[SPC-08.entry] {entry}: the entry file is not in the bundle")
    if sized:
        if raw_manifest is not None:
            hit = secret_hit(raw_manifest.decode("latin-1"))
            if hit:
                add(f"[SPC-08.secret] {MANIFEST}: looks like a secret ({hit}); never ship keys in a bundle")
        for p in sorted(data, key=lambda s: s.encode("utf-8", "surrogatepass")):
            b = data[p]
            t = b.decode("latin-1")
            hit = secret_hit(t)
            if hit:
                add(f"[SPC-08.secret] {p}: looks like a secret ({hit}); never ship keys in a bundle")
            ext = extension(p)
            if ext not in TYPES:
                continue
            if not _signature_ok(ext, b):
                what = "valid UTF-8 text without NUL" if ext in TEXT_TYPES else f"a .{ext} file (its first bytes)"
                add(f"[SPC-08.signature] {p}: the content is not {what}")
                continue
            if ext == "html":
                for line in html_problems(t, p, house):
                    add(line)
            elif ext in ("js", "mjs"):
                for line in js_problems(t, p, house):
                    add(line)
            elif ext == "css":
                for line in css_problems(t, p):
                    add(line)
    manifest = None
    if m is not None:
        # Only files of an allowed type are listed (any other is already SPC-08.type, and never served).
        listed = [{"path": p, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "type": TYPES[extension(p)]}
                  for p, b in sorted(data.items(), key=lambda kv: kv[0].encode("utf-8", "surrogatepass"))
                  if extension(p) in TYPES]
        manifest = {**m, "files": listed}
    digest = digest_of(manifest) if manifest is not None and not problems else None
    out: list[str] = []
    for line in problems:
        line = printable(line)
        if line not in out:
            out.append(line)
    return Result(manifest=manifest, digest=digest, problems=out)


# ---------------------------------------------------------------- an experience draft (SBA-10, builder-wire v1.5)

EXPERIENCE = "experience.json"
#: An experience draft's one file is at most this many bytes (the package bundle limit, bundle.MAX_BYTES).
MAX_EXPERIENCE = 64 * 1024
#: The eleven templates a personal Space may upload as an experience draft (hosted templates upload as bundles).
EXPERIENCE_TEMPLATES = ("daily_challenge", "calculator", "quiz", "tracker", "chart", "routine", "planner", "lesson",
                        "poll", "media_collection", "workbook")
#: The lowest band (SPC-19): a template experience with no outside content (calculator, poll, tracker ...).
EXPERIENCE_AGE_BASE = 4
#: The highest band: outside content no review saw (App Store "unrestricted web access" is 16+; Fidune's bands are
#: 4 / 9 / 12 / 17, so it rounds up to 17), or an `audience.min_age` above Fidune's own 18 (a 21+ audience).
EXPERIENCE_AGE_OUTSIDE = 17


def experience_age(m: dict) -> int:
    """The content band of an experience draft (spec/push.md "Experience drafts"): 17 when the experience shows outside
    content or names an audience above 18 (the media_collection template; any `media`, `links` or `creator.url`;
    `audience.min_age` > 18), else 4. `audience.min_age` 18 is the platform's own minimum (SAG-04), not a content
    signal. The creator writes the text, review checks it."""
    creator = m.get("creator")
    audience = m.get("audience")
    if m.get("template") == "media_collection" or m.get("media") or m.get("links") \
            or (isinstance(creator, dict) and creator.get("url")) \
            or (isinstance(audience, dict) and isinstance(audience.get("min_age"), int) and audience["min_age"] > 18):
        return EXPERIENCE_AGE_OUTSIDE
    return EXPERIENCE_AGE_BASE


def _names_fidune_media(v: Any) -> bool:
    if isinstance(v, dict):
        return v.get("provider") == "fidune" or any(_names_fidune_media(x) for x in v.values())
    if isinstance(v, list):
        return any(_names_fidune_media(x) for x in v)
    return False


def scan_experience(raw: bytes) -> Result:
    """An experience draft (spec/push.md "Experience drafts"): one `experience.json`, a template experience, no
    `hosted.json`. Checks in order (the first failing one of 1..3 ends the scan): 1 size, 2 strict UTF-8 JSON object,
    3 format / kind / one of the eleven templates, 4 no Fidune media (a personal Space has none), 5 the experience
    rules (the validator's lines, each named `experience.json`), 6 no secret. Pass: the release manifest
    `{age, entry, files: [experience.json], format, kind: "experience", level: basic, profile: local, sdk, title}`
    (`age` from `experience_age`)
    and its digest, as a hosted release (the cloud's hosted-check.ts twin)."""
    from .experience import build_experience, duplicate_key_errors, parse_json
    from .package import PackageError
    where = EXPERIENCE

    def done(problems: list[str], manifest: dict | None = None) -> Result:
        out: list[str] = []
        for line in problems:
            line = printable(line)
            if line not in out:
                out.append(line)
        return Result(manifest=manifest, digest=digest_of(manifest) if manifest is not None and not out else None,
                      problems=out)
    if len(raw) > MAX_EXPERIENCE:
        return done([f"[bundle.size] {where}: {len(raw)} bytes; at most {MAX_EXPERIENCE}"])
    try:
        text = raw.decode("utf-8")
        if text.startswith("\ufeff"):
            raise ValueError("BOM")
        m, dups = parse_json(text)
    except PackageError as e:
        return done([_named(x) for x in e.errors])
    except (ValueError, RecursionError):
        m, dups = None, []
    if not isinstance(m, dict):
        return done([f"[SPK-02.schema] {where}: not a JSON object (strict UTF-8 JSON)"])
    if m.get("format") != "fidune.experience.v1" or m.get("kind") != "experience" \
            or m.get("template") not in EXPERIENCE_TEMPLATES:
        return done([f"[SBA-10.experience] {where}: only an experience from one of the eleven templates uploads as a draft"])
    problems: list[str] = []
    if _names_fidune_media(m):
        problems.append(f"[SBA-10.experience] {where}: Fidune media (provider 'fidune') is not available in a personal Space")
    errors = duplicate_key_errors(dups)
    if not errors:
        try:
            build_experience(m, expect_kind="experience")
        except PackageError as e:
            errors = e.errors
    problems.extend(_named(x) for x in errors)
    hit = secret_hit(raw.decode("latin-1"))
    if hit:
        problems.append(f"[SPC-08.secret] {where}: looks like a secret ({hit}); never ship keys in a bundle")
    title = m.get("name")
    manifest = None
    if isinstance(title, str):
        manifest = {"age": experience_age(m), "entry": EXPERIENCE,
                    "files": [{"bytes": len(raw), "path": EXPERIENCE, "sha256": hashlib.sha256(raw).hexdigest(),
                               "type": "application/json"}],
                    "format": FORMAT, "kind": "experience", "level": "basic", "profile": "local", "sdk": "1",
                    "title": title}
    return done(problems, manifest)


def _named(line: str) -> str:
    """A validator line `[RULE] message` as a draft problem `[RULE] experience.json: message`."""
    if line.startswith("[") and "] " in line:
        rule, rest = line[1:].split("] ", 1)
        return f"[{rule}] {EXPERIENCE}: {rest}"
    return f"[SPK-02.schema] {EXPERIENCE}: {line}"


# ---------------------------------------------------------------- an experience entry and its release


def entry_problems(entry: dict, release: dict, digest: str) -> list[str]:
    """Does an experience.v1 entry (`template`, `hosted`) point at this release? For the plane at publish time and for
    `validate` when both are at hand. Each problem is SPC-08.release."""
    out = []
    h = entry.get("hosted") or {}
    if h.get("manifest") != digest:
        out.append("[SPC-08.release] hosted.manifest is not this release's digest")
    if KIND_TEMPLATE.get(release.get("kind")) != entry.get("template"):
        out.append(f"[SPC-08.release] template '{entry.get('template')}' does not match the bundle kind "
                   f"'{release.get('kind')}'")
    for k in ("profile", "level"):
        if h.get(k) != release.get(k):
            out.append(f"[SPC-08.release] hosted.{k} '{h.get(k)}' is not the bundle's '{release.get(k)}'")
    return out


# ---------------------------------------------------------------- where a release was tested (W6, SSV-05)

# A release record's `surfaces_tested` (plan 20261219-2126 phase 23, spec/frozen-names-w6.md; lead D-70): the plane
# keeps it next to the release digest; "Works in Fidune" is shown only when it is non-empty. The fidune.hosted.v1
# bundle, its manifest and its digest are unchanged.
SURFACES = ("phone", "tablet", "mac")
SURFACE_BY = ("staff", "creator")
MAX_SURFACES = 8


def surfaces_problems(surfaces) -> list[str]:
    """Each problem is SSV-05.surfaces: a list of at most 8 {surface, app_build 1..40, tested_on: date,
    by: staff|creator}, closed, surfaces unique, app_build clean visible text (surface.clean_text)."""
    from datetime import date as _date
    where = "surfaces_tested"
    if not isinstance(surfaces, list) or len(surfaces) > MAX_SURFACES:
        return [f"[SSV-05.surfaces] {where}: a list of at most {MAX_SURFACES} records"]
    out, seen = [], set()
    for i, r in enumerate(surfaces):
        w = f"{where}[{i}]"
        if not isinstance(r, dict) or set(r) != {"surface", "app_build", "tested_on", "by"}:
            out.append(f"[SSV-05.surfaces] {w}: exactly {{surface, app_build, tested_on, by}}")
            continue
        if r["surface"] not in SURFACES:
            out.append(f"[SSV-05.surfaces] {w}.surface: one of {list(SURFACES)}")
        elif r["surface"] in seen:
            out.append(f"[SSV-05.surfaces] {w}.surface: '{r['surface']}' is listed twice")
        seen.add(r["surface"] if isinstance(r["surface"], str) else None)
        b = r["app_build"]
        if not isinstance(b, str) or not 1 <= len(b) <= 40 or not rules.visible(b) or not _clean(b):
            out.append(f"[SSV-05.surfaces] {w}.app_build: 1 to 40 characters of clean, visible text")
        d = r["tested_on"]
        ok = isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d) is not None
        if ok:
            try:
                _date.fromisoformat(d)
            except ValueError:
                ok = False
        if not ok:
            out.append(f"[SSV-05.surfaces] {w}.tested_on: a real date YYYY-MM-DD")
        if r["by"] not in SURFACE_BY:
            out.append(f"[SSV-05.surfaces] {w}.by: one of {list(SURFACE_BY)}")
    return out


def _clean(s: str) -> bool:
    from .surface import clean_text
    return clean_text(s)


def works_in_fidune(surfaces) -> bool:
    """SSV-05: the "Works in Fidune" mark needs at least one valid device test record."""
    return isinstance(surfaces, list) and bool(surfaces) and not surfaces_problems(surfaces)


# Review CR-5 follow-up (app PlayerHost.noPeerScript part 2, PlayerSchemeHandler.inertHTML): the device's player makes
# no frame element. In a served HTML file `<iframe`, `<frame`, `<frameset`, `<object`, `<embed` (opening or closing
# tag, ASCII case-insensitive, then space, tab, LF, FF, CR, `/`, `>` or the end) get an `x` before the name and show
# nothing; at run time createElement of those names and markup holding them throw NotSupportedError. Not a rule (no
# rule id, not in scan, not in hosted-v1: the vectors are frozen and the twin replays them): warning lines only.
FRAME_NAMES = ("iframe", "frameset", "frame", "object", "embed")
_FRAME_TAG = re.compile(r"</?(?:iframe|frameset|frame|object|embed)(?=[\t\n\f\r />]|\Z)", re.I | re.A)
# In JS text, only where a frame is made: markup holding a frame tag (innerHTML and the like), or createElement /
# createElementNS (after one first argument) whose name argument is a frame name in quotes, with an optional prefix.
# A quoted name elsewhere (`typeof x === "object"`) is no frame; a name built at run time gets no note (the player
# throws there anyway; the scan never claims to see everything).
_FRAME_MARKUP = re.compile(r"<(?:[^\t\n\f\r <>/:]*:)?(?:iframe|frameset|frame|object|embed)(?=[\t\n\f\r />]|\Z)",
                           re.I | re.A)
_FRAME_CALL = re.compile(r"createElement(?:NS[\t\n\f\r ]*\([^,()]*,|[\t\n\f\r ]*\()[\t\n\f\r ]*"
                         r"([\"'`])(?:[A-Za-z0-9_-]*:)?(?i:iframe|frameset|frame|object|embed)\1", re.A)


def frame_notes(files: dict) -> list[str]:
    """One warning per bundle file that holds a frame element the device will not make, path order. Warnings, never
    problems: the upload check passes such a bundle (spec/hosted.md "No frames")."""
    out: list[str] = []
    for p in sorted(f for f in files if isinstance(f, str)):
        b = files[p]
        if not isinstance(b, bytes):
            continue
        ext = p.rsplit(".", 1)[-1].lower() if "." in p else ""
        t = b.decode("latin-1")
        if ext == "html":
            m = _FRAME_TAG.search(t)
            if m:
                out.append(printable(f"{p}: <{m.group(0).lstrip('<').lstrip('/')}> shows nothing on the device "
                                     "(the player makes no iframe, frame, frameset, object or embed); link out "
                                     "with <a href=\"https://...\" rel=\"noopener\"> instead"))
        elif ext in ("js", "mjs"):
            m = _FRAME_MARKUP.search(t) or _FRAME_CALL.search(t)
            if m:
                out.append(printable(f"{p}: {m.group(0)} - making a frame element throws NotSupportedError on the "
                                     "device (the player makes no iframe, frame, frameset, object or embed)"))
    return out
