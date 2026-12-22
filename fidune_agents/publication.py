"""Space publications: `fidune.publication.v1` (SSV-01/02/05/13/18/25, lead D-70; plan 20261219-2126 phase 23).

    problems(doc) -> ["[RULE] where: message", ...]     in check order; [] = accepted
    dataset_sha256(columns, rows) -> hex                 the content address of a dataset (SSV-13: one snapshot)
    made_by_label(doc) -> "Made by <creator>[ · Reviewed by <reviewed_by>]"

A publication is a Space-table record, shown in Showcase; the plane and the app validate it with the same vectors
(spec/vectors/publication-v1.json), and it never reaches the enclave or a package (D-19 pattern). Check order: size
(`SSV-01.size`, 1 MiB of canonical JSON), the schema (`SSV-01.schema`; nothing else runs when it fails), each block's
fields by type and its chart (`SSV-01.schema`), datasets (`SSV-01.rights`, `SSV-01.dataset`), every text
(`SSV-01.text`: `surface.clean_text`), corrections (`SSV-01.correction`), who made it (`SSV-18.made_by`) and the
sponsor (`SSV-30.*`, sponsor.py).

- **Datasets** carry a source and rights (SSV-01 acceptance: a dataset without rights is refused), a real `as_of`
  date and `sha256` = sha256 of canonical `{columns, rows}`; every row has one cell per column; column names are
  unique; a `dataset_table` names a dataset of this publication.
- **Corrections** are the whole history: their versions are exactly 2..`version`, in order, at ascending UTC times.
- **members_only** (added 2026-12-22, W7; STQ-73, SPY-14, D-84, D-91): optional boolean, default false; additive, the
  format id is unchanged. A non-boolean is `SSV-01.schema`. It lives on this Space record, never in a package.
- **Who made it** (SSV-18): the label is fixed; a text may say "reviewed by" only when `made_by.reviewed_by` is set,
  and the reviewer is not the creator.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path

from .schema import validate

FORMAT = "fidune.publication.v1"
SPEC = Path(__file__).resolve().parent / "fidune-publication-v1.schema.json"
CHART_SPEC = Path(__file__).resolve().parent.parent / "spec" / "components" / "chart.v2.schema.json"
MAX_BYTES = 1024 * 1024
BLOCK_FIELDS = {"text": ("text",), "heading": ("text",), "chart_v2": ("chart",), "dataset_table": ("dataset",),
                "open_experience": ("experience", "label")}
HEADING_CHARS = 120
REVIEWED = re.compile(r"(?i)(?<![a-z0-9])reviewed +by(?![a-z0-9])")


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def dataset_sha256(columns: list, rows: list) -> str:
    return hashlib.sha256(canonical({"columns": columns, "rows": rows})).hexdigest()


def _schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _real_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def texts(doc: dict) -> list[tuple[str, str]]:
    """(where, text) of every creator-written string a person sees, in document order."""
    out = [("title", doc["title"])]
    for i, b in enumerate(doc["blocks"]):
        for k in ("text", "label"):
            if k in b:
                out.append((f"blocks[{i}].{k}", b[k]))
        if b["type"] == "chart_v2" and isinstance(b.get("chart"), dict):
            out.append((f"blocks[{i}].chart.title", b["chart"].get("title", "")))
            out += [(f"blocks[{i}].chart.points[{j}].x", p.get("x", ""))
                    for j, p in enumerate(b["chart"].get("points", []))]
    for i, d in enumerate(doc["datasets"]):
        out += [(f"datasets[{i}].title", d["title"]), (f"datasets[{i}].source", d["source"])]
        out += [(f"datasets[{i}].columns[{j}]", c) for j, c in enumerate(d["columns"])]
        out += [(f"datasets[{i}].rows[{r}][{j}]", c) for r, row in enumerate(d["rows"]) for j, c in enumerate(row)
                if isinstance(c, str)]
    out += [(f"corrections[{i}].nature", c["nature"]) for i, c in enumerate(doc["corrections"])]
    out += [(f"made_by.{k}", doc["made_by"][k]) for k in ("creator", "reviewed_by") if k in doc["made_by"]]
    return out


def _blocks(doc: dict, out: list[str]) -> None:
    chart_schema = json.loads(CHART_SPEC.read_text(encoding="utf-8"))
    for i, b in enumerate(doc["blocks"]):
        want = BLOCK_FIELDS[b["type"]]
        missing = [k for k in want if k not in b]
        extra = sorted(k for k in b if k != "type" and k not in want)
        if missing or extra:
            out.append(f"[SSV-01.schema] blocks[{i}]: a {b['type']} block has {list(want)} (missing {missing}, "
                       f"extra {extra})")
            continue
        if b["type"] == "heading" and len(b["text"]) > HEADING_CHARS:
            out.append(f"[SSV-01.schema] blocks[{i}].text: a heading is at most {HEADING_CHARS} characters")
        if b["type"] == "chart_v2":
            out += [f"[SSV-01.schema] blocks[{i}].chart{e[1:]}" for e in validate(b["chart"], chart_schema, "$")]


def _datasets(doc: dict, out: list[str]) -> None:
    from .media import rights_text_ok
    ids: set = set()
    for i, d in enumerate(doc["datasets"]):
        where = f"datasets[{i}] '{d['id']}'"
        if "rights" not in d:
            out.append(f"[SSV-01.rights] {where}: every dataset needs rights (owner and licence)")
        for k in ("owner", "release_ref"):
            if k in d.get("rights", {}) and not rights_text_ok(d["rights"][k]):
                out.append(f"[SSV-01.rights] {where}.rights.{k}: needs a visible character and no control or bidi "
                           "character")
        if d["id"] in ids:
            out.append(f"[SSV-01.dataset] {where}: dataset ids are unique")
        ids.add(d["id"])
        if not _real_date(d["as_of"]):
            out.append(f"[SSV-01.dataset] {where}.as_of: a real date")
        if len(set(d["columns"])) != len(d["columns"]):
            out.append(f"[SSV-01.dataset] {where}.columns: column names are unique")
        bad = [r for r, row in enumerate(d["rows"]) if len(row) != len(d["columns"])]
        if bad:
            out.append(f"[SSV-01.dataset] {where}.rows[{bad[0]}]: one cell per column ({len(d['columns'])})")
        elif dataset_sha256(d["columns"], d["rows"]) != d["sha256"]:
            out.append(f"[SSV-01.dataset] {where}.sha256: not the sha256 of canonical {{columns, rows}}")
    for i, b in enumerate(doc["blocks"]):
        if b["type"] == "dataset_table" and b["dataset"] not in ids:
            out.append(f"[SSV-01.dataset] blocks[{i}].dataset: '{b['dataset']}' is not a dataset of this publication")


def _corrections(doc: dict, out: list[str]) -> None:
    from .proposal import real_utc
    cs = doc["corrections"]
    versions = [c["version"] for c in cs]
    if versions != list(range(2, doc["version"] + 1)):
        out.append(f"[SSV-01.correction] corrections: versions are exactly 2..{doc['version']} in order "
                   f"(one per later version), not {versions}")
    times = [real_utc(c["at"]) for c in cs]
    for i, t in enumerate(times):
        if t is None:
            out.append(f"[SSV-01.correction] corrections[{i}].at: a real UTC time")
    real = [t for t in times if t is not None]
    if len(real) == len(times) and any(a > b for a, b in zip(real, real[1:])):
        out.append("[SSV-01.correction] corrections: times are in order")


def _made_by(doc: dict, seen: list[tuple[str, str]], out: list[str]) -> None:
    from . import rules
    mb = doc["made_by"]
    if "reviewed_by" in mb and rules.trim(mb["reviewed_by"]).casefold() == rules.trim(mb["creator"]).casefold():
        out.append("[SSV-18.made_by] made_by.reviewed_by: a reviewer is someone other than the creator")
    if "reviewed_by" not in mb:
        for where, t in seen:
            if not where.startswith("made_by.") and any(REVIEWED.search(v) for v in rules.views(t)):
                out.append(f"[SSV-18.made_by] {where}: says 'reviewed by' without made_by.reviewed_by")


def problems(doc) -> list[str]:
    from . import sponsor
    from .surface import clean_text
    try:
        size = len(canonical(doc))
    except (TypeError, ValueError):
        return ["[SSV-01.schema] $: not JSON"]
    if size > MAX_BYTES:
        return [f"[SSV-01.size] $: {size} bytes of canonical JSON, at most {MAX_BYTES}"]
    errs = validate(doc, _schema(), "$")
    if errs:
        return [f"[SSV-01.schema] {e}" for e in errs]
    out: list[str] = []
    _blocks(doc, out)
    if out:
        return out
    _datasets(doc, out)
    seen = texts(doc)
    for where, t in seen:
        if not clean_text(t):
            out.append(f"[SSV-01.text] {where}: no markup, link, control or bidi character")
    _corrections(doc, out)
    _made_by(doc, seen, out)
    if "sponsor" in doc:
        out += sponsor.problems(doc["sponsor"])
    return out


def rule_ids(doc) -> list[str]:
    """The sorted, unique rule IDs of `problems(doc)` (what the vectors compare)."""
    return sorted({p[1:p.index("]")] for p in problems(doc)})


def made_by_label(doc: dict) -> str:
    mb = doc["made_by"]
    return f"Made by {mb['creator']}" + (f" \u00b7 Reviewed by {mb['reviewed_by']}" if "reviewed_by" in mb else "")
