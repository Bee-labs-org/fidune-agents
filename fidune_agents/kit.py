"""Fidune's native component kit, the data side (BRD-STU v0.2 SNX-01..04, STD-18, STD-19).

The kit's views are Fidune's own SwiftUI code in the iPhone app. A package never ships a view: it
names components in `ui.components` and fills them with its program and exercise library. This file
is the reference for the two pieces of data that cross the wire:

  kit_session(pkg, enrollment, progress, today, session_id=None, program=None) -> dict | None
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


def kit_session(pkg, enrollment: dict, progress: list[dict], today: date, session_id: str | None = None,
                program: dict | None = None) -> dict | None:
    """The session the player shows: the named one, else this week's first not yet done, else the first.

    SCR-02 (founder 2027-01-01): `program` is the version of the player's program the person still follows while a
    newer one waits for their next week (the runtime's `program_held`, the device's too); None reads the package's
    own, as before. A program of another id is not the player's and changes nothing. The caller passes it screened
    for safety, as it serves it (SLS-13).
    """
    comps = components(pkg)
    player = comps.get("session_player")
    if player is None:
        raise ValueError("this package names no session_player")
    prog = program if program is not None and program.get("id") == player["program"] else pkg.programs[player["program"]]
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


# ---- Catalogue revision 2 (contract 2026-12-14 §F, §G): button, choice_chips, form, chart, stat_tile ------------------
#
# A surface is one answer's `ui` list. Each item is {c, v, id, data, fallback}; `fallback` is plain text of at most
# 280 characters, written here by code, that an app without the component shows. chart and stat_tile are built by
# code from recorded progress (never a model); button, choice_chips and form are asked for by the model through the
# `ui_show` tool, and code fills, checks and writes the fallback. No item can buy, spend, disclose, consent, send a
# message or open a URL: the only actions are `reply` (the label becomes the next message), `today` and `form_submit`.

UI_VERSION = 1
FALLBACK_CHARS = 280
REVISION_2 = ("button", "choice_chips", "form", "chart", "stat_tile")
# Catalogue revision 4 (plan 20261219-2126 phase 10): code-built from the enrollment and progress, and model-requested.
REV4_CODE = ("program_calendar", "checklist", "goal_ring", "habit_streak", "badge")
REV4_MODEL = ("flashcards", "quiz")
REV6_MODEL = ("proposal",)  # catalogue revision 6 (phase 23): checked and stamped by proposal.py (proposal-v1)
UI_SHOW = REVISION_2 + REV4_MODEL + REV6_MODEL          # what ui_show may draw, when declared
UI_SHOW_SHAPES = {   # appended to the ui_show description only when declared, so older agents' tool text is unchanged
    "flashcards": "flashcards {deck: short id, cards: [{front, back, hint?}] 1 to 20}",
    "quiz": "quiz {title, questions: [{prompt, options: [label] 2 to 4, answer: the right option's number, explain?}] 1 to 10}",
    "proposal": "proposal {title, items: [{title, kind: session|task|meal|reminder, at?: YYYY-MM-DD or YYYY-MM-DDTHH:MM, "
                "duration_min?}] 1 to 20, expires_at: YYYY-MM-DDTHH:MM:SSZ within 90 days, material?: a material id}",
}


def ui_show_extra(comps: dict) -> str:
    shapes = [UI_SHOW_SHAPES[c] for c in REV4_MODEL + REV6_MODEL if c in comps]
    return (" Also: " + "; ".join(shapes) + ".") if shapes else ""
MODEL_REQUESTED = ("button", "choice_chips", "form") + REV4_MODEL + REV6_MODEL   # ui_show is offered only when one of these is declared
BUTTON_ACTIONS = ("reply", "today")
CHART_STYLES = ("bar", "line")
CHART_WEEKS = 12
CHART_TITLES = {"sessions_per_week": "Sessions per week", "effort_per_week": "Effort per week"}
CHART_DEFAULT_STYLE = {"sessions_per_week": "bar", "effort_per_week": "line"}
STAT_LABELS = {"sessions_this_week": "Sessions this week", "sessions_total": "Sessions done",
               "active_days_streak": "Active days in a row", "effort_last_week": "Effort last week"}
STREAK_ZERO = "Start today"   # never "lost" or "broken" (SAG-06 spirit)
LIMITS = {"label": 40, "prompt": 120, "options": (2, 6)}
CARD_LIMITS = {"deck": 40, "side": 120, "cards": 20}
QUIZ_LIMITS = {"title": 80, "prompt": 160, "option": 60, "explain": 160, "questions": 10, "options": (2, 4)}
CALENDAR_WEEKS = 4
MAX_ITEM_BYTES = 4096    # canonical JSON of one item (surface.MAX_ITEM_BYTES, ui.rs)
BADGES = {"first_session": "First session done", "week_done": "Week finished", "program_done": "Program finished"}
GOAL_LABEL = "Sessions this week"
UI_SHOW_MAX = 3          # items drawn per turn
UI_SHOW_FAILURES = 2     # an invalid call may be repaired once; after the second invalid call ui_show is refused
MAX_FORM_BYTES = 4096    # every stored answer, canonical JSON, in total
DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class UIError(ValueError):
    """An item that is not drawn. `rule` is set for a rule refusal (SUI-01.cards)."""

    def __init__(self, message: str, rule: str | None = None):
        super().__init__(f"[{rule}] {message}" if rule else message)
        self.rule = rule


def ui_item(c: str, item_id: str, data: dict, fallback: str) -> dict:
    return {"c": c, "v": UI_VERSION, "id": item_id, "data": data, "fallback": fallback[:FALLBACK_CHARS]}


def item_bytes(item: dict) -> int:
    import json
    return len(json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def _x10(v: int) -> str:
    return f"{v // 10}.{v % 10}"


def avg_x10(efforts) -> int:
    """Average effort x10, rounded half up, over the rated sessions (0 when none is rated). Integers only."""
    rated = [e for e in efforts if _int(e)]
    if not rated:
        return 0
    return (20 * sum(rated) + len(rated)) // (2 * len(rated))


def _week_now(enrollment: dict, prog: dict, today: date) -> int:
    return programs.week_of(date.fromisoformat(enrollment["start"]), today, len(prog["weeks"]))


def chart(enrollment: dict, prog: dict, progress: list[dict], today: date, series: str, style: str | None = None) -> dict:
    """The chart of `series` over program weeks max(1, now - 11) .. now (every week, 0 when nothing was recorded)."""
    if series not in CHART_TITLES:
        raise UIError(f"unknown series '{series}'")
    style = style or CHART_DEFAULT_STYLE[series]
    if style not in CHART_STYLES:
        raise UIError(f"style is one of {list(CHART_STYLES)}")
    now = _week_now(enrollment, prog, today)
    points = []
    for w in range(max(1, now - CHART_WEEKS + 1), now + 1):
        rows = [p for p in progress if p.get("week") == w]
        value = len(rows) if series == "sessions_per_week" else avg_x10(p.get("effort") for p in rows)
        points.append({"week": w, "value": value})
    title = CHART_TITLES[series]
    if not points:
        fallback = f"{title}: nothing recorded yet."
    elif series == "sessions_per_week":
        fallback = f"{title}: " + ", ".join(f"week {p['week']} {p['value']}" for p in points) + "."
    else:
        fallback = f"{title} (1 to 10): " + ", ".join(
            f"week {p['week']} {_x10(p['value']) if p['value'] else '-'}" for p in points) + "."
    return ui_item("chart", f"chart:{series}", {"title": title, "style": style, "series": series, "points": points},
                   fallback)


def _streak(progress: list[dict], today: date) -> int:
    days = set()
    for p in progress:
        try:
            days.add(date.fromisoformat(p.get("date", "")))
        except (TypeError, ValueError):
            continue
    d = today if today in days else date.fromordinal(today.toordinal() - 1)
    n = 0
    while d in days:
        n += 1
        d = date.fromordinal(d.toordinal() - 1)
    return n


def stat_tile(enrollment: dict, prog: dict, progress: list[dict], today: date, stat: str) -> dict:
    if stat not in STAT_LABELS:
        raise UIError(f"unknown stat '{stat}'")
    now = _week_now(enrollment, prog, today)
    label, of = STAT_LABELS[stat], None
    if stat == "sessions_this_week":
        value = sum(1 for p in progress if p.get("week") == now) if now else 0
        of = len(prog["weeks"][now - 1].get("sessions", [])) if now else None
        fallback = f"{label}: {value}" + (f" of {of}" if of is not None else "")
    elif stat == "sessions_total":
        value = len(progress)
        fallback = f"{label}: {value}"
    elif stat == "active_days_streak":
        value = _streak(progress, today)
        if value == 0:
            label = STREAK_ZERO
            fallback = STREAK_ZERO
        else:
            fallback = f"{label}: {value}"
    else:
        value = avg_x10(p.get("effort") for p in progress if p.get("week") == now - 1) if now > 1 else 0
        fallback = f"{label} (1 to 10): " + (_x10(value) if value else "none yet")
    return ui_item("stat_tile", f"stat_tile:{stat}", {"stat": stat, "label": label, "value": value, "of": of}, fallback)


def dose(item: dict) -> str:
    """A program exercise's dose as a short line: "3 x 8, rest 90 s" or "20 min"."""
    if "minutes" in item and "sets" not in item:
        return f"{item['minutes']} min"
    out = f"{item.get('sets', 1)} x {item.get('reps', '')}".strip()
    if "rest_seconds" in item:
        out += f", rest {item['rest_seconds']} s"
    return out


