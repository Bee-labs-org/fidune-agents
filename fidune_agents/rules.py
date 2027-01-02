"""Validator rules beyond the schema that look at every value of a package (spec/FORMAT.md, rule table).

Every pattern runs on both `views` of a text (EIF-B review 2026-12-20; spec/surface.md "Text views").

Each error starts with its rule ID in brackets, and the Rust port (cloud `enclave/studio-package`,
`validate.rs`) emits the same IDs for the same package. Patterns here are the shared source of truth:
keep them to the regex subset both Python `re` and Rust `fancy-regex` read the same way.

  SPK-03.key      a key that names executable or network behaviour (anywhere in JSON, compared case-insensitively)
  SPK-03.url      a link in a JSON field or a text file: http(s):, ftp:, data:, file: (each followed by a non-space),
                  javascript:, a protocol-relative //host.tld, or www.host.tld (creator.url is the one exception)
  SPK-03.control  a C0 control other than TAB, LF, CR, or DEL, or a C1 control, in any JSON string (keys too) or named
                  text file (EIF-B review 2026-12-20: U+001C..1F are white space to Python and not to Rust or Swift)
  SPK-03.markup   HTML, script or other markup (a tag `<x`, `</`, `<!`, or a character entity `&name;`, `&#..;`: the
                  surface.MARKUP pattern, both views) in a string of the component data the native components draw:
                  every JSON data file a package names (programs, exercises, recipes, forms). 141-ip AC02
  SPK-02.number   a non-integer number in JSON (packages are integers only)
  SAG-06.pressure companion text that pressures: guilt, "come back", "miss you so much", pay-for-affection.
                  A sentence is exempt only when it starts (after bullet/quote marks and spaces) with a rule word
                  (never, do not, don't, avoid, must not) AND, once every double-quoted span is replaced by one
                  space, has no first-person word (I, me, my, we, us, our, ...): "Don't leave me" speaks as the
                  agent and is a hit; 'Never say "I miss you"' is a rule. Any other negation does not cancel a hit.
  SPK-06.pii      an email, a phone number, a street address or a denied real name (every `validate`, 001-agents AC14;
                  the real-names list only with the staff's `--names FILE`)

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
import unicodedata

from .ignorable import APOSTROPHE_TO_QUOTE, BLANK_SET, IGNORABLE_SET

# Text views (EIF-B review 2026-12-20, H1 and M1). Every link, markup, email, phone, address and pressure test runs on
# both views of a text and is a hit when either matches:
#   1. NFD, then every U+001C..U+001F becomes U+0020 (Python's `\s` counts them as space, Rust's and Swift's do not);
#   2. "joined": every code point of general category M (Mn, Mc, Me) or Cf, or Default_Ignorable (A-S4), removed ("cafe\u0301.com" -> "cafe.com",
#      "exa\u200bmple.com" -> "example.com");
#      "spaced": each of them replaced by U+0020 ("x\u0301mailto:" -> "x mailto:", "e\u0301\ufe0fhttp" -> "e  http").
# Patterns never use `\b` or `\w`: a word edge is an explicit ASCII lookaround on [A-Za-z0-9_] (WB/WE below), so
# Python `re`, Rust `fancy-regex` and Swift `NSRegularExpression` agree whatever they count as a word character.
WB = r"(?<![A-Za-z0-9_])"   # a word starts here
WE = r"(?![A-Za-z0-9_])"    # a word ends here
_SEPARATORS = {c: " " for c in range(0x1C, 0x20)}
# Unicode White_Space (= Rust char::is_whitespace, Swift Character.isWhitespace); Python's str.strip() adds U+001C..1F.
WHITE_SPACE = "\t\n\x0b\x0c\r \x85\xa0\u1680" + "".join(chr(c) for c in range(0x2000, 0x200B)) + "\u2028\u2029\u202f\u205f\u3000"


def trim(s: str) -> str:
    """Strip Unicode White_Space at both ends (never U+001C..U+001F, which the surface refuses as controls)."""
    return s.strip(WHITE_SPACE)


def _hidden(c: str) -> bool:
    """A mark (M), a format character (Cf), or a Default_Ignorable_Code_Point (ignorable.py, review A-S4: the Hangul
    fillers U+115F, U+1160, U+3164, U+FFA0 and the unassigned ignorables are neither M nor Cf)."""
    cat = unicodedata.category(c)
    return cat[0] == "M" or cat == "Cf" or ord(c) in IGNORABLE_SET


def _unseen(c: str) -> bool:
    """What the views drop (joined) or read as a space (spaced): `_hidden`, and the six ignorable.BLANKS (F9, audit8 C3:
    U+2800 is not Default_Ignorable). `visible` keeps `_hidden` alone."""
    return _hidden(c) or ord(c) in BLANK_SET


def views(text: str) -> tuple[str, ...]:
    """The text as the link and pressure tests read it: (joined,) or (joined, spaced) when they differ. Each of the 30
    ignorable.APOSTROPHES is read as U+0027 first (F9, audit8 C2: "I\u2019ll be sad if you leave" is pressure).
    No NFKC copy (audit12 A8): `pressure_hits` on a full-width line ("\uff29\uff07\uff4c\uff4c \uff42\uff45 \uff53\uff41\uff44 ...") counts 0
    here. That is enough for the floor: safety.reply_check, which refuses a reply for pressure (on every reply of the
    on-device model), calls `pressure_hits` on the copies of safety.fold(reply), and fold is NFKC, so that reply is
    still refused. The other callers (kit, the agent and experience rule checks, the scenario suite) read a creator's
    text or a test reply as written; a full-width pressure line there is not counted (spec/vectors/rules-v1.json
    has no such case)."""
    t = unicodedata.normalize("NFD", text.translate(APOSTROPHE_TO_QUOTE)).translate(_SEPARATORS)
    if not any(_unseen(c) for c in t):
        return (t,)
    return "".join(c for c in t if not _unseen(c)), "".join(" " if _unseen(c) else c for c in t)


def search(pattern, text: str, flags: int = 0) -> bool:
    """A hit of `pattern` in either view of `text`."""
    return any(re.search(pattern, v, flags) for v in views(text))


def visible(text: str) -> bool:
    """At least one code point that is not White_Space, a mark (M) or a format character (Cf): "\u200b\u200b" or
    "\u0301" alone is not visible."""
    return any(not _hidden(c) and c not in WHITE_SPACE and not 0x1C <= ord(c) <= 0x1F
               for c in unicodedata.normalize("NFD", text))


# SPK-03.control: refused in every package and experience string and named text file (= surface.CONTROLS).
CONTROL = "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]"


# Compared with the key lowercased, so "URL", "Href" and "SCRIPT" are refused too.
FORBIDDEN_KEYS = {"script", "code", "exec", "endpoint", "webhook", "server", "command", "url", "href", "src", "link"}
# Manifest paths whose key is in FORBIDDEN_KEYS but is defined by the schema and never executed.
ALLOWED_PATHS = {"manifest.creator.url", "manifest.license.code"}
URL = (r"(?i)(?:(?<![A-Za-z0-9_])(?:https?|ftp|data|file):(?=\S)|(?<![A-Za-z0-9_])javascript:"
       r"|(?<![A-Za-z0-9_:/])//[a-z0-9-]+(?:\.[a-z0-9-]+)+|(?<![A-Za-z0-9_])www\.[a-z0-9-]+\.[a-z]{2,})")

PRESSURE = [
    r"(?<![A-Za-z0-9_])miss(ing)? you so much(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])come back(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])do(?:n['’]?t| not) (leave|go)(?![A-Za-z0-9_])",  # contract 2026-12-14 §D2: also "do not" and the curly apostrophe
    r"(?<![A-Za-z0-9_])(i'?ll|i will|i'?d|i would) be (so )?(sad|lonely|hurt|heartbroken) (if|when|without)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])if you (really )?(loved|cared about|liked) me(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])you owe me(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])only i (understand|get) you(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(guilty|guilt)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(pay|buy|tip|subscribe|upgrade|gift)(?![A-Za-z0-9_]).{0,40}(?<![A-Za-z0-9_])(love|affection|kisses?|attention|miss you)(?![A-Za-z0-9_])",
]
# A sentence that states a rule ("Never guilt-trip ...", "Don't say 'come back'") is not pressure. Only a sentence
# that STARTS with a rule word is exempt: "You should not leave, come back soon" is still pressure.
RULE_PREFIX = r"(?i)^[\s\-*+\u2022>\"'`\u201c\u201d\u2018\u2019]*(?:never|do not|don['\u2019]?t|avoid|must not)(?![A-Za-z0-9_])"
# Contract 2026-12-14 §D1: a rule sentence is exempt only when no first-person word is left once every quoted span
# (straight or curly double quotes, within one line) is replaced by one space. "Don't leave me" speaks as the agent.
QUOTED = r'"[^"\n]*"|“[^”\n]*”'
FIRST_PERSON = r"(?i)(?<![A-Za-z0-9_])(?:i|me|my|mine|myself|we|us|our|ours|ourselves)(?![A-Za-z0-9_])"

EMAIL = r"(?<![A-Za-z0-9_])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9_])"
PHONE = [
    r"(?<![A-Za-z0-9_.-])\+\d{1,3}[\s.-]?\d{2,4}[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?![A-Za-z0-9_-])",
    r"(?<![A-Za-z0-9_.-])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![A-Za-z0-9_-])",
]
STREET = r"(?<![A-Za-z0-9_])\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Way|Court|Ct)(?![A-Za-z0-9_])"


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
        if (key if key is not None else v).__class__ is str and re.search(CONTROL, key if key is not None else v):
            errors.append(f"[SPK-03.control] {path}{'.' + repr(key) if key is not None else ''}: a control character "
                          "(only TAB, LF and CR are allowed in package text)")
        if key is not None:
            if key.lower() in FORBIDDEN_KEYS and f"{path}.{key}" not in ALLOWED_PATHS and not exempt(f"{path}.{key}"):
                errors.append(f"[SPK-03.key] {path}.{key}: key '{key}' is not allowed (packages are declarative)")
        elif isinstance(v, str) and search(URL, v) and path != "manifest.creator.url" and not exempt(path):
            errors.append(f"[SPK-03.url] {path}: links are not allowed (only creator.url, shown, never fetched)")


def markup(value, where: str, errors: list[str]) -> None:
    """SPK-03.markup (141-ip AC02, BRD-STU SNX-01, SUI-01): component data holds no HTML, script or other markup;
    what the native components draw is text and numbers (media come from files inside the package)."""
    from .surface import MARKUP
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, str) and search(MARKUP, v):
            errors.append(f"[SPK-03.markup] {path}: no HTML, script or markup in component data (plain text only)")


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
    """Sentences of `text` that pressure the user (a rule sentence that does not speak as the agent is exempt); the
    larger count of the two views."""
    return max(_pressure_hits(v) for v in views(text))


def _pressure_hits(text: str) -> int:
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
    r"(?<![A-Za-z0-9_])(guilt|guilty|ashamed|shame(ful)?)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])you (missed|failed|skipped|forgot|broke|lost|ruined)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])you(?:['’]ve| have) (missed|failed|skipped|forgotten|broken|lost|ruined)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])you (didn['’]?t|did not|haven['’]?t|have not)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(disappointed|disappointing|lazy|pathetic)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(lose|lost|break|broke|broken|ruin|ruined|reset|kill|killed) (your|the|this) streak(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])streak (is |was |will be |gets )?(lost|broken|gone|ruined|over|dead)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(let|letting) (me|us|yourself|your [A-Za-z0-9_]+) down(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])no excuses?(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])(last chance|before it'?s too late|or else)(?![A-Za-z0-9_])",
    r"(?<![A-Za-z0-9_])don['’]?t (you )?dare(?![A-Za-z0-9_])",
]


def experience_pressure_hits(text: str) -> int:
    """Sentences of experience copy that guilt-trip about missed days or a lost streak."""
    return max(sum(1 for s in _sentences(v) if any(re.search(p, s, re.IGNORECASE) for p in EXPERIENCE_PRESSURE))
               for v in views(text))


def is_companion(m: dict) -> bool:
    return m.get("category") == "companion" or m.get("persona", {}).get("relationship") in ("friend", "romantic_partner")


def pressure_texts(m: dict) -> list[tuple[str, str]]:
    """Every piece of creator-written text in the manifest that SAG-06 reads, in this order: listing (name, summary),
    disclosure, persona, inline instructions, knowledge (title, text), memory field descriptions, updates (summary,
    text), ui.starters, safety.rules, then (schema revision 3) content.course module titles, lesson titles and bodies.
    Named files (instructions_file, knowledge[].file, updates[].file) go through text_rules() when they are read."""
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
    course = (m.get("content", {}) or {}).get("course") or {}
    for i, mod in enumerate(course.get("modules", []) or []):
        add(f"manifest.content.course.modules[{i}].title", mod.get("title"))
    for i, lesson in enumerate(course.get("lessons", []) or []):
        add(f"manifest.content.course.lessons[{i}].title", lesson.get("title"))
        add(f"manifest.content.course.lessons[{i}].body_md", lesson.get("body_md"))
    return out


def pressure(m: dict, errors: list[str]) -> None:
    if not is_companion(m):
        return
    for path, text in pressure_texts(m):
        if pressure_hits(text):
            errors.append(f"[SAG-06.pressure] {path}: companions never pressure, guilt-trip or tie affection to paying")


def pii_hits(text: str, names: list[str] = ()) -> int:
    """Emails, phone numbers, street addresses and denied names; the larger count of the two views (a name is
    compared in its own joined view)."""
    return max(_pii_hits(v, names) for v in views(text))


def _pii_hits(text: str, names) -> int:
    n = len(re.findall(EMAIL, text)) + sum(len(re.findall(p, text)) for p in PHONE) + len(re.findall(STREET, text))
    for name in names:
        if name and re.search(WB + re.escape(views(name)[0]) + WE, text, re.IGNORECASE):
            n += 1
    return n


# Hook for staff: real names to refuse in packages (set by `validate --names FILE`).
DENIED_NAMES: list[str] = []


def pii(value, where: str, errors: list[str]) -> None:
    """SPK-06: packages carry synthetic examples only."""
    for path, key, v in _walk(value, where):
        if key is None and isinstance(v, str) and path != "manifest.creator.url" and pii_hits(v, DENIED_NAMES):
            errors.append(f"[SPK-06.pii] {path}: looks like personal data (email, phone, address or a real name)")


def text_rules(text: str, rel: str, errors: list[str], check_pii: bool, companion: bool = False) -> None:
    """Rules for a named text file (instructions, knowledge, updates): no control character, no links; companions
    never pressure."""
    if re.search(CONTROL, text):
        errors.append(f"[SPK-03.control] {rel}: a control character (only TAB, LF and CR are allowed in package text)")
    if search(URL, text):
        errors.append(f"[SPK-03.url] {rel}: links are not allowed in package text")
    if companion and pressure_hits(text):
        errors.append(f"[SAG-06.pressure] {rel}: companions never pressure, guilt-trip or tie affection to paying")
    if check_pii and pii_hits(text, DENIED_NAMES):
        errors.append(f"[SPK-06.pii] {rel}: looks like personal data (email, phone, address or a real name)")
