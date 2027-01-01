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

from fidune_agents import hosted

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
    # ---------------------------------------------------------------- security review 2026-12-20
    # H1: a script or stylesheet is loaded only from a file of its own type (.txt/.json/.css are never scanned as JS).
    ("h1-script-src-txt", add({"index.html": html(head=b'<script src="lib.txt"></script>'), "lib.txt": b"fetch(1)\n"}),
     ["SPC-09.type"]),
    ("h1-script-src-json", add({"index.html": html(head=b'<script src="data/level.json?v=2"></script>'),
                                "data/level.json": b"{}\n"}), ["SPC-09.type"]),
    ("h1-script-src-css", files(index_html=html(head=b'<script src="style.css"></script>')), ["SPC-09.type"]),
    ("h1-script-src-entity-txt", add({"index.html": html(head=b'<script src="lib&#46;txt"></script>'),
                                      "lib.txt": b"x\n"}), ["SPC-09.type"]),
    ("valid-h1-script-src-mjs-query", add({"index.html": html(head=b'<script type="module" src="./m.mjs?v=1#a"></script>'),
                                           "m.mjs": JS}), []),
    ("h1-module-preload-txt", add({"index.html": html(head=b'<link rel="modulepreload" href="m.txt">'), "m.txt": b"x\n"}),
     ["SPC-09.type"]),
    ("h1-preload-as-script-json", add({"index.html": html(head=b'<link rel="preload" as="script" href="a.json">'),
                                       "a.json": b"{}\n"}), ["SPC-09.type"]),
    ("h1-stylesheet-txt", add({"index.html": html(head=b'<link rel="Stylesheet alternate" href="skin.txt">'),
                               "skin.txt": b"p{}\n"}), ["SPC-09.type"]),
    ("valid-h1-preload-image", files(index_html=html(head=b'<link rel="preload" as="image" href="img/bg.png">')), []),
    ("h1-worker-txt", add({"game.js": js(b'new Worker("w.txt");'), "w.txt": b"x\n"}), ["SPC-09.type"]),
    ("h1-worker-new-url-json", add({"game.js": js(b'new Worker(new URL("./w.json", import.meta.url));'), "w.json": b"{}\n"}),
     ["SPC-09.type"]),
    ("h1-import-from-txt", add({"game.js": js(b'import { a } from "./lib.txt";'), "lib.txt": b"x\n"}), ["SPC-09.type"]),
    ("h1-import-side-effect-css", files(game_js=js(b'import "./style.css";')), ["SPC-09.type"]),
    ("h1-dynamic-import-json", add({"game.js": js(b'await import("../data/a.json");'), "data/a.json": b"{}\n"}),
     ["SPC-09.type"]),
    ("valid-h1-bare-specifier-prose", files(game_js=js(b'say.textContent = "Made from \'scratch\'";')), []),
    ("h1-css-import-txt", add({"style.css": b'@import "skin.txt";\n' + CSS, "skin.txt": b"p{}\n"}), ["SPC-09.type"]),
    ("h1-css-import-url-js", files(style_css=b"@import url(game.js);\n" + CSS), ["SPC-09.type"]),
    ("valid-h1-css-import-url-css", add({"style.css": b"@import url('more.css');\n" + CSS, "more.css": CSS}), []),
    # M1: JS is read twice, as written and with comments blanked; a template literal after the names counts.
    ("m1-import-comment-remote", files(game_js=js(b'import/**/("https://cdn.example/m.js");')), ["SPC-08.remote"]),
    ("m1-import-line-comment-computed", files(game_js=js(b"import//x\n(base + name);")), ["SPC-08.remote"]),
    ("m1-function-comment", files(game_js=js(b'Function/* x */("return 1")();')), ["SPC-27.eval"]),
    ("m1-function-template", files(game_js=js(b"Function`return 1`;")), ["SPC-27.eval"]),
    ("m1-set-timeout-comment-string", files(game_js=js(b'setTimeout/**/("go()", 9);')), ["SPC-27.eval"]),
    ("m1-set-interval-template", files(game_js=js(b"setInterval`go()`;")), ["SPC-27.eval"]),
    ("m1-worker-comment-remote", files(game_js=js(b'new Worker/**/("https://cdn.example/w.js");')),
     ["SPC-08.remote", "SPC-08.worker"]),
    ("m1-worker-template", files(game_js=js(b"new Worker`w.js`;")), ["SPC-08.worker"]),
    ("m1-import-template", files(game_js=js(b"import`./m.js`;")), ["SPC-08.remote"]),
    ("valid-m1-url-after-line-comment-text", files(game_js=js(b'const ns = "http://www.w3.org/2000/svg"; // a namespace')),
     []),
    ("valid-m1-glob-in-string", files(game_js=js(b'const g = "img/*.png"; const h = "*/";')), []),
    # M2: WebAssembly (the player CSP has no 'wasm-unsafe-eval'; the scan names it early).
    ("m2-webassembly", files(game_js=js(b"WebAssembly.instantiate(bytes);")), ["SPC-27.eval"]),
    ("m2-webassembly-escaped", files(game_js=js(b'globalThis["Web\\x41ssembly"].compile(b);')), ["SPC-27.eval"]),
    # M3: inline SVG and MathML are refused at Basic; an <img> of a data:image/svg+xml URL is an image.
    ("m3-inline-svg", files(index_html=html(b'<svg viewBox="0 0 1 1"><circle r="1"/></svg>')), ["SPC-09.inline"]),
    ("m3-inline-svg-script", files(index_html=html(b'<svg><script href="game.js"/></svg>')), ["SPC-09.inline"]),
    ("m3-inline-math", files(index_html=html(b"<MATH><mi>x</mi></MATH>")), ["SPC-09.inline"]),
    ("valid-m3-img-data-svg", files(index_html=html(b'<img alt="" src="data:image/svg+xml,%3Csvg%3E%3C/svg%3E">')), []),
    ("valid-m3-svg-in-prose", files(index_html=html(b"<p>Draw an svg or do the math</p>")), []),
    # M4: other schemes at the start of a JS string.
    ("m4-js-data-html", files(game_js=js(b'frame.src = "data:text/html,<p>x</p>";')), ["SPC-09.inline"]),
    ("m4-js-data-svg", files(game_js=js(b'img.src = "data:image/svg+xml,<svg></svg>";')), ["SPC-09.inline"]),
    ("valid-m4-js-data-png", files(game_js=js(b'img.src = "data:image/png;base64,iVBORw0KGgo=";')), []),
    ("valid-m4-js-data-font", files(game_js=js(b"const f = 'data:font/woff2;base64,d09GMg==';")), []),
    ("m4-js-blob", files(game_js=js(b"location.href = `blob:${u}`;")), ["SPC-09.inline"]),
    ("m4-js-javascript", files(game_js=js(b"a.href = ' JavaScript:go()';")), ["SPC-09.inline"]),
    ("m4-js-file", files(game_js=js(b'location = "file:///etc/hosts";')), ["SPC-08.remote"]),
    ("m4-js-about", files(game_js=js(b'frame.src = "about:blank";')), ["SPC-08.remote"]),
    ("m4-js-fidune", files(game_js=js(b'location = "fidune://open/agent";')), ["SPC-08.remote"]),
    ("m4-js-fidune-exp", files(game_js=js(b'location = "FIDUNE-EXP://abc/index.html";')), ["SPC-08.remote"]),
    ("m4-js-escaped-scheme", files(game_js=js(b'location = "\\x61bout:blank";')), ["SPC-08.remote"]),
    # M8: an outside link is https: with rel="noopener".
    ("m8-outside-link-http", files(index_html=html(b'<a href="http://example.org" rel="noopener">x</a>')),
     ["SPC-08.remote"]),
    ("m8-outside-link-no-noopener", files(index_html=html(b'<a href="https://example.org" rel="external">x</a>')),
     ["SPC-08.remote"]),
    ("m8-outside-link-no-rel", files(index_html=html(b'<a href="https://example.org">x</a>')), ["SPC-08.remote"]),
    ("m8-outside-link-protocol-relative", files(index_html=html(b'<a href="//example.org" rel="noopener">x</a>')),
     ["SPC-08.remote"]),
    ("m8-outside-link-mailto", files(index_html=html(b'<a href="mailto:a@example.org" rel="noopener">x</a>')),
     ["SPC-08.remote"]),
    ("valid-m8-outside-link-https-noopener", files(index_html=html(
        b'<a href=" HTTPS://example.org/a" rel="noreferrer NOOPENER" target="_blank">x</a>')), []),
    ("m8-area-https", files(index_html=html(b'<map><area href="https://example.org" rel="noopener"></map>')),
     ["SPC-08.remote"]),
    # M9/M10: manifest bytes and keys as every port must read them.
    ("m9-manifest-bom-bytes", files(hosted_json=b"\xef\xbb\xbf" + man()), ["SPC-08.manifest"]),
    ("m9-manifest-escaped-duplicate-key", files(hosted_json=man().replace(b'"title"', b'"t\\u0069tle": "x", "title"')),
     ["SPC-08.manifest"]),
    ("m9-manifest-proto-key", files(hosted_json=man().replace(b'"sdk"', b'"__proto__": {}, "sdk"')), ["SPC-08.manifest"]),
    ("m9-manifest-constructor-key", files(hosted_json=man().replace(b'"sdk"', b'"constructor": 1, "sdk"')),
     ["SPC-08.manifest"]),
    ("m9-manifest-to-string-key", files(hosted_json=man().replace(b'"sdk"', b'"toString": "x", "sdk"')),
     ["SPC-08.manifest"]),
    ("m9-manifest-kind-constructor", files(hosted_json=man(kind="constructor")), ["SPC-08.manifest"]),
    ("m10-kelvin-is-not-k", files(game_js=js(b'const s = "lin\xe2\x84\xaa";')), []),
    ("m10-tag-name-non-ascii", files(index_html=html(b"<\xc5\xbfcript>fetch(1)</\xc5\xbfcript>")), ["SPC-27.network"]),
    # L1: a path that is a file and a folder.
    ("l1-file-and-folder", add({"lib": b"x", "lib/a.js": JS}), ["SPC-08.path", "SPC-08.type"]),
    ("l1-file-and-folder-case", add({"Lib.js": JS, "lib.js/a.js": JS}), ["SPC-08.path"]),
    ("l1-manifest-as-folder", add({"hosted.json/a.js": JS}), ["SPC-08.path"]),
    # L7: @import url(…) unquoted, like the quoted form.
    ("l7-css-import-url-data", files(style_css=b"@import url(data:text/css,p{});\n" + CSS), ["SPC-09.inline"]),
    ("l7-css-import-url-data-quoted", files(style_css=b'@import url("data:text/css,p{}");\n' + CSS), ["SPC-09.inline"]),
    ("l7-css-import-url-remote", files(style_css=b"@import url(//fonts.example/a.css);\n" + CSS), ["SPC-08.remote"]),
    ("l7-css-import-url-escaped", files(style_css=b"@import u\\72l(data:text/css,p{});\n" + CSS), ["SPC-09.inline"]),
]

