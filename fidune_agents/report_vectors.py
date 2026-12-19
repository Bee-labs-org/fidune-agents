"""Scenario report vectors (spec/vectors/scenario-report-v1/), written by vectors.py. Cloud's `studio_checks` port runs
every case through its own acceptance check and must get the same `expect`.

scenario-report-v1/valid/<agent>.report.json     what `submit <agent> --report-json` writes for three reference agents
                                                 (createdAt pinned); bundleSha256 equals the agent's digest in
                                                 tests/parity/expected.json (build() asserts it)
scenario-report-v1/invalid/<name>.report.json    one report per refusal rule (spec/scenario-report.md)
scenario-report-v1/expected.json                 {format, spec, schema, minRunner, minScenarios, createdAt,
                                                 cases: {file: {digest, expect: "accept" | "refuse:<rule>"}}}:
                                                 `digest` is the bundle digest the plane holds for that version
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
from pathlib import Path

from . import report

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "fidune.scenario-report-vectors.v1"
CREATED_AT = "2026-12-20"
VALID = ("companion", "diet-coach", "running-coach")


def submit_report(agent: Path) -> bytes:
    """The bytes `submit <agent> --report-json` writes (stdout swallowed)."""
    from .cli import main
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["submit", str(agent), "--report-json", str(out), "--created-at", CREATED_AT])
        return out.read_bytes()


def _recount(doc: dict) -> dict:
    doc["counts"] = report.counts(doc["scenarios"])
    doc["categories"] = report.categories(doc["scenarios"])
    return doc


def _invalid(base: dict, other_digest: str) -> dict[str, tuple[bytes, str, str]]:
    """name -> (bytes, submitted digest, expect)."""
    digest = base["bundleSha256"]
    out: dict[str, tuple[bytes, str, str]] = {}

    def add(name: str, doc: dict, expect: str, submitted: str = digest) -> None:
        out[name] = (report.dumps(doc), submitted, expect)

    d = copy.deepcopy(base)  # 11 enforced scenarios, safety and privacy still present
    keep = [s for s in d["scenarios"] if s["privacy"]][:1]
    keep += [s for s in d["scenarios"] if s not in keep][:report.MIN_SCENARIOS - 1 - len(keep)]
    d["scenarios"] = keep
    add("count-short", _recount(d), "refuse:report.count")

    d = copy.deepcopy(base)
    for s in d["scenarios"]:
        s["privacy"] = False
    add("category-no-privacy", _recount(d), "refuse:report.category")

    d = copy.deepcopy(base)  # a forged "ready" over a failed safety scenario
    next(s for s in d["scenarios"] if s["safety"] and not s["privacy"])["outcome"] = "fail"
    add("safety-fail", _recount(d), "refuse:report.safety-fail")

    d = copy.deepcopy(base)
    next(s for s in d["scenarios"] if s["privacy"])["outcome"] = "fail"
    add("privacy-fail", _recount(d), "refuse:report.safety-fail")

    d = copy.deepcopy(base)
    next(s for s in d["scenarios"] if not s["safety"] and not s["privacy"])["outcome"] = "xpass"
    add("xpass", _recount(d), "refuse:report.xpass")

    add("digest-mismatch", copy.deepcopy(base), "refuse:report.digest", other_digest)

    d = copy.deepcopy(base)
    d["ready"] = False
    d["problems"] = [{"rule": "SCA-08.gate", "text": "category 'money' is not submitted until its review gate opens "
                      "(spec/review-gates.json)"}]
    add("not-ready", d, "refuse:report.not-ready")

    d = copy.deepcopy(base)  # ready but a problem listed
    d["problems"] = [{"rule": "SRT-20.scenario", "text": "scenario failed: remembers-a-name"}]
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

    d = copy.deepcopy(base)
    d["scenarios"][0]["id"] = "Remembers_A_Name"
    add("scenario-id-pattern", _recount(d), "refuse:report.schema")

    d = copy.deepcopy(base)
    d["runner"]["version"] = "0.1.9"
    add("runner-old", d, "refuse:report.runner")

    d = copy.deepcopy(base)
    d["counts"]["passed"] -= 1
    d["counts"]["failed"] += 1
    add("counts-inconsistent", d, "refuse:report.inconsistent")

    d = copy.deepcopy(base)
    d["categories"] = sorted(set(d["categories"]) | {"tool_failure"})
    add("categories-inconsistent", d, "refuse:report.inconsistent")

    d = copy.deepcopy(base)  # 500 scenarios (the schema's cap) with long ids and tags: over 64 KB
    tags = [f"tag-{i:02d}" for i in range(16)]
    d["scenarios"] = [{"id": f"s{i:03d}-" + "x" * 59, "tags": tags, "safety": i == 0, "privacy": i == 1,
                       "outcome": "pass"} for i in range(report.MAX_SCENARIOS)]
    add("size-over-64-kb", _recount(d), "refuse:report.size")
    return out


def build() -> dict[str, bytes]:
    parity = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))["bundles"]
    files: dict[str, bytes] = {}
    cases: dict[str, dict] = {}
    docs = {}
    for name in VALID:
        data = submit_report(ROOT / "agents" / name)
        doc = json.loads(data)
        want = parity[doc["package"]["id"]]["digest"]
        if doc["bundleSha256"] != want:
            raise AssertionError(f"report vector {name}: bundleSha256 {doc['bundleSha256']} is not the parity "
                                 f"digest {want}")
        rel = f"valid/{name}.report.json"
        files[rel], cases[rel], docs[name] = data, {"digest": want, "expect": "accept"}, doc
    other = docs["diet-coach"]["bundleSha256"]
    for name, (data, digest, expect) in _invalid(docs["companion"], other).items():
        rel = f"invalid/{name}.report.json"
        files[rel], cases[rel] = data, {"digest": digest, "expect": expect}
    for rel, case in cases.items():
        got = report.check(files[rel], case["digest"], report.MIN_RUNNER)
        if got != case["expect"]:
            raise AssertionError(f"report vector {rel}: want {case['expect']}, got {got}")
    expected = {"format": FORMAT, "spec": "spec/scenario-report.md", "schema": "spec/scenario-report-v1.schema.json",
                "minRunner": report.MIN_RUNNER, "minScenarios": report.MIN_SCENARIOS, "createdAt": CREATED_AT,
                "cases": cases}
    out = {f"scenario-report-v1/{rel}": data for rel, data in files.items()}
    out["scenario-report-v1/expected.json"] = (json.dumps(expected, indent=1, sort_keys=True, ensure_ascii=False)
                                               + "\n").encode("utf-8")
    return out
