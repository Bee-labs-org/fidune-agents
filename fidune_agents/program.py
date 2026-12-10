"""Core profile: a creator's program delivered to one subscriber.

Rules this file enforces:
  * the week a subscriber is on comes from *their* start date, never from when the creator published;
  * a new program version is adopted at the subscriber's next week boundary, never mid-week;
  * recorded progress keeps the version it was recorded against and is never rewritten by an update.
"""

from __future__ import annotations

from datetime import date


def week_of(start: date, today: date, total_weeks: int) -> int:
    """1-based program week for `today`; 0 before the start; capped at the last week."""
    if today < start:
        return 0
    return min(total_weeks, (today - start).days // 7 + 1)


def enroll(program: dict, start: date) -> dict:
    return {"program_id": program["id"], "version": program["version"], "start": start.isoformat(),
            "pinned_week": 1, "pending_version": None}


def reconcile_version(enrollment: dict, program: dict, today: date) -> dict | None:
    """Adopt a newer program version at a week boundary. Returns an event dict when something changed."""
    if program["version"] == enrollment["version"]:
        if enrollment.get("pending_version"):
            enrollment["pending_version"] = None
        return None
    week = week_of(date.fromisoformat(enrollment["start"]), today, len(program["weeks"]))
    if week > enrollment["pinned_week"]:
        old = enrollment["version"]
        enrollment.update(version=program["version"], pinned_week=week, pending_version=None)
        return {"type": "program_version_adopted", "from": old, "to": program["version"], "week": week}
    if enrollment.get("pending_version") != program["version"]:
        enrollment["pending_version"] = program["version"]
        return {"type": "program_version_pending", "version": program["version"], "from_week": week + 1}
    return None


def today_plan(enrollment: dict, program: dict, progress: list[dict], today: date) -> dict:
    start = date.fromisoformat(enrollment["start"])
    week = week_of(start, today, len(program["weeks"]))
    if week == 0:
        return {"week": 0, "starts": enrollment["start"], "sessions": []}
    w = program["weeks"][week - 1]
    done = {(p["session_id"], p["week"]) for p in progress}
    return {
        "program": program["title"], "version": enrollment["version"], "week": week, "of_weeks": len(program["weeks"]),
        "focus": w.get("focus", ""),
        "sessions": [{"id": s["id"], "title": s["title"], "done": (s["id"], week) in done,
                      "exercises": s.get("exercises", [])} for s in w["sessions"]],
        "check_in": program.get("check_in", []),
    }


def record(enrollment: dict, program: dict, progress: list[dict], session_id: str, effort: int,
           note: str, today: date) -> dict:
    plan = today_plan(enrollment, program, progress, today)
    ids = {s["id"] for s in plan["sessions"]}
    if session_id not in ids:
        raise ValueError(f"'{session_id}' is not a session in week {plan['week']}; this week has {sorted(ids)}")
    if not 1 <= effort <= 10:
        raise ValueError("effort is a number from 1 to 10")
    entry = {"session_id": session_id, "week": plan["week"], "version": enrollment["version"],
             "date": today.isoformat(), "effort": effort, "note": note[:500]}
    progress.append(entry)
    return entry


def summary(enrollment: dict, program: dict, progress: list[dict], today: date) -> dict:
    by_week: dict[int, list[int | None]] = {}
    for p in progress:
        # A session logged in the session player may carry no effort (the kit did not ask for one).
        by_week.setdefault(p["week"], []).append(p.get("effort"))

    def average(efforts: list[int | None]) -> float | None:
        rated = [e for e in efforts if e is not None]
        return round(sum(rated) / len(rated), 1) if rated else None

    plan = today_plan(enrollment, program, progress, today)
    return {"week": plan["week"], "of_weeks": len(program["weeks"]),
            "weeks": [{"week": w, "sessions_done": len(e), "average_effort": average(e)}
                      for w, e in sorted(by_week.items())]}
