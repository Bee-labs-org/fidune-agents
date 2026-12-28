"""The plain-text route: turn a Markdown "agent card" into an agent.json manifest.

A card is a Markdown file with a small front matter block and a few headed sections.
It is parsed by fixed rules (no AI), so the same card always gives the same manifest.
Fidune Studio's natural-language authoring would draft such a card for the creator to review.

    ---
    id: example.study-buddy
    version: 0.1.0
    name: Study Buddy
    summary: Quizzes you on your notes and keeps you on track.
    profile: lite
    category: learning
    creator: Jane Doe
    min_age: 18
    capabilities: memory.propose, card.show
    languages: en
    ai_label: Study Buddy is an AI, not a person.
    ---

    ## Instructions
    ...free text...

    ## Persona
    display_name: Bud
    relationship: friend
    traits: patient, upbeat

    ## Knowledge: How spaced repetition works
    ...free text...

    ## Starters
    - Quiz me on chapter 3

    ## Memory
    - exam_date (event, normal): the date of the user's next exam
"""

from __future__ import annotations

import re

_FIELD = re.compile(r"^\s*-\s*([a-z][a-z0-9_]*)\s*\(\s*([a-z]+)\s*,\s*([a-z]+)\s*\)\s*:\s*(.+)$")


class CardError(ValueError):
    pass


def _split_front_matter(text: str) -> tuple[dict, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise CardError("a card starts with a '---' front matter block")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise CardError("the front matter block has no closing '---'") from None
    meta = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if ":" not in raw:
            raise CardError(f"front matter line has no ':': {raw!r}")
        key, value = raw.split(":", 1)
        meta[key.strip()] = value.strip()
    return meta, "\n".join(lines[end + 1:])


def _sections(body: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    title, buf = None, []
    for line in body.splitlines():
        if line.startswith("## "):
            if title is not None:
                out.append((title, "\n".join(buf).strip()))
            title, buf = line[3:].strip(), []
        elif title is not None:
            buf.append(line)
    if title is not None:
        out.append((title, "\n".join(buf).strip()))
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "item"


def card_to_manifest(text: str) -> dict:
    meta, body = _split_front_matter(text)
    required = ["id", "name", "summary", "profile", "category", "creator", "min_age", "ai_label"]
    missing = [k for k in required if not meta.get(k)]
    if missing:
        raise CardError(f"front matter is missing: {', '.join(missing)}")
    try:
        min_age = int(meta["min_age"])
    except ValueError:
        raise CardError("min_age must be a whole number") from None
    try:
        reminder_minutes = int(meta.get("reminder_minutes", "180"))
    except ValueError:
        raise CardError("reminder_minutes must be a whole number") from None
    caps = [c.strip() for c in meta.get("capabilities", "").split(",") if c.strip()]
    manifest: dict = {
        "format": "fidune.agent.v1",
        "id": meta["id"],
        "version": meta.get("version", "0.1.0"),
        "name": meta["name"],
        "summary": meta["summary"],
        "profile": meta["profile"],
        "category": meta["category"],
        "creator": {"name": meta["creator"], "replies_by": meta.get("replies_by", "none")},
        "license": {"code": meta.get("code_license", "Apache-2.0"), "content": meta.get("content_license", "CC-BY-4.0")},
        "audience": {"min_age": min_age, "content_rating": meta.get("content_rating", "general")},
        "disclosure": {"ai_label": meta["ai_label"], "reminder_minutes": reminder_minutes},
        "requested_capabilities": caps,
        "safety": {"profile": meta.get("safety", "general")},
    }
    languages = [x.strip() for x in meta.get("languages", "").split(",") if x.strip()]
    if languages:  # SAG-15: optional, e.g. `languages: es, en`; absent stays absent
        manifest["languages"] = languages
    knowledge, starters, fields = [], [], []
    for title, content in _sections(body):
        lower = title.lower()
        if lower == "instructions":
            manifest["instructions"] = content
        elif lower == "persona":
            persona: dict = {}
            for line in content.splitlines():
                if ":" in line:
                    k, v = (s.strip() for s in line.split(":", 1))
                    persona[k] = [t.strip() for t in v.split(",") if t.strip()] if k in ("traits", "boundaries") else v
            manifest["persona"] = persona
        elif lower.startswith("knowledge:"):
            name = title.split(":", 1)[1].strip()
            knowledge.append({"id": _slug(name), "title": name, "text": content, "redistributable": True})
        elif lower == "starters":
            starters = [l.lstrip("- ").strip() for l in content.splitlines() if l.strip().startswith("-")]
        elif lower == "memory":
            for line in content.splitlines():
                if not line.strip():
                    continue
                m = _FIELD.match(line)
                if not m:
                    raise CardError(f"memory line should look like '- key (kind, sensitivity): description': {line!r}")
                key, kind, sensitivity, desc = m.groups()
                fields.append({"key": key, "kind": kind, "sensitivity": sensitivity, "description": desc.strip(), "export": True})
        else:
            raise CardError(f"unknown section '## {title}'")
    if knowledge:
        manifest["knowledge"] = knowledge
    if starters:
        manifest["ui"] = {"catalog": "fidune.native.v1", "views": ["chat"], "starters": starters}
    if fields:
        health = any(f["sensitivity"] == "health" for f in fields)
        manifest["memory"] = {"updates": "confirm_each" if health else "propose", "fields": fields}
    return manifest
