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

# hosted-v2 (SPC-60): 3D models, more sounds, SVG pictures; bigger games. .svgz and .wasm stay refused
# (Unity and Godot wait for one real game each on the oldest iPhone, STV-60).
TEXT_TYPES_V2 = {**TEXT_TYPES, "svg": "image/svg+xml"}
BINARY_TYPES_V2 = {**BINARY_TYPES, "glb": "model/gltf-binary", "wav": "audio/wav", "ogg": "audio/ogg"}
TYPES_V2 = {**TEXT_TYPES_V2, **BINARY_TYPES_V2}
REFUSED_AT_BASIC_V2 = {"svgz": "compressed SVG cannot be read", "wasm": "WebAssembly (Unity, Godot) waits for STV-60"}
MAX_TOTAL_V2 = 30 * MIB
MAX_FILE_V2 = 15 * MIB
MAX_FILES_V2 = 1000
#: What the entry loads before the game starts (the entry, its scripts, styles and pictures, static imports).
MAX_START_V2 = 15 * MIB

# hosted-v2 known engines (SPC-58): fidune_agents/engines.json, the vendored files' hashes.
_ENGINE_DOC = json.loads((Path(__file__).resolve().parent / "engines.json").read_text("utf-8"))
ENGINES: list[dict] = _ENGINE_DOC["engines"]
#: sha256 -> (engine, file) of every known engine file.
ENGINE_FILES: dict[str, tuple[dict, dict]] = {f["sha256"]: (e, f) for e in ENGINES for f in e["files"]}
#: "name@version" -> engine.
ENGINE_IDS: dict[str, dict] = {f"{e['name']}@{e['version']}": e for e in ENGINES}
#: Where the player serves a named engine: _engines/<name>-<version>/<file path>. A bundle leaves it out.
ENGINE_DIR = "_engines/"
_ENGINE_ID = re.compile(r"[a-z][a-z0-9.-]{0,30}@[0-9][0-9A-Za-z.-]{0,20}")
MAX_ENGINES = 4


def engine_id(e: dict) -> str:
    return f"{e['name']}@{e['version']}"


def engine_path(e: dict, rel: str) -> str:
    return f"{ENGINE_DIR}{e['name']}-{e['version']}/{rel}"


def bare_engine(spec: str) -> tuple[dict, str] | None:
    """The engine and file a bare module specifier names through the player's import map ("three",
    "three/addons/loaders/GLTFLoader.js"), or None."""
    for e in ENGINES:
        for key, target in e["imports"].items():
            if spec == key and not key.endswith("/"):
                return e, target
            if key.endswith("/") and spec.startswith(key) and len(spec) > len(key):
                return e, target + spec[len(key):]
    return None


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
    hints: list[str] = field(default_factory=list)  # hosted-v2: "[RULE] path: message" that passes (never blocks)
    calls: list[str] = field(default_factory=list)  # hosted-v2: the SDK methods live code calls (entry_hints)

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


def _read_manifest(raw: bytes, problems: list[str], v2: bool = False) -> dict | None:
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
    engines = None
    if v2 and "engines" in m:
        # hosted-v2 (SPC-58): `engines` names engines the player provides, each "name@version" of engines.json.
        engines = m["engines"]
        if (not isinstance(engines, list) or not 1 <= len(engines) <= MAX_ENGINES
                or not all(isinstance(x, str) and _ENGINE_ID.fullmatch(x) for x in engines)
                or len(set(engines)) != len(engines)):
            bad(f"'engines' is a list of 1 to {MAX_ENGINES} different 'name@version' strings")
            return None
    errors = schema_validate({k: v for k, v in m.items() if k != "engines"} if engines is not None else m,
                             _load_schema())
    for e in errors:
        bad(e)
    if errors:
        return None
    for x in engines or ():
        if x not in ENGINE_IDS:
            problems.append(f"[SPC-58.engine] {MANIFEST}: '{x}' is not a known engine "
                            f"({', '.join(sorted(ENGINE_IDS))})")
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
    if ext == "glb":  # glTF 2.0 binary: magic, version 2
        return len(b) >= 12 and b[:4] == b"glTF" and b[4:8] == b"\x02\x00\x00\x00"
    if ext == "wav":
        return len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WAVE"
    if ext == "ogg":
        return b.startswith(b"OggS")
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


