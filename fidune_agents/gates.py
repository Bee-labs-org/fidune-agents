"""Review gates (spec/review-gates.json, `fidune.review-gates.v1`): what `submit` refuses until a person opens a gate by
a reviewed change to that file (plan 20261219-2126 phases 11 and 17). Pure functions, so the plane's submit/hosted gate
can port them against spec/vectors/review-gates-v1.json (review_gate_vectors.py).

    gates = parse(text)            # None when the file is missing or malformed: every gate is then closed
    problems(manifest, gates)      # [(rule id, message)], in submit's order

Every gate fails closed: only the JSON value `true` opens it. A category not listed in `gates` is open, except the
categories in CLOSED_UNLESS_TRUE.
"""

from __future__ import annotations

import json

CLOSED_UNLESS_TRUE = ("money",)   # categories that stay closed unless the gate file says exactly true
TOOLS = ("booking", "drops", "challenges", "events", "files", "reminders")
FEATURES = ("course", "jobs")      # schema revision 3 fields whose app and device parts ship later (review 2026-12-20)
NESTED = ("tools", "features", "credit_actions")


def parse(text) -> dict | None:
    """The `gates` object of the file's text, or None (missing, not JSON, not an object, `gates` not an object)."""
    if not isinstance(text, str):
        return None
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    gates = doc.get("gates") if isinstance(doc, dict) else None
    return gates if isinstance(gates, dict) else None


def category_open(gates: dict | None, category: str) -> bool:
    if gates is None:
        return category not in CLOSED_UNLESS_TRUE
    if category in NESTED:
        return True   # never a category; a manifest's category enum cannot name these keys
    if category in CLOSED_UNLESS_TRUE or category in gates:
        return gates.get(category) is True
    return True


def _nested_open(gates: dict | None, group: str, key: str) -> bool:
    inner = (gates or {}).get(group)
    return isinstance(inner, dict) and inner.get(key) is True


def tool_open(gates: dict | None, tool: str) -> bool:
    return _nested_open(gates, "tools", tool)


def feature_open(gates: dict | None, feature: str) -> bool:
    return _nested_open(gates, "features", feature)


def credit_actions_open(gates: dict | None) -> bool:
    return (gates or {}).get("credit_actions") is True


def problems(manifest: dict, gates: dict | None) -> list[tuple[str, str]]:
    """What the gates refuse in a manifest, in this order: spend actions, the category, each tool (manifest order),
    challenges without experiences, then content.course and jobs."""
    out: list[tuple[str, str]] = []
    for act in manifest.get("actions", []) or []:
        if act.get("kind") == "spend" and not credit_actions_open(gates):
            out.append(("SUI-04.spend", f"action '{act['name']}' spends credits: no spend action is submitted before "
                        "credits ship (W4-06)"))
    category = manifest.get("category")
    if category and not category_open(gates, category):
        out.append(("SCA-08.gate", f"category '{category}' is not submitted until its review gate opens "
                    "(spec/review-gates.json)"))
    tools = manifest.get("tools", {}) or {}
    for tool in tools:
        if not tool_open(gates, tool):
            out.append(("STL-01.reserved", f"tool '{tool}' is reserved: no tool is submitted before it ships (W4-04)"))
    if "challenges" in tools and not (tools["challenges"] or {}).get("experiences"):
        out.append(("STL-08.link", "tools.challenges names no experience: an agent's challenges open the creator's "
                    "Space daily_challenge experiences (tools.challenges.experiences)"))
    if "course" in (manifest.get("content", {}) or {}) and not feature_open(gates, "course"):
        out.append(("STL-10.gate", "content.course is not submitted until its review gate opens (spec/review-gates.json "
                    "features.course: the app's lesson and course views ship first)"))
    if manifest.get("jobs") and not feature_open(gates, "jobs"):
        out.append(("SRT-19.gate", "jobs are not submitted until their review gate opens (spec/review-gates.json "
                    "features.jobs: the device's weekly-plan job ships first)"))
    return out
