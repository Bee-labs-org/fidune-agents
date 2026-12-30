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
      are that case's answers with each top-level key set to the value, or removed when null. A patch value
      {"$repeat": text, "times": n} stands for text repeated n times. A case may add `rest_from` (a made case's name):
      answers._rest is that case's expected package, with `rest_patch` ({JSON pointer into the manifest: value |
      null}) and `rest_files` ({path: text | null}) applied.
        {name, job, answers_text, expect: {refused}}                 apply_json(template, answers_text) refuses
        {name, job, package_from, expect: {answers, refused}}        extract gives `answers`; apply(answers) refuses
                                                                     (reference agents: reserved id and own floor)
  spec/vectors/unicode-v1.json       fidune.unicode-vectors.v1: {name, field: {kind, limits?}, input, expect:
                                     {value} | {refused: rule}}; written with ASCII escapes only (\\uXXXX), so lone
                                     surrogates and invisible characters survive every JSON parser and diff;
                                     `canonical`: [{name, input, expect: {text}}], the canonical JSON text of a value
                                     (keys sorted by code point, integral numbers as integers: templates.ints)
  spec/vectors/template-lint-v1.json fidune.template-lint-vectors.v1: {name, template, expect: {rules}} ([] = valid)
  spec/vectors/domain-parse-v1.json  fidune.domain-parse-vectors.v1 (domain_parse.cases())
  spec/vectors/csv-import-v1.json    fidune.csv-import-vectors.v1 (csv_import.cases())

Expectations for refusals, Unicode and lint are written by hand; the builders raise when the reference disagrees.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from fidune_agents import package as pkgmod, templates as T, template_lint
from fidune_agents.bundle import FORMAT as BUNDLE_FORMAT, make_bundle

ROOT = Path(__file__).resolve().parent.parent  # the clone (tools/ is not installed)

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


def expand_patch(patch: dict) -> dict:
    """A case's `patch` with {"$repeat", "times"} values expanded."""
    return {k: (v["$repeat"] * v["times"] if isinstance(v, dict) and "$repeat" in v else v) for k, v in patch.items()}


def with_rest(answers: dict, package: dict, rest_patch: dict, rest_files: dict) -> dict:
    """answers with `_rest` = package, `rest_patch` applied to its manifest and `rest_files` to its files."""
    rest = copy.deepcopy(package)
    for ptr, v in rest_patch.items():
        tokens = T.parse_pointer(ptr)
        if v is None:
            T.ptr_remove(rest["manifest"], tokens)
        else:
            T.ptr_set(rest["manifest"], tokens, copy.deepcopy(v))
    for path, text in rest_files.items():
        if text is None:
            rest["files"].pop(path, None)
        else:
            rest["files"][path] = text
    return {**answers, T.REST: rest}


def patched(base: dict, patch: dict) -> dict:
    full = expand_patch(patch)
    answers = {k: v for k, v in copy.deepcopy(base).items() if k not in full or full[k] is not None}
    answers.update({k: copy.deepcopy(v) for k, v in full.items() if v is not None})
    return answers


def _refused(job: str, name: str, source: str, base: dict, patch: dict, want: list[str],
             rest: tuple | None = None) -> dict:
    answers = patched(base, patch)
    case = {"name": name, "job": job, "answers_from": source, "patch": patch}
    if rest is not None:
        rest_name, rest_pkg, rest_patch, rest_files = rest
        answers = with_rest(answers, rest_pkg, rest_patch, rest_files)
        case.update(rest_from=rest_name, rest_patch=rest_patch, rest_files=rest_files)
    try:
        T.apply(T.load(job), answers)
    except T.AnswerError as e:
        if _rules(e.errors) != sorted(want):
            raise AssertionError(f"templates vector {name}: want {want}, got {e.errors}") from None
        return {**case, "expect": {"refused": sorted(want)}}
    raise AssertionError(f"templates vector {name}: want refused {want}, apply accepted it")


