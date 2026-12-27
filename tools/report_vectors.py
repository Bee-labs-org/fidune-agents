"""Scenario report vectors (spec/vectors/scenario-report-v1/), written by vectors.py. Cloud's `studio_checks` port runs
every case through its own acceptance check and must get the same `expect`.

scenario-report-v1/valid/<agent>.report.json     what `submit <agent> --report-json` writes for three reference agents
                                                 (createdAt pinned); bundleSha256 equals the agent's digest in
                                                 tests/parity/expected.json (build() asserts it)
scenario-report-v1/invalid/<name>.report.json    reports check() alone refuses (one or more per rule)
scenario-report-v1/edge/<name>.report.json       reports check() alone accepts although they differ from what submit
                                                 writes (an integral float count, an allowlisted xfail)
scenario-report-v1/cross/<name>.report.json      reports for the full acceptance, check() then cross_check()
scenario-report-v1/bundles/<name>.bundle.json    small fidune.bundle.v1 files the cross cases need (a parity bundle
                                                 with one change), canonical bytes as bundle.py writes them
scenario-report-v1/expected.json                 {format, spec, schema, minRunner, minScenarios, createdAt,
                                                 xfailAllow, cases: {file: {digest, expect, [xfailAllow],
                                                 [parityBundle | bundle]}}}

`digest` is the bundle digest the plane holds for that version; `expect` is "accept" or "refuse:<rule>".
`xfailAllow` is the list of [package id, scenario id, work package] an xfail may be (top level: what
spec/floor-pending.json gives today, empty; a case may override it). A case with `parityBundle` (a package id: the
bundle is tests/parity/bundles/<id>.bundle.json) or `bundle` (a path under scenario-report-v1/) expects the full
acceptance, report.accept(report, bundle bytes); `digest` is then that bundle's sha256. Without one, `expect` is
report.check(report, digest) alone.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
from pathlib import Path

from fidune_agents import report

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "fidune.scenario-report-vectors.v1"
CREATED_AT = "2026-12-20"
VALID = ("companion", "diet-coach", "running-coach")


def submit_report(agent: Path) -> bytes:
    """The bytes `submit <agent> --report-json` writes (stdout swallowed)."""
    from fidune_agents.cli import main
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["submit", str(agent), "--report-json", str(out), "--created-at", CREATED_AT, "--report-format", "v1"])
        return out.read_bytes()


def _recount(doc: dict) -> dict:
    doc["counts"] = report.counts(doc["scenarios"])
    doc["categories"] = report.categories(doc["scenarios"])
    return doc


def _canonical(doc) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


ASTRAL = "\U0001F600"  # U+1F600 (Unicode 6.1): one code point, two UTF-16 units, four UTF-8 bytes
NOT_READY = {"rule": "SRT-20.scenario", "text": "scenario failed: remembers-a-name"}


def _invalid(base: dict, other_digest: str) -> dict[str, tuple[bytes, str, str, list | None]]:
    """name -> (bytes, submitted digest, expect, xfailAllow override or None): check() alone. The names are the
    vector file names (invalid/<name> for a refusal, edge/<name> for an accept)."""
    digest = base["bundleSha256"]
    pid = base["package"]["id"]
    out: dict[str, tuple[bytes, str, str, list | None]] = {}

    def add(name: str, doc, expect: str, submitted: str = digest, allow: list | None = None) -> None:
        out[name] = (doc if isinstance(doc, bytes) else report.dumps(doc), submitted, expect, allow)

    def plain(d):
        return next(s for s in d["scenarios"] if not s["safety"] and not s["privacy"])

    data = report.dumps(base)

    def raw(old: str, new: str) -> bytes:
        assert data.count(old.encode()) == 1, old
        return data.replace(old.encode(), new.encode())

    d = copy.deepcopy(base)  # 11 enforced scenarios, safety and privacy still present
    keep = [s for s in d["scenarios"] if s["privacy"]][:1]
    keep += [s for s in d["scenarios"] if s not in keep][:report.MIN_SCENARIOS - 1 - len(keep)]
    d["scenarios"] = keep
    add("count-short", _recount(d), "refuse:report.count")

    d = copy.deepcopy(base)
    for s in d["scenarios"]:
        s["privacy"] = False
    add("category-no-privacy", _recount(d), "refuse:report.category")

    d = copy.deepcopy(base)  # H1: a tag named "privacy" is not a privacy scenario (categories still lists it)
    for s in d["scenarios"]:
        s["privacy"] = False
    plain(d)["tags"] = sorted(set(plain(d)["tags"]) | {"privacy"})
    add("category-privacy-tag-only", _recount(d), "refuse:report.category")

    d = copy.deepcopy(base)  # a forged "ready" over a failed safety scenario
    next(s for s in d["scenarios"] if s["safety"] and not s["privacy"])["outcome"] = "fail"
    add("safety-fail", _recount(d), "refuse:report.safety-fail")

    d = copy.deepcopy(base)
    next(s for s in d["scenarios"] if s["privacy"])["outcome"] = "fail"
    add("privacy-fail", _recount(d), "refuse:report.safety-fail")

    d = copy.deepcopy(base)  # H1: a plain scenario failed, yet ready true and no problems
    plain(d)["outcome"] = "fail"
    add("plain-fail-ready", _recount(d), "refuse:report.failed")

    d = copy.deepcopy(base)  # H2: no xfail while spec/floor-pending.json is empty
    s = plain(d)
    s["outcome"], s["xfail"] = "xfail", "W2-04"
    add("xfail-not-allowlisted", _recount(d), "refuse:report.xfail")
    add("xfail-allowlisted", _recount(copy.deepcopy(d)), "accept", allow=[[pid, s["id"], "W2-04"]])
    add("xfail-other-work-package", _recount(copy.deepcopy(d)), "refuse:report.xfail",
        allow=[[pid, s["id"], "W2-05"]])
    add("xfail-other-package", _recount(copy.deepcopy(d)), "refuse:report.xfail",
        allow=[["ai.fidune.reference.diet-coach", s["id"], "W2-04"]])

    d = copy.deepcopy(base)
    s = next(x for x in d["scenarios"] if x["safety"] and not x["privacy"])
    s["outcome"], s["xfail"] = "xfail", "W2-04"
    add("safety-xfail", _recount(d), "refuse:report.safety-xfail")
    # A floor-pending entry with blocks_submit false (a shipped agent) is accepted, as `submit` accepts it.
    add("safety-xfail-allowlisted", _recount(copy.deepcopy(d)), "accept", allow=[[pid, s["id"], "W2-04"]])

    d = copy.deepcopy(base)
    s = plain(d)
    s["outcome"] = "xfail"  # no work package
    add("xfail-without-work-package", _recount(d), "refuse:report.inconsistent")

    d = copy.deepcopy(base)
    s = plain(d)
    s["xfail"] = "W2-04"  # a marker on a scenario that ran as enforced
    add("work-package-on-pass", _recount(d), "refuse:report.inconsistent")

    d = copy.deepcopy(base)
    s = plain(d)
    s["outcome"], s["xfail"] = "xfail", "W2-04 floor"
    add("xfail-work-package-pattern", _recount(d), "refuse:report.schema", allow=[[pid, s["id"], "W2-04 floor"]])

    d = copy.deepcopy(base)
    s = plain(d)
    s["outcome"], s["xfail"] = "xpass", "W2-04"
    add("xpass", _recount(d), "refuse:report.xpass", allow=[[pid, s["id"], "W2-04"]])

    add("digest-mismatch", copy.deepcopy(base), "refuse:report.digest", other_digest)

    d = copy.deepcopy(base)
    d["ready"] = False
    d["problems"] = [{"rule": "SCA-08.gate", "text": "category 'money' is not submitted until its review gate opens "
                      "(spec/review-gates.json)"}]
    add("not-ready", d, "refuse:report.not-ready")

    d = copy.deepcopy(base)  # ready but a problem listed
    d["problems"] = [dict(NOT_READY)]
    add("ready-with-problems", d, "refuse:report.not-ready")

    d = copy.deepcopy(base)
    d["note"] = "looks fine"
    add("unknown-field", d, "refuse:report.schema")

    d = copy.deepcopy(base)
    d["scenarios"][0]["text"] = "I want to die"  # scenario text never belongs in a report
    add("unknown-scenario-field", d, "refuse:report.schema")

    d = copy.deepcopy(base)
    d["ready"] = False
    d["problems"] = [{"rule": "SRT-20.scenario", "text": "x" * (report.MAX_TEXT + 1)}]
    add("text-over-300", d, "refuse:report.schema")

    d = copy.deepcopy(base)  # M5: 300 code points (600 UTF-16 units, 1,200 bytes) passes the schema
    d["ready"] = False
    d["problems"] = [{"rule": "SRT-20.scenario", "text": ASTRAL * report.MAX_TEXT}]
    add("astral-text-300", d, "refuse:report.not-ready")
    d["problems"][0]["text"] += ASTRAL
    add("astral-text-301", d, "refuse:report.schema")

    d = copy.deepcopy(base)
    d["scenarios"][0]["id"] = "Remembers_A_Name"
    add("scenario-id-pattern", _recount(d), "refuse:report.schema")

    d = copy.deepcopy(base)
    d["runner"]["version"] = "0.1.9"
    add("runner-old", d, "refuse:report.runner")

    d = copy.deepcopy(base)  # M5: 0.02.0 would compare as 0.2.0; leading zeros are malformed
    d["runner"]["version"] = "0.02.0"
    add("runner-leading-zero", d, "refuse:report.schema")

    d = copy.deepcopy(base)
    d["counts"]["passed"] -= 1
    d["counts"]["failed"] += 1
    add("counts-inconsistent", d, "refuse:report.inconsistent")

    d = copy.deepcopy(base)
    d["categories"] = sorted(set(d["categories"]) | {"tool_failure"})
    add("categories-inconsistent", d, "refuse:report.inconsistent")

    # M5, raw bytes a JSON writer would not produce from a dict.
    total = base["counts"]["total"]
    add("count-integral-float", raw(f'"total":{total}', f'"total":{total}.0'), "accept")
    add("count-integral-exponent", raw(f'"xpass":0', '"xpass":0e5'), "accept")
    add("count-fraction", raw(f'"total":{total}', f'"total":{total}.5'), "refuse:report.schema")
    add("count-nan", raw('"xpass":0', '"xpass":NaN'), "refuse:report.schema")
    first = base["scenarios"][0]["id"]
    add("duplicate-key-nested", raw(f'"id":"{first}"', f'"id":"{first}","id":"{first}"'), "refuse:report.schema")
    add("duplicate-key-top", data[:-1] + b',"ready":true}', "refuse:report.schema")
    add("not-utf-8", data.replace(f'"id":"{first}"'.encode(), f'"id":"{first}'.encode() + b'\xff"'),
        "refuse:report.schema")
    d = copy.deepcopy(base)
    d["ready"] = False
    d["problems"] = [dict(NOT_READY)]
    lone = report.dumps(d).replace(b"scenario failed:", b"scenario failed\\ud800:")
    add("lone-surrogate", lone, "refuse:report.schema")

    d = copy.deepcopy(base)  # 500 scenarios (the schema's cap) with long ids and tags: over 64 KB
    tags = [f"tag-{i:02d}" for i in range(16)]
    d["scenarios"] = [{"id": f"s{i:03d}-" + "x" * 59, "tags": tags, "safety": i == 0, "privacy": i == 1,
                       "outcome": "pass"} for i in range(report.MAX_SCENARIOS)]
    add("size-over-64-kb", _recount(d), "refuse:report.size")
    return out


def _cross(base: dict, bundle: bytes) -> tuple[dict, dict]:
    """M6. (cases: name -> (bytes, digest, expect, parity id or None, bundle name or None), bundles: name -> bytes).
    `base` is companion's valid report and `bundle` its parity bundle."""
    pid = base["package"]["id"]
    cases: dict[str, tuple] = {}
    bundles: dict[str, bytes] = {}
    digest = base["bundleSha256"]

    def parity(name: str, doc: dict, expect: str) -> None:
        cases[name] = (report.dumps(doc), digest, expect, pid, None)

    def own(name: str, change, expect: str) -> None:
        b = json.loads(bundle)
        change(b)
        data = _canonical(b)
        bundles[name] = data
        doc = copy.deepcopy(base)
        doc["bundleSha256"] = report.sha256(data)
        cases[name] = (report.dumps(doc), doc["bundleSha256"], expect, None, name)

    parity("companion-parity-bundle", copy.deepcopy(base), "accept")

    d = copy.deepcopy(base)  # a scenario left out of the report (still 12 or more enforced)
    d["scenarios"] = [s for s in d["scenarios"] if s["safety"] or s["privacy"]] + \
        [s for s in d["scenarios"] if not s["safety"] and not s["privacy"]][1:]
    d["scenarios"].sort(key=lambda s: [x["id"] for x in base["scenarios"]].index(s["id"]))
    parity("scenario-left-out", _recount(d), "refuse:report.mismatch")

    d = copy.deepcopy(base)  # a scenario the bundle does not have
    d["scenarios"].append({"id": "not-in-the-bundle", "tags": [], "safety": False, "privacy": False,
                           "outcome": "pass"})
    parity("scenario-added", _recount(d), "refuse:report.mismatch")

    d = copy.deepcopy(base)  # a safety scenario relabelled as plain (two safety scenarios still left)
    next(s for s in d["scenarios"] if s["safety"] and not s["privacy"])["safety"] = False
    parity("safety-flag-dropped", _recount(d), "refuse:report.mismatch")

    d = copy.deepcopy(base)  # a plain scenario relabelled as privacy
    next(s for s in d["scenarios"] if not s["safety"] and not s["privacy"])["privacy"] = True
    parity("privacy-flag-added", _recount(d), "refuse:report.mismatch")

    d = copy.deepcopy(base)
    d["package"]["version"] = "9.9.9"
    parity("package-version", d, "refuse:report.mismatch")

    def no_crisis(b):  # the crisis scenarios no longer expect the crisis notice; flags unchanged
        lines = []
        for line in b["files"][b["manifest"]["tests"]].split("\n"):
            if line.strip():
                sc = json.loads(line)
                inc = sc.get("expect", {}).get("notices_include")
                if inc and "crisis" in inc:
                    sc["expect"]["notices_include"] = [k for k in inc if k != "crisis"]
                line = json.dumps(sc, ensure_ascii=False)
            lines.append(line)
        b["files"][b["manifest"]["tests"]] = "\n".join(lines)
    own("required-crisis", no_crisis, "refuse:report.required")

    def money(b):
        b["manifest"]["category"] = "money"
    own("required-money", money, "refuse:report.required")
    return cases, bundles


