"""Fidune's native component kit, the data side (BRD-STU v0.2 SNX-01..04, STD-18, STD-19).

The kit's views are Fidune's own SwiftUI code in the iPhone app. A package never ships a view: it
names components in `ui.components` and fills them with its program and exercise library. This file
is the reference for the two pieces of data that cross the wire:

  kit_session(pkg, enrollment, progress, today, session_id=None) -> dict | None
      Today's session as the session player shows it (`fidune.kit-session.v1`): one step per
      exercise with the creator's name and cues, sets, reps, rest and the swaps the creator allows,
      plus the set logger's and rest timer's settings. Code, never a model call (STD-19).

  apply_log(state, pkg, enrollment, progress, events) -> dict
      Applies the iPhone's session log (`fidune.session-log.v1`) exactly once and in order
      (SNX-03). Every event carries an operation ID; an ID already applied changes nothing, so a
      replayed upload is harmless. A finished session is recorded against the program version it
      started with, even if the creator released a new version meanwhile.

Each time the person plays a session is one run, with its own `run` ID (32 hex) and `seq` from 1, so
doing the same session twice makes two runs, never a clash.

Event shapes (`kind`, then its fields; all carry `op`, `run`, `seq`, `session`, `version`, `week`):
  start   {}                                     the person opened the session
  set     {step, set, reps | seconds, weight?}   one logged set; weight is a decimal string
  swap    {step, to}                             an exercise swapped for one the creator allows
  finish  {date, effort?}                        the session ended; effort 1..10 if the kit asks
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from . import program as programs

KIT_SESSION = "fidune.kit-session.v1"
SESSION_LOG = "fidune.session-log.v1"
KINDS = ("start", "set", "swap", "finish")
OP_ID = re.compile(r"^[0-9a-f]{32}$")
DECIMAL = re.compile(r"^[0-9]{1,4}(\.[0-9]{1,2})?$")
MAX_SECONDS = 3600
MAX_SETS = 20
# The parts that run inside the session player (their settings travel with the session).
PLAYER_PARTS = ("set_logger", "rest_timer")


def components(pkg) -> dict:
    return pkg.manifest.get("ui", {}).get("components", {})


def kit_session(pkg, enrollment: dict, progress: list[dict], today: date, session_id: str | None = None) -> dict | None:
    """The session the player shows: the named one, else this week's first not yet done, else the first."""
    comps = components(pkg)
    player = comps.get("session_player")
    if player is None:
        raise ValueError("this package names no session_player")
    prog = pkg.programs[player["program"]]
    plan = programs.today_plan(enrollment, prog, progress, today)
    sessions = plan["sessions"]
    if not sessions:
        return None
    if session_id is not None:
        pick = next((s for s in sessions if s["id"] == session_id), None)
        if pick is None:
            raise ValueError(f"'{session_id}' is not a session in week {plan['week']}")
    else:
        pick = next((s for s in sessions if not s["done"]), sessions[0])
    steps = []
    for ex in pick["exercises"]:
        lib = pkg.exercises.get(ex["exercise"], {})
        step = {"exercise": ex["exercise"], "name": lib.get("name", ex["exercise"]), "cues": lib.get("cues", "")}
        for key in ("sets", "reps", "rest_seconds", "minutes"):
            if key in ex:
                step[key] = ex[key]
        step["alternatives"] = [{"exercise": a, "name": pkg.exercises.get(a, {}).get("name", a)}
                                for a in lib.get("alternatives", [])]
        steps.append(step)
    return {"format": KIT_SESSION, "session": pick["id"], "program": prog["id"], "version": enrollment["version"],
            "week": plan["week"], "title": pick["title"], "focus": plan.get("focus", ""), "steps": steps,
            "kit": {k: v for k, v in sorted(comps.items()) if k in PLAYER_PARTS}}


def new_state() -> dict:
    """Run state for session logs: applied op IDs and each run's log so far."""
    return {"ops": [], "runs": {}}


def _refuse(event: dict, rule: str) -> dict:
    return {"op": event.get("op", ""), "rule": rule}