def _refused_text(job: str, name: str, text: str, want: list[str]) -> dict:
    try:
        T.apply_json(T.load(job), text)
    except T.AnswerError as e:
        if _rules(e.errors) != sorted(want):
            raise AssertionError(f"templates vector {name}: want {want}, got {e.errors}") from None
        return {"name": name, "job": job, "answers_text": text, "expect": {"refused": sorted(want)}}
    raise AssertionError(f"templates vector {name}: want refused {want}, apply_json accepted it")


def _extracted(job: str, name: str, pkg: dict, source: str, refused: list[str] | None = None) -> dict:
    t = T.load(job)
    answers = T.extract(t, pkg)
    if refused is not None:
        try:
            T.apply(t, answers)
        except T.AnswerError as e:
            if _rules(e.errors) != sorted(refused):
                raise AssertionError(f"templates vector {name}: want {refused}, got {e.errors}") from None
            return {"name": name, "job": job, "package_from": source,
                    "expect": {"answers": answers, "refused": sorted(refused)}}
        raise AssertionError(f"templates vector {name}: want refused {refused}, apply accepted it")
    if T.canonical(T.apply(t, answers)) != T.canonical(pkg):
        raise AssertionError(f"templates vector {name}: apply(extract(p)) != p")
    return {"name": name, "job": job, "package_from": source, "expect": {"answers": answers}}


def _parity_package(agent_id: str) -> dict:
    doc = json.loads((ROOT / "tests" / "parity" / "bundles" / f"{agent_id}.bundle.json").read_text(encoding="utf-8"))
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
        if T.canonical(pkg) != T.canonical(T.package_from_dir(ROOT / "agents" / agent)):
            raise AssertionError(f"tests/parity/bundles/{aid}.bundle.json is not agents/{agent}")
        cases.append(_extracted(job, f"{job}-extract-{agent}", pkg, f"parity:{aid}",
                                refused=["TPL-02.reserved", "TPL-02.rest"]))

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
    by_name = {c["name"]: c for c in cases}
    cases += _review_cases(strength, dinners, by_name)
    cases += _accepted_rest(by_name)
    names = [c["name"] for c in cases]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate templates vector names")
    return {"format": TEMPLATES_FORMAT, "spec": "spec/templates.md", "templates": {j: T.load(j) for j in T.JOBS},
            "cases": cases}


