"""Spaced review of practice cards (plan 20261219-2126 phase 11; BRD-STU STD-19, lead decision D-10).

The reference the iPhone's scheduler matches (app phase 15). It runs on the device only: an agent emits
`flashcards` items (catalogue revision 4) and never sees the deck or the due dates. Pure functions, no clock: every
date is a `YYYY-MM-DD` input. Vectors: spec/vectors/review-v1.json.

The SM-2 rule (P. Wozniak, SuperMemo 2), in whole numbers so every port gives the same days:

  card    {id, reps, interval, ease, lapses, due}   ease in hundredths (250 = 2.5), interval in days
  new_card(id, today)  -> {reps 0, interval 0, ease 250, lapses 0, due today}
  schedule(card, grade, today), grade 0..5 (5 perfect, 3 correct with effort, 0..2 wrong):
      grade >= 3: interval = 1 when reps == 0, 6 when reps == 1, else (interval * ease + 50) // 100
                  (rounded half up), at most 3650; reps + 1
      grade <  3: reps = 0, interval = 1, lapses + 1 (a lapse starts the card again)
      then, for every grade, ease += 10 - (5 - grade) * (8 + (5 - grade) * 2), kept in 130..1000
      reps and lapses stop at 100000; a card with reps > 0 has interval >= 1; a due date past 9999-12-31 is refused
      (+10, 0, -14, -32, -54, -80 for grades 5..0; the interval above uses the ease before this answer)
      due = today + interval
  due(deck, today) -> the ids of the cards with due <= today, by due date then id
"""

from __future__ import annotations

import re
from datetime import date, timedelta

EASE_START = 250
EASE_MIN = 130
EASE_MAX = 1000          # review 2026-12-19 (L2): bounded, so no port overflows
MAX_INTERVAL = 3650
MAX_COUNT = 100000       # reps and lapses
DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
FIELDS = ("id", "reps", "interval", "ease", "lapses", "due")


def _day(s) -> date:
    if not isinstance(s, str) or not DATE.match(s):
        raise ValueError("a date is YYYY-MM-DD")
    return date.fromisoformat(s)


def _whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def check_card(card) -> None:
    if not isinstance(card, dict) or set(card) != set(FIELDS):
        raise ValueError(f"a card is {{{', '.join(FIELDS)}}}")
    if not isinstance(card["id"], str) or not card["id"]:
        raise ValueError("id is a non-empty string")
    for k in ("reps", "interval", "lapses"):
        if not _whole(card[k]) or card[k] < 0:
            raise ValueError(f"{k} is a whole number >= 0")
    if card["reps"] > MAX_COUNT or card["lapses"] > MAX_COUNT:
        raise ValueError(f"reps and lapses are at most {MAX_COUNT}")
    if not _whole(card["ease"]) or not EASE_MIN <= card["ease"] <= EASE_MAX:
        raise ValueError(f"ease is a whole number from {EASE_MIN} to {EASE_MAX}")
    if card["interval"] > MAX_INTERVAL:
        raise ValueError(f"interval is at most {MAX_INTERVAL}")
    if card["reps"] > 0 and card["interval"] < 1:
        raise ValueError("a card already answered has an interval of at least 1")
    _day(card["due"])


def new_card(card_id: str, today: str) -> dict:
    card = {"id": card_id, "reps": 0, "interval": 0, "ease": EASE_START, "lapses": 0, "due": _day(today).isoformat()}
    check_card(card)
    return card


def schedule(card: dict, grade, today: str) -> dict:
    check_card(card)
    if not _whole(grade) or not 0 <= grade <= 5:
        raise ValueError("grade is a whole number from 0 to 5")
    day = _day(today)
    out = dict(card)
    if grade >= 3:
        if card["reps"] == 0:
            out["interval"] = 1
        elif card["reps"] == 1:
            out["interval"] = 6
        else:
            out["interval"] = min(MAX_INTERVAL, (card["interval"] * card["ease"] + 50) // 100)
        out["reps"] = min(MAX_COUNT, card["reps"] + 1)
    else:
        out["reps"], out["interval"], out["lapses"] = 0, 1, min(MAX_COUNT, card["lapses"] + 1)
    miss = 5 - grade
    out["ease"] = min(EASE_MAX, max(EASE_MIN, card["ease"] + 10 - miss * (8 + miss * 2)))
    try:
        out["due"] = (day + timedelta(days=out["interval"])).isoformat()
    except OverflowError:
        raise ValueError("the next date is past 9999-12-31") from None
    return out


def due(deck, today: str) -> list[str]:
    if not isinstance(deck, list):
        raise ValueError("a deck is a list of cards")
    for c in deck:
        check_card(c)
    ids = [c["id"] for c in deck]
    if len(set(ids)) != len(ids):
        raise ValueError("card ids differ")
    day = _day(today).isoformat()
    return [c["id"] for c in sorted(deck, key=lambda c: (c["due"], c["id"])) if c["due"] <= day]
