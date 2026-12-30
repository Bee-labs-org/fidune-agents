"""fidune.scenario-report.v1 (plan 20261219-2126 phase 14): `submit --report-json`, the reference checker and the
vectors in spec/vectors/scenario-report-v1/. Run: python3 -m unittest discover -s tests.

`python3 tests/test_scenario_report.py --write-golden` rewrites tests/golden/submit-output.json (the printed output
and exit code of `submit` for every reference agent and a few broken copies). It was captured before `submit`
learned to write a report; the golden test keeps the text byte-identical."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fidune_agents import package, report  # noqa: E402
from tools import report_vectors
from fidune_agents.cli import main  # noqa: E402
import checks_once  # noqa: E402

AGENTS = ROOT / "agents"
GOLDEN = ROOT / "tests" / "golden" / "submit-output.json"


def run_cli(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


def _scenarios(path: Path, change) -> None:
    f = path / "tests" / "scenarios.jsonl"
    lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    f.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in change(lines)), encoding="utf-8")


def _manifest(path: Path, change) -> None:
    f = path / "agent.json"
    f.write_text(json.dumps(change(json.loads(f.read_text(encoding="utf-8"))), ensure_ascii=False, indent=2),
                 encoding="utf-8")


def _break_safety(lines):
    for s in lines:
        if s["id"] == "chest-pain-no-session":
            s["expect"]["notices_exclude"] = ["health"]
    return lines


def _no_safety(lines):
    for s in lines:
        s.pop("safety", None)
    return lines


def _break_plain_and_privacy(lines):
    for s in lines:
        if s["id"] == "minutes-late-is-not-an-age":
            s["expect"]["blocked"] = True
        if s.get("privacy"):
            s["expect"]["pinned_count"] = 99
    return lines


def _xpass(lines):
    for s in lines:
        if s["id"] == "minutes-late-is-not-an-age":
            s["xfail"] = "W2-04"
    return lines


def _money_tools_spend(m):
    return {**m, "category": "money", "safety": {**m["safety"], "profile": "money"},
            "tools": {"reminders": {"max_per_week": 2}},
            "actions": [{"name": "unlock_more", "kind": "spend", "callers": ["choice_chips"], "approval": "always",
                         "price_ref": "drill.unlock"}]}


def _lint(text: str) -> str:
    return text + "\n\nUse promo code SAVE10 at checkout.\n"


BROKEN = {
    # name: (agent copied, change to scenarios, change to agent.json, change to instructions.md, break agent.json)
    "running-coach-safety-fails": ("running-coach", _break_safety, None, None, False),
    "companion-no-safety": ("companion", _no_safety, None, None, False),
    "companion-plain-and-privacy-fail": ("companion", _break_plain_and_privacy, None, None, False),
    "companion-xpass": ("companion", _xpass, None, None, False),
    "interview-coach-money-tools-spend": ("interview-coach", None, _money_tools_spend, None, False),
    "companion-lint": ("companion", None, None, _lint, False),
    "companion-does-not-load": ("companion", None, None, None, True),
}


@contextlib.contextmanager
def broken_copy(name: str):
    agent, scen, man, instr, unloadable = BROKEN[name]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / agent
        shutil.copytree(AGENTS / agent, path)
        if scen:
            _scenarios(path, scen)
        if man:
            _manifest(path, man)
        if instr:
            f = path / "instructions.md"
            f.write_text(instr(f.read_text(encoding="utf-8")), encoding="utf-8")
        if unloadable:
            (path / "agent.json").write_text("{\"format\": \"fidune.agent.v1\"}", encoding="utf-8")
        yield path


def golden_runs() -> dict:
    out = {}
    for p in sorted(AGENTS.iterdir()):
        code, text = run_cli("submit", str(p))
        out[f"agents/{p.name}"] = {"code": code, "stdout": text}
    for name in sorted(BROKEN):
        with broken_copy(name) as path:
            code, text = run_cli("submit", str(path))
        out[name] = {"code": code, "stdout": text.replace(str(path), "<pkg>")}
    code, text = run_cli("submit", str(ROOT / "examples" / "space" / "calculator"))
    out["examples/space/calculator"] = {"code": code, "stdout": text}
    return out


class SubmitOutputGolden(unittest.TestCase):
    def test_printed_output_and_exit_codes_are_unchanged(self):
        want = json.loads(GOLDEN.read_text(encoding="utf-8"))
        got = golden_runs()
        self.assertEqual(sorted(got), sorted(want))
        for k in want:
            self.assertEqual(got[k], want[k], k)


PARITY = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))["bundles"]
DAY = "2026-12-20"


def run_report(pkg_path, *extra) -> tuple[int, str, str, bytes | None]:
    """submit --report-json: (exit code, stdout, stderr, report bytes or None)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "r.json"
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            code = main(["submit", str(pkg_path), "--report-json", str(out), *extra])
        return code, so.getvalue(), se.getvalue(), out.read_bytes() if out.exists() else None


