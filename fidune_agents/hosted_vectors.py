"""Hosted-bundle vectors (spec/vectors/hosted-v1.json), written by vectors.py; the cloud's `hosted-check.ts` replays them.

    {"format": "fidune.hosted-vectors.v1", "spec": "spec/hosted.md", "version": "hosted-v1",
     "cases": [{name, files: {path: b64 | {"$repeat": b64, "times": n}}, expect: {problems: [rule ids], digest?, manifest?}}],
     "entries": [{name, entry: {template, hosted}, release: {kind, profile, level}, digest, expect: [rule ids]}]}

`files` is exactly what an upload carries (hosted.json included); `{"$repeat": b64, "times": n}` is the decoded
chunk repeated n times (big files without a big vector file). `problems` is the sorted set of rule ids; `digest` and
`manifest` are given only for a bundle with no problem. Every rule list below is written by hand; build() raises when
hosted.py disagrees, so the file is never just this code's echo.
"""

from __future__ import annotations

import base64
import copy
import json
from typing import Any

from . import hosted

FORMAT = "fidune.hosted-vectors.v1"
MIB = 1024 * 1024


class Rep:
    """A file of `chunk` repeated `times` times."""
    def __init__(self, chunk: bytes, times: int):
        self.chunk, self.times = chunk, times

    def bytes(self) -> bytes:
        return self.chunk * self.times


def man(**over: Any) -> bytes:
    m = {"format": "fidune.hosted.v1", "kind": "game", "entry": "index.html", "level": "basic", "profile": "local",
         "age": 4, "title": "Test game", "sdk": "1"}
    for k, v in over.items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = v
    return json.dumps(m, indent=2, ensure_ascii=False).encode()


PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
HTML = (b'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        b'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Test</title>\n'
        b'<link rel="stylesheet" href="style.css">\n<script src="game.js" defer></script>\n</head>\n'
        b'<body>\n<p id="say">Ready</p>\n<img src="img/bg.png" alt="">\n</body>\n</html>\n')
JS = b'const say = document.getElementById("say");\nsay.textContent = "Tap to start";\n'
CSS = b"body { margin: 0; background: url(img/bg.png) no-repeat; }\n"
BASE = {"hosted.json": man(), "index.html": HTML, "game.js": JS, "style.css": CSS, "img/bg.png": PNG}


def html(body: bytes = b"", head: bytes = b"") -> bytes:
    return HTML.replace(b"</head>", head + b"</head>").replace(b"</body>", body + b"</body>")


def js(code: bytes) -> bytes:
    return JS + code + b"\n"


def files(*, drop: tuple = (), **over: Any) -> dict:
    """BASE with keyword changes: `index_html=…` (underscores in keys stand for '.'; '__' for '/')."""
    f = copy.copy(BASE)
    for k in drop:
        f.pop(k)
    for k, v in over.items():
        f[k.replace("__", "/").replace("_", ".")] = v
    return f


def add(extra: dict, *, drop: tuple = (), base: dict | None = None) -> dict:
    f = copy.copy(BASE if base is None else base)
    for k in drop:
        f.pop(k)
    f.update(extra)
    return f


AWS = b"AKIA" + b"Z7Q2XK4M9R3T5V8W"
ENTROPY = b"q8Wz3RkP0vLx7Nf2Yb5Tg9Hc1Jd6Ms4Ae8Uo2Ik7Xp"   # 43 characters, 30 distinct, mixed case and digits
GAME_JS_FETCH = js(b'fetch("level.json").then((r) => r.json());')

