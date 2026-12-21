"""Materials structuring (BRD-STU SPK-12, SNX-09, D-48): extracted material text -> cited knowledge entries.

This module is the reference (`materials-v1`); the portal's twin (cloud ph25 `portal/materials.js`) must give the
same result for every case of `spec/vectors/materials-v1.json`. `spec/materials.md` is the twin's spec: the
algorithm, constants, flag codes and the result shape. No model is involved, nothing is guessed or summarised,
and no PDF is parsed here: the browser's pinned WASM build (`materials-pdf-wasm`) gives the page texts.

API
  structure(kind, data, material_id, title, taken=()) -> result
      kind "pdf" (data: list of page texts), "captions" (WebVTT or SRT text), "sheet" (CSV text) or "text"
      (Markdown or plain text). `taken` = knowledge ids already in the package.
  structure_bytes(kind, data, material_id, title, taken=()) -> result   (captions, sheet, text: a file's bytes)
  merge_into(manifest, result, rights, sha256) -> a new manifest with the material and its entries (MergeError)
  result = {"material": {"id", "title", "kind"}, "entries": [{"id", "title", "text", "source"}],
            "flags": [{"code", "where"}], "review_required": True}
Lengths count Unicode code points; only the size guard counts UTF-8 bytes.
"""

from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any, Iterable

from .rules import URL, search, visible

KINDS = ("pdf", "captions", "sheet", "text")
MAX_BYTES = 2 * 1024 * 1024        # materials.size: UTF-8 bytes of the extracted text (all pages together)
MAX_PAGES = 500                    # materials.pages
MAX_ENTRIES = 200                  # materials.entries (= the schema's knowledge maxItems)
MAX_MATERIALS = 50                 # the schema's materials maxItems
MAX_FLAGS = 100
ENTRY_CHARS = 2400                 # pdf pages and plain-text blocks merge while the entry stays within this
CUE_WINDOW = 120                   # seconds: a captions entry holds the cues starting within 2 minutes of its first
TITLE_MAX = 120                    # material title, sheet row title, text heading title
SECTION_MAX = 80                   # source.section
HEADING_MAX = 80                   # a pdf page's first line longer than this is never heading-like
REPEAT_MIN_PAGES = 3               # header/footer removal needs at least this many pages with text
REPEAT_NUM, REPEAT_DEN = 3, 5      # ... and the line on at least 60 % of them
MAX_AT = 86400
ID_MAX = 40
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
SHA_RE = re.compile(r"[0-9a-f]{64}")
HEADING_WORDS = ("chapter", "section", "part", "lesson", "module", "unit", "appendix")

FATAL = ("materials.title", "materials.pages", "materials.size", "materials.encoding", "csv.quote", "csv.cr",
         "materials.empty", "materials.entries", "materials.id_taken")
MESSAGES = {
    "materials.title": "the title needs a visible character, at most 120 characters and no control or bidi character",
    "materials.pages": "more than 500 pages: split this material",
    "materials.size": "more than 2 MiB of text: split this material",
    "materials.encoding": "the file is not UTF-8 text",
    "csv.quote": "a quote in this row is not closed or not followed by a comma or a line end",
    "csv.cr": "a line break here is a lone CR: save the file with LF or CRLF line ends",
    "materials.empty": "no text found. A PDF without a text layer cannot be read: export it with text or paste the text",
    "materials.entries": "more than 200 entries: split this material",
    "materials.id_taken": "an entry id is already used by the package's knowledge: choose another material id",
    "materials.bidi": "a bidi embedding, override or isolate was removed here",
    "materials.hidden": "invisible tag characters were removed here",
    "materials.link": "a link was removed here (package text holds no links)",
    "materials.repeated": "a header or footer line repeated on most pages was removed",
    "materials.cues": "a cue with a missing or malformed timestamp was skipped",
    "materials.flags_truncated": "more flags were found than are shown",
}

