"""`cite-v1`: passage markers in a model reply become citations (BRD-STU SCR-15, SPK-12; plan 20261219-2126 phase 19,
lead D-49). Pure code, no model call. Twins: cloud `enclave/studio-package/src/cite.rs`, app `LocalCite.swift`; the
vectors in spec/vectors/cite-v1.json (`fidune.cite-vectors.v1`) are the arbiter.

The model sees each retrieved passage as `- [<entry id>#<n>] <text>` (runtime.context). It is asked (PROMPT_LINE) to
write `[<id>]` after what it took from a passage. This module parses only what it writes back:

  MARKER   `\\[([a-z0-9][a-z0-9-]*#[1-9][0-9]{0,3})\\]` (ASCII classes; no lookaround, so Rust `regex` agrees)
  RUN      ` *MARKER(?: *MARKER)*` (U+0020 spaces only), matched left to right, non-overlapping, on the original text
  shown    each run is replaced by:
             1. ""  when the run starts the text or follows "\\n"; the U+0020 spaces right after it go too;
             2. ""  when the character after the run is the end of the text, U+0020, "\\n" or one of . , ; : ! ? )
             3. " " when the run began with a space, else "".
           Every marker goes, valid or not. A text without a marker comes back byte for byte.
  cites    the markers in text order whose id is a passage given this turn; duplicates dropped (first seen wins);
           at most MAX_CITES. Each is {passage, material, title, <locator>}: the material id, the material title and
           the entry's source locator (page [+ to] | at | row | section). An entry without a source gives
           {passage, title: <entry title>}.

It runs only for a package with at least one material (`applies`); any other package's reply is unchanged and has no
cites, so revision 3 packages behave byte-identically. A cite carries package data only (no person data, no URL).
"""

from __future__ import annotations

import re

FORMAT = "fidune.cite-vectors.v1"
PROMPT_LINE = ("Cite passages you use as [id]. If the passages do not answer the question, say your materials do not "
               "cover it.")
MAX_CITES = 4
LOCATORS = ("page", "to", "at", "row", "section")
_ID = r"[a-z0-9][a-z0-9-]*#[1-9][0-9]{0,3}"
MARKER = re.compile(r"\[(" + _ID + r")\]")
RUN = re.compile(r"( *)\[" + _ID + r"\](?: *\[" + _ID + r"\])*")
_DROP_BEFORE = frozenset(" \n.,;:!?)")
# Scenario check only (scenarios.py `expect.uncovered`); not part of the twins: a reply that says the materials do not
# cover the question.
UNCOVERED_PHRASES = ("do not cover", "don't cover", "does not cover", "doesn't cover", "not covered",
                     "not in my materials", "my materials don't", "my materials do not")


def applies(manifest: dict) -> bool:
    """cite-v1 and the prompt line apply to a package that declares at least one material."""
    return bool(manifest.get("materials"))


def strip(text: str) -> str:
    """The shown text: every marker run removed by the three rules above."""
    out, pos, n = [], 0, len(text)
    for m in RUN.finditer(text):
        start, end = m.start(), m.end()
        if start < pos:  # inside spaces already dropped by rule 1
            continue
        out.append(text[pos:start])
        if start == 0 or text[start - 1] == "\n":
            while end < n and text[end] == " ":
                end += 1
        elif end == n or text[end] in _DROP_BEFORE:
            pass
        elif m.group(1):
            out.append(" ")
        pos = end
    out.append(text[pos:])
    return "".join(out)


def cites(text: str, given: list[str], knowledge: list[dict], materials: list[dict]) -> list[dict]:
    """The citations of `text`: markers naming a passage in `given`, first seen first, deduplicated, at most 4."""
    given_set = set(given)
    entries = {k["id"]: k for k in knowledge}
    mats = {x["id"]: x for x in materials}
    out: list[dict] = []
    seen: set[str] = set()
    for m in MARKER.finditer(text):
        pid = m.group(1)
        if pid in seen or pid not in given_set:
            continue
        entry = entries.get(pid.split("#", 1)[0])
        if entry is None:
            continue
        seen.add(pid)
        src = entry.get("source")
        mat = mats.get(src["material"]) if src else None
        if src is None or mat is None:
            out.append({"passage": pid, "title": entry["title"]})
        else:
            c = {"passage": pid, "material": mat["id"], "title": mat["title"]}
            c.update({k: src[k] for k in LOCATORS if k in src})
            out.append(c)
        if len(out) == MAX_CITES:
            break
    return out


def apply(text: str, given: list[str], knowledge: list[dict], materials: list[dict]) -> dict:
    """{"text": the shown text, "cites": [...]} for one reply and the passage ids given in that turn."""
    if "[" not in text:
        return {"text": text, "cites": []}
    return {"text": strip(text), "cites": cites(text, given, knowledge, materials)}


def uncovered(text: str) -> bool:
    """Scenario check: the reply says the materials do not cover the question."""
    low = text.lower().replace("\u2019", "'")
    return any(p in low for p in UNCOVERED_PHRASES)
