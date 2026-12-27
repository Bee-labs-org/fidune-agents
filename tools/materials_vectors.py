"""Vectors `spec/vectors/materials-v1.json` (fidune.materials-vectors.v1) for the portal's twin (cloud ph25).

A case is {name, kind, material_id, title, input, [taken], expect[, compare, entry_count]}:
  input  {"data": str | [str]}                 structure(kind, data, ...)
         {"data_hex": hex}                      structure_bytes(kind, bytes.fromhex(hex), ...)
         {"repeat": {"unit": str, "times": n}}  data = unit repeated n times (pdf: a list of n copies of unit)
  expect the whole result; with compare "flags", only `flags` and `material` are compared and `entry_count` gives
         len(entries) (generated inputs whose entries would make the file large).
Every expectation below is written by hand; `cases()` raises when materials.py disagrees.
"""

from __future__ import annotations

from fidune_agents import materials as M

FORMAT = "fidune.materials-vectors.v1"


def F(code: str, where: int = 0) -> dict:
    return {"code": code, "where": where}


def E(mid: str, n: int, title: str, text: str, **source) -> dict:
    return {"id": f"{mid}-{n:03d}", "title": title, "text": text, "source": {"material": mid, **source}}


def R(kind: str, mid: str, title: str, entries: list, *flags: dict) -> dict:
    return {"material": {"id": mid, "title": title, "kind": kind}, "entries": entries, "flags": list(flags),
            "review_required": True}


