"""Typed proposals: the runtime rule `proposal-v1` (SSV-06, lead D-69, D-78; plan 20261219-2126 phase 23).

    emit(args, package, now, n) -> item            the model's ui_show args checked and stamped, or ProposalError
    mark(item, current) -> (item, notices)         `out_of_date: true` + SSV-06.stale when the package or material moved

A proposal is a catalogue revision 6 `proposal` item (spec/components/proposal.v1.schema.json). The model writes only
`{title, items, expires_at, material?}`; code sets `id`, `based_on` (the package version, and the named material's
sha256) and `made_by` (the creator's name and the agent id) from the package, so a proposal never claims a source or a
maker the package does not have (SSV-18). Every text is trimmed (rules.trim), then must be clean surface text
(`surface.clean_text`) and pass the model output checks (`kit.model_text_ok`: pressure, PII, URL). Times: an item's
`at` is a date or a local date-time `YYYY-MM-DDTHH:MM` (the person's own time zone; the device fits it), `expires_at` a
UTC time `YYYY-MM-DDTHH:MM:SSZ` after `now` and at most 90 days after it.

Staleness is a mark, never an error: a proposal whose `based_on` no longer matches the package (another version, or a
material gone or changed) is shown "out of date" and kept (SSV-06 acceptance). Every refusal is `SSV-06.proposal`.
Twins: the Rust crate (cloud phase 34) and the app through the crate (app phase 42) replay
spec/vectors/proposal-v1.json (proposal_vectors.py).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone

SPEC_VERSION = "proposal-v1"
RULE = "SSV-06.proposal"
STALE = "SSV-06.stale"
KINDS = ("session", "task", "meal", "reminder")
ARGS = ("title", "items", "expires_at", "material")
ITEM_KEYS = ("title", "kind", "at", "duration_min")
TITLE_CHARS = 80
MAX_ITEMS = 20
MAX_DURATION = 600
MAX_DAYS = 90
AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
SHAPE = ("proposal {title, items: [{title, kind: session|task|meal|reminder, at?: YYYY-MM-DD or YYYY-MM-DDTHH:MM, "
         "duration_min?}] 1 to 20, expires_at: YYYY-MM-DDTHH:MM:SSZ within 90 days, material?: a material id}")


class ProposalError(ValueError):
    """The proposal is not drawn. Always rule SSV-06.proposal."""

    def __init__(self, message: str):
        super().__init__(f"[{RULE}] {message}")
        self.rule = RULE


def real_at(s) -> bool:
    """An item's `at`: a real date, or a real local date-time without seconds or offset."""
    if not isinstance(s, str) or not AT.fullmatch(s):
        return False
    try:
        if "T" in s:
            datetime.strptime(s, "%Y-%m-%dT%H:%M")
        else:
            date.fromisoformat(s)
    except ValueError:
        return False
    return True


def real_utc(s) -> datetime | None:
    """`expires_at` and `now`: a real UTC time with seconds and a Z; None otherwise."""
    if not isinstance(s, str) or not UTC.fullmatch(s):
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def proposal_id(title: str, items: list, expires_at: str, based_on: dict) -> str:
    body = {"title": title, "items": items, "expires_at": expires_at, "based_on": based_on}
    return "p" + hashlib.sha256(canonical(body)).hexdigest()[:12]


def package_info(manifest: dict) -> dict:
    """What a proposal is stamped from: {version, creator, agent, materials: {id: sha256}}."""
    return {"version": manifest["version"], "creator": manifest["creator"]["name"], "agent": manifest["id"],
            "materials": {m["id"]: m["sha256"] for m in manifest.get("materials", []) or []}}