_SPACES = frozenset([0x20, 0xA0, 0x1680, *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000,
                     0x09, 0x0B, 0x0C, 0x85])


class MergeError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"[{code}] {message}")
        self.code = code


class _Fatal(Exception):
    def __init__(self, code: str, where: int = 0):
        super().__init__(code)
        self.code, self.where = code, where


# ---- text ------------------------------------------------------------------------------------------------

def _chars(s: str, markup: bool) -> tuple[str, list[str]]:
    """Per code point: spaces -> U+0020, bidi controls and tag characters dropped (and reported), other controls,
    surrogates, private use, noncharacters and U+FEFF dropped. Then (captions) cue tags and entities, then NFC."""
    out: list[str] = []
    codes: list[str] = []
    for ch in s:
        cp = ord(ch)
        if cp in _SPACES:
            out.append(" ")
        elif 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069:
            codes.append("materials.bidi")
        elif 0xE0000 <= cp <= 0xE007F or 0xFFF9 <= cp <= 0xFFFB:
            codes.append("materials.hidden")
        elif cp < 0x20 or 0x7F <= cp <= 0x9F or 0xD800 <= cp <= 0xDFFF or cp == 0xFEFF \
                or 0xE000 <= cp <= 0xF8FF or cp >= 0xF0000 or 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFE) == 0xFFFE:
            continue
        else:
            out.append(ch)
    t = "".join(out)
    if markup:
        t = _strip_tags(t)
    return unicodedata.normalize("NFC", t), codes


def _strip_tags(t: str) -> str:
    """Captions: every `<...>` span on the line is removed (a `<` with no later `>` stays), then &amp; &lt; &gt;
    &nbsp; are decoded in one left-to-right pass."""
    out: list[str] = []
    i = 0
    while True:
        a = t.find("<", i)
        if a < 0:
            out.append(t[i:])
            break
        b = t.find(">", a + 1)
        if b < 0:
            out.append(t[i:])
            break
        out.append(t[i:a])
        i = b + 1
    ents = {"amp": "&", "lt": "<", "gt": ">", "nbsp": " "}
    return re.sub(r"&(amp|lt|gt|nbsp);", lambda m: ents[m.group(1)], "".join(out))


def _collapse(t: str) -> str:
    return " ".join(w for w in t.split(" ") if w)


def _line(s: str, markup: bool = False) -> tuple[str, list[str]]:
    """One line of material text: cleaned, spaces collapsed and trimmed, link tokens removed."""
    t, codes = _chars(s, markup)
    words = []
    for w in t.split(" "):
        if not w:
            continue
        if search(URL, w):
            codes.append("materials.link")
            continue
        words.append(w)
    return " ".join(words), codes


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _block(lines: list[str]) -> str:
    """Lines -> text: leading and trailing empty lines dropped, each run of empty lines kept as one."""
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)


def _cut(t: str, n: int) -> str:
    """Cut to n code points; then trailing U+0020 and a dangling U+200D are trimmed."""
    t = t[:n]
    while t and t[-1] in " \u200d":
        t = t[:-1]
    return t


def _size(s: str) -> int:
    return len(s.encode("utf-8", "surrogatepass"))


class _Run:
    def __init__(self, material_id: str, title: str):
        self.mid, self.title = material_id, title
        self.flags: list[dict] = []
        self.entries: list[dict] = []

    def flag(self, code: str, where: int) -> None:
        f = {"code": code, "where": where}
        if f not in self.flags:
            self.flags.append(f)

    def line(self, s: str, where: int, markup: bool = False) -> str:
        t, codes = _line(s, markup)
        for c in codes:
            self.flag(c, where)
        return t

    def add(self, title: str, text: str, source: dict) -> None:
        if len(self.entries) >= MAX_ENTRIES:
            raise _Fatal("materials.entries")
        n = len(self.entries) + 1
        self.entries.append({"id": f"{self.mid}-{n:03d}", "title": title, "text": text,
                             "source": {"material": self.mid, **source}})


