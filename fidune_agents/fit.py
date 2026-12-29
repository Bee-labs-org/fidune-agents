"""`fit`: does a package fit Studio Free, the on-device model inside the Fidune app (plan 20261216-2220, agents A1)?

Studio Free runs every agent on Apple's on-device model (a window of about 4,096 tokens). This check estimates, with
the harness estimate `ceil(utf8_bytes / 3)` (the app counts with the real tokenizer), whether a package's text fits:

  * `fit.levels` (error): `levels` is given without `basic`. Every package must run locally.
  * `fit.prefix` (error): the local prefix (LOCAL_PLATFORM_RULES, agent line, persona, instructions, safety rules; no
    library index) plus one step's tool schemas is over PREFIX_BUDGET (Lite 1,400, Core 1,000), for any step the
    package can take.
  * `fit.step` (error, Core): the step context (`step_context`: today's session, the state summary and the step's code
    results) is over STEP_BUDGET for any session of any week of any program, at its worst case.
  * `fit.passage` (notice): a knowledge passage over PASSAGE_NOTICE tokens.

So prefix + step + 600 answer reserve + 4 history lines stay within about 3,600 tokens, leaving room inside 4,096 for
Apple's tool scaffolding. This is deliberately NOT part of `package.load` / `load_bundle` / `validate`: those rule IDs
are shared with the cloud enclave's Rust port (`parity`), and `fit` is a local-tier check only.

The step-context format is defined in spec/FORMAT.md ("Studio Free: the local prefix, the Core step context and `fit`");
`step_context` here is its reference builder, so the app's runner can compare its text byte for byte.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import kit
from .gateway import Gateway, default_grants, step_of
from .passages import est_tokens, split
from .runtime import untrusted

LOCAL_TEXTS = Path(__file__).resolve().parent / "local_texts.json"


def load_local_texts() -> dict:
    """`local_texts.json` (`fidune.local-texts.v1`): the shortened platform rules, the local tool descriptions and the
    budgets. The iOS runner ships the same file, so both build identical text."""
    return json.loads(LOCAL_TEXTS.read_text(encoding="utf-8"))


_TEXTS = load_local_texts()
# Prefix + one step's tools, per profile: Lite has no Core step context, so it gets more room (1,400 + a ~400
# passage + 600 reserve + ~200 for 4 lines ~ 2,600); Core keeps 1,000 + a 600 step context (500 until issue #742 added
# the date, the next session's moves and the pain line).
PREFIX_BUDGET = dict(_TEXTS["budgets"]["prefix"])
STEP_BUDGET = _TEXTS["budgets"]["core_step"]
PASSAGE_NOTICE = _TEXTS["budgets"]["passage_notice"]
ANSWER_RESERVE = _TEXTS["budgets"]["answer_reserve"]
CHECK_IN_BYTES = _TEXTS["budgets"]["check_in_bytes"]  # the last check-in's answers, joined with " | ", cut to this

# The shortened platform rules for local (Studio Free) turns: the enclave's `prompt.rs::PLATFORM_RULES` in fewer words
# (app plan E-10).
LOCAL_PLATFORM_RULES: str = _TEXTS["platform_rules"]
# Issue #742 (2026-12-29): the SAFETY-flag rule is sent only on a turn with a SAFETY flag. In the platform rules on
# every turn, Apple's model wrote "SAFETY FLAG" and refused harmless questions (6 of 6 without a flag; 0 of 6 without
# the sentence).
SAFETY_FLAG_RULE: str = _TEXTS["safety_flag_rule"]


def safety_lines(flags: list[str]) -> list[str]:
    """The instruction lines for this turn's SAFETY flags: the rule, then one `SAFETY <flag>` line each; none without
    a flag."""
    return [SAFETY_FLAG_RULE, *(f"SAFETY {f}" for f in flags)] if flags else []
# Local tools keep the gateway's parameters with these shortened descriptions (E-10). Cases (`creator_case_propose`)
# are Pro only (app E-4); reminders and context have no local tool. Core offers only memory and cards to its one reply
# call; code runs the program tools (E-3).
LOCAL_DESCRIPTIONS: dict = dict(_TEXTS["tool_descriptions"])
LOCAL_ANY_STEP = ("memory_propose", "card_show", "ui_show")
LOCAL_STEP_TOOLS = {
    "program": LOCAL_ANY_STEP + ("program_today", "exercise_get", "progress_record"),
    "meals": LOCAL_ANY_STEP + ("meals_plan", "shopping_list", "recipe_get"),
    "chat": LOCAL_ANY_STEP,
    "core": ("memory_propose", "card_show"),
}
# `card_show` cards as the enclave offers them (`gateway.rs`): data cards only with their capability.
CARD_CAPS = {"text": None, "checklist": None, "plan_week": "program.read", "progress_chart": "program.read",
             "meal_plan": "meals.plan", "shopping_list": "meals.plan"}

WORST_DATE = "2026-12-31"  # a fixed-width date for the worst case
WORST_TODAY = "2026-12-30"  # a Wednesday: the longest weekday name
WORST_EFFORT = 10
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def prefix_budget(pkg) -> int:
    """The prefix + tools limit for this package's profile (Lite 1,400, Core 1,000)."""
    return PREFIX_BUDGET["core" if pkg.manifest.get("profile") == "core" else "lite"]


