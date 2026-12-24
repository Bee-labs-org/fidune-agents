"""A creator's launch kit: `fidune.launch-kit.v1` (BRD-STU SGR-03, v0.14; added 2026-12-24).

    problems(doc) -> ["[RULE] where: message", ...]     in check order; [] = accepted
    texts(doc) -> [(where, text), ...]                  every text a person sees, for the personal-data scan

From the creator's own material, the Studio assistant drafts a note for their newsletter, a short video script, three
posts, picture cards, a line for their bio and answers to five common questions. The creator edits and posts them.
**Fidune never posts for them**: the kit is a file on the creator's side; nothing here uploads, publishes or sends it,
and no Fidune service receives it. Paid partnerships are labelled.

Check order: the schema (`SGR-03.schema`; nothing else runs when it fails), every text (`SGR-03.text`:
`surface.clean_text`: no markup, link, control or bidi character), the permanent link (`SGR-03.link`: the
newsletter, every post and the bio line carry `{space_link}`, which Fidune's permanent link by ID replaces, SGR-01;
no other link, so a username link that breaks never goes into print) and the label (`SGR-03.label`: with
`paid_partnership`, every piece people see carries "Paid partnership with <brand>"; 16 CFR 255).
"""

from __future__ import annotations

import json
from pathlib import Path

from .schema import validate

FORMAT = "fidune.launch-kit.v1"
SPEC = Path(__file__).resolve().parent / "fidune-launch-kit-v1.schema.json"
LINK = "{space_link}"
LINKED = ("newsletter", "bio_line")      # plus every post


def _schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def label(doc: dict) -> str | None:
    p = doc.get("paid_partnership")
    return f"Paid partnership with {p['brand']}" if p else None


def texts(doc: dict) -> list[tuple[str, str]]:
    out = [("newsletter", doc["newsletter"]), ("video_script", doc["video_script"])]
    out += [(f"posts[{i}]", t) for i, t in enumerate(doc["posts"])]
    for i, c in enumerate(doc["picture_cards"]):
        out += [(f"picture_cards[{i}].headline", c["headline"]), (f"picture_cards[{i}].line", c["line"])]
    out.append(("bio_line", doc["bio_line"]))
    for i, f in enumerate(doc["faq"]):
        out += [(f"faq[{i}].q", f["q"]), (f"faq[{i}].a", f["a"])]
    if "paid_partnership" in doc:
        out.append(("paid_partnership.brand", doc["paid_partnership"]["brand"]))
    return out


def problems(doc) -> list[str]:
    from .surface import clean_text
    errs = validate(doc, _schema(), "$")
    if errs:
        return [f"[SGR-03.schema] {e}" for e in errs]
    out: list[str] = []
    for where, t in texts(doc) + [(f"made_from[{i}]", m) for i, m in enumerate(doc["made_from"])]:
        if not clean_text(t):
            out.append(f"[SGR-03.text] {where}: no markup, link, control or bidi character (the Space's link is "
                       f"written {LINK})")
    for where in list(LINKED) + [f"posts[{i}]" for i in range(len(doc["posts"]))]:
        t = doc["posts"][int(where[6:-1])] if where.startswith("posts[") else doc[where]
        if LINK not in t:
            out.append(f"[SGR-03.link] {where}: carries {LINK}, the Space's permanent link (SGR-01)")
    lab = label(doc)
    if lab:
        pieces = [("newsletter", doc["newsletter"]), ("video_script", doc["video_script"])]
        pieces += [(f"posts[{i}]", t) for i, t in enumerate(doc["posts"])]
        pieces += [(f"picture_cards[{i}].line", c["line"]) for i, c in enumerate(doc["picture_cards"])]
        for where, t in pieces:
            if lab not in t:
                out.append(f"[SGR-03.label] {where}: says {lab!r} (a paid partnership is labelled)")
    return out


def rule_ids(doc) -> list[str]:
    return sorted({p[1:p.index("]")] for p in problems(doc)})


# ---------------------------------------------------------------- filling the link (the creator's own step)

#: The Space's permanent link by its ID (SGR-01): `https://fidune.ai/s/<id>`, a personal Space `u-…` or a package
#: Space id. Never the `@name` address: a username can change, and a printed link must not break.
LINK_BASE = "https://fidune.ai/s/"


def link_problem(url: str) -> str | None:
    """Why `url` cannot fill {space_link}, or None."""
    from .experience import url_problem
    from .userspace import SPACE_ID, USPACE
    if not isinstance(url, str) or not url.startswith(LINK_BASE):
        return f"is not the Space's permanent link {LINK_BASE}<space id> (the Space screen in the app shows it)"
    rest = url[len(LINK_BASE):]
    if rest.startswith("@"):
        return "is a username address; use the permanent link by ID, which never breaks when a username changes (SGR-01)"
    if not (USPACE.fullmatch(rest) or SPACE_ID.fullmatch(rest)) or url_problem(url) is not None:
        return f"is not {LINK_BASE}<space id> with nothing after the id"
    return None


def filled(doc: dict, url: str) -> list[tuple[str, str]]:
    """Every text a person sees with {space_link} replaced by `url` (a kit that passes `problems`), ready to post.
    Raises ValueError when the kit fails its checks or the link is not the permanent link by ID."""
    errs = problems(doc)
    if errs:
        raise ValueError("\n".join(errs))
    why = link_problem(url)
    if why:
        raise ValueError(f"--link {why}")
    return [(where, t.replace(LINK, url)) for where, t in texts(doc) if where != "paid_partnership.brand"]