# ---------------------------------------------------------------- hosted-v2: danger, not words

#: Rule sets: 1 = hosted-v1 (spec/vectors/hosted-v1.json), 2 = hosted-v2 (spec/vectors/hosted-v2.json).
RULE_SETS = (1, 2)
#: v2: still refused in live code: there is no server to reach, and the player removes them (STD-96, SPC-57).
NETWORK_NO_SERVER = NETWORK[2:]
#: After one of these, a `/` starts a regular expression literal; after a value (a name, a number, `)`, `]`, `}`,
#: a string) it divides. Keywords after which an expression starts count as punctuation.
_REGEX_AFTER = "(,=:[!&|?{};~+-*%<>^"
_REGEX_KEYWORDS = ("return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "instanceof",
                   "yield", "await")
_ID_CHAR = re.compile(f"[{ID}\x80-\xff\\\\]")


def js_reading(t: str) -> tuple[str, dict[int, tuple[str, bool]]]:
    """One linear reading of JS text (v2). Returns the **code view** and the **literals**.
    The code view: `t` with every comment and the text of every string and template replaced by spaces (line breaks
    stay, so positions are those of `t`); quotes, backticks, `${ … }` code and regular expression literals stay.
    The literals: opening quote or backtick position -> (raw text up to the closing quote, the line end or the first
    `${`, whether a `${` follows). A `/` is a regular expression after punctuation or an expression keyword, else a
    division; a regular expression's text is kept as code (a word in it counts), it only stops a quote inside it from
    opening a string. A string ends at its quote or the line end; a comment `/*` with no end runs to the end."""
    n = len(t)
    code = list(t)
    lits: dict[int, tuple[str, bool]] = {}
    stack: list[int] = []  # brace depth at each open `${`
    depth = 0
    prev = ""  # "" (start), a punctuation character, an expression keyword, or "a" (a value)

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if t[k] not in "\r\n":
                code[k] = " "

    def template(j: int, start: int) -> int:
        """Template text from j; returns the index after the closing backtick, or after `${` (code follows)."""
        k = j
        while k < n:
            c = t[k]
            if c == "\\":
                k += 2
                continue
            if c == "`":
                blank(j, k)
                if start >= 0:
                    lits[start] = (t[j:k], False)
                return k + 1
            if c == "$" and k + 1 < n and t[k + 1] == "{":
                blank(j, k)
                if start >= 0:
                    lits[start] = (t[j:k], True)
                stack.append(depth)
                return k + 2
            k += 1
        blank(j, n)
        if start >= 0:
            lits[start] = (t[j:n], False)
        return n

    i = 0
    while i < n:
        c = t[i]
        if c == "/" and i + 1 < n and t[i + 1] == "/":
            e = _JS_LINE_END.search(t, i + 2)
            end = e.start() if e else n
            blank(i, end)
            i = end
            continue
        if c == "/" and i + 1 < n and t[i + 1] == "*":
            k = t.find("*/", i + 2)
            end = n if k < 0 else k + 2
            blank(i, end)
            i = end
            continue
        if c in "\"'":
            j = i + 1
            while j < n and t[j] != c and t[j] not in "\r\n":
                j += 2 if t[j] == "\\" else 1
            j = min(j, n)
            blank(i + 1, j)
            lits[i] = (t[i + 1:j], False)
            i = j + 1 if j < n and t[j] == c else j
            prev = "a"
            continue
        if c == "`":
            i = template(i + 1, i)
            prev = "{" if t[i - 1] == "{" else "a"  # after `${` an expression starts
            continue
        if c == "/" and (prev == "" or prev in _REGEX_AFTER or prev in _REGEX_KEYWORDS):
            j, in_class = i + 1, False
            while j < n and t[j] not in "\r\n":
                d = t[j]
                if d == "\\":
                    j += 2
                    continue
                if in_class:
                    in_class = d != "]"
                elif d == "[":
                    in_class = True
                elif d == "/":
                    j += 1
                    while j < n and (t[j].isascii() and t[j].isalpha()):
                        j += 1
                    break
                j += 1
            i = min(j, n)
            prev = "a"
            continue
        if _ID_CHAR.match(c):
            j = i + 1
            while j < n and _ID_CHAR.match(t[j]):
                j += 1
            word = t[i:j]
            prev = word if word in _REGEX_KEYWORDS else "a"
            i = j
            continue
        if c in " \t\r\n\f\v":
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if stack and depth == stack[-1]:
                stack.pop()
                i = template(i + 1, -1)
                prev = "{" if t[i - 1] == "{" else "a"
                continue
            depth -= 1
        prev = "a" if c in ")]}" else c
        i += 1
    return "".join(code), lits


