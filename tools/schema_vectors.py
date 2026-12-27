"""Schema revision 2 vectors (W2-04, plan 20261219-2126 phase 08): spec/vectors/schema-rev2-v1.json.

    fidune.schema-rev2-vectors.v1: every case is {name, bundle, expect: {rules: [rule id, ...]}, why}
    `bundle` is a `fidune.bundle.v1` document (files {} : every text is inline); its canonical bytes
    (bundle.py: sorted keys, "," ":" separators, UTF-8) loaded with `load_bundle` must give exactly the sorted, unique
    rule IDs in `expect.rules` ([] = valid).

One valid case per new field and at least one invalid case per new rule. Expectations are written by hand; `cases()`
raises if package.py disagrees. The Rust crate (cloud phase 10) and the app (through the crate) run the same file.
"""

from __future__ import annotations

import copy
import json
import re

from fidune_agents import package as pkgmod
from fidune_agents.bundle import FORMAT as BUNDLE_FORMAT, load_bundle

FORMAT = "fidune.schema-rev2-vectors.v1"
HEX = "0123456789abcdef" * 4
HEX2 = "fedcba9876543210" * 4

BASE = {
    "format": "fidune.agent.v1", "id": "example.rev2-base", "version": "1.0.0", "name": "Rev 2 Base",
    "summary": "A minimal agent for the schema revision 2 vectors.", "profile": "lite", "category": "other",
    "creator": {"name": "Example Creator"}, "license": {"code": "Apache-2.0", "content": "CC-BY-4.0"},
    "audience": {"min_age": 18, "content_rating": "general"},
    "disclosure": {"ai_label": "Rev 2 Base is an AI and can make mistakes.", "reminder_minutes": 180},
    "instructions": "You answer short questions politely.",
    "memory": {"updates": "propose", "fields": [
        {"key": "goal", "description": "What the person wants to practise", "kind": "fact", "sensitivity": "normal", "export": True}]},
    "requested_capabilities": ["memory.propose", "card.show"],
    "safety": {"profile": "general"},
}
UI4 = {"catalog": "fidune.native.v1", "fallback": "cards"}
RIGHTS = {"owner": "Example Creator", "licence": "own"}


def m(**changes) -> dict:
    out = copy.deepcopy(BASE)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def ui(**components) -> dict:
    return {**UI4, "components": {k: v for k, v in components.items()}}


V1 = {"version": 1}


def DATA_OUT(fields: list) -> dict:
    return {"name": "send_goal", "kind": "data_out", "fields": fields, "callers": ["poll"], "approval": "always"}


def MEM(**field) -> dict:
    return {"updates": "confirm_each", "fields": [{"key": "goal", "description": "What the person wants to practise",
                                              "kind": "fact", "sensitivity": "normal", "export": True, **field}]}