# ---- pdf -------------------------------------------------------------------------------------------------

def _ascii_lower(s: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def _upper_words(line: str) -> bool:
    lu = 0
    for ch in line:
        cat = unicodedata.category(ch)
        if cat in ("Ll", "Lt"):
            return False
        lu += cat == "Lu"
    return lu >= 3


def heading_like(line: str) -> bool:
    """A pdf page starts a new entry when its first line is heading-like (spec/materials.md#pdf)."""
    if not line or len(line) > HEADING_MAX:
        return False
    words = line.split(" ")
    if re.fullmatch(r"#{1,6}", words[0]) and len(words) > 1:
        return True
    if len(words) > 1 and _ascii_lower(words[0]) in HEADING_WORDS and re.fullmatch(r"(?:[0-9]{1,3}|[IVXLC]{1,6}|[A-Z])[.:]?",
                                                                            words[1]):
        return True
    if len(words) > 1 and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3})*\.?", words[0]) \
            and unicodedata.category(words[1][0]) == "Lu":
        return True
    return _upper_words(line)


def _repeat_key(line: str) -> str:
    return re.sub(r"[0-9]+", "#", line)


def _pdf(run: _Run, pages: list[str]) -> None:
    # Each page: its lines cleaned, then _block (a run of empty lines kept as one paragraph break).
    clean = [_block([run.line(s, p) for s in _lines(page)]).split("\n") for p, page in enumerate(pages, start=1)]
    clean = [ls if ls != [""] else [] for ls in clean]
    # Headers and footers: the first and the last line of each page with text, each run of ASCII digits read as "#".
    with_text = [ls for ls in clean if ls]
    if len(with_text) >= REPEAT_MIN_PAGES:
        counts: dict[str, int] = {}
        for ls in with_text:
            for k in {_repeat_key(ls[0]), _repeat_key(ls[-1])}:
                counts[k] = counts.get(k, 0) + 1
        drop = {k for k, c in counts.items() if c * REPEAT_DEN >= len(with_text) * REPEAT_NUM}
        if drop:
            run.flag("materials.repeated", 0)
            for i, ls in enumerate(clean):
                if ls and _repeat_key(ls[0]) in drop:
                    ls.pop(0)
                if ls and _repeat_key(ls[-1]) in drop:
                    ls.pop()
                rest = _block(ls)
                clean[i] = rest.split("\n") if rest else []
    cur: dict | None = None

    def close() -> None:
        if cur is not None:
            p, to = cur["page"], cur["to"]
            title = f"{run.title}, p. {p}" if p == to else f"{run.title}, p. {p}\u2013{to}"
            run.add(title, cur["text"], {"page": p} if p == to else {"page": p, "to": to})

    for p, ls in enumerate(clean, start=1):
        if not ls:
            continue
        text = "\n".join(ls)
        if cur is None or heading_like(ls[0]) or len(cur["text"]) + 2 + len(text) > ENTRY_CHARS:
            close()
            cur = {"page": p, "to": p, "text": text}
        else:
            cur["text"] += "\n\n" + text
            cur["to"] = p
    close()


# ---- captions --------------------------------------------------------------------------------------------

_TS = re.compile(r"(?:([0-9]{1,3}):)?([0-5][0-9]):([0-5][0-9])[.,]([0-9]{3})")


def _seconds(s: str) -> float | None:
    m = _TS.fullmatch(s)
    if not m:
        return None
    h = int(m.group(1)) if m.group(1) else 0
    return h * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000


def _timing(line: str) -> tuple[float, float] | None:
    left, sep, right = line.partition("-->")
    if not sep:
        return None
    start = _seconds(left.strip(" "))
    rest = right.strip(" ").split(" ")
    end = _seconds(rest[0])
    if start is None or end is None or end < start or start > MAX_AT:
        return None
    return start, end


