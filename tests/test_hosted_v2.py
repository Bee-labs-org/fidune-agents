"""hosted-v2 (B159, BRD-STU STD-96, SPC-56, SPC-57): the upload check looks for danger, not for words.

Plan plans/20270101-0827-b159-upload-check D3-D6. `scan(files, rules=2)`: a word alone never refuses; a word in a
comment or a text is a hint (`Result.hints`), which never blocks. Still refused: code, styles or frames from another
address, hidden keys, broken or disguised files, service workers, what cannot work on the phone. v1 is unchanged.
"""

import unittest

from fidune_agents import hosted
from tools.hosted_vectors import BASE, html, js


def v2(**over) -> hosted.Result:
    f = dict(BASE)
    for k, v in over.items():
        f[k.replace("__", "/").replace("_", ".")] = v
    return hosted.scan(f, rules=2)


def hint_rules(r: hosted.Result) -> list[str]:
    return sorted({h[1:h.index("]")] for h in r.hints})


class WordsAreHints(unittest.TestCase):
    """STD-96: nothing is refused for a word alone."""

    def test_v1_is_unchanged(self):
        f = dict(BASE, **{"game.js": js(b"// we never fetch anything")})
        self.assertEqual(hosted.scan(f).rules, ["SPC-27.network"])
        self.assertEqual(hosted.scan(f, rules=1).rules, ["SPC-27.network"])
        self.assertEqual(hosted.scan(f).hints, [])

    def test_a_word_in_a_comment_is_a_hint(self):
        r = v2(game_js=js(b"// loaders call fetch( url ) and new WebSocket(u); eval is never used\n/* localStorage */"))
        self.assertEqual(r.rules, [])
        self.assertIsNotNone(r.digest, "a hint never blocks")
        self.assertEqual(hint_rules(r), ["SPC-27.eval", "SPC-27.network", "SPC-27.storage"])
        self.assertTrue(all("a comment or a text" in h for h in r.hints), r.hints)

    def test_a_word_in_a_text_is_a_hint(self):
        r = v2(game_js=js(b'say.textContent = "No WebSocket, no eval(), no serviceWorker here";'))
        self.assertEqual(r.rules, [])
        self.assertEqual(hint_rules(r), ["SPC-08.worker", "SPC-27.eval", "SPC-27.network"])

    def test_prose_in_html_is_a_hint(self):
        r = v2(index_html=html(body=b"<p>This game does not fetch anything or use localStorage.</p>"))
        self.assertEqual(r.rules, [])
        self.assertEqual(hint_rules(r), ["SPC-27.network", "SPC-27.storage"])

    def test_one_hint_per_rule_per_file(self):
        r = v2(game_js=js(b"// fetch\n// fetch again\n// XMLHttpRequest"))
        self.assertEqual(len([h for h in r.hints if h.startswith("[SPC-27.network] game.js")]), 1)


class OwnFiles(unittest.TestCase):
    """SPC-56: a game may read its own files; never anything from outside."""

    def test_fetch_of_its_own_file_passes(self):
        for code in (b'fetch("levels/1.json").then(r => r.json());', b"fetch(url);", b"fetch(`./lv${n}.json`);",
                     b'const x = new XMLHttpRequest(); x.open("GET", "models/cat.glb");'):
            r = v2(game_js=js(code))
            self.assertEqual(r.rules, [], code)
            self.assertEqual(r.hints, [], code)

    def test_a_load_from_another_address_is_refused(self):
        for code in (b'fetch("https://api.example/score");', b"fetch( 'http://x.example/a' );",
                     b'fetch(`//cdn.example/a.json`);', b'x.open("GET", "https://x.example/a");',
                     b'import three from "https://cdn.example/three.js";', b'import("https://cdn.example/a.js");'):
            self.assertIn("SPC-08.remote", v2(game_js=js(code)).rules, code)
        self.assertEqual(v2(game_js=js(b'new Worker("https://x.example/w.js");')).rules, ["SPC-08.worker"])

    def test_an_address_in_a_text_is_a_hint(self):
        r = v2(game_js=js(b'say.title = "Made with love, see https://example.com/credits";'))
        self.assertEqual(r.rules, [])
        self.assertEqual(hint_rules(r), ["SPC-08.remote"])

    def test_html_and_css_from_another_address_stay_refused(self):
        self.assertEqual(v2(index_html=html(head=b'<script src="https://cdn.example/a.js"></script>')).rules,
                         ["SPC-08.remote"])
        self.assertEqual(v2(style_css=b'@import "https://fonts.example/a.css";\n').rules, ["SPC-08.remote"])
        self.assertEqual(v2(index_html=html(body=b'<iframe src="https://x.example/"></iframe>')).rules,
                         ["SPC-08.remote"])