# (name, files, rule ids). The order of `files` is the upload's order; the checker sorts by path.
CASES: list[tuple[str, dict, list[str]]] = [
    # ---------------------------------------------------------------- accepted
    ("valid-minimal-game", files(), []),
    ("valid-tool", files(hosted_json=man(kind="tool", title="Tip splitter")), []),
    ("valid-house-perf", files(hosted_json=man(kind="house", perf={"fps_min": 30, "memory_mb": 64})), []),
    ("valid-ranked-game", files(hosted_json=man(profile="ranked")), []),
    ("valid-friend-challenge", files(hosted_json=man(profile="friend_challenge", age=9)), []),
    ("valid-every-type", add({"a.jpg": b"\xff\xd8\xff\xe0", "b.jpeg": b"\xff\xd8\xff\xdb", "c.webp": b"RIFF\x00\x00\x00\x00WEBPVP8 ",
                              "d.gif": b"GIF89a\x01\x00", "e.gif": b"GIF87a\x01\x00", "f.woff2": b"wOF2\x00\x01",
                              "g.m4a": b"\x00\x00\x00\x20ftypM4A ", "h.mp3": b"ID3\x04\x00", "i.mp3": b"\xff\xfb\x90\x00",
                              "j.txt": "Thanks to everyone who played.\n".encode(), "k.json": b'{"levels": [1, 2, 3]}',
                              "l.mjs": b"export const level = 1;\n", "m.png": PNG}), []),
    ("valid-upload-order-reversed", dict(reversed(list(BASE.items()))), []),
    ("valid-age-written-4.0", files(hosted_json=man().replace(b'"age": 4', b'"age": 4.0')), []),
    ("valid-bom-html", files(index_html=b"\xef\xbb\xbf" + HTML), []),
    ("valid-outside-link-with-rel", files(index_html=html(b'<a href="https://example.org/about" rel="noopener">About</a>')), []),
    ("valid-svg-namespace-in-js", files(game_js=js(b'document.createElementNS("http://www.w3.org/2000/svg", "svg");')), []),
    ("valid-data-url-image", files(index_html=html(b'<img src="data:image/png;base64,iVBORw0KGgo=" alt="">')), []),
    ("valid-url-in-html-comment", files(index_html=html(b'<!-- <script src="https://cdn.example/x.js"></script> -->')), []),
    ("valid-url-in-js-comment", files(game_js=js(b"// rules from https://example.org/rules (no request is made)")), []),
    ("valid-relative-worker", add({"game.js": js(b'const w = new Worker("worker.js");'), "worker.js": b"onmessage = () => 0;\n"}), []),
    ("valid-worker-new-url", add({"game.js": js(b'new Worker(new URL("./worker.js", import.meta.url), {type: "module"});'),
                                  "worker.js": b"self.onmessage = () => 0;\n"}), []),
    ("valid-relative-import", add({"game.js": js(b'import { level } from "./lib/level.js";\nimport "./lib/setup.js";'),
                                   "lib/level.js": b"export const level = 1;\n", "lib/setup.js": b"export {};\n"}), []),
    ("valid-bare-import-not-remote", files(game_js=js(b'const s = "Greetings from " + "Lisbon";')), []),
    ("valid-fullwidth-fetch-is-another-name", files(game_js=js("const ｆetch = 1;".encode())), []),
    ("valid-fetch-inside-a-longer-name", files(game_js=js(b"prefetchLevels(); fetchy(); myfetch();")), []),
    ("valid-json-data-script", files(index_html=html(b'<script type="application/json" id="levels">{"a": 1}</script>')), []),
    ("valid-settimeout-function", files(game_js=js(b"setTimeout(next, 250); setInterval(() => tick(), 16);")), []),
    ("valid-unicode-title", files(hosted_json=man(title="Réaction ⚡ 反応")), []),
    ("valid-entry-in-a-folder", add({"app/index.html": HTML}, drop=("index.html",),
                                    base=files(hosted_json=man(entry="app/index.html"))), []),
    ("valid-low-entropy-token", files(game_js=js(b'const tokenColor = "' + b"a" * 44 + b'";')), []),
    ("valid-akia-lowercase", files(game_js=js(b'const label = "AKIAzzzzzzzzzzzzzzzz";')), []),
    ("valid-200-files", add({f"a/f{i:03d}.txt": b"x" for i in range(196)}), []),
    ("valid-file-exactly-4-mib", add({"music.mp3": Rep(b"ID3" + b"\x00" * 1021, 4096)}), []),
    ("valid-house-15-mib", add({f"room{i}.png": Rep(PNG + b"\x00" * (1024 - len(PNG)), 3839) for i in range(4)},
                               base=files(hosted_json=man(kind="house"))), []),
    ("valid-game-calls-the-sdk", files(game_js=js(b"await Fidune.start(); await Fidune.finish(moves);")), []),
    ("valid-house-opens-an-experience", files(hosted_json=man(kind="house"),
                                              game_js=js(b'Fidune.ready(); Fidune.openExperience("beelabs.quick-quiz");')), []),
    ("valid-house-form-without-action", files(hosted_json=man(kind="house"),
                                              index_html=html(b'<form><input type="search" autocomplete="off"></form>')), []),
    ("valid-house-place-says-load", add({"place.js": b'export default {"top": "load", "note": "save"};\n'},
                                        base=files(hosted_json=man(kind="house"))), []),
    ("valid-many-bang-closed-comments", add({"notes.html": Rep(b"<!--x--!>", 100000)}), []),
    # ---------------------------------------------------------------- SPC-08.manifest
    ("manifest-missing", files(drop=("hosted.json",)), ["SPC-08.manifest"]),
    ("manifest-not-json", files(hosted_json=b"{format: fidune.hosted.v1}"), ["SPC-08.manifest"]),
    ("manifest-byte-order-mark", files(hosted_json=b"\xef\xbb\xbf" + man()), ["SPC-08.manifest"]),
    ("manifest-duplicate-key", files(hosted_json=man().replace(b'"kind": "game"', b'"kind": "tool", "kind": "game"')),
     ["SPC-08.manifest"]),
    ("manifest-files-given", files(hosted_json=man(files=[])), ["SPC-08.manifest"]),
    ("manifest-unknown-field", files(hosted_json=man(price=0)), ["SPC-08.manifest"]),
    ("manifest-age-5", files(hosted_json=man(age=5)), ["SPC-08.manifest"]),
    ("manifest-age-4.5", files(hosted_json=man().replace(b'"age": 4', b'"age": 4.5')), ["SPC-08.manifest"]),
    ("manifest-sdk-2", files(hosted_json=man(sdk="2")), ["SPC-08.manifest"]),
    ("manifest-format-experience", files(hosted_json=man(format="fidune.experience.v1")), ["SPC-08.manifest"]),
    ("manifest-perf-on-a-game", files(hosted_json=man(perf={"fps_min": 30, "memory_mb": 64})), ["SPC-08.manifest"]),
    ("manifest-title-lone-surrogate", files(hosted_json=man().replace(b'"Test game"', b'"Test \\ud800 game"')),
     ["SPC-08.manifest"]),
    ("manifest-title-control", files(hosted_json=man().replace(b'"Test game"', b'"Test \\u0007 game"')), ["SPC-08.manifest"]),
    ("manifest-title-bidi-override", files(hosted_json=man().replace(b'"Test game"', b'"Test \\u202e game"')),
     ["SPC-08.manifest"]),
    ("manifest-title-bidi-isolate", files(hosted_json=man().replace(b'"Test game"', b'"Test \\u2066game\\u2069"')),
     ["SPC-08.manifest"]),
    ("valid-title-rtl-mark", files(hosted_json=man(title="\u05de\u05e9\u05d7\u05e7 \u200f2")), []),
    ("manifest-title-61", files(hosted_json=man(title="x" * 61)), ["SPC-08.manifest"]),
    ("valid-title-60-emoji", files(hosted_json=man(title="\U0001f3ae" * 60)), []),
    ("manifest-title-61-emoji", files(hosted_json=man(title="\U0001f3ae" * 61)), ["SPC-08.manifest"]),
    ("manifest-over-16-kib", files(hosted_json=man().replace(b"{", b"{" + b" " * 16384, 1)), ["SPC-08.manifest"]),
    ("manifest-entry-htm", files(hosted_json=man(entry="index.htm")), ["SPC-08.manifest"]),
    ("manifest-array", files(hosted_json=b"[]"), ["SPC-08.manifest"]),
    # ---------------------------------------------------------------- SBA-10.level, SPC-11.profile
    ("level-advanced", files(hosted_json=man(level="advanced")), ["SBA-10.level"]),
    ("profile-tool-ranked", files(hosted_json=man(kind="tool", profile="ranked")), ["SPC-11.profile"]),
    ("profile-house-friend-challenge", files(hosted_json=man(kind="house", profile="friend_challenge")), ["SPC-11.profile"]),
    # ---------------------------------------------------------------- SPC-08.path
    ("path-dot-dot", add({"../escape.js": JS}), ["SPC-08.path"]),
    ("path-encoded-dot-dot", add({"..%2fescape.js": JS}), ["SPC-08.path"]),
    ("path-leading-slash", add({"/abs.js": JS}), ["SPC-08.path"]),
    ("path-hidden-env", add({".env": b"KEY=1\n"}), ["SPC-08.path"]),
    ("path-ds-store-uploaded", add({".DS_Store": b"\x00\x00\x00\x01Bud1"}), ["SPC-08.path"]),
    ("path-git-folder", add({".git/config": b"[core]\n"}), ["SPC-08.path"]),
    ("path-unicode", add({"café.js": JS}), ["SPC-08.path"]),
    ("path-space", add({"my game.js": JS}), ["SPC-08.path"]),
    ("path-backslash", add({"img\\bg2.png": PNG}), ["SPC-08.path"]),
    ("path-double-slash", add({"img//bg2.png": PNG}), ["SPC-08.path"]),
    ("path-160-characters", add({"a" * 157 + ".js": JS}), []),
    ("path-161-characters", add({"a" * 158 + ".js": JS}), ["SPC-08.path"]),
    ("path-9-deep", add({"a/b/c/d/e/f/g/h/i.js": JS}), ["SPC-08.path"]),
    ("path-case-collision", add({"Game.js": JS}), ["SPC-08.path"]),
    ("path-manifest-case-collision", add({"HOSTED.json": b"{}"}), ["SPC-08.path"]),
    # ---------------------------------------------------------------- SPC-08.type
    ("type-svg", add({"logo.svg": b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'}), ["SPC-08.type"]),
    ("type-wasm", add({"engine.wasm": b"\x00asm\x01\x00\x00\x00"}), ["SPC-08.type"]),
    ("type-exe", add({"setup.exe": b"MZ\x90\x00"}), ["SPC-08.type"]),
    ("type-no-extension", add({"LICENSE": b"MIT\n"}), ["SPC-08.type"]),
    ("type-uppercase-extension", add({"img/bg2.PNG": PNG}), ["SPC-08.type"]),
    ("type-htm", add({"old.htm": HTML}), ["SPC-08.type"]),
    # ---------------------------------------------------------------- SPC-08.signature
    ("signature-png-holds-html", add({"img/x.png": HTML}), ["SPC-08.signature"]),
    ("signature-empty-png", add({"img/x.png": b""}), ["SPC-08.signature"]),
    ("signature-jpg-is-png", add({"img/x.jpg": PNG}), ["SPC-08.signature"]),
    ("signature-gif", add({"img/x.gif": b"GIF90a"}), ["SPC-08.signature"]),
    ("signature-webp-is-wave", add({"img/x.webp": b"RIFF\x00\x00\x00\x00WAVEfmt "}), ["SPC-08.signature"]),
    ("signature-woff-1", add({"f.woff2": b"wOFF\x00\x01"}), ["SPC-08.signature"]),
    ("signature-m4a", add({"a.m4a": b"\x00\x00\x00\x20moov"}), ["SPC-08.signature"]),
    ("signature-mp3", add({"a.mp3": b"\xff\x1b\x90\x00"}), ["SPC-08.signature"]),
    ("signature-js-not-utf-8", add({"lib.js": b"const s = '\xff\xfe';\n"}), ["SPC-08.signature"]),
    ("signature-js-nul", add({"lib.js": b"const s = 1;\x00\n"}), ["SPC-08.signature"]),
    ("signature-utf-16-html", files(index_html="<!doctype html><p>x</p>".encode("utf-16")), ["SPC-08.signature"]),
    # ---------------------------------------------------------------- SPC-08.size (checked before any scan)
    ("size-one-file-over-4-mib", add({"music.mp3": Rep(b"ID3" + b"\x00" * 1021 + b"\x00", 4096)}), ["SPC-08.size"]),
    # 4 MiB + 1 byte = 4,194,305 = 65 x 64,529
    ("size-file-4-mib-plus-1", add({"music.mp3": Rep(b"ID3" + b"\x00" * 62, 64529)}), ["SPC-08.size"]),
    ("size-game-over-10-mib", add({f"m{i}.mp3": Rep(b"ID3" + b"\x00" * 1021, 3584) for i in range(3)}), ["SPC-08.size"]),
    ("size-house-over-15-mib", add({f"room{i}.png": Rep(PNG + b"\x00" * (1024 - len(PNG)), 3841) for i in range(4)},
                                   base=files(hosted_json=man(kind="house"))), ["SPC-08.size"]),
    ("size-game-15-mib", add({f"room{i}.png": Rep(PNG + b"\x00" * (1024 - len(PNG)), 3839) for i in range(4)}),
     ["SPC-08.size"]),
    ("size-201-files", add({f"a/f{i:03d}.txt": b"x" for i in range(197)}), ["SPC-08.size"]),
    ("size-stops-the-scans", add({"game.js": GAME_JS_FETCH, "big.mp3": Rep(b"ID3" + b"\x00" * 1021, 4097)}),
     ["SPC-08.size"]),
    # ---------------------------------------------------------------- SPC-08.secret
    ("secret-aws-key", files(game_js=js(b'const id = "' + AWS + b'";')), ["SPC-08.secret"]),
    ("secret-aws-session-key", files(game_js=js(b'const id = "ASIA' + b"Q2XK4M9R3T5V8WZ7" + b'";')), ["SPC-08.secret"]),
    ("secret-private-key", add({"k.txt": b"-----BEGIN RSA PRIVATE KEY-----\nMIIBOgIBAAJBAK\n"}), ["SPC-08.secret"]),
    ("secret-jwt", files(game_js=js(b'const t = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N";')),
     ["SPC-08.secret"]),
    ("secret-sk-key", files(game_js=js(b'const k = "sk-proj-' + b"Ab3dEf6hIj9kLm2nOp5q" + b'";')), ["SPC-08.secret"]),
    ("secret-stripe-live", files(game_js=js(b'const k = "sk_live_' + b"4eC39HqLyjWDarjtT1zdp7dc" + b'";')), ["SPC-08.secret"]),
    ("secret-github-token", files(game_js=js(b'const k = "ghp_' + b"A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8" + b'";')),
     ["SPC-08.secret"]),
    ("secret-slack-token", files(game_js=js(b'const k = "xoxb-' + b"1234567890-abcdefghij" + b'";')), ["SPC-08.secret"]),
    ("secret-named-random-value", files(game_js=js(b'const apiKey = "' + ENTROPY + b'";')), ["SPC-08.secret"]),
    ("secret-json-client-secret", add({"config.json": b'{"client_secret": "' + ENTROPY + b'"}'}), ["SPC-08.secret"]),
    ("secret-inside-a-png", add({"img/x.png": PNG + b"tEXtkey\x00" + AWS}), ["SPC-08.secret"]),
    ("secret-in-the-title", files(hosted_json=man(title="Key " + AWS.decode())), ["SPC-08.secret"]),
    ("secret-in-html-comment", files(index_html=html(b"<!-- " + AWS + b" -->")), ["SPC-08.secret"]),
    # ---------------------------------------------------------------- SPC-08.remote
    ("remote-script-src", files(index_html=html(head=b'<script src="https://cdn.example/lib.js"></script>')),
     ["SPC-08.remote"]),
    ("remote-script-protocol-relative", files(index_html=html(head=b"<script src=//cdn.example/lib.js></script>")),
     ["SPC-08.remote"]),
    ("remote-script-backslashes", files(index_html=html(head=b'<script src="\\\\cdn.example/lib.js"></script>')),
     ["SPC-08.remote"]),
    ("remote-script-uppercase-scheme", files(index_html=html(head=b'<SCRIPT SRC="HTTPS://cdn.example/lib.js"></SCRIPT>')),
     ["SPC-08.remote"]),
    ("remote-img-character-reference", files(index_html=html(b'<img src="&#104;ttps&colon;//t.example/p.gif">')),
     ["SPC-08.remote"]),
    ("remote-img-tab-in-scheme", files(index_html=html(b'<img src="ht\ttps://t.example/p.gif">')), ["SPC-08.remote"]),
    ("remote-img-srcset", files(index_html=html(b'<img src="img/bg.png" srcset="img/bg.png 1x, https://t.example/p.png 2x">')),
     ["SPC-08.remote"]),
    ("remote-stylesheet", files(index_html=html(head=b'<link rel="stylesheet" href="https://fonts.example/css">')),
     ["SPC-08.remote"]),
    ("remote-preconnect", files(index_html=html(head=b'<link rel="preconnect" href="https://api.example">')),
     ["SPC-08.remote"]),
    ("remote-iframe", files(index_html=html(b'<iframe src="https://www.example.com/embed"></iframe>')), ["SPC-08.remote"]),
    ("remote-form-action", files(index_html=html(b'<form action="https://collect.example/x"><button>Go</button></form>')),
     ["SPC-08.remote"]),
    ("remote-base-href", files(index_html=html(head=b'<base href="https://cdn.example/">')), ["SPC-08.remote"]),
    ("remote-link-without-rel", files(index_html=html(b'<a href="https://example.org/about">About</a>')), ["SPC-08.remote"]),
    ("remote-meta-refresh", files(index_html=html(head=b'<meta http-equiv="refresh" content="0; url=https://x.example/">')),
     ["SPC-08.remote"]),
    ("remote-style-attribute", files(index_html=html(b'<div style="background:url(https://t.example/p.png)"></div>')),
     ["SPC-08.remote"]),
    ("remote-style-element", files(index_html=html(head=b"<style>@import 'https://fonts.example/a.css';</style>")),
     ["SPC-08.remote"]),
    ("remote-css-url", files(style_css=CSS + b"h1 { background-image: url( 'https://t.example/h.png' ); }\n"),
     ["SPC-08.remote"]),
    ("remote-css-import", files(style_css=b'@import "//fonts.example/a.css";\n' + CSS), ["SPC-08.remote"]),
    ("remote-css-escaped-scheme", files(style_css=CSS + b"p { background: url(\\68 ttps://t.example/p.png); }\n"),
     ["SPC-08.remote"]),
    ("remote-css-image-set", files(style_css=CSS + b'p { background: image-set("https://t.example/p.png" 1x); }\n'),
     ["SPC-08.remote"]),
    ("remote-js-import-from", files(game_js=b'import confetti from "https://cdn.example/confetti.mjs";\n' + JS),
     ["SPC-08.remote"]),
    ("remote-js-dynamic-import", files(game_js=js(b'const m = await import("https://cdn.example/m.js");')),
     ["SPC-08.remote"]),
    ("remote-js-computed-import", files(game_js=js(b"const m = await import(base + name);")), ["SPC-08.remote"]),
    ("remote-js-string-url", files(game_js=js(b'const img = new Image(); img.src = "https://t.example/p.gif";')),
     ["SPC-08.remote"]),
    ("remote-minified-one-liner",
     files(game_js=b'!function(e,t){var n="//cdn.example/x.js",r=e.createElement("script");r.src=n}(document);'),
     ["SPC-08.remote"]),
    ("remote-after-short-comment", files(index_html=html(b"<!--><script src=https://cdn.example/x.js></script>")),
     ["SPC-08.remote"]),
    ("remote-img-char-ref-leading-zeros", files(index_html=html(b'<img src="&#0000104;ttps&#x00003a;//t.example/p.gif">')),
     ["SPC-08.remote"]),
    ("valid-css-unquoted-url-keeps-slashes", files(style_css=CSS + b"p { background: url(img/**/bg.png); }\n"), []),
    ("remote-css-comment-before-image-set-url",
     files(style_css=CSS + b'p { background: image-set(/* hi */"https://t.example/p.png" 1x); }\n'), ["SPC-08.remote"]),
    ("remote-css-import-after-comment", files(style_css=b"/* a */@import/**/'https://fonts.example/a.css';\n" + CSS),
     ["SPC-08.remote"]),
    ("remote-css-after-comment-opener-in-string",
     files(style_css=CSS + b'p::after { content: "/*"; background: url(https://t.example/p.png); }\n'), ["SPC-08.remote"]),
    ("remote-js-identity-escape", files(game_js=js(b'const u = "htt\\ps://t.example/p.gif";')), ["SPC-08.remote"]),
    ("remote-js-escaped-slashes", files(game_js=js(b'const u = "\\/\\/t.example/p.gif";')), ["SPC-08.remote"]),
    ("remote-js-code-point-escape-leading-zeros", files(game_js=js(b'const u = "\\u{000068}ttps://t.example/p.gif";')),
     ["SPC-08.remote"]),
    # ---------------------------------------------------------------- SPC-08.worker
    ("worker-service-worker", files(game_js=js(b'navigator.serviceWorker.register("sw.js");')), ["SPC-08.worker"]),
    ("worker-import-scripts", files(game_js=js(b'importScripts("lib.js");')), ["SPC-08.worker"]),
    ("worker-remote", files(game_js=js(b'new Worker("https://cdn.example/w.js");')), ["SPC-08.remote", "SPC-08.worker"]),
    ("worker-blob", files(game_js=js(b"new Worker(URL.createObjectURL(blob));")), ["SPC-08.worker"]),
    ("worker-shared-computed", files(game_js=js(b"new SharedWorker(workerUrl);")), ["SPC-08.worker"]),
    # ---------------------------------------------------------------- SPC-27.network / .eval / .storage
    ("network-fetch", files(game_js=GAME_JS_FETCH), ["SPC-27.network"]),
    ("network-window-fetch", files(game_js=js(b"const get = window.fetch;")), ["SPC-27.network"]),
    ("network-fetch-unicode-escape", files(game_js=js(b'f\\u0065tch("level.json");')), ["SPC-27.network"]),
    ("network-fetch-hex-escape", files(game_js=js(b'window["\\x66etch"]("level.json");')), ["SPC-27.network"]),
    ("network-xhr", files(game_js=js(b"const x = new XMLHttpRequest();")), ["SPC-27.network"]),
    ("network-websocket", files(game_js=js(b"const s = new WebSocket(address);")), ["SPC-27.network"]),
    ("network-event-source", files(game_js=js(b"new EventSource(feed);")), ["SPC-27.network"]),
    ("network-send-beacon", files(game_js=js(b"navigator.sendBeacon(u, d);")), ["SPC-27.network"]),
    ("network-webrtc", files(game_js=js(b"new RTCPeerConnection(cfg);")), ["SPC-27.network"]),
    ("network-webtransport", files(game_js=js(b"new WebTransport(u);")), ["SPC-27.network"]),
    ("network-connection-info", files(game_js=js(b"const c = navigator . connection;")), ["SPC-27.network"]),
    ("network-in-markup-prose", files(index_html=html(b"<p>Play fetch with the dog.</p>")), ["SPC-27.network"]),
    ("network-in-escaped-script", files(index_html=html(b'<script type="text/plain"><!--<script></script>fetch(u)</script>')),
     ["SPC-27.network"]),
    ("eval-eval", files(game_js=js(b'eval("1 + 1");')), ["SPC-27.eval"]),
    ("eval-new-function", files(game_js=js(b'const f = new Function("a", "return a");')), ["SPC-27.eval"]),
    ("eval-function-call", files(game_js=js(b'Function("return this")();')), ["SPC-27.eval"]),
    ("eval-set-timeout-string", files(game_js=js(b'setTimeout("tick()", 10);')), ["SPC-27.eval"]),
    ("eval-set-interval-template", files(game_js=js(b"setInterval(`tick()`, 10);")), ["SPC-27.eval"]),
    ("eval-document-write", files(game_js=js(b'document.write("<p>hi</p>");')), ["SPC-27.eval"]),
    ("storage-local", files(game_js=js(b'localStorage.setItem("best", 9);')), ["SPC-27.storage"]),
    ("storage-session", files(game_js=js(b'sessionStorage.best = 9;')), ["SPC-27.storage"]),
    ("storage-indexeddb", files(game_js=js(b'indexedDB.open("save");')), ["SPC-27.storage"]),
    ("storage-cookie", files(game_js=js(b'document.cookie = "best=9";')), ["SPC-27.storage"]),
    # ---------------------------------------------------------------- SPC-09.inline, SPC-08.entry
    ("inline-script", files(index_html=html(b'<script>document.title = "x";</script>')), ["SPC-09.inline"]),
    ("inline-module-script-with-fetch", files(index_html=html(b'<script type="module">fetch("x");</script>')),
     ["SPC-09.inline", "SPC-27.network"]),
    ("inline-import-map", files(index_html=html(head=b'<script type="importmap">{"imports": {"a": "./a.js"}}</script>')),
     ["SPC-09.inline"]),
    ("inline-onclick", files(index_html=html(b'<button onclick="go()">Go</button>')), ["SPC-09.inline"]),
    ("inline-javascript-url", files(index_html=html(b'<a href="javascript:go()">Go</a>')), ["SPC-09.inline"]),
    ("inline-javascript-url-entities", files(index_html=html(b'<a href="java&#x09;script&colon;go()">Go</a>')),
     ["SPC-09.inline"]),
    ("inline-srcdoc", files(index_html=html(b'<iframe srcdoc="&lt;p&gt;x&lt;/p&gt;"></iframe>')), ["SPC-09.inline"]),
    ("inline-javascript-url-leading-zeros", files(index_html=html(b'<a href="&#00106;avascript:go()">Go</a>')),
     ["SPC-09.inline"]),
    ("inline-data-script", files(index_html=html(head=b'<script src="data:text/javascript,go()"></script>')),
     ["SPC-09.inline"]),
    ("inline-data-iframe", files(index_html=html(b'<iframe src="data:text/html,&lt;p&gt;x"></iframe>')), ["SPC-09.inline"]),
    ("inline-data-stylesheet", files(index_html=html(head=b'<link rel="stylesheet" href="data:text/css,p{}">')),
     ["SPC-09.inline"]),
    ("inline-css-import-data", files(style_css=b'@import "data:text/css,p{}";\n' + CSS), ["SPC-09.inline"]),
    ("entry-missing", files(drop=("index.html",)), ["SPC-08.entry"]),
    ("entry-names-a-missing-file", files(hosted_json=man(entry="start.html")), ["SPC-08.entry"]),
    ("entry-csp-meta", files(index_html=html(head=b'<meta http-equiv="Content-Security-Policy" content="default-src *">')),
     ["SPC-08.entry"]),
    ("entry-csp-meta-other-page", add({"help.html": html(head=b"<meta http-equiv=content-security-policy content=x>")}),
     ["SPC-08.entry"]),
    # ---------------------------------------------------------------- SPC-24 (house only)
    ("house-password-field", files(hosted_json=man(kind="house"), index_html=html(b'<input type="password" name="p">')),
     ["SPC-24.secure_input"]),
    ("house-credential-autocomplete", files(hosted_json=man(kind="house"),
                                            index_html=html(b'<input name="u" autocomplete="section-a username">')),
     ["SPC-24.secure_input"]),
    ("house-form-action", files(hosted_json=man(kind="house"),
                                index_html=html(b'<form action="pay.html"><button>Pay</button></form>')),
     ["SPC-24.secure_input"]),
    ("house-sdk-start", files(hosted_json=man(kind="house"), game_js=js(b"Fidune.start();")), ["SPC-24.sdk"]),
    ("house-sdk-raw-op", files(hosted_json=man(kind="house"),
                               game_js=js(b'parent.postMessage({fidune: "1", id: 1, op: "finish", args: {}}, "*");')),
     ["SPC-24.sdk"]),
    ("house-sdk-in-markup", files(hosted_json=man(kind="house"), index_html=html(b"<p>Fidune.board()</p>")), ["SPC-24.sdk"]),
    ("game-password-field-allowed", files(index_html=html(b'<input type="password" name="p">')), []),
    ("game-several-problems", files(hosted_json=man(level="advanced"), game_js=GAME_JS_FETCH + b'localStorage.x = 1;\n',
                                    index_html=html(b'<img src="https://t.example/p.gif">')),
     ["SBA-10.level", "SPC-08.remote", "SPC-27.network", "SPC-27.storage"]),
]

# An experience.v1 entry against a release (hosted.entry_problems).
D = "6f" * 32
ENTRIES: list[tuple[str, dict, dict, str, list[str]]] = [
    ("entry-matches", {"template": "browser_game", "hosted": {"manifest": D, "profile": "ranked", "level": "basic"}},
     {"kind": "game", "profile": "ranked", "level": "basic"}, D, []),
    ("entry-house-matches", {"template": "house", "hosted": {"manifest": D, "profile": "local", "level": "basic"}},
     {"kind": "house", "profile": "local", "level": "basic"}, D, []),
    ("entry-other-digest", {"template": "browser_game", "hosted": {"manifest": "0" * 64, "profile": "ranked", "level": "basic"}},
     {"kind": "game", "profile": "ranked", "level": "basic"}, D, ["SPC-08.release"]),
    ("entry-tool-template-for-a-game", {"template": "browser_tool", "hosted": {"manifest": D, "profile": "local", "level": "basic"}},
     {"kind": "game", "profile": "local", "level": "basic"}, D, ["SPC-08.release"]),
    ("entry-other-profile", {"template": "browser_game", "hosted": {"manifest": D, "profile": "local", "level": "basic"}},
     {"kind": "game", "profile": "ranked", "level": "basic"}, D, ["SPC-08.release"]),
]


def _b64(v: Any) -> Any:
    if isinstance(v, Rep):
        return {"$repeat": base64.b64encode(v.chunk).decode(), "times": v.times}
    return base64.b64encode(v).decode()


def decode_files(enc: dict) -> dict[str, bytes]:
    """A vector's `files` back to {path: bytes} (what a port does first)."""
    out = {}
    for p, v in enc.items():
        if isinstance(v, dict):
            out[p] = base64.b64decode(v["$repeat"]) * v["times"]
        else:
            out[p] = base64.b64decode(v)
    return out


def cases() -> list[dict]:
    out, names = [], set()
    for name, fs, want in CASES:
        if name in names:
            raise AssertionError(f"duplicate hosted vector {name}")
        names.add(name)
        plain = {p: (v.bytes() if isinstance(v, Rep) else v) for p, v in fs.items()}
        r = hosted.scan(plain)
        if r.rules != sorted(want):
            raise AssertionError(f"hosted vector {name}: want {sorted(want)}, hosted.py gave {r.problems}")
        expect: dict[str, Any] = {"problems": sorted(want)}
        if not want:
            expect.update(digest=r.digest, manifest=r.manifest)
        out.append({"name": name, "files": {p: _b64(v) for p, v in fs.items()}, "expect": expect})
    by = {c["name"]: c["expect"].get("digest") for c in out}
    # Same files, any upload order, a manifest number written 4.0: one digest (SBA-08, D-21).
    if not by["valid-minimal-game"] == by["valid-upload-order-reversed"] == by["valid-age-written-4.0"]:
        raise AssertionError("hosted vectors: the same files must give the same digest")
    return out


def entries() -> list[dict]:
    out = []
    for name, entry, release, digest, want in ENTRIES:
        got = sorted({p[1:p.index("]")] for p in hosted.entry_problems(entry, release, digest)})
        if got != sorted(want):
            raise AssertionError(f"hosted entry vector {name}: want {want}, got {got}")
        out.append({"name": name, "entry": entry, "release": release, "digest": digest, "expect": sorted(want)})
    return out


def doc() -> dict:
    return {"format": FORMAT, "spec": "spec/hosted.md", "version": hosted.SPEC_VERSION,
            "limits": {"total_bytes": hosted.MAX_TOTAL, "total_bytes_house": hosted.MAX_TOTAL_HOUSE,
                       "file_bytes": hosted.MAX_FILE, "files": hosted.MAX_FILES, "manifest_bytes": hosted.MAX_MANIFEST,
                       "path_chars": hosted.MAX_PATH, "path_segments": hosted.MAX_DEPTH},
            "cases": cases(), "entries": entries()}
