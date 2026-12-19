"""Template vectors (plan 20261219-2126 phase 13): what the portal's TypeScript twin (cloud ph16) must reproduce.

  spec/vectors/templates-v1.json     fidune.templates-vectors.v1
      {templates: {job: template.json}, cases: [...]}; a case is one of
        {name, job, answers, expect: {package, bundleSha256}}        apply(template, answers) gives exactly `package`
                                                                     ({manifest, files}); its fidune.bundle.v1 bytes
                                                                     ({"files","format","manifest"}, canonical) hash
                                                                     to bundleSha256
        {name, job, answers, expect: {refused: [rule, ...]}}         apply refuses with exactly these rule IDs
        {name, job, package_from, expect: {answers}}                 extract(template, package) gives `answers`, and
                                                                     apply(answers) gives the package back (canonical);
                                                                     `package_from` is a case name (its expected
                                                                     package) or "parity:<agent id>" (the bundle in
                                                                     tests/parity/bundles/, its manifest and files)
      A case may give `answers_from` (a case name) and `patch` ({key: value | null}) instead of `answers`: the answers
      are that case's answers with each top-level key set to the value, or removed when null.
  spec/vectors/unicode-v1.json       fidune.unicode-vectors.v1: {name, field: {kind, limits?}, input, expect:
                                     {value} | {refused: rule}}; written with ASCII escapes only (\\uXXXX), so lone
                                     surrogates and invisible characters survive every JSON parser and diff
  spec/vectors/template-lint-v1.json fidune.template-lint-vectors.v1: {name, template, expect: {rules}} ([] = valid)
  spec/vectors/domain-parse-v1.json  fidune.domain-parse-vectors.v1 (domain_parse.cases())
  spec/vectors/csv-import-v1.json    fidune.csv-import-vectors.v1 (csv_import.cases())

Expectations for refusals, Unicode and lint are written by hand; the builders raise when the reference disagrees.
"""

from __future__ import annotations

import copy
import hashlib
import json

from . import package as pkgmod, templates as T, template_lint
from .bundle import FORMAT as BUNDLE_FORMAT, make_bundle

TEMPLATES_FORMAT = "fidune.templates-vectors.v1"
UNICODE_FORMAT = "fidune.unicode-vectors.v1"
LINT_FORMAT = "fidune.template-lint-vectors.v1"
DOMAIN_FORMAT = "fidune.domain-parse-vectors.v1"
CSV_FORMAT = "fidune.csv-import-vectors.v1"


