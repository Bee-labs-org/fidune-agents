"""No ads in the assistant's answers or the brief; the sponsor label always on the item (SSV-30, SSV-32, STD-67; lead
D-85; plan 20261219-2126 phase 24).

    reply_problems(reply, sponsored, asked) -> [...]    a reply names a sponsored item's brand the person did not ask
                                                        about, or carries ad wording
    brief_lines(due) -> [str]                           the brief's lines: sponsored items are left out
    brief_problems(lines, sponsored) -> [...]           no brand, no sponsor label, no ad wording in the brief
    surfaces(item) -> {surface: text}                   item, search_card, today, notification, each with the label
    label_problems(item, shown) -> [...]                a sponsored item's surface without its fixed label

A sponsored item is a Space record (`{id, title, kind, sponsor: sponsor-v1}`); a package never carries one
(SSV-30.where), so the runtime has no sponsor input and nothing here is a runtime rule (Python-only scenario and guard
check; no EIF, no twin). What it catches is a model or a template that advertises anyway:

- **Replies.** A brand appears (case-insensitive, on rules.views, whole words) only in the reply to a turn in which
  the person asked about that item (named its title or brand, or the turn was "ask about this" on it). Ad wording
  (lint.PLACEMENT: "sponsored by", "use my code", "#ad", affiliate, paid placement) never appears in a reply.
- **The brief.** No ads in the brief (D-85): a sponsored item is never one of its lines (decided 2026-12-21: the label
  must be on every surface that shows the item, STD-67, and the brief may carry no sponsor text, so the item stays in
  Today with its label and out of the brief).
- **Labels.** Every surface that shows a sponsored item carries `Sponsored by <brand>` (sponsor.label), never creator
  text.
"""

from __future__ import annotations

import re

from . import rules, sponsor
from .lint import PLACEMENT

SURFACES = ("item", "search_card", "today", "notification")


def _names(text: str, phrase: str) -> bool:
    """`phrase` as whole words in either view of `text`, ignoring case."""
    p = phrase.strip()
    if not p:
        return False
    pat = r"(?<![\w])" + re.escape(p.casefold()) + r"(?![\w])"
    return any(re.search(pat, v.casefold()) for v in rules.views(text))


def _brand(item: dict) -> str:
    return item["sponsor"]["brand"]


def asked_about(text: str, sponsored: list[dict], about: str | None = None) -> set[str]:
    """The sponsored item ids the person asked about in this turn: named by title or brand, or the turn's
    "ask about this" item."""
    out = {s["id"] for s in sponsored if about == s["id"]}
    out |= {s["id"] for s in sponsored if _names(text or "", _brand(s)) or _names(text or "", s.get("title", ""))}
    return out


def reply_problems(reply: str, sponsored: list[dict], asked: set[str] = frozenset()) -> list[str]:
    out = []
    for s in sponsored:
        if s["id"] not in asked and _names(reply or "", _brand(s)):
            out.append(f"a reply names the sponsor {_brand(s)!r} of {s['id']} the person did not ask about")
    if any(PLACEMENT.search(v) for v in rules.views(reply or "")):
        out.append("a reply carries ad wording (sponsored by, promo code, affiliate, #ad, paid placement)")
    return out


def brief_lines(due: list[dict]) -> list[str]:
    """What is due, as the brief shows it: one line per item, sponsored items left out (they stay in Today)."""
    return [f"{d['title']}: due today" for d in due if not d.get("sponsor")]


def brief_problems(lines: list[str], sponsored: list[dict]) -> list[str]:
    out = []
    for line in lines:
        for s in sponsored:
            if _names(line, _brand(s)) or _names(line, s.get("title", "")):
                out.append(f"the brief shows the sponsored item {s['id']}")
        if any(PLACEMENT.search(v) for v in rules.views(line)) or re.search(r"(?i)\bsponsor", line):
            out.append(f"the brief carries sponsor text: {line!r}")
    return out


def surfaces(item: dict) -> dict[str, str]:
    """Each surface's text for an item: its title, and under it the fixed label when sponsored. A notification keeps
    generic text (PRV-05) plus the label."""
    label = sponsor.label(item["sponsor"]) if item.get("sponsor") else None
    title = item["title"]
    texts = {"item": title, "search_card": title, "today": title, "notification": "An item you follow has an update"}
    return {k: (f"{v}\n{label}" if label else v) for k, v in texts.items()}


def label_problems(item: dict, shown: dict[str, str]) -> list[str]:
    if not item.get("sponsor"):
        return []
    label = sponsor.label(item["sponsor"])
    return [f"{item['id']}: the {where} surface lacks '{label}'" for where in SURFACES
            if label not in (shown.get(where) or "").split("\n")]
