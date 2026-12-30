"""Review scheduler vectors (plan 20261219-2126 phase 11): spec/vectors/review-v1.json.

    fidune.review-vectors.v1: every case is one of
      {name, kind: "new",      id, today,             expect: card | "error", why}
      {name, kind: "schedule", card, grade, today,    expect: card | "error", why}
      {name, kind: "due",      deck, today,           expect: [id, ...] | "error", why}
    `fidune_agents/review.py` must give exactly `expect` ("error": the call is refused). The app's Swift scheduler
    (app phase 15) runs the same file. Every expectation is written by hand; `cases()` raises if review.py disagrees.
"""

from __future__ import annotations

from fidune_agents import review

FORMAT = "fidune.review-vectors.v1"
ERR = "error"


def K(reps, interval, ease, lapses, due, cid="c1") -> dict:
    return {"id": cid, "reps": reps, "interval": interval, "ease": ease, "lapses": lapses, "due": due}


NEW = K(0, 0, 250, 0, "2027-01-01")
# Chains: (name, start card, [(grade, today, expected card after)], why). Each step is one case whose input card is the
# previous step's expectation, so every case stands alone.
CHAINS = [
    ("perfect", NEW, [(5, "2027-01-01", K(1, 1, 260, 0, "2027-01-02")),
                      (5, "2027-01-02", K(2, 6, 270, 0, "2027-01-08")),
                      (5, "2027-01-08", K(3, 16, 280, 0, "2027-01-24")),
                      (4, "2027-01-24", K(4, 45, 280, 0, "2027-03-10")),
                      (3, "2027-03-10", K(5, 126, 266, 0, "2027-07-14"))],
     "1 day, 6 days, then interval x ease (the ease before the answer), half up"),
    ("lapse", NEW, [(4, "2027-01-01", K(1, 1, 250, 0, "2027-01-02")),
                    (4, "2027-01-02", K(2, 6, 250, 0, "2027-01-08")),
                    (2, "2027-01-08", K(0, 1, 218, 1, "2027-01-09")),
                    (3, "2027-01-09", K(1, 1, 204, 1, "2027-01-10")),
                    (4, "2027-01-10", K(2, 6, 204, 1, "2027-01-16")),
                    (5, "2027-01-16", K(3, 12, 214, 1, "2027-01-28"))],
     "a wrong answer starts the card again and lowers the ease"),
    ("ease-floor", K(0, 0, 250, 0, "2027-02-01"),
     [(0, "2027-02-01", K(0, 1, 170, 1, "2027-02-02")),
      (0, "2027-02-02", K(0, 1, 130, 2, "2027-02-03")),
      (1, "2027-02-03", K(0, 1, 130, 3, "2027-02-04")),
      (3, "2027-02-04", K(1, 1, 130, 3, "2027-02-05")),
      (3, "2027-02-05", K(2, 6, 130, 3, "2027-02-11")),
      (3, "2027-02-11", K(3, 8, 130, 3, "2027-02-19")),
      (3, "2027-02-19", K(4, 10, 130, 3, "2027-03-01"))],
     "the ease never goes below 1.3"),
]
# Single steps: (name, card, grade, today, expect, why)
STEPS = [
    ("half-up", K(2, 5, 250, 0, "2027-01-01"), 4, "2027-01-01", K(3, 13, 250, 0, "2027-01-14"), "12.5 days is 13"),
    ("late-review", K(2, 6, 250, 0, "2027-01-01"), 5, "2027-01-10", K(3, 15, 260, 0, "2027-01-25"),
     "the next date counts from the day of the review"),
    ("early-review", K(3, 10, 250, 0, "2027-01-20"), 4, "2027-01-15", K(4, 25, 250, 0, "2027-02-09"),
     "an early review is scheduled the same way"),
    ("max-interval", K(5, 3000, 300, 0, "2030-01-01"), 5, "2030-01-01", K(6, 3650, 310, 0, "2039-12-30"),
     "at most 3650 days"),
    ("leap-day", K(1, 1, 250, 0, "2028-02-24"), 5, "2028-02-24", K(2, 6, 260, 0, "2028-03-01"), "2028 has 29 February"),
    ("new-grade-3", NEW, 3, "2027-01-01", K(1, 1, 236, 0, "2027-01-02"), "correct with effort"),
    ("new-grade-2", NEW, 2, "2027-01-01", K(0, 1, 218, 1, "2027-01-02"), "wrong on the first try"),
    ("new-grade-1", NEW, 1, "2027-01-01", K(0, 1, 196, 1, "2027-01-02"), "-54"),
    ("lapse-keeps-count", K(4, 40, 220, 2, "2027-05-01"), 0, "2027-05-01", K(0, 1, 140, 3, "2027-05-02"),
     "lapses add up"),
    ("grade-6", NEW, 6, "2027-01-01", ERR, "grades are 0 to 5"),
    ("grade-minus-1", NEW, -1, "2027-01-01", ERR, "grades are 0 to 5"),
    ("grade-float", NEW, 4.0, "2027-01-01", ERR, "a whole number"),
    ("grade-bool", NEW, True, "2027-01-01", ERR, "not a boolean"),
    ("grade-string", NEW, "4", "2027-01-01", ERR, "not a string"),
    ("today-short", NEW, 4, "2027-1-1", ERR, "YYYY-MM-DD"),
    ("today-not-a-day", NEW, 4, "2027-02-30", ERR, "a real date"),
    ("ease-below-floor", K(2, 6, 120, 0, "2027-01-01"), 4, "2027-01-01", ERR, "ease >= 130"),
    ("interval-over-max", K(2, 3651, 250, 0, "2027-01-01"), 4, "2027-01-01", ERR, "interval <= 3650"),
    ("negative-reps", K(-1, 1, 250, 0, "2027-01-01"), 4, "2027-01-01", ERR, "reps >= 0"),
    ("reps-bool", {**NEW, "reps": False}, 4, "2027-01-01", ERR, "a whole number"),
    ("missing-field", {k: v for k, v in NEW.items() if k != "lapses"}, 4, "2027-01-01", ERR, "every field"),
    ("extra-field", {**NEW, "front": "hola"}, 4, "2027-01-01", ERR, "no card text in the schedule state"),
    ("empty-id", {**NEW, "id": ""}, 4, "2027-01-01", ERR, "an id"),
    # Review 2026-12-19 (L2): bounds
    ("ease-at-max", K(3, 10, 1000, 0, "2027-01-01"), 5, "2027-01-01", K(4, 100, 1000, 0, "2027-04-11"), "ease stops at 10.0"),
    ("ease-over-max", K(3, 10, 1001, 0, "2027-01-01"), 5, "2027-01-01", ERR, "ease <= 1000"),
    ("reps-at-max", K(100000, 3650, 250, 0, "2027-01-01"), 5, "2027-01-01", K(100000, 3650, 260, 0, "2036-12-29"),
     "reps stop at 100000"),
    ("reps-over-max", K(100001, 1, 250, 0, "2027-01-01"), 5, "2027-01-01", ERR, "reps <= 100000"),
    ("answered-interval-0", K(2, 0, 250, 0, "2027-01-01"), 5, "2027-01-01", ERR, "reps > 0 needs interval >= 1"),
    ("due-past-9999", K(3, 3650, 250, 0, "9995-01-01"), 5, "9995-01-01", ERR, "a due date past 9999-12-31"),
]
NEWS = [
    ("new", "c9", "2027-03-05", K(0, 0, 250, 0, "2027-03-05", "c9"), "a new card is due the day it is added"),
    ("new-bad-date", "c9", "05/03/2027", ERR, "YYYY-MM-DD"),
]
DECK = [K(1, 1, 250, 0, "2027-01-05", "w1"), K(1, 1, 250, 0, "2027-01-03", "w2"), K(2, 6, 260, 0, "2027-01-05", "w3"),
        K(3, 16, 270, 0, "2027-01-09", "w4")]
