"""Schema revision 4 vectors (W5-01a, plan 20261219-2126 phase 19): spec/vectors/schema-rev4-v1.json.

    fidune.schema-rev4-vectors.v1: every case is {name, bundle, expect: {rules: [rule id, ...]}, why}, the shape of
    fidune.schema-rev3-vectors.v1: `bundle` is a `fidune.bundle.v1` document whose canonical bytes loaded with
    `load_bundle` must give exactly the sorted, unique rule IDs in `expect.rules` ([] = valid).

Revision 4 adds `materials[]` and `knowledge[].source` (SPK-12, SCR-15, SPK-05) and supersedes no earlier case:
schema-rev2-v1.json and schema-rev3-v1.json keep every expectation. One valid case per new field and at least one
invalid case per new rule. Expectations are written by hand; `cases()` raises if package.py disagrees. The Rust crate
(cloud phase 27) and the app (through the crate) run the same file. `SPK-12.unused` is a lint notice, not a rule, so
it is not in this file (tests/test_schema_rev4.py checks it).
"""

from __future__ import annotations

from .schema_rev3_vectors import bundle_doc
from .schema_vectors import RIGHTS, got_rules, m

FORMAT = "fidune.schema-rev4-vectors.v1"
SUPERSEDES: tuple = ()
SHA_A = "3f" * 32
SHA_B = "a7" * 32
SHA_C = "0c" * 32
SHA_D = "d4" * 32


def mat(id_: str = "workbook", kind: str = "pdf", sha: str = SHA_A, title: str = "Sourdough Workbook", **extra) -> dict:
    out = {"id": id_, "title": title, "kind": kind, "sha256": sha, "rights": RIGHTS, **extra}
    return {k: v for k, v in out.items() if v is not None}


def entry(id_: str = "workbook-001", material: str | None = "workbook", text: str = "Feed the starter once a day.",
          **loc) -> dict:
    out = {"id": id_, "title": id_.replace("-", " ").capitalize(), "text": text}
    if material is not None:
        out["source"] = {"material": material, **loc}
    elif loc:
        out["source"] = dict(loc)
    return out


def pkg(materials, knowledge, **changes) -> dict:
    return m(materials=materials, knowledge=knowledge, **changes)


PDF = [mat()]
FOUR = [mat(), mat("video", "captions", SHA_B, "Shaping video"), mat("prices", "sheet", SHA_C, "Flour sheet"),
        mat("notes", "text", SHA_D, "Baker's notes")]
FOUR_ENTRIES = [entry(page=3), entry("video-001", "video", at=95), entry("prices-001", "prices", row=2),
                entry("notes-001", "notes", section="Starter care")]