class StillRefused(unittest.TestCase):
    """SPC-57: what is dangerous, or cannot work on the phone, is still refused in live code."""

    def test_no_server_to_reach(self):
        for code in (b"const s = new WebSocket(u);", b"new EventSource(u);", b"navigator.sendBeacon(u, d);",
                     b"new RTCPeerConnection();", b"new WebTransport(u);", b"navigator.connection.type;"):
            self.assertEqual(v2(game_js=js(code)).rules, ["SPC-27.network"], code)

    def test_code_from_text(self):
        for code in (b"eval(s);", b'new Function("a", s);', b'setTimeout("go()", 5);', b"document.write(s);",
                     b"WebAssembly.instantiate(b);"):
            self.assertEqual(v2(game_js=js(code)).rules, ["SPC-27.eval"], code)

    def test_service_workers(self):
        self.assertEqual(v2(game_js=js(b'navigator.serviceWorker.register("sw.js");')).rules, ["SPC-08.worker"])
        self.assertEqual(v2(game_js=js(b'importScripts("a.js");')).rules, ["SPC-08.worker"])

    def test_inline_code_stays_refused(self):
        self.assertEqual(v2(index_html=html(body=b'<button onclick="go()">Go</button>')).rules, ["SPC-09.inline"])
        self.assertEqual(v2(index_html=html(body=b"<script>go()</script>")).rules, ["SPC-09.inline"])
        self.assertEqual(v2(game_js=js(b'a.href = "javascript:go()";')).rules, ["SPC-09.inline"])

    def test_hidden_keys(self):
        self.assertEqual(v2(game_js=js(b'// "AKIAZ7Q2XK4M9R3T5V8W"')).rules, ["SPC-08.secret"])


class StorageUntilSpc59(unittest.TestCase):
    def test_storage_in_code_passes_with_a_hint(self):
        r = v2(game_js=js(b'localStorage.setItem("best", String(best));'))
        self.assertEqual(r.rules, [])
        self.assertEqual(hint_rules(r), ["SPC-27.storage"])
        self.assertIn("SPC-59", r.hints[0])


class TheReading(unittest.TestCase):
    """One linear reading knows strings, templates, regular expressions and comments (the TS twin ports it)."""

    def test_a_quote_in_a_regular_expression_hides_nothing(self):
        self.assertEqual(v2(game_js=js(b"const q = /'/g; new WebSocket(u);")).rules, ["SPC-27.network"])
        self.assertEqual(v2(game_js=js(b'const q = s.replace(/"/g, ""); eval(q);')).rules, ["SPC-27.eval"])

    def test_a_comment_sign_in_a_string_hides_nothing(self):
        self.assertEqual(v2(game_js=js(b'const s = "/*"; new WebSocket(u); // */')).rules, ["SPC-27.network"])
        self.assertEqual(v2(game_js=js(b'const s = "http://"; eval(s);')).rules, ["SPC-27.eval"])

    def test_code_in_a_template_is_code(self):
        self.assertEqual(v2(game_js=js(b"say.textContent = `${eval(s)}`;")).rules, ["SPC-27.eval"])
        r = v2(game_js=js(b"say.textContent = `we never fetch ${n} things`;"))
        self.assertEqual((r.rules, hint_rules(r)), ([], ["SPC-27.network"]))
        self.assertEqual(v2(game_js=js(b"t = `a ${ {k: `b ${eval(s)}`}.k } c`;")).rules, ["SPC-27.eval"])

    def test_division_is_not_a_regular_expression(self):
        self.assertEqual(v2(game_js=js(b"const h = w / 2; const q = '/'; eval(q);")).rules, ["SPC-27.eval"])

    def test_an_unclosed_string_ends_at_the_line(self):
        self.assertEqual(v2(game_js=js(b'const s = "open\nnew WebSocket(u);')).rules, ["SPC-27.network"])

    def test_the_words_of_a_data_url_are_a_hint(self):
        # Three.js compares a URL with "data:" (kit trial 2026-12-31: a false alarm under v1).
        r = v2(game_js=js(b'if (url.slice(0, 5) === "data:") { cors = false; } const b = "blob:";'))
        self.assertEqual((r.rules, hint_rules(r)), ([], ["SPC-09.inline"]))



MIB = 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
GLB = b"glTF" + (2).to_bytes(4, "little") + (20).to_bytes(4, "little") + b"\x00" * 8
WAV = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 24
OGG = b"OggS\x00\x02" + b"\x00" * 20
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4" fill="#f00"/></svg>\n'


def png(size: int) -> bytes:
    return PNG + b"\x00" * (size - len(PNG))


def bundle_v2(extra: dict, **over) -> hosted.Result:
    f = dict(BASE)
    for k, v in over.items():
        f[k.replace("__", "/").replace("_", ".")] = v
    f.update(extra)
    return hosted.scan(f, rules=2)


