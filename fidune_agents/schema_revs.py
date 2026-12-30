"""Frozen schema revisions of `fidune.agent.v1` (AG-2): which revision a package needs.

The `format` string of an agent package never changes while its schema grows (spec/FORMAT.md "Schema revision 2" to
"Schema revision 6"), so a reader cannot tell "needs a newer app" from "broken package" by the format alone.

    spec/schemas/rev<N>/fidune-agent-v1.schema.json, fidune-form-v1.schema.json
        byte copies of the files at the tag REVISIONS names (`schema-rev<N>`; revision 6 came with `skill-v3.8.0`),
        with their git blob ids; never edited.
    PRESENT
        the revision the live schema (fidune_agents/fidune-agent-v1.schema.json) is; a schema change needs a new
        revision folder and a new PRESENT (tests/test_schema_revs.py fails until then).
    min_schema_rev(package) -> int | None
        the lowest revision whose frozen agent schema accepts the manifest; None when none does. Schema only: the code
        rules of each revision are its own vector file (schema-rev<N>-v1.json). The plane stamps it at submit
        (cloud plan P-12) and a reader older than it answers "needs a newer app"; revision 2 is the oldest frozen one,
        so 2 means any reader. The form schema is the same in every revision, so forms never change the answer.

Vectors: spec/vectors/schema-revs-v1.json (schema_revs_vectors.py); the crate ports `min_schema_rev`.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .paths import SPEC
from .schema import validate

SCHEMAS = SPEC / "schemas"  # spec/schemas, packaged with the wheel (paths.py, review A-F3)
AGENT_FORMAT = "fidune.agent.v1"
# revision -> (tag, git blob id of fidune-agent-v1.schema.json at that tag)
REVISIONS = {
    2: ("schema-rev2", "18b69474543901bd031f3d4a2300fd1cbcc3ef0e"),
    3: ("schema-rev3", "25d25aa8ebe60a10bccbb1cb994ee2e6c6c372bb"),
    4: ("schema-rev4", "f6011ef1dd5f3d7db5c591a25304c72200c4d219"),
    5: ("schema-rev5", "d4b860580b49a7328c38ff48da9563c9eb728fe7"),
    6: ("skill-v3.8.0", "8b5a02132a8d5f6468545c2e6d2b095b1683372a"),  # `languages` (SAG-15)
}
PRESENT = 6
FILES = ("fidune-agent-v1.schema.json", "fidune-form-v1.schema.json")


def path(rev: int, name: str = FILES[0]) -> Path:
    return SCHEMAS / f"rev{rev}" / name


@lru_cache(maxsize=None)
def schema(rev: int) -> dict:
    return json.loads(path(rev).read_text(encoding="utf-8"))


def min_schema_rev(package: Any) -> int | None:
    """`package`: a loaded agent Package, or its manifest. Raises ValueError for anything but fidune.agent.v1."""
    manifest = getattr(package, "manifest", package)
    if not isinstance(manifest, dict) or manifest.get("format") != AGENT_FORMAT:
        raise ValueError(f"min_schema_rev reads {AGENT_FORMAT} manifests only")
    for rev in sorted(REVISIONS):
        if not validate(manifest, schema(rev)):
            return rev
    return None
