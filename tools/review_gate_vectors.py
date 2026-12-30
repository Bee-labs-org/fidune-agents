"""Review gate vectors (plan 20261219-2126 phase 17, review 2026-12-20): spec/vectors/review-gates-v1.json.

    fidune.review-gates-vectors.v1: every case is {name, gates_text, manifest, expect: {rules: [rule id, ...]}, why}
    `gates_text` is the text of spec/review-gates.json (null = the file is missing); `manifest` holds only the fields
    the gates read (category, actions, tools, content, jobs). gates.problems(manifest, gates.parse(gates_text)) must
    give exactly the rule IDs in `expect.rules`, in that order.

The plane's submit and hosted gates port gates.py against this file (cloud ph21/ph22, D-5). Expectations are written by
hand; `cases()` raises if gates.py disagrees.
"""

from __future__ import annotations

import json
from pathlib import Path

from fidune_agents import gates

FORMAT = "fidune.review-gates-vectors.v1"
SHIPPED = (Path(__file__).resolve().parent.parent / "spec" / "review-gates.json").read_text(encoding="utf-8")


def G(**gates_) -> str:
    return json.dumps({"format": "fidune.review-gates.v1", "gates": gates_}, sort_keys=True)


SPEND = [{"name": "unlock_more", "kind": "spend", "callers": ["drop"], "approval": "always", "price_ref": "drop.unlock"}]
DATA_OUT = [{"name": "send_goal", "kind": "data_out", "callers": ["poll"], "approval": "always"}]
CH = {"challenges": {"max_days": 30, "experiences": ["beelabs.daily-walk"]}}
COURSE = {"course": {"modules": [{"title": "A", "lessons": ["one"]}], "lessons": [{"id": "one", "title": "One", "body_md": "x"}]}}
JOBS = [{"name": "weekly_plan", "kind": "weekly_plan", "day": 0, "step": "program", "uses": ["program.read"]}]
# Every gate closed, written out: the order case keeps covering every rule now that the shipped file opens the course.
ALL_CLOSED = G(money=False, credit_actions=False, features={"course": False, "jobs": False},
               tools={t: False for t in gates.TOOLS})
ALL_OPEN = G(money=True, credit_actions=True, features={"course": True, "jobs": True},
             tools={t: True for t in gates.TOOLS})

