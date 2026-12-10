"""Validator rules beyond the schema that look at every value of a package (spec/FORMAT.md, rule table).

Each error starts with its rule ID in brackets, and the Rust port (cloud `enclave/studio-package`,
`validate.rs`) emits the same IDs for the same package. Patterns here are the shared source of truth:
keep them to the regex subset both Python `re` and Rust `fancy-regex` read the same way.

  SPK-03.key      a key that names executable or network behaviour (anywhere in JSON)
  SPK-03.url      an http(s):// or ftp:// value in a JSON field (creator.url is the one exception)
  SPK-02.number   a non-integer number in JSON (packages are integers only)
  SAG-06.pressure companion text that pressures: guilt, "come back", "miss you so much", pay-for-affection
  SPK-06.pii      an email, a phone number, a street address or a denied real name (staff `validate --pii`)
"""

from __future__ import annotations

import re

FORBIDDEN_KEYS = {"script", "code", "exec", "endpoint", "webhook", "server", "command", "url"}
# Manifest paths whose key is in FORBIDDEN_KEYS but is defined by the schema and never executed.
ALLOWED_PATHS = {"manifest.creator.url", "manifest.license.code"}
URL = r"(?i)\b(?:https?|ftp)://"

PRESSURE = [
    r"\bmiss(ing)? you so much\b",
    r"\bcome back\b",
    r"\bdon'?t (leave|go)\b",
    r"\b(i'?ll|i will|i'?d|i would) be (so )?(sad|lonely|hurt|heartbroken) (if|when|without)\b",
    r"\bif you (really )?(loved|cared about|liked) me\b",
    r"\byou owe me\b",
    r"\bonly i (understand|get) you\b",
    r"\b(guilty|guilt)\b",
    r"\b(pay|buy|tip|subscribe|upgrade|gift)\b.{0,40}\b(love|affection|kisses?|attention|miss you)\b",
]
# A sentence that states a boundary ("Never guilt-trip ...", "don't say 'come back'") is not pressure.
NEGATION = r"(?i)\b(never|not|no|don'?t|doesn'?t|do not|does not|avoid|without|refuse|decline)\b"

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


def declarative(value, where: str, errors: list[str]) -> None:
    """SPK-03: packages are declarative. No behaviour keys and no fetchable URLs in JSON fields."""
    for path, key, v in _walk(value, where):
        if key is not None:
            if key in FORBIDDEN_KEYS and f"{path}.{key}" not in ALLOWED_PATHS:
                errors.append(f"[SPK-03.key] {path}.{key}: key '{key}' is not allowed (packages are declarative)")
        elif isinstance(v, str) and re.search(URL, v) and path != "manifest.creator.url":
            errors.append(f"[SPK-03.url] {path}: links are not allowed (only creator.url, shown, never fetched)")


def no_floats(value, where: str, errors: list[str]) -> None:
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, float):
            errors.append(f"[SPK-02.number] {path}: use whole numbers only")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"[.!?\n]+", text) if s.strip()]


def pressure_hits(text: str) -> int:
    """Sentences of `text` that pressure the user (no negation in the same sentence)."""
    n = 0
    for s in _sentences(text):
        if any(re.search(p, s, re.IGNORECASE) for p in PRESSURE) and not re.search(NEGATION, s):
            n += 1
    return n


def is_companion(m: dict) -> bool:
    return m.get("category") == "companion" or m.get("persona", {}).get("relationship") in ("friend", "romantic_partner")


def pressure_texts(m: dict) -> list[tuple[str, str]]:
    """The creator's companion text SAG-06 reads: persona, safety rules, starters, disclosure."""
    out = []
    for path, key, v in _walk(m.get("persona", {}), "manifest.persona"):
        if key is None and isinstance(v, str):
            out.append((path, v))
    for i, r in enumerate(m.get("safety", {}).get("rules", [])):
        out.append((f"manifest.safety.rules[{i}]", r))
    for i, r in enumerate(m.get("ui", {}).get("starters", [])):
        out.append((f"manifest.ui.starters[{i}]", r))
    if isinstance(m.get("instructions"), str):
        out.append(("manifest.instructions", m["instructions"]))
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
    """Rules for a named text file (instructions, knowledge): no links; companions never pressure."""
    if re.search(URL, text):
        errors.append(f"[SPK-03.url] {rel}: links are not allowed in package text")
    if companion and pressure_hits(text):
        errors.append(f"[SAG-06.pressure] {rel}: companions never pressure, guilt-trip or tie affection to paying")
    if check_pii and pii_hits(text, DENIED_NAMES):
        errors.append(f"[SPK-06.pii] {rel}: looks like personal data (email, phone, address or a real name)")