def _captions(run: _Run, text: str) -> None:
    raw = _lines(text)
    blocks: list[tuple[int, list[str]]] = []
    cur: list[str] = []
    first = 0
    for n, s in enumerate(raw, start=1):
        t, _ = _chars(s, False)
        if _collapse(t):
            if not cur:
                first = n
            cur.append(s)
        elif cur:
            blocks.append((first, cur))
            cur = []
    if cur:
        blocks.append((first, cur))
    cues: list[tuple[int, int, str]] = []  # (start second, line, text)
    for b, (n, ls) in enumerate(blocks):
        head = _collapse(_chars(ls[0], False)[0])
        if b == 0 and head.startswith("WEBVTT"):
            continue
        if head in ("NOTE", "STYLE", "REGION") or head.startswith(("NOTE ", "STYLE ", "REGION ")):
            continue
        at = 0 if "-->" in ls[0] else 1 if len(ls) > 1 and "-->" in ls[1] else -1
        timing = _timing(_collapse(_chars(ls[at], False)[0])) if at >= 0 else None
        if timing is None:
            run.flag("materials.cues", n)
            continue
        words = [w for w in (run.line(s, n, markup=True) for s in ls[at + 1:]) if w]
        if words:
            cues.append((int(timing[0]), n, " ".join(words)))
    win: dict | None = None
    for start, _n, t in cues:
        if win is not None and start < win["at"] + CUE_WINDOW:
            win["text"] += "\n" + t
            continue
        if win is not None:
            _cap_entry(run, win)
        win = {"at": start, "text": t}
    if win is not None:
        _cap_entry(run, win)


def _cap_entry(run: _Run, win: dict) -> None:
    at = win["at"]
    run.add(f"{run.title}, {at // 60:02d}:{at % 60:02d}", win["text"], {"at": at})


# ---- sheet -----------------------------------------------------------------------------------------------

def _cell(run: _Run, s: str, row: int) -> str:
    return _block([run.line(x, row) for x in _lines(s)])


def _sheet(run: _Run, text: str) -> None:
    from . import csv_import
    if text.startswith("\ufeff"):
        text = text[1:]
    try:
        recs = csv_import.records(text)
    except csv_import._Fatal as e:
        f = e.flags[0]
        raise _Fatal(f["code"], f["row"]) from None
    if not recs:
        return
    header = [_collapse(_cell(run, h, 0).replace("\n", " ")) for h in recs[0]]
    for r, rec in enumerate(recs[1:], start=1):
        cells = [_cell(run, c, r) for c in rec]
        if not any(cells):
            continue
        lines = []
        for i, v in enumerate(cells):
            if v:
                name = header[i] if i < len(header) and header[i] else f"Column {i + 1}"
                lines.append(f"{name}: {v}")
        title = _cut(_collapse(cells[0].replace("\n", " ")), TITLE_MAX) or f"{run.title}, row {r}"
        run.add(title, "\n".join(lines), {"row": r})


# ---- text ------------------------------------------------------------------------------------------------

def _heading(line: str) -> str | None:
    """`# X` or `## X` (one space after the marks once spaces are collapsed); a closing run of # is dropped."""
    if not line.startswith("#"):
        return None
    marks = 2 if line.startswith("##") else 1
    if line.startswith("###") or line[marks:marks + 1] != " ":
        return None
    t = line[marks + 1:]
    j = len(t)
    while j > 0 and t[j - 1] == "#":
        j -= 1
    if j < len(t) and (j == 0 or t[j - 1] == " "):
        t = t[:j].rstrip(" ")
    return t or None


