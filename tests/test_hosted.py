"""fidune.hosted.v1: the uploaded-bundle checker (spec/hosted.md, BRD-STU SPC-08, SPC-24, SPC-27, SBA-02, SBA-10)."""

import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import hosted, package, schema
from tools import hosted_vectors
from fidune_agents.cli import main
from tools.hosted_vectors import BASE, html, js, man

ROOT = Path(__file__).resolve().parent.parent
VEC = ROOT / "spec" / "vectors" / "hosted-v1.json"
LINK_VEC = ROOT / "spec" / "vectors" / "hosted-link-v1.json"
EXAMPLES = ROOT / "examples" / "hosted"


def scan(**over) -> hosted.Result:
    f = dict(BASE)
    for k, v in over.items():
        f[k.replace("__", "/").replace("_", ".")] = v
    return hosted.scan(f)


class SuccessCriteria(unittest.TestCase):
    """Phase 15 success criteria, by name."""

    def test_remote_script_and_aws_key_fail_with_their_rules(self):
        r = scan(index_html=html(head=b'<script src="https://cdn.example/lib.js"></script>'))
        self.assertEqual(r.rules, ["SPC-08.remote"])
        self.assertIsNone(r.digest)
        r = scan(game_js=js(b'const k = "' + b"AKIA" + b'Z7Q2XK4M9R3T5V8W";'))
        self.assertEqual(r.rules, ["SPC-08.secret"])

    def test_fetch_fails_spc_27_network(self):
        self.assertEqual(scan(game_js=js(b'fetch("https://x");')).rules, ["SPC-08.remote", "SPC-27.network"])
        self.assertEqual(scan(game_js=js(b"fetch(u);")).rules, ["SPC-27.network"])

    def test_same_files_any_order_same_digest(self):
        a = hosted.scan(dict(BASE))
        b = hosted.scan(dict(reversed(list(BASE.items()))))
        self.assertTrue(a.ok)
        self.assertEqual(a.digest, b.digest)
        self.assertEqual(a.digest, hashlib.sha256(hosted.canonical(a.manifest)).hexdigest())
        # one byte different in any file -> another digest
        self.assertNotEqual(a.digest, scan(game_js=BASE["game.js"] + b" ").digest)

    def test_digest_by_hand(self):
        """The digest is the sha256 of the canonical release manifest, worked out here without hosted.py."""
        files = {"hosted.json": man(kind="tool"), "index.html": b"<!doctype html><p>x</p>\n"}
        r = hosted.scan(files)
        body = files["index.html"]
        want = ('{"age":4,"entry":"index.html","files":[{"bytes":%d,"path":"index.html","sha256":"%s",'
                '"type":"text/html"}],"format":"fidune.hosted.v1","kind":"tool","level":"basic","profile":"local",'
                '"sdk":"1","title":"Test game"}' % (len(body), hashlib.sha256(body).hexdigest()))
        self.assertEqual(r.digest, hashlib.sha256(want.encode()).hexdigest())


