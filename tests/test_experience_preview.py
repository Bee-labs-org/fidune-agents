"""Local preview of template experiences (fidune_agents/experience_preview.py through preview.Preview and the
command line): the frame page and its script come from the frame origin under the player's CSP, the host page posts
/__play, and the answer is the reference player's own (play.py) with the bound slots evaluated. Real servers on
127.0.0.1, real HTTP; the drawing page itself was checked in headless Chrome (see the report)."""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

from fidune_agents import experience_preview as xp, hosted, play, preview
from fidune_agents.cli import main

ROOT = Path(__file__).resolve().parent.parent
STARTERS = ROOT / "skills" / "fidune-studio" / "starters"
CALC = STARTERS / "experience-calculator"
QUIZ = STARTERS / "experience-quiz"


def get(url: str):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, dict(r.headers), r.read()


def post(url: str, body, origin: str) -> tuple[int, bytes]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Origin": origin})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = []
        cls.p = preview.Preview(CALC, port=0, frame_port=0, out=cls.lines.append, today="2026-12-28")
        cls.p.start()

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()

    def play(self, body) -> dict:
        code, data = post(self.p.host_origin + "/__play", body, self.p.host_origin)
        self.assertEqual(code, 200)
        return json.loads(data)

    def test_the_frame_serves_the_page_and_script_under_the_player_csp(self):
        for path, ctype in (("index.html", "text/html"), ("__render.js", "text/javascript")):
            status, headers, body = get(f"{self.p.frame_origin}/{path}")
            self.assertEqual(status, 200)
            self.assertTrue(headers["Content-Type"].startswith(ctype))
            self.assertEqual(headers["Content-Security-Policy"], self.p.csp)
            self.assertIn("connect-src 'none'", headers["Content-Security-Policy"])
        page = get(f"{self.p.frame_origin}/index.html")[2].decode()
        self.assertIn(f'data-host="{self.p.host_origin}"', page)
        self.assertNotIn("<script>", page, "no inline script: the CSP would block it")
        with self.assertRaises(urllib.error.HTTPError):
            get(f"{self.p.frame_origin}/experience.json")  # only the page and its script are served

    def test_the_host_page_config_is_the_template(self):
        page = get(self.p.host_origin + "/")[2].decode()
        cfg = json.loads(page.split('<script id="cfg" type="application/json">', 1)[1].split("</script>", 1)[0])
        self.assertEqual((cfg["kind"], cfg["entry"], cfg["profile"], cfg["services"]),
                         ("experience", "index.html", "local", []))

    def test_play_is_the_reference_player_plus_the_view(self):
        moves = [{"set": "/data/distance", "value": 100}, {"set": "/data/consumption", "value": 6},
                 {"set": "/data/price", "value": 2}]
        a = self.play({"moves": moves})
        m = json.loads((CALC / "experience.json").read_text())
        ref = play.play(m, moves, "2026-12-28T00:00:00Z", "2026-12-28")
        self.assertEqual(a["model"]["formulas"], ref["model"]["formulas"])
        self.assertEqual(a["model"]["formulas"], {"litres": 6, "cost": 12})
        tiles = [it for it in a["view"]["items"] if it["c"] == "stat_tile"]
        self.assertEqual([(t["slots"]["label"], t["slots"]["value"], t["hidden"]) for t in tiles],
                         [("Fuel needed (litres)", 6, False), ("Fuel cost", 12, False)])
        form = a["view"]["items"][0]
        self.assertEqual([f["id"] for f in form["fields"]], ["distance", "consumption", "price"])
        self.assertEqual(form["slots"]["title"], "Distance, fuel use and price")

    def test_a_hidden_item_stays_hidden_until_revealed(self):
        a = self.play({"moves": []})
        cost = [it for it in a["view"]["items"] if it.get("id") == "cost"][0]
        self.assertTrue(cost["hidden"])

    def test_an_out_of_range_move_is_ignored_and_printed(self):
        self.lines.clear()
        a = self.play({"moves": [{"set": "/data/consumption", "value": 999}]})
        self.assertEqual(a["model"]["data"]["consumption"], None)
        self.assertIn({"type": "ignored", "move": 0, "reason": "range"}, a["events"])
        self.assertIn("note  a move or rule was ignored: range", self.lines)

    def test_a_refused_attempt_is_an_error_answer(self):
        self.lines.clear()
        a = self.play({"moves": [{"set": "/data/distance", "value": 1}] * 201})
        self.assertEqual(a["error"], "moves")
        self.assertTrue(any(line.startswith("REFUSED  play  moves") for line in self.lines))

    def test_play_only_from_the_host_page(self):
        code, _ = post(self.p.host_origin + "/__play", {"moves": []}, self.p.frame_origin)
        self.assertEqual(code, 403, "the bundle's origin cannot drive the player")
        code, _ = post(self.p.host_origin + "/__play", {"moves": []}, "http://evil.example")
        self.assertEqual(code, 403)