# A load call whose first argument is a string or template: fetch("…"), x.open("GET", "…").
_FETCH_AT = re.compile(f"(?<![{ID}])fetch{WS}*\\({WS}*([\"'`])")
# (In the code view a string's text is spaces: `"GET"` reads as `"   "`.)
_OPEN_AT = re.compile(f"\\.{WS}*open{WS}*\\({WS}*[\"'`][^\"'`\r\n]*[\"'`]{WS}*,{WS}*([\"'`])")
_IMPORT_FROM_AT = re.compile(f"(?<![{ID}.])(?:from|import){WS}*([\"'`])")
_IMPORT_CALL_AT = re.compile(f"(?<![{ID}.])import{WS}*(?:(`)|\\({WS}*([\"'`])?)")
_WORKER_AT = re.compile(f"(?<![{ID}])(?:Shared)?Worker{WS}*(?:(`)|\\({WS}*(?:new{WS}+URL{WS}*\\({WS}*)?([\"'`])?)")
_ABS = re.compile(f"{WS}*(?:(?:https?|wss?|ftp):|[/\\\\]{{2}}[A-Za-z0-9])", re.I | re.A)
#: A web address anywhere in a text (a hint).
_ADDRESS = re.compile("(?:https?|wss?|ftp)://", re.I | re.A)
_LIT_SCHEME = re.compile(f"{WS}*(data|blob|javascript|vbscript|file|about|fidune-exp|fidune):", re.I | re.A)
_LIT_DATA_MEDIA = re.compile(f"{WS}*data:(?:image/(?:png|jpeg|gif|webp|svg\\+xml)|audio/(?:mp4|mpeg|wav|ogg)|"
                             "font/woff2|model/gltf-binary)[;,]", re.I | re.A)
_LIT_URL_OK = re.compile(r"http://www\.w3\.org/(?:1999/xhtml|2000/svg|1998/Math/MathML|1999/xlink|"
                         r"XML/1998/namespace|2000/xmlns/)$")
TEXT_HINT = "in a comment or a text (a hint: it passes)"


def _lit_at(lits: dict, m: re.Match, group: int) -> tuple[str, bool] | None:
    """The literal whose opening quote is group `group` of m (None: no literal there)."""
    return lits.get(m.start(group)) if m.group(group) is not None else None


