"""Space service offers: `fidune.offer.v1` (SSV-16/17/21/22/45, lead D-80; plan 20261219-2126 phase 23).

    problems(doc) -> ["[RULE] where: message", ...]     in check order; [] = accepted
    delivery_line(doc) -> str                            what the offer promises about when, as shown
    promise_defaults(doc) -> {complaint_days?, refund_decided_by?}   what the builder fills in from the kind (SSV-45)
    promise_lines(doc) -> [str, ...]                     the three promises as shown (SSV-45; one for a free offer)

The terms of a recurring service, kept as bought: an enrolment keeps the version it bought (SSV-17); the service
record holds no content (STD-69). A Space-table record validated by the plane and the app with the same vectors
(spec/vectors/offer-v1.json); it never reaches the enclave or a package (D-19 pattern). Check order: the schema
(`SSV-16.schema`; nothing else runs when it fails), the terms (`SSV-16.terms`), the three promises (`SSV-45.promises`,
`SSV-45.floor`), every text (`SSV-16.text`: `surface.clean_text`) and the basic level (`SSV-16.basic_time`).

- **Terms**: `weekday` only with `every: week`, `day` only with `every: month`; `first_on` a real date; a free offer
  has no credits or product; `credits` needs `credits` and no product; `membership` and `iap` need a `product` and no
  credits; `human` needs `delivers` creator or both.
- **members_only** (added 2026-12-22, W7; STQ-73, SPY-14, D-84, D-91): optional boolean, default false; additive, the
  format id is unchanged. A non-boolean is `SSV-16.schema`. It lives on this Space record, never in a package.
- **Three promises** (SSV-45, BRD-STU v0.14; added 2026-12-24, additive: the format id is unchanged and every free
  offer stays valid): what arrives and when (the delivery line and the allowance, already required); `complaint_days`,
  the days after each delivery to say something went wrong; `refund_decided_by`, who decides a refund. A paid offer
  (credits, membership, iap) needs both fields, else `SSV-45.promises`: "an offer without the three cannot be sent for
  review". `refund_decided_by` is fixed by the price kind (BRD-TRS addendum §D, BRD-PLN PNC-13): credits -> `fidune`,
  membership and iap (App Store products) -> `apple`; another value, or any value on a free offer, is
  `SSV-45.promises`. `complaint_days` is at least `COMPLAINT_FLOOR` = 14 (BRD-TRS TBC-03: 14 days for anything
  delivered), else `SSV-45.floor`: a creator can make the promise better, not worse. A free offer may state it (same
  floor).
- **Basic promises no time** (STV-37): a `basic` offer sets no `weekday`, `day` or `human`, and no text names a clock
  time (`CLOCK`: H[H]:MM, or H[H][:MM] with am/pm, on the text views and their NFKC forms); its delivery line is the fixed "Ready when you next open Fidune".
  A promised time on a pro offer is valid here; the plane refuses it while `ServiceScheduler` is off (D-80, Q56).
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .schema import validate

FORMAT = "fidune.offer.v1"
SPEC = Path(__file__).resolve().parent / "fidune-offer-v1.schema.json"
BASIC_LINE = "Ready when you next open Fidune"
TEXTS = ("title", "missing_info", "on_cancel", "on_missed")
PAID = ("credits", "membership", "iap")
COMPLAINT_FLOOR = 14                  # BRD-TRS TBC-03: 14 days for an answer, a file or anything delivered
REFUND_BY = {"credits": "fidune", "membership": "apple", "iap": "apple"}   # BRD-TRS addendum §D; BRD-PLN PNC-13
REFUND_LINE = {"fidune": "Fidune decides refunds for this", "apple": "Apple decides refunds for this"}  # PNC-13
# A clock time in creator text: 7:30, 07:30, 19:00, 7pm, 7 pm, 7:30am, 7 a.m. ASCII classes, no \b (port notes).
CLOCK = re.compile(r"(?i)(?<![0-9:])(?:[01]?[0-9]|2[0-3]):[0-5][0-9](?![0-9])"
                   r"|(?<![0-9:])(?:1[0-2]|0?[1-9])(?::[0-5][0-9])? ?(?:am|pm|a\.m\.|p\.m\.)(?![a-z])")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _real_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def problems(doc) -> list[str]:
    from . import rules
    from .surface import clean_text
    errs = validate(doc, _schema(), "$")
    if errs:
        return [f"[SSV-16.schema] {e}" for e in errs]
    out: list[str] = []
    rec, price = doc["recurs"], doc["price"]
    if "weekday" in rec and rec["every"] != "week":
        out.append("[SSV-16.terms] recurs.weekday: only with every 'week'")
    if "day" in rec and rec["every"] != "month":
        out.append("[SSV-16.terms] recurs.day: only with every 'month'")
    if not _real_date(rec["first_on"]):
        out.append("[SSV-16.terms] recurs.first_on: a real date")
    kind = price["kind"]
    if kind == "free" and ("credits" in price or "product" in price):
        out.append("[SSV-16.terms] price: a free offer has no credits or product")
    if kind == "credits" and ("credits" not in price or "product" in price):
        out.append("[SSV-16.terms] price: a credits offer has credits and no product")
    if kind in ("membership", "iap") and ("product" not in price or "credits" in price):
        out.append(f"[SSV-16.terms] price: a {kind} offer has a product and no credits")
    if "human" in doc and doc["delivers"] == "agent":
        out.append("[SSV-16.terms] human: a human review or reply needs delivers 'creator' or 'both'")
    if kind in PAID:
        for k in ("complaint_days", "refund_decided_by"):
            if k not in doc:
                out.append(f"[SSV-45.promises] {k}: a paid offer states it (SSV-45: the three promises)")
        if "refund_decided_by" in doc and doc["refund_decided_by"] != REFUND_BY[kind]:
            out.append(f"[SSV-45.promises] refund_decided_by: a {kind} offer's refunds are decided by "
                       f"'{REFUND_BY[kind]}' (BRD-TRS §D)")
    elif "refund_decided_by" in doc:
        out.append("[SSV-45.promises] refund_decided_by: a free offer has nothing to refund")
    if "complaint_days" in doc and doc["complaint_days"] < COMPLAINT_FLOOR:
        out.append(f"[SSV-45.floor] complaint_days: at least {COMPLAINT_FLOOR} (BRD-TRS TBC-03); more is fine, "
                   "never less")
    for k in TEXTS:
        if not clean_text(doc[k]):
            out.append(f"[SSV-16.text] {k}: no markup, link, control or bidi character")
    if doc["level"] == "basic":
        for k in ("weekday", "day"):
            if k in rec:
                out.append(f"[SSV-16.basic_time] recurs.{k}: a basic offer promises no day or time (STV-37)")
        if "human" in doc:
            out.append("[SSV-16.basic_time] human: a basic offer promises no review or reply time (STV-37)")
        for k in TEXTS:
            if any(CLOCK.search(v) for v in clock_views(doc[k])):
                out.append(f"[SSV-16.basic_time] {k}: a basic offer names no clock time (STV-37)")
    return out


def clock_views(text: str) -> tuple:
    """The text views (rules.views) and their NFKC forms, so fullwidth or other compatibility digits and colons
    ("\uff17\uff1a\uff13\uff10") read as a clock time too."""
    from . import rules
    vs = rules.views(text)
    return vs + tuple(unicodedata.normalize("NFKC", v) for v in vs)


def rule_ids(doc) -> list[str]:
    return sorted({p[1:p.index("]")] for p in problems(doc)})


def promise_defaults(doc: dict) -> dict:
    """What the builder fills in from the kind of offer (SSV-45): a paid offer gets the floor and its price kind's
    refund decider; a free offer gets nothing (its one promise is the delivery line)."""
    kind = doc["price"]["kind"]
    return {"complaint_days": COMPLAINT_FLOOR, "refund_decided_by": REFUND_BY[kind]} if kind in PAID else {}


def promise_lines(doc: dict) -> list[str]:
    """The promises as shown before enrolling, for an accepted offer: the delivery line with the allowance, then the
    days to complain and who decides a refund when stated."""
    runs = doc["allowance"]["runs"]
    out = [f"{delivery_line(doc)}. Up to {runs} {'run' if runs == 1 else 'runs'} each "
           f"{doc['recurs']['every']}; a failed run uses none"]
    if "complaint_days" in doc:
        out.append(f"{doc['complaint_days']} days after each delivery to say something went wrong")
    if "refund_decided_by" in doc:
        out.append(REFUND_LINE[doc["refund_decided_by"]])
    return out


def delivery_line(doc: dict) -> str:
    """The fixed line about when: basic is always BASIC_LINE; pro names the cadence it declares."""
    rec = doc["recurs"]
    if doc["level"] == "basic":
        return BASIC_LINE
    if rec["every"] == "week":
        return f"Every {WEEKDAYS[rec['weekday']]}" if "weekday" in rec else "Every week"
    return f"Every month on day {rec['day']}" if "day" in rec else "Every month"