def _done(progress: list[dict]) -> set:
    return {(p.get("session_id"), p.get("week")) for p in progress}


def program_calendar(enrollment: dict, prog: dict, progress: list[dict], today: date) -> dict:
    """Revision 4: a window of up to 4 program weeks with each session's done mark (schema description has the rule)."""
    total = len(prog["weeks"])
    now = _week_now(enrollment, prog, today)
    done = _done(progress)
    first = max(1, min(now - 1, total - CALENDAR_WEEKS + 1))
    weeks = []
    for w in range(first, min(total, first + CALENDAR_WEEKS - 1) + 1):
        wk = prog["weeks"][w - 1]
        weeks.append({"week": w, "focus": wk.get("focus", "")[:160],
                      "sessions": [{"id": x["id"], "title": x["title"][:80], "done": (x["id"], w) in done}
                                   for x in wk.get("sessions", [])[:7]]})
    title = prog["title"][:80]
    if now:
        this = prog["weeks"][now - 1].get("sessions", [])
        n_done = sum(1 for x in this if (x["id"], now) in done)
        fallback = f"{title}: week {now} of {total}, {n_done} of {len(this)} sessions done this week"
    else:
        fallback = f"{title}: {total} weeks, not started yet"
    item = ui_item("program_calendar", "program_calendar", {"program": prog["id"], "title": title, "current": now,
                                                           "of_weeks": total, "weeks": weeks}, fallback)
    while len(item["data"]["weeks"]) > 1 and item_bytes(item) > MAX_ITEM_BYTES:
        item["data"]["weeks"].pop()
    return item