def _text(run: _Run, text: str) -> None:
    lines = [run.line(s, n) for n, s in enumerate(_lines(text), start=1)]
    heads: list[str | None] = []
    fence = False
    for ln in lines:
        if ln.startswith(("```", "~~~")):
            fence = not fence
            heads.append(None)
            continue
        heads.append(None if fence else _heading(ln))
    if any(h is not None for h in heads):
        name, body = None, []
        for ln, h in zip(lines, heads):
            if h is None:
                body.append(ln)
                continue
            _section(run, name, body)
            name, body = h, []
        _section(run, name, body)
        return
    # Plain text: blocks at blank lines, packed while the entry stays within ENTRY_CHARS.
    blocks, cur = [], []
    for ln in lines + [""]:
        if ln:
            cur.append(ln)
        elif cur:
            blocks.append("\n".join(cur))
            cur = []
    entry = ""
    for b in blocks:
        if entry and len(entry) + 2 + len(b) <= ENTRY_CHARS:
            entry += "\n\n" + b
            continue
        if entry:
            _plain(run, entry)
        entry = b
    if entry:
        _plain(run, entry)


def _section(run: _Run, name: str | None, body: list[str]) -> None:
    text = _block(body)
    if not text:
        return
    name = name if name is not None else run.title
    run.add(_cut(name, TITLE_MAX), text, {"section": _cut(name, SECTION_MAX)})


def _plain(run: _Run, text: str) -> None:
    first = text.split("\n", 1)[0]
    run.add(_cut(first, TITLE_MAX), text, {"section": _cut(first, SECTION_MAX)})


# ---- entry points ----------------------------------------------------------------------------------------

def _check_args(kind: Any, material_id: Any, title: Any) -> None:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; materials are {', '.join(KINDS)}")
    if not isinstance(material_id, str) or not ID_RE.fullmatch(material_id) or len(material_id) > ID_MAX:
        raise ValueError("material_id must match ^[a-z0-9][a-z0-9-]*$ and have at most 40 characters")
    if not isinstance(title, str):
        raise ValueError("title must be a str")


def clean_title(title: str) -> str | None:
    """The material title as stored: one cleaned line; None when it breaks materials.title."""
    t, codes = _chars(title.replace("\r", " ").replace("\n", " "), False)
    t = _collapse(t)
    if codes or not t or not visible(t) or len(t) > TITLE_MAX:
        return None
    return t


def _result(material: dict, entries: list[dict], flags: list[dict], fatal_flag: dict | None = None) -> dict:
    """Flags sorted by `where` (stable), cut to MAX_FLAGS plus one materials.flags_truncated; the fatal flag, if any,
    comes last."""
    flags = sorted(flags, key=lambda f: f["where"])
    if len(flags) > MAX_FLAGS:
        flags = flags[:MAX_FLAGS] + [{"code": "materials.flags_truncated", "where": 0}]
    if fatal_flag is not None:
        flags.append(fatal_flag)
    return {"material": material, "entries": entries, "flags": flags, "review_required": True}


def structure(kind: str, data: Any, material_id: str, title: str, taken: Iterable[str] = ()) -> dict:
    _check_args(kind, material_id, title)
    if kind == "pdf":
        if not isinstance(data, list) or not all(isinstance(p, str) for p in data):
            raise ValueError("pdf data must be a list of page texts (str)")
    elif not isinstance(data, str):
        raise ValueError(f"{kind} data must be a str")
    taken = set(taken)
    t = clean_title(title)
    run = _Run(material_id, t or "")
    material = {"id": material_id, "title": t or "", "kind": kind}
    try:
        if t is None:
            raise _Fatal("materials.title")
        if kind == "pdf" and len(data) > MAX_PAGES:
            raise _Fatal("materials.pages")
        if (sum(_size(p) for p in data) if kind == "pdf" else _size(data)) > MAX_BYTES:
            raise _Fatal("materials.size")
        {"pdf": _pdf, "captions": _captions, "sheet": _sheet, "text": _text}[kind](run, data)
        if not run.entries:
            raise _Fatal("materials.empty")
        if any(e["id"] in taken for e in run.entries):
            raise _Fatal("materials.id_taken")
    except _Fatal as e:
        return _result(material, [], run.flags, {"code": e.code, "where": e.where})
    return _result(material, run.entries, run.flags)


