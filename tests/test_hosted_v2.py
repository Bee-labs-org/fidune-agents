"""hosted-v2 (B159, BRD-STU STD-96, SPC-56, SPC-57): the upload check looks for danger, not for words.

Plan plans/20270101-0827-b159-upload-check D3-D6. `scan(files, rules=2)`: a word alone never refuses; a word in a
comment or a text is a hint (`Result.hints`), which never blocks. Still refused: code, styles or frames from another
address, hidden keys, broken or disguised files, service workers, what cannot work on the phone. v1 is unchanged.
"""

import unittest

from fidune_agents import hosted
from tools.hosted_vectors import BASE, _engine_bytes, html, js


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



ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
ENGINES = ROOT / "fidune_agents" / "engines"


def engine(rel: str) -> bytes:
    """An engine file by its package path ("three-0.170.0/build/three.module.min.js"): stored as files/<sha256>."""
    return _engine_bytes(rel)


def house_3d(named: bool) -> dict:
    """A small 3D scene: Three.js and its glTF loader, one model. `named`: the engine is named, not uploaded."""
    base = "_engines/three-0.170.0/" if named else "lib/three/"
    f = {"hosted.json": BASE["hosted.json"] if not named else
         BASE["hosted.json"].replace(b'"sdk": "1"', b'"sdk": "1",\n  "engines": ["three@0.170.0"]'),
         "index.html": html(head=b'<script type="module" src="scene.js"></script>'),
         "scene.js": (f'import * as THREE from "./{base}build/three.module.min.js";\n'
                      f'import {{ GLTFLoader }} from "./{base}examples/jsm/loaders/GLTFLoader.js";\n'
                      'new GLTFLoader().load("models/room.glb", g => scene.add(g.scene));\n'
                      'const scene = new THREE.Scene();\n').encode(),
         "models/room.glb": GLB, "style.css": BASE["style.css"], "img/bg.png": BASE["img/bg.png"]}
    if not named:
        for rel in ("build/three.module.min.js", "examples/jsm/loaders/GLTFLoader.js",
                    "examples/jsm/utils/BufferGeometryUtils.js"):
            f["lib/three/" + rel] = engine("three-0.170.0/" + rel)
    return f