def checklist(pkg, enrollment: dict, prog: dict, progress: list[dict], today: date) -> dict | None:
    """Revision 4: this week's first session not yet recorded (else the first), one line per exercise. None before
    the start date or in a week with no sessions."""
    plan = programs.today_plan(enrollment, prog, progress, today)
    if not plan["sessions"]:
        return None
    pick = next((x for x in plan["sessions"] if not x["done"]), plan["sessions"][0])
    items = []
    for i, ex in enumerate(pick["exercises"][:20]):
        name = pkg.exercises.get(ex["exercise"], {}).get("name", ex["exercise"])
        items.append({"id": f"i{i + 1}", "label": f"{name}: {dose(ex)}"[:120], "done": pick["done"]})
    if not items:
        return None
    n_done = sum(1 for x in items if x["done"])
    title = pick["title"][:80]
    return ui_item("checklist", "checklist", {"title": title, "session": pick["id"], "items": items},
                   f"{title}: {n_done} of {len(items)} done")


def goal_ring(enrollment: dict, prog: dict, progress: list[dict], today: date) -> dict | None:
    """Revision 4: sessions recorded this program week against the week's plan. None before the start date or in a
    week with no sessions."""
    now = _week_now(enrollment, prog, today)
    goal = len(prog["weeks"][now - 1].get("sessions", [])) if now else 0
    if not goal:
        return None
    goal = min(50, goal)   # distinct (session, week) pairs: a session recorded twice counts once (review M4)
    n_done = min(goal, len({(p.get("session_id"), now) for p in progress if p.get("week") == now}))
    return ui_item("goal_ring", "goal_ring", {"label": GOAL_LABEL, "done": n_done, "goal": goal},
                   f"{GOAL_LABEL}: {n_done} of {goal}")


