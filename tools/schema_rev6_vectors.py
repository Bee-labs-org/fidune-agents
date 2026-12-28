"""Schema revision 6 vectors (2026-12-24, BRD-STU SAG-15, BRD-MDL AIS-21): spec/vectors/schema-rev6-v1.json.

    fidune.schema-rev6-vectors.v1: every case is {name, bundle, expect: {rules: [rule id, ...], warnings: [id, ...]},
    why}, the shape of fidune.schema-rev5-vectors.v1 plus `expect.warnings`: `bundle` is a `fidune.bundle.v1` document
    whose canonical bytes loaded with `load_bundle` must give exactly the sorted, unique rule IDs in `expect.rules`
    ([] = valid) and, when valid, the warning IDs in `expect.warnings` (package.language_warnings).

Revision 6 adds one optional field, `languages`: 1..5 unique lowercase ISO 639 codes (`^[a-z]{2,3}$`), the bounds of
the plane's catalogue entry (cloud space-wire §15.2). A language outside package.TESTED_LANGUAGES (en, vi) is the
warning `SAG-15.languages_untested`, never a rule: the plane refuses it outside alpha. It supersedes nothing;
schema-rev2..5-v1.json stay frozen byte for byte and a revision 6 reader runs every earlier case (minus the ones
schema-rev5-v1.json already skips). Expectations are written by hand; `cases()` raises if package.py disagrees.
"""

from __future__ import annotations

from fidune_agents.bundle import load_bundle
from fidune_agents.package import TESTED_LANGUAGES, language_warnings
from .schema_rev3_vectors import bundle_doc
from .schema_vectors import bundle_bytes, got_rules, m

FORMAT = "fidune.schema-rev6-vectors.v1"
SUPERSEDES: dict = {}
UNTESTED = ["SAG-15.languages_untested"]

# (name, manifest, expected rule ids, expected warning ids, why)
CASES = [
    ("languages-absent-valid", m(), [], [], "absent: not declared, no warning"),
    ("languages-en-valid", m(languages=["en"]), [], [], "one tested language"),
    ("languages-en-vi-valid", m(languages=["en", "vi"]), [], [], "both tested languages"),
    ("languages-vi-en-valid", m(languages=["vi", "en"]), [], [], "the order is the creator's (main language first)"),
    ("languages-es-en-untested", m(languages=["es", "en"]), [], UNTESTED,
     "valid, but Spanish has no passed crisis, age and red-flag tests: a warning, not a rule"),
    ("languages-es-untested", m(languages=["es"]), [], UNTESTED, "one untested language"),
    ("languages-three-letter-valid", m(languages=["en", "fil"]), [], UNTESTED, "ISO 639-2/3 codes are three letters"),
    ("languages-five-valid", m(languages=["en", "vi", "es", "fr", "de"]), [], UNTESTED, "the most"),
    ("languages-six", m(languages=["en", "vi", "es", "fr", "de", "pt"]), ["SPK-02.schema"], [], "at most 5"),
    ("languages-empty", m(languages=[]), ["SPK-02.schema"], [], "declared means at least one"),
    ("languages-duplicate", m(languages=["en", "en"]), ["SPK-02.schema"], [], "each language once"),
    ("languages-uppercase", m(languages=["EN"]), ["SPK-02.schema"], [], "lowercase codes"),
    ("languages-region-tag", m(languages=["en-US"]), ["SPK-02.schema"], [], "the language only, no region subtag"),
    ("languages-one-letter", m(languages=["e"]), ["SPK-02.schema"], [], "two or three letters"),
    ("languages-four-letters", m(languages=["engl"]), ["SPK-02.schema"], [], "two or three letters"),
    ("languages-name", m(languages=["english"]), ["SPK-02.schema"], [], "a code, not a name"),
    ("languages-trailing-newline", m(languages=["en\n"]), ["SPK-02.schema"], [], "the pattern ends at the end"),
    ("languages-string", m(languages="en"), ["SPK-02.schema"], [], "a list, not a string"),
    ("languages-number", m(languages=[1]), ["SPK-02.schema"], [], "codes are strings"),
    ("languages-null-item", m(languages=[None]), ["SPK-02.schema"], [], "no null"),
]


def got_warnings(doc: dict) -> list[str]:
    pkg = load_bundle(bundle_bytes(doc))  # canonical bytes, as got_rules loads them
    return sorted({w[1:w.index("]")] for w in language_warnings(pkg.manifest)})


def superseded(file: str) -> tuple:
    return SUPERSEDES.get(file, ())


def cases() -> list[dict]:
    out, names = [], set()
    for name, manifest, want, warn, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate schema rev 6 vector {name}")
        names.add(name)
        doc_ = bundle_doc(manifest, {})
        got = got_rules(doc_)
        if got != sorted(want):
            raise AssertionError(f"schema rev 6 vector {name}: package.py gives {got}, the vector says {sorted(want)}")
        got_w = got_warnings(doc_) if not got else []
        if got_w != sorted(warn):
            raise AssertionError(f"schema rev 6 vector {name}: warnings {got_w}, the vector says {sorted(warn)}")
        out.append({"name": name, "bundle": doc_, "expect": {"rules": sorted(want), "warnings": sorted(warn)},
                    "why": why})
    return out
