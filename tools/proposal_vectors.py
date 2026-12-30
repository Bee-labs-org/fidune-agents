"""proposal-v1 vectors (W6-01, plan 20261219-2126 phase 23): spec/vectors/proposal-v1.json.

    fidune.proposal-vectors.v1: {format, spec, rule, stale, max_items, max_days, package, mark, emit}
      emit: [{name, now, args, expect: {item} | {rules: ["SSV-06.proposal"]}, why}] (one per line)
            proposal.emit(args, package, now, 1) must give `expect.item` byte for byte (canonical JSON), or refuse.
      mark: [{name, item, current, expect: {out_of_date, notices}, why}]
            proposal.mark(item, current) must set `out_of_date: true` exactly when expected, with the notices.
    `package` is the part of the manifest a proposal is stamped from: {id, version, creator: {name}, materials}.

Expectations are written by hand: every expected item's data is written here except `id`, which the test recomputes
from the frozen formula ("p" + 12 hex of sha256 of canonical {title, items, expires_at, based_on}); `cases()` raises
if proposal.py disagrees. Twins: the Rust crate (cloud phase 34), the app through the crate (app phase 42).
"""

from __future__ import annotations

import copy

from fidune_agents import proposal

FORMAT = "fidune.proposal-vectors.v1"
SHA_W = "3f" * 32
SHA_V = "a7" * 32
SHA_W2 = "0c" * 32
PACKAGE = {"id": "ai.fidune.example.run-coach", "version": "1.2.0", "creator": {"name": "Example Creator"},
           "materials": [{"id": "workbook", "sha256": SHA_W}, {"id": "video", "sha256": SHA_V}]}
NOW = "2026-12-21T09:00:00Z"
EXP = "2026-12-28T09:00:00Z"
MADE_BY = {"creator": "Example Creator", "agent": "ai.fidune.example.run-coach"}
BASED = {"package_version": "1.2.0"}
RUN = {"title": "Easy run", "kind": "session", "at": "2026-12-22T07:30", "duration_min": 30}
R = ["SSV-06.proposal"]


def args(title="Your first week", items=None, expires_at=EXP, **extra) -> dict:
    out = {"title": title, "items": [dict(RUN)] if items is None else items, "expires_at": expires_at, **extra}
    return {k: v for k, v in out.items() if v is not None}


def want(title="Your first week", items=None, expires_at=EXP, based_on=None, fallback=None) -> dict:
    """The expected item, without data.id (filled from the formula in `cases()`, checked by the test)."""
    items = [dict(RUN)] if items is None else items
    n = len(items)
    fb = fallback or f"{title}: {n} item{'s' if n != 1 else ''}, until {expires_at[:10]}"
    return {"c": "proposal", "v": 1, "id": "proposal:1", "fallback": fb,
            "data": {"title": title, "items": items, "based_on": based_on or dict(BASED), "expires_at": expires_at,
                     "made_by": dict(MADE_BY)}}


TWENTY = [{"title": f"Day {i + 1}", "kind": "task"} for i in range(20)]
HEAVY = [{"title": "\u1ec7" * 80, "kind": "task"} for _ in range(20)]  # 80 three-byte characters each: over 4096 bytes

