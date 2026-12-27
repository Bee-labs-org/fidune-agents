"""The published catalogue version list (BRD-STU SUI-06, SNX-10, SNX-19; plan 20261219-2126 phase 04).

    python3 -m fidune_agents catalogue --out     # (re)write spec/catalogue.json
    python3 -m fidune_agents catalogue --check   # fail if spec/catalogue.json is not what this code writes

`spec/catalogue.json` (`fidune.catalogue.v1`) lists each revision of the `fidune.native.v1` catalogue: its
components with their versions, the JSON Schema of each component's `data` (`spec/components/<c>.v<v>.schema.json`),
the text fallback rule, who may use it (agents, experiences) and an experience's bind slots, the expression
functions and the actions. It is built here from the code that emits the data (kit.py, experience.py, expr.py), so the
list cannot drift from the reference. The app vendors it and checks its own component list against it (app phase 06).
A package's `min_catalogue` (package schema revision 2; 1..5 since revision 3, 1..6 since revision 5) names the oldest revision it works with.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import expr, kit, paths
from .experience import SLOTS
from .schema import validate

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "spec"
OUT = SPEC / "catalogue.json"  # the published list: written and checked in a clone only (cli.cmd_catalogue)
COMPONENTS = paths.SPEC / "components"  # read by validate_item: packaged with the wheel (review A-F3)
FORMAT = "fidune.catalogue.v1"
CATALOG = "fidune.native.v1"

# (name, version, revision it arrived in, who uses it)
ENTRIES = [
    ("session_player", 1, 1, ["agents"]), ("set_logger", 1, 1, ["agents"]), ("rest_timer", 1, 1, ["agents"]),
    ("today", 1, 1, ["agents"]), ("progress", 1, 1, ["agents", "experiences"]), ("recipe", 1, 1, ["agents"]),
    ("shopping_list", 1, 1, ["agents"]), ("check_in", 1, 1, ["agents", "experiences"]),
    ("button", 1, 2, ["agents", "experiences"]), ("choice_chips", 1, 2, ["agents", "experiences"]),
    ("form", 1, 2, ["agents", "experiences"]), ("chart", 1, 2, ["agents"]),
    ("stat_tile", 1, 2, ["agents", "experiences"]),
    ("chart", 2, 3, ["experiences"]), ("leaderboard", 1, 3, ["experiences"]),
]
# Revision 4 names and versions, frozen by package schema revision 2 (W2-04, plan 20261219-2126 phase 08) so
# `ui.components` can name them; their data schemas and the revision 4 entry follow (phase 10).
REV4 = [("program_calendar", 1), ("checklist", 1), ("habit_streak", 1), ("goal_ring", 1), ("badge", 1),
        ("flashcards", 1), ("quiz", 1), ("poll", 1), ("slider", 1), ("picker", 1), ("stopwatch", 1),
        ("photo_check_in", 1), ("voice_note", 1), ("challenge", 1), ("leaderboard", 2), ("drop", 1), ("event", 1),
        ("reminder_settings", 1), ("media_card", 1), ("muscle_diagram", 1)]
# Revision 4 (W2-06, plan 20261219-2126 phase 10): every name above, for agents.
ENTRIES += [(n, v, 4, ["agents"]) for n, v in REV4]
# Revision 5 (W4-04, plan 20261219-2126 phase 17; names frozen with package schema revision 3): the booking slot
# picker, lessons, documents and the course outline (SNX-13, SNX-16, STL-10), and challenge version 2, which names the
# Space daily_challenge experience it opens (STL-08, D-35).
REV5 = [("slot_picker", 1), ("lesson", 1), ("doc_viewer", 1), ("course_outline", 1), ("challenge", 2)]
ENTRIES += [(n, v, 5, ["agents"]) for n, v in REV5]
# Revision 6 (W6-01, plan 20261219-2126 phase 23; names frozen with package schema revision 5, spec/frozen-names-w6.md):
# the typed proposal (SSV-06, D-78), asked for by the model and checked and stamped by code (proposal.py, proposal-v1).
REV6 = [("proposal", 1)]
ENTRIES += [(n, v, 6, ["agents"]) for n, v in REV6]
LESSON_BODY_BYTES = 3500  # a lesson's body_md, in the package and on the card (review 2026-12-20: fits a 4096-byte item)
REVISIONS = [
    {"revision": 1, "date": "2026-12-08", "note": "Native components for program and meal agents (SNX-01..04)."},
    {"revision": 2, "date": "2026-12-14", "note": "Buttons, choice chips, intake forms, charts and stat tiles (contract 2026-12-14 §F, §G)."},
    {"revision": 3, "date": "2026-12-16", "note": "Fidune Space experiences: chart version 2, leaderboard, bind slots and the expression functions."},
    {"revision": 4, "date": "2026-12-19", "note": "Plans and progress, interaction, social, system and media components for agents (SNX-02, SNX-14, SNX-15, SNX-17, SNX-18); leaderboard version 2 for agents."},
    {"revision": 5, "date": "2026-12-20", "note": "Booking slot picker, lessons, documents and the course outline for agents (SNX-13, SNX-16, STL-10); challenge version 2 opens a Space daily_challenge experience (STL-08)."},
    {"revision": 6, "date": "2026-12-21", "note": "Typed proposals for agents (SSV-06): items with optional times, the package version and material they are based on, an expiry and who made them (rule proposal-v1)."},
]
ACTIONS = [
    {"name": "today", "since": 1, "what": "Open this week's session (the `today` op)."},
    {"name": "reply", "since": 2, "what": "Send a button's or chip's label as the next message."},
    {"name": "form_submit", "since": 2, "what": "Submit typed form answers (code only, no model call)."},
]
FUNCTIONS_SINCE = 3


def schema_path(name: str, version: int) -> Path:
    return COMPONENTS / f"{name}.v{version}.schema.json"


def load_schema(name: str, version: int) -> dict:
    return json.loads(schema_path(name, version).read_text(encoding="utf-8"))


def item_schema() -> dict:
    return json.loads((COMPONENTS / "ui-item.schema.json").read_text(encoding="utf-8"))


def fallback_rule(schema: dict) -> str:
    """The fallback sentence of a schema's description (the text after 'Fallback'), up to its source note."""
    desc = schema["description"]
    start = desc.index("Fallback")
    end = desc.index(" Source:", start)
    return desc[start:end]


