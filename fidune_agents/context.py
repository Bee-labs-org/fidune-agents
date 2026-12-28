"""The turn's context envelope and pinned lines (contract 2026-12-14 §H: SRT-12 H1, SRT-16 H2).
Twin of cloud `enclave/runtime/src/studio/context.rs`; the pinned-line lexicon is shared with `studio-package`.

Budgets (H1): the input envelope is Lite 4,000 / Core 8,000 tokens, est_tokens = ceil(utf8_bytes / 3).

Fill order (each part is added whole or not at all):
  1. fixed prefix (platform rules, persona, instructions, safety rules)          always
  2. structured state (the platform context message)                            always
  3. pinned lines                                                               always (<= 12 x 300 characters)
  4. the message (+ items the person released for this turn, §I1)               always
  5. the last 4 history lines, newest first, while they fit
  6. passages (passages.select, inside the passage budget), while they fit
  7. older history lines, newest first, until the envelope is full (the first line that does not fit stops it)
History goes to the model in its original order.

Pinned lines (H2): no summarising model call. A person line whose folded tokens contain a lexicon phrase, or a
`lasting` line (audit12 A9: a floor red flag with no lexicon phrase too), is copied to `pinned` (at most 12 lines, each cut to 300 characters; an identical line already pinned is not added again). Matching
is on token sequences: " ".join(tokens(line)) padded with one space on each side contains " " + phrase + " ".
Past 12 lines (F9, audit11 F2, SRT-16 "compaction keeps explicit constraints", 2026-12-28): the oldest line that is not
`lasting` leaves; only when every line is lasting, the oldest. A lasting line names an allergy or an injury
(LASTING_LEXICON, a named subset of PIN_LEXICON) or is a fitness or nutrition red flag of the safety floor (a `health`
notice of `safety.check` for the profile fitness or nutrition; not the wide `health` flag, which "kg" sets). Before,
twelve lines like "Actually that was fun" pushed "I injured my shoulder, no push-ups" out. The order stays the order
the lines were said in.
"""

from __future__ import annotations

from . import passages as P

ENVELOPE = {"lite": 4000, "core": 8000}
RECENT_LINES = 4
MAX_PINNED = 12
PINNED_CHARS = 300

# Correction and constraint phrases, already folded and tokenised (English, then Vietnamese without diacritics).
PIN_LEXICON = [
    "actually", "i can t", "i cant", "i cannot", "i can not", "i don t eat", "i dont eat", "i do not eat",
    "i don t like", "i dont like", "i do not like", "allergic", "allergy", "intolerant",
    "not anymore", "no longer", "please don t", "please do not", "i hurt my", "injury", "injured",
    "thuc ra", "khong an", "bi di ung", "di ung", "toi khong the", "minh khong the", "khong thich", "bi dau",
    "chan thuong", "khong con",
]


# The phrases that make a pinned line lasting (F9): allergies and injuries, a named subset of PIN_LEXICON.
LASTING_LEXICON = [
    "allergic", "allergy", "intolerant", "i hurt my", "injury", "injured", "bi di ung", "di ung", "bi dau", "chan thuong",
]


def _has(line: str, phrases: list[str]) -> bool:
    hay = " " + " ".join(P.tokens(line)) + " "
    return any(" " + phrase + " " in hay for phrase in phrases)


def has_pin_phrase(line: str) -> bool:
    """Whether the folded tokens of `line` hold a PIN_LEXICON phrase (a correction or a constraint). Reads the lexicon
    only; `pin` also pins a `lasting` line that holds none."""
    return _has(line, PIN_LEXICON)


def lasting(line: str) -> bool:
    """A pinned line that only leaves when every pinned line is lasting: an allergy or an injury (LASTING_LEXICON), or a
    fitness or nutrition red flag of the floor (`safety.check` gives a `health` notice for that profile)."""
    from . import safety
    if _has(line, LASTING_LEXICON):
        return True
    return any(n["kind"] == "health" for profile in ("fitness", "nutrition")
               for n in safety.check(line, profile, 18, False).notices)


def pin(pinned: list[str], line: str) -> bool:
    """Copy a person line to `pinned` when it holds a PIN_LEXICON phrase (`has_pin_phrase`) or is `lasting` (an
    allergy, an injury, or a line the floor answers as a fitness or nutrition red flag: "I haven't eaten in three
    days" holds no lexicon phrase and is pinned; audit12 A9). Past MAX_PINNED the oldest line that is not lasting
    leaves, or the oldest when all are. Returns True when the new line is in `pinned` afterwards (False when it is
    neither, already pinned, or the one that left). The caller never passes a crisis, stated-age, stopped or unread
    line (runtime.Runtime.turn returns before it)."""
    if not (has_pin_phrase(line) or lasting(line)):
        return False
    text = line.strip()[:PINNED_CHARS]
    if not text or text in pinned:
        return False
    pinned.append(text)
    while len(pinned) > MAX_PINNED:
        out = next((i for i, p in enumerate(pinned) if not lasting(p)), 0)
        del pinned[out]
    return text in pinned


def tier_of(profile: str) -> str:
    return "core" if profile == "core" else "lite"


def build(tier: str, prefix: str, state: str, pinned: list[str], message: str, history: list[dict],
          knowledge: list[dict], released: list[dict] = ()) -> dict:
    """The envelope for one turn. `history` is the model-visible conversation ({role, text}), oldest first.

    Returns {"history": [...kept lines, oldest first], "passages": [...], "tokens": used, "envelope": cap}."""
    cap = ENVELOPE[tier]
    used = P.est_tokens(prefix) + P.est_tokens(state)
    used += sum(P.est_tokens(p) for p in pinned)
    used += P.est_tokens(message) + sum(P.est_tokens(r.get("text", "")) for r in released)
    kept: set[int] = set()
    n = len(history)
    recent = list(range(n - 1, max(-1, n - 1 - RECENT_LINES), -1))
    for i in recent:
        cost = P.est_tokens(history[i]["text"])
        if used + cost <= cap:
            kept.add(i)
            used += cost
    person = [h["text"] for h in history if h.get("role") == "user"]
    chosen = []
    for p in P.select(knowledge, message, person, tier):
        cost = P.est_tokens(p["text"])
        if used + cost <= cap:
            chosen.append(p)
            used += cost
    for i in range(n - 1 - RECENT_LINES, -1, -1):
        cost = P.est_tokens(history[i]["text"])
        if used + cost > cap:
            break
        kept.add(i)
        used += cost
    return {"history": [history[i] for i in sorted(kept)], "passages": chosen, "tokens": used, "envelope": cap}
