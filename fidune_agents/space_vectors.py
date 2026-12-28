"""Space package and play vectors (spec/vectors/experience-v1/, spec/vectors/play-v1.json), written by vectors.py.

experience-v1/valid/<name>.bundle.json     the examples/space packages as canonical bundles (the one copy app and
                                           cloud use as fixtures)
experience-v1/invalid/<name>.bundle.json   one broken manifest per rule ID (at least one bundle per rule)
experience-v1/expected.json                {"format", "today", "valid": {file: {id, version, kind, template,
                                           digest}}, "invalid": {file: [rule IDs, sorted]}}
play-v1.json                               {"format", "spec", "cases": [{name, package, env, moves, expect} |
                                           {name, package, env, moves, refused}]}; `expect` is the whole result;
                                           env {now, today, joined, shared, personal} and, when set, started
play-v1/<name>.bundle.json                 conformance-only packages some play cases use (budget, rule writes)
media-url-v1.json                          {"format", "spec", "cases": [{name, url, expect: {provider, kind, id} | null}]}:
                                           every accepted and refused form of media.parse (SPC-13 "paste a URL")

Invalid bundles are validated with the personal-data scan on (`validate --pii`), so SPK-06.pii has a vector too.
Every rule-ID list, play expectation and media-URL expectation below is written by hand; build() raises when the validator or
play() disagrees, so the files are never just this code's echo.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from . import media
from . import package as pkgmod
from .bundle import FORMAT as BUNDLE_FORMAT, load_bundle, make_bundle
from .play import PlayError, play

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples" / "space"
SOURCES = ["daily-challenge", "calculator", "quiz-ranked", "tracker", "research-chart", "beelabs-space",
           # W2-09 (SPC-06): the six templates after the first five
           "routine", "planner", "lesson", "poll", "media-collection", "workbook",
           # W4 (spec/hosted.md): a ranked browser game whose bundle is examples/hosted/reaction-game
           "reaction-game"]
TODAY = "2026-12-16"
NOW = "2026-12-16T09:30:00Z"
STARTED = "2026-12-16T09:25:00Z"  # a hosted ranked attempt's start, five minutes before NOW
PLAY_FORMAT = "fidune.play-vectors.v1"
EXPERIENCE_FORMAT = "fidune.experience-vectors.v1"


def _canonical(doc: dict) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _manifests() -> dict[str, dict]:
    out = {}
    for name in SOURCES:
        folder = EXAMPLES / name
        f = folder / ("space.json" if (folder / "space.json").is_file() else "experience.json")
        out[name] = json.loads(f.read_text(encoding="utf-8"))
    return out


def V(p: str, *default) -> dict:
    return {"var": [p, *default]}


# ---------------------------------------------------------------- invalid packages


def _set(path: list, value: Any):
    def change(m: dict) -> None:
        cur = m
        for k in path[:-1]:
            cur = cur[k]
        cur[path[-1]] = value
    return change


def _calc_formula(e: Any):
    def change(m: dict) -> None:
        m["formulas"][1]["expr"] = e
    return change


def _no_inputs(m: dict) -> None:
    for d in m["data"]:
        d.pop("input", None)


def _cycle(m: dict) -> None:
    m["formulas"][0]["expr"] = {"round": [V("/formulas/cost"), 2]}


def _quiz_services(m: dict) -> None:
    m["services"] = ["attempts", "share"]


def _two_verbs(m: dict) -> None:
    m["rules"][0]["do"] = [{"goto": "q2", "finish": True}]


def _link_pointer(m: dict) -> None:
    m["links"] = [{"title": "More", "url": "https://example.com/more"}]
    m["steps"][0]["show"][1]["bind"][0]["value"] = V("/links/0/url")


def _personal_input(m: dict) -> None:
    m["data"].append({"id": "note", "type": "string", "scope": "personal", "input": True, "label": "Note"})


def _personal_score(m: dict) -> None:
    m["data"][0]["scope"] = "personal"


def _lesson_one_content_step(m: dict) -> None:
    """The three pages ask with a form instead of a button: only the closing step is left without an input."""
    m["ui"]["components"]["form"] = {"version": 1}
    for i in (0, 1, 2):
        m["steps"][i]["show"][1] = {"c": "form", "fields": [f"/data/read{i + 1}"], "bind": []}


def _hosted(**h) -> Any:
    def change(m: dict) -> None:
        m["hosted"].update(h)
    return change


def _hosted_local_ranked(m: dict) -> None:
    m["hosted"]["profile"] = "local"


def _hosted_tool(m: dict) -> None:
    m["template"] = "browser_tool"


def _hosted_friend_unscored(m: dict) -> None:
    m["hosted"]["profile"] = "friend_challenge"
    del m["scoring"], m["ranked"]
    m["services"] = ["attempts", "share"]


def _hosted_with_steps(m: dict) -> None:
    m["steps"] = [{"id": "s", "show": [{"c": "button", "bind": []}]}]


def _hosted_bad_vote(m: dict) -> None:
    m["services"] = ["attempts", "rankings", "vote"]
    m["content"] = {"options": ["only one"]}


def _hosted_input_unbounded(m: dict) -> None:
    del m["data"][0]["min"]  # r1: a number input of a ranked game without a lower bound (review M7)


def _game_without_hosted(m: dict) -> None:
    del m["hosted"]


AI_DECL = {"classes": ["text.fast"], "payer": "creator"}


def _ai_service_only(m: dict) -> None:
    m["services"] = m["services"] + ["ai"]  # SPC-36: the service without its {classes, payer}


def _ai_decl_only(m: dict) -> None:
    m["ai"] = dict(AI_DECL)


def _ai_on_a_quiz(m: dict) -> None:
    m["services"], m["ai"] = m["services"] + ["ai"], dict(AI_DECL)


def _ai_named_model(m: dict) -> None:
    m["services"], m["ai"] = m["services"] + ["ai"], {"classes": ["gpt-x"], "payer": "creator"}


def _ai_no_payer(m: dict) -> None:
    m["services"], m["ai"] = m["services"] + ["ai"], {"classes": ["text.fast"]}


def _space_house(m: dict) -> None:
    m["house"] = "beelabs.reading-room"


def _seven_options(m: dict) -> None:
    m["content"]["options"] = [{"id": f"o{i}", "label": f"Option {i}"} for i in range(7)]


FIDUNE_HEX = "d3e29912395644ff5eacebdfd70a9b155dfafd81ac618d5466d92c6776a08c1b"


# (fixture name, source, change, rule IDs) - each change is applied to a copy of the source manifest.
INVALID: list[tuple[str, str, Any, list[str]]] = [
    ("spk-02-schema-prize-field", "calculator", _set(["prize"], "100 USD"), ["SPK-02.schema"]),
    ("spk-02-schema-two-verbs", "quiz-ranked", _two_verbs, ["SPK-02.schema"]),
    ("sag-04-min-age-16", "calculator", _set(["audience", "min_age"], 16), ["SAG-04.min_age"]),
    ("snx-01-catalog", "calculator", _set(["ui", "catalog"], "fidune.web.v1"), ["SNX-01.catalog"]),
    ("snx-04-fallback-cards", "calculator", _set(["ui", "fallback"], "cards"), ["SNX-04.fallback"]),
    ("spc-04-kind-calculator-without-input", "calculator", _no_inputs, ["SPC-04.kind"]),
    ("spc-04-kind-goto-unknown-step", "quiz-ranked", _set(["rules", 0, "do", 0, "goto"], "q9"), ["SPC-04.kind"]),
    ("spc-04-kind-space-with-template", "beelabs-space", _set(["template"], "quiz"), ["SPC-04.kind"]),
    ("spc-04-dataset-not-a-date", "research-chart", _set(["dataset", "as_of"], "2026-02-30"), ["SPC-04.dataset"]),
    ("spc-05-expr-unknown-op", "calculator", _calc_formula({"pow": [V("/formulas/litres"), 2]}), ["SPC-05.expr"]),
    ("spc-05-pointer-unbound", "calculator", _calc_formula({"*": [V("/data/weight"), 2]}), ["SPC-05.pointer"]),
    ("spc-05-cycle", "calculator", _cycle, ["SPC-05.cycle"]),
    ("spc-05-number-literal", "calculator", _calc_formula({"*": [V("/formulas/litres"), 1e16]}), ["SPC-05.number"]),
    ("spc-07-scope-write-shared", "quiz-ranked", _set(["rules", 0, "do", 0], {"set": "/shared/best", "value": 100}),
     ["SPC-07.scope"]),
    ("spc-10-services-ranked-without-rankings", "quiz-ranked", _quiz_services, ["SPC-10.services"]),
    ("spc-12-ranked-prize-text", "quiz-ranked", _set(["summary"], "Five questions. Top score wins a cash prize."),
     ["SPC-12.ranked"]),
    ("spc-12-ranked-score-reads-personal", "quiz-ranked", _personal_score, ["SPC-12.ranked"]),
    ("spc-12-ranked-personal-input", "quiz-ranked", _personal_input, ["SPC-12.ranked"]),
    ("spc-13-media-iframe", "beelabs-space",
     _set(["media", 0, "id"], '<iframe src="https://www.youtube.com/embed/aqz-KE-bpKQ"></iframe>'), ["SPC-13.media"]),
    ("spc-13-media-tiktok-id", "beelabs-space",
     _set(["media", 0], {"provider": "tiktok", "kind": "post", "id": "abcdefghij", "title": "A post"}), ["SPC-13.media"]),
    ("spc-14-links-http", "beelabs-space", _set(["links", 0, "url"], "http://fidune.ai"), ["SPC-14.links"]),
    ("spc-14-links-referenced", "calculator", _link_pointer, ["SPC-14.links"]),
    ("spc-14-links-backslash", "beelabs-space", _set(["links", 0, "url"], "https://fidune.ai\\@example.com/"),
     ["SPC-14.links"]),
    ("spc-14-links-bidi-override", "beelabs-space", _set(["links", 0, "url"], "https://fidune.ai/\u202egpj.exe"),
     ["SPC-14.links"]),
    ("spc-14-links-private-ip", "beelabs-space", _set(["links", 0, "url"], "https://192.168.1.10/admin"),
     ["SPC-14.links"]),
    ("spc-05-number-big-int", "calculator", _calc_formula({"*": [V("/formulas/litres"), 10**400]}), ["SPC-05.number"]),
    ("spc-04-kind-control-field-not-input", "daily-challenge", _set(["steps", 0, "show", 0, "field"], "/data/streak"),
     ["SPC-04.kind"]),
    ("spc-15-today-deadline-not-a-date", "daily-challenge", _set(["today", "deadline"], "tonight"), ["SPC-15.today"]),
    ("spc-01-space-pinned-not-indexed", "beelabs-space", _set(["pinned"], ["beelabs.elsewhere"]), ["SPC-01.space"]),
    ("spk-03-key-script", "calculator", _set(["content", "script"], "run()"), ["SPK-03.key"]),
    ("spk-03-url-in-content", "calculator", _set(["content", "note"], "Prices at www.example.com"), ["SPK-03.url"]),
    ("sag-06-pressure-missed-day", "daily-challenge",
     _set(["content", "done_line"], "You missed yesterday, so walk twice as far today."), ["SAG-06.pressure"]),
    # SAG-06 / STL-08 / SPC-12 "no guilt for a missed day" holds for every template and a Space (audit 2026-12-19).
    ("sag-06-pressure-ranked-quiz", "quiz-ranked",
     _set(["summary"], "You missed yesterday, don't lose your streak."), ["SAG-06.pressure"]),
    ("sag-06-pressure-calculator", "calculator", _set(["content", "note"], "No excuses: check your fuel cost every day."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-tracker", "tracker", _set(["summary"], "Log every night. Skip one and your streak is broken."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-chart", "research-chart", _set(["summary"], "You haven't looked at your minutes this week."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-space", "beelabs-space", _set(["summary"], "Don't let yourself down: open BeeLabs every day."),
     ["SAG-06.pressure"]),
    # W2-09 (SPC-06): the six later templates' needs, their services and Fidune media.
    ("spc-06-routine-no-personal-record", "routine", _set(["data", 3, "type"], "string"), ["SPC-06.routine"]),
    ("spc-06-routine-timer-on-calculator", "calculator", _set(["steps", 0, "timer"], 30), ["SPC-06.routine"]),
    ("spc-06-routine-not-scored", "routine", _set(["services"], ["attempts", "progress"]), ["SPC-06.routine"]),
    ("spc-06-planner-session-items", "planner", _set(["data", 0, "scope"], "session"),
     ["SPC-06.planner", "SPC-10.services"]),  # and `progress` has no personal field left to save
    ("spc-06-planner-item-shape", "planner", _set(["data", 0, "default"], [{"date": "2026-02-30", "text": "Swim"}]),
     ["SPC-06.planner"]),
    ("spc-06-planner-checkin", "planner", _set(["services"], ["checkin", "progress"]), ["SPC-06.planner"]),
    ("spc-06-lesson-one-content-step", "lesson", _lesson_one_content_step, ["SPC-06.lesson"]),
    ("spc-06-poll-seven-options", "poll", _seven_options, ["SPC-06.poll"]),
    ("spc-06-poll-personal-choice", "poll", _set(["data", 0, "scope"], "personal"), ["SPC-06.poll"]),
    ("spc-06-poll-duplicate-option-ids", "poll", _set(["content", "options", 3, "id"], "morning"), ["SPC-06.poll"]),
    ("spc-06-poll-label-over-80", "poll", _set(["content", "options", 3, "label"], "Whenever " * 10), ["SPC-06.poll"]),
    ("spc-06-poll-choice-default", "poll", _set(["data", 0, "default"], "morning"), ["SPC-06.poll"]),
    ("spc-06-routine-list-not-dates", "routine",
     lambda m: m["data"].append({"id": "log", "type": "list", "scope": "personal", "default": ["yesterday"]}),
     ["SPC-06.routine"]),
    ("spc-13-media-duplicate-id", "media-collection", lambda m: m["media"].append(dict(m["media"][0], title="Again")),
     ["SPC-13.media"]),
    ("snx-05-rights-blank-owner", "media-collection", _set(["media", 1, "rights", "owner"], " "), ["SNX-05.rights"]),
    ("snx-05-rights-control-in-release", "media-collection",
     _set(["media", 1, "rights", "release_ref"], "rel\u0007-1"), ["SNX-05.rights", "SPK-03.control"]),
    # EIF-B review 2026-12-20: SPK-03.control in every experience string and key
    ("spk-03-control-1f-in-name", "media-collection", _set(["name"], "Clips\u001f"), ["SPK-03.control"]),
    ("spk-03-control-c1-in-summary", "media-collection", _set(["summary"], "A\u0085B"), ["SPK-03.control"]),
    ("spc-06-poll-without-vote", "poll", _set(["services"], ["share"]), ["SPC-06.poll", "SPC-10.services"]),
    ("spc-06-media-collection-empty", "media-collection", _set(["media"], []), ["SPC-06.media_collection"]),
    ("spc-06-workbook-without-progress", "workbook", _set(["services"], ["share"]), ["SPC-06.workbook"]),
    ("spc-06-workbook-session-input", "workbook", _set(["data", 0, "scope"], "session"), ["SPC-06.workbook"]),
    ("spc-10-services-vote-outside-poll", "tracker", _set(["services"], ["vote"]), ["SPC-10.services"]),
    ("spc-10-services-progress-without-personal", "calculator", _set(["services"], ["progress"]),
     ["SPC-10.services"]),
    ("spc-13-media-fidune-upper-hex", "media-collection", _set(["media", 1, "id"], FIDUNE_HEX.upper()),
     ["SPC-13.media"]),
    ("spc-13-media-rights-on-youtube", "media-collection",
     _set(["media", 0, "rights"], {"owner": "Example Studio", "licence": "own"}), ["SPC-13.media"]),
    ("snx-05-rights-fidune-media", "media-collection",
     _set(["media", 1], {"provider": "fidune", "kind": "image", "id": FIDUNE_HEX, "title": "Posture reminder"}),
     ["SNX-05.rights"]),
    ("sag-11-release-fidune-likeness", "media-collection", _set(["media", 1, "likeness"], True), ["SAG-11.release"]),
    # SPK-03.bidi (review 2026-12-20): bidi embeddings, overrides and isolates in display strings (surface.BIDI).
    ("spk-03-bidi-name-override", "daily-challenge", _set(["name"], "Daily \u202estep"), ["SPK-03.bidi"]),
    ("spk-03-bidi-summary-isolate", "calculator", _set(["summary"], "Work out \u2066your\u2069 split."),
     ["SPK-03.bidi"]),
    ("spk-03-bidi-step-title-embedding", "quiz-ranked", _set(["steps", 0, "title"], "Question \u202b1"),
     ["SPK-03.bidi"]),
    ("spk-03-bidi-media-title", "media-collection", _set(["media", 0, "title"], "Clip \u202d1"), ["SPK-03.bidi"]),
    ("spk-03-bidi-space-name", "beelabs-space", _set(["name"], "BeeLabs \u2067Space\u2069"), ["SPK-03.bidi"]),
    ("spk-03-bidi-space-link-title", "beelabs-space", _set(["links", 0, "title"], "Read \u202amore"),
     ["SPK-03.bidi"]),
    ("sag-06-pressure-routine", "routine", _set(["content", "done_line"], "You skipped yesterday, so do it twice today."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-planner", "planner", _set(["content", "intro"], "No excuses: plan every single day."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-lesson", "lesson", _set(["content", "other_line"], "You failed this one. Read it again."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-poll", "poll", _set(["summary"], "You haven't answered yet. Everyone else has."),
     ["SAG-06.pressure"]),
    ("sag-06-pressure-media-collection", "media-collection",
     _set(["content", "intro"], "Don't let yourself down: watch them all today."), ["SAG-06.pressure"]),
    ("sag-06-pressure-workbook", "workbook", _set(["content", "why_intro"], "Feeling guilty about last week? Write it here."),
     ["SAG-06.pressure"]),
    # W4 hosted entries (spec/hosted.md): level, profile, scoring, kind fields, the Space's house
    ("sba-10-level-advanced", "reaction-game", _hosted(level="advanced"), ["SBA-10.level"]),
    ("spc-11-profile-local-but-ranked", "reaction-game", _hosted_local_ranked, ["SPC-11.profile"]),
    ("spc-11-profile-tool-ranked", "reaction-game", _hosted_tool, ["SPC-11.profile"]),
    ("spc-10-scoring-friend-challenge-unscored", "reaction-game", _hosted_friend_unscored, ["SPC-10.scoring"]),
    ("spc-10-scoring-input-without-bounds", "reaction-game", _hosted_input_unbounded, ["SPC-10.scoring"]),
    ("spc-04-kind-hosted-with-steps", "reaction-game", _hosted_with_steps, ["SPC-04.kind"]),
    ("spc-04-kind-game-without-hosted", "reaction-game", _game_without_hosted, ["SPC-04.kind"]),
    ("spc-04-kind-hosted-on-a-quiz", "quiz-ranked", _set(["hosted"], {"manifest": "0" * 64, "profile": "ranked",
                                                                        "level": "basic"}), ["SPC-04.kind"]),
    ("spc-10-services-hosted-vote-one-option", "reaction-game", _hosted_bad_vote, ["SPC-10.services"]),
    ("spc-24-house-not-indexed", "beelabs-space", _space_house, ["SPC-24.house"]),
    # SPC-36 (AI services stage 1, alpha): the `ai` service and its {classes, payer}, a hosted game or tool only.
    ("spc-36-ai-service-without-declaration", "reaction-game", _ai_service_only, ["SPC-36.ai"]),
    ("spc-36-ai-declaration-without-service", "reaction-game", _ai_decl_only, ["SPC-36.ai"]),
    ("spc-36-ai-on-a-quiz", "quiz-ranked", _ai_on_a_quiz, ["SPC-36.ai"]),
    ("spc-36-ai-class-names-a-model", "reaction-game", _ai_named_model, ["SPC-36.ai"]),
    ("spc-36-ai-without-payer", "reaction-game", _ai_no_payer, ["SPC-36.ai"]),
    ("sag-06-pressure-browser-game", "reaction-game", _set(["summary"], "You missed yesterday's round: tap now."),
     ["SAG-06.pressure"]),
    # SPK-06.pii: only with the personal-data scan on (`validate --pii`, staff, before submit).
    ("spk-06-pii-email", "calculator", _set(["content", "note"], "Questions? Write to jane.doe@example.org."),
     ["SPK-06.pii"]),
]


def _invalid_bundles(manifests: dict[str, dict]) -> tuple[dict[str, bytes], dict[str, list[str]]]:
    files, expected = {}, {}
    for name, source, change, want in INVALID:
        m = copy.deepcopy(manifests[source])
        change(m)
        data = _canonical({"files": {}, "format": BUNDLE_FORMAT, "manifest": m})
        files[f"experience-v1/invalid/{name}.bundle.json"], expected[f"{name}.bundle.json"] = data, sorted(want)
    # Over the 64 KB bundle cap (refused on the byte count, before the JSON is read).
    m = copy.deepcopy(manifests["calculator"])
    m["content"].update({f"k{i:03d}": "x" * 280 for i in range(240)})
    data = _canonical({"files": {}, "format": BUNDLE_FORMAT, "manifest": m})
    files["experience-v1/invalid/bundle-size-over-64-kb.bundle.json"] = data
    expected["bundle-size-over-64-kb.bundle.json"] = ["bundle.size"]
    # A bundle problem, not a manifest one: an experience names no files.
    data = _canonical({"files": {"notes.md": "x"}, "format": BUNDLE_FORMAT, "manifest": manifests["calculator"]})
    files["experience-v1/invalid/bundle-files-experience.bundle.json"] = data
    expected["bundle-files-experience.bundle.json"] = ["bundle.files"]
    # Text-level problems no canonical writer can produce, so the bytes are edited after writing.
    calc = _canonical({"files": {}, "format": BUNDLE_FORMAT, "manifest": manifests["calculator"]})
    head = b'"manifest":{'
    m = copy.deepcopy(manifests["calculator"])
    m["formulas"][0]["expr"] = "DEEP"
    deep = _canonical({"files": {}, "format": BUNDLE_FORMAT, "manifest": m})
    raw = {
        # a key twice in one object: a parser must refuse it, not keep the last (or first) value
        "spk-02-schema-duplicate-key": (calc.replace(head, head + b'"name":"Free fuel",', 1), ["SPK-02.schema"]),
        # a JSON \\ud800 escape: valid UTF-8 bytes, but a lone surrogate is not Unicode text
        "spk-02-schema-lone-surrogate": (calc.replace(b'"note":"', b'"note":"\\ud800', 1), ["SPK-02.schema"]),
        # 3,000 nested `not`s: refused as SPC-05.expr before any recursive parse or walk (6,000 JSON levels)
        "spc-05-expr-too-deep": (deep.replace(b'"DEEP"', b'{"not":[' * 3000 + b'true' + b']}' * 3000, 1),
                                 ["SPC-05.expr"]),
    }
    for name, (data, want) in raw.items():
        assert data != calc, name
        files[f"experience-v1/invalid/{name}.bundle.json"], expected[f"{name}.bundle.json"] = data, want
    for rel, data in files.items():
        name = rel.rsplit("/", 1)[1]
        try:
            load_bundle(data, pii=True, today=date.fromisoformat(TODAY))
            got: list[str] = []
        except pkgmod.PackageError as e:
            got = sorted({err[1:err.index("]")] for err in e.errors})
        if got != expected[name]:
            raise AssertionError(f"experience vector {name}: want {expected[name]}, the validator gave {got}")
    return files, expected


# ---------------------------------------------------------------- play-only packages (play-v1/*.bundle.json)


def _test_manifest(pid: str, name: str, **fields) -> dict:
    m = {"format": "fidune.experience.v1", "kind": "experience", "id": pid, "version": "1.0.0", "name": name,
         "summary": "A conformance package for play-v1.json (not a template).", "creator": {"name": "BeeLabs"},
         "license": {"code": "Apache-2.0", "content": "CC-BY-4.0"}, "audience": {"min_age": 18},
         "accent": "blue", "template": "calculator",
         "ui": {"catalog": "fidune.native.v1", "components": {"form": {"version": 1}, "stat_tile": {"version": 1}},
                "fallback": "update"}}
    m.update(fields)
    return m


BUDGET_FORMULAS = 64
BUDGET_ONES = 123  # each formula costs 1 (+) + 1 (var) + 123 (literals) = 125 evaluations; 64 x 125 = 8,000 a pass


def _budget_manifest() -> dict:
    """64 chained formulas of 125 evaluated nodes each: every pass (open, then each move) costs exactly 8,000, so
    open + 24 moves = 25 passes = 200,000 evaluations (the limit, accepted) and a 25th move needs 208,000 (refused)."""
    formulas = []
    for i in range(BUDGET_FORMULAS):
        src = V("/data/x") if i == 0 else V(f"/formulas/f{i - 1:02d}")
        formulas.append({"id": f"f{i:02d}", "expr": {"+": [src] + [1] * BUDGET_ONES}})
    return _test_manifest(
        "beelabs.test-budget", "Budget test",
        data=[{"id": "x", "type": "number", "scope": "session", "min": 0, "max": 1000, "input": True}],
        formulas=formulas,
        steps=[{"id": "main", "show": [{"c": "form", "fields": ["/data/x"], "bind": []}]}])


def _rules_manifest() -> dict:
    """Rule `set` writes that break the field's type or bounds, a failing `when`, a personal null, Today coercion."""
    return _test_manifest(
        "beelabs.test-rules", "Rules test",
        data=[{"id": "n", "type": "number", "scope": "session", "min": 0, "max": 10, "input": True},
              {"id": "m", "type": "number", "scope": "session", "min": 0, "max": 5, "default": 1},
              {"id": "s", "type": "string", "scope": "session", "default": ""},
              {"id": "p", "type": "number", "scope": "personal", "default": 3}],
        formulas=[{"id": "double", "expr": {"*": [V("/data/n"), 2]}}],
        rules=[{"on": "input", "do": [{"set": "/data/m", "value": V("/data/s")}]},
               {"on": "input", "do": [{"set": "/data/m", "value": V("/formulas/double")}]},
               {"on": "input", "when": {"/": [1, 0]}, "do": [{"set": "/data/s", "value": "x"}]},
               {"on": "input", "do": [{"set": "/data/m", "value": {"/": [1, 0]}}]}],
        steps=[{"id": "main", "show": [{"c": "form", "fields": ["/data/n"], "bind": []},
                                       {"c": "stat_tile", "bind": [{"slot": "value", "value": V("/data/m")}]}]}],
        content={"avail": "yes", "prog": 1.5, "next": "2026-12-20", "due": "2026-02-30"},
        today={"available": V("/content/avail"), "progress": V("/content/prog"), "next_step": V("/content/next"),
               "deadline": V("/content/due")})