def _pdf() -> list:
    b = "book"

    def ok(entries, *flags):
        return R("pdf", b, "Book", entries, *flags)

    def one(text, page=1, to=None, *flags):
        t = f"Book, p. {page}" if to is None else f"Book, p. {page}\u2013{to}"
        src = {"page": page} if to is None else {"page": page, "to": to}
        return ok([E(b, 1, t, text, **src)], *flags)

    two = lambda a, b2, p2=2: ok([E(b, 1, "Book, p. 1", a, page=1), E(b, 2, f"Book, p. {p2}", b2, page=p2)])
    return [
        ("pdf-one-page", ["Hello world."], one("Hello world.")),
        ("pdf-merge-two-pages", ["A.", "B."], one("A.\n\nB.", 1, 2)),
        ("pdf-threshold-exact-merges", ["a" * 1199, "b" * 1199], one("a" * 1199 + "\n\n" + "b" * 1199, 1, 2)),
        ("pdf-threshold-over-splits", ["a" * 1200, "b" * 1199], two("a" * 1200, "b" * 1199)),
        ("pdf-long-page-alone", ["a" * 3000, "b"], two("a" * 3000, "b")),
        ("pdf-heading-chapter", ["Intro.", "Chapter 2\nText."], two("Intro.", "Chapter 2\nText.")),
        ("pdf-not-heading-part-of", ["Intro.", "Part of it\nText."], one("Intro.\n\nPart of it\nText.", 1, 2)),
        ("pdf-heading-roman-word", ["Intro.", "Part IV\nText."], two("Intro.", "Part IV\nText.")),
        ("pdf-heading-numbered", ["Intro.", "2.1 Methods\nText."], two("Intro.", "2.1 Methods\nText.")),
        ("pdf-heading-capitals", ["Intro.", "PART TWO\nText."], two("Intro.", "PART TWO\nText.")),
        ("pdf-heading-capitals-vietnamese", ["Intro.", "CHƯƠNG MỘT\nText."], two("Intro.", "CHƯƠNG MỘT\nText.")),
        ("pdf-heading-markdown", ["Intro.", "# Two\nText."], two("Intro.", "# Two\nText.")),
        ("pdf-not-heading-sentence", ["Intro.", "chapter two of my life began\nText."],
         one("Intro.\n\nchapter two of my life began\nText.", 1, 2)),
        ("pdf-not-heading-two-capitals", ["Intro.", "OK then.\nText."], one("Intro.\n\nOK then.\nText.", 1, 2)),
        ("pdf-heading-too-long", ["Intro.", "CHAPTER " + "X" * 73], one("Intro.\n\nCHAPTER " + "X" * 73, 1, 2)),
        ("pdf-heading-at-80", ["Intro.", "CHAPTER " + "X" * 72], two("Intro.", "CHAPTER " + "X" * 72)),
        ("pdf-hyphenated-line-end-kept", ["exam-\nple text"], one("exam-\nple text")),
        ("pdf-ligature-kept-nfc", ["\ufb01ne cafe\u0301"], one("\ufb01ne caf\u00e9")),
        ("pdf-empty-pages-inside-range", ["A.", "", "  \n ", "B."], one("A.\n\nB.", 1, 4)),
        ("pdf-empty-first-page", ["", "B."], one("B.", 2)),
        ("pdf-all-pages-empty", ["", " \t\n"], R("pdf", b, "Book", [], F("materials.empty"))),
        ("pdf-no-pages", [], R("pdf", b, "Book", [], F("materials.empty"))),
        ("pdf-header-footer-dropped",
         ["Acme Guide\nBody one.\nPage 1 of 3", "Acme Guide\nBody two.\nPage 2 of 3", "Acme Guide\nBody three.\nPage 3 of 3"],
         one("Body one.\n\nBody two.\n\nBody three.", 1, 3, F("materials.repeated"))),
        ("pdf-header-below-share-kept", ["Acme\nOne.", "Acme\nTwo.", "Three.", "Four.", "Five."],
         one("Acme\nOne.\n\nAcme\nTwo.\n\nThree.\n\nFour.\n\nFive.", 1, 5)),
        ("pdf-header-at-share-dropped", ["Acme\nOne.", "Acme\nTwo.", "Acme\nThree.", "Four.", "Five."],
         one("One.\n\nTwo.\n\nThree.\n\nFour.\n\nFive.", 1, 5, F("materials.repeated"))),
        ("pdf-two-pages-no-header-rule", ["Acme\nOne.", "Acme\nTwo."], one("Acme\nOne.\n\nAcme\nTwo.", 1, 2)),
        ("pdf-page-numbers-dropped", ["One.\n1", "Two.\n2", "Three.\n3"],
         one("One.\n\nTwo.\n\nThree.", 1, 3, F("materials.repeated"))),
        ("pdf-link-removed", ["See https://example.com now."], one("See now.", 1, None, F("materials.link", 1))),
        ("pdf-paragraph-break-kept-once", ["A.\n\n\n\nB."], one("A.\n\nB.")),
        ("pdf-spaces-collapsed", ["  a \t  b  \u00a0c \u3000"], one("a b c")),
        ("pdf-controls-dropped", ["a\u0000b\u0007c\u200bd\ufeffe"], one("abc\u200bde")),
        ("pdf-bidi-removed-flagged", ["a\u202eb", "c\u2067d\u2069"], one("ab\n\ncd", 1, 2, F("materials.bidi", 1),
                                                                      F("materials.bidi", 2))),
        ("pdf-tag-characters-removed", ["a\U000e0041\U000e0042b"], one("ab", 1, None, F("materials.hidden", 1))),
        ("pdf-crlf-and-cr", ["a\r\nb\rc"], one("a\nb\nc")),
        ("pdf-lone-surrogate-dropped", ["a\ud800b"], one("ab")),
    ]