def js_check_v2(t: str, where: str, house: bool) -> tuple[list[str], list[str]]:
    """hosted-v2 JS rules: problems (refused) and hints (never block), one line per rule each."""
    code, lits = js_reading(t)
    code_u = js_unescape(code)  # \u0065val in a name is eval
    text_u = js_unescape(t)
    out: list[str] = []
    hints: list[str] = []

    def add(lst: list[str], line: str) -> None:
        if not any(o.split("]")[0] == line.split("]")[0] for o in lst):
            lst.append(line)
    # What cannot work on the phone, in live code; the same words elsewhere are a hint.
    for rule, pats, what in (("SPC-27.network", NETWORK_NO_SERVER, "needs a server (a game has none; the SDK is the "
                              "only way out)"),
                             ("SPC-27.eval", EVAL, "code made from text or bytes (the player runs only bundle files)"),
                             ("SPC-08.worker", SERVICE_WORKER, "no service workers or imported scripts")):
        m = _first(pats, code_u)
        if m:
            add(out, f"[{rule}] {where}: '{m.group(0)}': {what}")
    # Storage works while the game is open; fetch and XMLHttpRequest read the game's own files.
    m = _first(STORAGE, code_u)
    if m:
        add(hints, f"[SPC-27.storage] {where}: '{m.group(0)}': kept only while the game is open, until the player "
                   "keeps it (SPC-59); Fidune.save keeps progress now")
    for rule, pats in (("SPC-27.network", NETWORK), ("SPC-27.eval", EVAL), ("SPC-27.storage", STORAGE),
                       ("SPC-08.worker", SERVICE_WORKER)):
        if any(o.startswith(f"[{rule}]") for o in out + hints):
            continue
        m = _first(pats, text_u)
        if m and not _first(pats, code_u):
            add(hints, f"[{rule}] {where}: '{m.group(0)}' {TEXT_HINT}")
    # Loads: from another address is refused.
    remote = None
    typed = None
    for pat in (_FETCH_AT, _OPEN_AT):
        for m in pat.finditer(code):
            lit = _lit_at(lits, m, 1)
            if lit and _ABS.match(js_unescape(lit[0])):
                remote = remote or f"loads '{js_unescape(lit[0])[:60]}'"
    for m in _IMPORT_FROM_AT.finditer(code):
        lit = _lit_at(lits, m, 1)
        if lit is None:
            continue
        s = js_unescape(lit[0])
        if lit[1] or url_kind(s) in ("remote", "data", "script"):
            remote = remote or f"imports '{s[:60]}'"
        elif typed is None and _module_specifier(s) and script_url_problem(s):
            typed = f"imports '{s[:60]}'"
    for m in _IMPORT_CALL_AT.finditer(code):
        lit = _lit_at(lits, m, 1) or _lit_at(lits, m, 2)
        if lit is None or lit[1] or url_kind(js_unescape(lit[0])) != "relative":
            remote = remote or "a dynamic import of a computed or remote URL"
            continue
        s = js_unescape(lit[0])
        if typed is None and _module_specifier(s) and script_url_problem(s):
            typed = f"imports '{s[:60]}'"
    for m in _WORKER_AT.finditer(code):
        lit = None if m.group(1) is not None else _lit_at(lits, m, 2)
        if lit is None or lit[1] or url_kind(js_unescape(lit[0])) != "relative":
            add(out, f"[SPC-08.worker] {where}: a worker from a computed, data or remote URL (name a bundle file)")
            break
        s = js_unescape(lit[0])
        if typed is None and script_url_problem(s):
            typed = f"a worker from '{s[:60]}'"
    if remote:
        add(out, f"[SPC-08.remote] {where}: {remote} (every file comes from the bundle)")
    # Texts: an address or a scheme in a string is a hint; only javascript: / vbscript: is code inline.
    for _pos, (raw, _subst) in sorted(lits.items()):
        s = js_unescape(raw)
        if (_ABS.match(s) or _ADDRESS.search(s)) and not _LIT_URL_OK.match(s):
            add(hints, f"[SPC-08.remote] {where}: an address in a text (a hint: a load from it would fail)")
            continue
        sm = _LIT_SCHEME.match(s)
        if not sm or (sm.group(1).lower() == "data" and _LIT_DATA_MEDIA.match(s)):
            continue
        scheme = sm.group(1).lower()
        if scheme in ("javascript", "vbscript"):
            add(out, f"[SPC-09.inline] {where}: a {scheme}: URL in a string (code inline; the player runs none)")
        elif scheme in ("data", "blob"):
            add(hints, f"[SPC-09.inline] {where}: a {scheme}: URL in a text (a hint: as a script it would not run)")
        else:
            add(hints, f"[SPC-08.remote] {where}: a {scheme}: URL in a text (a hint: it leads out of the game)")
    if typed:
        add(out, f"[SPC-09.type] {where}: {typed}: a script is a .js or .mjs file")
    if house:
        for view in (text_u, js_blank_comments(text_u)):
            for line in _sdk_problems(view, where):
                add(out, line)
    # A rule that refuses this file gives no hint on it as well.
    refused = {o.split("]")[0] for o in out}
    return out, [h for h in hints if h.split("]")[0] not in refused]