PLAY_PACKAGES = {"play-v1/budget.bundle.json": _budget_manifest, "play-v1/rules.bundle.json": _rules_manifest}


# ---------------------------------------------------------------- play cases

ENV = {"now": NOW, "today": TODAY, "joined": False, "shared": {}, "personal": {}}
QUIZ_RIGHT = [("a1", "b"), ("a2", "b"), ("a3", "a"), ("a4", "b"), ("a5", "c")]
QUIZ_GOTOS = [{"type": "goto", "step": s} for s in ("q2", "q3", "q4", "q5", "result")]
BOARD = {"rows": [{"rank": 1, "alias": "sunny-otter", "score": 100}], "you": {"rank": 1, "score": 100}, "joined": True}
FINISH = {"type": "finish"}


def M(*pairs) -> list[dict]:
    """Moves from (input id or full pointer, value) pairs."""
    return [{"set": p if p.startswith("/") else f"/data/{p}", "value": v} for p, v in pairs]


def ign(i: int, reason: str) -> dict:
    return {"type": "ignored", "move": i, "reason": reason}


def ign_rule(i: int, reason: str) -> dict:
    return {"type": "ignored", "rule": i, "reason": reason}


def out(data: dict, formulas: dict, step: str, revealed: list, finished: bool, score, today, events: list) -> dict:
    """A whole play() result, every field written out (the helpers below only name the fields)."""
    return {"model": {"data": data, "formulas": formulas, "step": step, "revealed": revealed},
            "result": {"finished": finished, "score": score, "today": today}, "events": events}