MONEY = dict(category="money", safety={"profile": "money"})
# (name, manifest, expected rule ids, why)
CASES = [
    ("base-valid", m(), [], "a revision 1 package is still valid"),
    ("based-on-valid", m(based_on={"id": "ai.fidune.reference.diet-coach", "version": "1.0.2"}), [], "SPK-10"),
    ("based-on-bad-version", m(based_on={"id": "ai.fidune.reference.diet-coach", "version": "1.0"}), ["SPK-02.schema"],
     "a version is x.y.z"),
    ("based-on-extra-field", m(based_on={"id": "a.b", "version": "1.0.0", "url": "https://x"}), ["SPK-02.schema"],
     "no URL anywhere"),
    ("media-valid", m(content={"media": [{"id": HEX, "kind": "image", "title": "Plank form", "rights": RIGHTS}]}), [],
     "SNX-05: a digest and rights"),
    ("media-likeness-with-release", m(content={"media": [{"id": HEX, "kind": "video", "title": "Coach demo", "likeness": True,
                                                         "rights": {**RIGHTS, "release_ref": "release-2026-01"}}]}), [],
     "SAG-11: a release is on file"),
    ("media-cc-by-valid", m(content={"media": [{"id": HEX, "kind": "audio", "title": "Breathing cue",
                                               "rights": {"owner": "A Musician", "licence": "cc-by"}}]}), [], "a licence"),
    ("media-no-rights", m(content={"media": [{"id": HEX, "kind": "image", "title": "Plank form"}]}), ["SNX-05.rights"],
     "SNX-05: rights are required"),
    ("media-likeness-no-release", m(content={"media": [{"id": HEX, "kind": "video", "title": "Coach demo", "likeness": True,
                                                       "rights": RIGHTS}]}), ["SAG-11.release"], "SAG-11"),
    # review 2026-12-20: rights text needs a visible character and no control or bidi character (code check; the
    # agent schema is unchanged so the EIF-B schema digest stays)
    ("media-rights-blank-owner", m(content={"media": [{"id": HEX, "kind": "image", "title": "A",
                                                      "rights": {"owner": "   ", "licence": "own"}}]}),
     ["SNX-05.rights"], "an owner is a visible name"),
    # EIF-B review 2026-12-20: SPK-03.control (C0 but TAB/LF/CR, DEL, C1) in any string or key
    ("control-1f-in-name", m(name="Coach\u001f"), ["SPK-03.control"], "U+001F is a control, not white space"),
    ("control-del-in-summary", m(summary="A coach\u007f"), ["SPK-03.control"], "DEL"),
    ("control-c1-nel-in-summary", m(summary="A\u0085coach"), ["SPK-03.control"], "C1 NEL"),
    ("control-tab-lf-allowed", m(instructions="Line one\n\tLine two\r\n"), [], "TAB, LF and CR are allowed"),
    ("media-rights-zero-width-owner", m(content={"media": [{"id": HEX, "kind": "image", "title": "A",
                                                           "rights": {"owner": "\u200b\u200c\u200d\ufeff", "licence": "own"}}]}),
     ["SNX-05.rights"], "zero-width characters alone are not a visible name (EIF-B review 2026-12-20, L4)"),
    ("media-rights-mark-only-owner", m(content={"media": [{"id": HEX, "kind": "image", "title": "A",
                                                          "rights": {"owner": "\u0301\u20e3 ", "licence": "own"}}]}),
     ["SNX-05.rights"], "combining marks alone are not a visible name"),
    ("media-rights-accented-owner", m(content={"media": [{"id": HEX, "kind": "image", "title": "A",
                                                         "rights": {"owner": "Nguy\u1ec5n \u00c1nh", "licence": "own"}}]}),
     [], "an accented name is visible"),
    ("media-rights-bidi-release", m(content={"media": [{"id": HEX, "kind": "video", "title": "A", "likeness": True,
                                                       "rights": {**RIGHTS, "release_ref": "rel\u202e-1"}}]}),
     ["SNX-05.rights"], "no bidi override in rights text"),
    ("media-duplicate-id", m(content={"media": [{"id": HEX, "kind": "image", "title": "A", "rights": RIGHTS},
                                                {"id": HEX, "kind": "image", "title": "B", "rights": RIGHTS}]}),
     ["SNX-05.media"], "ids are unique"),
    ("media-id-not-a-digest", m(content={"media": [{"id": "plank.jpg", "kind": "image", "title": "A", "rights": RIGHTS}]}),
     ["SPK-02.schema"], "an id is a sha256, never a file name or URL"),
    ("media-bad-licence", m(content={"media": [{"id": HEX, "kind": "image", "title": "A",
                                               "rights": {"owner": "x", "licence": "found-online"}}]}), ["SPK-02.schema"],
     "a closed licence list"),
    ("media-card-valid", m(min_catalogue=4, content={"media": [{"id": HEX2, "kind": "image", "title": "Plank form", "rights": RIGHTS}]},
                           ui=ui(media_card=V1)), [], "media_card shows content.media"),
    ("media-card-no-media", m(min_catalogue=4, ui=ui(media_card=V1)), ["SNX-05.media"], "media_card needs content.media"),
    ("rev4-valid", m(min_catalogue=4, ui=ui(flashcards=V1, quiz=V1, choice_chips=V1)), [], "SUI-06"),
    ("rev4-no-min-catalogue", m(ui=ui(flashcards=V1)), ["SUI-06.min"], "a revision 4 component needs min_catalogue 4"),
    ("rev4-min-catalogue-3", m(min_catalogue=3, ui=ui(poll=V1)), ["SUI-06.min"], "newer than min_catalogue"),
    ("rev2-min-catalogue-1", m(min_catalogue=1, ui=ui(choice_chips=V1)), ["SUI-06.min"], "choice_chips is revision 2"),
    ("rev2-min-catalogue-2", m(min_catalogue=2, ui=ui(choice_chips=V1)), [], "exactly its revision"),
    ("min-catalogue-5", m(min_catalogue=5), ["SPK-02.schema"], "revision 4 is the newest"),
    ("leaderboard-v1-for-agents", m(min_catalogue=4, ui=ui(leaderboard={"version": 1})), ["SPK-02.schema"],
     "agents use leaderboard version 2"),
    ("leaderboard-v2-valid", m(min_catalogue=4, ui=ui(leaderboard={"version": 2})), [], "SNX-17 agent board"),
    ("program-calendar-needs-program", m(min_catalogue=4, ui=ui(program_calendar=V1)), ["SNX-02.caps"],
     "built from the program"),
    ("habit-streak-needs-progress", m(min_catalogue=4, ui=ui(habit_streak=V1)), ["SNX-02.caps"], "built from progress"),
    ("muscle-diagram-needs-exercises", m(min_catalogue=4, ui=ui(muscle_diagram=V1)), ["SNX-02.muscles"],
     "drawn for an exercise"),
    ("action-data-out-valid", m(min_catalogue=4, ui=ui(poll=V1),
                                actions=[{"name": "send_vote", "kind": "data_out", "fields": ["goal"], "callers": ["poll"],
                                          "approval": "always"}]), [], "SUI-04"),
    ("action-spend-valid", m(min_catalogue=4, ui=ui(drop=V1),
                             actions=[{"name": "unlock_drop", "kind": "spend", "callers": ["drop"], "approval": "always",
                                       "price_ref": "drop.unlock"}]), [],
     "the validator accepts a spend action; review refuses it until W4-06"),
    ("action-spend-no-price", m(min_catalogue=4, ui=ui(drop=V1),
                                actions=[{"name": "unlock_drop", "kind": "spend", "callers": ["drop"], "approval": "always"}]),
     ["SUI-04.spend"], "a spend action names its rate card key"),
    ("action-price-on-data-out", m(min_catalogue=4, ui=ui(poll=V1),
                                   actions=[{"name": "send_vote", "kind": "data_out", "callers": ["poll"], "approval": "always",
                                             "price_ref": "poll.vote"}]), ["SUI-04.spend"], "only spend has a price"),
    ("action-undeclared-caller", m(min_catalogue=4, ui=ui(poll=V1),
                                   actions=[{"name": "send_vote", "kind": "data_out", "callers": ["quiz"], "approval": "always"}]),
     ["SUI-04.callers"], "a caller is a declared component"),
    ("action-built-in-name", m(min_catalogue=4, ui=ui(poll=V1),
                               actions=[{"name": "reply", "kind": "data_out", "callers": ["poll"], "approval": "always"}]),
     ["SUI-04.name"], "reply, today and form_submit are built in"),
    ("action-duplicate-name", m(min_catalogue=4, ui=ui(poll=V1),
                                actions=[{"name": "send_vote", "kind": "data_out", "callers": ["poll"], "approval": "always"},
                                         {"name": "send_vote", "kind": "data_out", "callers": ["poll"], "approval": "always"}]),
     ["SUI-04.name"], "names are unique"),
    ("action-unknown-field", m(min_catalogue=4, ui=ui(poll=V1),
                               actions=[{"name": "send_vote", "kind": "data_out", "fields": ["email"], "callers": ["poll"],
                                         "approval": "always"}]), ["SUI-04.fields"], "fields are memory fields"),
    ("action-no-approval", m(min_catalogue=4, ui=ui(poll=V1),
                             actions=[{"name": "send_vote", "kind": "data_out", "callers": ["poll"], "approval": "never"}]),
     ["SPK-02.schema"], "D41: always a tap and an approval"),
    ("tools-valid", m(tools={"reminders": {"max_per_week": 3}, "challenges": {"max_days": 30}}), [], "STL-01 reserved"),
    ("tools-unknown", m(tools={"payments": {}}), ["STL-01.tool"], "a closed list of modules"),
    ("tools-bad-setting", m(tools={"booking": {"slot_minutes": 5}}), ["SPK-02.schema"], "typed settings"),
    ("money-valid", m(**MONEY), [], "SCA-08: typed input only"),
    ("money-category-general-profile", m(category="money"), ["SCA-08.profile"], "category and profile go together"),
    ("money-profile-other-category", m(safety={"profile": "money"}), ["SCA-08.profile"], "category and profile go together"),
    ("money-context-read", m(**MONEY, requested_capabilities=["memory.propose", "card.show", "context.read"]),
     ["SCA-08.typed_only"], "no Mind context"),
    ("money-health-field", m(**MONEY, memory={"updates": "confirm_each", "fields": [
        {"key": "stress", "description": "Stress level", "kind": "fact", "sensitivity": "health", "export": True}]}),
     ["SCA-08.typed_only"], "no health fields"),
    ("money-photo-check-in", m(**MONEY, min_catalogue=4, ui=ui(photo_check_in=V1)), ["SCA-08.typed_only"],
     "no photos of statements"),
    ("money-files-tool", m(**MONEY, tools={"files": {"max_files": 2}}), ["SCA-08.typed_only"], "no files"),
    # Review 2026-12-19 (M3): what a data_out action may send
    ("action-field-valid", m(min_catalogue=4, ui=ui(poll=V1), actions=[DATA_OUT(["goal"])]), [], "an exportable field"),
    ("action-field-not-exportable", m(min_catalogue=4, ui=ui(poll=V1), memory=MEM(export=False),
                                      actions=[DATA_OUT(["goal"])]), ["SUI-04.fields"], "export: false never leaves"),
    ("action-field-health", m(min_catalogue=4, ui=ui(poll=V1), memory=MEM(sensitivity="health"),
                              actions=[DATA_OUT(["goal"])]), ["SUI-04.fields"], "a health field never leaves"),
    ("money-action-personal-field", m(**MONEY, min_catalogue=4, ui=ui(poll=V1), memory=MEM(sensitivity="personal"),
                                      actions=[DATA_OUT(["goal"])]), ["SCA-08.typed_only"],
     "a money agent sends only normal-sensitivity fields"),
    ("money-action-normal-field", m(**MONEY, min_catalogue=4, ui=ui(poll=V1), actions=[DATA_OUT(["goal"])]), [],
     "a normal field is fine"),
]


