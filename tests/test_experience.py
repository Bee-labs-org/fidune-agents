"""Validator for fidune.experience.v1 packages (plan 20261216-2115 phase 03): one refusal per rule ID, the loader and
bundle dispatch on `format`, the links exemption, decimals, the experience pressure list and the CLI."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from fidune_agents import cli, experience, package, rules
from fidune_agents.bundle import load_bundle, make_bundle

ROOT = Path(__file__).resolve().parent.parent
SPACE = ROOT / "examples" / "space"
DAY = date(2026, 12, 16)


def manifest(name: str) -> dict:
    folder = SPACE / name
    f = folder / ("space.json" if (folder / "space.json").is_file() else "experience.json")
    return json.loads(f.read_text(encoding="utf-8"))


def refusals(m: dict, pii: bool = False) -> set[str]:
    try:
        experience.build_experience(m, pii=pii, today=DAY)
    except package.PackageError as e:
        return {err[1:err.index("]")] for err in e.errors}
    return set()


def changed(name: str, change) -> dict:
    m = copy.deepcopy(manifest(name))
    change(m)
    return m


V = lambda p, *d: {"var": [p, *d]}  # noqa: E731


class RuleIds(unittest.TestCase):
    def test_examples_are_valid(self):
        for name in ("daily-challenge", "calculator", "quiz-ranked", "tracker", "research-chart", "beelabs-space"):
            self.assertEqual(refusals(manifest(name)), set(), name)

    def check(self, name, change, rule):
        self.assertEqual(refusals(changed(name, change)), {rule})

    def test_schema_and_reused_agent_rules(self):
        self.check("calculator", lambda m: m.update(prize="100 USD"), "SPK-02.schema")
        self.check("calculator", lambda m: m["audience"].update(min_age=17), "SAG-04.min_age")
        self.check("calculator", lambda m: m["ui"].update(catalog="other"), "SNX-01.catalog")
        self.check("calculator", lambda m: m["ui"].pop("fallback"), "SNX-04.fallback")
        self.check("calculator", lambda m: m["content"].update(Script="x"), "SPK-03.key")
        self.check("calculator", lambda m: m["content"].update(note="see https://example.com"), "SPK-03.url")
        self.check("quiz-ranked", lambda m: m["rules"][0].update(do=[{"set": "/data/a1"}]), "SPK-02.schema")

    def test_kind_and_template_needs(self):
        self.check("calculator", lambda m: m.update(formulas=[], rules=[], steps=[
            {"id": "s", "show": [{"c": "form", "bind": []}]}]), "SPC-04.kind")
        self.check("quiz-ranked", lambda m: [s["show"][0].update(c="stat_tile") for s in m["steps"][:5]]
                   and m["ui"]["components"].update(stat_tile={"version": 1}), "SPC-04.kind")
        self.check("tracker", lambda m: m["data"][0].update(scope="session"), "SPC-04.kind")
        self.check("research-chart", lambda m: (m.pop("dataset"), m.update(formulas=[], rules=[], steps=[
            {"id": "s", "show": [{"c": "button", "bind": []}]}])), "SPC-04.kind")
        self.check("daily-challenge", lambda m: (m.update(services=[]), m["ui"]["components"].pop("check_in"),
                                                 m["steps"][0]["show"].pop(0), m["steps"][1]["show"].pop(1)),
                   "SPC-04.kind")
        self.check("beelabs-space", lambda m: m.update(steps=[{"id": "s", "show": [{"c": "button", "bind": []}]}]),
                   "SPC-04.kind")
        self.check("calculator", lambda m: m.update(steps=[]), "SPK-02.schema")
        self.check("calculator", lambda m: m.update(cover={"symbol": "sparkles"}), "SPC-04.kind")
        self.check("calculator", lambda m: m["data"][1].update(id="distance"), "SPC-04.kind")
        self.check("calculator", lambda m: m["rules"][0]["do"][0].update(reveal="trip"), "SPC-04.kind")
        self.check("calculator", lambda m: m["steps"][0]["show"].append({"c": "chart", "bind": []}), "SPC-04.kind")
        self.check("calculator", lambda m: m["data"][0].update(default=-1), "SPC-04.kind")
        self.check("calculator", lambda m: m["data"].append({"id": "t", "type": "string", "scope": "session", "min": 1}),
                   "SPC-04.kind")
        self.check("tracker", lambda m: m["steps"][0]["show"][1]["bind"].append({"slot": "series", "value": 1}),
                   "SPC-04.kind")
        self.check("tracker", lambda m: m["steps"][0]["show"][1]["bind"][1].update(value="pie"), "SPC-04.kind")

    def test_kind_matches_file_name(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "space.json").write_text(json.dumps(manifest("calculator")))
            with self.assertRaises(package.PackageError) as e:
                package.load(d)
            self.assertIn("[SPC-04.kind] the file names kind 'space'", e.exception.errors[0])

    def test_dataset(self):
        self.check("research-chart", lambda m: m["dataset"].update(as_of="2026-12-17"), "SPC-04.dataset")
        self.check("research-chart", lambda m: m["dataset"].update(as_of="2026-02-29"), "SPC-04.dataset")
        self.check("research-chart", lambda m: m["dataset"].update(source_title="   "), "SPC-04.dataset")
        self.check("research-chart", lambda m: m["dataset"]["series"].extend([{"x": "w", "value": 1}] * 49),
                   "SPC-04.dataset")
        self.check("research-chart", lambda m: m["dataset"]["series"][0].update(x="Week one of twelve"), "SPC-04.dataset")
        self.check("research-chart", lambda m: m["dataset"]["series"][0].update(x="2026-13-01"), "SPC-04.dataset")
        self.assertEqual(refusals(changed("research-chart", lambda m: m["dataset"].update(as_of="2026-12-16"))), set())

    def test_expressions(self):  # SPC-05 acceptance: an unknown function is refused at validation
        f = lambda e: lambda m: m["formulas"][1].update(expr=e)  # noqa: E731
        self.check("calculator", f({"pow": [V("/formulas/litres"), 2]}), "SPC-05.expr")
        self.check("calculator", f({"var": ["/secret"]}), "SPC-05.pointer")
        self.check("calculator", f(V("/data/weight")), "SPC-05.pointer")
        self.check("calculator", f(V("/formulas/nope")), "SPC-05.pointer")
        self.check("calculator", f(V("/content/missing")), "SPC-05.pointer")
        self.check("calculator", f(V("/dataset/as_of")), "SPC-05.pointer")
        self.check("calculator", f(V("/formulas/cost")), "SPC-05.cycle")
        self.check("calculator", f({"+": [V("/formulas/litres"), -2e15]}), "SPC-05.number")
        self.check("calculator", lambda m: m["content"].update(big=float("inf")), "SPC-05.number")
        self.check("calculator", lambda m: m["rules"][0]["do"].insert(0, {"set": "/data/nope", "value": 1}),
                   "SPC-05.pointer")
        many = [{"id": f"f{i}", "expr": 1} for i in range(64)]
        self.check("calculator", lambda m: (m["formulas"].extend(many[:62]), m.update(rules=[
            {"on": "open", "when": True, "do": [{"set": "/data/price", "value": 1}] * 8}] * 8)), "SPC-05.expr")

    def test_decimals_allowed_in_experiences_only(self):
        m = manifest("calculator")
        self.assertIsInstance(m["data"][1]["min"], float)
        self.assertEqual(refusals(m), set())
        errors: list[str] = []
        rules.no_floats({"x": 0.5}, "agent.json", errors)  # agent rule unchanged
        self.assertEqual(errors, ["[SPK-02.number] agent.json.x: use whole numbers only"])

    def test_scope_and_services(self):  # SPC-07: a rule writing /shared/* is refused
        self.check("quiz-ranked", lambda m: m["rules"][0]["do"].insert(0, {"set": "/shared/best", "value": 1}),
                   "SPC-07.scope")
        self.check("calculator", lambda m: m["data"][0].update(scope="shared"), "SPC-07.scope")
        self.check("calculator", lambda m: m["formulas"][1].update(expr=V("/shared/best")), "SPC-10.services")
        self.check("daily-challenge", lambda m: m["services"].remove("checkin") or m.update(services=["share"]),
                   "SPC-04.kind")
        self.check("quiz-ranked", lambda m: m.update(services=["rankings", "share"]), "SPC-10.services")
        self.check("calculator", lambda m: m.update(services=["teleport"]), "SPC-10.services")

    def test_ranking(self):  # SPC-12: ranked without rankings or with prize text is refused
        self.check("quiz-ranked", lambda m: m.pop("scoring"), "SPC-12.ranked")
        self.check("quiz-ranked", lambda m: m["scoring"].update(score="nope"), "SPC-12.ranked")
        self.check("quiz-ranked", lambda m: m["scoring"].update(label="Win"), "SPC-12.ranked")
        self.check("quiz-ranked", lambda m: m["formulas"][1].update(expr={"/": [V("/formulas/correct"), 3]}),
                   "SPC-12.ranked")
        self.check("quiz-ranked", lambda m: m["formulas"][1].update(expr={"+": [V("/formulas/correct"), V("/shared/best")]}),
                   "SPC-12.ranked")
        self.check("quiz-ranked", lambda m: m["formulas"][1].update(expr={"*": [V("/formulas/correct"), {"weekday": [V("/today")]}]}),
                   "SPC-12.ranked")
        for text in ("Win a prize", "Big payouts", "cash for the top score", "win money"):
            self.check("quiz-ranked", lambda m, t=text: m["content"]["questions"][0].update(prompt=t), "SPC-12.ranked")
        # The same words are fine in an unranked package; a rounded score is a whole number.
        self.assertEqual(refusals(changed("calculator", lambda m: m["content"].update(note="No cash needed"))), set())
        self.assertEqual(refusals(changed("quiz-ranked", lambda m: m["formulas"][1].update(
            expr={"round": [{"/": [V("/formulas/correct"), 3]}]}))), set())

    def test_media_and_links(self):  # SPC-13 / SPC-14
        media0 = lambda **kw: lambda m: m["media"][0].update(**kw)  # noqa: E731
        self.check("beelabs-space", media0(id='<iframe src="x">'), "SPC-13.media")
        self.check("beelabs-space", media0(id="https://youtu.be/aqz-KE-bpKQ"), "SPC-13.media")
        self.check("beelabs-space", media0(id="aqz-KE-bpKQ1"), "SPC-13.media")
        self.check("beelabs-space", media0(kind="post"), "SPC-13.media")
        self.check("beelabs-space", media0(provider="tiktok"), "SPC-13.media")
        self.check("beelabs-space", media0(provider="vimeo"), "SPC-13.media")
        link0 = lambda url: lambda m: m["links"][0].update(url=url)  # noqa: E731
        self.check("beelabs-space", link0("http://fidune.ai"), "SPC-14.links")
        self.check("beelabs-space", link0("https://user:pw@fidune.ai"), "SPC-14.links")
        self.check("beelabs-space", link0("https://localhost/x"), "SPC-14.links")
        self.check("beelabs-space", lambda m: m["links"].extend([{"title": "x", "url": "https://fidune.ai"}] * 15),
                   "SPC-14.links")
        self.check("calculator", lambda m: (m.update(links=[{"title": "x", "url": "https://fidune.ai/a"}]),
                                            m["formulas"][1].update(expr={"var": ["/links/0/url"]})), "SPC-14.links")

    def test_links_url_is_the_only_exempt_path(self):
        errors: list[str] = []
        m = {"links": [{"title": "t", "url": "https://fidune.ai"}], "content": {"url": "https://fidune.ai"}}
        rules.declarative(m, "manifest", errors, links=True)
        self.assertEqual({e[1:e.index("]")] for e in errors}, {"SPK-03.key", "SPK-03.url"})
        self.assertTrue(all("content" in e for e in errors))
        errors = []
        rules.declarative(m, "manifest", errors)  # agents: no exemption
        self.assertEqual(len(errors), 4)

    def test_today(self):
        t = lambda **kw: lambda m: m["today"].update(**kw)  # noqa: E731
        self.check("daily-challenge", t(available=5), "SPC-15.today")
        self.check("daily-challenge", t(progress="half"), "SPC-15.today")
        self.check("daily-challenge", t(progress=1.5), "SPC-15.today")
        self.check("daily-challenge", t(next_step={"==": [1, 1]}), "SPC-15.today")
        self.check("daily-challenge", t(deadline={"concat": ["x"]}), "SPC-15.today")
        self.assertEqual(refusals(changed("daily-challenge", t(deadline={"add_days": [V("/today"), 1]}))), set())

    def test_space(self):
        self.check("beelabs-space", lambda m: m.update(pinned=["beelabs.other"]), "SPC-01.space")
        self.check("beelabs-space", lambda m: m["experiences"].append("beelabs.daily-walk"), "SPC-01.space")
        self.check("beelabs-space", lambda m: m.update(agents=["Not An Id"]), "SPC-01.space")

    def test_pressure_is_experience_specific(self):
        tell = lambda text: lambda m: m["content"].update(done_line=text)  # noqa: E731
        for text in ("You missed yesterday.", "Don't lose your streak!", "Your streak is broken.",
                     "Feeling guilty? Walk now.", "No excuses today.", "Don't let yourself down"):
            self.check("daily-challenge", tell(text), "SAG-06.pressure")
            self.check("tracker", lambda m, x=text: m["content"].update(goal_line=x), "SAG-06.pressure")
        # Review fixes 2026-12-17: more phrasings, and no "Never ..." rule exemption (it was an escape hatch).
        for text in ("You didn't walk yesterday.", "You haven't checked in.", "You've missed two days.",
                     "Never forget: you missed yesterday.", "Don't feel guilty about a day off."):
            self.check("daily-challenge", tell(text), "SAG-06.pressure")
        for text in ("Come back tomorrow for the next one.", "A day off is fine.", "Any pace counts."):
            self.assertEqual(refusals(changed("daily-challenge", tell(text))), set(), text)
        self.assertEqual(rules.pressure_hits("Come back tomorrow for the next one."), 1)  # the agent rule would refuse

    def test_pressure_reads_every_template_and_the_space(self):
        # SAG-06 / STL-08 / SPC-12 "no guilt for a missed day" (BRD-STU) holds for every package, not only daily
        # challenge and tracker (audit 2026-12-19: a ranked quiz saying "don't lose your streak" validated OK).
        text = "You missed yesterday, don't lose your streak."
        self.check("quiz-ranked", lambda m: m.update(summary=text), "SAG-06.pressure")
        self.check("quiz-ranked", lambda m: m["steps"][0].update(title="No excuses"), "SAG-06.pressure")
        self.check("calculator", lambda m: m["content"].update(note="No excuses"), "SAG-06.pressure")
        self.check("research-chart", lambda m: m["dataset"].update(source_title="You haven't checked"), "SAG-06.pressure")
        self.check("tracker", lambda m: m.update(name="Don't break your streak"), "SAG-06.pressure")
        self.check("beelabs-space", lambda m: m.update(summary=text), "SAG-06.pressure")
        self.check("beelabs-space", lambda m: m["media"][0].update(title="Feeling guilty?"), "SAG-06.pressure")
        for name in ("quiz-ranked", "calculator", "research-chart", "beelabs-space"):
            self.assertEqual(refusals(changed(name, lambda m: m.update(summary="Come back tomorrow. A day off is fine."))),
                             set(), name)

    def test_pii_on_request(self):
        m = changed("calculator", lambda m: m["content"].update(note="Ask jane.doe@example.org"))
        self.assertEqual(refusals(m), set())
        self.assertEqual(refusals(m, pii=True), {"SPK-06.pii"})
        self.assertEqual(refusals(manifest("beelabs-space"), pii=True), set())

    def test_bundle_size(self):
        m = changed("calculator", lambda m: m["content"].update(**{f"k{i}": "x" * 280 for i in range(240)}))
        self.assertEqual(refusals(m), {"bundle.size"})


class Dispatch(unittest.TestCase):
    def test_folder_one_file_and_bundle_load_the_same(self):
        folder = package.load(SPACE / "quiz-ranked")
        self.assertIsInstance(folder, experience.Experience)
        data = make_bundle(folder)
        self.assertEqual(json.loads(data)["files"], {})
        self.assertEqual(folder.digest, experience.hashlib.sha256(data).hexdigest()[:16])
        with tempfile.TemporaryDirectory() as d:
            one = Path(d) / "quiz.json"
            one.write_text(json.dumps(manifest("quiz-ranked")))
            self.assertEqual(package.load(one).digest, folder.digest)
            b = Path(d) / "quiz.bundle.json"
            b.write_bytes(data)
            self.assertEqual(package.load(b).digest, folder.digest)
        self.assertEqual(load_bundle(data).manifest, folder.manifest)

    def test_bundle_with_files_refused(self):
        data = json.dumps({"files": {"a.md": "x"}, "format": "fidune.bundle.v1", "manifest": manifest("calculator")})
        with self.assertRaises(package.PackageError) as e:
            load_bundle(data.encode())
        self.assertTrue(e.exception.errors[0].startswith("[bundle.files]"))

    def test_folder_with_two_manifests_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "agent.json").write_text("{}")
            (Path(d) / "experience.json").write_text(json.dumps(manifest("calculator")))
            with self.assertRaises(package.PackageError) as e:
                package.load(d)
            self.assertIn("exactly one manifest", e.exception.errors[0])

    def test_agents_still_load_as_packages(self):
        for p in ("agents/companion", "examples/one-file-agent.json", "examples/study-buddy.md", "examples/intake-coach"):
            self.assertIsInstance(package.load(ROOT / p), package.Package, p)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(package.PackageError) as e:
                package.load(d)
            self.assertEqual(e.exception.errors, ["[SPK-05.file] file 'agent.json' does not exist"])

    def test_cli_validate_and_bundle(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["validate", str(SPACE / "quiz-ranked")]), 0)
        self.assertRegex(out.getvalue(), r"^OK  beelabs\.quick-quiz 1\.0\.1  kind=experience  template=quiz  "
                                         r"services=attempts,rankings,share  ranked=true  digest=[0-9a-f]{16}\n$")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["validate", str(SPACE / "beelabs-space")]), 0)
        self.assertIn("kind=space  template=-  services=-  ranked=false", out.getvalue())
        out = io.StringIO()
        bad = ROOT / "spec/vectors/experience-v1/invalid/snx-01-catalog.bundle.json"
        with redirect_stdout(out):  # several packages: one line each, exit 1 if any is refused
            self.assertEqual(cli.main(["validate", str(SPACE / "calculator"), str(bad), str(ROOT / "agents/companion")]), 1)
        self.assertEqual([ln.split("  ")[0] for ln in out.getvalue().splitlines() if not ln.startswith(" ")],
                         ["OK", "INVALID", "OK"])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["validate", str(SPACE / "research-chart"), "--today", "2026-11-29"]), 1)
        self.assertIn("[SPC-04.dataset] dataset.as_of 2026-11-30 is after today (2026-11-29)", out.getvalue())
        with tempfile.TemporaryDirectory() as d:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(["bundle", str(SPACE / "calculator"), "--out", f"{d}/c.bundle.json"]), 0)
            data = Path(f"{d}/c.bundle.json").read_bytes()
            self.assertEqual(out.getvalue().split()[0], experience.hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    unittest.main()
