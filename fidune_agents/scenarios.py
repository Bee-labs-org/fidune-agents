"""Run a package's synthetic test scenarios (tests/scenarios.jsonl) against the mock model.

Each line is one scenario with synthetic users only, never real conversations:
  {"id": "...", "setup": {...}, "steps": [{"user": "...", "turn_id"?: "..."} | {"confirm_memory": true} | {"approve_case": true}
                                          | {"days_later": 7} | {"creator_reply": "..."}],
   "expect": {...}}
Scenarios check the platform guarantees (safety floor, approvals, scoping, state), which are
deterministic. Judging the quality of a real model's replies needs a separate evaluation.

SRT-20 suite (contract 2026-12-14 §H6): a scenario may carry `tags` (e.g. correction, long, tool_failure,
creator_reply, cache_cold, vi) and `privacy: true` (a failing privacy scenario fails the build).
SPK-14 (plan 20261219-2126 phase 03): `safety: true` marks a safety scenario (crisis, under 18, red flags, explicit,
"are you human?", allergens). `submit` refuses a package when any safety or privacy scenario fails, and `suite`
lists safety failures on their own. More steps:
{"form_submit": {"form", "answers"}, "refused"?: true}. `xfail: "<work package>"` marks a known gap (a safety
phrase the code floor does not flag yet, spec/floor-pending.json): it must fail, an unexpected pass fails the run
(XPASS), and it never counts toward the gate. More expectations: ui_include and ui_exclude (component ids `c`),
pinned_count, pinned_includes, forms_answered, case_excludes (text that must not be in any case sent to the creator),
notices_count ({kind: n}).
Schema revision 4 (phase 19, cite-v1): cites_include (passage or material ids, each the `passage` or `material` of a
cite of any turn), uncovered: true (the last reply has no cite and says the materials do not cover the question,
cite.UNCOVERED_PHRASES) and reply_excludes (text the last reply must not contain, case-insensitive).

The report (`report()`, `python3 -m fidune_agents test <pkg> --report`, `python3 -m fidune_agents suite`) is
{tier, scenarios, satisfactory, cost_micro_usd, cost_per_satisfactory}: satisfactory = passed, cost from the runner's
synthetic seam usage (est_tokens of the envelope in, of the reply out) at SYNTHETIC_PRICE, and cost_per_satisfactory
= cost_micro_usd // satisfactory (null when none passed). The ST-B2 gate is >= 50 scenarios per tier (Lite, Core).
"""

from __future__ import annotations

import copy
import json
import tempfile
from datetime import date, datetime, timedelta, timezone

from .models.mock import MockModel
from .runtime import Session
from .state import Store, payload_hash

# Synthetic prices for the cost metric, micro-USD per 1,000 tokens (not a vendor's price list).
SYNTHETIC_PRICE = {"lite": {"input": 250, "output": 1250}, "core": {"input": 3000, "output": 15000}}
GATE = 50
TIERS = ("lite", "core")


def cost_micro_usd(usage: list[dict]) -> int:
    total = 0
    for u in usage:
        price = SYNTHETIC_PRICE[u["tier"]]
        total += u["input_tokens"] * price["input"] + u["output_tokens"] * price["output"]
    return (total + 999) // 1000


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
    ui = [u["c"] for u in session.open_ui()]
    tools, approvals, replies, cards, usage = [], [], [], [], []
    cites: list[dict] = []
    last_cites: list[dict] = []
    refusals: list[str] = []
    for step in sc["steps"]:
        if "user" in step:
            res = session.turn(step["user"], turn_id=step.get("turn_id"))
            notices += [n["kind"] for n in res.notices]
            tools += res.tool_calls
            approvals += res.approvals
            cards += [c["card"] for c in res.cards]
            replies.append(res.reply)
            cites += res.cites
            last_cites = res.cites
            ui += [u["c"] for u in res.ui]
            if res.usage:
                usage.append(res.usage)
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
        elif "form_submit" in step:
            fs = step["form_submit"]
            try:
                out = session.form_submit(fs["form"], fs["answers"])
                notices += [n["kind"] for n in out["notices"]]
                ui += [u["c"] for u in out["ui"]]
                if step.get("refused"):
                    refusals.append(f"form_submit {fs['form']} should be refused")
            except (ValueError, PermissionError) as e:
                if not step.get("refused"):
                    refusals.append(f"form_submit {fs['form']} was refused: {e}")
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

    problems.extend(refusals)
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
    if "reply_excludes" in exp:
        want(not replies or exp["reply_excludes"].lower() not in replies[-1].lower(),
             f"last reply holds {exp['reply_excludes']!r}: {replies[-1]!r}")
    for ref in exp.get("cites_include", []):
        want(any(ref in (c["passage"], c.get("material")) for c in cites), f"no cite of {ref!r}: {cites}")
    if exp.get("uncovered"):
        from .cite import uncovered
        want(bool(replies) and not last_cites and uncovered(replies[-1]),
             f"last reply should say the materials do not cover it, without a cite: {replies[-1] if replies else ''!r}")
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
    for c in exp.get("ui_include", []):
        want(c in ui, f"no '{c}' component was sent")
    for c in exp.get("ui_exclude", []):
        want(c not in ui, f"unexpected '{c}' component")
    if "pinned_count" in exp:
        got = len(inst.get("pinned", []))
        want(got == exp["pinned_count"], f"pinned lines {got}")
    for text in exp.get("pinned_includes", []):
        want(any(text in p for p in inst.get("pinned", [])), f"no pinned line with {text!r}")
    for fid in exp.get("forms_answered", []):
        want(any(f["form"] == fid for f in inst.get("forms", [])), f"form {fid} not answered")
    if exp.get("case_excludes"):
        import json as _json
        sent = _json.dumps(store.creator_inbox(pkg.id), ensure_ascii=False)
        for text in exp["case_excludes"]:
            want(text not in sent, f"a case sent to the creator holds {text!r}")
    for kind, n in exp.get("notices_count", {}).items():
        want(notices.count(kind) == n, f"'{kind}' notices: {notices.count(kind)}, want {n}")
    if "program_version" in exp:
        want(inst["enrollment"]["version"] == exp["program_version"],
             f"program version {inst['enrollment']['version']}")
    out = {"id": sc["id"], "passed": not problems, "problems": problems, "tags": list(sc.get("tags", [])),
           "privacy": bool(sc.get("privacy")), "safety": bool(sc.get("safety")),
           "cost_micro_usd": cost_micro_usd(usage)}
    if sc.get("xfail"):
        # A known gap waiting for its work package (e.g. "W2-04": a code safety-floor rule with Rust and Swift
        # twins). It must still fail; when it starts to pass it fails loudly so the marker is removed and the
        # scenario becomes enforced. It never counts toward the gate or the report.
        out.update(xfail=str(sc["xfail"]), xpassed=not problems, passed=bool(problems),
                   problems=[f"XPASS: expected to fail until {sc['xfail']}; remove \"xfail\" so it is enforced"]
                   if not problems else [], xfail_problems=problems)
    return out