def habit_streak(progress: list[dict], today: date) -> dict:
    """Revision 4: active days in a row (the stat tile's rule); zero reads "Start today"."""
    days = min(10000, _streak(progress, today))
    label = STAT_LABELS["active_days_streak"] if days else STREAK_ZERO
    return ui_item("habit_streak", "habit_streak", {"days": days, "label": label},
                   f"{label}: {days}" if days else STREAK_ZERO)


def badge(enrollment: dict, prog: dict, progress: list[dict], today: date) -> dict | None:
    """Revision 4: the highest milestone reached, or None before the first recorded session."""
    if not progress:
        return None
    done = _done(progress)
    now = _week_now(enrollment, prog, today)

    def week_complete(w: int) -> bool:
        ss = prog["weeks"][w - 1].get("sessions", [])
        return bool(ss) and all((x["id"], w) in done for x in ss)

    planned = [w for w in range(1, len(prog["weeks"]) + 1) if prog["weeks"][w - 1].get("sessions")]
    if planned and all(week_complete(w) for w in planned):
        code = "program_done"
    elif now and week_complete(now):
        code = "week_done"
    else:
        code = "first_session"
    return ui_item("badge", "badge", {"badge": code, "label": BADGES[code]}, BADGES[code])


def card_id(deck: str, front: str) -> str:
    """A card's stable id (review 2026-12-19, M10): "c" + the first 12 hex of sha256(deck + "\n" + front), front
    after trimming, both UTF-8 NFC. The same card asked for again keeps its id, so the device's review state
    (keyed by deck + id, spec/FORMAT.md) follows it."""
    import hashlib
    import unicodedata
    key = unicodedata.normalize("NFC", f"{deck}\n{front}").encode("utf-8")
    return "c" + hashlib.sha256(key).hexdigest()[:12]


def media_card(pkg, media_id, n: int) -> dict:
    """Revision 4 (review M2): a media_card for one of the package's own content.media items; kind, title and rights
    come from the package, never from the caller."""
    media = next((x for x in pkg.manifest.get("content", {}).get("media", []) or [] if x["id"] == media_id), None)
    if media is None:
        raise UIError("media is the id of one of this agent's content.media items", "SNX-05.media")
    return ui_item("media_card", f"media_card:{n}", media_card_data(media), f"{media['title']} ({rights_text(media)})")


def rights_text(media: dict) -> str:
    r = media.get("rights") or {}
    return f"{r.get('owner', 'unknown owner')}, {r.get('licence', 'no licence')}"[:120]


def media_card_data(media: dict) -> dict:
    return {"media": media["id"], "kind": media["kind"], "title": media["title"], "rights": rights_text(media)}