class Rules(unittest.TestCase):
    def test_files_from_the_upload_are_never_trusted(self):
        r = scan(hosted_json=man(files=[{"path": "x.js", "sha256": "0" * 64, "bytes": 1, "type": "text/javascript"}]))
        self.assertEqual(r.rules, ["SPC-08.manifest"])

    def test_release_manifest_passes_its_schema(self):
        r = hosted.scan(dict(BASE))
        spec = json.loads(hosted.SPEC.read_text())
        self.assertEqual(schema.validate(r.manifest, spec), [])
        self.assertEqual([f["path"] for f in r.manifest["files"]], ["game.js", "img/bg.png", "index.html", "style.css"])

    def test_level_and_profiles(self):
        self.assertEqual(scan(hosted_json=man(level="advanced")).rules, ["SBA-10.level"])
        self.assertEqual(scan(hosted_json=man(kind="house", profile="ranked")).rules, ["SPC-11.profile"])
        self.assertTrue(scan(hosted_json=man(profile="friend_challenge")).ok)

    def test_size_problems_stop_the_scans(self):
        big = b"ID3" + b"\x00" * (hosted.MAX_FILE - 2)
        r = scan(game_js=js(b"fetch(u); eval(x);"), big_mp3=big)
        self.assertEqual(r.rules, ["SPC-08.size"])

    def test_house_rules_only_for_a_house(self):
        body = html(b'<input type="password"><form action="x.html"></form>')
        self.assertEqual(scan(index_html=body).rules, [])
        self.assertEqual(scan(hosted_json=man(kind="house"), index_html=body).rules, ["SPC-24.secure_input"])
        self.assertEqual(scan(hosted_json=man(kind="house"), game_js=js(b"Fidune.save({a: 1});")).rules, ["SPC-24.sdk"])

    def test_a_house_opens_no_outside_link(self):
        """130-ip AC05, 079-ip AC14: a tap on an https link in a house opens nothing, so the release check
        refuses the link in a house (SPC-24.link) and names the file; a game or tool keeps its outside links."""
        link = html(b'<a href="https://example.org/about" rel="noopener">About</a>')
        self.assertEqual(scan(index_html=link).rules, [])
        r = scan(hosted_json=man(kind="house"), index_html=link)
        self.assertEqual(r.rules, ["SPC-24.link"])
        self.assertTrue(r.problems[0].startswith("[SPC-24.link] index.html: "), r.problems)
        for body in (b'<A HREF=" HTTPS://example.org" REL="nofollow noopener">x</A>',  # case, spaces, more rel tokens
                     b'<a href="https&#58;//example.org" rel="noopener">x</a>'):  # an entity in the scheme
            self.assertEqual(scan(hosted_json=man(kind="house"), index_html=html(body)).rules, ["SPC-24.link"], body)
        # Other links in a house stay what they were: http or no noopener is SPC-08.remote; a relative link passes.
        self.assertEqual(scan(hosted_json=man(kind="house"),
                              index_html=html(b'<a href="http://example.org" rel="noopener">x</a>')).rules, ["SPC-08.remote"])
        self.assertEqual(scan(hosted_json=man(kind="house"), index_html=html(b'<a href="help.html">Help</a>')).rules, [])
        self.assertEqual(hosted.scan({**BASE, "hosted.json": man(kind="house"), "index.html": link}, rules=2).rules,
                         ["SPC-24.link"])

    def test_url_kind(self):
        for v, want in [("img/a.png", "relative"), ("./a.js", "relative"), ("/a.js", "relative"), ("#top", "relative"),
                        ("data:image/png;base64,AA", "data"), ("blob:x", "data"), ("JavaScript:go()", "script"),
                        ("https://x", "remote"), ("//x", "remote"), ("\\\\x", "remote"), ("/\\x", "remote"),
                        ("  \x01https://x", "remote"), ("ht\ntp://x", "remote"), ("mailto:a@b", "remote")]:
            self.assertEqual(hosted.url_kind(v), want, v)

    def test_tokeniser(self):
        t = '<!--><script src="a.js"></script><!-- <img src=x> --><P ID=a Class="b" id=c>x</P><style>p{}</style>'
        got = [(n, a, r) for n, a, r in hosted.tags(t)]
        self.assertEqual(got, [("script", [("src", "a.js")], ""), ("p", [("id", "a"), ("class", "b"), ("id", "c")], None),
                               ("style", [], "p{}")])

    def test_paths(self):
        for p in ["a.js", "img/a-b_c.1.png", "a" * 157 + ".js"]:
            self.assertIsNone(hosted.path_problem(p), p)
        for p in ["", "../a.js", "a/../b.js", "/a.js", ".a.js", "a//b.js", "a/", "a b.js", "é.js", "a%2f.js",
                  "a\\b.js", "a" * 158 + ".js", "/".join("abcdefghi") + ".js"]:
            self.assertIsNotNone(hosted.path_problem(p), p)

    def test_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for name, data in BASE.items():
                p = Path(d) / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            (Path(d) / ".DS_Store").write_bytes(b"\x00Bud1")  # left out when reading a folder
            self.assertEqual(hosted.scan(d).digest, hosted.scan(dict(BASE)).digest)
            os.symlink("/etc/hosts", Path(d) / "hosts.txt")
            self.assertEqual(hosted.scan(d).rules, ["SPC-08.path"])