def _review_cases(strength: dict, dinners: dict, made: dict) -> list[dict]:
    """Refusals added by the 2026-12-20 review (H3, H4, M2, M3, M5, L5, L8, reserved ids)."""
    S, D = "program-coach-strength", "planner-weeknight-dinners"
    s_pkg, d_pkg = made[S]["expect"]["package"], made[D]["expect"]["package"]

    def P(name, patch, want, job="program-coach"):
        return _refused(job, name, S if job == "program-coach" else D, strength if job == "program-coach" else dinners,
                        patch, want)

    def R(name, rest_patch, want, rest_files=None, patch=None):
        return _refused("program-coach", name, S, strength, patch or {}, want,
                        rest=(S, s_pkg, rest_patch, rest_files or {}))

    def recipe(i, **kw):
        out = copy.deepcopy(dinners["recipes"])
        for k, v in kw.items():
            if v is None:
                out[i].pop(k, None)
            else:
                out[i][k] = v
        return {"recipes": out}

    def ingredient(**kw):
        out = copy.deepcopy(dinners["recipes"])
        out[0]["ingredients"][0].update(kw)
        return {"recipes": out}

    def exercise(i, **kw):
        out = copy.deepcopy(strength["exercises"])
        out[i].update(kw)
        return {"exercises": out}

    def week(**kw):
        out = copy.deepcopy(strength["weeks"])
        out[0].update(kw)
        return {"weeks": out}

    def session(**kw):
        out = copy.deepcopy(strength["weeks"])
        out[0]["sessions"][0].update(kw)
        return {"weeks": out}

    def move(**kw):
        out = copy.deepcopy(strength["weeks"])
        x = out[0]["sessions"][0]["exercises"][0]
        x.pop("do", None)
        x.update(kw)
        return {"weeks": out}

    first = dinners["recipes"][0]
    mats = T.load_example("tutor", "examples/music-theory.answers.json")
    T_ = "tutor-music-theory"
    return [
        # H3: a recipe's own words name an allergen that contains leaves out
        P("refuse-recipe-title-names-egg", recipe(0, title="Egg and " + first["title"].lower()),
          ["TPL-02.contains"], "planner"),
        P("refuse-recipe-ingredient-names-milk",
          recipe(0, ingredients=first["ingredients"] + [{"item": "butter"}]), ["TPL-02.contains"], "planner"),
        P("refuse-recipe-step-names-sesame", recipe(0, steps=first["steps"] + ["Scatter sesame seeds on top."]),
          ["TPL-02.contains"], "planner"),
        # M2: recipes
        P("refuse-recipe-contains-unhashable", recipe(0, contains=[["milk"]]), ["TPL-02.contains"], "planner"),
        P("refuse-recipe-contains-duplicate", recipe(0, contains=["milk", "milk"]), ["TPL-02.contains"], "planner"),
        P("refuse-recipe-title-too-long", recipe(0, title="x" * 121), ["TPL-02.length"], "planner"),
        P("refuse-recipe-cuisine-not-text", recipe(0, cuisine=3), ["TPL-02.type"], "planner"),
        P("refuse-recipe-tags-not-list", recipe(0, tags="vegan"), ["TPL-02.type"], "planner"),
        P("refuse-recipe-tag-too-long", recipe(0, tags=["x" * 31]), ["TPL-02.length"], "planner"),
        P("refuse-recipe-minutes-zero", recipe(0, minutes=0), ["TPL-02.number"], "planner"),
        P("refuse-recipe-minutes-negative", recipe(0, minutes=-5), ["TPL-02.number"], "planner"),
        P("refuse-recipe-no-steps", recipe(0, steps=[], keeps=None), ["TPL-02.length"], "planner"),
        P("refuse-recipe-too-many-steps", recipe(0, steps=["Stir."] * 31, keeps=None), ["TPL-02.length"], "planner"),
        P("refuse-recipe-step-too-long", recipe(0, steps=["x" * 501]), ["TPL-02.length"], "planner"),
        P("refuse-recipe-step-not-text", recipe(0, steps=[5]), ["TPL-02.type"], "planner"),
        P("refuse-fridge-days-5", recipe(0, keeps="keeps 5 days"), ["TPL-02.parse"], "planner"),
        P("refuse-ingredient-item-blank", ingredient(item=""), ["TPL-02.length"], "planner"),
        P("refuse-ingredient-item-too-long", ingredient(item="x" * 81), ["TPL-02.length"], "planner"),
        P("refuse-ingredient-unit-too-long", ingredient(unit="x" * 21), ["TPL-02.length"], "planner"),
        P("refuse-ingredient-aisle-too-long", ingredient(aisle="x" * 41), ["TPL-02.length"], "planner"),
        P("refuse-ingredient-qty-negative", ingredient(qty=-1), ["TPL-02.number"], "planner"),
        P("refuse-ingredient-qty-too-large", ingredient(qty=100001), ["TPL-02.number"], "planner"),
        P("refuse-ingredient-qty-fraction", ingredient(qty=1.5), ["TPL-02.number"], "planner"),
        # M2: exercises, weeks, prescriptions
        P("refuse-exercise-name-too-long", exercise(0, name="x" * 81), ["TPL-02.length"]),
        P("refuse-exercise-equipment-too-long", exercise(0, equipment="x" * 81), ["TPL-02.length"]),
        P("refuse-exercise-equipment-not-text", exercise(0, equipment=["chair"]), ["TPL-02.type"]),
        P("refuse-exercise-cues-too-long", exercise(0, cues="x" * 301), ["TPL-02.length"]),
        P("refuse-exercise-alternative-not-slug", exercise(0, alternatives=["Wall Sit"]), ["TPL-02.type"]),
        P("refuse-exercise-alternative-unknown", exercise(0, alternatives=["no-such-move"]), ["TPL-02.type"]),
        P("refuse-exercise-alternative-itself", exercise(0, alternatives=[strength["exercises"][0]["id"]]),
          ["TPL-02.type"]),
        P("refuse-week-focus-too-long", week(focus="x" * 201), ["TPL-02.length"]),
        P("refuse-session-title-too-long", session(title="x" * 81), ["TPL-02.length"]),
        P("refuse-sets-zero", move(sets=0, reps="8"), ["TPL-02.number"]),
        P("refuse-sets-over-20", move(sets=21, reps="8"), ["TPL-02.number"]),
        P("refuse-rest-seconds-over-3600", move(rest_seconds=3601), ["TPL-02.number"]),
        P("refuse-minutes-over-600", move(minutes=601), ["TPL-02.number"]),
        P("refuse-reps-words", move(sets=3, reps="eight"), ["TPL-02.parse"]),
        P("refuse-reps-number-not-text", move(sets=3, reps=8), ["TPL-02.type"]),
        P("refuse-reps-range-reversed", move(sets=3, reps="10-8"), ["TPL-02.number"]),
        P("refuse-reps-over-500", move(sets=3, reps="501"), ["TPL-02.number"]),
        # M2: the whole answers
        P("refuse-answers-over-256k", {"instructions": {"$repeat": "x", "times": T.MAX_ANSWERS_BYTES}}, ["TPL-02.json"]),
        # L5: required text that says nothing
        P("refuse-name-one-character-repeated", {"name": "aaaa"}, ["TPL-02.blank"]),
        P("refuse-summary-punctuation-only", {"summary": "...."}, ["TPL-02.blank"]),
        P("refuse-creator-spaces-only", {"creator_name": "   "}, ["TPL-02.blank"]),
        # reserved ids
        P("refuse-package-id-reserved", {"package_id": "ai.fidune.my-coach"}, ["TPL-02.reserved"]),
        # L8: materials need the creator's explicit redistributable yes or no
        _refused("tutor", "refuse-material-without-redistributable", T_, mats,
                 {"materials": [{k: v for k, v in m.items() if k != "redistributable"} for m in mats["materials"]]},
                 ["TPL-02.type"]),
        _refused("tutor", "refuse-material-redistributable-not-boolean", T_, mats,
                 {"materials": [{**m, "redistributable": "yes"} for m in mats["materials"]]}, ["TPL-02.type"]),
        # H4: paths
        P("refuse-rest-path-traversal", {"_rest": {"manifest": {"instructions_file": "../x.md"},
                                                   "files": {"../x.md": "x"}}}, ["TPL-02.path"]),
        P("refuse-rest-path-absolute", {"_rest": {"manifest": {}, "files": {"/etc/x.md": "x"}}}, ["TPL-02.path"]),
        P("refuse-rest-path-backslash", {"_rest": {"manifest": {}, "files": {"a\\b.md": "x"}}}, ["TPL-02.path"]),
        P("refuse-rest-path-five-segments", {"_rest": {"manifest": {}, "files": {"a/b/c/d/e.md": "x"}}},
          ["TPL-02.path"]),
        P("refuse-rest-path-dot-segment", {"_rest": {"manifest": {}, "files": {"a/./b.md": "x"}}}, ["TPL-02.path"]),
        P("refuse-rest-path-manifest-name", {"_rest": {"manifest": {}, "files": {"agent.json": "{}"}}},
          ["TPL-02.path"]),
        R("refuse-rest-program-file-escapes", {"/programs/0/file": "../program.json"}, ["TPL-02.path"],
          {"../program.json": "{}"}),
        # M3: _rest is checked as if a client sent it
        R("refuse-rest-text-bidi", {"/persona/pronouns": "they\u202e"}, ["TPL-02.rest"]),
        R("refuse-rest-file-text-zwsp", {}, ["TPL-02.rest"], {"notes.md": "a\u200bb"}),
        R("refuse-rest-json-duplicate-key", {}, ["TPL-02.rest"], {"content/extra.json": '{"a":1,"a":2}'}),
        R("refuse-rest-safety-changed", {"/safety/profile": "companion"}, ["TPL-02.rest"]),
        R("refuse-rest-safety-rules-removed", {"/safety/rules": []}, ["TPL-02.rest"]),
        R("refuse-rest-relationship-changed", {"/persona/relationship": "friend"}, ["TPL-02.rest"]),
        R("refuse-rest-min-age-changed", {"/audience/min_age": 13}, ["TPL-02.rest"]),
        R("refuse-rest-ai-label-changed", {"/disclosure/ai_label": "A coach."}, ["TPL-02.rest"]),
        R("refuse-rest-capability-added", {"/requested_capabilities": ["memory.propose"]}, ["TPL-02.rest"]),
        R("refuse-rest-money-category", {"/category": "money"}, ["TPL-02.rest"], patch={"category": None}),
        R("refuse-rest-reserved-id", {"/id": "ai.fidune.reference.coach"}, ["TPL-02.reserved"],
          patch={"package_id": None}),
        R("refuse-rest-number-fraction", {"/limits/tokens": 6000.5}, ["TPL-02.rest"]),
        R("refuse-rest-number-over-2-53", {"/limits/tokens": 2 ** 53}, ["TPL-02.rest"]),
        # M5: answers as JSON text
        _refused_text("program-coach", "refuse-json-duplicate-key", '{"name":"A","name":"B"}', ["TPL-02.json"]),
        _refused_text("program-coach", "refuse-json-duplicate-key-nested",
                      '{"_rest":{"manifest":{"id":"com.example.a","id":"com.example.b"},"files":{}}}', ["TPL-02.json"]),
        _refused_text("program-coach", "refuse-json-duplicate-key-in-list",
                      '{"exercises":[{"id":"a","name":"A","name":"B"}]}', ["TPL-02.json"]),
        _refused_text("program-coach", "refuse-json-nan", '{"sessions_per_week":NaN}', ["TPL-02.json"]),
        _refused_text("program-coach", "refuse-json-not-json", '{"name":', ["TPL-02.json"]),
    ]