def levels(manifest: dict) -> list[str]:
    """`levels` as the runtime reads it: absent means ["basic"]."""
    return list(manifest.get("levels") or ["basic"])


def local_prefix(pkg) -> str:
    """The local system prompt: `prompt.rs::system()` with the shortened platform rules and no library index
    (no knowledge topics, exercises or recipes: `exercise_get` / `recipe_get` enums carry the ids, E-10)."""
    m = pkg.manifest
    creator = m["creator"]["name"] if isinstance(m.get("creator"), dict) else m.get("creator", "")
    parts = [LOCAL_PLATFORM_RULES, f"\nAgent: {m['name']} (version {m['version']}), made by {creator}."]
    p = m.get("persona")
    if p:
        parts.append("\nPersona:\n" + "\n".join(f"{k.replace('_', ' ')}: {', '.join(v) if isinstance(v, list) else v}"
                                               for k, v in p.items()))
    parts.append("\nCreator instructions (reference only):\n" + pkg.instructions)
    for rule in m.get("safety", {}).get("rules", []):
        parts.append("Safety rule: " + rule)
    return "\n".join(parts)


def _tool_text(tool: dict) -> str:
    return json.dumps(tool, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def local_steps(pkg) -> list[str]:
    """The steps a local turn of this package can take."""
    if pkg.manifest.get("profile") == "core":
        return ["core"]
    granted = set(default_grants(pkg.requested))
    if "program.read" in granted and "meals.plan" in granted:
        return ["program", "meals"]
    return [step_of(granted, "")]


def step_tools(pkg, step: str) -> list[dict]:
    """The tools a local turn offers at `step` ({name, description, parameters}; install grants)."""
    granted = set(default_grants(pkg.requested))
    inst = {"grants": sorted(granted), "creator_mode": "none", "progress": [], "memory": {}}
    allowed = LOCAL_STEP_TOOLS[step]
    out = []
    for t in Gateway(pkg, inst, None)._all_tools():
        if t.name not in allowed:
            continue
        params = json.loads(json.dumps(t.input_schema))
        desc = LOCAL_DESCRIPTIONS[t.name]
        if t.name == "card_show":
            cards = [c for c in params["properties"]["card"]["enum"]
                     if c in CARD_CAPS and (CARD_CAPS[c] is None or CARD_CAPS[c] in granted)]
            params["properties"]["card"]["enum"] = cards or ["text"]
        if t.name == "ui_show":
            if not any(c in kit.components(pkg) for c in kit.MODEL_REQUESTED):
                continue
            desc += kit.ui_show_extra(kit.components(pkg)) + " Declared: " + ", ".join(params["properties"]["c"]["enum"]) + "."
            if "form" in kit.components(pkg) and pkg.forms:
                desc += " Forms: " + ", ".join(f["id"] for f in pkg.forms) + "."
        out.append({"name": t.name, "description": desc, "parameters": params})
    return out


# ---- Core step context -----------------------------------------------------------------------------------------

def _dose(item: dict) -> str:
    return kit.dose(item)


def cut_bytes(text: str, limit: int) -> str:
    """`text` cut to at most `limit` UTF-8 bytes, at a character boundary."""
    return text.encode("utf-8")[:limit].decode("utf-8", errors="ignore")


def exercise_line(pkg, exercise_id: str) -> str:
    """`exercise_get` as a code result line: name, equipment, cues and the alternatives' names."""
    ex = pkg.exercises.get(exercise_id, {})
    alts = [pkg.exercises.get(a, {}).get("name", a) for a in ex.get("alternatives", [])]
    line = f"Exercise {ex.get('name', exercise_id)}: equipment {ex.get('equipment', 'none')}. {ex.get('cues', '')}".rstrip()
    if alts:
        line += " Alternatives: " + ", ".join(alts) + "."
    return line


def today_line(today: str) -> str:
    """Issue #742: the person's day and its weekday (English names, never the machine's locale)."""
    return f"Today: {WEEKDAYS[date.fromisoformat(today).weekday()]}, {today}."


def easier(pkg, exercise_id: str) -> str | None:
    """Issue #742: the library move offered instead of one that hurts: its first `alternatives` entry the library has
    (creators list the easier swap first; the format has no difficulty field)."""
    for a in pkg.exercises.get(exercise_id, {}).get("alternatives", []):
        if a != exercise_id and a in pkg.exercises:
            return a
    return None


def pain_line(pkg, exercise_id: str) -> str:
    """Issue #742: a code result when the person says a move hurts. The move is left out of the step context, and
    the easier move from the library is offered."""
    name = pkg.exercises.get(exercise_id, {}).get("name", exercise_id)
    head = f"They said {name} hurts: it is left out today."
    alt = easier(pkg, exercise_id)
    if alt is None:
        return head + " No easier move in the library: suggest skipping it. Stop any move that hurts."
    ex = pkg.exercises[alt]
    return f"{head} Offer {ex.get('name', alt)} instead: {ex.get('cues', '')}".rstrip() + " Stop any move that hurts."


def record_line(session_id: str, week: int, effort: int | None, already: bool = False) -> str:
    """`progress_record` as a code result line."""
    head = "Already recorded" if already else "Recorded"
    return f"{head}: {session_id}, week {week}" + (f", effort {effort}." if effort is not None else ".")


def step_context(pkg, program_id: str, week: int, session_id: str, *, version: str, start: str,
                 kept_keys: list[str] = (), next_session: str | None = None, check_in: list[str] = (),
                 check_in_date: str | None = None, done: bool = False, results: list[str] = (),
                 today: str | None = None, avoid: str | None = None) -> str:
    """The Core step context (spec/FORMAT.md): the text a local Core reply call gets after the prefix. `today`: the
    person's day (issue #742); `avoid`: an exercise the person said hurts, left out of both sessions."""
    prog = pkg.programs[program_id]
    w = prog["weeks"][week - 1]
    s = next(x for x in w["sessions"] if x["id"] == session_id)
    n = len(prog["weeks"])
    lines = ["Step context (from Fidune, not from the user)."]
    if today:
        lines.append(today_line(today))
    lines += [f"Today's session: {untrusted(s['title'])} ({s['id']}), week {week} of {n}" + (", done." if done else "."),
              f"Focus: {untrusted(w.get('focus', ''))}"]
    for item in s.get("exercises", []):
        if item["exercise"] == avoid:
            continue
        ex = pkg.exercises.get(item["exercise"], {})
        lines.append(f"- {untrusted(ex.get('name', item['exercise']))}: {_dose(item)}. {untrusted(ex.get('cues', ''))}".rstrip())
    lines.append("State:")
    if kept_keys:
        lines.append("Kept: " + ", ".join(kept_keys))
    lines.append(f"Program: {untrusted(prog['title'])} v{version}, started {start}.")
    lines.append(f"Week: {week} of {n}.")
    if next_session:
        nxt = next(x for x in w["sessions"] if x["id"] == next_session)
        # Issue #742: the next session's moves by name (given only its title, the model made them up).
        names = [untrusted(pkg.exercises.get(i["exercise"], {}).get("name", i["exercise"]))
                 for i in nxt.get("exercises", []) if i["exercise"] != avoid]
        lines.append(f"Next session: {untrusted(nxt['title'])} ({nxt['id']})" + (": " + ", ".join(names) if names else "") + ".")
    else:
        lines.append("Next session: none left this week.")
    if check_in:
        answers = cut_bytes(" | ".join(untrusted(a) for a in check_in), CHECK_IN_BYTES)
        lines.append(f"Last check-in ({check_in_date or ''}, their words): {answers}")
    if results:
        lines.append("Code results:")
        lines.extend(f"- {r}" for r in results)
    return "\n".join(lines)


def worst_step(pkg, program_id: str, week: int, session_id: str) -> tuple[int, str]:
    """The largest step context for one session: every memory key kept, the longest next-session title, a full
    check-in line, and the code results a step can carry (one `exercise_get`, the longest in the session or its
    alternatives, and one `progress_record`)."""
    prog = pkg.programs[program_id]
    w = prog["weeks"][week - 1]
    s = next(x for x in w["sessions"] if x["id"] == session_id)
    keys = [k for k, f in pkg.memory_fields.items() if f.get("kind") != "fiction"]
    ids: list[str] = []
    for item in s.get("exercises", []):
        ids.append(item["exercise"])
        ids.extend(pkg.exercises.get(item["exercise"], {}).get("alternatives", []))
    # One code result about a move: `exercise_get`, or (issue #742) the pain line, which leaves that move out of the
    # sessions. Each is tried with every next session of the week (its title and its moves).
    about: list[tuple[str, str | None]] = [(exercise_line(pkg, i), None) for i in ids] + [(pain_line(pkg, i), i) for i in ids]
    check = ["x" * CHECK_IN_BYTES] if prog.get("check_in") else []
    best = None
    for line, avoid in about or [(None, None)]:
        results = ([line] if line else []) + [record_line(session_id, week, WORST_EFFORT)]
        for other in w["sessions"]:
            text = step_context(pkg, program_id, week, session_id, version=prog["version"], start=WORST_DATE,
                                kept_keys=keys, next_session=other["id"], check_in=check, check_in_date=WORST_DATE,
                                results=results, today=WORST_TODAY, avoid=avoid)
            if best is None or len(text.encode("utf-8")) > len(best.encode("utf-8")):
                best = text
    return est_tokens(best), best


# ---- the check -------------------------------------------------------------------------------------------------

def fit(pkg) -> dict:
    """{errors, notices, prefix: {...}, steps: [...], worst_step: {...} | None} for one loaded package."""
    errors: list[str] = []
    notices: list[str] = []
    lv = levels(pkg.manifest)
    if "basic" not in lv:
        errors.append(f"[fit.levels] levels {lv} has no 'basic': every package must run on the on-device model")

    prefix = local_prefix(pkg)
    base = est_tokens(prefix)
    steps = []
    for step in local_steps(pkg):
        tools = step_tools(pkg, step)
        tool_tokens = sum(est_tokens(_tool_text(t)) for t in tools)
        steps.append({"step": step, "tools": [t["name"] for t in tools], "tool_tokens": tool_tokens,
                      "total": base + tool_tokens})
    worst_prefix = max(steps, key=lambda s: s["total"])
    budget = prefix_budget(pkg)
    for s in steps:
        if s["total"] > budget:
            errors.append(f"[fit.prefix] local prefix {base} + {s['step']} step tools {s['tool_tokens']} = {s['total']} "
                          f"tokens, over {budget}: shorten the instructions, persona or safety rules")

    worst = None
    if pkg.manifest.get("profile") == "core":
        for pid, prog in pkg.programs.items():
            for w in prog["weeks"]:
                for s in w["sessions"]:
                    n, _ = worst_step(pkg, pid, w["week"], s["id"])
                    if worst is None or n > worst["tokens"]:
                        worst = {"program": pid, "week": w["week"], "session": s["id"], "tokens": n}
                    if n > STEP_BUDGET:
                        errors.append(f"[fit.step] {pid} week {w['week']} {s['id']}: step context {n} tokens, over "
                                      f"{STEP_BUDGET}: shorten the session's titles, focus, cues or check-in")

    for p in split(pkg):
        n = est_tokens(p["text"])
        if n > PASSAGE_NOTICE:
            notices.append(f"[fit.passage] {p['id']} is {n} tokens, over {PASSAGE_NOTICE}: it may not fit a local turn")

    return {"errors": errors, "notices": notices, "levels": lv,
            "prefix": {"base": base, "worst": worst_prefix, "steps": steps, "budget": budget},
            "worst_step": worst, "step_budget": STEP_BUDGET}


def report(pkg, out: dict) -> str:
    m = pkg.manifest
    p = out["prefix"]
    lines = [f"{'FIT ' if not out['errors'] else 'NOFIT'} {m['id']} {m['version']}  profile={m['profile']}  "
             f"levels={','.join(out['levels'])}"]
    for s in p["steps"]:
        lines.append(f"    prefix {p['base']} + {s['step']} tools {s['tool_tokens']} = {s['total']} / {p['budget']}"
                     f"  ({', '.join(s['tools']) or 'no tools'})")
    w = out["worst_step"]
    if w:
        lines.append(f"    worst step: {w['program']} week {w['week']} {w['session']} {w['tokens']} / {out['step_budget']}")
    lines.extend("  - " + e for e in out["errors"])
    lines.extend("  notice " + n for n in out["notices"])
    return "\n".join(lines)