class BoundedWork(unittest.TestCase):
    def test_adversarial_files_scan_in_linear_time(self):
        """A server scan must not be a denial of service: openers that never close (`image-set(`, `<a href=`,
        `url("`) repeated over a 4 MiB file finish in a few seconds (each pattern scans the text a bounded number of
        times; spec/hosted.md "Port notes")."""
        import time
        n = 4 * 1024 * 1024 - 64
        for chunk, ext in [(b"image-set(", "css"), (b"<a href=", "html"), (b'url("', "css"), (b"+eyJAAAAAAAA.", "js"),
                           (b"<!--", "html"), (b'from "\\', "js"), (b"<!--x--!>", "html"), (b"/*", "css"),
                           (b'"/*"', "css"), (b"\\u{0000", "js"), (b"&#000", "html")]:
            f = dict(BASE)
            f["x." + ext] = (chunk * (n // len(chunk) + 1))[:n]
            t = time.monotonic()
            hosted.scan(f)
            self.assertLess(time.monotonic() - t, 15, chunk)


class Vectors(unittest.TestCase):
    def test_vectors_replay(self):
        doc = json.loads(VEC.read_text())
        self.assertEqual(doc["format"], "fidune.hosted-vectors.v1")
        self.assertEqual(doc["version"], "hosted-v1")
        self.assertGreaterEqual(len(doc["cases"]), 80)
        rules = set()
        for case in doc["cases"]:
            r = hosted.scan(hosted_vectors.decode_files(case["files"]))
            self.assertEqual(r.rules, case["expect"]["problems"], case["name"])
            rules |= set(r.rules)
            if not case["expect"]["problems"]:
                self.assertEqual(r.digest, case["expect"]["digest"], case["name"])
                self.assertEqual(r.manifest, case["expect"]["manifest"], case["name"])
        # every rule has a failing vector
        self.assertEqual(rules, {"SPC-08.manifest", "SBA-10.level", "SPC-11.profile", "SPC-08.path", "SPC-08.type",
                                 "SPC-08.signature", "SPC-08.size", "SPC-08.secret", "SPC-08.remote", "SPC-08.worker",
                                 "SPC-08.entry", "SPC-09.inline", "SPC-09.type", "SPC-27.network", "SPC-27.eval", "SPC-27.storage",
                                 "SPC-24.secure_input", "SPC-24.sdk"})
        for e in doc["entries"]:
            got = sorted({p[1:p.index("]")] for p in hosted.entry_problems(e["entry"], e["release"], e["digest"])})
            self.assertEqual(got, e["expect"], e["name"])

    def test_link_vectors_replay(self):
        """130-ip AC05, 079-ip AC14: hosted-v1.json is frozen (test_schema_rev5), so the house outside-link cases
        live in their own file, same shape; the server's check and the app replay it as they do hosted-v1."""
        doc = json.loads(LINK_VEC.read_text())
        self.assertEqual((doc["format"], doc["version"], doc["extends"]),
                         ("fidune.hosted-vectors.v1", "hosted-v1", "hosted-v1.json"))
        self.assertEqual([c["name"] for c in doc["cases"]],
                         ["house-outside-link", "house-outside-link-case", "house-outside-link-http",
                          "valid-house-relative-link"])
        base = {c["name"] for c in json.loads(VEC.read_text())["cases"]}
        self.assertFalse(base & {c["name"] for c in doc["cases"]}, "no name shared with hosted-v1.json")
        rules = set()
        for case in doc["cases"]:
            r = hosted.scan(hosted_vectors.decode_files(case["files"]))
            self.assertEqual(r.rules, case["expect"]["problems"], case["name"])
            rules |= set(r.rules)
            if not case["expect"]["problems"]:
                self.assertEqual(r.digest, case["expect"]["digest"], case["name"])
                self.assertEqual(r.manifest, case["expect"]["manifest"], case["name"])
        self.assertEqual(rules, {"SPC-24.link", "SPC-08.remote"})
        from tools import vectors
        self.assertNotIn("hosted-link-v1.json", vectors.check())

    def test_repeat_files_decode(self):
        self.assertEqual(hosted_vectors.decode_files({"a": {"$repeat": base64.b64encode(b"ab").decode(), "times": 3},
                                                      "b": base64.b64encode(b"x").decode()}),
                         {"a": b"ababab", "b": b"x"})

    def test_python_310_writes_the_same_vectors(self):
        """Run by hand and in CI on both interpreters; here: the file is what this interpreter writes."""
        from tools import vectors
        self.assertNotIn("hosted-v1.json", vectors.check())


class Examples(unittest.TestCase):
    def test_examples_pass(self):
        for d in sorted(EXAMPLES.iterdir()):
            r = hosted.scan(d)
            self.assertEqual(r.problems, [], d.name)

    def test_reaction_game_entry_points_at_its_bundle(self):
        r = hosted.scan(EXAMPLES / "reaction-game")
        entry = package.load(ROOT / "examples" / "space" / "reaction-game")
        self.assertEqual(hosted.entry_problems(entry.manifest, r.manifest, r.digest), [])
        self.assertEqual(entry.manifest["hosted"]["profile"], "ranked")

    def test_hosted_entry_services(self):
        from fidune_agents.experience import build_experience, poll_options
        m = json.loads((ROOT / "examples" / "space" / "reaction-game" / "experience.json").read_text())
        m["services"] = ["attempts", "rankings", "vote", "progress"]
        m["content"] = {"options": ["Cats", {"id": "dogs", "label": "Dogs"}]}
        e = build_experience(m)  # vote with content.options; progress without a personal field
        self.assertEqual(poll_options(e.manifest), ["Cats", {"id": "dogs", "label": "Dogs"}])
        m["template"], m["hosted"]["profile"] = "house", "local"
        for k in ("ranked", "scoring"):
            del m[k]
        m["services"] = ["share"]
        build_experience(m)

    def test_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["validate", str(EXAMPLES / "tip-calculator")]), 0)
            self.assertEqual(main(["bundle", "--hosted", str(EXAMPLES / "tip-calculator")]), 0)
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("OK  hosted tool"))
        manifest = json.loads(lines[1])
        self.assertEqual(lines[2].split()[0], hashlib.sha256(json.dumps(
            manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest())
        with tempfile.TemporaryDirectory() as d:
            for name, data in BASE.items():
                p = Path(d) / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            (Path(d) / "game.js").write_bytes(js(b"fetch(u);"))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["validate", d]), 1)
            self.assertIn("[SPC-27.network] game.js", out.getvalue())

    def test_checker_imports_no_model_code(self):
        code = "import sys, fidune_agents.hosted; print(any(m.startswith('fidune_agents.models') for m in sys.modules))"
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "False")


if __name__ == "__main__":
    unittest.main()
