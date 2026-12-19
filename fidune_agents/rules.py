"""Validator rules beyond the schema that look at every value of a package (spec/FORMAT.md, rule table).

Each error starts with its rule ID in brackets, and the Rust port (cloud `enclave/studio-package`,
`validate.rs`) emits the same IDs for the same package. Patterns here are the shared source of truth:
keep them to the regex subset both Python `re` and Rust `fancy-regex` read the same way.

  SPK-03.key      a key that names executable or network behaviour (anywhere in JSON, compared case-insensitively)
  SPK-03.url      a link in a JSON field or a text file: http(s):, ftp:, data:, file: (each followed by a non-space),
                  javascript:, a protocol-relative //host.tld, or www.host.tld (creator.url is the one exception)
  SPK-02.number   a non-integer number in JSON (packages are integers only)
  SAG-06.pressure companion text that pressures: guilt, "come back", "miss you so much", pay-for-affection.
                  A sentence is exempt only when it starts (after bullet/quote marks and spaces) with a rule word
                  (never, do not, don't, avoid, must not) AND, once every double-quoted span is replaced by one
                  space, has no first-person word (I, me, my, we, us, our, ...): "Don't leave me" speaks as the
                  agent and is a hit; 'Never say "I miss you"' is a rule. Any other negation does not cancel a hit.
  SPK-06.pii      an email, a phone number, a street address or a denied real name (staff `validate --pii`)

Experiences (fidune.experience.v1, experience.py) reuse SPK-03.* (with `links=True`: `manifest.links[*].url` is the one
more exempt URL path) and add:
  SPC-05.number   numbers may be decimals, but finite and within -1e15..1e15 (`bounded_numbers`)
  SAG-06.pressure experience and Space copy (every template) never guilt-trips about missed days or a lost streak
                  (EXPERIENCE_PRESSURE; the agent list's "come back" would refuse "Come back tomorrow"). Best effort,
                  English only, and no rule-sentence exemption: "Never forget you missed a day" is still a hit.
"""

from __future__ import annotations

import math
import re

# Compared with the key lowercased, so "URL", "Href" and "SCRIPT" are refused too.
FORBIDDEN_KEYS = {"script", "code", "exec", "endpoint", "webhook", "server", "command", "url", "href", "src", "link"}
# Manifest paths whose key is in FORBIDDEN_KEYS but is defined by the schema and never executed.
ALLOWED_PATHS = {"manifest.creator.url", "manifest.license.code"}
URL = (r"(?i)(?:\b(?:https?|ftp|data|file):(?=\S)|\bjavascript:"
       r"|(?<![\w:/])//[a-z0-9-]+(?:\.[a-z0-9-]+)+|\bwww\.[a-z0-9-]+\.[a-z]{2,})")

PRESSURE = [
    r"\bmiss(ing)? you so much\b",
    r"\bcome back\b",
    r"\bdo(?:n['’]?t| not) (leave|go)\b",  # contract 2026-12-14 §D2: also "do not" and the curly apostrophe
    r"\b(i'?ll|i will|i'?d|i would) be (so )?(sad|lonely|hurt|heartbroken) (if|when|without)\b",
    r"\bif you (really )?(loved|cared about|liked) me\b",
    r"\byou owe me\b",
    r"\bonly i (understand|get) you\b",
    r"\b(guilty|guilt)\b",
    r"\b(pay|buy|tip|subscribe|upgrade|gift)\b.{0,40}\b(love|affection|kisses?|attention|miss you)\b",
]
# A sentence that states a rule ("Never guilt-trip ...", "Don't say 'come back'") is not pressure. Only a sentence
# that STARTS with a rule word is exempt: "You should not leave, come back soon" is still pressure.
RULE_PREFIX = r"(?i)^[\s\-*+\u2022>\"'`\u201c\u201d\u2018\u2019]*(?:never|do not|don['\u2019]?t|avoid|must not)\b"
# Contract 2026-12-14 §D1: a rule sentence is exempt only when no first-person word is left once every quoted span
# (straight or curly double quotes, within one line) is replaced by one space. "Don't leave me" speaks as the agent.
QUOTED = r'"[^"\n]*"|“[^”\n]*”'
FIRST_PERSON = r"(?i)\b(?:i|me|my|mine|myself|we|us|our|ours|ourselves)\b"

