"""Knowledge passages and BM25 retrieval (contract 2026-12-14 §H, SRT-12). Twin of cloud `studio-package` `passages.rs`.

Every step here is written so the Rust port can mirror it exactly (the vectors in tests/parity/expected.json,
`cases.passages`, `cases.passage_split` and `cases.tokens`, are the arbiter):

  fold(text)      lower-case, NFKD, drop every mark (Unicode general category M: Mn, Mc, Me; Rust
                  `unicode_normalization::char::is_combining_mark`), then "đ" -> "d".
  tokens(text)    the maximal runs of ASCII [a-z0-9] in fold(text). Anything else separates tokens, so
                  "Tập luyện" -> ["tap", "luyen"] and "warm-up" -> ["warm", "up"]. No stop words.
  split(pkg)      knowledge entries in manifest order. Each entry's text is cut into paragraphs at blank lines
                  (`\\n[ \\t]*\\n`), each stripped of surrounding whitespace, empty ones dropped. A paragraph of at
                  most 800 characters (code points) is one passage. A longer one is cut into sentences
                  (`[^.!?\\n]+[.!?]*`, each stripped, empty dropped) packed greedily, joined by one space, into
                  passages of at most 800 characters; a single sentence over 800 is cut every 800 characters.
                  Passage id = "<knowledge id>#<n>", n from 1 within that entry.
  bm25            k1 = 1.2, b = 0.75 over the passages' tokens; idf = ln((N - df + 0.5) / (df + 0.5) + 1);
                  the query is the set of distinct tokens of the message plus the last two person lines.
  select          rank by score (higher first; equal scores keep passage order), keep scores > 0, take the
                  top 4, then walk them in rank order and keep each one whose est_tokens still fits the
                  passage budget (Lite 1,500 / Core 3,000 tokens); one that does not fit is skipped.
"""

from __future__ import annotations

import math
import re
import unicodedata

PASSAGE_CHARS = 800
TOP_K = 4
K1 = 1.2
B = 0.75
PASSAGE_BUDGET = {"lite": 1500, "core": 3000}

_PARAGRAPH = re.compile(r"\n[ \t]*\n")
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")
_TOKEN = re.compile(r"[a-z0-9]+")


def est_tokens(text: str) -> int:
    """SRT-12: ceil(utf8_bytes / 3)."""
    return (len(text.encode("utf-8")) + 2) // 3


def fold(text: str) -> str:
    out = unicodedata.normalize("NFKD", text.lower())
    out = "".join(c for c in out if not unicodedata.category(c).startswith("M"))
    return out.replace("đ", "d")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(fold(text))


def _cut(paragraph: str) -> list[str]:
    if len(paragraph) <= PASSAGE_CHARS:
        return [paragraph]
    sentences = [s.strip() for s in _SENTENCE.findall(paragraph)]
    out, cur = [], ""
    for s in sentences:
        if not s:
            continue
        while len(s) > PASSAGE_CHARS:  # a sentence over the cap is cut every 800 characters
            if cur:
                out.append(cur)
                cur = ""
            out.append(s[:PASSAGE_CHARS])
            s = s[PASSAGE_CHARS:].strip()
        if not s:
            continue
        if not cur:
            cur = s
        elif len(cur) + 1 + len(s) <= PASSAGE_CHARS:
            cur = cur + " " + s
        else:
            out.append(cur)
            cur = s
    if cur:
        out.append(cur)
    return out


def split_text(kid: str, text: str) -> list[dict]:
    out = []
    for para in _PARAGRAPH.split(text):
        para = para.strip()
        if not para:
            continue
        for chunk in _cut(para):
            out.append({"id": f"{kid}#{len(out) + 1}", "text": chunk})
    return out


def split(pkg) -> list[dict]:
    """The package's passages (done once when the package loads)."""
    out = []
    for k in pkg.knowledge:
        out.extend(split_text(k["id"], k["text"]))
    return out


def query_tokens(message: str, person_lines: list[str] = ()) -> list[str]:
    """Distinct tokens of the message plus the last two person lines, in first-seen order."""
    seen: list[str] = []
    for text in [message, *list(person_lines)[-2:]]:
        for t in tokens(text):
            if t not in seen:
                seen.append(t)
    return seen


def scores(passages: list[dict], query: list[str]) -> list[float]:
    docs = [tokens(p["text"]) for p in passages]
    n = len(docs)
    if n == 0:
        return []
    avgdl = sum(len(d) for d in docs) / n
    df = {q: sum(1 for d in docs if q in d) for q in query}
    out = []
    for d in docs:
        dl, s = len(d), 0.0
        for q in query:
            tf = d.count(q)
            if tf == 0:
                continue
            idf = math.log((n - df[q] + 0.5) / (df[q] + 0.5) + 1.0)
            s += idf * (tf * (K1 + 1.0)) / (tf + K1 * (1.0 - B + B * dl / avgdl))
        out.append(s)
    return out


def select(passages: list[dict], message: str, person_lines: list[str] = (), tier: str = "lite") -> list[dict]:
    """The passages a turn's envelope gets (rank order)."""
    q = query_tokens(message, person_lines)
    sc = scores(passages, q)
    ranked = sorted((i for i in range(len(passages)) if sc[i] > 0), key=lambda i: (-sc[i], i))[:TOP_K]
    budget, out = PASSAGE_BUDGET[tier], []
    for i in ranked:
        cost = est_tokens(passages[i]["text"])
        if cost <= budget:
            out.append(passages[i])
            budget -= cost
    return out