# (name, gates_text, manifest, expected rule ids in order, why)
CASES = [
    ("shipped-plain-agent", SHIPPED, {"category": "fitness"}, [], "nothing gated"),
    ("shipped-money", SHIPPED, {"category": "money"}, ["SCA-08.gate"], "money is closed"),
    ("shipped-spend", SHIPPED, {"category": "other", "actions": SPEND}, ["SUI-04.spend"], "credit_actions is closed"),
    ("shipped-data-out", SHIPPED, {"category": "other", "actions": DATA_OUT}, [], "only spend is gated"),
] + [
    (f"shipped-tool-{t}", SHIPPED, {"category": "other", "tools": {t: {}}},
     ["STL-01.reserved"] + (["STL-08.link"] if t == "challenges" else []), "every tool but booking is closed")
    for t in gates.TOOLS if t != "booking"
] + [
    ("shipped-tool-booking", SHIPPED, {"category": "other", "tools": {"booking": {}}}, [],
     "tools.booking is open (2026-12-22, Dat's demo; D-115)"),
    ("shipped-booking-and-drops", SHIPPED, {"category": "other", "tools": {"booking": {}, "drops": {}}}, ["STL-01.reserved"],
     "booking open, drops still closed"),
    ("closed-booking", ALL_CLOSED, {"category": "other", "tools": {"booking": {}}}, ["STL-01.reserved"],
     "tools.booking false refuses booking"),
] + [
    ("shipped-course", SHIPPED, {"category": "learning", "content": COURSE}, [],
     "features.course is open (2026-12-22: app phase 23 course views shipped; D-115)"),
    ("shipped-course-and-jobs", SHIPPED, {"category": "fitness", "content": COURSE, "jobs": JOBS}, ["SRT-19.gate"],
     "the course is open, jobs stay closed"),
    ("closed-course", ALL_CLOSED, {"category": "learning", "content": COURSE}, ["STL-10.gate"],
     "features.course false refuses a course"),
    ("shipped-jobs", SHIPPED, {"category": "fitness", "jobs": JOBS}, ["SRT-19.gate"], "features.jobs is closed"),
    ("shipped-empty-jobs", SHIPPED, {"category": "fitness", "jobs": []}, [], "an empty jobs list declares nothing"),
    ("shipped-media-only", SHIPPED, {"category": "other", "content": {"media": []}}, [], "content without a course"),
    ("everything-closed-order", ALL_CLOSED, {"category": "money", "actions": SPEND, "tools": {"files": {}, "challenges": {}},
                                          "content": COURSE, "jobs": JOBS},
     ["SUI-04.spend", "SCA-08.gate", "STL-01.reserved", "STL-01.reserved", "STL-08.link", "STL-10.gate", "SRT-19.gate"],
     "the order: spend, category, tools in manifest order, challenge link, course, jobs"),
    ("all-open", ALL_OPEN, {"category": "money", "actions": SPEND, "tools": {**CH, "booking": {}}, "content": COURSE,
                            "jobs": JOBS}, [], "every gate open"),
    ("all-open-challenges-without-experiences", ALL_OPEN, {"category": "other", "tools": {"challenges": {"max_days": 3}}},
     ["STL-08.link"], "an open gate still needs the experience link"),
    ("booking-open-only", G(tools={"booking": True}), {"category": "other", "tools": {"booking": {}, "files": {}}},
     ["STL-01.reserved"], "a gate opens only its own tool"),
    ("tool-string-true", G(tools={"booking": "true"}), {"category": "other", "tools": {"booking": {}}},
     ["STL-01.reserved"], "only the JSON value true opens"),
    ("tool-one", G(tools={"booking": 1}), {"category": "other", "tools": {"booking": {}}}, ["STL-01.reserved"],
     "1 is not true"),
    ("tools-as-list", G(tools=["booking"]), {"category": "other", "tools": {"booking": {}}}, ["STL-01.reserved"],
     "tools is an object"),
    ("tool-flat-key", G(booking=True), {"category": "other", "tools": {"booking": {}}}, ["STL-01.reserved"],
     "a tool opens only under tools"),
    ("credit-actions-open", G(credit_actions=True), {"category": "other", "actions": SPEND}, [], "W4-06"),
    ("credit-actions-string", G(credit_actions="true"), {"category": "other", "actions": SPEND}, ["SUI-04.spend"],
     "only true"),
    ("course-open-jobs-closed", G(features={"course": True}), {"category": "fitness", "content": COURSE, "jobs": JOBS},
     ["SRT-19.gate"], "each feature opens alone"),
    ("features-as-list", G(features=["course", "jobs"]), {"category": "fitness", "content": COURSE, "jobs": JOBS},
     ["STL-10.gate", "SRT-19.gate"], "features is an object"),
    ("money-open", G(money=True), {"category": "money"}, [], "the money gate opened by a reviewed change"),
    ("money-missing-key", G(), {"category": "money"}, ["SCA-08.gate"], "money stays closed unless true"),
    ("other-category-listed-closed", G(companion=False), {"category": "companion"}, ["SCA-08.gate"],
     "a listed category is closed unless true"),
    ("other-category-not-listed", G(), {"category": "companion"}, [], "an unlisted category is open"),
    ("file-missing", None, {"category": "money", "tools": {"booking": {}}, "actions": SPEND},
     ["SUI-04.spend", "SCA-08.gate", "STL-01.reserved"], "a missing file closes every gate"),
    ("file-missing-plain-agent", None, {"category": "fitness"}, [], "categories other than money stay open"),
    ("file-not-json", "{not json", {"category": "money", "content": COURSE}, ["SCA-08.gate", "STL-10.gate"],
     "malformed closes every gate"),
    ("gates-not-an-object", json.dumps({"gates": []}), {"category": "other", "jobs": JOBS}, ["SRT-19.gate"],
     "gates is an object"),
    ("file-not-an-object", "[]", {"category": "money"}, ["SCA-08.gate"], "the file is an object"),
]


def cases() -> list[dict]:
    out, names = [], set()
    for name, text, manifest, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate review gate vector {name}")
        names.add(name)
        got = [r for r, _ in gates.problems(manifest, gates.parse(text))]
        if got != want:
            raise AssertionError(f"review gate vector {name}: gates.py gives {got}, the vector says {want}")
        out.append({"name": name, "gates_text": text, "manifest": manifest, "expect": {"rules": want}, "why": why})
    return out