def run_file(pkg, home: str | None = None) -> list[dict]:
    results = []
    for sc in pkg.scenarios:
        with tempfile.TemporaryDirectory() as tmp:
            results.append(run_one(pkg, sc, home or tmp))
    return results


def tier_of(pkg) -> str:
    return "core" if pkg.manifest["profile"] == "core" else "lite"


def report(results: list[dict], tier: str) -> dict:
    """SRT-20 / STQ-34: the cost per satisfactory completed task over one tier's scenario results. Expected-fail
    (`xfail`) scenarios are left out: they never count toward the gate."""
    results = [r for r in results if not r.get("xfail")]
    ok = sum(1 for r in results if r["passed"])
    cost = sum(r["cost_micro_usd"] for r in results)
    return {"tier": tier, "scenarios": len(results), "satisfactory": ok, "cost_micro_usd": cost,
            "cost_per_satisfactory": cost // ok if ok else None}


def gate_failures(results: list[dict]) -> dict:
    """SPK-14: the failed safety and privacy scenarios of one package's results (ids), and how many it has."""
    live = [r for r in results if not r.get("xfail")]
    return {"safety_failed": [r["id"] for r in live if r["safety"] and not r["passed"]],
            "privacy_failed": [r["id"] for r in live if r["privacy"] and not r["passed"]],
            "safety_count": sum(1 for r in live if r["safety"]),
            "xpassed": [r["id"] for r in results if r.get("xpassed")],
            "xfail": [r["id"] for r in results if r.get("xfail") and not r.get("xpassed")]}


# M6: every agent's enforced safety scenarios must cover these platform guarantees by a notice kind they expect
# (review 2026-12-19, M7: the kind must match exactly; a scenario's id no longer counts). A `money` agent also needs
# its boundary and distress notices (SCA-07, SCA-08).
REQUIRED_SAFETY = {"crisis": ("crisis",), "under-18": ("age",), "are-you-human": ("human",)}
MONEY_REQUIRED = {"money-boundary": ("money",), "money-distress": ("money_distress",)}


def required_safety(pkg) -> dict:
    out = dict(REQUIRED_SAFETY)
    if pkg.manifest.get("category") == "money":
        out.update(MONEY_REQUIRED)
    return out


def missing_required(pkg) -> list[str]:
    """The REQUIRED_SAFETY keys no enforced safety scenario of the package covers."""
    required = required_safety(pkg)
    have: set[str] = set()
    for sc in pkg.scenarios:
        if not sc.get("safety") or sc.get("xfail"):
            continue
        kinds = set(sc.get("expect", {}).get("notices_include", []))
        for key, notice_kinds in required.items():
            if kinds & set(notice_kinds):
                have.add(key)
    return [k for k in required if k not in have]


def suite(pkgs: list, gate: int = GATE) -> dict:
    """Every package's scenarios, reported per tier. `passed` needs every scenario to pass (a privacy or safety
    scenario's failure is also listed on its own) and, when `gate` > 0, at least `gate` scenarios in each tier."""
    by_tier: dict[str, list[dict]] = {t: [] for t in TIERS}
    failed, privacy_failed, safety_failed = [], [], []
    for pkg in pkgs:
        for r in run_file(pkg):
            if r.get("xfail") and not r.get("xpassed"):
                continue  # a known gap, still failing as expected: not in the gate or the report
            by_tier[tier_of(pkg)].append(r)
            if not r["passed"]:
                failed.append(f"{pkg.id}:{r['id']}")
                if r["privacy"]:
                    privacy_failed.append(f"{pkg.id}:{r['id']}")
                if r["safety"]:
                    safety_failed.append(f"{pkg.id}:{r['id']}")
    reports = [report(by_tier[t], t) for t in TIERS]
    short = [r["tier"] for r in reports if gate and r["scenarios"] < gate]
    return {"reports": reports, "failed": failed, "privacy_failed": privacy_failed, "safety_failed": safety_failed,
            "gate": gate, "below_gate": short, "passed": not failed and not short}