# (name, manifest, files, expected rule ids, why)
CASES = [
    ("rev3-knowledge-without-materials-valid", m(knowledge=[entry(material=None)]), {}, [],
     "a revision 3 package: knowledge without source and no materials"),
    ("pdf-page-valid", pkg(PDF, [entry(page=1)]), {}, [], "SPK-12: a PDF page"),
    ("pdf-page-range-valid", pkg(PDF, [entry(page=4, to=5)]), {}, [], "a page range"),
    ("pdf-page-range-same-page-valid", pkg(PDF, [entry(page=4, to=4)]), {}, [], "to may equal page"),
    ("four-kinds-valid", pkg(FOUR, FOUR_ENTRIES), {}, [], "each kind with its locator"),
    ("captions-at-zero-valid", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", at=0)]), {}, [],
     "the first second"),
    ("captions-at-86400-valid", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", at=86400)]), {}, [],
     "at most a day"),
    ("page-10000-valid", pkg(PDF, [entry(page=10000)]), {}, [], "the last page"),
    ("row-100000-valid", pkg([mat("sheet", "sheet", SHA_C)], [entry("s-1", "sheet", row=100000)]), {}, [],
     "the last row"),
    ("section-80-valid", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", section="S" * 80)]), {}, [],
     "an 80-character section"),
    ("section-vietnamese-valid", pkg([mat("notes", "text", SHA_D)],
                                     [entry("n-1", "notes", section="Nu\u00f4i men c\u00e1i")]), {}, [],
     "a Unicode heading"),
    ("material-title-120-valid", pkg([mat(title="T" * 120)], [entry(page=1)]), {}, [], "a 120-character title"),
    ("material-rights-cc-by-valid", pkg([mat(rights={"owner": "A Baker", "licence": "cc-by"})], [entry(page=1)]), {},
     [], "any declared licence"),
    ("material-release-ref-valid", pkg([mat(rights={**RIGHTS, "release_ref": "release-2026-01"})], [entry(page=1)]),
     {}, [], "a release reference"),
    ("two-entries-one-material-valid", pkg(PDF, [entry(page=1), entry("workbook-002", page=2)]), {}, [],
     "a material backs many entries"),
    ("unused-material-valid", pkg([mat(), mat("video", "captions", SHA_B)], [entry(page=1)]), {}, [],
     "an uncited material is a lint notice (SPK-12.unused), not a rule"),
    ("materials-without-knowledge-valid", pkg(PDF, []), {}, [], "a notice only"),
    ("entry-from-file-valid", pkg(PDF, [{"id": "workbook-001", "title": "Workbook p. 1", "file": "knowledge/w1.md",
                                         "source": {"material": "workbook", "page": 1}}]),
     {"knowledge/w1.md": "Feed the starter once a day."}, [], "a file-backed entry with a source"),
    ("fifty-materials-valid", pkg([mat(f"m{i}", sha=f"{i:064x}") for i in range(50)],
                                  [entry(f"m{i}-1", f"m{i}", page=1) for i in range(50)]), {}, [], "at most 50"),
    # SPK-12.material
    ("source-undeclared-material", pkg(PDF, [entry(material="video", at=3)]), {}, ["SPK-12.material"],
     "a source names a declared material"),
    ("source-without-materials", m(knowledge=[entry(page=1)]), {}, ["SPK-12.material"],
     "a source needs a declared material"),
    ("pdf-cited-by-at", pkg(PDF, [entry(at=30)]), {}, ["SPK-12.material"], "a PDF is cited by page"),
    ("captions-cited-by-page", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", page=2)]), {},
     ["SPK-12.material"], "captions are cited by at"),
    ("sheet-cited-by-section", pkg([mat("sheet", "sheet", SHA_C)], [entry("s-1", "sheet", section="Rows")]), {},
     ["SPK-12.material"], "a sheet is cited by row"),
    ("text-cited-by-row", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", row=4)]), {},
     ["SPK-12.material"], "text is cited by section"),
    ("source-no-locator", pkg(PDF, [entry()]), {}, ["SPK-12.material"], "exactly one locator"),
    ("source-two-locators", pkg(PDF, [entry(page=1, at=3)]), {}, ["SPK-12.material"], "exactly one locator"),
    ("source-to-without-page", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", at=3, to=5)]), {},
     ["SPK-12.material"], "to only with page"),
    ("source-to-before-page", pkg(PDF, [entry(page=5, to=4)]), {}, ["SPK-12.material"], "to is not before page"),
    ("material-duplicate-id", pkg([mat(), mat(sha=SHA_B)], [entry(page=1)]), {}, ["SPK-12.material"],
     "material ids are unique"),
    ("material-title-markup", pkg([mat(title="The <b>workbook</b>")], [entry(page=1)]), {}, ["SPK-12.material"],
     "a material title is shown in a citation: no markup"),
    ("material-title-domain", pkg([mat(title="Notes from example.com")], [entry(page=1)]), {},
     ["SPK-12.material"], "no domain in a material title (the surface text rules)"),
    ("material-title-bidi", pkg([mat(title="Work\u202ebook")], [entry(page=1)]), {}, ["SPK-12.material"],
     "no bidi override"),
    ("section-markdown-link", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", section="[Read](guide)")]),
     {}, ["SPK-12.material"], "a section is shown in a citation: no link"),
    ("section-control", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", section="Start\u0007")]), {},
     ["SPK-03.control", "SPK-12.material"], "no control character"),
    # SCR-15.source
    ("entry-without-source", pkg(PDF, [entry(page=1), entry("extra", material=None)]), {}, ["SCR-15.source"],
     "with materials, every entry names its source"),
    ("all-entries-without-source", pkg(PDF, [entry(material=None)]), {}, ["SCR-15.source"],
     "materials declared, no entry cites"),
    # SPK-05.material_rights
    ("material-no-rights", pkg([mat(rights=None)], [entry(page=1)]), {}, ["SPK-05.material_rights"],
     "rights are declared for every material"),
    ("material-rights-owner-zero-width", pkg([mat(rights={"owner": "\u200b", "licence": "own"})], [entry(page=1)]), {},
     ["SPK-05.material_rights"], "an owner needs a visible character"),
    ("material-rights-release-bidi", pkg([mat(rights={**RIGHTS, "release_ref": "ref\u202e1"})], [entry(page=1)]), {},
     ["SPK-05.material_rights"], "no bidi character"),
    # SPK-02.schema
    ("material-kind-video", pkg([mat(kind="video")], [entry(page=1)]), {}, ["SPK-02.schema"],
     "pdf, captions, sheet or text"),
    ("material-sha-upper", pkg([mat(sha="3F" * 32)], [entry(page=1)]), {}, ["SPK-02.schema"], "lowercase hex"),
    ("material-sha-short", pkg([mat(sha="3f" * 31)], [entry(page=1)]), {}, ["SPK-02.schema"], "64 hex characters"),
    ("material-url-field", pkg([mat(url="https://example.com/w.pdf")], [entry(page=1)]), {}, ["SPK-02.schema"],
     "never a URL: the material is named by its sha256"),
    ("material-bad-id", pkg([mat("Work Book")], [entry(material="workbook", page=1)]), {}, ["SPK-02.schema"],
     "a material id"),
    ("material-id-41", pkg([mat("w" * 41)], [entry(material="w" * 41, page=1)]), {}, ["SPK-02.schema"],
     "at most 40 characters"),
    ("material-title-empty", pkg([mat(title="")], [entry(page=1)]), {}, ["SPK-02.schema"], "a title"),
    ("material-title-121", pkg([mat(title="T" * 121)], [entry(page=1)]), {}, ["SPK-02.schema"],
     "at most 120 characters"),
    ("material-no-sha", pkg([{"id": "workbook", "title": "W", "kind": "pdf", "rights": RIGHTS}], [entry(page=1)]), {},
     ["SPK-02.schema"], "the original's sha256 is required"),
    ("material-rights-licence-unknown", pkg([mat(rights={"owner": "A", "licence": "fair-use"})], [entry(page=1)]), {},
     ["SPK-02.schema"], "a declared licence"),
    ("fifty-one-materials", pkg([mat(f"m{i}", sha=f"{i:064x}") for i in range(51)],
                                [entry(f"m{i}-1", f"m{i}", page=1) for i in range(51)]), {}, ["SPK-02.schema"],
     "at most 50"),
    ("page-zero", pkg(PDF, [entry(page=0)]), {}, ["SPK-02.schema"], "pages from 1"),
    ("page-10001", pkg(PDF, [entry(page=10001)]), {}, ["SPK-02.schema"], "at most 10000"),
    ("to-10001", pkg(PDF, [entry(page=1, to=10001)]), {}, ["SPK-02.schema"], "at most 10000"),
    ("at-negative", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", at=-1)]), {}, ["SPK-02.schema"],
     "seconds from 0"),
    ("at-86401", pkg([mat("video", "captions", SHA_B)], [entry("v-1", "video", at=86401)]), {}, ["SPK-02.schema"],
     "at most a day"),
    ("row-zero", pkg([mat("sheet", "sheet", SHA_C)], [entry("s-1", "sheet", row=0)]), {}, ["SPK-02.schema"],
     "rows from 1"),
    ("row-100001", pkg([mat("sheet", "sheet", SHA_C)], [entry("s-1", "sheet", row=100001)]), {}, ["SPK-02.schema"],
     "at most 100000"),
    ("section-81", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", section="S" * 81)]), {},
     ["SPK-02.schema"], "at most 80 characters"),
    ("section-empty", pkg([mat("notes", "text", SHA_D)], [entry("n-1", "notes", section="")]), {}, ["SPK-02.schema"],
     "a heading"),
    ("page-string", pkg(PDF, [entry(page="3")]), {}, ["SPK-02.schema"], "a whole number"),
    ("source-unknown-field", pkg(PDF, [entry(page=1, line=4)]), {}, ["SPK-02.schema"], "a closed locator set"),
    ("source-no-material", pkg(PDF, [entry(material=None, page=1)]), {}, ["SPK-02.schema"], "a source names a material"),
    ("source-material-bad-id", pkg(PDF, [entry(material="Work Book", page=1)]), {}, ["SPK-02.schema"], "an id"),
]


def cases() -> list[dict]:
    out, names = [], set()
    for name, manifest, files, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate schema rev 4 vector {name}")
        names.add(name)
        doc_ = bundle_doc(manifest, files)
        got = got_rules(doc_)
        if got != sorted(want):
            raise AssertionError(f"schema rev 4 vector {name}: package.py gives {got}, the vector says {sorted(want)}")
        out.append({"name": name, "bundle": doc_, "expect": {"rules": sorted(want)}, "why": why})
    return out