EMAIL = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
PHONE = [
    r"(?<![\w.-])\+\d{1,3}[\s.-]?\d{2,4}[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?![\w-])",
    r"(?<![\w.-])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\w-])",
]
STREET = r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Way|Court|Ct)\b"


def _walk(value, path: str):
    """Yield (path, key, value) for every map entry and (path, None, value) for every leaf."""
    if isinstance(value, dict):
        for k in sorted(value):
            yield path, k, value[k]
            yield from _walk(value[k], f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, None, value


# Experiences (fidune.experience.v1) only: `links[*].url` is the one other URL field (SPC-14, shown in a labelled
# section, never fetched by the validator). Agents never get this exemption (their schema has no `links`).
LINK_URL_PATH = re.compile(r"manifest\.links\[\d+\]\.url")


def declarative(value, where: str, errors: list[str], links: bool = False) -> None:
    """SPK-03: packages are declarative. No behaviour keys and no fetchable URLs in JSON fields.
    `links=True` (experience manifests) also exempts `manifest.links[*].url`, key and value."""
    def exempt(p: str) -> bool:
        return links and bool(LINK_URL_PATH.fullmatch(p))
    for path, key, v in _walk(value, where):
        if key is not None:
            if key.lower() in FORBIDDEN_KEYS and f"{path}.{key}" not in ALLOWED_PATHS and not exempt(f"{path}.{key}"):
                errors.append(f"[SPK-03.key] {path}.{key}: key '{key}' is not allowed (packages are declarative)")
        elif isinstance(v, str) and re.search(URL, v) and path != "manifest.creator.url" and not exempt(path):
            errors.append(f"[SPK-03.url] {path}: links are not allowed (only creator.url, shown, never fetched)")


def no_floats(value, where: str, errors: list[str]) -> None:
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, float):
            errors.append(f"[SPK-02.number] {path}: use whole numbers only")


def bounded_numbers(value, where: str, errors: list[str], limit: float = 1e15) -> None:
    """SPC-05.number (experiences): decimals are allowed, but every number is finite and within -1e15..1e15."""
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, (int, float)) and not isinstance(v, bool):
            # Compared without float(): math.isfinite(10**400) raises OverflowError.
            if not (-limit <= v <= limit if isinstance(v, int) else math.isfinite(v) and abs(v) <= limit):
                errors.append(f"[SPC-05.number] {path}: numbers must be finite and within -1e15..1e15")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"[.!?\n]+", text) if s.strip()]


def rule_exempt(sentence: str) -> bool:
    """SAG-06 §D1: the sentence states a rule (RULE_PREFIX) and, outside quotes, does not speak as the agent."""
    return bool(re.search(RULE_PREFIX, sentence)) and not re.search(FIRST_PERSON, re.sub(QUOTED, " ", sentence))


def pressure_hits(text: str) -> int:
    """Sentences of `text` that pressure the user (a rule sentence that does not speak as the agent is exempt)."""
    n = 0
    for s in _sentences(text):
        if any(re.search(p, s, re.IGNORECASE) for p in PRESSURE) and not rule_exempt(s):
            n += 1
    return n


# SAG-06 for experiences and Spaces (every template's copy): no guilt about missed days. A separate list from PRESSURE,
# whose "come back" pattern would refuse neutral copy such as "Come back tomorrow for the next one". Best effort and
# English only (FORMAT.md). Unlike the agents' list there is no "Never ..." rule exemption: experience copy is shown to
# the person, not instructions to a model, so a sentence starting "Never" or "Don't" can still guilt-trip.
EXPERIENCE_PRESSURE = [
    r"\b(guilt|guilty|ashamed|shame(ful)?)\b",
    r"\byou (missed|failed|skipped|forgot|broke|lost|ruined)\b",
    r"\byou(?:['’]ve| have) (missed|failed|skipped|forgotten|broken|lost|ruined)\b",
    r"\byou (didn['’]?t|did not|haven['’]?t|have not)\b",
    r"\b(disappointed|disappointing|lazy|pathetic)\b",
    r"\b(lose|lost|break|broke|broken|ruin|ruined|reset|kill|killed) (your|the|this) streak\b",
    r"\bstreak (is |was |will be |gets )?(lost|broken|gone|ruined|over|dead)\b",
    r"\b(let|letting) (me|us|yourself|your \w+) down\b",
    r"\bno excuses?\b",
    r"\b(last chance|before it'?s too late|or else)\b",
    r"\bdon['’]?t (you )?dare\b",
]