def quiz(answers: dict, correct: int, step: str, finished: bool, events: list) -> dict:
    data = {f"a{n}": answers.get(f"a{n}") for n in range(1, 6)}
    return out(data, {"correct": correct, "score": correct * 20}, step, [], finished, correct * 20, None, events)


def calc(distance, consumption, price, litres, cost, revealed: list, events: list) -> dict:
    return out({"distance": distance, "consumption": consumption, "price": price}, {"litres": litres, "cost": cost},
               "trip", revealed, False, None, None, events)


def daily(done, streak, last_day, done_today: bool, due: bool, step: str, finished: bool, today: dict,
          events: list) -> dict:
    return out({"done": done, "streak": streak, "last_day": last_day}, {"done_today": done_today, "due": due},
               step, [], finished, None, today, events)


def tracker(entries: list, goal, logged, share, reached, revealed: list, events: list) -> dict:
    return out({"entries": entries, "goal": goal}, {"logged": logged, "share": share, "reached": reached},
               "log", revealed, False, None, None, events)


def stretch(neck, shoulders, back, last_day, days, step: str, finished: bool, today: dict, events: list) -> dict:
    return out({"neck": neck, "shoulders": shoulders, "back": back, "last_day": last_day, "days": days},
               {"done_today": last_day == TODAY}, step, [], finished, None, today, events)


