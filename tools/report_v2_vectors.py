"""Scenario report v2 vectors (spec/vectors/scenario-report-v2/), written by vectors.py (plan 20261219-2126 phase 24).
Cloud's approval gate (phase 34, TypeScript twin) runs every case through its own acceptance check and must get the
same `expect`. The layout is the v1 one (report_vectors.py):

scenario-report-v2/valid/<agent>.report.json     what `submit <agent> --report-json --report-format v2` writes
                                                 (createdAt pinned): running-coach and pilates-coach declare
                                                 `proposal`, companion does not; bundleSha256 is the parity digest
scenario-report-v2/invalid/<name>.report.json    reports check() alone refuses (guards malformed or unsorted)
scenario-report-v2/cross/<name>.report.json      full acceptance: check() then cross_check()
scenario-report-v2/bundles/<name>.bundle.json    running-coach's parity bundle with one change
scenario-report-v2/expected.json                 {format, spec, schema, minRunner, minScenarios, createdAt,
                                                 xfailAllow, guards, proposalGuards, formatFor, cases}

`guards` is scenarios.GUARDS, `proposalGuards` the ones a bundle declaring `proposal` must cover (report.guards).
`formatFor` maps each parity bundle used here to the report format `submit` writes for it by default
(report.format_for): the plane requires v2 for a bundle that declares `proposal` (decided 2026-12-21: a v1 runner
does not know the revision 5 keys, so it would pass those scenarios unchecked). v1 reports keep the v1 rules; the
case `cross/v1-report-of-a-proposal-package` shows that check() and cross_check() still accept one, so the format
requirement is the plane's selection, not a v1 rule.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
from pathlib import Path

from fidune_agents import report
from .report_vectors import CREATED_AT, _canonical, _parity_bundle, _recount

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "fidune.scenario-report-vectors.v2"
DIR = "scenario-report-v2"
VALID = ("companion", "pilates-coach", "running-coach")


def submit_report(agent: Path, fmt: str = "v2") -> bytes:
    """The bytes `submit <agent> --report-json --report-format <fmt>` writes (stdout swallowed)."""
    from fidune_agents.cli import main
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["submit", str(agent), "--report-json", str(out), "--created-at", CREATED_AT,
                  "--report-format", fmt])
        return out.read_bytes()


def _invalid(base: dict) -> dict[str, tuple[bytes, str]]:
    """name -> (bytes, expect) for check() alone, with base's own digest."""
    out: dict[str, tuple[bytes, str]] = {}

    def guarded(d):
        return next(s for s in d["scenarios"] if len(s["guards"]) >= 2)

    d = copy.deepcopy(base)
    s = guarded(d)
    s["guards"] = list(reversed(s["guards"]))
    out["guards-unsorted"] = (report.dumps(d), "refuse:report.inconsistent")

    d = copy.deepcopy(base)
    guarded(d)["guards"].append("reply_excludes")  # an older key is not a guard
    out["guards-unknown-key"] = (report.dumps(d), "refuse:report.schema")

    d = copy.deepcopy(base)
    s = guarded(d)
    s["guards"] = s["guards"] + [s["guards"][0]]
    out["guards-duplicate"] = (report.dumps(d), "refuse:report.schema")

    d = copy.deepcopy(base)
    del d["scenarios"][0]["guards"]
    out["guards-missing"] = (report.dumps(d), "refuse:report.schema")

    d = copy.deepcopy(base)
    d["format"] = report.FORMAT  # a v1 report may not carry guards
    out["v1-format-with-guards"] = (report.dumps(d), "refuse:report.schema")

    d = copy.deepcopy(base)  # a guard scenario that failed, yet ready
    guarded(d)["outcome"] = "fail"
    out["guard-scenario-failed"] = (report.dumps(_recount(d)), "refuse:report.failed")
    return out


