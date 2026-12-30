"""cite-v1 vectors (W5-01a, plan 20261219-2126 phase 19): spec/vectors/cite-v1.json.

    fidune.cite-vectors.v1: {format, spec, prompt_line, max_cites, marker, knowledge, materials, cases}
    every case is {name, text, given, expect: {text, cites}, why}; `knowledge` and `materials` (top level, shared by
    every case unless a case carries its own) are the package's entries ({id, title, source?}) and materials
    ({id, title, kind}). cite.apply(text, given, knowledge, materials) must give `expect` exactly.

Expectations are written by hand; `cases()` raises if cite.py disagrees. Twins: cloud `cite.rs`, app `LocalCite.swift`.
"""

from __future__ import annotations

from fidune_agents import cite

MATERIALS = [{"id": "workbook", "title": "Sourdough Workbook", "kind": "pdf"},
             {"id": "video", "title": "Shaping a Loaf", "kind": "captions"},
             {"id": "sheet", "title": "Flour Sheet", "kind": "sheet"},
             {"id": "notes", "title": "Baker's Notes", "kind": "text"}]
KNOWLEDGE = [{"id": "wb-001", "title": "Workbook, p. 1-2", "source": {"material": "workbook", "page": 1, "to": 2}},
             {"id": "wb-002", "title": "Workbook, p. 3", "source": {"material": "workbook", "page": 3}},
             {"id": "video-001", "title": "Shaping, 01:35", "source": {"material": "video", "at": 95}},
             {"id": "sheet-001", "title": "Flour, row 2", "source": {"material": "sheet", "row": 2}},
             {"id": "notes-001", "title": "Starter care", "source": {"material": "notes", "section": "Starter care"}},
             {"id": "plain", "title": "Plain entry"}]

WB1 = {"passage": "wb-001#1", "material": "workbook", "title": "Sourdough Workbook", "page": 1, "to": 2}
WB1_2 = {**WB1, "passage": "wb-001#2"}
WB2 = {"passage": "wb-002#1", "material": "workbook", "title": "Sourdough Workbook", "page": 3}
VID = {"passage": "video-001#1", "material": "video", "title": "Shaping a Loaf", "at": 95}
SHEET = {"passage": "sheet-001#1", "material": "sheet", "title": "Flour Sheet", "row": 2}
NOTES = {"passage": "notes-001#1", "material": "notes", "title": "Baker's Notes", "section": "Starter care"}
PLAIN = {"passage": "plain#1", "title": "Plain entry"}
ALL = ["wb-001#1", "wb-001#2", "wb-002#1", "video-001#1", "sheet-001#1", "notes-001#1", "plain#1"]