# 130-ip AC05, 079-ip AC14: a house opens no outside link; a game keeps its (valid-outside-link-*).
# hosted-v1.json is frozen (tests/test_schema_rev5.py), so these are spec/vectors/hosted-link-v1.json, same shape.
LINK_CASES: list[tuple[str, dict, list[str]]] = [
    ("house-outside-link", files(hosted_json=man(kind="house"),
                                 index_html=html(b'<a href="https://example.org/about" rel="noopener">About</a>')),
     ["SPC-24.link"]),
    ("house-outside-link-case", files(hosted_json=man(kind="house"),
                                      index_html=html(b'<A HREF=" HTTPS://example.org" REL="nofollow noopener">x</A>')),
     ["SPC-24.link"]),
    ("house-outside-link-http", files(hosted_json=man(kind="house"),
                                      index_html=html(b'<a href="http://example.org" rel="noopener">x</a>')),
     ["SPC-08.remote"]),
    ("valid-house-relative-link", files(hosted_json=man(kind="house"), index_html=html(b'<a href="#top">Top</a>')), []),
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


def cases(which: list[tuple[str, dict, list[str]]] | None = None) -> list[dict]:
    out, names = [], set()
    for name, fs, want in (CASES if which is None else which):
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
    if which is not None:
        return out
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


# ---------------------------------------------------------------- hosted-v2 (spec/hosted.md "hosted-v2")

GLB = b"glTF" + (2).to_bytes(4, "little") + (20).to_bytes(4, "little") + b"\x00" * 8
WAV = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 24
OGG = b"OggS\x00\x02" + b"\x00" * 20
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4" fill="#f00"/></svg>\n'
def _engine_bytes(rel: str) -> bytes:
    """A vendored engine file by its package path ("three-0.170.0/build/three.module.min.js"). The clone keeps it as
    fidune_agents/engines/<name>-<version>/files/<sha256> (engines.json), so no folder git leaves out holds it."""
    from fidune_agents import paths
    root = paths.need_clone("vectors")
    folder, path = rel.split("/", 1)
    e = next(e for e in hosted.ENGINES if f"{e['name']}-{e['version']}" == folder)
    f = next(f for f in e["files"] if f["path"] == path)
    return (root / "fidune_agents" / "engines" / folder / "files" / f["sha256"]).read_bytes()


def big_png(size: int) -> Rep:
    """A PNG-signed file of `size` bytes (a multiple of 64) as a 64-byte chunk repeated: small in the vector file."""
    assert size % 64 == 0
    return Rep(PNG + b"\x00" * (64 - len(PNG)), size // 64)


def man_engines(*ids: str) -> bytes:
    return man().replace(b'"sdk": "1"', b'"sdk": "1",\n  "engines": ' + json.dumps(list(ids)).encode())


def _scene(base: str) -> bytes:
    return (f'import * as THREE from "./{base}build/three.module.min.js";\n'
            f'import {{ mergeVertices }} from "./{base}examples/jsm/utils/BufferGeometryUtils.js";\n'
            'fetch("models/room.glb").then(r => r.arrayBuffer());\nconst scene = new THREE.Scene();\n').encode()


def cases_v2() -> list[tuple[str, dict, list[str], list[str]]]:
    """(name, files, problems, hints): hosted-v2 cases, every list written by hand."""
    bgu = _engine_bytes("three-0.170.0/examples/jsm/utils/BufferGeometryUtils.js")
    scene_html = html(head=b'<script type="module" src="scene.js"></script>')
    return [
        # words are hints
        ("v2-word-in-a-comment", files(game_js=js(b"// we never fetch, eval or use localStorage")), [],
         ["SPC-27.eval", "SPC-27.network", "SPC-27.storage"]),
        ("v2-word-in-a-text", files(game_js=js(b'say.title = "No WebSocket, no serviceWorker";')), [],
         ["SPC-08.worker", "SPC-27.network"]),
        ("v2-prose-in-html", files(index_html=html(body=b"<p>It does not fetch anything.</p>")), [], ["SPC-27.network"]),
        ("v2-storage-in-code", files(game_js=js(b'localStorage.setItem("best", "3");')), [], ["SPC-27.storage"]),
        ("v2-address-in-a-text", files(game_js=js(b'say.title = "see https://example.com/credits";')), [],
         ["SPC-08.remote"]),
        ("v2-data-in-a-text", files(game_js=js(b'if (u.slice(0, 5) === "data:") {}')), [], ["SPC-09.inline"]),
        # own files
        ("v2-fetch-own-file", files(game_js=js(b'fetch("levels/1.json"); fetch(`./lv${n}.json`); fetch(u);')), [], []),
        ("v2-xhr-own-file", files(game_js=js(b'x.open("GET", "models/cat.glb");')), [], []),
        # still refused
        ("v2-fetch-remote", files(game_js=js(b'fetch("https://api.example/score");')), ["SPC-08.remote"], []),
        ("v2-xhr-remote", files(game_js=js(b'x.open("POST", "//x.example/a");')), ["SPC-08.remote"], []),
        ("v2-import-remote", files(game_js=js(b'import t from "https://cdn.example/t.js";')), ["SPC-08.remote"], []),
        ("v2-websocket", files(game_js=js(b"const s = new WebSocket(u);")), ["SPC-27.network"], []),
        ("v2-eval", files(game_js=js(b"eval(s);")), ["SPC-27.eval"], []),
        ("v2-wasm", files(game_js=js(b"WebAssembly.instantiate(b);")), ["SPC-27.eval"], []),
        ("v2-service-worker", files(game_js=js(b'navigator.serviceWorker.register("sw.js");')), ["SPC-08.worker"], []),
        ("v2-javascript-url", files(game_js=js(b'a.href = "javascript:go()";')), ["SPC-09.inline"], []),
        ("v2-inline-handler", files(index_html=html(body=b'<button onclick="go()">Go</button>')), ["SPC-09.inline"], []),
        # 130-ip AC05: a house opens no outside link under hosted-v2 too; a game keeps it
        ("v2-house-outside-link", files(hosted_json=man(kind="house"),
                                        index_html=html(body=b'<a href="https://example.org" rel="noopener">x</a>')),
         ["SPC-24.link"], []),
        ("v2-game-outside-link", files(index_html=html(body=b'<a href="https://example.org" rel="noopener">x</a>')), [], []),
        ("v2-remote-script-tag", files(index_html=html(head=b'<script src="https://cdn.example/a.js"></script>')),
         ["SPC-08.remote"], []),
        ("v2-secret-in-a-comment", files(game_js=js(b'// "' + AWS + b'"')), ["SPC-08.secret"], []),
        # the reading
        ("v2-quote-in-a-regex", files(game_js=js(b"const q = /'/g; new WebSocket(u);")), ["SPC-27.network"], []),
        ("v2-comment-sign-in-a-string", files(game_js=js(b'const s = "/*"; eval(s); // */')), ["SPC-27.eval"], []),
        ("v2-code-in-a-template", files(game_js=js(b"t = `a ${ {k: `b ${eval(s)}`}.k } c`;")), ["SPC-27.eval"], []),
        ("v2-unclosed-string", files(game_js=js(b'const s = "open\nnew WebSocket(u);')), ["SPC-27.network"], []),
        # files and limits
        ("v2-new-types", add({"models/cat.glb": GLB, "snd/purr.wav": WAV, "snd/song.ogg": OGG, "img/logo.svg": SVG}), [], []),
        ("v2-disguised-glb", add({"models/cat.glb": PNG}), ["SPC-08.signature"], []),
        ("v2-wasm-file", add({"a.wasm": b"\x00asm\x01\x00\x00\x00"}), ["SPC-08.type"], []),
        ("v2-svg-script", add({"img/bad.svg": b"<svg><script>go()</script></svg>"}), ["SPC-60.svg"], []),
        ("v2-svg-outside", add({"img/bad.svg": b'<svg><image href="https://x.example/a.png"/></svg>'}), ["SPC-60.svg"], []),
        ("v2-svg-handler", add({"img/bad.svg": b'<svg onload="go()"/>'}), ["SPC-60.svg"], []),
        ("v2-svg-entity", add({"img/bad.svg": b'<!DOCTYPE svg [<!ENTITY x "y">]><svg>&x;</svg>'}), ["SPC-60.svg"], []),
        ("v2-300-files-20-mb", add({f"art/{i:03}.png": big_png(68 * 1024) for i in range(300)}), [], []),
        ("v2-1001-files", add({f"a/{i}.png": PNG for i in range(1001)}), ["SPC-08.size"], []),
        ("v2-one-file-of-15-mib", add({"a.png": big_png(15 * MIB)}), [], []),
        ("v2-one-file-over-15-mib", add({"a.png": big_png(15 * MIB + 64)}), ["SPC-08.size"], []),
        ("v2-32-mib", add({f"a/{i}.png": big_png(8 * MIB) for i in range(4)}), ["SPC-08.size"], []),
        ("v2-before-it-starts", add({"img/a.png": big_png(8 * MIB), "img/b.png": big_png(8 * MIB)},
                                    base=files(index_html=html(body=b'<img src="img/a.png" alt=""><img src="img/b.png" alt="">'))),
         ["SPC-08.size"], []),
        # engines
        ("v2-known-engine-uploaded", add({"lib/utils.js": bgu}), [], ["SPC-58.engine"]),
        ("v2-named-engine", add({"scene.js": _scene("_engines/three-0.170.0/")},
                                base=files(hosted_json=man_engines("three@0.170.0"), index_html=scene_html)), [], []),
        ("v2-unknown-engine", files(hosted_json=man_engines("three@0.171.0")), ["SPC-58.engine"], []),
        ("v2-engine-path-not-named", add({"scene.js": _scene("_engines/three-0.170.0/")},
                                         base=files(index_html=scene_html)), ["SPC-58.engine"], []),
        ("v2-file-under-engines", add({"_engines/three-0.170.0/build/three.module.min.js": b"// mine\n"},
                                      base=files(hosted_json=man_engines("three@0.170.0"))), ["SPC-58.engine"], []),
        ("v2-bare-engine-import", files(game_js=js(b'import * as THREE from "three";')), [], ["SPC-58.engine"]),
        ("v2-engines-not-a-list", files(hosted_json=man_engines().replace(b"[]", b'"three"')), ["SPC-08.manifest"], []),
    ]


ENTRY_HINTS: list[tuple[str, dict, list[str], list[str]]] = [
    ("entry-saves-without-progress", {"services": ["attempts"]}, ["ready", "save", "load", "start"], ["SPC-10.services"]),
    ("entry-saves-with-progress", {"services": ["progress", "attempts"]}, ["save", "load", "start"], []),
    ("entry-opens-only", {}, ["ready", "openAgent"], []),
    ("entry-board-without-rankings", {"services": ["attempts"]}, ["finish", "board"], ["SPC-10.services"]),
]


def _rule_ids(lines: list[str]) -> list[str]:
    return sorted({x[1:x.index("]")] for x in lines})


def cases_v2_doc() -> list[dict]:
    out, names = [], set()
    for name, fs, want, want_hints in cases_v2():
        if name in names:
            raise AssertionError(f"duplicate hosted-v2 vector {name}")
        names.add(name)
        plain = {p: (v.bytes() if isinstance(v, Rep) else v) for p, v in fs.items()}
        r = hosted.scan(plain, rules=2)
        if r.rules != sorted(want) or _rule_ids(r.hints) != sorted(want_hints):
            raise AssertionError(f"hosted-v2 vector {name}: want {sorted(want)} / hints {sorted(want_hints)}, "
                                 f"hosted.py gave {r.problems} / {r.hints}")
        expect: dict[str, Any] = {"problems": sorted(want), "hints": sorted(want_hints), "calls": r.calls}
        if not want:
            expect.update(digest=r.digest, manifest=r.manifest)
        out.append({"name": name, "files": {p: _b64(v) for p, v in fs.items()}, "expect": expect})
    return out


def entry_hints_doc() -> list[dict]:
    out = []
    for name, entry, calls, want in ENTRY_HINTS:
        got = _rule_ids(hosted.entry_hints(entry, calls))
        if got != sorted(want):
            raise AssertionError(f"hosted-v2 entry vector {name}: want {want}, got {got}")
        out.append({"name": name, "entry": entry, "calls": calls, "expect": sorted(want)})
    return out


def doc_v2() -> dict:
    """spec/vectors/hosted-v2.json: `scan(files, rules=2)` (a server on rule set 2 replays it)."""
    return {"format": FORMAT, "spec": "spec/hosted.md", "version": "hosted-v2", "rules": 2,
            "limits": {"total_bytes": hosted.MAX_TOTAL_V2, "total_bytes_house": hosted.MAX_TOTAL_HOUSE,
                       "file_bytes": hosted.MAX_FILE_V2, "files": hosted.MAX_FILES_V2, "start_bytes": hosted.MAX_START_V2,
                       "manifest_bytes": hosted.MAX_MANIFEST, "path_chars": hosted.MAX_PATH,
                       "path_segments": hosted.MAX_DEPTH},
            "types": hosted.TYPES_V2,
            "engines": "fidune_agents/engines.json",
            "cases": cases_v2_doc(), "entry_hints": entry_hints_doc()}


def doc() -> dict:
    return {"format": FORMAT, "spec": "spec/hosted.md", "version": hosted.SPEC_VERSION,
            "limits": {"total_bytes": hosted.MAX_TOTAL, "total_bytes_house": hosted.MAX_TOTAL_HOUSE,
                       "file_bytes": hosted.MAX_FILE, "files": hosted.MAX_FILES, "manifest_bytes": hosted.MAX_MANIFEST,
                       "path_chars": hosted.MAX_PATH, "path_segments": hosted.MAX_DEPTH},
            "cases": cases(), "entries": entries()}


def doc_links() -> dict:
    """spec/vectors/hosted-link-v1.json: cases added to hosted-v1 after it was frozen (SPC-24.link)."""
    if {n for n, _, _ in LINK_CASES} & {n for n, _, _ in CASES}:
        raise AssertionError("hosted-link vectors: a name already in hosted-v1.json")
    return {"format": FORMAT, "spec": "spec/hosted.md", "version": hosted.SPEC_VERSION, "extends": "hosted-v1.json",
            "cases": cases(LINK_CASES)}