WIDE_BOMS = (b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff")


def structure_bytes(kind: str, data: bytes, material_id: str, title: str, taken: Iterable[str] = ()) -> dict:
    """A captions, sheet or text file's bytes: size on the bytes, then strict UTF-8 (a UTF-8 BOM is fine)."""
    _check_args(kind, material_id, title)
    if kind == "pdf":
        raise ValueError("a PDF is never parsed here: pass the page texts to structure('pdf', ...)")
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("data must be bytes")
    data = bytes(data)
    material = {"id": material_id, "title": clean_title(title) or "", "kind": kind}
    if len(data) > MAX_BYTES:
        return _result(material, [], [], {"code": "materials.size", "where": 0})
    try:
        if data.startswith(WIDE_BOMS):
            raise UnicodeDecodeError("utf-8", data, 0, 2, "wide byte order mark")
        text = data.decode("utf-8", "strict")
    except UnicodeDecodeError:
        return _result(material, [], [], {"code": "materials.encoding", "where": 0})
    return structure(kind, text, material_id, title, taken)


def fatal(result: dict) -> bool:
    return any(f["code"] in FATAL for f in result["flags"])


def merge_into(manifest: dict, result: dict, rights: dict, sha256: str) -> dict:
    """A new manifest: `materials` gains {id, title, kind, sha256, rights}; `knowledge` gains the entries (inline
    text, with `source`). Refused (MergeError) when the result is fatal or empty, the material id or an entry id is
    taken, the package would pass 50 materials or 200 knowledge entries, or sha256/rights are malformed. The caller
    validates the new manifest (package.build: schema rev 4 rules SPK-12.*, SCR-15.source, SPK-05.material_rights)."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a dict")
    if fatal(result) or not result.get("entries"):
        raise MergeError("materials.empty", "this result has no entries to add (see its flags)")
    if not isinstance(sha256, str) or not SHA_RE.fullmatch(sha256):
        raise MergeError("materials.sha256", "sha256 must be 64 lowercase hex characters (the original file's)")
    if not isinstance(rights, dict):
        raise MergeError("materials.rights", "rights must be an object {owner, licence[, release_ref]}")
    mat = result["material"]
    materials = list(manifest.get("materials", []))
    knowledge = list(manifest.get("knowledge", []))
    if any(isinstance(m, dict) and m.get("id") == mat["id"] for m in materials):
        raise MergeError("materials.id_taken", f"material '{mat['id']}' is already in the package")
    have = {k.get("id") for k in knowledge if isinstance(k, dict)}
    clash = [e["id"] for e in result["entries"] if e["id"] in have]
    if clash:
        raise MergeError("materials.id_taken", f"knowledge id '{clash[0]}' is already in the package")
    if len(materials) + 1 > MAX_MATERIALS:
        raise MergeError("materials.count", "a package declares at most 50 materials")
    if len(knowledge) + len(result["entries"]) > MAX_ENTRIES:
        raise MergeError("materials.entries", "a package holds at most 200 knowledge entries")
    out = copy.deepcopy(manifest)
    out["materials"] = materials + [{"id": mat["id"], "title": mat["title"], "kind": mat["kind"], "sha256": sha256,
                                     "rights": copy.deepcopy(rights)}]
    out["knowledge"] = knowledge + [copy.deepcopy(e) for e in result["entries"]]
    return out


def review_lines(result: dict) -> list[str]:
    """What the CLI prints for the creator's review: one line per entry, then one per flag."""
    out = [f"{e['id']}  {e['title']}  ({len(e['text'])} characters)" for e in result["entries"]]
    for f in result["flags"]:
        where = f" at {f['where']}" if f["where"] else ""
        out.append(f"{f['code']}{where}: {MESSAGES.get(f['code'], '')}")
    return out
