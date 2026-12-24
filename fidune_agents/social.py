"""Social content a personal Space shows from the platforms' own frames (B129; BRD-STU STD-88, SPC-37 to SPC-45).

    platforms()                      -> the list (social-platforms.json, a byte copy of the cloud's
                                        control-plane/src/social-platforms.json; spec/vectors/social-platforms-v1.json)
    id_ok(provider, kind, id)        -> bool   (the cloud's social.ts socialIdOk: a platform in force, one of its kinds)
    parse_link(url)                  -> {"provider", "kind", "id"} | {"err": "embed_script" | "unknown"}
                                        (the cloud's social.ts parseSocialLink)

Pure, no network. These items go into a personal Space's Showcase (`fidune.userspace.v1` `showcase.media`), which
the owner edits in the Fidune app; an experience or agent package keeps the narrower SPC-13 list (media.py). Follower
numbers are never part of a Space doc: the app and the server read or verify them (SPC-40 to SPC-43).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FORMAT = "fidune.social-platforms.v1"
FILE = Path(__file__).resolve().parent / "social-platforms.json"
MAX_ID = 120
MAX_LINK = 2048
_NAMED = re.compile(r"\(\?<(?=[A-Za-z])")  # JS `(?<name>` -> Python `(?P<name>`; lookbehinds `(?<=` `(?<!` untouched


def _py(pattern: str) -> re.Pattern:
    """A JS pattern of the list as Python: named groups renamed, and the final `$` as `\\Z` (JS `$` without the m flag
    never matches before a trailing newline; Python's does)."""
    p = _NAMED.sub("(?P<", pattern)
    if p.endswith("$") and not p.endswith("\\$"):
        p = p[:-1] + r"\Z"
    return re.compile(p)


@lru_cache(maxsize=1)
def platforms() -> list[dict]:
    doc = json.loads(FILE.read_text(encoding="utf-8"))
    if doc.get("format") != FORMAT or not isinstance(doc.get("platforms"), list):
        raise ValueError("social-platforms.json: not fidune.social-platforms.v1")
    out = []
    for p in doc["platforms"]:
        kinds = {k: {"id": _py(v["id"]), "links": [_py(x) for x in v["links"]]} for k, v in p["kinds"].items()}
        out.append({"id": p["id"], "name": p["name"], "on": p["on"] is True, "kinds": kinds, "followers": p["followers"]})
    return out


def in_force() -> list[dict]:
    return [p for p in platforms() if p["on"]]


def id_ok(provider: object, kind: object, media_id: object) -> bool:
    p = next((x for x in in_force() if x["id"] == provider), None)
    k = p["kinds"].get(kind) if p and isinstance(kind, str) else None
    return bool(k) and isinstance(media_id, str) and len(media_id) <= MAX_ID and k["id"].search(media_id) is not None


def parse_link(text: object) -> dict:
    if not isinstance(text, str) or len(text) > MAX_LINK:
        return {"err": "unknown"}
    s = text.strip()
    if re.search(r"[<>]", s) or s.lower().startswith("javascript:"):
        return {"err": "embed_script"}
    for p in in_force():
        for kind, k in p["kinds"].items():
            for rx in k["links"]:
                m = rx.search(s)
                g = m.groupdict() if m else {}
                if not g.get("id"):
                    continue
                media_id = g["id"] + (g.get("id2") or "")
                if k["id"].search(media_id):
                    return {"provider": p["id"], "kind": kind, "id": media_id}
    return {"err": "unknown"}