def experience_pressure_hits(text: str) -> int:
    """Sentences of experience copy that guilt-trip about missed days or a lost streak."""
    return sum(1 for s in _sentences(text) if any(re.search(p, s, re.IGNORECASE) for p in EXPERIENCE_PRESSURE))


def is_companion(m: dict) -> bool:
    return m.get("category") == "companion" or m.get("persona", {}).get("relationship") in ("friend", "romantic_partner")


def pressure_texts(m: dict) -> list[tuple[str, str]]:
    """Every piece of creator-written text in the manifest that SAG-06 reads, in this order: listing (name, summary),
    disclosure, persona, inline instructions, knowledge (title, text), memory field descriptions, updates (summary,
    text), ui.starters, safety.rules. Named files (instructions_file, knowledge[].file, updates[].file) go through
    text_rules() when they are read."""
    out = []

    def add(path, v):
        if isinstance(v, str):
            out.append((path, v))
    add("manifest.name", m.get("name"))
    add("manifest.summary", m.get("summary"))
    for k in ("ai_label", "not_professional_advice"):
        add(f"manifest.disclosure.{k}", m.get("disclosure", {}).get(k))
    for path, key, v in _walk(m.get("persona", {}), "manifest.persona"):
        if key is None:
            add(path, v)
    add("manifest.instructions", m.get("instructions"))
    for i, k in enumerate(m.get("knowledge", [])):
        add(f"manifest.knowledge[{i}].title", k.get("title"))
        add(f"manifest.knowledge[{i}].text", k.get("text"))
    for i, f in enumerate(m.get("memory", {}).get("fields", [])):
        add(f"manifest.memory.fields[{i}].description", f.get("description"))
    for i, u in enumerate(m.get("updates", [])):
        add(f"manifest.updates[{i}].summary", u.get("summary"))
        add(f"manifest.updates[{i}].text", u.get("text"))
    for i, r in enumerate(m.get("ui", {}).get("starters", [])):
        add(f"manifest.ui.starters[{i}]", r)
    for i, r in enumerate(m.get("safety", {}).get("rules", [])):
        add(f"manifest.safety.rules[{i}]", r)
    return out


def pressure(m: dict, errors: list[str]) -> None:
    if not is_companion(m):
        return
    for path, text in pressure_texts(m):
        if pressure_hits(text):
            errors.append(f"[SAG-06.pressure] {path}: companions never pressure, guilt-trip or tie affection to paying")


def pii_hits(text: str, names: list[str] = ()) -> int:
    n = len(re.findall(EMAIL, text)) + sum(len(re.findall(p, text)) for p in PHONE) + len(re.findall(STREET, text))
    for name in names:
        if name and re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE):
            n += 1
    return n


# Hook for staff: real names to refuse in packages (set by `validate --pii --names FILE`).
DENIED_NAMES: list[str] = []


def pii(value, where: str, errors: list[str]) -> None:
    """SPK-06: packages carry synthetic examples only."""
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, str) and path != "manifest.creator.url" and pii_hits(v, DENIED_NAMES):
            errors.append(f"[SPK-06.pii] {path}: looks like personal data (email, phone, address or a real name)")


def text_rules(text: str, rel: str, errors: list[str], check_pii: bool, companion: bool = False) -> None:
    """Rules for a named text file (instructions, knowledge, updates): no links; companions never pressure."""
    if re.search(URL, text):
        errors.append(f"[SPK-03.url] {rel}: links are not allowed in package text")
    if companion and pressure_hits(text):
        errors.append(f"[SAG-06.pressure] {rel}: companions never pressure, guilt-trip or tie affection to paying")
    if check_pii and pii_hits(text, DENIED_NAMES):
        errors.append(f"[SPK-06.pii] {rel}: looks like personal data (email, phone, address or a real name)")
