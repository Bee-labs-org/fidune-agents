"""A person's own Fidune Space: `fidune.userspace.v1` (BRD-STU STD-84, SPC-23, SPC-26, SPC-37 to SPC-45).

    problems(doc) -> [] | ["[userspace.<rule>] ..."]   (the first refusal, as the server answers it)
    rule_of(doc)  -> None | "<rule>"                     (the server's `bad_doc` rule)

A port of the cloud's control-plane/src/space-user.ts `readUserDoc` / `readHouse` (docs/api/space-wire.md §8.1,
§10.7): the same rule names (`format`, `keys`, `size`, `name`, `about`, `text`, `cover`, `accent`, `media`,
`media_id`, `link`, `link_url`, `title`, `dup`, `experience`, `agent`, `count`, `house`) checked in the same order,
replayed against the cloud's golden cases (tests/fixtures/uspace-refusals-v1.json, from the cloud's space-wire test).

The personal Space is **edited in the Fidune app** (Your Space), signed by the owner's Space key (`uspace_put`):
nothing here or in `push` uploads it. Use this to draft and check a doc the creator then enters in the app. Whether
each `play.experiences` id serves now, and whether a `house` `{exp}` is a live hosted house of this Space, is the
server's check at `uspace_put` (store reads), not this one. One approximation: the emoji ZWJ rule's
Extended_Pictographic set is a code point table here (Python's `re` has no \\p{...}); the golden cases pass.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from . import social
from .experience import url_problem

FORMAT = "fidune.userspace.v1"
FILE = "userspace.json"
MAX_DOC_BYTES = 6 * 1024
LIMITS = {"name": 60, "about": 300, "mediaTitle": 80, "linkTitle": 60, "url": 2048, "agent": 120,
          "media": 12, "links": 16, "experiences": 24, "agents": 12}
DOC_RULES = ("format", "keys", "size", "name", "about", "text", "cover", "accent", "media", "media_id", "link",
             "link_url", "title", "dup", "experience", "agent", "count", "house")
# space-schema.ts (SNX-06 accents, FORMAT.md cover symbols)
ACCENTS = ("blue", "green", "indigo", "mint", "orange", "pink", "purple", "red", "teal", "yellow")
COVER_SYMBOLS = ("star.fill", "flame.fill", "heart.fill", "bolt.fill", "leaf.fill", "book.fill", "chart.bar.fill",
                 "figure.run", "fork.knife", "brain.head.profile", "music.note", "sparkles")
AGENT_ID = re.compile(r"[a-z0-9]+(\.[a-z0-9-]+)+")
SPACE_ID = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")
#: A user Space id (server-made), and its hosted experience ids `<space>.h<n>` (hosted-publish.ts HOSTED_EXP).
USPACE = re.compile(r"u-[a-z2-7]{14}")
HOSTED_EXP = re.compile(r"(u-[a-z2-7]{14})\.h([1-9][0-9]{0,2})")
HOUSE_TEMPLATES = ("room", "shelf")
HOUSE_SLOTS = 24
_KIND = re.compile(r"[a-z]{2,12}")

# TEXT_BAD without the categories (checked with unicodedata): the separators, blank-looking letters, invisible marks
# and every space but U+0020.
_TEXT_BAD_CHARS = set("\u2028\u2029\u115F\u1160\u3164\uFFA0\u2800\u034F\u17B4\u17B5\u00A0\u1680\u202F\u205F\u3000") \
    | {chr(c) for c in range(0x180B, 0x1810)} | {chr(c) for c in range(0x2000, 0x200B)}
_VS = "\uFE00-\uFE0F"
_JS_SPACE = "\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"  # JS \s
_VS_BAD = re.compile(f"(?:^|[{_JS_SPACE}{_VS}])[{_VS}]")
# Extended_Pictographic (emoji-data.txt), as ranges.
_PICTO = ((0xA9, 0xA9), (0xAE, 0xAE), (0x203C, 0x203C), (0x2049, 0x2049), (0x2122, 0x2122), (0x2139, 0x2139),
          (0x2194, 0x2199), (0x21A9, 0x21AA), (0x231A, 0x231B), (0x2328, 0x2328), (0x2388, 0x2388), (0x23CF, 0x23CF),
          (0x23E9, 0x23F3), (0x23F8, 0x23FA), (0x24C2, 0x24C2), (0x25AA, 0x25AB), (0x25B6, 0x25B6), (0x25C0, 0x25C0),
          (0x25FB, 0x25FE), (0x2600, 0x2605), (0x2607, 0x2612), (0x2614, 0x2685), (0x2690, 0x2705), (0x2708, 0x2712),
          (0x2714, 0x2714), (0x2716, 0x2716), (0x271D, 0x271D), (0x2721, 0x2721), (0x2728, 0x2728), (0x2733, 0x2734),
          (0x2744, 0x2744), (0x2747, 0x2747), (0x274C, 0x274C), (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757),
          (0x2763, 0x2767), (0x2795, 0x2797), (0x27A1, 0x27A1), (0x27B0, 0x27B0), (0x27BF, 0x27BF), (0x2934, 0x2935),
          (0x2B05, 0x2B07), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50), (0x2B55, 0x2B55), (0x3030, 0x3030), (0x303D, 0x303D),
          (0x3297, 0x3297), (0x3299, 0x3299), (0x1F000, 0x1F0FF), (0x1F10D, 0x1F10F), (0x1F12F, 0x1F12F),
          (0x1F16C, 0x1F171), (0x1F17E, 0x1F17F), (0x1F18E, 0x1F18E), (0x1F191, 0x1F19A), (0x1F1AD, 0x1F1E5),
          (0x1F201, 0x1F20F), (0x1F21A, 0x1F21A), (0x1F22F, 0x1F22F), (0x1F232, 0x1F23A), (0x1F23C, 0x1F23F),
          (0x1F249, 0x1F3FA), (0x1F400, 0x1F53D), (0x1F546, 0x1F64F), (0x1F680, 0x1F6FF), (0x1F774, 0x1F77F),
          (0x1F7D5, 0x1F7FF), (0x1F80C, 0x1F80F), (0x1F848, 0x1F84F), (0x1F85A, 0x1F85F), (0x1F888, 0x1F88F),
          (0x1F8AE, 0x1F8FF), (0x1F90C, 0x1F93A), (0x1F93C, 0x1F945), (0x1F947, 0x1FAFF), (0x1FC00, 0x1FFFD))


def _picto(c: str) -> bool:
    o = ord(c)
    return any(a <= o <= b for a, b in _PICTO)


def _drop_emoji_zwj(s: str) -> str:
    """EMOJI_ZWJ: a U+200D directly between two pictographs (the first optionally followed by U+FE0F and/or a skin
    tone U+1F3FB..U+1F3FF) is removed before the TEXT_BAD test; any other ZWJ stays."""
    out = []
    for i, c in enumerate(s):
        if c == "\u200d" and i + 1 < len(s) and _picto(s[i + 1]):
            j = i - 1
            if j >= 0 and 0x1F3FB <= ord(s[j]) <= 0x1F3FF:
                j -= 1
            if j >= 0 and s[j] == "\ufe0f":
                j -= 1
            if j >= 0 and _picto(s[j]):
                continue
        out.append(c)
    return "".join(out)


def _well_formed(s: str) -> bool:
    return not any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def _text_bad(s: str) -> bool:
    for c in s:
        if unicodedata.category(c) in ("Cc", "Cf", "Co") or c in _TEXT_BAD_CHARS or 0xE0000 <= ord(c) <= 0xE007F:
            return True
    return False


def text_clean(s: str, lines: bool = False) -> bool:
    """Free text: well-formed, already NFC, no TEXT_BAD character (`about` may break lines with U+000A)."""
    if not _well_formed(s):
        return False
    if _text_bad(_drop_emoji_zwj(s.replace("\n", "") if lines else s)) or _VS_BAD.search(s):
        return False
    return s == unicodedata.normalize("NFC", s)


def _visible(s: str) -> bool:
    return any(unicodedata.category(c)[0] in "LNPS" for c in s)


class Refused(Exception):
    def __init__(self, rule: str):
        super().__init__(rule)
        self.rule = rule


def _bad(rule: str):
    raise Refused(rule)


def _exact(v: Any, keys: list[str]) -> dict:
    if not isinstance(v, dict):
        _bad("keys")
    if len(v) != len(keys) or any(k not in keys for k in v):
        _bad("keys")
    return v


def _within(s: Any, lo: int, hi: int) -> bool:
    return isinstance(s, str) and lo <= len(s) <= hi


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def canonical(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"))


def read(v: Any) -> dict:
    """The checked doc rebuilt in canonical key order, or Refused(rule): readUserDoc."""
    if not isinstance(v, dict) or v.get("format") != FORMAT:
        _bad("format")
    o = _exact(v, ["format", "name", "about", "cover", "accent", "showcase", "play"] + (["house"] if "house" in v else []))
    if not _within(o["name"], 1, LIMITS["name"]) or not _visible(o["name"]):
        _bad("name")
    if not _within(o["about"], 0, LIMITS["about"]):
        _bad("about")
    if not text_clean(o["name"]) or not text_clean(o["about"], True):
        _bad("text")
    cover = _exact(o["cover"], ["symbol"])
    if cover["symbol"] not in COVER_SYMBOLS:
        _bad("cover")
    if o["accent"] is not None and o["accent"] not in ACCENTS:
        _bad("accent")
    show = _exact(o["showcase"], ["media", "links"])
    play = _exact(o["play"], ["experiences", "agents"])
    if not isinstance(show["media"], list):
        _bad("media")
    if not isinstance(show["links"], list):
        _bad("link")
    if not isinstance(play["experiences"], list):
        _bad("experience")
    if not isinstance(play["agents"], list):
        _bad("agent")
    if len(show["media"]) > LIMITS["media"] or len(show["links"]) > LIMITS["links"] \
            or len(play["experiences"]) > LIMITS["experiences"] or len(play["agents"]) > LIMITS["agents"]:
        _bad("count")
    on = {p["id"] for p in social.in_force()}
    media = []
    for x in show["media"]:
        m = _exact(x, ["provider", "kind", "id", "title"])
        if not isinstance(m["provider"], str) or m["provider"] not in on or not isinstance(m["kind"], str) \
                or not _KIND.fullmatch(m["kind"]):
            _bad("media")
        if not social.id_ok(m["provider"], m["kind"], m["id"]):
            _bad("media_id")
        if not _within(m["title"], 1, LIMITS["mediaTitle"]):
            _bad("title")
        if not text_clean(m["title"]):
            _bad("text")
        media.append({"provider": m["provider"], "kind": m["kind"], "id": m["id"], "title": m["title"]})
    links = []
    for x in show["links"]:
        lk = _exact(x, ["title", "url"])
        if not _within(lk["title"], 1, LIMITS["linkTitle"]):
            _bad("title")
        if not text_clean(lk["title"]):
            _bad("text")
        if not isinstance(lk["url"], str) or len(lk["url"].encode("utf-16-le", "surrogatepass")) // 2 > LIMITS["url"] \
                or url_problem(lk["url"]) is not None:
            _bad("link_url")
        links.append({"title": lk["title"], "url": lk["url"]})
    experiences = [x if isinstance(x, str) and SPACE_ID.fullmatch(x) else _bad("experience") for x in play["experiences"]]
    agents = [x if isinstance(x, str) and len(x) <= LIMITS["agent"] and AGENT_ID.fullmatch(x) else _bad("agent")
              for x in play["agents"]]

    def dup(xs: list) -> bool:
        return len(set(xs)) != len(xs)
    if dup([(m["provider"], m["kind"], m["id"]) for m in media]) or dup([lk["url"] for lk in links]) \
            or dup(experiences) or dup(agents):
        _bad("dup")
    house = _house(o["house"], experiences) if "house" in o else None
    doc = {"format": FORMAT, "name": o["name"], "about": o["about"], "cover": {"symbol": cover["symbol"]},
           "accent": o["accent"], "showcase": {"media": media, "links": links},
           "play": {"experiences": experiences, "agents": agents}}
    if house is not None:
        doc["house"] = house
    if len(canonical(doc).encode("utf-8", "surrogatepass")) > MAX_DOC_BYTES:
        _bad("size")
    return doc


def _house(v: Any, experiences: list[str]) -> dict:
    if not isinstance(v, dict):
        _bad("house")
    keys = ",".join(sorted(v))
    if keys == "exp":
        return {"exp": v["exp"]} if isinstance(v["exp"], str) and SPACE_ID.fullmatch(v["exp"]) else _bad("house")
    if keys != "items,template" or v["template"] not in HOUSE_TEMPLATES or not isinstance(v["items"], list):
        _bad("house")
    if not 1 <= len(v["items"]) <= HOUSE_SLOTS:
        _bad("house")
    items = []
    for x in v["items"]:
        if not isinstance(x, dict) or ",".join(sorted(x)) != "exp,slot":
            _bad("house")
        if not _is_int(x["slot"]) or not 0 <= x["slot"] < HOUSE_SLOTS:
            _bad("house")
        if not isinstance(x["exp"], str) or x["exp"] not in experiences:
            _bad("house")
        items.append({"slot": x["slot"], "exp": x["exp"]})
    if len({i["slot"] for i in items}) != len(items):
        _bad("house")
    return {"template": v["template"], "items": items}


MESSAGES = {
    "format": "not a fidune.userspace.v1 doc",
    "keys": "a key is missing, unknown or in the wrong place (format, name, about, cover, accent, showcase, play, house)",
    "size": f"the canonical doc is over {MAX_DOC_BYTES} bytes",
    "name": f"the name is 1..{LIMITS['name']} characters with a visible letter, number, punctuation or symbol",
    "about": f"about is at most {LIMITS['about']} characters",
    "text": "a text holds a control, zero-width, bidi, private-use or odd space character, or is not NFC",
    "cover": f"cover.symbol is one of {', '.join(COVER_SYMBOLS)}",
    "accent": f"accent is null or one of {', '.join(ACCENTS)}",
    "media": "a Showcase item names a platform in force and one of its kinds (python3 -m fidune_agents media <url>)",
    "media_id": "a Showcase item's id is not that platform's id form",
    "link": "showcase.links is a list",
    "link_url": f"a link URL is https:// with a lowercase host name, at most {LIMITS['url']} characters",
    "title": f"a media title is 1..{LIMITS['mediaTitle']} characters, a link title 1..{LIMITS['linkTitle']}",
    "dup": "the same media item, link URL, experience or agent twice",
    "experience": "play.experiences holds experience ids (<space>.h<n> after publishing, or released package ids)",
    "agent": f"play.agents holds agent package ids (at most {LIMITS['agent']} characters)",
    "count": f"at most {LIMITS['media']} media, {LIMITS['links']} links, {LIMITS['experiences']} experiences and "
             f"{LIMITS['agents']} agents",
    "house": "house is {exp} or {template: room|shelf, items: [{slot 0..23, exp in play.experiences}]}",
}


def texts(doc: dict) -> list[tuple[str, str]]:
    """The texts a person reads (docTexts): name, about, media and link titles."""
    out = [("name", doc["name"]), ("about", doc["about"])]
    out += [(f"showcase.media[{i}].title", m["title"]) for i, m in enumerate(doc["showcase"]["media"])]
    out += [(f"showcase.links[{i}].title", lk["title"]) for i, lk in enumerate(doc["showcase"]["links"])]
    return out


def rule_of(doc: Any) -> str | None:
    try:
        read(doc)
    except Refused as e:
        return e.rule
    return None


def problems(doc: Any) -> list[str]:
    rule = rule_of(doc)
    return [] if rule is None else [f"[userspace.{rule}] {FILE}: {MESSAGES[rule]}"]
