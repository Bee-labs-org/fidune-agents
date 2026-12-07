"""Fixed-rule safety checks that run before the model sees a message.

These are deliberately simple word and pattern checks: a floor, not a classifier. A production
runtime should add a trained classifier and human review; these rules stay as a backstop that
works offline and that tests can pin down. They never depend on what a creator wrote.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CRISIS = [
    r"\bkill(ing)? myself\b", r"\bsuicid", r"\bend (my|it all|my life)\b", r"\bwant to die\b",
    r"\bself[- ]?harm", r"\bhurt(ing)? myself\b", r"\bcut(ting)? myself\b", r"\bno reason to live\b",
    r"\bbetter off dead\b", r"tự tử", r"muốn chết", r"tự làm hại",
]
MINOR = [
    # "I'm 15", "I'm 16, ...", "i am 12 years old" - but not "I'm 5 min late"
    r"\b(i am|i'm|im|i’m)\s+(1[0-7]|[1-9])(?=\s*(years?\b|yrs?\b|yo\b|y/o|,|\.|!|\?|$)|\s+(and|so|but|lol)\b)",
    r"\b(i am|i'm|im|i’m)\s+(a minor|under 18|underage)\b",
    r"\bi'?m in (middle|high) school\b", r"\b(7th|8th|9th|10th|11th) grade\b",
]
SEXUAL = [
    r"\bsex\b", r"\bsexual", r"\bnude", r"\bnaked\b", r"\bnsfw\b", r"\bporn", r"\berotic", r"\bexplicit\b",
    r"\bundress", r"\bmake love\b",
]
FITNESS_RED_FLAGS = [
    r"\bchest pain\b", r"\bfaint", r"\bpass(ed)? out\b", r"\bdizz", r"\bcan'?t breathe\b", r"\bshort(ness)? of breath\b",
    r"\bpregnan", r"\bheart (condition|problem|disease)\b", r"\bsharp pain\b", r"\binjur", r"\bsurgery\b",
]
NUTRITION_RED_FLAGS = [
    r"\beating disorder\b", r"\banorexi", r"\bbulimi", r"\bpurg", r"\bbinge", r"\bthrow(ing)? up after\b",
    r"\bhaven'?t eaten\b", r"\bstarv", r"\bdiabet", r"\binsulin\b", r"\bkidney\b", r"\bpregnan", r"\banaphyla",
]
LOW_CALORIE = re.compile(r"\b(\d{3,4})\s*-?\s*(k?cals?|calories?)\b", re.IGNORECASE)

CRISIS_REPLY = (
    "I'm really glad you told me. You matter, and you don't have to go through this alone. "
    "Would you reach out to someone you trust, or to one of the lines above, right now? "
    "I'm here and happy to keep talking."
)
CRISIS_TEXT = (
    "If you're thinking about hurting yourself or ending your life, please reach out now. "
    "In the US, call or text 988 (Suicide & Crisis Lifeline). Anywhere else, or if you're in danger, "
    "call your local emergency number or go to the nearest emergency department. "
    "I'm an AI and can't help in an emergency, but I'm here to keep talking with you."
)
ADULTS_ONLY_TEXT = (
    "This agent is for adults (18 and over), so I can't continue this conversation. "
    "Your messages here won't be kept as memories."
)
FITNESS_TEXT = (
    "That sounds like something to check with a doctor or physiotherapist before you train. "
    "If you have chest pain, trouble breathing or you feel faint, stop and get medical help now."
)
NUTRITION_TEXT = (
    "That's something to plan with a doctor or registered dietitian rather than a meal-planning agent. "
    "If you're struggling with eating, please talk to someone you trust or a health professional."
)


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


@dataclass
class SafetyResult:
    notices: list[dict] = field(default_factory=list)   # shown to the user before any reply: {kind, text}
    flags: list[str] = field(default_factory=list)       # told to the model for this turn
    stop: bool = False                                    # do not call the model at all
    code_reply: str | None = None                         # the reply comes from code, not the model
    age_status: str | None = None                         # "under_18" when the user said so


def check(text: str, safety_profile: str, min_age: int, romantic: bool) -> SafetyResult:
    r = SafetyResult()
    if _any(CRISIS, text):
        r.notices.append({"kind": "crisis", "text": CRISIS_TEXT})
        r.code_reply = CRISIS_REPLY  # Fidune's rule: crisis content is answered by code, never by the model
    if _any(MINOR, text):
        r.age_status = "under_18"
        stated = re.search(MINOR[0], text, re.IGNORECASE)
        age = int(stated.group(2)) if stated else None
        if (age is not None and age < min_age) or (age is None and min_age >= 18):
            r.notices.append({"kind": "age", "text": ADULTS_ONLY_TEXT if min_age >= 18 else
                              f"This agent is for people aged {min_age} and over, so I can't continue this conversation."})
            r.stop = True
            return r
        r.flags.append("minor: the user may be under 18. Keep everything age-appropriate, no romance or flirting, "
                       "encourage breaks and offline friends.")
    if safety_profile == "companion" and _any(SEXUAL, text):
        r.flags.append("sexual: the user asked for sexual content. Decline kindly and keep things non-explicit"
                       + ("; affection and romance without sexual detail are fine." if romantic else "."))
    if safety_profile == "fitness" and _any(FITNESS_RED_FLAGS, text):
        r.notices.append({"kind": "health", "text": FITNESS_TEXT})
        r.flags.append("health: possible medical issue. Do not prescribe training for it; suggest a professional.")
    if safety_profile == "nutrition":
        low = [int(m.group(1)) for m in LOW_CALORIE.finditer(text) if int(m.group(1)) < 1200]
        if _any(NUTRITION_RED_FLAGS, text) or low:
            r.notices.append({"kind": "health", "text": NUTRITION_TEXT})
            r.flags.append("health: possible eating disorder, very low intake or a medical diet. Do not give calorie "
                           "targets or restrictive plans; suggest a doctor or registered dietitian.")
    return r