class Progress(unittest.TestCase):
    def test_saved_progress_comes_back_as_personal_values(self):
        m = json.loads((STARTERS / "experience-planner" / "experience.json").read_text())
        item = {"date": "2026-12-29", "text": "Swim"}
        a = xp.handle_play(m, {"moves": [], "saved": {"items": [item], "not_a_field": 1}}, today="2026-12-28")
        self.assertEqual(a["model"]["data"]["items"], [item])
        self.assertEqual(a["personal"], {"items": [item]})

    def test_a_ranked_quiz_finishes_with_its_score(self):
        # The quiz starter is unranked (a personal Space can't publish a ranked one); the ranked quiz of the vectors is.
        m = json.loads((ROOT / "spec" / "vectors" / "experience-v1" / "valid" / "quiz-ranked.bundle.json").read_text())["manifest"]
        answers = [{"set": f"/data/a{i + 1}", "value": q["answer"]} for i, q in enumerate(m["content"]["questions"])]
        a = xp.handle_play(m, {"moves": answers}, today="2026-12-28")
        self.assertTrue(a["result"]["finished"])
        self.assertEqual(xp.profile(m), "ranked")
        ref = play.play(m, answers, "2026-12-28T00:00:00Z", "2026-12-28")
        self.assertEqual(a["result"]["score"], ref["result"]["score"])


class Command(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(argv))
        return code, out.getvalue()

    def test_every_template_starter_passes_preview_check(self):
        """The same checks as push: the media-collection starter names Fidune media, which a personal Space
        refuses (SBA-10.experience), so preview refuses it too; every other starter passes."""
        for d in sorted(STARTERS.glob("experience-*")):
            with self.subTest(d=d.name):
                code, out = self.run_cli("preview", "--check", str(d))
                self.assertIn("PREVIEW CHECK  experience", out)
                self.assertIn("template experience", out)
                if d.name == "experience-media-collection":
                    self.assertEqual(code, 1, out)
                    self.assertIn("[SBA-10.experience]", out)
                else:
                    self.assertEqual(code, 0, out)

    def test_preview_check_names_the_problem(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(CALC, tmp / "calc")
        m = json.loads((tmp / "calc" / "experience.json").read_text())
        m["formulas"][0]["expr"] = {"var": ["/data/no_such_field"]}
        (tmp / "calc" / "experience.json").write_text(json.dumps(m))
        code, out = self.run_cli("preview", "--check", str(tmp / "calc"))
        self.assertEqual(code, 1)
        self.assertIn("[SPC-05.pointer]", out)
        with self.assertRaises(preview.PreviewRefused):
            preview.Preview(tmp / "calc", port=0, frame_port=0, out=lambda s: None)

    def test_a_hosted_entry_is_not_a_template_experience(self):
        with self.assertRaises(xp.NotATemplateExperience):
            xp.read(STARTERS / "reaction-game" / "entry")

    def test_every_starter_serves(self):
        for d in sorted(STARTERS.glob("experience-*")):
            with self.subTest(d=d.name):
                anyway = d.name == "experience-media-collection"  # served only with --anyway (see above)
                p = preview.Preview(d, port=0, frame_port=0, out=lambda s: None, anyway=anyway)
                try:
                    p.start()
                    status, _, body = get(f"{p.frame_origin}/index.html")
                    self.assertEqual(status, 200)
                    code, data = post(p.host_origin + "/__play", {"moves": []}, p.host_origin)
                    self.assertEqual(code, 200)
                    self.assertNotIn("error", json.loads(data), d.name)
                finally:
                    p.stop()


if __name__ == "__main__":
    unittest.main()