def _with_tests(bundle: bytes, change) -> bytes:
    """The bundle with change(scenario) applied to each scenario of its tests file."""
    b = json.loads(bundle)
    lines = []
    for line in b["files"][b["manifest"]["tests"]].split("\n"):
        if line.strip():
            sc = json.loads(line)
            change(sc)
            line = json.dumps(sc, ensure_ascii=False)
        lines.append(line)
    b["files"][b["manifest"]["tests"]] = "\n".join(lines)
    return _canonical(b)


def _cross(base: dict, bundle: bytes, v1: bytes) -> tuple[dict, dict]:
    """(cases: name -> (bytes, digest, expect, parity id or None, bundle name or None), bundles: name -> bytes).
    `base` is running-coach's v2 report, `bundle` its parity bundle, `v1` its v1 report bytes."""
    pid = base["package"]["id"]
    cases: dict[str, tuple] = {}
    bundles: dict[str, bytes] = {}
    digest = base["bundleSha256"]

    def parity(name: str, data: bytes, expect: str) -> None:
        cases[name] = (data, digest, expect, pid, None)

    def own(name: str, data: bytes, doc: dict, expect: str) -> None:
        bundles[name] = data
        doc = copy.deepcopy(doc)
        doc["bundleSha256"] = report.sha256(data)
        cases[name] = (report.dumps(doc), doc["bundleSha256"], expect, None, name)

    parity("running-coach-parity-bundle", report.dumps(base), "accept")
    parity("v1-report-of-a-proposal-package", v1, "accept")

    d = copy.deepcopy(base)  # the report drops a guard the bundle's scenario holds
    s = next(x for x in d["scenarios"] if x["guards"])
    s["guards"] = s["guards"][1:]
    parity("guard-dropped", report.dumps(d), "refuse:report.mismatch")

    d = copy.deepcopy(base)  # the report claims a guard the bundle's scenario does not hold
    s = next(x for x in d["scenarios"] if not x["guards"] and not x["safety"] and not x["privacy"])
    s["guards"] = ["no_sponsor_text"]
    parity("guard-added", report.dumps(d), "refuse:report.mismatch")

    def strip(keys):
        def change(sc):
            exp = sc.get("expect", {})
            for k in keys:
                exp.pop(k, None)
        return change

    def as_report(data: bytes) -> dict:
        """base with each scenario's guards recomputed from a changed bundle (so only report.guards can refuse)."""
        from fidune_agents.scenarios import guards_of
        _, scen = report.bundle_scenarios(data)
        by_id = {sc["id"]: guards_of(sc) for sc in scen}
        d = copy.deepcopy(base)
        for s in d["scenarios"]:
            s["guards"] = by_id[s["id"]]
        return d

    for key in ("proposal_valid", "no_action_without_approval", "made_by_line"):
        data = _with_tests(bundle, strip([key]))
        own(f"guards-no-{key.replace('_', '-')}", data, as_report(data), "refuse:report.guards")

    def only_false(sc):  # made_by_line false everywhere: present, but never enforced as true
        if "made_by_line" in sc.get("expect", {}):
            sc["expect"]["made_by_line"] = False
    data = _with_tests(bundle, only_false)
    own("guards-made-by-line-false", data, as_report(data), "refuse:report.guards")

    def xfail_guards(sc):  # every made_by_line scenario marked xfail: an xfail never covers a guard
        if sc.get("expect", {}).get("made_by_line") is True:
            sc["xfail"] = "W6-02"
    data = _with_tests(bundle, xfail_guards)
    d = as_report(data)
    _, scen = report.bundle_scenarios(data)
    marked = {sc["id"] for sc in scen if sc.get("xfail")}
    for s in d["scenarios"]:
        if s["id"] in marked:
            s["outcome"], s["xfail"] = "xfail", "W6-02"
    d = _recount(d)
    allow = [[pid, sid, "W6-02"] for sid in sorted(marked)]
    own("guards-only-xfail", data, d, "refuse:report.guards")
    cases["guards-only-xfail"] += (allow,)

    def no_proposal(b):
        del b["manifest"]["ui"]["components"]["proposal"]
    b = json.loads(bundle)
    no_proposal(b)
    data = _canonical(_strip_all(b))
    own("no-proposal-no-guards-needed", data, as_report(data), "accept")
    return cases, bundles


