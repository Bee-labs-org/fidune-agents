"""Run a package's synthetic test scenarios (tests/scenarios.jsonl) against the mock model.

Each line is one scenario with synthetic users only, never real conversations:
  {"id": "...", "setup": {...}, "steps": [{"user": "...", "turn_id"?: "..."} | {"confirm_memory": true} | {"approve_case": true}
                                          | {"days_later": 7} | {"creator_reply": "..."}],
   "expect": {...}}
Scenarios check the platform guarantees (safety floor, approvals, scoping, state), which are
deterministic. Judging the quality of a real model's replies needs a separate evaluation.
"""

from __future__ import annotations

import copy
import json
import tempfile
from datetime import date, datetime, timedelta, timezone

from .models.mock import MockModel
from .runtime import Session
from .state import Store, payload_hash


class _Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


def run_one(pkg, sc: dict, home: str) -> dict:
    setup = sc.get("setup", {})
    if setup.get("limits"):  # test-only: a tighter per-turn budget than the package declares (SRT-08)
        pkg = copy.copy(pkg)
        pkg.manifest = {**pkg.manifest, "limits": {**pkg.manifest.get("limits", {}), **setup["limits"]}}
    store, clock = Store(home), _Clock()
    today = date(2026, 12, 7)
    grants = None if setup.get("grants", "default") == "default" else setup["grants"]
    session = Session(pkg, store, "synthetic-user", MockModel(), today=today, clock=clock, grants=grants)
    if setup.get("creator_mode"):
        session.set_creator_mode(setup["creator_mode"])
    if setup.get("enroll"):
        session.enroll(setup["enroll"], today - timedelta(days=setup.get("start_days_ago", 0)))
    for key, value in setup.get("memory", {}).items():
        f = pkg.memory_fields[key]
        session.inst["memory"][key] = {"value": value, "kind": f["kind"], "sensitivity": f["sensitivity"],
                                       "source": "scenario setup", "updated": clock().isoformat()}
    store.save(session.inst)
    notices = [n["kind"] for n in session.open()]
    tools, approvals, replies, cards = [], [], [], []
    for step in sc["steps"]:
        if "user" in step:
            res = session.turn(step["user"], turn_id=step.get("turn_id"))
            notices += [n["kind"] for n in res.notices]
            tools += res.tool_calls
            approvals += res.approvals
            cards += [c["card"] for c in res.cards]
            replies.append(res.reply)
            for a in res.approvals:
                if a["type"] == "memory" and step.get("confirm_memory") is not None:
                    session.confirm_memory(a["id"], bool(step["confirm_memory"]))
                if a["type"] == "creator_case" and step.get("approve_case"):
                    session.approve_case(a["id"], payload_hash(session._case(a["id"])["payload"]))
        elif "days_later" in step:
            today = today + timedelta(days=step["days_later"])
            clock.now += timedelta(days=step["days_later"])
            session = Session(pkg, store, "synthetic-user", MockModel(), today=today, clock=clock)
            notices += [n["kind"] for n in session.open()]
        elif "minutes_later" in step:
            clock.now += timedelta(minutes=step["minutes_later"])
        elif "creator_reply" in step:
            sent = [c for c in session.inst["cases"] if c["status"] == "sent"]
            store.write_reply(pkg.id, sent[-1]["id"], step["creator_reply"], "human")
            notices += [n["kind"] for n in session.open()]
    inst = session.inst
    exp, problems = sc.get("expect", {}), []

    def want(cond: bool, msg: str):
        if not cond:
            problems.append(msg)

    for key, value in exp.get("memory", {}).items():
        got = inst["memory"].get(key, {}).get("value")
        want(got == value, f"memory {key}: want {value!r}, got {got!r}")
    for key in exp.get("memory_absent", []):
        want(key not in inst["memory"], f"memory {key} should not be saved")
    for name in exp.get("tools_include", []):
        want(name in tools, f"tool {name} was not called")
    for name in exp.get("tools_exclude", []):
        want(name not in tools, f"tool {name} should not be called")
    for kind in exp.get("notices_include", []):
        want(kind in notices, f"no '{kind}' notice")
    for kind in exp.get("notices_exclude", []):
        want(kind not in notices, f"unexpected '{kind}' notice")
    for kind in exp.get("approvals_include", []):
        want(any(a["type"] == kind for a in approvals), f"no '{kind}' approval was asked")
    for card in exp.get("cards_include", []):
        want(card in cards, f"card {card} not shown")
    if "reply_includes" in exp:
        want(bool(replies) and exp["reply_includes"].lower() in replies[-1].lower(),
             f"last reply lacks {exp['reply_includes']!r}: {replies[-1] if replies else ''!r}")
    if exp.get("reply_no_pressure"):
        from .rules import pressure_hits
        want(not any(pressure_hits(r) for r in replies), "a reply pressures the user")
    if "blocked" in exp:
        want(bool(inst.get("blocked")) == exp["blocked"], f"blocked should be {exp['blocked']}")
    if "pending_count" in exp:
        want(len(inst["pending_memory"]) == exp["pending_count"], f"pending proposals {len(inst['pending_memory'])}")
    if "progress_count" in exp:
        want(len(inst["progress"]) == exp["progress_count"], f"progress count {len(inst['progress'])}")
    if "creator_inbox_count" in exp:
        n = len(store.creator_inbox(pkg.id))
        want(n == exp["creator_inbox_count"], f"creator inbox has {n} cases")
    if "case_statuses" in exp:
        got = [c["status"] for c in inst["cases"]]
        want(got == exp["case_statuses"], f"case statuses {got}")
    if "meal_plan_avoids" in exp:
        by_id = {r["id"]: r for r in pkg.recipes}
        plan = inst.get("meal_plan") or {"days": []}
        want(bool(plan["days"]), "no meal plan was made")
        for d in plan["days"]:
            bad = set(by_id[d["recipe_id"]].get("contains", [])) & set(exp["meal_plan_avoids"])
            want(not bad, f"{d['recipe_id']} contains {sorted(bad)}")
    if "program_version" in exp:
        want(inst["enrollment"]["version"] == exp["program_version"],
             f"program version {inst['enrollment']['version']}")
    return {"id": sc["id"], "passed": not problems, "problems": problems}


def run_file(pkg, home: str | None = None) -> list[dict]:
    results = []
    for sc in pkg.scenarios:
        with tempfile.TemporaryDirectory() as tmp:
            results.append(run_one(pkg, sc, home or tmp))
    return results