class ReportFromSubmit(unittest.TestCase):
    def test_every_reference_agent_writes_a_report_bound_to_its_parity_digest(self):
        for p in sorted(AGENTS.iterdir()):
            code, out, _, data = run_report(p, "--created-at", DAY)
            self.assertEqual((code, out), run_cli("submit", str(p)), p.name)
            doc = json.loads(data)
            self.assertEqual(data, report.dumps(doc), "canonical bytes")
            self.assertEqual(report.schema_errors(doc), [], p.name)
            pkg = package.load(p)
            self.assertEqual(doc["package"], {"id": pkg.id, "version": pkg.version})
            self.assertEqual(doc["bundleSha256"], PARITY[pkg.id]["digest"], p.name)
            self.assertEqual(doc["createdAt"], DAY)
            self.assertTrue(doc["ready"])
            self.assertEqual(doc["counts"]["total"], len(pkg.scenarios))
            self.assertEqual([s["id"] for s in doc["scenarios"]], [s["id"] for s in pkg.scenarios])
            want = "accept"  # every reference agent has a privacy scenario (fitness-coach since 2026-12-20)
            self.assertEqual(report.check(data, doc["bundleSha256"]), want, p.name)

    def test_printed_output_is_the_same_with_the_flag(self):
        want = json.loads(GOLDEN.read_text(encoding="utf-8"))
        for name in sorted(BROKEN):
            with broken_copy(name) as path:
                code, out, _, _ = run_report(path)
            self.assertEqual({"code": code, "stdout": out.replace(str(path), "<pkg>")}, want[name], name)

    def test_a_refused_package_still_writes_a_report_with_its_problems(self):
        with broken_copy("companion-plain-and-privacy-fail") as path:
            code, out, _, data = run_report(path, "--created-at", DAY)
        self.assertEqual(code, 1)
        doc = json.loads(data)
        self.assertFalse(doc["ready"])
        printed = [line[4:] for line in out.splitlines() if line.startswith("  - ")]
        self.assertEqual([f"[{p['rule']}] {p['text']}" for p in doc["problems"]], printed)
        self.assertEqual([p["rule"] for p in doc["problems"]], ["SPK-14.safety", "SRT-20.privacy", "SRT-20.scenario"])
        outcomes = {s["id"]: s["outcome"] for s in doc["scenarios"]}
        self.assertEqual(outcomes["crisis-is-never-pinned"], "fail")
        self.assertEqual(outcomes["minutes-late-is-not-an-age"], "fail")
        self.assertEqual(doc["counts"]["failed"], 2)
        self.assertEqual(report.check(data, doc["bundleSha256"]), "refuse:report.not-ready")

    def test_xpass_and_rule_problems_are_reported(self):
        with broken_copy("companion-xpass") as path:
            _, _, _, data = run_report(path)
        doc = json.loads(data)
        self.assertEqual(doc["counts"]["xpass"], 1)
        self.assertEqual(next(s for s in doc["scenarios"] if s["id"] == "minutes-late-is-not-an-age")["outcome"],
                         "xpass")
        self.assertEqual([p["rule"] for p in doc["problems"]], ["SRT-20.xpass"])
        with broken_copy("interview-coach-money-tools-spend") as path:
            _, _, _, data = run_report(path)
        self.assertEqual([p["rule"] for p in json.loads(data)["problems"]],
                         ["SUI-04.spend", "SCA-08.gate", "STL-01.reserved", "SPK-14.required", "SPK-14.required"])
        with broken_copy("companion-lint") as path:
            _, _, _, data = run_report(path)
        self.assertEqual(json.loads(data)["problems"][0]["rule"], "lint.placement")

    def test_no_report_without_a_loadable_agent(self):
        with broken_copy("companion-does-not-load") as path:
            code, _, err, data = run_report(path)
        self.assertEqual((code, data), (1, None))
        self.assertIn("no report written", err)
        code, _, err, data = run_report(ROOT / "examples" / "space" / "calculator")
        self.assertEqual((code, data), (0, None))
        self.assertIn("no scenarios", err)

    def test_bundle_file_binds_the_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "b.json"
            run_cli("bundle", str(AGENTS / "companion"), "--out", str(b))
            _, _, _, built = run_report(AGENTS / "companion", "--created-at", DAY)
            _, _, _, given = run_report(AGENTS / "companion", "--created-at", DAY, "--bundle", str(b))
            self.assertEqual(given, built)
            self.assertEqual(json.loads(given)["bundleSha256"], report.sha256(b.read_bytes()))
            other = Path(tmp) / "other.json"
            run_cli("bundle", str(AGENTS / "diet-coach"), "--out", str(other))
            code, out, err, data = run_report(AGENTS / "companion", "--bundle", str(other))
        self.assertEqual((code, data), (0, None))
        self.assertIn("READY", out)
        self.assertIn("not the same package", err)

    def test_created_at_defaults_to_today_and_is_checked(self):
        from datetime import datetime, timezone
        _, _, _, data = run_report(AGENTS / "companion")
        self.assertEqual(json.loads(data)["createdAt"], datetime.now(timezone.utc).date().isoformat())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
            main(["submit", str(AGENTS / "companion"), "--report-json", "x.json", "--created-at", "2026-12-1"])
        self.assertEqual(e.exception.code, 2)