def _rules(errors: list[str]) -> list[str]:
    return sorted({re.match(r"^\[([^\]]+)\]", e).group(1) for e in errors})


def bundle_doc(manifest: dict) -> dict:
    return {"files": {}, "format": BUNDLE_FORMAT, "manifest": manifest}


def bundle_bytes(doc: dict) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def got_rules(doc: dict) -> list[str]:
    try:
        load_bundle(bundle_bytes(doc))
        return []
    except pkgmod.PackageError as e:
        return _rules(e.errors)


def superseded() -> tuple[str, ...]:
    """Revision 2 case names a later revision changed on purpose (frozen here byte for byte; the later file says so in
    its `supersedes`). A reader of the current revision skips exactly these, by name, never silently."""
    from .schema_rev3_vectors import SUPERSEDES
    return SUPERSEDES


def cases() -> list[dict]:
    """The revision 2 file, frozen: written as it was tagged (`schema-rev2`); expectations are checked against
    package.py for every case except `superseded()`."""
    out, names = [], set()
    skip = superseded()
    for name, manifest, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate schema vector {name}")
        names.add(name)
        doc = bundle_doc(manifest)
        got = sorted(want) if name in skip else got_rules(doc)
        if got != sorted(want):
            raise AssertionError(f"schema vector {name}: package.py gives {got}, the vector says {sorted(want)}")
        out.append({"name": name, "bundle": doc, "expect": {"rules": sorted(want)}, "why": why})
    return out