def workbook(goal, why, first_step, start, answered, step: str, events: list) -> dict:
    return out({"goal": goal, "why": why, "first_step": first_step, "start": start},
               {"answered": answered, "share": answered / 4}, step, [], False, None, None, events)


def chart(detail, revealed: list, events: list) -> dict:
    return out({"detail": detail}, {"change": 78.5, "change_pct": 65.4}, "chart", revealed, False, None, None, events)


DONE_TODAY = {"available": True, "progress": 1, "next_step": None, "deadline": None}
STRETCH_DUE = {"available": True, "progress": 0, "next_step": "Three-minute morning stretch", "deadline": None}
PLANS = [{"date": "2026-12-21", "text": "Swim before work"}, {"date": "2026-12-23", "text": "Call a friend"}]
VOTES = {"counts": [6, 4, 3, 2], "total": 15, "mine": None}  # a snapshot: totals 10, 15, 20, ...
QUIZ_ALL = {"a1": "b", "a2": "b", "a3": "a", "a4": "b", "a5": "c"}
NIGHTS = [{"x": "D1", "value": 7}, {"x": "D2", "value": 7}, {"x": "D3", "value": 6.5}]
# f00 = x + 123, f01 = f00 + 123, ... f63 = x + 64 * 123 (x = 1 after the moves)
BUDGET_DONE = out({"x": 1}, {f"f{i:02d}": 1 + 123 * (i + 1) for i in range(BUDGET_FORMULAS)}, "main", [], False,
                  None, None, [])