def build() -> dict:
    comps = []
    for name, version, since, used_by in ENTRIES:
        schema = load_schema(name, version)
        entry = {"name": name, "version": version, "since": since, "used_by": used_by,
                 "schema": f"components/{name}.v{version}.schema.json", "fallback": fallback_rule(schema)}
        if "experiences" in used_by:
            entry["slots"] = sorted(SLOTS[name])
        comps.append(entry)
    revisions = []
    for r in REVISIONS:
        names = [{"name": n, "version": v} for n, v, s, _ in ENTRIES if s <= r["revision"]]
        revisions.append({**r, "components": names,
                          "functions": len(expr.ARITY) if r["revision"] >= FUNCTIONS_SINCE else 0,
                          "actions": [a["name"] for a in ACTIONS if a["since"] <= r["revision"]]})
    functions = [{"name": op, "since": FUNCTIONS_SINCE} for op in sorted(expr.ARITY)]
    return {"format": FORMAT, "catalog": CATALOG, "revision": REVISIONS[-1]["revision"],
            "item": "components/ui-item.schema.json", "revisions": revisions, "components": comps,
            "functions": functions, "actions": ACTIONS,
            "limits": {"fallback_chars": kit.FALLBACK_CHARS, "ui_show_per_turn": kit.UI_SHOW_MAX}}


def text() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


def write() -> int:
    OUT.write_text(text(), encoding="utf-8")
    return 0


def check() -> list[str]:
    return [] if OUT.is_file() and OUT.read_text(encoding="utf-8") == text() else [str(OUT.relative_to(ROOT))]


def validate_item(item: dict) -> list[str]:
    """Errors for one `ui` item: the envelope, then its data against `<c>.v<v>.schema.json`, then the rules a schema
    cannot say (`semantic_errors`)."""
    errors = validate(item, item_schema())
    if errors:
        return errors
    if len(item["c"]) > 64 or item["v"] > 1000:  # never builds a file name from an unbounded name (EIF-B L3)
        return [f"$.c: no schema for that component name and version"]
    path = schema_path(item["c"], item["v"])
    if not path.is_file():
        return [f"$.c: no schema for {item['c']} version {item['v']}"]
    return validate(item["data"], load_schema(item["c"], item["v"]), "$.data") or semantic_errors(item)


