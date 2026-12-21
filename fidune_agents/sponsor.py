"""Sponsor marks: `sponsor-v1` (SSV-30..32, STD-67, lead D-85; plan 20261219-2126 phase 23).

    problems(sponsor, where="sponsor") -> ["[RULE] where: message", ...]    [] = accepted
    where_problems(owner, where="sponsor") -> [...]                         SSV-30.where
    label(sponsor) -> "Sponsored by <brand>"

`{brand 1..60, category}`. The label is a fixed template, never creator text, shown on the item, its search card,
Today and notifications; ranking never reads it (D-75, D-85). The brand is clean surface text (`surface.clean_text`),
visible and without White_Space at either end. Regulated categories are refused until counsel STV-45
(SSV-30.regulated). A sponsor may sit on an experience (kind `experience`; a `daily_challenge` is a challenge), a
publication or a series; never on a Space, an offer or a package (SSV-30.where). A Space-side format: the plane and the
app validate it (spec/vectors/sponsor-v1.json); it never reaches the enclave (D-19 pattern).
"""

from __future__ import annotations

import json
from pathlib import Path

from .schema import validate

FORMAT = "sponsor-v1"
SPEC = Path(__file__).resolve().parent / "fidune-sponsor-v1.schema.json"
REGULATED = ("alcohol", "gambling", "tobacco", "medicines", "financial")
OWNERS = ("experience", "publication", "series")
LABEL = "Sponsored by {brand}"


def schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def categories() -> list[str]:
    return list(schema()["properties"]["category"]["enum"])


def problems(sponsor, where: str = "sponsor") -> list[str]:
    from . import rules
    from .surface import clean_text
    errs = validate(sponsor, schema(), "$")
    if errs:
        return [f"[SSV-30.schema] {where}{e[1:]}" for e in errs]
    out = []
    brand = sponsor["brand"]
    if not clean_text(brand) or not rules.visible(brand) or rules.trim(brand) != brand:
        out.append(f"[SSV-30.text] {where}.brand: visible, trimmed, no markup, link, control or bidi character")
    if sponsor["category"] in REGULATED:
        out.append(f"[SSV-30.regulated] {where}.category: '{sponsor['category']}' is a regulated category (STV-45)")
    return out


def where_problems(owner: str, where: str = "sponsor") -> list[str]:
    """`owner`: what carries the mark: experience, space, publication, series, offer or package."""
    if owner in OWNERS:
        return []
    return [f"[SSV-30.where] {where}: a sponsor mark is allowed on {list(OWNERS)}, not on a {owner}"]


def label(sponsor: dict) -> str:
    return LABEL.format(brand=sponsor["brand"])