# (name, package (an examples/space name or a play-v1/ path), env changes, moves, want). `want` is the whole
# play() result, written by hand, or {"refused": code} when play() refuses the attempt.
PLAY: list[tuple[str, str, dict, list, dict]] = [
    # quiz-ranked: 20 points per right answer; /step-guarded rules move one question on per answer.
    ("quiz-all-right", "quiz-ranked", {}, M(*QUIZ_RIGHT), quiz(QUIZ_ALL, 5, "result", True, QUIZ_GOTOS + [FINISH])),
    ("quiz-replay-ignores-env", "quiz-ranked",
     {"now": "2026-12-20T23:59:59Z", "today": "2026-12-20", "joined": True,
      "shared": {"best": 40, "rank": 7, "board": BOARD}}, M(*QUIZ_RIGHT),
     quiz(QUIZ_ALL, 5, "result", True, QUIZ_GOTOS + [FINISH])),
    ("quiz-forged-score-and-moves-after-finish", "quiz-ranked", {},
     M(("a1", "b"), ("a2", "b"), ("a3", "c"), ("/formulas/score", 100), ("a4", "b"), ("a5", "c"), ("a1", "a"),
       ("/data/score", 100)),
     quiz({"a1": "b", "a2": "b", "a3": "c", "a4": "b", "a5": "c"}, 4, "result", True,
          QUIZ_GOTOS[:3] + [ign(3, "not_input")] + QUIZ_GOTOS[3:] + [FINISH, ign(6, "finished"), ign(7, "finished")])),
    ("quiz-rule-order-answer-ahead", "quiz-ranked", {}, M(("a2", "b"), ("a1", "b")),
     quiz({"a1": "b", "a2": "b"}, 2, "q3", False, [{"type": "goto", "step": "q2"}, {"type": "goto", "step": "q3"}])),
    ("quiz-invalid-type-and-change-answer", "quiz-ranked", {}, M(("a1", 2), ("a1", "a"), ("a1", "b")),
     quiz({"a1": "b"}, 1, "q2", False, [ign(0, "type"), {"type": "goto", "step": "q2"}])),
    ("quiz-none-answered", "quiz-ranked", {}, [], quiz({}, 0, "q1", False, [])),
    ("quiz-too-many-moves", "quiz-ranked", {}, M(*([("a1", "b")] * 201)), {"refused": "moves"}),
    ("quiz-move-shape", "quiz-ranked", {}, [{"set": "/data/a1"}], {"refused": "moves"}),
    # env: refused as a whole when malformed (FORMAT.md "Rules and moves", env shapes)
    ("env-bad-today", "quiz-ranked", {"today": "2026-13-01"}, [], {"refused": "env"}),
    ("env-bad-now-month", "quiz-ranked", {"now": "2026-13-16T09:30:00Z"}, [], {"refused": "env"}),
    ("env-bad-now-hour", "quiz-ranked", {"now": "2026-12-16T24:00:00Z"}, [], {"refused": "env"}),
    ("env-now-offset", "quiz-ranked", {"now": "2026-12-16T09:30:00+01:00"}, [], {"refused": "env"}),
    ("env-shared-checkins-negative", "quiz-ranked", {"shared": {"checkins": -1}}, [], {"refused": "env"}),
    ("env-shared-unknown-key", "quiz-ranked", {"shared": {"progress": 1}}, [], {"refused": "env"}),
    ("env-shared-board-shape", "quiz-ranked", {"shared": {"board": {"rows": [], "you": None}}}, [],
     {"refused": "env"}),
    ("env-personal-out-of-range", "daily-challenge", {"personal": {"streak": -1}}, [], {"refused": "env"}),
    # calculator: decimals, two formulas (litres rounded first), the result tile revealed once a cost exists.
    ("calculator-trip", "calculator", {}, M(("distance", 240), ("consumption", 6.5), ("price", 1.85)),
     calc(240, 6.5, 1.85, 15.6, 28.86, ["cost"], [{"type": "reveal", "id": "cost"}])),
    ("calculator-decimals", "calculator", {}, M(("distance", 123.4), ("consumption", 7.2), ("price", 1.799)),
     calc(123.4, 7.2, 1.799, 8.88, 15.98, ["cost"], [{"type": "reveal", "id": "cost"}])),
    ("calculator-invalid-moves", "calculator", {},
     M(("distance", -5), ("distance", "240"), ("consumption", 0), ("/formulas/cost", 1), ("/data/nope", 1),
       ("distance", 100), ("consumption", 5), ("price", 2), ("price", 2.5)),
     calc(100, 5, 2.5, 5, 12.5, ["cost"], [ign(0, "range"), ign(1, "type"), ign(2, "range"), ign(3, "not_input"),
                                           ign(4, "not_input"), {"type": "reveal", "id": "cost"}])),
    ("calculator-huge-int-move", "calculator", {}, M(("distance", 10**400), ("distance", -10**400)),
     calc(None, None, None, None, None, [], [ign(0, "range"), ign(1, "range")])),
    ("calculator-partial", "calculator", {}, M(("distance", 240)), calc(240, None, None, None, None, [], [])),
    # daily-challenge: streak kept on the device (personal); the streak rule runs before last_day is updated.
    ("daily-first-day", "daily-challenge", {"joined": True}, M(("done", True)),
     daily(True, 1, TODAY, True, False, "done", True, DONE_TODAY,
           [{"type": "goto", "step": "done"}, FINISH])),
    ("daily-continue-streak", "daily-challenge",
     {"joined": True, "personal": {"streak": 4, "last_day": "2026-12-15"}}, M(("done", True)),
     daily(True, 5, TODAY, True, False, "done", True, DONE_TODAY, [{"type": "goto", "step": "done"}, FINISH])),
    ("daily-after-a-pause", "daily-challenge",
     {"joined": True, "personal": {"streak": 7, "last_day": "2026-12-10"}}, M(("done", "yes"), ("done", True)),
     daily(True, 1, TODAY, True, False, "done", True, DONE_TODAY,
           [ign(0, "type"), {"type": "goto", "step": "done"}, FINISH])),
    ("daily-already-done-opens-on-done", "daily-challenge",
     {"joined": True, "personal": {"streak": 3, "last_day": TODAY}}, M(("done", True), ("done", False)),
     daily(True, 3, TODAY, True, False, "done", True, DONE_TODAY,
           [{"type": "goto", "step": "done"}, {"type": "goto", "step": "done"}, FINISH, ign(1, "finished")])),
    ("daily-today-due", "daily-challenge", {"joined": True, "personal": {"streak": 2, "last_day": "2026-12-15"}}, [],
     daily(False, 2, "2026-12-15", False, True, "walk", False,
           {"available": True, "progress": 0, "next_step": "Take a ten-minute walk", "deadline": TODAY}, [])),
    ("daily-not-joined", "daily-challenge", {}, M(("done", False)),
     daily(False, 0, None, False, False, "walk", False,
           {"available": False, "progress": 0, "next_step": None, "deadline": None}, [])),
    # tracker: a personal list (the device appends and sends the whole list), a goal, a revealed tile.
    ("tracker-first-night", "tracker", {}, M(("entries", [{"x": "2026-12-15", "value": 7.5}])),
     tracker([{"x": "2026-12-15", "value": 7.5}], 14, 1, 0.07, False, [], [])),
    ("tracker-goal-reached", "tracker", {"personal": {"goal": 2, "entries": [{"x": "2026-12-14", "value": 6}]}},
     M(("entries", [{"x": "2026-12-14", "value": 6}, {"x": "2026-12-15", "value": 8.25}])),
     tracker([{"x": "2026-12-14", "value": 6}, {"x": "2026-12-15", "value": 8.25}], 2, 2, 1, True, ["goal-reached"],
             [{"type": "reveal", "id": "goal-reached"}])),
    ("tracker-open-reached-then-raise-goal", "tracker", {"personal": {"goal": 2, "entries": NIGHTS}}, M(("goal", 5)),
     tracker(NIGHTS, 5, 3, 0.6, False, ["goal-reached"], [{"type": "reveal", "id": "goal-reached"}])),
    ("tracker-invalid-moves", "tracker", {},
     M(("entries", [{"x": "d", "value": 1}] * 61), ("entries", "7.5"), ("goal", 0), ("goal", 61),
       ("entries", [[1, 2]]), ("goal", 3)),
     tracker([], 3, 0, 0, False, [], [ign(0, "range"), ign(1, "type"), ign(2, "range"), ign(3, "range"),
                                      ign(4, "type")])),
    # research-chart: formulas over the dated dataset; a button reveals the change once.
    ("chart-open", "research-chart", {}, [], chart(False, [], [])),
    ("chart-reveal-once", "research-chart", {}, M(("detail", True), ("detail", False), ("detail", True)),
     chart(True, ["change"], [{"type": "reveal", "id": "change"}])),
    ("chart-invalid-moves", "research-chart", {}, M(("detail", 1), ("/data/nope", True), ("/dataset/as_of", "x")),
     chart(False, [], [ign(0, "type"), ign(1, "not_input"), ign(2, "not_input")])),
    # W2-09 routine: three buttons in order, timers are not moves; the last one records the day on the device.
    ("routine-all-three", "routine", {}, M(("neck", True), ("shoulders", True), ("back", True)),
     stretch(True, True, True, TODAY, 1, "done", True, DONE_TODAY,
             [{"type": "goto", "step": "shoulders"}, {"type": "goto", "step": "back"},
              {"type": "goto", "step": "done"}, FINISH])),
    ("routine-out-of-order", "routine", {"personal": {"days": 2, "last_day": "2026-12-14"}},
     M(("back", True), ("neck", "yes"), ("neck", True)),
     stretch(True, None, True, "2026-12-14", 2, "shoulders", False, STRETCH_DUE,
             [ign(1, "type"), {"type": "goto", "step": "shoulders"}])),
    ("routine-done-today-opens-on-done", "routine", {"personal": {"days": 3, "last_day": TODAY}}, [],
     stretch(None, None, None, TODAY, 3, "done", False, DONE_TODAY, [{"type": "goto", "step": "done"}])),
    # planner: the device writes the whole list of {date, text} items (personal); not scored.
    ("planner-two-plans", "planner", {}, M(("items", [[1]]), ("items", PLANS)),
     out({"items": PLANS}, {"planned": 2}, "week", [], False, None, None, [ign(0, "type")])),
    # lesson: content pages moved on by buttons, then one question; no score without `scoring`. The answer sent
    # ahead (on page 3) is taken when the question step is reached, in the same event (rules in declared order).
    ("lesson-answer-ahead", "lesson", {},
     M(("read1", True), ("read2", True), ("answer", "a"), ("read3", True), ("answer", "a")),
     out({"read1": True, "read2": True, "read3": True, "answer": "a"}, {"right": True}, "end", [], True, None, None,
         [{"type": "goto", "step": "light"}, {"type": "goto", "step": "wind-down"},
          {"type": "goto", "step": "check"}, {"type": "goto", "step": "end"}, FINISH, ign(4, "finished")])),
    ("lesson-read-then-answer", "lesson", {}, M(("read1", True), ("read2", True), ("read3", True), ("answer", "b")),
     out({"read1": True, "read2": True, "read3": True, "answer": "b"}, {"right": False}, "end", [], True, None, None,
         [{"type": "goto", "step": "light"}, {"type": "goto", "step": "wind-down"},
          {"type": "goto", "step": "check"}, {"type": "goto", "step": "end"}, FINISH])),
    # poll: the choice is a session move; the vote itself is the app's `vote` op, never a move or a score.
    # /shared/votes is the cloud's poll_get answer: counts and total null below 10 votes (D-12).
    ("poll-answer-results-shown", "poll", {"shared": {"votes": VOTES}}, M(("choice", "evening"), ("choice", "any")),
     out({"choice": "evening"}, {}, "results", [], True, None, None,
         [{"type": "goto", "step": "results"}, FINISH, ign(1, "finished")])),
    ("poll-answer-below-ten", "poll", {"shared": {"votes": {"counts": None, "total": None, "mine": 2}}},
     M(("choice", "evening")),
     out({"choice": "evening"}, {}, "results", [], True, None, None, [{"type": "goto", "step": "results"}, FINISH])),
    ("env-shared-votes-nine", "poll", {"shared": {"votes": {"counts": [5, 4], "total": 9, "mine": None}}}, [],
     {"refused": "env"}),
    ("env-shared-votes-total-without-counts", "poll", {"shared": {"votes": {"counts": None, "total": 12, "mine": None}}},
     [], {"refused": "env"}),
    ("env-shared-votes-sum", "poll", {"shared": {"votes": {"counts": [6, 5], "total": 12, "mine": 0}}}, [],
     {"refused": "env"}),
    ("env-shared-votes-mine-out-of-range", "poll", {"shared": {"votes": {**VOTES, "mine": 4}}}, [], {"refused": "env"}),
    ("env-shared-votes-not-a-snapshot", "poll", {"shared": {"votes": {"counts": [5, 3, 2, 2], "total": 12, "mine": None}}},
     [], {"refused": "env"}),
    ("env-shared-votes-count-per-option", "poll", {"shared": {"votes": {"counts": [5, 5], "total": 10, "mine": None}}},
     [], {"refused": "env"}),
    ("env-shared-votes-mine-beyond-options-below-ten", "poll",
     {"shared": {"votes": {"counts": None, "total": None, "mine": 4}}}, [], {"refused": "env"}),
    ("env-shared-votes-seven-counts", "poll",
     {"shared": {"votes": {"counts": [2] * 7, "total": 14, "mine": None}}}, [], {"refused": "env"}),
    # media collection: nothing to play; it opens on its one step.
    ("media-collection-open", "media-collection", {}, [], out({}, {}, "intro", [], False, None, None, [])),
    # workbook: personal inputs page by page (saved with the progress service, never sent in a move).
    ("workbook-fill", "workbook", {},
     M(("goal", "Walk after lunch"), ("why", "More energy in the afternoon"), ("first_step", "Shoes by the door"),
       ("start", "2026-12-21"), ("start", "next week")),
     workbook("Walk after lunch", "More energy in the afternoon", "Shoes by the door", "2026-12-21", 4, "plan",
              [{"type": "goto", "step": "why"}, {"type": "goto", "step": "plan"}, ign(4, "type")])),
    ("workbook-restored", "workbook", {"personal": {"goal": "Walk after lunch", "why": "More energy"}}, [],
     workbook("Walk after lunch", "More energy", None, None, 2, "goal", [])),
    # rules.bundle.json: a rule `set` that breaks the field's type or bounds is skipped and logged with the rule's
    # index; a `when` that fails is false; a personal null keeps the default; Today values of the wrong type -> null
    # (a date-shaped next_step is still a string).
    ("rules-set-checked-and-today-coerced", "play-v1/rules.bundle.json", {"personal": {"p": None}},
     M(("n", 4), ("n", 2)),
     out({"n": 2, "m": 4, "s": "", "p": 3}, {"double": 4}, "main", [], False, None,
         {"available": None, "progress": None, "next_step": "2026-12-20", "deadline": None},
         [ign_rule(0, "type"), ign_rule(1, "range"), ign_rule(3, "type"), ign_rule(0, "type"), ign_rule(3, "type")])),
    # budget.bundle.json: 8,000 evaluations a pass; open + 24 moves = 200,000 (allowed), + 1 more move refused.
    # reaction-game (W4, a hosted browser_game): no steps, so /step is null; the server replays the game's moves with
    # the scoring formula (D-27). round((10000 - total) / 10), an unanswered round counts 2000 ms; 50 ms is out of range.
    ("hosted-reaction-five-rounds", "reaction-game", {"started": STARTED},
     M(("r1", 250), ("r2", 300), ("r3", 280), ("r4", 310), ("r5", 260)),
     out({"r1": 250, "r2": 300, "r3": 280, "r4": 310, "r5": 260}, {"total": 1400, "score": 860}, None, [], False,
         860, None, [])),
    ("hosted-reaction-early-tap-and-forged-score", "reaction-game", {"started": STARTED},
     M(("r1", 250), ("r2", 50), ("/formulas/score", 1000), ("score", 1000)),
     out({"r1": 250, "r2": None, "r3": None, "r4": None, "r5": None}, {"total": 8250, "score": 175}, None, [],
         False, 175, None, [ign(1, "range"), ign(2, "not_input"), ign(3, "not_input")])),
    # Security review 2026-12-20 (M7, spec/hosted.md "Plausibility"): a ranked hosted attempt names its start; the
    # finish (now) falls within 30 minutes of it, both ends included; undeclared fields are never written, whatever
    # their name (own-property lookups in a port).
    ("hosted-reaction-without-started", "reaction-game", {}, M(("r1", 250)), {"refused": "env"}),
    ("hosted-reaction-started-not-a-time", "reaction-game", {"started": "2026-12-16 09:25"}, [], {"refused": "env"}),
    ("hosted-reaction-window-edge", "reaction-game", {"started": "2026-12-16T09:00:00Z"},
     M(("r1", 250), ("r2", 300), ("r3", 280), ("r4", 310), ("r5", 260)),
     out({"r1": 250, "r2": 300, "r3": 280, "r4": 310, "r5": 260}, {"total": 1400, "score": 860}, None, [], False,
         860, None, [])),
    ("hosted-reaction-after-window", "reaction-game", {"started": "2026-12-16T08:59:59Z"}, M(("r1", 250)),
     {"refused": "window"}),
    ("hosted-reaction-started-after-finish", "reaction-game", {"started": "2026-12-16T09:30:01Z"}, M(("r1", 250)),
     {"refused": "window"}),
    ("hosted-reaction-same-second", "reaction-game", {"started": NOW}, [],
     out({"r1": None, "r2": None, "r3": None, "r4": None, "r5": None}, {"total": 10000, "score": 0}, None, [],
         False, 0, None, [])),
    ("hosted-reaction-implausible-inputs", "reaction-game", {"started": STARTED},
     M(("r1", 1), ("r2", 0), ("r3", -5), ("r4", 99), ("r5", 100)),
     out({"r1": None, "r2": None, "r3": None, "r4": None, "r5": 100}, {"total": 8100, "score": 190}, None, [], False,
         190, None, [ign(0, "range"), ign(1, "range"), ign(2, "range"), ign(3, "range")])),
    ("hosted-reaction-proto-moves", "reaction-game", {"started": STARTED},
     M(("constructor", 1), ("__proto__", 1), ("toString", 1), ("hasOwnProperty", 1), ("valueOf", 1), ("r1", 250)),
     out({"r1": 250, "r2": None, "r3": None, "r4": None, "r5": None}, {"total": 8250, "score": 175}, None, [],
         False, 175, None, [ign(i, "not_input") for i in range(5)])),
    ("quiz-started-outside-window", "quiz-ranked", {"started": "2026-12-16T08:00:00Z"}, [], {"refused": "window"}),
    ("budget-at-limit", "play-v1/budget.bundle.json", {}, M(*([("x", 1)] * 24)), BUDGET_DONE),
    ("budget-exceeded", "play-v1/budget.bundle.json", {}, M(*([("x", 1)] * 25)), {"refused": "budget"}),
]