def _text(v, what: str) -> str:
    from . import rules
    from .kit import model_text_ok
    from .surface import clean_text
    if not isinstance(v, str) or not rules.trim(v):
        raise ProposalError(f"{what} is a non-empty string")
    v = rules.trim(v)
    if len(v) > TITLE_CHARS:
        raise ProposalError(f"{what} is at most {TITLE_CHARS} characters")
    if not clean_text(v):
        raise ProposalError(f"{what}: no markup, link, control or bidi character")
    if not model_text_ok(v):
        raise ProposalError(f"{what} did not pass the output checks")
    return v


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def emit(args, manifest: dict, now: str, n: int) -> dict:
    """One proposal item from the model's ui_show args, or ProposalError. `now` is the UTC time of the turn."""
    from .kit import MAX_ITEM_BYTES, item_bytes, ui_item
    t0 = real_utc(now)
    if t0 is None:
        raise ValueError("now is a UTC time YYYY-MM-DDTHH:MM:SSZ")  # the caller's fault, not the model's
    pkg = package_info(manifest)
    if not isinstance(args, dict):
        raise ProposalError("args is an object")
    extra = sorted(k for k in args if k not in ARGS)
    if extra:
        raise ProposalError(f"unknown field(s) {extra}: code sets id, based_on and made_by")
    title = _text(args.get("title"), "title")
    raw = args.get("items")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ITEMS:
        raise ProposalError(f"items is a list of 1 to {MAX_ITEMS} items")
    items = []
    for i, it in enumerate(raw):
        where = f"items[{i}]"
        if not isinstance(it, dict) or any(k not in ITEM_KEYS for k in it):
            raise ProposalError(f"{where} is {{title, kind, at?, duration_min?}}")
        row = {"title": _text(it.get("title"), f"{where}.title")}
        if it.get("kind") not in KINDS:
            raise ProposalError(f"{where}.kind is one of {list(KINDS)}")
        row["kind"] = it["kind"]
        if "at" in it:
            if not real_at(it["at"]):
                raise ProposalError(f"{where}.at is a real date YYYY-MM-DD or local time YYYY-MM-DDTHH:MM")
            row["at"] = it["at"]
        if "duration_min" in it:
            if not _int(it["duration_min"]) or not 1 <= it["duration_min"] <= MAX_DURATION:
                raise ProposalError(f"{where}.duration_min is a whole number of minutes, 1 to {MAX_DURATION}")
            row["duration_min"] = it["duration_min"]
        items.append(row)
    expires_at = args.get("expires_at")
    t1 = real_utc(expires_at)
    if t1 is None:
        raise ProposalError("expires_at is a UTC time YYYY-MM-DDTHH:MM:SSZ")
    if t1 <= t0:
        raise ProposalError("expires_at is after now")
    if t1 > t0 + timedelta(days=MAX_DAYS):
        raise ProposalError(f"expires_at is at most {MAX_DAYS} days after now")
    based_on = {"package_version": pkg["version"]}
    if "material" in args:
        mat = args["material"]
        if not isinstance(mat, str) or mat not in pkg["materials"]:
            raise ProposalError("material is one of the package's materials")
        based_on.update(material=mat, material_sha256=pkg["materials"][mat])
    data = {"id": proposal_id(title, items, expires_at, based_on), "title": title, "items": items,
            "based_on": based_on, "expires_at": expires_at,
            "made_by": {"creator": pkg["creator"], "agent": pkg["agent"]}}
    fallback = f"{title}: {len(items)} item{'s' if len(items) != 1 else ''}, until {expires_at[:10]}"
    item = ui_item("proposal", f"proposal:{n}", data, fallback)
    if item_bytes(item) > MAX_ITEM_BYTES:
        raise ProposalError(f"the proposal is over {MAX_ITEM_BYTES} bytes; send fewer or shorter items")
    return item


def stale(based_on: dict, current: dict) -> bool:
    """Does `based_on` still match the package as it is now? `current` = {package_version, materials: {id: sha256}}."""
    if based_on.get("package_version") != current.get("package_version"):
        return True
    mat = based_on.get("material")
    return mat is not None and (current.get("materials") or {}).get(mat) != based_on.get("material_sha256")


def mark(item: dict, current: dict) -> tuple[dict, list[str]]:
    """The item as shown now: `out_of_date: true` and the notice SSV-06.stale when stale, else without the mark.
    Never refuses and never drops (SSV-06 acceptance)."""
    out = copy.deepcopy(item)
    out["data"].pop("out_of_date", None)
    if stale(out["data"]["based_on"], current):
        out["data"]["out_of_date"] = True
        return out, [STALE]
    return out, []