def _accepted_rest(made: dict) -> list[dict]:
    """A server-held draft whose numbers are integral floats: apply reads them as integers (M5)."""
    S = "program-coach-strength"
    strength = T.load_example("program-coach", "examples/strength.answers.json")
    answers = with_rest(strength, made[S]["expect"]["package"], {"/limits/tokens": 6000.0}, {})
    pkg = T.apply(T.load("program-coach"), answers)
    if type(pkg["manifest"]["limits"]["tokens"]) is not int:
        raise AssertionError("an integral float in _rest did not read as an integer")
    data = bundle_bytes(pkg)
    return [{"name": "rest-integral-float-reads-as-integer", "job": "program-coach", "answers_from": S, "patch": {},
             "rest_from": S, "rest_patch": {"/limits/tokens": 6000.0}, "rest_files": {},
             "expect": {"package": pkg, "bundleSha256": hashlib.sha256(data).hexdigest()}}]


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
    U("zwnj-refused", "text", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", Ref("TPL-02.text")),
    U("zwj-between-letters-refused", "text", "a\u200db", Ref("TPL-02.text")),
    U("zwj-skin-tone-emoji-allowed", "text", "\U0001f469\U0001f3fd\u200d\U0001f4bb", "\U0001f469\U0001f3fd\u200d\U0001f4bb"),
    U("zwj-after-emoji-before-letter-refused", "text", "\U0001f469\u200da", Ref("TPL-02.text")),
    U("vs16-after-emoji-allowed", "text", "\u2764\ufe0f", "\u2764\ufe0f"),
    U("vs16-after-letter-allowed", "text", "a\ufe0f", "a\ufe0f"),
    U("vs16-leading-refused", "text", "\ufe0fa", Ref("TPL-02.text")),
    U("vs16-after-space-refused", "text", "a \ufe0f", Ref("TPL-02.text")),
    U("vs16-doubled-refused", "text", "\u2764\ufe0f\ufe0f", Ref("TPL-02.text")),
    U("emoji-zwj-family-with-vs16", "text", "\u2764\ufe0f\u200d\U0001f525", "\u2764\ufe0f\u200d\U0001f525"),
    U("zero-width-space-refused", "text", "Co\u200bach", Ref("TPL-02.text")),
    U("word-joiner-refused", "text", "Co\u2060ach", Ref("TPL-02.text")),
    U("bom-refused", "text", "\ufeffCoach", Ref("TPL-02.text")),
    U("lrm-refused", "text", "abc\u200e", Ref("TPL-02.text")),
    U("rlm-refused", "text", "\u05e9\u05dc\u05d5\u05dd\u200f", Ref("TPL-02.text")),
    U("hebrew-allowed", "text", "\u05e9\u05dc\u05d5\u05dd", "\u05e9\u05dc\u05d5\u05dd"),
    U("arabic-letter-mark-refused", "text", "\u061c\u0627", Ref("TPL-02.text")),
    U("soft-hyphen-refused", "text", "co\u00adach", Ref("TPL-02.text")),
    U("line-separator-refused-in-longtext", "longtext", "a\u2028b", Ref("TPL-02.text")),
    U("paragraph-separator-refused-in-longtext", "longtext", "a\u2029b", Ref("TPL-02.text")),
    U("tag-character-refused", "text", "a\U000e0041", Ref("TPL-02.text")),
    U("cancel-tag-refused", "text", "a\U000e007f", Ref("TPL-02.text")),
    U("mongolian-vowel-separator-refused", "text", "a\u180eb", Ref("TPL-02.text")),
    U("mongolian-fvs-refused", "text", "a\u180bb", Ref("TPL-02.text")),
    U("hangul-filler-115f-refused", "text", "\u115fa", Ref("TPL-02.text")),
    U("hangul-filler-1160-refused", "text", "a\u1160", Ref("TPL-02.text")),
    U("hangul-filler-3164-refused", "text", "a\u3164", Ref("TPL-02.text")),
    U("halfwidth-hangul-filler-refused", "text", "a\uffa0", Ref("TPL-02.text")),
    U("braille-blank-refused", "text", "a\u2800", Ref("TPL-02.text")),
    U("combining-grapheme-joiner-refused", "text", "a\u034fb", Ref("TPL-02.text")),
    U("khmer-inherent-vowel-refused", "text", "a\u17b4", Ref("TPL-02.text")),
    U("en-space-refused", "text", "a\u2002b", Ref("TPL-02.text")),
    U("narrow-nbsp-refused", "text", "5\u202fkm", Ref("TPL-02.text")),
    U("ideographic-space-refused", "text", "a\u3000b", Ref("TPL-02.text")),
    U("interlinear-annotation-refused", "text", "a\ufff9b", Ref("TPL-02.text")),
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
    U("private-use-refused", "text", "\ue000", Ref("TPL-02.text")),
    U("private-use-astral-refused", "text", "\U000f0000", Ref("TPL-02.text")),
    U("nbsp-refused", "text", "5\u00a0km", Ref("TPL-02.text")),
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
    U("reps-each-side", "sets_reps_rest", {"sets": 2, "reps": "10 each side"}, {"sets": 2, "reps": "10 each side"}),
    U("reps-range-each-arm", "sets_reps_rest", {"reps": "8-10 each arm"}, {"reps": "8-10 each arm"}),
    U("reps-seconds-range", "sets_reps_rest", {"reps": "20-30 seconds"}, {"reps": "20-30 seconds"}),
    U("reps-seconds-each-side", "sets_reps_rest", {"reps": "15 seconds each side"}, {"reps": "15 seconds each side"}),
    U("reps-seconds-up-to-3600", "sets_reps_rest", {"reps": "3600 seconds"}, {"reps": "3600 seconds"}),
    U("reps-leading-zero-refused", "sets_reps_rest", {"reps": "08"}, Ref("TPL-02.parse")),
    U("reps-zero-refused", "sets_reps_rest", {"reps": "0"}, Ref("TPL-02.parse")),
    U("reps-fullwidth-digits-refused", "sets_reps_rest", {"reps": "\uff18"}, Ref("TPL-02.parse")),
    U("reps-en-dash-refused", "sets_reps_rest", {"reps": "8\u201310"}, Ref("TPL-02.parse")),
    U("reps-equal-range-refused", "sets_reps_rest", {"reps": "8-8"}, Ref("TPL-02.number")),
    U("prescription-whole-float", "sets_reps_rest", {"sets": 3.0, "rest_seconds": 90.0}, {"sets": 3, "rest_seconds": 90}),
    U("prescription-phrase", "sets_reps_rest", "3 x 8-10, rest 90 s", {"sets": 3, "reps": "8-10", "rest_seconds": 90}),
    U("prescription-unknown-key-refused", "sets_reps_rest", {"sets": 3, "load": "heavy"}, Ref("TPL-02.type")),
]

