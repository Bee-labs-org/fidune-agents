"""SRA-07.reserved_name (BRD-STU SRA-07, spec 099-ip AC06 and AC14): names only Fidune may use.

"Fidune [name]" is for official services only (today, Fidune Support). Nobody else may use "Fidune" or "official" in
the name of an agent, or a name that sounds like Fidune's support ("Support Team", "Customer Care"); "Grief Support
Circle" is fine. The server's submit check gives the same verdict (it answers `reserved_name`), and the Rust crate
answers the same id; the ports read text the same way, so a change to the rule is a change to every port.

A name is read as folded words: every \\p{Cf} and Default_Ignorable code point (ignorable.py) removed, before and after
NFKC; then NFKD with every mark (M) removed; lowercased; the styled Latin letters NFKC keeps (small capitals, dotless
i, the negative circled and squared letters) read as the plain letter; the Cyrillic and Greek look-alikes read as the
Latin letter; words are runs of letters (L) and digits (N), and a run of one-letter words is joined ("F I D U N E").
It is reserved when:
  - a word holds "fidune" ("FiduneFit"), or a word is "official" or "helpdesk";
  - the whole name is "support" or "help";
  - every word is a support word and one of them is support, help, helpdesk, care, service or services ("Customer
    Care", "Care Team", "The Help Center"); a support word with a topic is fine ("Skin Care Coach");
  - "support" or "help" is followed by team, staff, desk, center, centre, agent, agents or line, or "support" follows
    customer, tech, technical or it.

Checked (the open validator, on by default): an agent's name and its "by" name (creator.name); an experience's or a
Space's "by" name (its own name goes to a person through the server's Space review). Exempt: a package whose id is
under Fidune's prefix `ai.fidune` (the server refuses that prefix from every creator, `reserved_id`, so no creator
can use the exemption).
"""

from __future__ import annotations

import re
import unicodedata

from .ignorable import IGNORABLE_SET

# Look-alike letters read as the Latin letter (after lowercasing).
CONFUSABLE = {
    # Cyrillic
    "а": "a", "в": "b", "с": "c", "е": "e", "ё": "e", "һ": "h", "н": "h", "і": "i", "ї": "i", "ј": "j",
    "к": "k", "ӏ": "l", "м": "m", "о": "o", "р": "p", "ԛ": "q", "ѕ": "s", "т": "t", "у": "y", "ԝ": "w",
    "х": "x", "ү": "y", "ԁ": "d",
    # Greek
    "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "κ": "k", "μ": "m", "ν": "v", "ο": "o", "ρ": "p",
    "τ": "t", "υ": "u", "χ": "x", "γ": "y", "ζ": "z",
}
# Styled letters NFKC keeps: small capitals, dotless i, alpha, negative circled (U+1F150..) and squared (U+1F170..).
_SMALL_CAPS = "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ"
STYLED = {
    **{c: "abcdefghijklmnoprstuvwyz"[i] for i, c in enumerate(_SMALL_CAPS)},
    "ı": "i", "ɑ": "a",
    **{chr(0x1F150 + i): chr(97 + i) for i in range(26)},
    **{chr(0x1F170 + i): chr(97 + i) for i in range(26)},
}
_STYLED_TABLE = {ord(k): v for k, v in STYLED.items()}
_CONFUSABLE_TABLE = {ord(k): v for k, v in CONFUSABLE.items()}

DESK = {"team", "staff", "desk", "center", "centre", "agent", "agents", "line"}
BEFORE = {"customer", "tech", "technical", "it"}
CORE = {"support", "help", "helpdesk", "care", "service", "services"}
SUPPORT_WORDS = CORE | DESK | BEFORE | {"the", "our", "your", "and", "&"}

# Fidune's own id prefix: /^ai\.fidune(\.|$)/i
FIDUNE_ID = re.compile(r"ai\.fidune(?:\.|\Z)", re.IGNORECASE | re.ASCII)  # JS /i without u: ASCII case only


def _unseen(c: str) -> bool:
    return unicodedata.category(c) == "Cf" or ord(c) in IGNORABLE_SET


def _drop_unseen(s: str) -> str:
    return "".join(c for c in s if not _unseen(c))


def fold(s: str) -> str:
    """`s` folded: ignorables and marks removed, NFKC, lowercased, styled and look-alike letters read as Latin."""
    t = _drop_unseen(unicodedata.normalize("NFKC", _drop_unseen(s)))
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if unicodedata.category(c)[0] != "M").lower()
    return t.translate(_STYLED_TABLE).translate(_CONFUSABLE_TABLE)


def folded_words(s: str) -> list[str]:
    """The folded words: runs of letters (L) and digits (N) of `fold(s)`."""
    out: list[str] = []
    cur: list[str] = []
    for c in fold(s):
        if unicodedata.category(c)[0] in "LN":
            cur.append(c)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def _joined(words: list[str]) -> list[str]:
    out: list[str] = []
    run = False
    for w in words:
        one = len(w) == 1
        if one and run:
            out[-1] += w
        else:
            out.append(w)
        run = one
    return out


def reserved_name(name: str) -> bool:
    """True when `name` may not be a creator's agent, package or maker name (SRA-07)."""
    w = _joined(folded_words(name))
    if any("fidune" in x for x in w) or "official" in w or "helpdesk" in w:
        return True
    if len(w) == 1 and w[0] in ("support", "help"):
        return True
    if w and all(x in SUPPORT_WORDS for x in w) and any(x in CORE for x in w):
        return True
    for i, x in enumerate(w):
        if x in ("support", "help") and i + 1 < len(w) and w[i + 1] in DESK:
            return True
        if x == "support" and i > 0 and w[i - 1] in BEFORE:
            return True
    return False


def fidune_id(pkg_id) -> bool:
    """An id under Fidune's own prefix (`ai.fidune`): exempt from SRA-07.reserved_name."""
    return isinstance(pkg_id, str) and FIDUNE_ID.match(pkg_id) is not None


def check(manifest: dict, errors: list[str], agent: bool) -> None:
    """SRA-07.reserved_name on a manifest that passed its schema: creator.name always, the package's name when
    `agent` (as the server's submit check: the "by" name for every kind, the name for an agent)."""
    if fidune_id(manifest.get("id")):
        return
    creator = manifest.get("creator")
    by = creator.get("name") if isinstance(creator, dict) else None
    if isinstance(by, str) and reserved_name(by):
        errors.append(f"[SRA-07.reserved_name] manifest.creator.name: '{by}' is reserved for Fidune "
                      "(no \"Fidune\", \"official\" or support-desk name)")
    name = manifest.get("name")
    if agent and isinstance(name, str) and reserved_name(name):
        errors.append(f"[SRA-07.reserved_name] manifest.name: '{name}' is reserved for Fidune "
                      "(no \"Fidune\", \"official\" or support-desk name)")
