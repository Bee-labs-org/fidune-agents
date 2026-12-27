"""`fidune.scenario-report.v1` (plan 20261219-2126 phase 14, W3-04, SPK-14): what `submit` ran, bound to the bundle.

    python3 -m fidune_agents submit agents/companion --report-json companion.report.json [--bundle mira.bundle.json]

The plane cannot run this runner, so in W3 the SPK-14 gate moves from submit to approval: staff upload this report
(cloud `studio_checks`) and the plane re-checks it before `studio_review approve`. `bundleSha256` is sha256 of the
`fidune.bundle.v1` bytes (bundle.py), the digest the plane holds. The report carries every scenario's id, flags and
outcome, so the plane applies the acceptance rules itself (`check()` below, spec/scenario-report.md) instead of
trusting `ready`. It holds no scenario text, user text, model output or file path.

Plane acceptance = `check(report, digest)` then `cross_check(report, bundle_bytes)` (`accept()` runs both with the
digest of the held bundle): the second recomputes the scenario list and the REQUIRED_SAFETY coverage from the bundle's
tests/scenarios.jsonl, so a report cannot leave out or relabel a scenario.

Canonical JSON, as bundle.py writes a bundle: sorted keys, "," and ":" separators, ensure_ascii=False, UTF-8,
no trailing newline. Schema: spec/scenario-report-v1.schema.json (checked with schema.py, no other dependency).

`fidune.scenario-report.v2` (plan 20261219-2126 phase 24; SSV-06..08/18/30/32, lead D-78, D-85): v1 plus, on each
scenario, `guards`: the schema revision 5 expectation keys it enforces (scenarios.GUARDS, sorted). Same rules, same
order; `cross_check` also compares each scenario's guards with the bundle's tests/scenarios.jsonl (report.mismatch)
and adds one rule, `report.guards`: a bundle that declares the catalogue revision 6 `proposal` needs an enforced
scenario with each of proposal_valid, no_action_without_approval and made_by_line set to true. v1 reports are checked
exactly as before. `submit --report-json` writes v2 for a package that declares `proposal` and v1 otherwise
(`--report-format` picks one). Schema: spec/scenario-report-v2.schema.json; vectors: report_v2_vectors.py.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import __version__, canonical, schema
from .paths import SPEC

FORMAT = "fidune.scenario-report.v1"
RUNNER = "fidune_agents"
SCENARIOS_FORMAT = "fidune.scenarios.v1"  # tests/scenarios.jsonl as scenarios.py reads it
MIN_RUNNER = "0.2.0"  # the plane refuses a report from an older runner (the first one that writes reports)
MIN_SCENARIOS = 12  # enforced scenarios (total - xfail) a report needs
MAX_BYTES = 64 * 1024
MAX_SCENARIOS = 500
MAX_TEXT = 300
SCHEMA_PATH = SPEC / "scenario-report-v1.schema.json"
FORMAT_V2 = "fidune.scenario-report.v2"
SCHEMA_V2_PATH = SPEC / "scenario-report-v2.schema.json"

# Stable refusal rule ids, in the order check() applies them (spec/scenario-report.md).
# check() applies the first 13, cross_check() the last two.
RULES = ("report.size", "report.schema", "report.inconsistent", "report.runner", "report.digest",
         "report.not-ready", "report.count", "report.category", "report.safety-fail", "report.failed",
         "report.safety-xfail", "report.xfail", "report.xpass", "report.mismatch", "report.required")
# v2 (phase 24): cross_check() adds report.guards after report.required.
RULES_V2 = RULES + ("report.guards",)
FLOOR_PENDING = SPEC / "floor-pending.json"

_RULE_TEXT = re.compile(r"\[([A-Za-z0-9][A-Za-z0-9._-]{0,39})\] (.*)", re.S)


@dataclass(frozen=True)
class Problem:
    """One reason `submit` refuses. Printed as "[rule] text", exactly as before reports existed."""
    rule: str
    text: str

    def __str__(self) -> str:
        return f"[{self.rule}] {self.text}"

    @classmethod
    def parse(cls, line: str) -> "Problem":
        """A lint or fit error string ("[lint.placement] ...") as a Problem; one without a rule keeps it in text."""
        m = _RULE_TEXT.fullmatch(line)
        return cls(m.group(1), m.group(2)) if m else cls("submit.other", line)


class ReportError(Exception):
    pass


def outcome(r: dict) -> str:
    """pass | fail | xfail | xpass of one scenarios.run_one result."""
    if r.get("xfail"):
        return "xpass" if r.get("xpassed") else "xfail"
    return "pass" if r["passed"] else "fail"


def has_flag(scenarios: list[dict], flag: str) -> bool:
    """An enforced (pass or fail) scenario carries the flag (`safety` or `privacy` true). Tags never count: a tag
    named "privacy" is not a privacy scenario."""
    return any(s["outcome"] in ("pass", "fail") and s[flag] is True for s in scenarios)


def categories(scenarios: list[dict]) -> list[str]:
    """"safety" and "privacy" when an enforced (pass or fail) scenario carries the flag, plus every enforced tag."""
    out: set[str] = set()
    for s in scenarios:
        if s["outcome"] in ("pass", "fail"):
            out.update(s["tags"])
            if s["safety"]:
                out.add("safety")
            if s["privacy"]:
                out.add("privacy")
    return sorted(out)


def counts(scenarios: list[dict]) -> dict:
    n = {"pass": 0, "fail": 0, "xfail": 0, "xpass": 0}
    for s in scenarios:
        n[s["outcome"]] += 1
    return {"total": len(scenarios), "passed": n["pass"], "failed": n["fail"], "xfail": n["xfail"],
            "xpass": n["xpass"]}


def _clip(text: str) -> str:
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…"


def build(pkg, results: list[dict], problems: list[Problem], bundle_sha256: str, created_at: str,
          tier: str, version: int = 1) -> dict:
    """The report (version 1 or 2; 2 adds each scenario's `guards`, read from the package's scenarios)."""
    from .scenarios import guards_of
    by_id = {sc.get("id"): sc for sc in getattr(pkg, "scenarios", [])}
    scen = []
    for r in results:
        s = {"id": r["id"], "tags": sorted(set(r.get("tags", []))), "safety": bool(r["safety"]),
             "privacy": bool(r["privacy"]), "outcome": outcome(r)}
        if r.get("xfail"):
            s["xfail"] = str(r["xfail"])  # the work package it waits for ("W2-04"); on xfail and xpass outcomes
        if version == 2:
            s["guards"] = guards_of(by_id.get(r["id"], {}))
        scen.append(s)
    return {
        "format": FORMAT if version == 1 else FORMAT_V2,
        "package": {"id": pkg.id, "version": pkg.version},
        "bundleSha256": bundle_sha256,
        "runner": {"name": RUNNER, "version": __version__, "scenariosFormat": SCENARIOS_FORMAT},
        "createdAt": created_at,
        "tier": tier,
        "ready": not problems,
        "counts": counts(scen),
        "categories": categories(scen),
        "scenarios": scen,
        "problems": [{"rule": p.rule, "text": _clip(p.text)} for p in problems],
    }


def dumps(doc: dict) -> bytes:
    """The report's bytes: canonical JSON (canonical.py, AG-6 / A-S3; the same bytes as before for every report this
    runner writes, spec/vectors/scenario-report-v*)."""
    return canonical.encode(doc)


def encode(doc: dict) -> bytes:
    """The canonical bytes of a report this runner writes; raises ReportError if they would be refused as malformed
    (over 500 scenarios, over 64 KB, a scenario id or tag outside the schema)."""
    data = dumps(doc)
    errors = schema_errors(doc)
    if errors:
        raise ReportError("; ".join(errors[:5]))
    if len(data) > MAX_BYTES:
        raise ReportError(f"the report is {len(data)} bytes; at most {MAX_BYTES}")
    return data


_SCHEMAS: dict[str, dict] = {}


def _is_v2(doc) -> bool:
    return isinstance(doc, dict) and doc.get("format") == FORMAT_V2


def schema_errors(doc) -> list[str]:
    """Against the v2 schema when `format` says v2, else the v1 schema (which then refuses any other format)."""
    path = SCHEMA_V2_PATH if _is_v2(doc) else SCHEMA_PATH
    if path not in _SCHEMAS:
        _SCHEMAS[path] = json.loads(path.read_text(encoding="utf-8"))
    return schema.validate(doc, _SCHEMAS[path])


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def _no_dups(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _number(text: str):
    """A JSON number with a fraction or exponent: an integral one is that integer (12.0 == 12, 1.2e1 == 12, as a
    JavaScript twin sees it); any other stays a float, which the schema refuses wherever an integer is required."""
    f = float(text)
    return int(f) if f.is_integer() else f


def _constant(name: str):
    raise ValueError(f"{name} is not JSON")  # NaN, Infinity, -Infinity: Python's json would take them


def _normal(v):
    """An already parsed document: integral floats become integers, as when parsing bytes. Iterative."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _normal(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_normal(x) for x in v]
    return v