#: The service an SDK call needs (the host refuses it otherwise: preview_mock.js NEEDS, spec/space-sdk.md).
SERVICE_NEEDS = {"start": "attempts", "finish": "attempts", "best": "attempts", "board": "rankings", "save": "progress",
                 "load": "progress", "join": "checkin", "checkin": "checkin", "vote": "vote", "share": "share",
                 "challenge": "attempts"}
_OP_METHOD = dict(zip(SDK_OPS, SDK_METHODS))


def sdk_calls(t: str) -> set[str]:
    """hosted-v2: the SDK methods JS text calls in live code (`Fidune.save(…)`) or sends as a raw message (`op:
    "save"`, comments left out)."""
    code, _ = js_reading(t)
    out = {m.group(1) for m in SDK_CALL.finditer(js_unescape(code)) if m.group(1) in SDK_METHODS}
    out |= {_OP_METHOD[m.group(1)] for m in SDK_OP.finditer(js_blank_comments(js_unescape(t)))
            if m.group(1) in _OP_METHOD}
    return out


def entry_hints(entry: dict, calls: list[str]) -> list[str]:
    """hosted-v2 (SPC-57): SDK calls of the release (`Result.calls`) that need a service the experience entry does
    not declare: the phone refuses them, so the feature is dead. Hints, one per service."""
    declared = entry.get("services") or []
    out = []
    for need in sorted({SERVICE_NEEDS[c] for c in calls if c in SERVICE_NEEDS}):
        if need in declared:
            continue
        which = " and ".join(f"Fidune.{c}" for c in SDK_METHODS if c in calls and SERVICE_NEEDS.get(c) == need)
        out.append(f"[SPC-10.services] experience.json: the game calls {which}, which need"
                   f"{'s' if ' and ' not in which else ''} the '{need}' service the entry does not declare "
                   "(refused on the phone)")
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


def html_problems(t: str, where: str, house: bool, hints: list[str] | None = None) -> list[str]:
    """The HTML rules. With `hints` (a list to fill), hosted-v2: script words are read by js_check_v2 and the whole
    file's words are hints."""
    out: list[str] = []
    v2 = hints is not None
    hint_list: list[str] = hints if hints is not None else []

    def hint(line: str) -> None:
        if not any(o.split("]")[0] == line.split("]")[0] for o in hint_list):
            hint_list.append(line)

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
                elif house and kind == "remote" and name == "a" and k == "href" and outside_link_ok(u, a.get("rel")):
                    # 130-ip AC05, 079-ip AC14: a house never opens an outside link (a tap
                    # on it opens nothing), so a house release carrying one is refused; games and tools keep theirs.
                    add(f"[SPC-24.link] {where}: <a href=\"{u[:60]}\"> (a house opens no outside link: a tap on it "
                        "opens nothing; outside links are for hosted games and tools)")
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
            if v2:
                probs, hs = js_check_v2(raw, where, house)
                for line in probs:
                    add(line)
                for line in hs:
                    hint(line)
            else:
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
    if v2:
        # hosted-v2: the player runs no code in an HTML file, so a script word anywhere in it is a hint.
        text_u = js_unescape(t)
        for rule, pats in (("SPC-27.network", NETWORK), ("SPC-27.eval", EVAL), ("SPC-27.storage", STORAGE),
                           ("SPC-08.worker", SERVICE_WORKER)):
            m = _first(pats, text_u)
            if m and not any(o.startswith(f"[{rule}]") for o in out):
                hint(f"[{rule}] {where}: '{m.group(0)}' {TEXT_HINT}")
        if house:
            for view in (text_u, js_blank_comments(text_u)):
                for line in _sdk_problems(view, where):
                    add(line)
        return out
    # The script rules also read the whole file, so markup a browser parses differently from this tokeniser (an
    # escaped script, a broken comment) cannot hide a call. Prose that says "fetch" is refused too (spec/hosted.md).
    for line in js_problems(t, where, house):
        rule = line.split("]")[0]
        if rule in ("[SPC-27.network", "[SPC-27.eval", "[SPC-27.storage", "[SPC-08.worker", "[SPC-24.sdk"):
            add(line)
    return out