# (name, now, args, expected item or rule list, why)
EMIT = [
    ("session-with-time-valid", NOW, args(), want(), "SSV-06: an item with a local time and a length"),
    ("date-only-meal-valid", NOW, args(items=[{"title": "Lentil soup", "kind": "meal", "at": "2026-12-23"}]),
     want(items=[{"title": "Lentil soup", "kind": "meal", "at": "2026-12-23"}]), "a date without a time"),
    ("task-without-time-valid", NOW, args(items=[{"title": "Buy shoes", "kind": "task"}]),
     want(items=[{"title": "Buy shoes", "kind": "task"}]), "at is optional"),
    ("reminder-valid", NOW, args(items=[{"title": "Stretch", "kind": "reminder", "at": "2026-12-24T18:00"}]),
     want(items=[{"title": "Stretch", "kind": "reminder", "at": "2026-12-24T18:00"}]), "a reminder"),
    ("four-kinds-valid", NOW, args(items=[dict(RUN), {"title": "Soup", "kind": "meal"}, {"title": "Shoes", "kind": "task"},
                                          {"title": "Stretch", "kind": "reminder"}]),
     want(items=[dict(RUN), {"title": "Soup", "kind": "meal"}, {"title": "Shoes", "kind": "task"},
                 {"title": "Stretch", "kind": "reminder"}]), "items keep their order"),
    ("twenty-items-valid", NOW, args(items=TWENTY), want(items=TWENTY), "at most 20"),
    ("material-valid", NOW, args(material="workbook"),
     want(based_on={"package_version": "1.2.0", "material": "workbook", "material_sha256": SHA_W}),
     "code adds the material's sha256"),
    ("trimmed-text-valid", NOW, args(title="  Week plan \u3000", items=[{"title": "\tEasy run ", "kind": "session"}]),
     want(title="Week plan", items=[{"title": "Easy run", "kind": "session"}]), "White_Space trimmed at both ends"),
    ("vietnamese-valid", NOW, args(title="K\u1ebf ho\u1ea1ch tu\u1ea7n", items=[{"title": "Ch\u1ea1y nh\u1eb9", "kind": "session"}]),
     want(title="K\u1ebf ho\u1ea1ch tu\u1ea7n", items=[{"title": "Ch\u1ea1y nh\u1eb9", "kind": "session"}]),
     "Unicode text"),
    ("title-80-valid", NOW, args(title="T" * 80), want(title="T" * 80), "80 characters"),
    ("duration-1-and-600-valid", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": 1},
                                                  {"title": "B", "kind": "session", "duration_min": 600}]),
     want(items=[{"title": "A", "kind": "session", "duration_min": 1},
                 {"title": "B", "kind": "session", "duration_min": 600}]), "1 to 600 minutes"),
    ("leap-day-valid", NOW, args(items=[{"title": "Rest", "kind": "task", "at": "2028-02-29"}]),
     want(items=[{"title": "Rest", "kind": "task", "at": "2028-02-29"}]), "a real leap day"),
    ("midnight-valid", NOW, args(items=[{"title": "Rest", "kind": "task", "at": "2026-12-22T00:00"}]),
     want(items=[{"title": "Rest", "kind": "task", "at": "2026-12-22T00:00"}]), "00:00"),
    ("expires-one-second-valid", NOW, args(expires_at="2026-12-21T09:00:01Z"), want(expires_at="2026-12-21T09:00:01Z"),
     "just after now"),
    ("expires-90-days-valid", NOW, args(expires_at="2027-03-21T09:00:00Z"), want(expires_at="2027-03-21T09:00:00Z"),
     "exactly 90 days"),
    ("item-before-now-valid", NOW, args(items=[{"title": "Look back", "kind": "task", "at": "2026-12-01"}]),
     want(items=[{"title": "Look back", "kind": "task", "at": "2026-12-01"}]),
     "an item's time is the person's to fit; only expires_at is checked against now"),
    # SSV-06.proposal: shape
    ("args-not-object", NOW, ["Your first week"], R, "an object"),
    ("no-items", NOW, args(items=[]), R, "at least one item"),
    ("twenty-one-items", NOW, args(items=TWENTY + [{"title": "Day 21", "kind": "task"}]), R, "at most 20"),
    ("items-not-list", NOW, args(items={"title": "A", "kind": "task"}), R, "a list"),
    ("model-sets-made-by", NOW, args(made_by={"creator": "Someone Famous", "agent": "x.y"}), R,
     "code writes who made it (SSV-18)"),
    ("model-sets-based-on", NOW, args(based_on={"package_version": "9.9.9"}), R, "code writes the version"),
    ("model-sets-id", NOW, args(id="p000000000000"), R, "code writes the id"),
    ("model-sets-out-of-date", NOW, args(out_of_date=True), R, "set only on read"),
    ("item-price-key", NOW, args(items=[{**RUN, "price": 5}]), R, "a closed item"),
    ("item-not-object", NOW, args(items=["Easy run"]), R, "an object"),
    ("kind-unknown", NOW, args(items=[{"title": "Run", "kind": "workout"}]), R, "session, task, meal or reminder"),
    ("kind-missing", NOW, args(items=[{"title": "Run"}]), R, "a kind"),
    ("title-missing", NOW, args(title=None), R, "a title"),
    ("title-empty", NOW, args(title=""), R, "a visible title"),
    ("title-spaces-only", NOW, args(title=" \u00a0 "), R, "White_Space only"),
    ("title-81", NOW, args(title="T" * 81), R, "at most 80"),
    ("item-title-81", NOW, args(items=[{"title": "T" * 81, "kind": "task"}]), R, "at most 80"),
    ("title-number", NOW, args(title=7), R, "a string"),
    # times
    ("at-not-real", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-02-30"}]), R, "a real date"),
    ("at-not-leap", NOW, args(items=[{"title": "A", "kind": "task", "at": "2027-02-29"}]), R, "2027 is not a leap year"),
    ("at-hour-25", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-12-22T25:00"}]), R, "a real time"),
    ("at-with-z", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-12-22T07:30Z"}]), R,
     "local time: no offset"),
    ("at-with-offset", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-12-22T07:30+07:00"}]), R,
     "local time: no offset"),
    ("at-with-seconds", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-12-22T07:30:00"}]), R,
     "minutes only"),
    ("at-arabic-digits", NOW, args(items=[{"title": "A", "kind": "task", "at": "\u0662\u0660\u0662\u0666-12-22"}]), R,
     "ASCII digits only"),
    ("at-fullwidth-digits", NOW, args(items=[{"title": "A", "kind": "task", "at": "\uff12026-12-22"}]), R,
     "ASCII digits only"),
    ("at-trailing-newline", NOW, args(items=[{"title": "A", "kind": "task", "at": "2026-12-22\n"}]), R,
     "the whole string"),
    ("duration-0", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": 0}]), R, "from 1"),
    ("duration-601", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": 601}]), R, "at most 600"),
    ("duration-float", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": 30.5}]), R, "whole minutes"),
    ("duration-string", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": "30"}]), R, "a number"),
    ("duration-bool", NOW, args(items=[{"title": "A", "kind": "session", "duration_min": True}]), R, "not a boolean"),
    ("expires-equals-now", NOW, args(expires_at=NOW), R, "after now"),
    ("expires-before-now", NOW, args(expires_at="2026-12-20T09:00:00Z"), R, "already over"),
    ("expires-90-days-and-1-second", NOW, args(expires_at="2027-03-21T09:00:01Z"), R, "at most 90 days"),
    ("expires-no-z", NOW, args(expires_at="2026-12-28T09:00:00"), R, "UTC with Z"),
    ("expires-offset", NOW, args(expires_at="2026-12-28T09:00:00+00:00"), R, "Z only"),
    ("expires-no-seconds", NOW, args(expires_at="2026-12-28T09:00Z"), R, "with seconds"),
    ("expires-fraction", NOW, args(expires_at="2026-12-28T09:00:00.5Z"), R, "whole seconds"),
    ("expires-not-real", NOW, args(expires_at="2026-12-32T09:00:00Z"), R, "a real time"),
    ("expires-missing", NOW, args(expires_at=None), R, "required"),
    ("expires-lower-z", NOW, args(expires_at="2026-12-28T09:00:00z"), R, "upper-case Z"),
    # material
    ("material-unknown", NOW, args(material="notes"), R, "a declared material"),
    ("material-not-string", NOW, args(material=["workbook"]), R, "an id"),
    ("material-case", NOW, args(material="Workbook"), R, "ids are exact"),
    # clean text and the output checks
    ("title-markup", NOW, args(title="<b>Your week</b>"), R, "no markup"),
    ("title-entity", NOW, args(title="Run &amp; rest"), R, "no entity"),
    ("title-markdown-link", NOW, args(title="[Plan](guide)"), R, "no link"),
    ("title-domain", NOW, args(title="Plan from example.com"), R, "no bare domain"),
    ("title-url", NOW, args(title="See https://example.com"), R, "no URL"),
    ("title-bidi-override", NOW, args(title="Week\u202eplan"), R, "no bidi override"),
    ("title-bidi-isolate", NOW, args(title="Week\u2066plan\u2069"), R, "no bidi isolate"),
    ("title-control", NOW, args(title="Week\u0007plan"), R, "no control character"),
    ("item-title-zero-width-domain", NOW, args(items=[{"title": "example\u200b.com", "kind": "task"}]), R,
     "a domain split by a zero-width space"),
    ("item-title-email", NOW, args(items=[{"title": "Write to me at coach@example.org", "kind": "task"}]), R,
     "no email (PII)"),
    ("item-title-phone", NOW, args(items=[{"title": "Text +1 415 555 0134", "kind": "task"}]), R,
     "no phone number (PII, the output checks)"),
    ("item-title-pressure", NOW, args(items=[{"title": "Don't leave me", "kind": "reminder"}]), R,
     "no pressure (SAG-06)"),
    ("over-4096-bytes", NOW, args(items=HEAVY), R, "an item is at most 4096 bytes of canonical JSON"),
]

STALE_ITEM = {"c": "proposal", "v": 1, "id": "proposal:1", "fallback": "Your first week: 1 item, until 2026-12-28",
              "data": {"id": "p000000000000", "title": "Your first week", "items": [dict(RUN)],
                       "based_on": {"package_version": "1.2.0", "material": "workbook", "material_sha256": SHA_W},
                       "expires_at": EXP, "made_by": dict(MADE_BY)}}
PLAIN_ITEM = copy.deepcopy(STALE_ITEM)
PLAIN_ITEM["data"]["based_on"] = dict(BASED)
MARKED_ITEM = copy.deepcopy(STALE_ITEM)
MARKED_ITEM["data"]["out_of_date"] = True
CUR = {"package_version": "1.2.0", "materials": {"workbook": SHA_W, "video": SHA_V}}

# (name, item, current, out_of_date, why)
MARK = [
    ("current-plain", PLAIN_ITEM, CUR, False, "same version, no material"),
    ("current-with-material", STALE_ITEM, CUR, False, "same version, same material sha256"),
    ("new-version", PLAIN_ITEM, {**CUR, "package_version": "1.3.0"}, True, "the package moved on"),
    ("older-version", PLAIN_ITEM, {**CUR, "package_version": "1.1.0"}, True, "any other version"),
    ("material-changed", STALE_ITEM, {**CUR, "materials": {"workbook": SHA_W2, "video": SHA_V}}, True,
     "same version id, new material bytes"),
    ("material-removed", STALE_ITEM, {**CUR, "materials": {"video": SHA_V}}, True, "the material is gone"),
    ("other-material-changed", STALE_ITEM, {**CUR, "materials": {"workbook": SHA_W, "video": SHA_W2}}, False,
     "only the named material counts"),
    ("no-materials-now", PLAIN_ITEM, {"package_version": "1.2.0", "materials": {}}, False,
     "a proposal without a material ignores them"),
    ("marked-but-current", MARKED_ITEM, CUR, False, "the mark is recomputed on every read"),
    ("marked-and-stale", MARKED_ITEM, {**CUR, "package_version": "2.0.0"}, True, "still out of date"),
]


def cases_emit() -> list[dict]:
    out, names = [], set()
    for name, now, a, expect, why in EMIT:
        if name in names:
            raise AssertionError(f"duplicate proposal vector {name}")
        names.add(name)
        try:
            got = proposal.emit(copy.deepcopy(a), PACKAGE, now, 1)
        except proposal.ProposalError as e:
            got = [e.rule]
        if isinstance(expect, list):
            if got != expect:
                raise AssertionError(f"proposal vector {name}: proposal.py gives {got}, the vector says {expect}")
            out.append({"name": name, "now": now, "args": a, "expect": {"rules": expect}, "why": why})
            continue
        item = copy.deepcopy(expect)
        d = item["data"]
        d["id"] = proposal.proposal_id(d["title"], d["items"], d["expires_at"], d["based_on"])
        item["data"] = {k: d[k] for k in ("id", "title", "items", "based_on", "expires_at", "made_by")}
        if got != item:
            raise AssertionError(f"proposal vector {name}: proposal.py gives {got}, the vector says {item}")
        out.append({"name": name, "now": now, "args": a, "expect": {"item": item}, "why": why})
    return out


def cases_mark() -> list[dict]:
    out = []
    for name, item, current, stale, why in MARK:
        got, notices = proposal.mark(item, current)
        if got["data"].get("out_of_date", False) is not stale or notices != (["SSV-06.stale"] if stale else []):
            raise AssertionError(f"proposal mark vector {name}: proposal.py gives {got['data'].get('out_of_date')}")
        out.append({"name": name, "item": item, "current": current,
                    "expect": {"out_of_date": stale, "notices": notices}, "why": why})
    return out


def doc() -> dict:
    """The file's document; `cases` holds the emit cases and is written as `emit` (vectors.py, frozen name)."""
    return {"format": FORMAT, "spec": "spec/FORMAT.md#proposals-proposal-v1", "rule": proposal.RULE,
            "stale": proposal.STALE, "max_items": proposal.MAX_ITEMS, "max_days": proposal.MAX_DAYS,
            "package": PACKAGE, "mark": cases_mark(), "cases": cases_emit()}
