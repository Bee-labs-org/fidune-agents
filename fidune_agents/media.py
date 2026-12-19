"""Featured media by reference (BRD-STU SPC-13): a pasted URL becomes `{provider, kind, id}`, never a URL or markup.

    parse(url)                  -> {"provider", "kind", "id"} | None   (None: "use a link instead")
    valid_id(provider, kind, id) -> bool                                (the rule SPC-13.media patterns)

Pure parsing, no network: the validator and `python3 -m fidune_agents media <url>` never fetch anything. The id
patterns below are the one source for the validator; the app (phase 05) and cloud floor use the same regexes.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

# (provider, kind) -> id pattern. Any other pair is refused (a TikTok "video" is a `post`; YouTube has no posts).
PATTERNS = {
    ("youtube", "video"): r"^[A-Za-z0-9_-]{11}$",
    ("youtube", "playlist"): r"^[A-Za-z0-9_-]{13,64}$",
    ("tiktok", "post"): r"^[0-9]{8,25}$",
    # W2-09: a file uploaded to Fidune, named by its sha256 (lowercase hex), with rights (never parsed from a URL).
    ("fidune", "image"): r"^[0-9a-f]{64}$",
    ("fidune", "video"): r"^[0-9a-f]{64}$",
    ("fidune", "audio"): r"^[0-9a-f]{64}$",
}
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
SHORT_HOSTS = {"youtu.be"}
TIKTOK_HOSTS = {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}
_TIKTOK_PATH = re.compile(r"/@[A-Za-z0-9._]{1,64}/video/([0-9]{8,25})/?")


# Rights text (owner, release_ref): C0/C1 controls and bidi marks/overrides are refused anywhere (review 2026-12-20).
_RIGHTS_BAD = re.compile("[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def rights_text_ok(s: object) -> bool:
    """`rights.owner` / `rights.release_ref`: at least one visible character (rules.visible: not White_Space, a mark
    or a format character, so zero-width characters alone are refused, EIF-B L4), no control or bidi character.
    Shared by agent `content.media` (SNX-05.rights) and experience Fidune media."""
    from .rules import visible
    return isinstance(s, str) and visible(s) and not _RIGHTS_BAD.search(s)


def rights_problems(rights: dict, where: str) -> list[str]:
    return [f"[SNX-05.rights] {where}.rights.{k}: needs a visible character and no control or bidi character"
            for k in ("owner", "release_ref") if k in rights and not rights_text_ok(rights[k])]


def valid_id(provider: str, kind: str, media_id: str) -> bool:
    pattern = PATTERNS.get((provider, kind))
    return bool(pattern and isinstance(media_id, str) and re.search(pattern[:-1] + r"\Z", media_id))


def _found(provider: str, kind: str, media_id: str | None) -> dict | None:
    if media_id is not None and valid_id(provider, kind, media_id):
        return {"provider": provider, "kind": kind, "id": media_id}
    return None


def parse(url: str) -> dict | None:
    """youtube.com/watch?v=ID, youtu.be/ID, youtube.com/shorts/ID (videos), youtube.com/playlist?list=ID, and
    tiktok.com/@name/video/ID (posts). http or https, or no scheme; anything else (embed markup, other hosts,
    other paths, credentials, a port, an empty port `host:`, percent-encoding in the path or in the `v`/`list`
    value) gives None. Nothing is percent-decoded: an id is taken as written."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or any(ch.isspace() for ch in url) or "<" in url or ">" in url:
        return None
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or parts.username or parts.password or port is not None:
        return None
    if ":" in parts.netloc or "%" in parts.path:  # an empty port ("youtu.be:/…"); a percent-encoded path
        return None
    host = (parts.hostname or "").lower()
    path, query = parts.path, parse_qs(parts.query)

    def one(key: str) -> str | None:
        values = query.get(key, [])
        raw = [p.partition("=")[2] for p in parts.query.split("&") if p.partition("=")[0] == key]
        if any("%" in v or "+" in v for v in raw):  # never decode the id: "%51" is not "Q"
            return None
        return values[0] if len(values) == 1 else None

    if host in SHORT_HOSTS:
        m = re.fullmatch(r"/([^/]+)/?", path)
        return _found("youtube", "video", m.group(1)) if m else None
    if host in YOUTUBE_HOSTS:
        if path in ("/watch", "/watch/"):
            return _found("youtube", "video", one("v"))
        if path in ("/playlist", "/playlist/"):
            return _found("youtube", "playlist", one("list"))
        m = re.fullmatch(r"/shorts/([^/]+)/?", path)
        return _found("youtube", "video", m.group(1)) if m else None
    if host in TIKTOK_HOSTS:
        m = _TIKTOK_PATH.fullmatch(path)
        return _found("tiktok", "post", m.group(1)) if m else None
    return None