# ---------------------------------------------------------------- hosted-v2 SVG pictures and the start (SPC-60)

_SVG_NEVER = re.compile(r"<\s*(?:script|foreignobject|iframe|embed|object|frame|frameset|base|link|meta)(?![a-z0-9_-])|"
                        r"<!\s*(?:doctype|entity)|<\?\s*xml-stylesheet|javascript:|vbscript:|data:text/|@import", re.I | re.A)
_SVG_ON = re.compile(f"(?<![A-Za-z0-9_:.-])on[A-Za-z]+{WS}*=", re.A)
_SVG_HREF = re.compile(f"(?<![A-Za-z0-9_-])(?:xlink:)?href{WS}*={WS}*(?:\"([^\"]*)\"|'([^']*)'|([^ \t\r\n\f>]*))", re.I | re.A)
_SVG_URL = re.compile(f"(?<![A-Za-z0-9_-])url{WS}*\\({WS}*[\"']?([^\"')]*)", re.I | re.A)
_PICTURE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")


def svg_problems(t: str, where: str) -> list[str]:
    """SPC-60.svg: an SVG file is a picture. No code (script, handlers, foreign HTML, frames, javascript:), no XML
    entities or style sheets, and every reference is in the file (`#id`) or one of the bundle's raster pictures."""
    def bad(what: str) -> list[str]:
        return [f"[SPC-60.svg] {where}: {what} (an SVG is a picture: no code, nothing from outside)"]
    tu = html_unescape(t)
    m = _SVG_NEVER.search(tu)
    if m:
        return bad(f"'{m.group(0).strip()[:30]}'")
    m = _SVG_ON.search(tu)
    if m:
        return bad(f"an event handler '{m.group(0)[:30]}'")
    for m in _SVG_HREF.finditer(tu):
        v = next((g for g in m.groups() if g is not None), "")
        if v.startswith("#"):
            continue
        if url_kind(v) != "relative" or not _url_path(v).lower().endswith(_PICTURE_EXT):
            return bad(f"a reference to '{v[:60]}'")
    for m in _SVG_URL.finditer(tu):
        if not m.group(1).strip(" \t\r\n\f").startswith("#"):
            return bad(f"url({m.group(1)[:60]})")
    return []


def _resolve(base: str, u: str) -> str | None:
    """A relative URL of file `base`, as a bundle path (None: leaves the bundle or is not relative)."""
    if url_kind(u) != "relative":
        return None
    v = _url_path(u)
    if not v:
        return None
    parts = [] if v.startswith("/") else base.split("/")[:-1]
    for seg in v.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(seg)
    return "/".join(parts)


_START_TAGS = {("script", "src"), ("link", "href"), ("img", "src"), ("audio", "src"), ("video", "src"),
               ("video", "poster"), ("source", "src"), ("input", "src")}