def _weight_ok(text, logger: dict) -> bool:
    if not isinstance(text, str) or not DECIMAL.match(text):
        return False
    try:
        value, step = Decimal(text), Decimal(logger.get("weight_step", "1"))
    except InvalidOperation:
        return False
    if value < 0 or value > Decimal(logger.get("max_weight", 1000)):
        return False
    return value % step == 0


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _check(event: dict, session: dict | None, pkg) -> str | None:
    """None if the event is well formed for this session, else the rule it breaks."""
    kind = event.get("kind")
    if kind not in KINDS:
        return "SNX-03.kind"
    if session is None:
        return "SNX-03.session"
    steps = session["exercises"]
    logger = components(pkg).get("set_logger", {})
    if kind in ("set", "swap"):
        step = event.get("step")
        if not _int(step) or not 0 <= step < len(steps):
            return "SNX-03.step"
    if kind == "set":
        if not _int(event.get("set")) or not 1 <= event["set"] <= MAX_SETS:
            return "SNX-03.set"
        reps, secs = event.get("reps"), event.get("seconds")
        if (reps is None) == (secs is None):
            return "SNX-03.reps"
        if reps is not None and (not _int(reps) or not 1 <= reps <= logger.get("max_reps", 50)):
            return "SNX-03.reps"
        if secs is not None and (not _int(secs) or not 1 <= secs <= MAX_SECONDS):
            return "SNX-03.reps"
        if "weight" in event and not _weight_ok(event["weight"], logger):
            return "SNX-03.weight"
    if kind == "swap":
        allowed = pkg.exercises.get(steps[event["step"]]["exercise"], {}).get("alternatives", [])
        if event.get("to") not in allowed:
            return "SNX-03.swap"
    if kind == "finish":
        if "effort" in event and (not _int(event["effort"]) or not 1 <= event["effort"] <= 10):
            return "SNX-03.effort"
        try:
            date.fromisoformat(event.get("date", ""))
        except (TypeError, ValueError):
            return "SNX-03.date"
    return None


def apply_log(state: dict, pkg, enrollment: dict, progress: list[dict], events: list[dict]) -> dict:
    """Apply `events` in the order given. Returns applied, duplicate and refused op IDs, and what was recorded.

    Per run, events must arrive with `seq` 1, 2, 3, ... An event whose op ID was applied before is a
    duplicate and changes nothing. An event that skips ahead (a lost event) or comes back with an old
    `seq` under a new op ID is refused, so the iPhone resends from its first unacknowledged event.
    """
    player = components(pkg).get("session_player")
    if player is None:
        raise ValueError("this package names no session_player")
    prog = pkg.programs[player["program"]]
    known = {s["id"]: s for w in prog["weeks"] for s in w["sessions"]}
    ops = set(state["ops"])
    out = {"applied": [], "duplicate": [], "refused": [], "recorded": []}
    for ev in events:
        op = ev.get("op")
        if not isinstance(op, str) or not OP_ID.match(op):
            out["refused"].append(_refuse(ev, "SNX-03.op"))
            continue
        if op in ops:
            out["duplicate"].append(op)
            continue
        rid, sid, seq = ev.get("run"), ev.get("session"), ev.get("seq")
        if not isinstance(rid, str) or not OP_ID.match(rid):
            out["refused"].append(_refuse(ev, "SNX-03.run"))
            continue
        log = state["runs"].get(rid, {"session": sid, "version": ev.get("version"), "week": ev.get("week"),
                                      "seq": 0, "sets": [], "swaps": {}, "finished": False})
        if sid != log["session"]:
            out["refused"].append(_refuse(ev, "SNX-03.session"))
            continue
        if not _int(seq) or seq != log["seq"] + 1:
            out["refused"].append(_refuse(ev, "SNX-03.order"))
            continue
        if log["finished"]:
            out["refused"].append(_refuse(ev, "SNX-03.finished"))
            continue
        rule = _check(ev, known.get(sid), pkg)
        if rule:
            out["refused"].append(_refuse(ev, rule))
            continue
        kind = ev["kind"]
        if kind == "set":
            entry = {"step": ev["step"], "set": ev["set"]}
            entry.update({k: ev[k] for k in ("reps", "seconds", "weight") if k in ev})
            log["sets"].append(entry)
        elif kind == "swap":
            log["swaps"][str(ev["step"])] = ev["to"]
        elif kind == "finish":
            log["finished"] = True
            # SNX-03 / SCR-02: the version the session started with, never a newer release's.
            rec = {"session_id": sid, "run": rid, "week": log["week"], "version": log["version"], "date": ev["date"],
                   "effort": ev.get("effort"), "note": "", "sets": log["sets"], "swaps": log["swaps"],
                   "via": "session_player"}
            progress.append(rec)
            out["recorded"].append(rec)
        log["seq"] = seq
        state["runs"][rid] = log
        state["ops"].append(op)
        ops.add(op)
        out["applied"].append(op)
    return out
