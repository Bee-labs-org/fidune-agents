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


if __name__ == "__main__":
    unittest.main()
