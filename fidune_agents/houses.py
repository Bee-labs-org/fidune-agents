"""Fidune house templates (houses/room, houses/shelf; spec/space-sdk.md "Houses", SPC-24).

    place_problems(text) -> ["[SPC-24.place] ..."]     # the text of a house's place.js
    check(folder) -> hosted.Result with place problems added

A house template is a hosted bundle (kind house) whose placement is `place.js`: exactly
`export default <JSON object>;` and a final newline, the object `{"items": [{"slot", "experience", "label"}]}`. It is a
module, not place.json, because the player's CSP (connect-src 'none') blocks fetching JSON; it stays JSON after the
fixed prefix so the portal and tools edit it as JSON.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import hosted

PREFIX, SUFFIX = "export default ", ";\n"
MAX_ITEMS = 24
MAX_LABEL = 40
_EXP = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")


def place_problems(text: str) -> list[str]:
    def bad(msg: str) -> list[str]:
        return [f"[SPC-24.place] place.js: {msg}"]
    if not (text.startswith(PREFIX) and text.endswith(SUFFIX)):
        return bad(f"must be exactly `{PREFIX}{{…}}{SUFFIX.strip()}` and a final newline")
    try:
        doc = json.loads(text[len(PREFIX):-len(SUFFIX)])
    except ValueError:
        return bad("the object after `export default` is not JSON")
    if not isinstance(doc, dict) or set(doc) != {"items"} or not isinstance(doc["items"], list):
        return bad('the object is {"items": [...]}')
    items = doc["items"]
    if len(items) > MAX_ITEMS:
        return bad(f"{len(items)} items; at most {MAX_ITEMS}")
    out, slots = [], set()
    for i, it in enumerate(items):
        if not isinstance(it, dict) or set(it) != {"slot", "experience", "label"}:
            out += bad(f"items[{i}] is exactly {{slot, experience, label}}")
            continue
        s, e, label = it["slot"], it["experience"], it["label"]
        if not isinstance(s, int) or isinstance(s, bool) or not 1 <= s <= MAX_ITEMS or s in slots:
            out += bad(f"items[{i}].slot is a whole number 1..{MAX_ITEMS}, each slot once")
        slots.add(s)
        if not isinstance(e, str) or not _EXP.fullmatch(e):
            out += bad(f"items[{i}].experience is an experience id")
        if not isinstance(label, str) or not label.strip() or len(label) > MAX_LABEL:
            out += bad(f"items[{i}].label is 1..{MAX_LABEL} characters")
    return out


def check(folder: str | Path) -> hosted.Result:
    r = hosted.scan(folder)
    place = Path(folder) / "place.js"
    extra = place_problems(place.read_text(encoding="utf-8")) if place.is_file() else \
        ["[SPC-24.place] place.js: missing (a house template places its items there)"]
    if extra:
        r.problems.extend(extra)
        r.digest = None
    return r