def static_refs(p: str, t: str) -> list[tuple[str, str]]:
    """What file `p` (text `t`, Latin-1) loads by itself: ("url", a URL) from HTML tags (script, stylesheet,
    picture, sound), CSS url() and @import; from JS static imports ("url", ./x or /x) or ("bare", "three")."""
    refs: list[tuple[str, str]] = []
    ext = extension(p)
    if ext == "html":
        for name, attrs, _raw in tags(t):
            for k, v in attrs:
                if (name, k) in _START_TAGS:
                    refs.append(("url", html_unescape(v)))
    elif ext in ("js", "mjs"):
        code, lits = js_reading(t)
        for m in _IMPORT_FROM_AT.finditer(code):
            lit = _lit_at(lits, m, 1)
            if lit and not lit[1]:
                spec = js_unescape(lit[0])
                if _module_specifier(spec):
                    refs.append(("url", spec))
                elif url_kind(spec) == "relative":
                    refs.append(("bare", spec))
    elif ext == "css":
        c = css_strip_comments(css_unescape(t))
        for pat in (CSS_URL, CSS_IMPORT):
            for m in pat.finditer(c):
                found: str | None = next((g for g in m.groups() if g is not None), None)
                if found is not None:
                    refs.append(("url", found.strip(" \t\r\n\f")))
    return refs


def _engine_of(kind: str, p: str, spec: str, named: dict) -> dict | None:
    """The named engine a reference reaches (a bare specifier through the import map, or a path under _engines/)."""
    if kind == "bare":
        hit = bare_engine(spec)
        return hit[0] if hit and engine_id(hit[0]) in named else None
    q = _resolve(p, spec)
    if q is None or not q.lower().startswith(ENGINE_DIR):
        return None
    for e in named.values():
        if any(q == engine_path(e, f["path"]) for f in e["files"]):
            return e
    return None


def start_bytes(data: dict[str, bytes], entry: str, named: dict | None = None) -> int:
    """Bytes loaded before the game starts: the entry HTML, what its tags load, static imports of those
    scripts and url() / @import of those styles, transitively. A named engine reached counts all its files' bytes
    (engines.json). A file counts once."""
    named = named or {}
    seen: set[str] = set()
    engines: set[str] = set()
    todo = [entry]
    while todo:
        p = todo.pop()
        if p in seen or p not in data:
            continue
        seen.add(p)
        for kind, spec in static_refs(p, data[p].decode("latin-1")):
            e = _engine_of(kind, p, spec, named)
            if e is not None:
                engines.add(engine_id(e))
                continue
            q = _resolve(p, spec) if kind == "url" else None
            if q and q not in seen:
                todo.append(q)
    return sum(len(data[p]) for p in seen) + sum(f["bytes"] for i in engines for f in ENGINE_IDS[i]["files"])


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