# (name, text, given, expected text, expected cites, why)
CASES = [
    ("no-marker", "Feed it daily.", ALL, "Feed it daily.", [], "unchanged byte for byte"),
    ("no-marker-spaces-kept", "Feed  it   daily. ", ALL, "Feed  it   daily. ", [], "no marker: nothing touched"),
    ("empty", "", ALL, "", [], "empty text"),
    ("brackets-not-a-marker", "Use [this] and [a#b] or [x#0].", ALL, "Use [this] and [a#b] or [x#0].", [],
     "not the grammar: kept"),
    ("valid-before-period", "Feed it daily [wb-001#1].", ALL, "Feed it daily.", [WB1], "rule 2: before a period"),
    ("valid-mid-sentence", "Feed it [wb-001#1] daily.", ALL, "Feed it daily.", [WB1], "rule 2: before a space"),
    ("valid-at-end", "Feed it daily [wb-001#1]", ALL, "Feed it daily", [WB1], "rule 2: end of text"),
    ("valid-at-start", "[wb-001#1] Feed it daily.", ALL, "Feed it daily.", [WB1], "rule 1: start, spaces after go"),
    ("valid-at-line-start", "Answer:\n[wb-001#1]  Feed it.", ALL, "Answer:\nFeed it.", [WB1], "rule 1: after a newline"),
    ("only-a-marker", "[wb-001#1]", ALL, "", [WB1], "the whole text"),
    ("glued-to-word", "daily[wb-001#1]then", ALL, "dailythen", [WB1], "rule 3: no space before: nothing added"),
    ("space-before-word-after", "daily [wb-001#1]then", ALL, "daily then", [WB1], "rule 3: one space kept"),
    ("before-newline", "Feed it [wb-001#1]\nNext.", ALL, "Feed it\nNext.", [WB1], "rule 2: before a newline"),
    ("before-comma", "Feed it [wb-001#1], then wait.", ALL, "Feed it, then wait.", [WB1], "rule 2"),
    ("before-paren", "(see the workbook [wb-001#1])", ALL, "(see the workbook)", [WB1], "rule 2: before )"),
    ("before-question", "Is it ready [wb-001#1]?", ALL, "Is it ready?", [WB1], "rule 2"),
    ("adjacent-markers", "Bake hot [wb-001#1][wb-002#1].", ALL, "Bake hot.", [WB1, WB2], "one run"),
    ("spaced-markers", "Bake hot [wb-001#1] [wb-002#1] then cool.", ALL, "Bake hot then cool.", [WB1, WB2],
     "one run, spaces inside it"),
    ("each-kind", "A [wb-002#1]. B [video-001#1]. C [sheet-001#1]. D [notes-001#1].", ALL, "A. B. C. D.",
     [WB2, VID, SHEET, NOTES], "page, at, row, section"),
    ("duplicate", "A [wb-001#1]. B [wb-001#1].", ALL, "A. B.", [WB1], "first seen wins"),
    ("order-is-text-order", "A [video-001#1]. B [wb-001#1].", ALL, "A. B.", [VID, WB1], "not given order"),
    ("two-passages-same-entry", "A [wb-001#1]. B [wb-001#2].", ALL, "A. B.", [WB1, WB1_2], "passages, not entries"),
    ("unknown-entry", "A [missing#1].", ALL, "A.", [], "stripped, no cite"),
    ("not-given-this-turn", "A [wb-002#1].", ["wb-001#1"], "A.", [], "a real passage not given: no cite"),
    ("nothing-given", "A [wb-001#1].", [], "A.", [], "no passages this turn"),
    ("mixed-valid-invalid", "A [nope#2] B [wb-001#1] C [wb-002#1].", ["wb-001#1"], "A B C.", [WB1],
     "only the given passage"),
    ("five-cites-capped", "A [wb-001#1] B [wb-001#2] C [wb-002#1] D [video-001#1] E [sheet-001#1].", ALL,
     "A B C D E.", [WB1, WB1_2, WB2, VID], "at most 4; the fifth is still stripped"),
    ("cap-counts-distinct", "A [wb-001#1] [wb-001#1] B [wb-002#1] C [video-001#1] D [sheet-001#1] E [notes-001#1].",
     ALL, "A B C D E.", [WB1, WB2, VID, SHEET], "duplicates do not use the cap"),
    ("entry-without-source", "A [plain#1].", ALL, "A.", [PLAIN], "entry title only"),
    ("nested-brackets", "See [[wb-001#1]] now.", ALL, "See [] now.", [WB1], "the inner marker only"),
    ("unicode-digits", "A [wb-001#\u0661].", ALL, "A [wb-001#\u0661].", [], "Arabic-Indic digit: not a marker"),
    ("fullwidth-digit", "A [wb-001#\uff11].", ALL, "A [wb-001#\uff11].", [], "fullwidth digit: not a marker"),
    ("fullwidth-brackets", "A \uff3bwb-001#1\uff3d.", ALL, "A \uff3bwb-001#1\uff3d.", [], "not ASCII brackets"),
    ("upper-case-id", "A [WB-001#1].", ALL, "A [WB-001#1].", [], "ids are lower case"),
    ("leading-zero", "A [wb-001#01].", ALL, "A [wb-001#01].", [], "n has no leading zero"),
    ("five-digits", "A [wb-001#12345].", ALL, "A [wb-001#12345].", [], "n is at most 4 digits"),
    ("four-digits", "A [wb-001#9999].", ALL, "A.", [], "grammar ok, not given"),
    ("space-inside", "A [ wb-001#1 ].", ALL, "A [ wb-001#1 ].", [], "no spaces inside"),
    ("markdown-link-lookalike", "Read [wb-001#1](https://x.example) now.", ALL, "Read (https://x.example) now.", [WB1],
     "a marker before ( keeps one space (rule 3); the link text is not a marker any more"),
    ("markdown-link-text", "Read [the workbook](wb-001#1) now.", ALL, "Read [the workbook](wb-001#1) now.", [],
     "not a marker"),
    ("tab-before", "Feed\t[wb-001#1] daily.", ALL, "Feed\t daily.", [WB1],
     "only U+0020 is part of a run; the tab stays and rule 2 applies (space after)"),
    ("vietnamese-text", "Cho \u0103n m\u1ed7i ng\u00e0y [wb-001#1].", ALL, "Cho \u0103n m\u1ed7i ng\u00e0y.", [WB1],
     "Unicode around a marker"),
    ("emoji-after", "Done [wb-001#1]\U0001f35e", ALL, "Done \U0001f35e", [WB1], "rule 3 before a non-ASCII char"),
    ("many-spaces-before", "Feed it    [wb-001#1].", ALL, "Feed it.", [WB1], "every space in the run goes"),
    ("run-at-start-then-text", "  [wb-001#1] [wb-002#1]   Bake.", ALL, "Bake.", [WB1, WB2], "rule 1 with leading spaces"),
    ("two-lines", "One [wb-001#1].\n[wb-002#1] Two.", ALL, "One.\nTwo.", [WB1, WB2], "per line"),
    ("hash-only", "Use # and [#1].", ALL, "Use # and [#1].", [], "an id before #"),
    ("id-with-hyphen-start", "A [-wb#1].", ALL, "A [-wb#1].", [], "an id starts with a letter or digit"),
]


def doc() -> dict:
    return {"format": cite.FORMAT, "spec": "spec/FORMAT.md#citations-cite-v1", "prompt_line": cite.PROMPT_LINE,
            "max_cites": cite.MAX_CITES, "marker": cite.MARKER.pattern, "knowledge": KNOWLEDGE,
            "materials": MATERIALS, "cases": cases()}


def cases() -> list[dict]:
    out, names = [], set()
    for name, text, given, want_text, want_cites, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate cite vector {name}")
        names.add(name)
        got = cite.apply(text, given, KNOWLEDGE, MATERIALS)
        want = {"text": want_text, "cites": want_cites}
        if got != want:
            raise AssertionError(f"cite vector {name}: cite.py gives {got}, the vector says {want}")
        out.append({"name": name, "text": text, "given": list(given), "expect": want, "why": why})
    return out