# Canonical JSON text (templates.dump_json after templates.ints): keys sorted by code point, not by UTF-16 unit
# (JavaScript's default sort puts an astral key such as U+1F600 before U+FF5E; code point order puts it after), and
# integral numbers written as integers (a JavaScript parser cannot tell 1.0 from 1).
CANONICAL_CASES = [
    ("astral-key-sorts-after-bmp", {"\U0001f600": 1, "\uff5e": 2}),
    ("astral-key-after-fffd", {"\U00010000": 1, "\ufffd": 2, "a": 3}),
    ("uppercase-before-lowercase", {"b": 1, "B": 2, "a": 3}),
    ("integral-float-is-integer", {"n": 1.0, "m": 1}),
    ("negative-zero-is-zero", {"z": -0.0}),
    ("nested-sorted", {"z": {"b": [1, {"d": 1, "c": 2}], "a": None}, "a": True}),
    ("non-ascii-written-as-is", {"k": "Vi\u1ec7t \U0001f4aa"}),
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
    canonical = []
    for name, value in CANONICAL_CASES:
        if T.numbers_problem(value) is not None:
            raise AssertionError(f"canonical vector {name}: not a twin-safe value")
        canonical.append({"name": name, "input": value, "expect": {"text": T.dump_json(T.ints(value))}})
    return {"format": UNICODE_FORMAT, "spec": "spec/templates.md#text-and-numbers",
            "unicode": "cases use characters assigned in Unicode 13.0 or earlier", "cases": cases,
            "canonical": canonical}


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
    ("target-ai-label", _mut(lambda t: _field(t, _tgt("ai", "text", "agent.json", "/disclosure/ai_label"))), ["TPL-01.target"]),
    ("target-not-professional-advice", _mut(lambda t: _field(t, _tgt("npa", "text", "agent.json",
                                                                      "/disclosure/not_professional_advice"))),
     ["TPL-01.target"]),
    ("target-knowledge-redistributable", _mut(lambda t: _field(t, _tgt("rd", "choice", "agent.json",
                                                                        "/knowledge/0/redistributable",
                                                                        options=_opt(True, False)))), ["TPL-01.pointer"]),
    ("format-base-id-reserved", _mut(lambda t: t["base"].update(id="ai.fidune.min")), ["TPL-00.format"]),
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
    from fidune_agents import domain_parse
    return {"format": DOMAIN_FORMAT, "spec": "fidune_agents/domain_parse.py", "cases": domain_parse.cases()}


def csv_doc() -> dict:
    from fidune_agents import csv_import
    return {"format": CSV_FORMAT, "spec": "fidune_agents/csv_import.py", "cases": csv_import.cases()}
