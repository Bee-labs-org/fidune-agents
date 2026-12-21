"""Schema revision 5 vectors (W6-01, plan 20261219-2126 phase 23): spec/vectors/schema-rev5-v1.json.

    fidune.schema-rev5-vectors.v1: every case is {name, bundle, expect: {rules: [rule id, ...]}, why}, the shape of
    fidune.schema-rev4-vectors.v1: `bundle` is a `fidune.bundle.v1` document whose canonical bytes loaded with
    `load_bundle` must give exactly the sorted, unique rule IDs in `expect.rules` ([] = valid).

Revision 5 adds `sample` (SDS-15), `min_catalogue` 6 and the catalogue revision 6 component `proposal` (SSV-06;
spec/frozen-names-w6.md). It supersedes one earlier case on purpose: schema-rev3-v1.json `min-catalogue-6` (6 is
valid now; see `min-catalogue-6-valid`). schema-rev2/3/4-v1.json stay frozen byte for byte; a revision 5 reader runs
every earlier case except the superseded ones, skipped by name. Expectations are written by hand; `cases()` raises if
package.py disagrees. The Rust crate (cloud phase 34) and the app (through the crate) run the same file.
`STD-43.no_members_only` is a lint, not a rule, so it is not here (tests/test_schema_rev5.py checks it).
"""

from __future__ import annotations

from .schema_rev3_vectors import PROGRAM_FILES, bundle_doc, course, prog
from .schema_rev4_vectors import PDF, entry, pkg
from .schema_vectors import got_rules, m, ui

FORMAT = "fidune.schema-rev5-vectors.v1"
# Earlier cases this revision changes on purpose, by file (the files stay frozen; readers skip these by name).
SUPERSEDES = {"schema-rev3-v1.json": ("min-catalogue-6",)}
V1 = {"version": 1}
COURSE3 = course(modules=[{"title": "One", "lessons": ["breathing"]}, {"title": "Two", "lessons": ["posture"]},
                          {"title": "Three", "lessons": ["focus"]}],
                 lessons=[{"id": "breathing", "title": "Breathing", "body_md": "Breathe in for four."},
                          {"id": "posture", "title": "Posture", "body_md": "Sit tall."},
                          {"id": "focus", "title": "Focus", "body_md": "Look at one point."}])


def proposal(**changes) -> dict:
    return m(**{"min_catalogue": 6, "ui": ui(proposal=V1), **changes})


# (name, manifest, files, expected rule ids, why)
CASES = [
    ("rev4-package-valid", pkg(PDF, [entry(page=1)]), {}, [], "a revision 4 package is unchanged"),
    ("min-catalogue-6-valid", m(min_catalogue=6), {}, [], "SUI-06: revision 6 is the newest"),
    ("min-catalogue-7", m(min_catalogue=7), {}, ["SPK-02.schema"], "no revision 7"),
    # sample (SDS-15)
    ("sample-questions-valid", m(sample={"questions": 3}), {}, [], "SDS-15: three questions before joining"),
    ("sample-questions-1-valid", m(sample={"questions": 1}), {}, [], "the least"),
    ("sample-questions-5-valid", m(sample={"questions": 5}), {}, [], "the most"),
    ("sample-days-valid", prog(sample={"days": 7}), PROGRAM_FILES, [], "a week of the program"),
    ("sample-days-1-valid", prog(sample={"days": 1}), PROGRAM_FILES, [], "one day"),
    ("sample-levels-valid", m(content={"course": COURSE3}, sample={"levels": 3}), {}, [],
     "levels up to the module count"),
    ("sample-levels-1-valid", m(content={"course": course()}, sample={"levels": 1}), {}, [], "one module, one level"),
    ("sample-all-three-valid", prog(content={"course": COURSE3}, sample={"questions": 2, "days": 3, "levels": 2}),
     PROGRAM_FILES, [], "every key"),
    ("sample-empty", m(sample={}), {}, ["SDS-15.sample"], "at least one key"),
    ("sample-days-without-program", m(sample={"days": 2}), {}, ["SDS-15.sample"], "days of what?"),
    ("sample-levels-without-course", m(sample={"levels": 1}), {}, ["SDS-15.sample"], "levels of what?"),
    ("sample-levels-over-modules", m(content={"course": course()}, sample={"levels": 2}), {}, ["SDS-15.sample"],
     "one module, two levels"),
    ("sample-two-problems", m(sample={"days": 1, "levels": 1}), {}, ["SDS-15.sample"], "both reported, one rule"),
    ("sample-questions-0", m(sample={"questions": 0}), {}, ["SPK-02.schema"], "from 1"),
    ("sample-questions-6", m(sample={"questions": 6}), {}, ["SPK-02.schema"], "at most 5"),
    ("sample-days-8", prog(sample={"days": 8}), PROGRAM_FILES, ["SPK-02.schema"], "at most 7"),
    ("sample-levels-4", m(content={"course": COURSE3}, sample={"levels": 4}), {}, ["SPK-02.schema"], "at most 3"),
    ("sample-questions-string", m(sample={"questions": "3"}), {}, ["SPK-02.schema"], "a whole number"),
    ("sample-questions-float", m(sample={"questions": 2.5}), {}, ["SPK-02.schema"], "a whole number"),
    ("sample-questions-bool", m(sample={"questions": True}), {}, ["SPK-02.schema"], "not a boolean"),
    ("sample-unknown-key", m(sample={"questions": 2, "minutes": 10}), {}, ["SPK-02.schema"], "a closed object"),
    ("sample-not-object", m(sample=3), {}, ["SPK-02.schema"], "an object"),
    ("sample-price-key", m(sample={"questions": 2, "price": 0}), {}, ["SPK-02.schema"],
     "no money in the sample: price is Fidune's record"),
    # proposal (catalogue revision 6, SSV-06)
    ("proposal-valid", proposal(), {}, [], "SSV-06: a typed proposal, no capability needed"),
    ("proposal-with-materials-valid", proposal(materials=PDF, knowledge=[entry(page=1)]), {}, [],
     "a proposal may name a material at run time"),
    ("proposal-and-sample-valid", proposal(sample={"questions": 2}), {}, [], "both revision 5 fields"),
    ("proposal-min-catalogue-5", m(min_catalogue=5, ui=ui(proposal=V1)), {}, ["SUI-06.min"],
     "a revision 6 component needs min_catalogue 6"),
    ("proposal-no-min-catalogue", m(ui=ui(proposal=V1)), {}, ["SUI-06.min"], "min_catalogue is required for it"),
    ("proposal-version-2", proposal(ui=ui(proposal={"version": 2})), {}, ["SPK-02.schema"], "version 1 only"),
    ("proposal-settings", proposal(ui=ui(proposal={"version": 1, "max_items": 5})), {}, ["SPK-02.schema"],
     "no settings: the limits are the rule's"),
    ("proposal-without-catalog", proposal(ui={"components": {"proposal": V1}, "fallback": "cards"}), {},
     ["SNX-01.catalog"],
     "components need the native catalog"),
]


def superseded(file: str) -> tuple:
    return SUPERSEDES.get(file, ())


def cases() -> list[dict]:
    out, names = [], set()
    for name, manifest, files, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate schema rev 5 vector {name}")
        names.add(name)
        doc_ = bundle_doc(manifest, files)
        got = got_rules(doc_)
        if got != sorted(want):
            raise AssertionError(f"schema rev 5 vector {name}: package.py gives {got}, the vector says {sorted(want)}")
        out.append({"name": name, "bundle": doc_, "expect": {"rules": sorted(want)}, "why": why})
    return out