def _dup(values) -> bool:
    values = list(values)
    return len(set(values)) != len(values)


def _real_date(s: str) -> bool:
    from datetime import date
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def semantic_errors(item: dict) -> list[str]:
    """Review 2026-12-19 (M1), after the schema passed: ids unique where a list carries ids, a quiz answer is one of
    its options, goal_ring done <= goal, slider min < max, every date a real calendar day and a challenge's start not
    after its end (both versions), a muscle not both primary and secondary; revision 5: a lesson source has a page or a
    minute, not both, a lesson body is at most 3500 UTF-8 bytes, and an outline's lesson ids are unique. Ports run
    the same rules (same order, first error wins)."""
    c, d = item["c"], item["data"]
    errs: list[str] = []
    if c in ("choice_chips", "poll", "picker") and _dup(o["id"] for o in d.get("options", [])):
        errs.append("$.data.options: ids are unique")
    if c == "flashcards" and (_dup(x["id"] for x in d["cards"]) or _dup(x["front"] for x in d["cards"])):
        errs.append("$.data.cards: ids and fronts are unique")
    if c == "quiz":
        if _dup(q["id"] for q in d["questions"]):
            errs.append("$.data.questions: ids are unique")
        for i, q in enumerate(d["questions"]):
            ids = [o["id"] for o in q["options"]]
            if _dup(ids):
                errs.append(f"$.data.questions[{i}].options: ids are unique")
            elif q["answer"] not in ids:
                errs.append(f"$.data.questions[{i}].answer: one of its option ids")
    if c == "checklist" and _dup(x["id"] for x in d["items"]):
        errs.append("$.data.items: ids are unique")
    if c == "program_calendar":
        if _dup(w["week"] for w in d["weeks"]):
            errs.append("$.data.weeks: weeks are unique")
        for i, w in enumerate(d["weeks"]):
            if _dup(x["id"] for x in w["sessions"]):
                errs.append(f"$.data.weeks[{i}].sessions: ids are unique")
    if c == "goal_ring" and d["done"] > d["goal"]:
        errs.append("$.data.done: at most goal")
    if c == "slider" and d["min"] >= d["max"]:
        errs.append("$.data: min is below max")
    if c == "muscle_diagram" and set(d["primary"]) & set(d["secondary"]):
        errs.append("$.data: a muscle is primary or secondary, not both")
    for key in ("date", "start", "end"):
        if isinstance(d.get(key), str) and c in ("challenge", "drop", "event") and not _real_date(d[key]):
            errs.append(f"$.data.{key}: a real calendar date")
    if c == "challenge" and not errs and d["start"] > d["end"]:
        errs.append("$.data: start is not after end")
    # Revision 5 (phase 17): a lesson's source is a page or a minute, not both; an outline's lesson ids are unique.
    if c == "lesson" and "page" in d.get("source", {}) and "minute" in d.get("source", {}):
        errs.append("$.data.source: a page or a minute, not both")
    if c == "lesson" and len(d.get("body_md", "").encode("utf-8")) > LESSON_BODY_BYTES:
        errs.append(f"$.data.body_md: at most {LESSON_BODY_BYTES} UTF-8 bytes")
    if c == "course_outline" and _dup(x["id"] for mod in d["modules"] for x in mod["lessons"]):
        errs.append("$.data.modules: lesson ids are unique")
    # Revision 6 (phase 23): a proposal's times are real, its material comes with its sha256, and the rest of
    # proposal-v1 (text, expiry window, stamps) is proposal.py's.
    if c == "proposal":
        from .proposal import real_at, real_utc
        for i, x in enumerate(d["items"]):
            if "at" in x and not real_at(x["at"]):
                errs.append(f"$.data.items[{i}].at: a real date or local date-time")
        if not real_utc(d["expires_at"]):
            errs.append("$.data.expires_at: a real UTC time")
        if ("material" in d["based_on"]) != ("material_sha256" in d["based_on"]):
            errs.append("$.data.based_on: material and material_sha256 go together")
    return errs