def _captions() -> list:
    t = "talk"

    def ok(*entries, flags=()):
        return R("captions", t, "Talk", list(entries), *flags)

    e = lambda n, at, text: E(t, n, f"Talk, {at // 60:02d}:{at % 60:02d}", text, at=at)
    empty = lambda *flags: R("captions", t, "Talk", [], *flags, F("materials.empty"))
    cue = lambda a, b, text: f"{a} --> {b}\n{text}\n\n"
    return [
        ("vtt-basic", "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nHello.\n", ok(e(1, 1, "Hello."))),
        ("vtt-bom-header-text-settings",
         "\ufeffWEBVTT - a talk\n\n00:01.500 --> 00:03.000 align:start position:10%\nHi.\n", ok(e(1, 1, "Hi."))),
        ("vtt-hours", "WEBVTT\n\n01:02:03.000 --> 01:02:05.000\nLate.\n", ok(e(1, 3723, "Late."))),
        ("vtt-cue-identifier", "WEBVTT\n\nintro\n00:00:02.000 --> 00:00:03.000\nA.\n", ok(e(1, 2, "A."))),
        ("vtt-note-style-region-skipped",
         "WEBVTT\n\nNOTE a comment\nmore\n\nSTYLE\n::cue { color: red }\n\nREGION\nid:a\n\n00:00:01.000 --> 00:00:02.000\nA.\n",
         ok(e(1, 1, "A."))),
        ("vtt-tags-and-entities", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<v Ann><i>Hi</i> &amp; bye &lt;3</v>\n",
         ok(e(1, 1, "Hi & bye <3"))),
        ("vtt-unclosed-angle-kept", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\na < b\n", ok(e(1, 1, "a < b"))),
        ("vtt-multiline-cue", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nline one\n  line two \n",
         ok(e(1, 1, "line one line two"))),
        ("srt-basic", "1\n00:00:05,000 --> 00:00:07,000\nOne.\n\n2\n00:00:08,000 --> 00:00:09,000\nTwo.\n",
         ok(e(1, 5, "One.\nTwo."))),
        ("srt-crlf", "1\r\n00:00:05,000 --> 00:00:07,000\r\nOne.\r\n\r\n2\r\n00:00:08,000 --> 00:00:09,000\r\nTwo.\r\n",
         ok(e(1, 5, "One.\nTwo."))),
        ("srt-bom", "\ufeff1\n00:00:05,000 --> 00:00:07,000\nOne.\n", ok(e(1, 5, "One."))),
        ("captions-mixed-separators", cue("00:00:01,000", "00:00:02.000", "A."), ok(e(1, 1, "A."))),
        ("captions-window-just-under", cue("00:00:00.000", "00:00:01.000", "A.") + cue("00:01:59.999", "00:02:01.000", "B."),
         ok(e(1, 0, "A.\nB."))),
        ("captions-window-at-two-minutes", cue("00:00:00.000", "00:00:01.000", "A.") + cue("00:02:00.000", "00:02:01.000", "B."),
         ok(e(1, 0, "A."), e(2, 120, "B."))),
        ("captions-window-from-first-cue",
         cue("00:00:00.000", "00:00:01.000", "A.") + cue("00:01:40.000", "00:01:41.000", "B.")
         + cue("00:02:30.000", "00:02:31.000", "C."), ok(e(1, 0, "A.\nB."), e(2, 150, "C."))),
        ("captions-overlapping-cues", cue("00:00:01.000", "00:00:10.000", "A.") + cue("00:00:05.000", "00:00:06.000", "B."),
         ok(e(1, 1, "A.\nB."))),
        ("captions-out-of-order-kept-in-file-order",
         cue("00:03:00.000", "00:03:01.000", "A.") + cue("00:00:10.000", "00:00:11.000", "B."), ok(e(1, 180, "A.\nB."))),
        ("captions-malformed-timestamp-skipped",
         cue("00:00:1.000", "00:00:02.000", "X.") + cue("00:00:03.000", "00:00:04.000", "Y."),
         ok(e(1, 3, "Y."), flags=[F("materials.cues", 1)])),
        ("captions-end-before-start", cue("00:00:05.000", "00:00:04.000", "X."), empty(F("materials.cues", 1))),
        ("captions-no-arrow", "1\nHello\n", empty(F("materials.cues", 1))),
        ("captions-minutes-60", cue("00:60:00.000", "01:00:01.000", "X."), empty(F("materials.cues", 1))),
        ("captions-over-a-day", cue("25:00:00.000", "25:00:01.000", "X."), empty(F("materials.cues", 1))),
        ("captions-at-a-day", cue("24:00:00.000", "24:00:01.000", "X."), ok(e(1, 86400, "X."))),
        ("captions-two-digit-fraction", cue("00:00:01.00", "00:00:02.000", "X."), empty(F("materials.cues", 1))),
        ("captions-cue-without-text", "00:00:01.000 --> 00:00:02.000\n", empty()),
        ("captions-flag-line-numbers",
         "WEBVTT\n\nbad\nno timing\n\n00:00:01.000 --> 00:00:02.000\nsee https://x.example/a ok\n",
         ok(e(1, 1, "see ok"), flags=[F("materials.cues", 3), F("materials.link", 6)])),
        ("captions-empty-file", "", empty()),
    ]


def _sheet() -> list:
    s = "tips"
    ok = lambda *entries: R("sheet", s, "Tips", list(entries))
    e = lambda n, title, text, row: E(s, n, title, text, row=row)
    return [
        ("sheet-basic", "tip,detail\nWater,Drink often\n", ok(e(1, "Water", "tip: Water\ndetail: Drink often", 1))),
        ("sheet-quotes", 'tip,detail\n"Say ""hi""","a, b"\n', ok(e(1, 'Say "hi"', 'tip: Say "hi"\ndetail: a, b', 1))),
        ("sheet-multiline-cell", 'tip,detail\nRest,"Line one\nLine two"\n',
         ok(e(1, "Rest", "tip: Rest\ndetail: Line one\nLine two", 1))),
        ("sheet-multiline-first-cell-title", 'tip\n"A\nB"\n', ok(e(1, "A B", "tip: A\nB", 1))),
        ("sheet-blank-rows-keep-row-numbers", "tip\n\nA\n,\nB\n", ok(e(1, "A", "tip: A", 2), e(2, "B", "tip: B", 4))),
        ("sheet-empty-first-cell", "tip,detail\n,Only detail\n", ok(e(1, "Tips, row 1", "detail: Only detail", 1))),
        ("sheet-extra-cell", "tip\nA,B\n", ok(e(1, "A", "tip: A\nColumn 2: B", 1))),
        ("sheet-empty-header-name", "tip,\nA,B\n", ok(e(1, "A", "tip: A\nColumn 2: B", 1))),
        ("sheet-crlf-bom", "\ufefftip,detail\r\nA,B\r\n", ok(e(1, "A", "tip: A\ndetail: B", 1))),
        ("sheet-title-cut-120", "tip\n" + "x" * 130 + "\n", ok(e(1, "x" * 120, "tip: " + "x" * 130, 1))),
        ("sheet-formula-kept-as-text", "tip\n=1+1\n", ok(e(1, "=1+1", "tip: =1+1", 1))),
        ("sheet-header-only", "tip,detail\n", R("sheet", s, "Tips", [], F("materials.empty"))),
        ("sheet-unclosed-quote", 'tip\n"open\n', R("sheet", s, "Tips", [], F("csv.quote", 1))),
        ("sheet-lone-cr", "tip\rA\n", R("sheet", s, "Tips", [], F("csv.cr", 0))),
        ("sheet-bidi-cell", "tip\nA\u202eB\n", R("sheet", s, "Tips", [e(1, "AB", "tip: AB", 1)], F("materials.bidi", 1))),
    ]


def _text() -> list:
    n = "notes"
    ok = lambda *entries, flags=(): R("text", n, "Notes", list(entries), *flags)
    e = lambda i, title, text, section=None: E(n, i, title, text, section=section if section is not None else title)
    zwj = "x" * 78 + "\U0001f468\u200d\U0001f469"
    return [
        ("md-headings", "# One\nA.\n## Two\nB.\n", ok(e(1, "One", "A."), e(2, "Two", "B."))),
        ("md-preamble-uses-title", "Intro.\n# One\nA.", ok(e(1, "Notes", "Intro."), e(2, "One", "A."))),
        ("md-h3-not-a-split", "# One\nA.\n### Sub\nB.", ok(e(1, "One", "A.\n### Sub\nB."))),
        ("md-closing-hashes", "## Two ##\nB.", ok(e(1, "Two", "B."))),
        ("md-hash-inside-heading-kept", "# C# notes\nB.", ok(e(1, "C# notes", "B."))),
        ("md-no-space-not-a-heading", "#One\nA.", ok(e(1, "#One", "#One\nA."))),
        ("md-unicode-heading", "# T\u1eadp luy\u1ec7n \U0001f4aa\nB\u00e0i m\u1ed9t.",
         ok(e(1, "T\u1eadp luy\u1ec7n \U0001f4aa", "B\u00e0i m\u1ed9t."))),
        ("md-heading-nfc", "# Cafe\u0301\nA.", ok(e(1, "Caf\u00e9", "A."))),
        ("md-crlf", "# One\r\nA.\r\n\r\n\r\nB.\r\n", ok(e(1, "One", "A.\n\nB."))),
        ("md-empty-section-skipped", "# One\n# Two\nB.", ok(e(1, "Two", "B."))),
        ("md-fence-hides-headings", "# One\n```\n# not a heading\n```\n", ok(e(1, "One", "```\n# not a heading\n```"))),
        ("md-heading-cut", "# " + "Ab" * 50 + "\nX.", ok(e(1, "Ab" * 50, "X.", "Ab" * 40))),
        ("plain-blocks-merge", "A.\n\nB.", ok(e(1, "A.", "A.\n\nB."))),
        ("plain-threshold-exact", "a" * 1199 + "\n\n" + "b" * 1199,
         ok(e(1, "a" * 120, "a" * 1199 + "\n\n" + "b" * 1199, "a" * 80))),
        ("plain-threshold-over", "a" * 1200 + "\n\n" + "b" * 1199,
         ok(e(1, "a" * 120, "a" * 1200, "a" * 80), e(2, "b" * 120, "b" * 1199, "b" * 80))),
        ("plain-cut-drops-dangling-zwj", zwj + "\nmore", ok(e(1, zwj, zwj + "\nmore", "x" * 78 + "\U0001f468"))),
        ("text-bidi-isolate-flagged", "a\u2066b\u2069\n", ok(e(1, "ab", "ab"), flags=[F("materials.bidi", 1)])),
        ("text-link-www-removed", "Visit www.example.com today", ok(e(1, "Visit today", "Visit today"),
                                                                    flags=[F("materials.link", 1)])),
        ("text-javascript-link-removed", "x\nRun javascript:alert(1) now", ok(e(1, "x", "x\nRun now"),
                                                                            flags=[F("materials.link", 2)])),
        ("text-whitespace-only", "  \n\n\t\n", R("text", n, "Notes", [], F("materials.empty"))),
        ("text-flags-truncated", "a\u202e\n" * 101,
         R("text", n, "Notes", [e(1, "a", "\n".join(["a"] * 101))],
           *[F("materials.bidi", i) for i in range(1, 101)], F("materials.flags_truncated"))),
    ]


def _guards() -> list:
    """(name, kind, input, title, taken, expect, options)."""
    n = "notes"
    fatal = lambda *flags, title="Notes", kind="text": R(kind, n, title, [], *flags)
    a = E(n, 1, "A.", "A.", section="A.")
    unit = "a" * 2399 + "\n\n"
    return [
        ("size-over", "text", {"repeat": {"unit": "a", "times": M.MAX_BYTES + 1}}, "Notes", (),
         fatal(F("materials.size")), {}),
        ("size-exact", "text", {"repeat": {"unit": "a", "times": M.MAX_BYTES}}, "Notes", (),
         fatal(), {"compare": "flags", "entry_count": 1}),
        ("size-counts-utf8-bytes", "text", {"repeat": {"unit": "\U0001f4aa", "times": M.MAX_BYTES // 4 + 1}}, "Notes",
         (), fatal(F("materials.size")), {}),
        ("size-pdf-all-pages", "pdf", {"repeat": {"unit": "a" * (M.MAX_BYTES // 400 + 1), "times": 400}}, "Notes", (),
         fatal(F("materials.size"), kind="pdf"), {}),
        ("pages-501", "pdf", {"repeat": {"unit": "x", "times": 501}}, "Notes", (),
         fatal(F("materials.pages"), kind="pdf"), {}),
        ("pages-500-all-repeated", "pdf", {"repeat": {"unit": "x", "times": 500}}, "Notes", (),
         fatal(F("materials.repeated"), F("materials.empty"), kind="pdf"), {}),
        ("entries-200", "text", {"repeat": {"unit": unit, "times": 200}}, "Notes", (),
         fatal(), {"compare": "flags", "entry_count": 200}),
        ("entries-201", "text", {"repeat": {"unit": unit, "times": 201}}, "Notes", (), fatal(F("materials.entries")), {}),
        ("id-taken", "text", {"data": "A."}, "Notes", ("notes-001",), fatal(F("materials.id_taken")), {}),
        ("id-material-name-free", "text", {"data": "A."}, "Notes", ("notes", "notes-002"), R("text", n, "Notes", [a]), {}),
        ("title-bidi", "text", {"data": "A."}, "Bad\u202e", (), fatal(F("materials.title"), title=""), {}),
        ("title-blank", "text", {"data": "A."}, " \u200b ", (), fatal(F("materials.title"), title=""), {}),
        ("title-121", "text", {"data": "A."}, "t" * 121, (), fatal(F("materials.title"), title=""), {}),
        ("title-120", "text", {"data": "A."}, "t" * 120, (), R("text", n, "t" * 120, [a]), {}),
        ("title-collapsed", "text", {"data": "A."}, " My\n  Notes\t", (), R("text", n, "My Notes", [a]), {}),
        ("bytes-utf16-bom", "text", {"data_hex": "fffe41002e00"}, "Notes", (), fatal(F("materials.encoding")), {}),
        ("bytes-invalid-utf8", "text", {"data_hex": "c328"}, "Notes", (), fatal(F("materials.encoding")), {}),
        ("bytes-encoded-surrogate", "text", {"data_hex": "eda080"}, "Notes", (), fatal(F("materials.encoding")), {}),
        ("bytes-utf8-bom-ok", "text", {"data_hex": "efbbbf412e"}, "Notes", (), R("text", n, "Notes", [a]), {}),
        ("bytes-captions", "captions", {"data_hex": "30303a30313a30322e303030202d2d3e2030303a30313a30332e3030300a48692e0a"},
         "Notes", (), R("captions", n, "Notes", [E(n, 1, "Notes, 01:02", "Hi.", at=62)]), {}),
    ]


def _input(kind: str, inp: dict):
    if "data_hex" in inp:
        return bytes.fromhex(inp["data_hex"])
    if "repeat" in inp:
        r = inp["repeat"]
        return [r["unit"]] * r["times"] if kind == "pdf" else r["unit"] * r["times"]
    return inp["data"]


def _all() -> list:
    out = []
    for kind, mid, title, rows in (("pdf", "book", "Book", _pdf()), ("captions", "talk", "Talk", _captions()),
                                   ("sheet", "tips", "Tips", _sheet()), ("text", "notes", "Notes", _text())):
        out += [(name, kind, {"data": data}, title, (), expect, {}, mid) for name, data, expect in rows]
    out += [(*row, "notes") for row in _guards()]
    return out


def cases() -> list[dict]:
    out, names = [], set()
    for name, kind, inp, title, taken, expect, options, mid in _all():
        if name in names:
            raise AssertionError(f"duplicate case name {name}")
        names.add(name)
        data = _input(kind, inp)
        if isinstance(data, bytes):
            got = M.structure_bytes(kind, data, mid, title, taken)
        else:
            got = M.structure(kind, data, mid, title, taken)
        case = {"name": name, "kind": kind, "material_id": mid, "title": title, "input": inp}
        if taken:
            case["taken"] = list(taken)
        if options.get("compare") == "flags":
            want_n = options["entry_count"]
            if got["flags"] != expect["flags"] or got["material"] != expect["material"] or len(got["entries"]) != want_n:
                raise AssertionError(f"{name}: flags {got['flags']!r}, {len(got['entries'])} entries")
            case.update(expect={"material": expect["material"], "flags": expect["flags"]}, compare="flags",
                        entry_count=want_n)
        else:
            if got != expect:
                raise AssertionError(f"{name}: structure gave {got!r}, expected {expect!r}")
            case["expect"] = expect
        out.append(case)
    return out


def doc() -> dict:
    return {"format": FORMAT, "spec": "spec/materials.md",
            "constants": {"MAX_BYTES": M.MAX_BYTES, "MAX_PAGES": M.MAX_PAGES, "MAX_ENTRIES": M.MAX_ENTRIES,
                          "MAX_FLAGS": M.MAX_FLAGS, "ENTRY_CHARS": M.ENTRY_CHARS, "CUE_WINDOW": M.CUE_WINDOW,
                          "TITLE_MAX": M.TITLE_MAX, "SECTION_MAX": M.SECTION_MAX, "HEADING_MAX": M.HEADING_MAX,
                          "REPEAT_MIN_PAGES": M.REPEAT_MIN_PAGES, "REPEAT_SHARE": [M.REPEAT_NUM, M.REPEAT_DEN]},
            "cases": cases()}