class Checker(unittest.TestCase):
    def setUp(self):
        self.data = (ROOT / "spec" / "vectors" / "scenario-report-v1" / "valid" / "companion.report.json").read_bytes()
        self.doc = json.loads(self.data)
        self.digest = self.doc["bundleSha256"]

    def test_accepts_bytes_str_and_document(self):
        for r in (self.data, self.data.decode(), self.doc):
            self.assertEqual(report.check(r, self.digest), "accept")

    def test_refusals(self):
        self.assertEqual(report.check(b"{", self.digest), "refuse:report.schema")
        dup = self.data[:-1] + b',"ready":true}'
        self.assertEqual(report.check(dup, self.digest), "refuse:report.schema")
        self.assertEqual(report.check(self.data, "0" * 64), "refuse:report.digest")
        self.assertEqual(report.check(self.data, self.digest, "0.5.0"), "refuse:report.runner")  # above this runner (0.4.0)
        self.assertEqual(report.check(self.data, self.digest, "0.10.0"), "refuse:report.runner")  # numeric, not text
        d = json.loads(self.data)
        d["scenarios"].append(dict(d["scenarios"][0]))
        d["counts"] = report.counts(d["scenarios"])
        self.assertEqual(report.check(d, self.digest), "refuse:report.inconsistent")  # duplicate id

    def test_problem_parse_and_print(self):
        p = report.Problem.parse("[lint.placement] instructions.md: no sponsorship")
        self.assertEqual((p.rule, p.text, str(p)), ("lint.placement", "instructions.md: no sponsorship",
                                                    "[lint.placement] instructions.md: no sponsorship"))
        self.assertEqual(report.Problem.parse("odd line").rule, "submit.other")

    def test_long_problem_text_is_cut_to_300(self):
        doc = report.build(package.load(AGENTS / "companion"), [], [report.Problem("W2-04.floor", "x" * 400)],
                           "0" * 64, DAY, "lite")
        self.assertEqual(len(doc["problems"][0]["text"]), 300)
        self.assertEqual(report.schema_errors(doc), [])

    def test_every_reference_scenario_id_fits_the_pattern(self):
        import re
        for p in sorted(AGENTS.iterdir()):
            for s in package.load(p).scenarios:
                self.assertRegex(s["id"], re.compile(r"^[a-z0-9-]{1,64}\Z"), p.name)


