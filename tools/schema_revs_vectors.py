"""Schema-revision vectors (AG-2): spec/vectors/schema-revs-v1.json, written by vectors.py.

    {"format": "fidune.schema-revs-vectors.v1", "spec": "fidune_agents/schema_revs.py", "present": 6,
     "revisions": [{rev, tag, git_blob, files: {name: sha256}}],
     "cases": [{name, bundle, expect: revision | null, why}]}

`bundle` is {"file": <vector file>, "case": <name>} (that case's bundle), {"base": <repo path of a fidune.bundle.v1
file>} or {"base", "patch"} (rule_vectors.patched ops). `expect` is `min_schema_rev(bundle.manifest)`: the lowest
revision whose frozen schema (spec/schemas/rev<N>/) accepts the manifest, null when none does. Every valid agent case
of schema-rev2..6-v1.json is here. Expectations are written by hand (a default per vector file and its exceptions);
cases() raises when schema_revs.py disagrees or a valid case is missing.
"""

from __future__ import annotations

import hashlib
import json

from fidune_agents import schema_revs
from .rule_vectors import ROOT, patched

FORMAT = "fidune.schema-revs-vectors.v1"

# vector file -> (revision of its valid cases, {case: revision} for the ones that need less)
FILES = {
    "schema-rev2-v1.json": (2, {}),
    "schema-rev3-v1.json": (3, {"rev2-base-valid": 2, "challenge-v1-still-valid": 2}),
    "schema-rev4-v1.json": (4, {"rev3-knowledge-without-materials-valid": 2}),
    "schema-rev5-v1.json": (5, {"rev4-package-valid": 4}),
    "schema-rev6-v1.json": (6, {"languages-absent-valid": 2}),
}
B = "tests/parity/bundles/"
STUDY = B + "example.study-buddy.bundle.json"
# (name, bundle, expect, why)
EXTRA = [
    ("reference-companion", {"base": B + "ai.fidune.reference.companion.bundle.json"}, 6, "a reference agent: `languages`"),
    ("reference-companion-partner", {"base": B + "ai.fidune.reference.companion-partner.bundle.json"}, 6,
     "`languages`, and nothing else newer than revision 2"),
    ("reference-companion-partner-no-languages", {"base": B + "ai.fidune.reference.companion-partner.bundle.json",
                                                  "patch": [["remove", "/manifest/languages"]]}, 2,
     "nothing newer than revision 2"),
    ("reference-fitness-coach", {"base": B + "ai.fidune.reference.fitness-coach.bundle.json"}, 6, "`languages`"),
    ("reference-fitness-coach-no-languages", {"base": B + "ai.fidune.reference.fitness-coach.bundle.json",
                                              "patch": [["remove", "/manifest/languages"]]}, 5, "`sample`"),
    ("example-sourdough-answers", {"base": B + "com.example.sourdough-answers.bundle.json"}, 4, "materials"),
    ("example-study-buddy", {"base": STUDY}, 2, "a revision 1 package: any reader"),
    ("min-catalogue-4", {"base": STUDY, "patch": [["set", "/manifest/min_catalogue", 4]]}, 2,
     "revision 2 allows 1..4"),
    ("min-catalogue-5", {"base": STUDY, "patch": [["set", "/manifest/min_catalogue", 5]]}, 3,
     "revision 3 allows 1..5"),
    ("min-catalogue-6", {"base": STUDY, "patch": [["set", "/manifest/min_catalogue", 6]]}, 5,
     "revision 5 allows 1..6"),
    ("min-catalogue-7", {"base": STUDY, "patch": [["set", "/manifest/min_catalogue", 7]]}, None,
     "no revision allows 7"),
    ("unknown-field", {"base": STUDY, "patch": [["set", "/manifest/zzz", 1]]}, None,
     "a field no revision knows: none accepts it (a newer app than any frozen revision, or a broken package)"),
    ("missing-name", {"base": STUDY, "patch": [["remove", "/manifest/name"]]}, None, "broken in every revision"),
]


def _manifest(bundle: dict) -> dict:
    if "file" in bundle:
        doc = json.loads((ROOT / "spec" / "vectors" / bundle["file"]).read_text(encoding="utf-8"))
        return next(c["bundle"]["manifest"] for c in doc["cases"] if c["name"] == bundle["case"])
    return patched(bundle["base"], bundle.get("patch", []))["manifest"]


def revisions() -> list[dict]:
    out = []
    for rev, (tag, blob) in sorted(schema_revs.REVISIONS.items()):
        files = {n: hashlib.sha256(schema_revs.path(rev, n).read_bytes()).hexdigest() for n in schema_revs.FILES}
        data = schema_revs.path(rev).read_bytes()
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != blob:
            raise AssertionError(f"spec/schemas/rev{rev}: not the file at tag {tag}")
        out.append({"rev": rev, "tag": tag, "git_blob": blob, "files": files})
    return out


def cases() -> list[dict]:
    out, names = [], set()

    def add(name, bundle, want, why):
        if name in names:
            raise AssertionError(f"duplicate schema-revs vector {name}")
        names.add(name)
        got = schema_revs.min_schema_rev(_manifest(bundle))
        if got != want:
            raise AssertionError(f"schema-revs vector {name}: schema_revs.py gives {got}, the vector says {want}")
        out.append({"name": name, "bundle": bundle, "expect": want, "why": why})

    for file, (default, exceptions) in FILES.items():
        doc = json.loads((ROOT / "spec" / "vectors" / file).read_text(encoding="utf-8"))
        seen = set()
        for c in doc["cases"]:
            m = c["bundle"].get("manifest") if isinstance(c["bundle"], dict) else None
            if c["expect"]["rules"] != [] or not isinstance(m, dict) or m.get("format") != schema_revs.AGENT_FORMAT:
                continue
            seen.add(c["name"])
            want = exceptions.get(c["name"], default)
            add(f"{file.split('-v1')[0]}/{c['name']}", {"file": file, "case": c["name"]}, want,
                f"a valid case of {file}" + ("" if want == default else f": needs only revision {want}"))
        if set(exceptions) - seen:
            raise AssertionError(f"{file}: no valid case {sorted(set(exceptions) - seen)}")
    for name, bundle, want, why in EXTRA:
        add(name, bundle, want, why)
    return out