class KnownEngines(unittest.TestCase):
    """SPC-58: Three.js, Phaser and PixiJS at a version checked once; named, or uploaded and known by its bytes."""

    def test_the_registry_is_the_vendored_bytes(self):
        import hashlib
        self.assertEqual([(e["name"], e["version"]) for e in hosted.ENGINES],
                         [("three", "0.170.0"), ("phaser", "3.88.2"), ("pixi.js", "8.6.6")])
        for e in hosted.ENGINES:
            d = ENGINES / f"{e['name']}-{e['version']}"
            self.assertTrue(any((d / n).exists() for n in ("LICENSE", "LICENSE.md")), e["name"])
            # Exactly the registry's files, each named by its sha256 (no folder git leaves out holds one).
            self.assertEqual(sorted(p.name for p in (d / "files").iterdir()), sorted(f["sha256"] for f in e["files"]))
            for f in e["files"]:
                b = (d / "files" / f["sha256"]).read_bytes()
                self.assertEqual((hashlib.sha256(b).hexdigest(), len(b)), (f["sha256"], f["bytes"]), f["path"])

    def test_an_uploaded_engine_is_known_and_not_searched(self):
        # Their own live code holds eval, Function( and workers (test_one_byte_changed_is_plain_code): known, they pass.
        r = hosted.scan(dict(BASE, **{"lib/phaser.min.js": engine("phaser-3.88.2/dist/phaser.min.js"),
                                      "lib/pixi.min.mjs": engine("pixi.js-8.6.6/dist/pixi.min.mjs")}), rules=2)
        self.assertEqual(r.rules, [])
        self.assertEqual(sorted(h for h in r.hints if h.startswith("[SPC-58.engine]")),
                         ["[SPC-58.engine] lib/phaser.min.js: phaser 3.88.2 dist/phaser.min.js, a known engine (not searched)",
                          "[SPC-58.engine] lib/pixi.min.mjs: pixi.js 8.6.6 dist/pixi.min.mjs, a known engine (not searched)"])

    def test_one_byte_changed_is_plain_code(self):
        for rel, where in (("phaser-3.88.2/dist/phaser.min.js", "lib/phaser.min.js"),
                           ("pixi.js-8.6.6/dist/pixi.min.mjs", "lib/pixi.min.mjs")):
            b = engine(rel) + b"\n"
            r = hosted.scan(dict(BASE, **{where: b}), rules=2)
            self.assertIn("SPC-27.eval", r.rules, rel)
            self.assertFalse(any(h.startswith("[SPC-58.engine]") for h in r.hints), rel)

    def test_the_3d_house_passes_uploaded_and_shrinks_named(self):
        up, named = hosted.scan(house_3d(False), rules=2), hosted.scan(house_3d(True), rules=2)
        self.assertEqual((up.rules, named.rules), ([], []), (up.problems, named.problems))
        size = lambda r: sum(f["bytes"] for f in r.manifest["files"])
        self.assertGreater(size(up), 800 * 1024)
        self.assertLess(size(named), 10 * 1024, "the phone keeps the engine, the game does not carry it")
        self.assertEqual(named.manifest["engines"], ["three@0.170.0"])

    def test_the_preview_serves_a_named_engine_from_the_vendored_copy(self):
        # Through `preview --rules 2` (Preview): the named engine's files at the paths the player serves, byte for
        # byte from fidune_agents/engines/<name>-<version>/files/<sha256>; an engine the game does not name is not.
        import tempfile
        import urllib.error
        import urllib.request
        from pathlib import Path

        from fidune_agents import preview
        with tempfile.TemporaryDirectory() as tmp:
            for rel, b in house_3d(True).items():
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / rel).write_bytes(b)
            p = preview.Preview(tmp, port=0, rules=2, out=lambda _: None)
            p.start()
            try:
                def get(path: str):
                    try:
                        with urllib.request.urlopen(p.frame_origin + "/" + path, timeout=5) as r:
                            return r.status, r.headers["Content-Type"], r.read()
                    except urllib.error.HTTPError as e:
                        with e:
                            return e.code, None, b""
                for rel in ("build/three.module.min.js", "examples/jsm/loaders/GLTFLoader.js",
                            "examples/jsm/utils/BufferGeometryUtils.js"):
                    self.assertEqual(get("_engines/three-0.170.0/" + rel),
                                     (200, "text/javascript; charset=utf-8", engine("three-0.170.0/" + rel)), rel)
                self.assertEqual(get("_engines/phaser-3.88.2/dist/phaser.min.js")[0], 404)
            finally:
                p.stop()

    def test_a_named_engine_must_be_known_and_its_paths_real(self):
        m = lambda e: BASE["hosted.json"].replace(b'"sdk": "1"', b'"sdk": "1",\n  "engines": ' + e)
        self.assertEqual(hosted.scan(dict(BASE, **{"hosted.json": m(b'["three@0.171.0"]')}), rules=2).rules,
                         ["SPC-58.engine"])
        self.assertEqual(hosted.scan(dict(BASE, **{"hosted.json": m(b'"three"')}), rules=2).rules, ["SPC-08.manifest"])
        self.assertEqual(hosted.scan(dict(BASE, **{"hosted.json": m(b'["three@0.170.0"]')})).rules, ["SPC-08.manifest"],
                         "v1 does not know engines")
        # A path under _engines/ that no named engine has, and a file uploaded there.
        f = house_3d(True)
        f["scene.js"] = f["scene.js"].replace(b"GLTFLoader.js", b"OBJLoader.js")
        self.assertEqual(hosted.scan(f, rules=2).rules, ["SPC-58.engine"])
        f = house_3d(True)
        f["_engines/three-0.170.0/build/three.module.min.js"] = b"// mine\n"
        self.assertEqual(hosted.scan(f, rules=2).rules, ["SPC-58.engine"])

    def test_a_bare_engine_import_needs_the_name(self):
        r = hosted.scan(dict(BASE, **{"game.js": js(b'import * as THREE from "three";')}), rules=2)
        self.assertEqual(r.rules, [])
        self.assertIn("[SPC-58.engine] game.js: imports \'three\': name \'three@0.170.0\' in hosted.json engines so the "
                      "player maps it", r.hints)
        f = house_3d(True)
        f["scene.js"] = b'import * as THREE from "three";\nimport { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";\n'
        r = hosted.scan(f, rules=2)
        self.assertEqual((r.rules, [h for h in r.hints if "SPC-58" in h]), ([], []))

    def test_a_named_engine_counts_before_it_starts(self):
        f = house_3d(True)
        f["img/a.png"] = png(14 * MIB + 500 * 1024)
        f["index.html"] = html(head=b'<script type="module" src="scene.js"></script>', body=b'<img src="img/a.png" alt="">')
        r = hosted.scan(f, rules=2)
        self.assertEqual(r.rules, ["SPC-08.size"], "14.5 MiB + the engine\'s 0.8 MiB")



class DeclaredServices(unittest.TestCase):
    """SPC-57: "a service that the game calls and did not declare" (kit trial 2026-12-31: the cafe game could not save)."""

    def test_the_calls_in_live_code(self):
        r = v2(game_js=js(b'Fidune.ready(); Fidune . save({best}); // Fidune.vote(1)\n'
                          b'parent.postMessage({op: "open_agent", id: "a.b"}, "*"); const s = "Fidune.board()";'))
        self.assertEqual(r.calls, ["openAgent", "ready", "save"])
        self.assertEqual(hosted.scan(dict(BASE)).calls, [], "v1 lists none")

    def test_an_undeclared_service_is_a_hint(self):
        self.assertEqual(hosted.entry_hints({"services": ["attempts"]}, ["ready", "save", "load", "start"]),
                         ["[SPC-10.services] experience.json: the game calls Fidune.save and Fidune.load, which need the "
                          "'progress' service the entry does not declare (refused on the phone)"])
        self.assertEqual(hosted.entry_hints({"services": ["progress", "attempts"]}, ["save", "load", "start"]), [])
        self.assertEqual(hosted.entry_hints({}, ["ready", "openAgent"]), [])


if __name__ == "__main__":
    unittest.main()