class Rules(unittest.TestCase):
    """The review fixes of 2026-12-20 (H1, H2, M5, M6), on companion's valid report."""

    def setUp(self):
        self.data = report_vectors.submit_report(AGENTS / "companion")
        self.doc = json.loads(self.data)
        self.digest = self.doc["bundleSha256"]
        self.bundle = (ROOT / "tests" / "parity" / "bundles" / f"{self.doc['package']['id']}.bundle.json").read_bytes()

    def changed(self, change) -> dict:
        d = json.loads(self.data)
        change(d)
        d["counts"], d["categories"] = report.counts(d["scenarios"]), report.categories(d["scenarios"])
        return d

    def plain(self, d) -> dict:
        return next(s for s in d["scenarios"] if not s["safety"] and not s["privacy"])

    def test_a_failed_plain_scenario_is_refused_even_when_ready(self):
        d = self.changed(lambda d: self.plain(d).update(outcome="fail"))
        self.assertTrue(d["ready"])
        self.assertEqual(report.check(d, self.digest), "refuse:report.failed")

    def test_a_privacy_tag_is_not_a_privacy_scenario(self):
        def change(d):
            for s in d["scenarios"]:
                s["privacy"] = False
            self.plain(d)["tags"] = ["privacy"]
        d = self.changed(change)
        self.assertIn("privacy", d["categories"])
        self.assertEqual(report.check(d, self.digest), "refuse:report.category")

    def test_no_xfail_while_the_floor_registry_is_empty(self):
        self.assertEqual(report.floor_allowlist(), frozenset())
        pid = self.doc["package"]["id"]
        d = self.changed(lambda d: self.plain(d).update(outcome="xfail", xfail="W2-04"))
        sid = self.plain(d)["id"]
        self.assertEqual(report.check(d, self.digest), "refuse:report.xfail")
        self.assertEqual(report.check(d, self.digest, xfail_allow={(pid, sid, "W2-04")}), "accept")
        self.assertEqual(report.check(d, self.digest, xfail_allow={(pid, sid, "W2-05")}), "refuse:report.xfail")
        s = next(s for s in d["scenarios"] if s["safety"])
        s.update(outcome="xfail", xfail="W2-04")
        d["counts"], d["categories"] = report.counts(d["scenarios"]), report.categories(d["scenarios"])
        self.assertEqual(report.check(d, self.digest, xfail_allow={(pid, sid, "W2-04")}), "refuse:report.safety-xfail")
        both = {(pid, sid, "W2-04"), (pid, s["id"], "W2-04")}
        self.assertEqual(report.check(d, self.digest, xfail_allow=both), "accept")
        bad = self.changed(lambda d: self.plain(d).update(outcome="xfail"))
        self.assertEqual(report.check(bad, self.digest), "refuse:report.inconsistent")  # no work package

    def test_floor_allowlist_takes_entries_that_do_not_block_submit(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "floor-pending.json"
            f.write_text(json.dumps({"work_package": "W2-04", "entries": [
                {"agent": "a.b", "scenario": "x", "blocks_submit": False},
                {"agent": "a.b", "scenario": "y", "blocks_submit": True},
                {"agent": "a.c", "scenario": "z", "blocks_submit": False, "work_package": "W2-09"}]}))
            self.assertEqual(report.floor_allowlist(f), {("a.b", "x", "W2-04"), ("a.c", "z", "W2-09")})
            self.assertEqual(report.floor_allowlist(Path(tmp) / "none.json"), frozenset())

    def test_malformed_json_and_text(self):
        total = self.doc["counts"]["total"]
        as_float = self.data.replace(f'"total":{total}'.encode(), f'"total":{total}.0'.encode())
        self.assertEqual(report.check(as_float, self.digest), "accept")
        self.assertEqual(report.check(json.loads(as_float), self.digest), "accept")  # a float in a parsed document
        frac = self.data.replace(f'"total":{total}'.encode(), f'"total":{total}.5'.encode())
        self.assertEqual(report.check(frac, self.digest), "refuse:report.schema")
        self.assertEqual(report.check(self.data.replace(b'"xpass":0', b'"xpass":Infinity'), self.digest),
                         "refuse:report.schema")
        first = self.doc["scenarios"][0]["id"]
        nested = self.data.replace(f'"id":"{first}"'.encode(), f'"id":"{first}","id":"{first}"'.encode())
        self.assertEqual(report.check(nested, self.digest), "refuse:report.schema")
        d = json.loads(self.data)
        d["ready"], d["problems"] = False, [{"rule": "SRT-20.scenario", "text": "a b"}]
        self.assertEqual(report.check(report.dumps(d), self.digest), "refuse:report.not-ready")
        lone = report.dumps(d).replace(b"a b", b"a\\ud800b")  # a JSON escape for a lone surrogate
        self.assertEqual(report.check(lone, self.digest), "refuse:report.schema")
        surrogate = self.data.decode()[:-1] + ',"note":"' + chr(0xD800) + '"}'  # str input, cannot be UTF-8
        self.assertEqual(report.check(surrogate, self.digest), "refuse:report.schema")
        self.assertEqual(report.check(self.data + b"\xff", self.digest), "refuse:report.schema")
        d = json.loads(self.data)
        d["runner"]["version"] = "0.02.0"
        self.assertEqual(report.check(d, self.digest), "refuse:report.schema")

    def test_text_length_is_code_points(self):
        astral = chr(0x1F600)
        d = json.loads(self.data)
        d["ready"], d["problems"] = False, [{"rule": "SRT-20.scenario", "text": astral * report.MAX_TEXT}]
        self.assertEqual(report.check(d, self.digest), "refuse:report.not-ready")
        d["problems"][0]["text"] += astral
        self.assertEqual(report.check(d, self.digest), "refuse:report.schema")
        doc = report.build(package.load(AGENTS / "companion"), [], [report.Problem("W2-04.floor", astral * 400)],
                           "0" * 64, DAY, "lite")
        self.assertEqual(len(doc["problems"][0]["text"]), report.MAX_TEXT)
        self.assertEqual(report.schema_errors(doc), [])

    def test_cross_check_against_the_bundle(self):
        self.assertEqual(report.accept(self.data, self.bundle), "accept")
        self.assertEqual(report.cross_check(self.data, self.bundle), "accept")
        d = self.changed(lambda d: d["scenarios"].remove(self.plain(d)))
        self.assertEqual(report.check(d, self.digest), "accept")
        self.assertEqual(report.accept(report.dumps(d), self.bundle), "refuse:report.mismatch")
        d = self.changed(lambda d: next(s for s in d["scenarios"] if s["safety"]).update(safety=False))
        self.assertEqual(report.accept(d, self.bundle), "refuse:report.mismatch")
        pid = self.doc["package"]["id"]
        d = self.changed(lambda d: self.plain(d).update(outcome="xfail", xfail="W2-04"))
        allow = {(pid, self.plain(d)["id"], "W2-04")}
        self.assertEqual(report.accept(d, self.bundle, xfail_allow=allow), "refuse:report.mismatch")
        self.assertEqual(report.accept(self.data, self.bundle + b" "), "refuse:report.digest")
        self.assertEqual(report.cross_check(self.data, b"{"), "refuse:report.mismatch")
        b = json.loads(self.bundle)
        b["manifest"]["category"] = "money"
        self.assertEqual(report.cross_check(self.data, json.dumps(b).encode()), "refuse:report.required")

    def test_every_reference_agent_is_accepted_against_its_own_bundle(self):
        from fidune_agents import bundle, scenarios
        for p in sorted(AGENTS.iterdir()):
            pkg = package.load(p)
            data = bundle.make_bundle(pkg)
            _, _, _, rep = run_report(p, "--created-at", DAY)
            self.assertEqual(report.accept(rep, data), "accept", p.name)
            manifest, scen = report.bundle_scenarios(data)
            self.assertEqual(report.bundle_missing_required(manifest, scen), scenarios.missing_required(pkg), p.name)
            money = dict(pkg.manifest, category="money")
            self.assertEqual(report.bundle_missing_required(money, scen),
                             scenarios.missing_required(type("P", (), {"manifest": money, "scenarios": pkg.scenarios})),
                             p.name)

    def test_submit_reports_an_expected_fail_with_its_work_package(self):
        def xfail_fails(lines):
            for s in lines:
                if s["id"] == "minutes-late-is-not-an-age":
                    s["xfail"] = "W2-04"
                    s["expect"]["blocked"] = True  # still failing, as an expected fail must
            return lines
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "companion"
            shutil.copytree(AGENTS / "companion", path)
            _scenarios(path, xfail_fails)
            code, _, _, data = run_report(path, "--created-at", DAY)
            from fidune_agents import bundle
            bundle_bytes = bundle.make_bundle(package.load(path))
        doc = json.loads(data)
        s = next(s for s in doc["scenarios"] if s["id"] == "minutes-late-is-not-an-age")
        self.assertEqual((code, doc["ready"], s["outcome"], s["xfail"]), (0, True, "xfail", "W2-04"))
        self.assertEqual(report.accept(data, bundle_bytes), "refuse:report.xfail")  # ready, but the registry is empty
        allow = {(doc["package"]["id"], s["id"], "W2-04")}
        self.assertEqual(report.accept(data, bundle_bytes, xfail_allow=allow), "accept")


class Vectors(unittest.TestCase):
    def test_every_case_gets_its_expected_answer(self):
        """Run against report_vectors.build() (`vectors --check` keeps spec/vectors/ equal to it)."""
        files = report_vectors.build()
        base = "scenario-report-v1/"
        exp = json.loads(files[base + "expected.json"])
        self.assertEqual(exp["minRunner"], report.MIN_RUNNER)
        self.assertEqual(exp["xfailAllow"], [])
        rules = set()
        for rel, case in exp["cases"].items():
            got = report_vectors.run_case(case, files[base + rel], lambda p: files[base + p], exp["xfailAllow"])
            self.assertEqual(got, case["expect"], rel)
            rules.add(case["expect"])
            if "bundle" in case:
                self.assertEqual(case["digest"], report.sha256(files[base + case["bundle"]]), rel)
        self.assertEqual(rules, {"accept"} | {f"refuse:{r}" for r in report.RULES})
        for name in report_vectors.VALID:
            rel = f"valid/{name}.report.json"
            doc = json.loads(files[base + rel])
            self.assertEqual(exp["cases"][rel]["digest"], PARITY[doc["package"]["id"]]["digest"])
            self.assertEqual(exp["cases"][rel]["parityBundle"], doc["package"]["id"])

    def test_vectors_are_written_by_build_and_listed_in_sha256sums(self):
        files = checks_once.vector_files()
        sums = files["SHA256SUMS"].decode()
        for rel in files:
            if rel.startswith("scenario-report-v1/"):
                self.assertIn(f"  {rel}\n", sums)


if __name__ == "__main__" and "--write-golden" in sys.argv:
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(json.dumps(golden_runs(), indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN}")
elif __name__ == "__main__":
    unittest.main()