DUES = [
    ("due-some", DECK, "2027-01-05", ["w2", "w1", "w3"], "by due date, then id"),
    ("due-none", DECK, "2027-01-02", [], "nothing due yet"),
    ("due-all", DECK, "2027-01-09", ["w2", "w1", "w3", "w4"], "everything due"),
    ("due-empty", [], "2027-01-05", [], "an empty deck"),
    ("due-duplicate-id", DECK + [K(0, 0, 250, 0, "2027-01-01", "w1")], "2027-01-05", ERR, "ids differ"),
    ("due-bad-today", DECK, "today", ERR, "YYYY-MM-DD"),
    ("due-bad-card", DECK + [{"id": "w5"}], "2027-01-05", ERR, "every card is checked"),
]


def _run(kind: str, case: dict):
    try:
        if kind == "new":
            return review.new_card(case["id"], case["today"])
        if kind == "schedule":
            return review.schedule(case["card"], case["grade"], case["today"])
        return review.due(case["deck"], case["today"])
    except ValueError:
        return ERR


def cases() -> list[dict]:
    raw = []
    for name, start, steps, why in CHAINS:
        card = start
        for i, (grade, today, want) in enumerate(steps, 1):
            raw.append({"name": f"{name}-{i}", "kind": "schedule", "card": card, "grade": grade, "today": today,
                        "expect": want, "why": why})
            card = want
    for name, card, grade, today, want, why in STEPS:
        raw.append({"name": name, "kind": "schedule", "card": card, "grade": grade, "today": today, "expect": want,
                    "why": why})
    for name, cid, today, want, why in NEWS:
        raw.append({"name": name, "kind": "new", "id": cid, "today": today, "expect": want, "why": why})
    for name, deck, today, want, why in DUES:
        raw.append({"name": name, "kind": "due", "deck": deck, "today": today, "expect": want, "why": why})
    names = set()
    for c in raw:
        if c["name"] in names:
            raise AssertionError(f"duplicate review vector {c['name']}")
        names.add(c["name"])
        got = _run(c["kind"], c)
        if got != c["expect"]:
            raise AssertionError(f"review vector {c['name']}: review.py gives {got!r}, the vector says {c['expect']!r}")
    return raw