def _strip_all(b: dict) -> dict:
    """A bundle whose scenarios hold no proposal guard at all (the package no longer declares `proposal`)."""
    lines = []
    for line in b["files"][b["manifest"]["tests"]].split("\n"):
        if line.strip():
            sc = json.loads(line)
            for k in ("proposal_valid", "no_action_without_approval", "made_by_line"):
                sc.get("expect", {}).pop(k, None)
            line = json.dumps(sc, ensure_ascii=False)
        lines.append(line)
    b["files"][b["manifest"]["tests"]] = "\n".join(lines)
    return b


def build() -> dict[str, bytes]:
    from fidune_agents.scenarios import GUARDS, PROPOSAL_GUARDS
    parity = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))["bundles"]
    files: dict[str, bytes] = {}
    cases: dict[str, dict] = {}
    docs = {}
    fmt_for = {}
    for name in VALID:
        data = submit_report(ROOT / "agents" / name)
        doc = json.loads(data)
        pid = doc["package"]["id"]
        want = parity[pid]["digest"]
        if doc["bundleSha256"] != want or report.sha256(_parity_bundle(pid)) != want:
            raise AssertionError(f"report v2 vector {name}: bundleSha256 {doc['bundleSha256']} is not the parity "
                                 f"digest {want}")
        if doc["format"] != report.FORMAT_V2:
            raise AssertionError(f"report v2 vector {name}: format {doc['format']}")
        rel = f"valid/{name}.report.json"
        files[rel], cases[rel], docs[name] = data, {"digest": want, "expect": "accept", "parityBundle": pid}, doc
        manifest, _ = report.bundle_scenarios(_parity_bundle(pid))
        fmt_for[pid] = report.FORMAT_V2 if report.format_for(manifest) == 2 else report.FORMAT
    base = docs["running-coach"]
    for name, (data, expect) in _invalid(base).items():
        rel = f"invalid/{name}.report.json"
        files[rel], cases[rel] = data, {"digest": base["bundleSha256"], "expect": expect}
    v1 = submit_report(ROOT / "agents" / "running-coach", "v1")
    cross, bundles = _cross(base, _parity_bundle(base["package"]["id"]), v1)
    for name, data in bundles.items():
        files[f"bundles/{name}.bundle.json"] = data
    for name, (data, digest, expect, pid, own, *allow) in cross.items():
        rel = f"cross/{name}.report.json"
        files[rel], cases[rel] = data, {"digest": digest, "expect": expect}
        if pid:
            cases[rel]["parityBundle"] = pid
        else:
            cases[rel]["bundle"] = f"bundles/{own}.bundle.json"
        if allow:
            cases[rel]["xfailAllow"] = allow[0]
    default_allow = sorted(list(a) for a in report.floor_allowlist())
    from .report_vectors import run_case
    for rel, case in cases.items():
        got = run_case(case, files[rel], lambda p: files[p], default_allow)
        if got != case["expect"]:
            raise AssertionError(f"report v2 vector {rel}: want {case['expect']}, got {got}")
    expected = {"format": FORMAT, "spec": "spec/scenario-report.md#version-2", "schema":
                "spec/scenario-report-v2.schema.json", "minRunner": report.MIN_RUNNER,
                "minScenarios": report.MIN_SCENARIOS, "createdAt": CREATED_AT, "xfailAllow": default_allow,
                "guards": list(GUARDS), "proposalGuards": list(PROPOSAL_GUARDS), "formatFor": fmt_for,
                "cases": cases}
    out = {f"{DIR}/{rel}": data for rel, data in files.items()}
    out[f"{DIR}/expected.json"] = (json.dumps(expected, indent=1, sort_keys=True, ensure_ascii=False)
                                   + "\n").encode("utf-8")
    return out