class FilesAndLimits(unittest.TestCase):
    """SPC-60: bigger games, 3D models and more kinds of files (no Unity or Godot: .wasm stays refused)."""

    def test_models_sounds_and_pictures(self):
        r = bundle_v2({"models/cat.glb": GLB, "snd/purr.wav": WAV, "snd/song.ogg": OGG, "img/logo.svg": SVG})
        self.assertEqual(r.rules, [])
        types = {f["path"]: f["type"] for f in r.manifest["files"]}
        self.assertEqual([types["models/cat.glb"], types["snd/purr.wav"], types["snd/song.ogg"], types["img/logo.svg"]],
                         ["model/gltf-binary", "audio/wav", "audio/ogg", "image/svg+xml"])
        self.assertEqual(hosted.scan(dict(BASE, **{"models/cat.glb": GLB})).rules, ["SPC-08.type"], "v1 unchanged")

    def test_a_disguised_file_is_refused(self):
        for path in ("models/cat.glb", "snd/purr.wav", "snd/song.ogg"):
            self.assertEqual(bundle_v2({path: PNG}).rules, ["SPC-08.signature"], path)
        self.assertEqual(bundle_v2({"img/logo.svg": b"\xff\xfe<svg/>"}).rules, ["SPC-08.signature"])

    def test_opaque_code_stays_refused(self):
        self.assertEqual(bundle_v2({"a.wasm": b"\x00asm\x01\x00\x00\x00"}).rules, ["SPC-08.type"])
        self.assertEqual(bundle_v2({"a.svgz": b"\x1f\x8b"}).rules, ["SPC-08.type"])

    def test_a_game_of_20_mb_with_300_files_passes(self):
        extra = {f"art/{i:03}.png": png(68 * 1024) for i in range(300)}
        r = bundle_v2(extra)
        self.assertGreater(sum(f["bytes"] for f in r.manifest["files"]), 20 * 1000 * 1000)
        self.assertEqual(r.rules, [])

    def test_the_limits(self):
        self.assertEqual(bundle_v2({f"a/{i}.png": PNG for i in range(1001)}).rules, ["SPC-08.size"])
        self.assertEqual(bundle_v2({f"a/{i}.png": png(8 * MIB) for i in range(4)}).rules, ["SPC-08.size"], "32 MiB")
        self.assertEqual(bundle_v2({"a.png": png(15 * MIB + 1)}).rules, ["SPC-08.size"], "one file")
        self.assertEqual(bundle_v2({"a.png": png(15 * MIB)}).rules, [], "15 MiB in one file")
        house = {"hosted.json": BASE["hosted.json"].replace(b'"game"', b'"house"').replace(b'"age": 4', b'"age": 4'),
                 "a.png": png(8 * MIB), "b.png": png(8 * MIB)}
        self.assertIn("SPC-08.size", bundle_v2(house).rules, "a house stays at 15 MiB")

    def test_15_mb_before_it_starts(self):
        big = {"img/a.png": png(8 * MIB), "img/b.png": png(8 * MIB)}
        shown = html(body=b'<img src="img/a.png" alt=""><img src="./img/b.png" alt="">')
        r = bundle_v2(big, index_html=shown)
        self.assertEqual(r.rules, ["SPC-08.size"])
        self.assertIn("before it starts", r.problems[0])
        # The same pictures loaded later, by the game itself, pass.
        self.assertEqual(bundle_v2(big, game_js=js(b'fetch("img/a.png"); fetch("img/b.png");')).rules, [])
        # Static imports count, one after another.
        chain = {"lib/a.js": b'import "./b.js";\n// ' + b"x" * (8 * MIB) + b"\n", "lib/b.js": b"// " + b"y" * (8 * MIB) + b"\n"}
        r = bundle_v2(chain, game_js=js(b'import "./lib/a.js";'), index_html=html(head=b'<script type="module" src="game.js"></script>'))
        self.assertEqual(r.rules, ["SPC-08.size"])


class SvgPictures(unittest.TestCase):
    """SPC-60: SVG files used as pictures; an SVG that runs code or loads from outside is refused."""

    def test_a_plain_picture_passes(self):
        ok = b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><defs><g id="d"/></defs>' \
             b'<use href="#d"/><image xlink:href="bg.png"/><rect style="fill:url(#grad)"/></svg>'
        self.assertEqual(bundle_v2({"img/ok.svg": ok}).rules, [])

    def test_code_or_outside_is_refused(self):
        for bad in (b"<svg><script>alert(1)</script></svg>", b'<svg onload="go()"/>',
                    b"<svg><foreignObject><p>x</p></foreignObject></svg>", b'<svg><a href="javascript:go()">x</a></svg>',
                    b'<svg><image href="https://x.example/a.png"/></svg>', b'<svg><use xlink:href="other.svg#a"/></svg>',
                    b'<!DOCTYPE svg [<!ENTITY x "y">]><svg>&x;</svg>', b'<svg><style>@import "a.css";</style></svg>',
                    b'<svg><rect style="fill:url(https://x.example/p)"/></svg>', b"<svg><iframe/></svg>",
                    b'<?xml-stylesheet href="a.css"?><svg/>'):
            self.assertEqual(bundle_v2({"img/bad.svg": bad}).rules, ["SPC-60.svg"], bad)


if __name__ == "__main__":
    unittest.main()