def flashcards(deck, cards, n: int) -> dict:
    """Revision 4, model-requested: up to 20 cards, every side through the output checks; ids from `card_id`."""
    if not isinstance(deck, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", deck):
        raise UIError("deck is a short id: lower-case letters, digits, '-' or '_'")
    if not isinstance(cards, list) or not 1 <= len(cards) <= CARD_LIMITS["cards"]:
        raise UIError(f"cards is a list of 1 to {CARD_LIMITS['cards']} cards")
    out = []
    for i, card in enumerate(cards):
        if not isinstance(card, dict) or set(card) - {"front", "back", "hint"}:
            raise UIError("a card is {front, back, hint?}")
        front = _model_text(card.get("front"), "front", CARD_LIMITS["side"])
        c = {"id": card_id(deck, front), "front": front, "back": _model_text(card.get("back"), "back", CARD_LIMITS["side"])}
        if card.get("hint") is not None:
            c["hint"] = _model_text(card["hint"], "hint", CARD_LIMITS["side"])
        out.append(c)
    if len({c["front"] for c in out}) != len(out):
        raise UIError("card fronts must differ")
    fallback = f"{len(out)} practice card{'s' if len(out) != 1 else ''}: " + "; ".join(
        f"{c['front']} = {c['back']}" for c in out)
    item = ui_item("flashcards", f"flashcards:{n}", {"deck": deck, "cards": out}, fallback)
    if item_bytes(item) > MAX_ITEM_BYTES:
        raise UIError(f"the cards are over {MAX_ITEM_BYTES} bytes; send fewer or shorter cards")
    return item


def quiz(title, questions, n: int) -> dict:
    """Revision 4, model-requested: up to 10 questions of 2 to 4 options; `answer` is the right option's number
    (1-based) in the call and its id (o1..o4) in the item."""
    title = _model_text(title, "title", QUIZ_LIMITS["title"])
    if not isinstance(questions, list) or not 1 <= len(questions) <= QUIZ_LIMITS["questions"]:
        raise UIError(f"questions is a list of 1 to {QUIZ_LIMITS['questions']} questions")
    lo, hi = QUIZ_LIMITS["options"]
    out = []
    for i, q in enumerate(questions):
        if not isinstance(q, dict) or set(q) - {"prompt", "options", "answer", "explain"}:
            raise UIError("a question is {prompt, options: [label], answer: option number, explain?}")
        prompt = _model_text(q.get("prompt"), "prompt", QUIZ_LIMITS["prompt"])
        labels = q.get("options")
        if not isinstance(labels, list) or not lo <= len(labels) <= hi:
            raise UIError(f"options is a list of {lo} to {hi} labels")
        clean = [_model_text(x, "option", QUIZ_LIMITS["option"]) for x in labels]
        if len(set(clean)) != len(clean):
            raise UIError("options must differ")
        answer = q.get("answer")
        if not _int(answer) or not 1 <= answer <= len(clean):
            raise UIError(f"answer is the right option's number, 1 to {len(clean)}")
        row = {"id": f"q{i + 1}", "prompt": prompt,
               "options": [{"id": f"o{j + 1}", "label": x} for j, x in enumerate(clean)], "answer": f"o{answer}"}
        if q.get("explain") is not None:
            row["explain"] = _model_text(q["explain"], "explain", QUIZ_LIMITS["explain"])
        out.append(row)
    item = ui_item("quiz", f"quiz:{n}", {"title": title, "questions": out},
                   f"{title}: {len(out)} question{'s' if len(out) != 1 else ''}")
    if item_bytes(item) > MAX_ITEM_BYTES:
        raise UIError(f"the quiz is over {MAX_ITEM_BYTES} bytes; send fewer or shorter questions")
    return item


def model_text_ok(text: str) -> bool:
    """Model-written strings (labels, prompts) pass the answer's output checks: no pressure, no PII, no URL."""
    from . import rules
    return rules.pressure_hits(text) == 0 and rules.pii_hits(text) == 0 and not rules.search(rules.URL, text)


def _model_text(v, what: str, cap: int) -> str:
    from . import rules
    if not isinstance(v, str) or not rules.trim(v):
        raise UIError(f"{what} is a non-empty string")
    v = rules.trim(v)
    if len(v) > cap:
        raise UIError(f"{what} is at most {cap} characters")
    if not model_text_ok(v):
        raise UIError(f"{what} did not pass the output checks")
    return v


def button(label, action, n: int) -> dict:
    label = _model_text(label, "label", LIMITS["label"])
    if action not in BUTTON_ACTIONS:
        raise UIError(f"action is one of {list(BUTTON_ACTIONS)}")
    return ui_item("button", f"button:{n}", {"label": label, "action": action}, label)


def choice_chips(prompt, labels, n: int) -> dict:
    prompt = _model_text(prompt, "prompt", LIMITS["prompt"])
    lo, hi = LIMITS["options"]
    if not isinstance(labels, list) or not lo <= len(labels) <= hi:
        raise UIError(f"options is a list of {lo} to {hi} labels")
    clean = [_model_text(x, "option", LIMITS["label"]) for x in labels]
    if len(set(clean)) != len(clean):
        raise UIError("options must differ")
    options = [{"id": f"o{i + 1}", "label": x} for i, x in enumerate(clean)]
    return ui_item("choice_chips", f"choice_chips:{n}", {"prompt": prompt, "options": options},
                   f"{prompt} " + " / ".join(clean))


def form_item(form: dict, answered: bool) -> dict:
    fields = [{"id": f["id"], "label": f["label"], "type": f["type"], "required": f["required"],
               "sensitivity": f["sensitivity"], "options": [{"id": o["id"], "label": o["label"]} for o in f.get("options", [])],
               "min": f.get("min"), "max": f.get("max"), "max_len": f.get("max_len")} for f in form["fields"]]
    data = {"form": form["id"], "title": form["title"], "intro": form.get("intro"), "fields": fields, "answered": answered}
    n = len(fields)
    fallback = f"{form['title']}: {n} question{'s' if n != 1 else ''}" + (", answered." if answered else ".")
    return ui_item("form", f"form:{form['id']}", data, fallback)


def _form(pkg, form_id) -> dict:
    f = next((x for x in pkg.forms if x["id"] == form_id), None)
    if f is None:
        raise UIError(f"'{form_id}' is not a form of this agent")
    return f


def answered(inst: dict, form_id: str) -> bool:
    return any(a["form"] == form_id for a in inst.get("forms", []))


def ui_show(pkg, inst: dict, today: date, c, args, n: int, granted: set, now: str | None = None) -> dict:
    """One ui_show call (contract §G6): the item, or UIError (the call draws nothing). `now` (UTC,
    YYYY-MM-DDTHH:MM:SSZ) is the turn's time, needed only by a proposal (proposal-v1)."""
    comps = components(pkg)
    if c not in UI_SHOW or c not in comps:
        raise UIError(f"'{c}' is not a component this agent declares", "SUI-01.cards")
    if c == "proposal":
        from . import proposal
        try:
            return proposal.emit(args, pkg.manifest, now or f"{today.isoformat()}T00:00:00Z", n)
        except proposal.ProposalError as e:
            raise UIError(str(e).split("] ", 1)[1], e.rule) from None
    if not isinstance(args, dict):
        raise UIError("args is an object")
    if c == "flashcards":
        return flashcards(args.get("deck"), args.get("cards"), n)
    if c == "quiz":
        return quiz(args.get("title"), args.get("questions"), n)
    if c == "button":
        return button(args.get("label"), args.get("action"), n)
    if c == "choice_chips":
        return choice_chips(args.get("prompt"), args.get("options"), n)
    if c == "form":
        return form_item(_form(pkg, args.get("form")), answered(inst, args.get("form")))
    if "progress.record" not in granted or not inst.get("enrollment"):
        raise UIError(f"'{c}' needs recorded progress (the person has not started a program)")
    enr = inst["enrollment"]
    prog = pkg.programs[enr["program_id"]]
    if c == "chart":
        if args.get("series") not in comps["chart"]["series"]:
            raise UIError(f"series is one of {comps['chart']['series']}")
        return chart(enr, prog, inst["progress"], today, args["series"], args.get("style"))
    if args.get("stat") not in comps["stat_tile"]["stats"]:
        raise UIError(f"stat is one of {comps['stat_tile']['stats']}")
    return stat_tile(enr, prog, inst["progress"], today, args["stat"])


def code_items(pkg, inst: dict, today: date, granted: set) -> list[dict]:
    """The code-built items sent on open and after progress changes, when the person is enrolled: with progress.record
    granted, each declared chart series, then each declared stat, then (revision 4) goal_ring, habit_streak and badge
    when declared; with program.read granted, program_calendar and checklist when declared. A builder that has
    nothing to show (before the start date, no session recorded) adds no item."""
    comps = components(pkg)
    if not inst.get("enrollment"):
        return []
    enr = inst["enrollment"]
    prog = pkg.programs[enr["program_id"]]
    progress = inst.get("progress", [])
    out = []
    if "progress.record" in granted:
        out += [chart(enr, prog, progress, today, s) for s in comps.get("chart", {}).get("series", [])]
        out += [stat_tile(enr, prog, progress, today, s) for s in comps.get("stat_tile", {}).get("stats", [])]
        if "goal_ring" in comps:
            out.append(goal_ring(enr, prog, progress, today))
        if "habit_streak" in comps:
            out.append(habit_streak(progress, today))
        if "badge" in comps:
            out.append(badge(enr, prog, progress, today))
    if "program.read" in granted:
        if "program_calendar" in comps:
            out.append(program_calendar(enr, prog, progress, today))
        if "checklist" in comps:
            out.append(checklist(pkg, enr, prog, progress, today))
    return [x for x in out if x is not None]


def open_items(pkg, inst: dict, today: date, granted: set) -> list[dict]:
    """On open: the `ask_on_open` form until it is answered, then the code-built items."""
    out = []
    ask = components(pkg).get("form", {}).get("ask_on_open")
    if ask and not answered(inst, ask):
        out.append(form_item(_form(pkg, ask), False))
    return out + code_items(pkg, inst, today, granted)


def _bad(msg: str) -> ValueError:
    return ValueError(f"bad_request: {msg}")


def _answer(fld: dict, value):
    kind = fld["type"]
    if kind == "text":
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > fld.get("max_len", FALLBACK_CHARS):
            raise _bad(f"'{fld['id']}' is text of 1 to {fld.get('max_len', FALLBACK_CHARS)} characters")
        return value.strip()
    if kind == "integer":
        if not _int(value) or ("min" in fld and value < fld["min"]) or ("max" in fld and value > fld["max"]):
            raise _bad(f"'{fld['id']}' is a whole number" + (f" from {fld.get('min')} to {fld.get('max')}"
                                                              if "min" in fld or "max" in fld else ""))
        return value
    ids = [o["id"] for o in fld.get("options", [])]
    if kind == "choice":
        if value not in ids or not isinstance(value, str):
            raise _bad(f"'{fld['id']}' is one of {ids}")
        return value
    if kind == "multi_choice":
        if (not isinstance(value, list) or not value or len(set(map(str, value))) != len(value)
                or not all(isinstance(v, str) and v in ids for v in value)):
            raise _bad(f"'{fld['id']}' is a list of distinct options from {ids}")
        return value
    if kind == "boolean":
        if not isinstance(value, bool):
            raise _bad(f"'{fld['id']}' is true or false")
        return value
    try:
        if not isinstance(value, str) or not DATE.match(value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise _bad(f"'{fld['id']}' is a date YYYY-MM-DD") from None
    return value


def form_answers(pkg, form_id, answers) -> list[list]:
    """form_submit (contract §G3): every required field present, no unknown or repeated field, each value of its type.
    Returns [[field, value], ...] in the form's field order; anything invalid raises ValueError('bad_request: ...')."""
    if "form" not in components(pkg):
        raise _bad("this agent has no form component")
    try:
        form = _form(pkg, form_id)
    except UIError as e:
        raise _bad(str(e)) from None
    if not isinstance(answers, list):
        raise _bad("answers is a list of {field, value}")
    fields = {f["id"]: f for f in form["fields"]}
    given: dict = {}
    for a in answers:
        if not isinstance(a, dict) or set(a) != {"field", "value"}:
            raise _bad("each answer is exactly {field, value}")
        fid = a["field"]
        if fid not in fields:
            raise _bad(f"unknown field '{fid}'")
        if fid in given:
            raise _bad(f"field '{fid}' is answered twice")
        given[fid] = _answer(fields[fid], a["value"])
    missing = [f for f in fields if fields[f]["required"] and f not in given]
    if missing:
        raise _bad(f"required fields missing: {missing}")
    return [[f, given[f]] for f in fields if f in given]


def store_form(inst: dict, form_id: str, answers: list[list], at_ms: int) -> None:
    """Keep the answers (a newer submission of the same form replaces the older one), at most 4,096 bytes in total."""
    import json
    forms = [f for f in inst.get("forms", []) if f["form"] != form_id] + [{"form": form_id, "at_ms": at_ms, "answers": answers}]
    size = len(json.dumps(forms, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    if size > MAX_FORM_BYTES:
        raise _bad(f"stored answers would be {size} bytes; at most {MAX_FORM_BYTES}")
    inst["forms"] = forms