def same(a: Any, b: Any) -> bool:
    """JSON equality by value: 2 == 2.0 and -0 == 0, but a bool is never a number and null only equals null."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _check_play(name: str, got: dict, want: dict) -> None:
    if not same(got, want):
        raise AssertionError(f"play vector {name}: want {json.dumps(want, sort_keys=True)}, "
                             f"got {json.dumps(got, sort_keys=True)}")


def _play_bundles() -> dict[str, bytes]:
    files = {}
    for rel, make in PLAY_PACKAGES.items():
        data = _canonical({"files": {}, "format": BUNDLE_FORMAT, "manifest": make()})
        load_bundle(data, today=date.fromisoformat(TODAY))  # each must be a valid package
        files[rel] = data
    return files


def _play_cases(bundles: dict[str, bytes]) -> list[dict]:
    cases = []
    for name, source, env_change, moves, want in PLAY:
        rel = source if source.startswith("play-v1/") else f"experience-v1/valid/{source}.bundle.json"
        pkg = load_bundle(bundles[rel], today=date.fromisoformat(TODAY))
        env = {**ENV, **env_change}
        case = {"name": name, "package": rel, "env": env, "moves": moves}
        try:
            got = play(pkg, moves, **env)
        except PlayError as e:
            if want != {"refused": e.code}:
                raise AssertionError(f"play vector {name}: refused {e.code}, want {want}") from None
            cases.append({**case, "refused": e.code})
            continue
        if "refused" in want:
            raise AssertionError(f"play vector {name}: want refused {want['refused']}, play() accepted it")
        _check_play(name, got, want)
        cases.append({**case, "expect": want})
    names = [c["name"] for c in cases]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate play vector names")
    return cases


def _dump_cases(head: dict, cases: list[dict]) -> bytes:
    lines = [json.dumps(c, ensure_ascii=False, sort_keys=True, allow_nan=False) for c in cases]
    h = json.dumps(head, ensure_ascii=False, sort_keys=True)
    return (h[:-1] + ', "cases": [\n' + ",\n".join(lines) + "\n]}\n").encode()


# ---------------------------------------------------------------- media URLs (media-url-v1.json)

MEDIA_FORMAT = "fidune.media-url.v1"
YT = "aqz-KE-bpKQ"
VIDEO = {"provider": "youtube", "kind": "video", "id": YT}
PLAYLIST = {"provider": "youtube", "kind": "playlist", "id": "PL0123456789abcdef"}


def _tiktok(post_id: str) -> dict:
    return {"provider": "tiktok", "kind": "post", "id": post_id}


# (name, pasted text, expect: {provider, kind, id} or None = "use a link instead"). Written by hand from media.parse's
# docstring and FORMAT.md "Media and links"; _media_cases() raises if parse() disagrees with one.
MEDIA_URL: list[tuple[str, str, dict | None]] = [
    # YouTube videos: watch?v=, youtu.be/, shorts/; http or https or no scheme; www, m or bare host
    ("youtube-watch-www", f"https://www.youtube.com/watch?v={YT}", VIDEO),
    ("youtube-watch-bare-host-extra-param", f"https://youtube.com/watch?v={YT}&t=42s", VIDEO),
    ("youtube-watch-mobile-http", f"http://m.youtube.com/watch?v={YT}", VIDEO),
    ("youtube-watch-no-scheme", f"youtube.com/watch?v={YT}", VIDEO),
    ("youtube-watch-trailing-slash", f"https://www.youtube.com/watch/?v={YT}", VIDEO),
    ("youtube-watch-percent-in-other-param", f"https://www.youtube.com/watch?v={YT}&pp=ygUD%3D", VIDEO),
    ("youtube-watch-with-list-is-video", f"https://www.youtube.com/watch?v={YT}&list=PL0123456789abcdef", VIDEO),
    ("youtube-short-link", f"https://youtu.be/{YT}", VIDEO),
    ("youtube-short-link-query", f"https://youtu.be/{YT}?si=abc", VIDEO),
    ("youtube-short-link-fragment", f"https://youtu.be/{YT}#t=10", VIDEO),
    ("youtube-short-link-no-scheme", f"youtu.be/{YT}", VIDEO),
    ("youtube-short-link-upper-case-scheme-host", f"HTTPS://YOUTU.BE/{YT}", VIDEO),
    ("youtube-shorts", f"https://www.youtube.com/shorts/{YT}", VIDEO),
    ("youtube-surrounding-whitespace-trimmed", f"  https://youtu.be/{YT}/  ", VIDEO),
    ("youtube-trailing-newline-trimmed", f" https://youtu.be/{YT}\n", VIDEO),
    # YouTube playlists
    ("youtube-playlist", "https://www.youtube.com/playlist?list=PL0123456789abcdef", PLAYLIST),
    ("youtube-playlist-64", "https://www.youtube.com/playlist?list=" + "a" * 64,
     {"provider": "youtube", "kind": "playlist", "id": "a" * 64}),
    # TikTok posts: tiktok.com/@name/video/<8..25 ASCII digits>
    ("tiktok-post", "https://www.tiktok.com/@bee.labs/video/7301234567890123456", _tiktok("7301234567890123456")),
    ("tiktok-post-bare-no-scheme", "tiktok.com/@x/video/12345678", _tiktok("12345678")),
    ("tiktok-post-mobile-slash-query", "https://m.tiktok.com/@a.b_c/video/12345678/?lang=en", _tiktok("12345678")),
    ("tiktok-post-25-digits", "https://www.tiktok.com/@x/video/" + "1" * 25, _tiktok("1" * 25)),
    # refused: markup, other paths, bad ids, ambiguity
    ("refused-iframe-markup", f'<iframe src="https://www.youtube.com/embed/{YT}"></iframe>', None),
    ("refused-youtube-embed-path", f"https://www.youtube.com/embed/{YT}", None),
    ("refused-youtube-path-case", f"https://www.youtube.com/Watch?v={YT}", None),
    ("refused-youtube-param-case", f"https://www.youtube.com/watch?V={YT}", None),
    ("refused-youtube-id-short", "https://www.youtube.com/watch?v=short", None),
    ("refused-youtube-id-12", f"https://www.youtube.com/watch?v={YT}x", None),
    ("refused-youtube-id-empty", "https://youtube.com/watch?v=", None),
    ("refused-youtube-no-v", "https://youtube.com/watch", None),
    ("refused-youtube-v-twice", f"https://www.youtube.com/watch?v={YT}&v={YT}", None),
    ("refused-youtube-short-link-empty", "https://youtu.be/", None),
    ("refused-youtube-short-link-two-segments", f"https://youtu.be/{YT}/x", None),
    ("refused-youtube-shorts-extra-segment", f"https://www.youtube.com/shorts/{YT}/extra", None),
    ("refused-youtube-channel", "https://www.youtube.com/@beelabs", None),
    ("refused-youtube-playlist-12", "https://www.youtube.com/playlist?list=PL0123456789", None),
    ("refused-youtube-playlist-65", "https://www.youtube.com/playlist?list=" + "a" * 65, None),
    ("refused-youtube-playlist-list-twice",
     "https://www.youtube.com/playlist?list=PL0123456789abcdef&list=PL0123456789abcdeg", None),
    ("refused-tiktok-7-digits", "https://www.tiktok.com/@x/video/1234567", None),
    ("refused-tiktok-26-digits", "https://www.tiktok.com/@x/video/" + "1" * 26, None),
    ("refused-tiktok-non-ascii-digits", "https://www.tiktok.com/@x/video/" + "\u0661" * 8, None),
    ("refused-tiktok-photo", "https://www.tiktok.com/@x/photo/12345678", None),
    ("refused-tiktok-no-name", "https://www.tiktok.com/video/12345678", None),
    ("refused-tiktok-short-link", "https://vm.tiktok.com/ZM1234567/", None),
    # refused: hosts, schemes, credentials, ports, whitespace inside
    ("refused-lookalike-host", f"https://youtube.com.evil.example/watch?v={YT}", None),
    ("refused-music-subdomain", f"https://music.youtube.com/watch?v={YT}", None),
    ("refused-trailing-dot-host", f"https://youtu.be./{YT}", None),
    ("refused-other-provider", "https://vimeo.com/12345678", None),
    ("refused-credentials", f"https://user:pw@youtu.be/{YT}", None),
    ("refused-port", f"https://youtu.be:8443/{YT}", None),
    ("refused-default-port", f"https://youtu.be:443/{YT}", None),
    ("refused-empty-port", f"https://youtube.com:/watch?v={YT}", None),
    ("refused-empty-port-short-link", f"https://youtu.be:/{YT}", None),
    ("refused-percent-encoded-id", "https://www.youtube.com/watch?v=aqz-KE-bpK%51", None),
    ("refused-percent-encoded-playlist-id", "https://www.youtube.com/playlist?list=PL0123456789abcde%66", None),
    ("refused-percent-encoded-path", "https://youtu.be/aqz-KE-bpK%51", None),
    ("refused-percent-encoded-path-segment", f"https://www.youtube.com/%73horts/{YT}", None),
    ("refused-plus-in-id", "https://www.youtube.com/watch?v=aqz+KE-bpKQ", None),
    ("refused-percent-encoded-tiktok-path", "https://www.tiktok.com/@x/video/1234567%38", None),
    ("refused-ftp", f"ftp://youtu.be/{YT}", None),
    ("refused-javascript", "javascript:alert(1)", None),
    ("refused-protocol-relative", f"//youtu.be/{YT}", None),
    ("refused-inner-tab", f"https://youtu.be/{YT}\tx", None),
    ("refused-inner-space", f"https://youtu.be/{YT} x", None),
    ("refused-empty", "", None),
    ("refused-blank", "   ", None),
]


def _media_cases() -> list[dict]:
    cases = []
    for name, url, want in MEDIA_URL:
        got = media.parse(url)
        if got != want:
            raise AssertionError(f"media-url vector {name}: want {want}, media.parse gave {got}")
        cases.append({"name": name, "url": url, "expect": want})
    if len({c["name"] for c in cases}) != len(cases) or len({c["url"] for c in cases}) != len(cases):
        raise AssertionError("duplicate media-url vector names or urls")
    return cases


def build() -> dict[str, bytes]:
    manifests = _manifests()
    files: dict[str, bytes] = {}
    valid = {}
    for name in SOURCES:
        pkg = pkgmod.load(EXAMPLES / name, today=date.fromisoformat(TODAY))
        data = make_bundle(pkg)
        rel = f"experience-v1/valid/{name}.bundle.json"
        files[rel] = data
        valid[f"{name}.bundle.json"] = {"id": pkg.id, "version": pkg.version, "kind": pkg.kind,
                                        "template": pkg.template, "digest": hashlib.sha256(data).hexdigest()}
    invalid_files, invalid = _invalid_bundles(manifests)
    files.update(invalid_files)
    expected = {"format": EXPERIENCE_FORMAT, "spec": "spec/FORMAT.md#rule-ids-for-experiences", "today": TODAY,
                "valid": valid, "invalid": invalid}
    files["experience-v1/expected.json"] = (json.dumps(expected, indent=1, sort_keys=True, ensure_ascii=False)
                                            + "\n").encode()
    files.update(_play_bundles())
    files["play-v1.json"] = _dump_cases({"format": PLAY_FORMAT, "spec": "spec/FORMAT.md#rules-and-moves"},
                                        _play_cases(files))
    files["media-url-v1.json"] = _dump_cases({"format": MEDIA_FORMAT, "spec": "spec/FORMAT.md#media-and-links"},
                                             _media_cases())
    return files
