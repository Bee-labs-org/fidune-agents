"""`preview --try` (B159, BRD-STU SPC-57): the creator's check opens the game under the player's rules and says what
won't work: an error at the start, a button nothing listens to, an SDK call the phone refuses. Needs Chrome or
Chromium (FIDUNE_TEST_BROWSER or the usual places); without one the test is skipped and says so."""

import tempfile
import unittest
from pathlib import Path

from fidune_agents import preview
from tools.hosted_vectors import BASE, html, js

BROWSER = preview.find_browser()


def folder(files: dict) -> str:
    d = tempfile.mkdtemp(prefix="fidune-try-test-")
    for p, b in files.items():
        f = Path(d) / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    return d


@unittest.skipIf(BROWSER is None, "no Chrome or Chromium here (FIDUNE_TEST_BROWSER)")
class Try(unittest.TestCase):
    def test_what_will_not_work_is_said(self):
        game = js(b'document.getElementById("go").addEventListener("click", () => {});\n'
                  b'window.parent.postMessage({fidune: "1", op: "save", id: 1, args: {data: {best: 3}}}, "*");\n'
                  b'null.boom;\n')
        d = folder(dict(BASE, **{"game.js": game, "index.html": html(body=b'<button id="go">Play</button>'
                                                                          b'<button id="pic">Send a picture</button>')}))
        p, lines = preview.trial(d, BROWSER, rules=2, seconds=4)
        text = "\n".join(lines)
        self.assertRegex(text, r"TRY  error  .*null", text)
        self.assertIn("TRY  dead_button  'Send a picture'", text)
        self.assertNotIn("'Play'", text, "a button with a listener is alive")

    def test_an_undeclared_service_is_refused_in_the_try(self):
        # The kit trial's cafe game: it saves, and its entry does not declare `progress`.
        ex = Path(__file__).resolve().parent.parent / "examples"
        files = {str(f.relative_to(ex / "hosted" / "reaction-game")): f.read_bytes()
                 for f in (ex / "hosted" / "reaction-game").rglob("*") if f.is_file()}
        files["game.js"] += b"\nFidune.save({ best: 1 });\n"
        p, lines = preview.trial(folder(files), BROWSER, experience=ex / "space" / "reaction-game", rules=2, seconds=4)
        self.assertTrue(any(x.startswith("REFUSED  save") and "SPC-10.services" in x for x in lines), lines)
        self.assertTrue(any("'progress' service" in x for x in lines), "the static hint says it before the try")

    def test_a_clean_game_finds_nothing(self):
        _p, lines = preview.trial(folder(dict(BASE)), BROWSER, rules=2, seconds=3)
        self.assertEqual([x for x in lines if x.startswith(("TRY ", "REFUSED ", "BLOCKED "))], [])


if __name__ == "__main__":
    unittest.main()