def scan(source: str | Path | dict, rules: int = 1) -> Result:
    """`rules`: 1 = hosted-v1, 2 = hosted-v2 (spec/hosted.md). The server's rule set chooses."""
    if rules not in RULE_SETS:
        raise ValueError(f"rules must be one of {RULE_SETS}")
    v2 = rules == 2
    types = TYPES_V2 if v2 else TYPES
    text_types = TEXT_TYPES_V2 if v2 else TEXT_TYPES
    refused = REFUSED_AT_BASIC_V2 if v2 else REFUSED_AT_BASIC
    max_files, max_file = (MAX_FILES_V2, MAX_FILE_V2) if v2 else (MAX_FILES, MAX_FILE)
    problems: list[str] = []
    hints: list[str] = []
    calls: set[str] = set()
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
        m = _read_manifest(raw_manifest, problems, v2)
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
        if v2 and key.startswith(ENGINE_DIR):
            add(f"[SPC-58.engine] {p}: {ENGINE_DIR} is where the player puts the engines named in {MANIFEST}; "
                "leave it out")
        if ext.lower() in refused:
            add(f"[SPC-08.type] {p}: .{ext} is refused at Basic ({refused[ext.lower()]})")
        elif ext not in types:
            add(f"[SPC-08.type] {p}: .{ext or '(none)'} is not an allowed type "
                f"({' '.join(sorted(types))}; lowercase extensions)")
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
    cap = MAX_TOTAL_HOUSE if house else MAX_TOTAL_V2 if v2 else MAX_TOTAL
    sized = True
    if len(files) > max_files:
        add(f"[SPC-08.size] {len(files)} files; at most {max_files} (besides {MANIFEST})")
        sized = False
    if total > cap:
        add(f"[SPC-08.size] {total} bytes in all; at most {cap} ({'house' if house else 'game or tool'})")
        sized = False
    for p in sorted(data, key=lambda s: s.encode("utf-8", "surrogatepass")):
        if len(data[p]) > max_file:
            add(f"[SPC-08.size] {p}: {len(data[p])} bytes; one file is at most {max_file}")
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
            if ext not in types:
                continue
            if not _signature_ok(ext, b):
                what = "valid UTF-8 text without NUL" if ext in text_types else f"a .{ext} file (its first bytes)"
                add(f"[SPC-08.signature] {p}: the content is not {what}")
                continue
            known = ENGINE_FILES.get(hashlib.sha256(b).hexdigest()) if v2 and ext in ("js", "mjs") else None
            if v2 and not known and ext in ("js", "mjs"):
                calls |= sdk_calls(t)
            if known:
                e, f = known
                hints.append(f"[SPC-58.engine] {p}: {e['name']} {e['version']} {f['path']}, a known engine "
                             "(not searched)")
            elif ext == "html":
                for line in html_problems(t, p, house, hints if v2 else None):
                    add(line)
            elif ext in ("js", "mjs") and v2:
                probs, hs = js_check_v2(t, p, house)
                for line in probs:
                    add(line)
                for line in hs:
                    if line not in hints:
                        hints.append(line)
            elif ext in ("js", "mjs"):
                for line in js_problems(t, p, house):
                    add(line)
            elif ext == "css":
                for line in css_problems(t, p):
                    add(line)
            elif ext == "svg":
                for line in svg_problems(t, p):
                    add(line)
        named = {i: ENGINE_IDS[i] for i in (m or {}).get("engines", ()) if i in ENGINE_IDS} if v2 else {}
        if v2:
            for p in sorted(data, key=lambda s: s.encode("utf-8", "surrogatepass")):
                if extension(p) not in ("html", "js", "mjs", "css"):
                    continue
                hinted = False
                for kind, spec in static_refs(p, data[p].decode("latin-1")):
                    if kind == "bare":
                        bare = bare_engine(spec)
                        if bare and engine_id(bare[0]) not in named and not hinted:
                            hinted = True
                            hints.append(f"[SPC-58.engine] {p}: imports '{spec[:60]}': name '{engine_id(bare[0])}' "
                                         f"in {MANIFEST} engines so the player maps it")
                        continue
                    q = _resolve(p, spec)
                    if q and q.lower().startswith(ENGINE_DIR) and _engine_of(kind, p, spec, named) is None:
                        add(f"[SPC-58.engine] {p}: '{spec[:60]}' is not a file of an engine named in {MANIFEST}")
        if v2 and m and m["entry"] in data:
            start = start_bytes(data, m["entry"], named)
            if start > MAX_START_V2:
                add(f"[SPC-08.size] {m['entry']}: {start} bytes before it starts; at most {MAX_START_V2} (the entry, "
                    "what it loads and imports; load the rest later with fetch)")
    manifest = None
    if m is not None:
        # Only files of an allowed type are listed (any other is already SPC-08.type, and never served).
        listed = [{"path": p, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "type": types[extension(p)]}
                  for p, b in sorted(data.items(), key=lambda kv: kv[0].encode("utf-8", "surrogatepass"))
                  if extension(p) in types]
        manifest = {**m, "files": listed}
    digest = digest_of(manifest) if manifest is not None and not problems else None
    out: list[str] = []
    for line in problems:
        line = printable(line)
        if line not in out:
            out.append(line)
    return Result(manifest=manifest, digest=digest, problems=out, hints=[printable(h) for h in hints],
                  calls=sorted(calls))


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