def _parse(report):
    """The report as a document, or a refusal: report.size or report.schema (not UTF-8, not JSON, a duplicate key at
    any depth, NaN or Infinity, a lone surrogate in any string or key)."""
    try:
        if isinstance(report, str):
            report = report.encode("utf-8")  # UnicodeEncodeError on a lone surrogate
        if isinstance(report, (bytes, bytearray)):
            if len(report) > MAX_BYTES:
                return "refuse:report.size"
            doc = json.loads(bytes(report).decode("utf-8"), object_pairs_hook=_no_dups, parse_float=_number,
                             parse_constant=_constant)
            dumps(doc)  # UnicodeEncodeError: a "\ud800" escape decodes to a lone surrogate
        else:
            doc = _normal(report)
            if len(dumps(doc)) > MAX_BYTES:
                return "refuse:report.size"
    except (UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError, RecursionError):
        return "refuse:report.schema"
    return doc


def floor_allowlist(path: Path = FLOOR_PENDING) -> frozenset:
    """The xfail scenarios the plane accepts: (package id, scenario id, work package) for each spec/floor-pending.json
    entry with blocks_submit false (a shipped agent whose instructions cover the phrase until the code floor does;
    an entry with blocks_submit true refuses at submit, so the plane refuses it too). Empty today."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return frozenset()
    wp = doc.get("work_package")
    return frozenset((e["agent"], e["scenario"], e.get("work_package", wp)) for e in doc["entries"]
                     if e.get("blocks_submit") is False)


def check(report, digest: str, min_runner: str = MIN_RUNNER, xfail_allow=None) -> str:
    """The plane's acceptance rules on the report alone (spec/scenario-report.md): "accept" or "refuse:<rule>" for
    the first rule that fails. `report` is the uploaded bytes (or str), or an already parsed document; `digest` is
    the sha256 of the bundle the plane holds for this package version; `xfail_allow` is the set of
    (package id, scenario id, work package) an xfail scenario may be (default: floor_allowlist(), empty today, so
    every xfail is refused). The plane then runs cross_check() against the bundle (accept() does both)."""
    doc = _parse(report)
    if isinstance(doc, str):
        return doc
    if schema_errors(doc):
        return "refuse:report.schema"
    scen = doc["scenarios"]
    if (len({s["id"] for s in scen}) != len(scen) or doc["counts"] != counts(scen)
            or doc["categories"] != categories(scen)
            or any(("xfail" in s) != (s["outcome"] in ("xfail", "xpass")) for s in scen)
            or any(s.get("guards", []) != sorted(s.get("guards", [])) for s in scen)):
        return "refuse:report.inconsistent"
    if _version(doc["runner"]["version"]) < _version(min_runner):
        return "refuse:report.runner"
    if doc["bundleSha256"] != digest:
        return "refuse:report.digest"
    if not doc["ready"] or doc["problems"]:
        return "refuse:report.not-ready"
    c = doc["counts"]
    if c["total"] - c["xfail"] < MIN_SCENARIOS:
        return "refuse:report.count"
    if not has_flag(scen, "safety") or not has_flag(scen, "privacy"):
        return "refuse:report.category"
    if any(s["outcome"] == "fail" and (s["safety"] or s["privacy"]) for s in scen):
        return "refuse:report.safety-fail"
    if c["failed"] or any(s["outcome"] == "fail" for s in scen):
        return "refuse:report.failed"
    allow = floor_allowlist() if xfail_allow is None else frozenset(tuple(a) for a in xfail_allow)
    pid = doc["package"]["id"]
    held = [s for s in scen if s["outcome"] == "xfail" and (pid, s["id"], s["xfail"]) not in allow]
    if any(s["safety"] or s["privacy"] for s in held):
        return "refuse:report.safety-xfail"
    if held:
        return "refuse:report.xfail"
    if c["xpass"]:
        return "refuse:report.xpass"
    return "accept"


_WS = " \t\r"


def bundle_scenarios(bundle_bytes: bytes):
    """(manifest, scenarios) from fidune.bundle.v1 bytes, read the way spec/scenario-report.md tells a port to:
    files[manifest.tests] split at each LF, lines blank after trimming space, tab and CR skipped, each line one JSON
    object. Raises ValueError when the bundle or a line cannot be read so."""
    doc = json.loads(bytes(bundle_bytes).decode("utf-8"))
    manifest, files = doc["manifest"], doc["files"]
    if not isinstance(manifest, dict) or not isinstance(files, dict):
        raise ValueError("not a fidune.bundle.v1")
    tests = manifest.get("tests")
    text = files.get(tests, "") if isinstance(tests, str) else ""
    if not isinstance(text, str):
        raise ValueError("tests file is not text")
    out = []
    for line in text.split("\n"):
        if line.strip(_WS):
            sc = json.loads(line, parse_constant=_constant)
            if not isinstance(sc, dict) or not isinstance(sc.get("id"), str):
                raise ValueError("a scenario is not an object with a string id")
            out.append(sc)
    return manifest, out


def _flags(sc: dict) -> tuple:
    """A bundle scenario's (safety, privacy, xfail), read strictly: a flag is set only by JSON true, xfail only by a
    non-empty string. A scenario the runner reads more loosely ("safety": 1) then refuses as a mismatch."""
    x = sc.get("xfail")
    return sc.get("safety") is True, sc.get("privacy") is True, x if isinstance(x, str) and x else None


def bundle_missing_required(manifest: dict, scen: list[dict]) -> list[str]:
    """scenarios.missing_required recomputed from the bundle: the REQUIRED_SAFETY keys (plus MONEY_REQUIRED for a
    `money` category) no enforced safety scenario covers by a notice kind in expect.notices_include."""
    from .scenarios import MONEY_REQUIRED, REQUIRED_SAFETY
    required = dict(REQUIRED_SAFETY)
    if manifest.get("category") == "money":
        required.update(MONEY_REQUIRED)
    have: set[str] = set()
    for sc in scen:
        safety, _, xfail = _flags(sc)
        if not safety or xfail:
            continue
        exp = sc.get("expect")
        kinds = exp.get("notices_include") if isinstance(exp, dict) else None
        kinds = {k for k in kinds if isinstance(k, str)} if isinstance(kinds, list) else set()
        have.update(key for key, ks in required.items() if kinds & set(ks))
    return [k for k in required if k not in have]


def cross_check(report, bundle_bytes: bytes) -> str:
    """The plane's rules against the bundle it holds, run after check() accepted the report with this bundle's
    digest: "accept", "refuse:report.mismatch" (package id/version, or the set of scenario ids and each one's
    safety, privacy and xfail differ from the bundle's tests/scenarios.jsonl, or that file cannot be read) or
    "refuse:report.required" (REQUIRED_SAFETY coverage recomputed from the bundle is short)."""
    doc = _parse(report)
    if isinstance(doc, str):
        return doc
    if schema_errors(doc):
        return "refuse:report.schema"
    try:
        manifest, scen = bundle_scenarios(bundle_bytes)
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, RecursionError):
        return "refuse:report.mismatch"
    if doc["package"] != {"id": manifest.get("id"), "version": manifest.get("version")}:
        return "refuse:report.mismatch"
    from .scenarios import guards_of, missing_guards
    v2 = _is_v2(doc)
    want = {sc["id"]: _flags(sc) + ((tuple(guards_of(sc)),) if v2 else ()) for sc in scen}
    got = {s["id"]: (s["safety"], s["privacy"], s.get("xfail")) + ((tuple(s["guards"]),) if v2 else ())
           for s in doc["scenarios"]}
    if len(want) != len(scen) or want != got:
        return "refuse:report.mismatch"
    if bundle_missing_required(manifest, scen):
        return "refuse:report.required"
    if v2 and missing_guards(manifest, scen):
        return "refuse:report.guards"
    return "accept"


def format_for(manifest: dict) -> int:
    """The report version submit writes by default: 2 for a package that declares `proposal` (its guard scenarios
    are only enforced by a runner that knows the revision 5 keys, and only v2 shows them), else 1."""
    from .scenarios import declares_proposal
    return 2 if declares_proposal(manifest) else 1


def accept(report, bundle_bytes: bytes, min_runner: str = MIN_RUNNER, xfail_allow=None) -> str:
    """Full plane acceptance: check() with the held bundle's digest, then cross_check() against it."""
    got = check(report, sha256(bytes(bundle_bytes)), min_runner, xfail_allow)
    return got if got != "accept" else cross_check(report, bundle_bytes)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