def bundle_bytes(pkg: dict) -> bytes:
    """The fidune.bundle.v1 bytes of a template-made package (all its files are named by the manifest)."""
    return json.dumps({"files": pkg["files"], "format": BUNDLE_FORMAT, "manifest": pkg["manifest"]}, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _rules(errors: list[str]) -> list[str]:
    return sorted({e[1:e.index("]")] for e in errors})


def _made(job: str, name: str, answers: dict) -> dict:
    t = T.load(job)
    pkg = T.apply(t, answers)
    loaded = pkgmod.build(pkg["manifest"], pkgmod._bundle_reader(pkg["files"]), pii=True)
    data = bundle_bytes(pkg)
    if make_bundle(loaded) != data:
        raise AssertionError(f"templates vector {name}: the package's bundle bytes differ from bundle.py's")
    return {"name": name, "job": job, "answers": answers,
            "expect": {"package": pkg, "bundleSha256": hashlib.sha256(data).hexdigest()}}


def _refused(job: str, name: str, source: str, base: dict, patch: dict, want: list[str]) -> dict:
    answers = {k: v for k, v in copy.deepcopy(base).items() if k not in patch or patch[k] is not None}
    answers.update({k: v for k, v in patch.items() if v is not None})
    try:
        T.apply(T.load(job), answers)
    except T.AnswerError as e:
        if _rules(e.errors) != sorted(want):
            raise AssertionError(f"templates vector {name}: want {want}, got {e.errors}") from None
        return {"name": name, "job": job, "answers_from": source, "patch": patch, "expect": {"refused": sorted(want)}}
    raise AssertionError(f"templates vector {name}: want refused {want}, apply accepted it")


def _extracted(job: str, name: str, pkg: dict, source: str) -> dict:
    t = T.load(job)
    answers = T.extract(t, pkg)
    if T.canonical(T.apply(t, answers)) != T.canonical(pkg):
        raise AssertionError(f"templates vector {name}: apply(extract(p)) != p")
    return {"name": name, "job": job, "package_from": source, "expect": {"answers": answers}}


def _parity_package(agent_id: str) -> dict:
    doc = json.loads((T.ROOT / "tests" / "parity" / "bundles" / f"{agent_id}.bundle.json").read_text(encoding="utf-8"))
    return {"manifest": doc["manifest"], "files": doc["files"]}


def templates_doc() -> dict:
    cases = []
    for job in T.JOBS:
        t = T.load(job)
        for ex in t["examples"]:
            stem = ex.split("/")[-1].removesuffix(".answers.json")
            made = _made(job, f"{job}-{stem}", T.load_example(job, ex))
            cases.append(made)
            cases.append(_extracted(job, f"{job}-{stem}-extract", made["expect"]["package"], made["name"]))
    for job, agent in (("program-coach", "running-coach"), ("planner", "meal-prep-coach")):
        aid = f"ai.fidune.reference.{agent}"
        pkg = _parity_package(aid)
        if T.canonical(pkg) != T.canonical(T.package_from_dir(T.ROOT / "agents" / agent)):
            raise AssertionError(f"tests/parity/bundles/{aid}.bundle.json is not agents/{agent}")
        cases.append(_extracted(job, f"{job}-extract-{agent}", pkg, f"parity:{aid}"))

    strength = T.load_example("program-coach", "examples/strength.answers.json")
    dinners = T.load_example("planner", "examples/weeknight-dinners.answers.json")

    S, D = "program-coach-strength", "planner-weeknight-dinners"

    def P(name, patch, want, job="program-coach"):
        return _refused(job, name, S if job == "program-coach" else D, strength if job == "program-coach" else dinners,
                        patch, want)

    no_contains = copy.deepcopy(dinners["recipes"])
    del no_contains[1]["contains"]
    bad_do = copy.deepcopy(strength["weeks"])
    bad_do[0]["sessions"][0]["exercises"][0]["do"] = "three sets of eight"
    long_keeps = copy.deepcopy(dinners["recipes"])
    long_keeps[0]["keeps"] = "keeps 10 days"
    cases += [
        P("refuse-missing-required", {"name": None, "weeks": None}, ["TPL-02.required"]),
        P("refuse-unknown-field", {"safety_rules": ["none"]}, ["TPL-02.unknown"]),
        P("refuse-category-money", {"category": "money"}, ["TPL-02.choice"]),
        P("refuse-levels-pro-only", {"levels": ["pro"]}, ["TPL-02.choice"]),
        P("refuse-do-unparsed", {"weeks": bad_do}, ["TPL-02.parse"]),
        P("refuse-sessions-out-of-range", {"sessions_per_week": 8}, ["TPL-02.number"]),
        P("refuse-tools-unknown", {"tools": {"payments": {}}}, ["TPL-02.tools"]),
        P("refuse-tools-setting-range", {"tools": {"booking": {"slot_minutes": 5}}}, ["TPL-02.tools"]),
        P("refuse-name-bidi-override", {"name": "Coach \u202egnorts"}, ["TPL-02.text"]),
        P("refuse-name-too-long", {"name": "x" * 61}, ["TPL-02.length"]),
        P("refuse-id-pattern", {"package_id": "Com.Example"}, ["TPL-02.pattern"]),
        P("refuse-recipe-without-contains", {"recipes": no_contains}, ["TPL-02.contains"], "planner"),
        P("refuse-fridge-days-over-7", {"recipes": long_keeps}, ["TPL-02.parse"], "planner"),
        P("refuse-rest-malformed", {"_rest": {"manifest": {}}}, ["TPL-02.rest"], "planner"),
    ]
    names = [c["name"] for c in cases]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate templates vector names")
    return {"format": TEMPLATES_FORMAT, "spec": "spec/templates.md", "templates": {j: T.load(j) for j in T.JOBS},
            "cases": cases}


# ---------------------------------------------------------------- unicode-v1

def U(name: str, kind: str, value, expect, limits: dict | None = None) -> tuple:
    return (name, {"kind": kind, **({"limits": limits} if limits else {})}, value, expect)


class Ref:
    def __init__(self, rule: str):
        self.rule = rule


VIET_NFD = "Vie\u0323\u0302t"            # e + dot below + circumflex (decomposed, non-canonical order)
VIET_NFC = "Vi\u1ec7t"
UNICODE_CASES = [
    U("ascii", "text", "Coach", "Coach"),
    U("nfc-vietnamese-precomposed", "text", VIET_NFC, VIET_NFC),
    U("nfc-vietnamese-decomposed-composes", "text", VIET_NFD, VIET_NFC),
    U("nfc-length-after-compose", "text", VIET_NFD, VIET_NFC, {"max_length": 4}),
    U("nfc-length-precomposed-over", "text", VIET_NFC + "!", Ref("TPL-02.length"), {"max_length": 4}),
    U("combining-marks-stacked", "text", "a\u0302\u0301", "\u1ea5"),
    U("combining-marks-order-matters", "text", "a\u0301\u0302", "\u00e1\u0302"),
    U("combining-mark-alone-kept", "text", "\u0301x", "\u0301x"),
    U("hangul-jamo-composes", "text", "\u1100\u1161", "\uac00"),
    U("angstrom-sign-to-a-ring", "text", "\u212b", "\u00c5"),
    U("fullwidth-letters-kept-in-text", "text", "\uff26\uff49\uff44\uff55\uff4e\uff45", "\uff26\uff49\uff44\uff55\uff4e\uff45"),
    U("ligature-kept-in-text", "text", "\ufb01t", "\ufb01t"),
    U("emoji-astral-is-one-code-point", "text", "\U0001f4aa", "\U0001f4aa", {"max_length": 1}),
    U("emoji-two-astral-over-one", "text", "\U0001f4aa\U0001f4aa", Ref("TPL-02.length"), {"max_length": 1}),
    U("astral-in-json-is-one-code-point", "text", "\U0001f600", "\U0001f600", {"max_length": 1}),
    U("lone-high-surrogate", "text", "a\ud800b", Ref("TPL-02.text")),
    U("lone-low-surrogate", "text", "a\udc00", Ref("TPL-02.text")),
    U("reversed-surrogate-pair", "text", "\udc00\ud800", Ref("TPL-02.text")),
    U("zwj-emoji-sequence-allowed", "text", "\U0001f469\u200d\U0001f4bb", "\U0001f469\u200d\U0001f4bb", {"max_length": 3}),
    U("zwnj-allowed", "text", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645"),
    U("zero-width-space-refused", "text", "Co\u200bach", Ref("TPL-02.text")),
    U("word-joiner-refused", "text", "Co\u2060ach", Ref("TPL-02.text")),
    U("bom-refused", "text", "\ufeffCoach", Ref("TPL-02.text")),
    U("lrm-allowed", "text", "abc\u200e", "abc\u200e"),
    U("rlm-and-hebrew-allowed", "text", "\u05e9\u05dc\u05d5\u05dd\u200f", "\u05e9\u05dc\u05d5\u05dd\u200f"),
    U("arabic-letter-mark-allowed", "text", "\u061c\u0627", "\u061c\u0627"),
    U("bidi-override-rlo-refused", "text", "abc\u202edef", Ref("TPL-02.text")),
    U("bidi-embedding-lre-refused", "text", "\u202aabc", Ref("TPL-02.text")),
    U("bidi-pdf-refused", "text", "abc\u202c", Ref("TPL-02.text")),
    U("bidi-isolate-fsi-refused", "text", "\u2068abc\u2069", Ref("TPL-02.text")),
    U("nul-refused", "text", "a\u0000b", Ref("TPL-02.text")),
    U("newline-refused-in-text", "text", "a\nb", Ref("TPL-02.text")),
    U("tab-refused-in-text", "text", "a\tb", Ref("TPL-02.text")),
    U("newline-kept-in-longtext", "longtext", "a\nb", "a\nb"),
    U("crlf-to-lf-in-longtext", "longtext", "a\r\nb\rc", "a\nb\nc"),
    U("tab-kept-in-longtext", "longtext", "a\tb", "a\tb"),
    U("vertical-tab-refused-in-longtext", "longtext", "a\u000bb", Ref("TPL-02.text")),
    U("del-refused", "text", "a\u007f", Ref("TPL-02.text")),
    U("c1-nel-refused", "text", "a\u0085b", Ref("TPL-02.text")),
    U("noncharacter-fffe-refused", "text", "a\ufffe", Ref("TPL-02.text")),
    U("noncharacter-fdd0-refused", "text", "a\ufdd0", Ref("TPL-02.text")),
    U("noncharacter-astral-refused", "text", "a\U0001ffff", Ref("TPL-02.text")),
    U("private-use-allowed", "text", "\ue000", "\ue000"),
    U("nbsp-kept-in-text", "text", "5\u00a0km", "5\u00a0km"),
    U("empty-required-refused", "text", "", Ref("TPL-02.length"), {"min_length": 1}),
    U("not-a-string", "text", 5, Ref("TPL-02.type")),
    U("list-items-nfc", "list", [VIET_NFD, "ok"], [VIET_NFC, "ok"]),
    U("list-item-zwsp-refused", "list", ["ok", "o\u200bk"], Ref("TPL-02.text")),
    U("number-int", "number", 12, 12),
    U("number-whole-float", "number", 12.0, 12),
    U("number-fraction-refused", "number", 12.5, Ref("TPL-02.number")),
    U("number-bool-refused", "number", True, Ref("TPL-02.number")),
    U("number-digit-string", "number", "12", 12),
    U("number-fullwidth-digits", "number", "\uff11\uff12", 12),
    U("number-fullwidth-minus", "number", "\uff0d\uff15", -5, {"min": -10, "max": 10}),
    U("number-nbsp-trimmed", "number", "\u00a012\u202f", 12),
    U("number-ideographic-space-trimmed", "number", "\u300012", 12),
    U("number-arabic-indic-refused", "number", "\u0661\u0662", Ref("TPL-02.number")),
    U("number-devanagari-refused", "number", "\u0967\u0968", Ref("TPL-02.number")),
    U("number-superscript-refused", "number", "1\u00b2", Ref("TPL-02.number")),
    U("number-plus-refused", "number", "+12", Ref("TPL-02.number")),
    U("number-inner-space-refused", "number", "1 2", Ref("TPL-02.number")),
    U("number-exponent-string-refused", "number", "1e2", Ref("TPL-02.number")),
    U("number-above-2-53-refused", "number", 2 ** 53, Ref("TPL-02.number")),
    U("number-max-safe", "number", 2 ** 53 - 1, 2 ** 53 - 1),
]


def unicode_doc() -> dict:
    cases = []
    for name, field, value, want in UNICODE_CASES:
        f = {"id": "f", "label": "f", **field}
        try:
            got = T._encode(f, value)
        except T._Refuse as e:
            if not isinstance(want, Ref) or f"TPL-02.{e.code}" != want.rule:
                raise AssertionError(f"unicode vector {name}: want {getattr(want, 'rule', want)!r}, refused {e.code}")
            cases.append({"name": name, "field": field, "input": value, "expect": {"refused": want.rule}})
            continue
        if isinstance(want, Ref) or got != want or type(got) is not type(want):
            raise AssertionError(f"unicode vector {name}: want {getattr(want, 'rule', want)!r}, got {got!r}")
        cases.append({"name": name, "field": field, "input": value, "expect": {"value": got}})
    if len({c["name"] for c in cases}) != len(cases):
        raise AssertionError("duplicate unicode vector names")
    return {"format": UNICODE_FORMAT, "spec": "spec/templates.md#text-and-numbers",
            "unicode": "cases use characters assigned in Unicode 13.0 or earlier", "cases": cases}


# ---------------------------------------------------------------- template-lint-v1

MIN = {
    "format": "fidune.template.v1", "job": "habit-buddy", "title": "Minimal habit buddy", "summary": "The smallest valid template.",
    "starter": "lite",
    "base": {"format": "fidune.agent.v1", "id": "com.example.min", "version": "1.0.0", "name": "", "summary": "",
             "profile": "lite", "category": "wellbeing", "creator": {"name": ""}, "license": {"code": "Apache-2.0", "content": "CC-BY-4.0"},
             "audience": {"min_age": 18}, "disclosure": {"ai_label": "", "reminder_minutes": 180},
             "instructions_file": "instructions.md", "requested_capabilities": [], "safety": {"profile": "general"},
             "levels": ["basic"], "tests": "tests/scenarios.jsonl"},
    "files": {"instructions.md": "Be kind.\n", "tests/scenarios.jsonl": ""},
    "screens": [{"id": "basics", "title": "Basics", "fields": ["name", "category", "instructions"]}],
    "fields": [
        {"id": "name", "label": "Name", "kind": "text", "target": {"file": "agent.json", "pointer": "/name"}, "required": True},
        {"id": "category", "label": "Category", "kind": "choice", "target": {"file": "agent.json", "pointer": "/category"},
         "options": [{"value": "wellbeing", "label": "Wellbeing"}, {"value": "other", "label": "Other"}]},
        {"id": "instructions", "label": "Instructions", "kind": "longtext", "target": {"file": "/instructions_file", "pointer": ""}}],
    "examples": ["examples/min.answers.json"],
}


def _mut(fn) -> dict:
    t = copy.deepcopy(MIN)
    fn(t)
    return t


def _field(t: dict, f: dict, screen: str = "basics") -> None:
    t["fields"].append(f)
    next(s for s in t["screens"] if s["id"] == screen)["fields"].append(f["id"])


def _tgt(fid: str, kind: str, file: str, pointer: str, **kw) -> dict:
    return {"id": fid, "label": fid, "kind": kind, "target": {"file": file, "pointer": pointer}, **kw}


def _opt(*values) -> list:
    return [{"value": v, "label": str(v)} for v in values]


LINT_CASES = [
    ("valid-minimal", MIN, []),
    ("valid-levels-keeps-basic", _mut(lambda t: _field(t, _tgt("levels", "choice", "agent.json", "/levels",
                                                                 options=_opt(["basic"], ["basic", "pro"])))), []),
    ("valid-tools", _mut(lambda t: _field(t, _tgt("tools", "tools", "agent.json", "/tools", options_tools=["reminders"]))), []),
    ("format-wrong", _mut(lambda t: t.update(format="fidune.template.v2")), ["TPL-00.format"]),
    ("format-unknown-key", _mut(lambda t: t.update(extra=1)), ["TPL-00.format"]),
    ("format-community-host-reserved", _mut(lambda t: t.update(job="community-host")), ["TPL-00.format"]),
    ("format-kind-not-in-list", _mut(lambda t: t["fields"][0].update(kind="html")), ["TPL-00.format"]),
    ("format-json-file-as-text", _mut(lambda t: t["files"].update({"content/forms.json": "{}"})), ["TPL-00.format"]),
    ("format-path-escapes", _mut(lambda t: t["files"].update({"../x.md": "x"})), ["TPL-00.format"]),
    ("target-safety-rules", _mut(lambda t: _field(t, _tgt("rules", "list", "agent.json", "/safety/rules"))), ["TPL-01.target"]),
    ("target-safety-profile", _mut(lambda t: _field(t, _tgt("profile", "choice", "agent.json", "/safety/profile",
                                                             options=_opt("general")))), ["TPL-01.target"]),
    ("target-min-age", _mut(lambda t: _field(t, _tgt("age", "number", "agent.json", "/audience/min_age"))), ["TPL-01.target"]),
    ("target-license-code", _mut(lambda t: _field(t, _tgt("lic", "text", "agent.json", "/license/code"))), ["TPL-01.target"]),
    ("target-license-whole", _mut(lambda t: _field(t, _tgt("lic", "text", "agent.json", "/license"))), ["TPL-01.target"]),
    ("target-reminder-minutes", _mut(lambda t: _field(t, _tgt("rm", "number", "agent.json", "/disclosure/reminder_minutes"))), ["TPL-01.target"]),
    ("target-capabilities", _mut(lambda t: _field(t, _tgt("caps", "list", "agent.json", "/requested_capabilities"))), ["TPL-01.target"]),
    ("target-persona-relationship", _mut(lambda t: _field(t, _tgt("rel", "choice", "agent.json", "/persona/relationship",
                                                                   options=_opt("friend")))), ["TPL-01.target"]),
    ("target-memory", _mut(lambda t: _field(t, _tgt("mem", "text", "agent.json", "/memory/updates"))), ["TPL-01.target"]),
    ("target-profile", _mut(lambda t: _field(t, _tgt("prof", "choice", "agent.json", "/profile", options=_opt("core")))), ["TPL-01.target"]),
    ("target-levels-pro-only", _mut(lambda t: _field(t, _tgt("levels", "choice", "agent.json", "/levels",
                                                              options=_opt(["basic"], ["pro"])))), ["TPL-01.target"]),
    ("target-tools-as-text", _mut(lambda t: _field(t, _tgt("tools", "text", "agent.json", "/tools/booking"))), ["TPL-01.target"]),
    ("target-tests-file", _mut(lambda t: _field(t, _tgt("tests", "longtext", "tests/scenarios.jsonl", ""))), ["TPL-01.target"]),
    ("pointer-array-index", _mut(lambda t: _field(t, _tgt("first", "text", "agent.json", "/ui/starters/0"))), ["TPL-01.pointer"]),
    ("pointer-bad-escape", _mut(lambda t: _field(t, _tgt("esc", "text", "agent.json", "/a~2b"))), ["TPL-01.pointer"]),
    ("pointer-no-slash", _mut(lambda t: _field(t, _tgt("ns", "text", "agent.json", "name"))), ["TPL-01.pointer"]),
    ("pointer-file-unresolved", _mut(lambda t: _field(t, _tgt("recipes", "recipe", "/content/recipes", "/recipes"))), ["TPL-01.pointer"]),
    ("pointer-text-file-with-pointer", _mut(lambda t: _field(t, _tgt("part", "text", "instructions.md", "/x"))), ["TPL-01.pointer"]),
    ("pointer-kind-on-wrong-target", _mut(lambda t: _field(t, _tgt("kn", "markdown_file", "agent.json", "/notes"))), ["TPL-01.pointer"]),
    ("pointer-overlapping-fields", _mut(lambda t: _field(t, _tgt("name2", "text", "agent.json", "/name"))), ["TPL-01.pointer"]),
    ("pointer-choice-duplicate-options", _mut(lambda t: t["fields"][1].update(options=_opt("other", "other"))), ["TPL-01.pointer"]),
    ("text-bidi-in-label", _mut(lambda t: t["fields"][0].update(label="Na\u202eme")), ["TPL-02.text"]),
    ("text-zero-width-in-title", _mut(lambda t: t.update(title="Habit\u200bbuddy")), ["TPL-02.text"]),
    ("text-not-nfc-help", _mut(lambda t: t["fields"][0].update(help="Vie\u0323\u0302t")), ["TPL-02.text"]),
    ("text-blank-option-label", _mut(lambda t: t["fields"][1]["options"][0].update(label=" ")), ["TPL-02.text"]),
    ("money-category-option", _mut(lambda t: t["fields"][1]["options"].append({"value": "money", "label": "Money"})), ["TPL-03.money"]),
    ("money-base-category", _mut(lambda t: t["base"].update(category="money")), ["TPL-03.money"]),
    ("money-base-safety-profile", _mut(lambda t: t["base"]["safety"].update(profile="money")), ["TPL-03.money"]),
    ("money-category-free-text", _mut(lambda t: t["fields"].__setitem__(1, _tgt("category", "text", "agent.json", "/category"))),
     ["TPL-03.money"]),
    ("screens-unknown-field", _mut(lambda t: t["screens"][0]["fields"].append("ghost")), ["TPL-04.screens"]),
    ("screens-field-on-no-screen", _mut(lambda t: t["screens"][0]["fields"].remove("instructions")), ["TPL-04.screens"]),
    ("screens-field-twice", _mut(lambda t: t["screens"].append({"id": "more", "title": "More", "fields": ["name"]})), ["TPL-04.screens"]),
    ("screens-duplicate-field-ids", _mut(lambda t: t["fields"].append(copy.deepcopy(t["fields"][0]))), ["TPL-01.pointer", "TPL-04.screens"]),
]


def lint_doc() -> dict:
    cases = []
    for name, template, want in LINT_CASES:
        got = _rules(template_lint.lint(template))
        if got != sorted(want):
            raise AssertionError(f"template-lint vector {name}: want {want}, got {template_lint.lint(template)}")
        cases.append({"name": name, "template": template, "expect": {"rules": sorted(want)}})
    for job in T.JOBS:
        if template_lint.lint(T.load(job)):
            raise AssertionError(f"templates/{job}/template.json does not lint: {template_lint.lint(T.load(job))}")
    if len({c["name"] for c in cases}) != len(cases):
        raise AssertionError("duplicate template-lint vector names")
    return {"format": LINT_FORMAT, "spec": "spec/templates.md#lint-rules", "cases": cases}


def domain_doc() -> dict:
    from . import domain_parse
    return {"format": DOMAIN_FORMAT, "spec": "fidune_agents/domain_parse.py", "cases": domain_parse.cases()}


def csv_doc() -> dict:
    from . import csv_import
    return {"format": CSV_FORMAT, "spec": "fidune_agents/csv_import.py", "cases": csv_import.cases()}