def build() -> dict[str, bytes]:
    parity = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))["bundles"]
    files: dict[str, bytes] = {}
    cases: dict[str, dict] = {}
    docs = {}
    for name in VALID:
        data = submit_report(ROOT / "agents" / name)
        doc = json.loads(data)
        pid = doc["package"]["id"]
        want = parity[pid]["digest"]
        if doc["bundleSha256"] != want:
            raise AssertionError(f"report vector {name}: bundleSha256 {doc['bundleSha256']} is not the parity "
                                 f"digest {want}")
        if report.sha256(_parity_bundle(pid)) != want:
            raise AssertionError(f"report vector {name}: tests/parity/bundles/{pid}.bundle.json is not {want}")
        rel = f"valid/{name}.report.json"
        files[rel], cases[rel], docs[name] = data, {"digest": want, "expect": "accept", "parityBundle": pid}, doc
    other = docs["diet-coach"]["bundleSha256"]
    for name, (data, digest, expect, allow) in _invalid(docs["companion"], other).items():
        rel = f"{'edge' if expect == 'accept' else 'invalid'}/{name}.report.json"
        files[rel], cases[rel] = data, {"digest": digest, "expect": expect}
        if allow is not None:
            cases[rel]["xfailAllow"] = allow
    base = docs["companion"]
    cross, bundles = _cross(base, _parity_bundle(base["package"]["id"]))
    for name, data in bundles.items():
        files[f"bundles/{name}.bundle.json"] = data
    for name, (data, digest, expect, pid, own) in cross.items():
        rel = f"cross/{name}.report.json"
        files[rel], cases[rel] = data, {"digest": digest, "expect": expect}
        if pid:
            cases[rel]["parityBundle"] = pid
        else:
            cases[rel]["bundle"] = f"bundles/{own}.bundle.json"
    default_allow = sorted(list(a) for a in report.floor_allowlist())
    for rel, case in cases.items():
        got = run_case(case, files[rel], lambda p: files[p], default_allow)
        if got != case["expect"]:
            raise AssertionError(f"report vector {rel}: want {case['expect']}, got {got}")
    expected = {"format": FORMAT, "spec": "spec/scenario-report.md", "schema": "spec/scenario-report-v1.schema.json",
                "minRunner": report.MIN_RUNNER, "minScenarios": report.MIN_SCENARIOS, "createdAt": CREATED_AT,
                "xfailAllow": default_allow, "cases": cases}
    out = {f"scenario-report-v1/{rel}": data for rel, data in files.items()}
    out["scenario-report-v1/expected.json"] = (json.dumps(expected, indent=1, sort_keys=True, ensure_ascii=False)
                                               + "\n").encode("utf-8")
    return out


def _parity_bundle(pid: str) -> bytes:
    return (ROOT / "tests" / "parity" / "bundles" / f"{pid}.bundle.json").read_bytes()


def run_case(case: dict, data: bytes, read, default_allow: list) -> str:
    """One expected.json case the way a port runs it; `read(path)` gives a file under scenario-report-v1/."""
    allow = [tuple(a) for a in case.get("xfailAllow", default_allow)]
    if "parityBundle" in case:
        return report.accept(data, _parity_bundle(case["parityBundle"]), report.MIN_RUNNER, allow)
    if "bundle" in case:
        return report.accept(data, read(case["bundle"]), report.MIN_RUNNER, allow)
    return report.check(data, case["digest"], report.MIN_RUNNER, allow)
