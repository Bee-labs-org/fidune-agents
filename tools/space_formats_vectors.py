"""W6 Space-format vectors (plan 20261219-2126 phase 23; spec/frozen-names-w6.md):

    spec/vectors/publication-v1.json  fidune.publication-vectors.v1: {format, spec, max_bytes, surfaces, cases}
        cases: [{name, doc, expect: {rules}, why}]  publication.rule_ids(doc) == expect.rules ([] = accepted);
               an accepted case also gives expect.label (publication.made_by_label)
        surfaces: [{name, surfaces_tested, expect: {rules, works_in_fidune}, why}]  hosted.surfaces_problems (SSV-05)
    spec/vectors/offer-v1.json        fidune.offer-vectors.v1: cases [{name, doc, expect: {rules, line?, promises?},
                                      why}] offer.rule_ids(doc); `line` = offer.delivery_line for an accepted offer;
                                      `promises` (SSV-45, 2026-12-24; on the cases of OFFER_PROMISES) =
                                      offer.promise_lines; top-level `complaint_floor` and `refund_by` (the table)
    spec/vectors/sponsor-v1.json      fidune.sponsor-vectors.v1: cases [{name, sponsor, owner, expect: {rules,
                                      label?}, why}]  sponsor.where_problems(owner) + sponsor.problems(sponsor)

Expectations are written by hand; each builder raises if the code disagrees. Datasets' `sha256` is the frozen formula
(sha256 of canonical {columns, rows}), computed here with hashlib, not by publication.py. The 1 MiB size rule
(SSV-01.size) has no vector (a case would be over 1 MiB); tests/test_space_formats_w6.py checks it. Twins: the cloud
(ph33 publications, ph37 offers, ph40 sponsor) and the app (ph37, ph43, ph45) replay these files.
"""

from __future__ import annotations

import copy
import hashlib
import json

from fidune_agents import hosted, offer, publication, sponsor

PUB_FORMAT = "fidune.publication-vectors.v1"
OFFER_FORMAT = "fidune.offer-vectors.v1"
SPONSOR_FORMAT = "fidune.sponsor-vectors.v1"


def _sha(columns, rows) -> str:
    body = json.dumps({"columns": columns, "rows": rows}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def ds(id_="km-per-week", columns=None, rows=None, sha=None, **changes) -> dict:
    columns = ["week", "km"] if columns is None else columns
    rows = [["2026-11-30", 12], ["2026-12-07", 14.5], ["2026-12-14", None]] if rows is None else rows
    out = {"id": id_, "title": "Kilometres per week", "source": "BeeLabs pilot logs (synthetic people)",
           "rights": {"owner": "BeeLabs", "licence": "own"}, "as_of": "2026-12-20",
           "sha256": sha or _sha(columns, rows), "columns": columns, "rows": rows}
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


CHART = {"title": "Kilometres per week", "style": "bar",
         "points": [{"x": "2026-11-30", "value": 12}, {"x": "2026-12-07", "value": 14.5}], "as_of": "2026-12-20"}
BLOCKS = [{"type": "heading", "text": "What the winter did to our runs"},
          {"type": "text", "text": "Runs got shorter in December.\nMost people kept two runs a week."},
          {"type": "chart_v2", "chart": CHART},
          {"type": "dataset_table", "dataset": "km-per-week"},
          {"type": "open_experience", "experience": "beelabs.pace-calculator", "label": "Try the pace calculator"}]
PUB = {"format": "fidune.publication.v1", "id": "winter-running-report", "space": "beelabs.space",
       "title": "Winter running report", "kind": "analysis", "issue": False, "version": 1, "blocks": BLOCKS,
       "datasets": [ds()], "corrections": [],
       "made_by": {"creator": "BeeLabs", "agent": "ai.fidune.reference.running-coach"}}
FIX1 = {"version": 2, "at": "2026-12-21T10:00:00Z", "nature": "Fixed the December total"}
FIX2 = {"version": 3, "at": "2026-12-22T08:30:00Z", "nature": "Added the third week"}


def pub(**changes) -> dict:
    out = copy.deepcopy(PUB)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def blocks(*extra, base=True) -> list:
    return (copy.deepcopy(BLOCKS) if base else []) + list(extra)


ROWS_5000 = [[i] for i in range(5000)]
MADE = "Made by BeeLabs"

# (name, doc, rules, why); an accepted case's label is MADE unless the case says otherwise in LABELS
PUB_CASES = [
    ("analysis-valid", pub(), [], "SSV-01: text, a heading, a chart, a dataset table and an experience link"),
    ("article-valid", pub(kind="article", blocks=[{"type": "text", "text": "One paragraph."}], datasets=[]), [],
     "the least: one text block, no dataset"),
    ("issue-valid", pub(issue=True), [], "SSV-25: an issue is a flag"),
    # members_only (added 2026-12-22, W7; optional, default false; STQ-73, SPY-14, D-84, D-91)
    ("members-only-true-valid", pub(members_only=True), [], "members only, behind the membership entitlement"),
    ("members-only-false-valid", pub(members_only=False), [], "false is the default, stated"),
    ("members-only-absent-valid", pub(), [], "absent reads as false: a W6 record stays valid"),
    ("reviewed-valid", pub(made_by={"creator": "BeeLabs", "reviewed_by": "Dr. Lan Pham"}), [],
     "SSV-18: Reviewed by, with a reviewer"),
    ("reviewed-text-with-reviewer-valid", pub(made_by={"creator": "BeeLabs", "reviewed_by": "Dr. Lan Pham"},
                                              blocks=blocks({"type": "text", "text": "Reviewed by our coach."})), [],
     "the text may say so when made_by says so"),
    ("corrected-twice-valid", pub(version=3, corrections=[FIX1, FIX2]), [], "SSV-01: versions 2 and 3, dated"),
    ("dataset-unused-valid", pub(datasets=[ds(), ds("spare")]), [], "a dataset no block shows is allowed"),
    ("dataset-5000-rows-valid", pub(datasets=[ds(columns=["n"], rows=ROWS_5000)]), [], "at most 5000 rows"),
    ("dataset-no-rows-valid", pub(datasets=[ds(rows=[])]), [], "an empty snapshot"),
    ("dataset-release-ref-valid", pub(datasets=[ds(rights={"owner": "Open Data Office", "licence": "cc-by",
                                                           "release_ref": "odo-2026-12"})]), [], "a licensed dataset"),
    ("vietnamese-valid", pub(title="B\u00e1o c\u00e1o ch\u1ea1y b\u1ed9 m\u00f9a \u0111\u00f4ng"), [], "Unicode text"),
    ("sponsor-valid", pub(sponsor={"brand": "Trail Socks Co", "category": "apparel"}), [], "SSV-30 on a publication"),
    ("two-hundred-blocks-valid", pub(blocks=[{"type": "text", "text": f"Line {i}."} for i in range(200)],
                                     datasets=[]), [], "at most 200 blocks"),
    ("ten-datasets-valid", pub(datasets=[ds()] + [ds(f"d{i}") for i in range(9)]), [], "at most 10 datasets"),
    # SSV-01.rights
    ("dataset-no-rights", pub(datasets=[ds(rights=None)]), ["SSV-01.rights"], "SSV-01: a dataset without rights"),
    ("dataset-rights-owner-zero-width", pub(datasets=[ds(rights={"owner": "\u200b", "licence": "own"})]),
     ["SSV-01.rights"], "a visible owner"),
    ("dataset-rights-bidi", pub(datasets=[ds(rights={"owner": "Bee\u202eLabs", "licence": "own"})]),
     ["SSV-01.rights"], "no bidi override"),
    # SSV-01.dataset
    ("dataset-sha-wrong", pub(datasets=[ds(sha="0" * 64)]), ["SSV-01.dataset"], "content-addressed (SSV-13)"),
    ("dataset-row-short", pub(datasets=[ds(rows=[["2026-11-30"]], sha="1" * 64)]), ["SSV-01.dataset"],
     "one cell per column"),
    ("dataset-duplicate-id", pub(datasets=[ds(), ds()]), ["SSV-01.dataset"], "ids are unique"),
    ("dataset-as-of-not-real", pub(datasets=[ds(as_of="2026-02-30")]), ["SSV-01.dataset"], "a real date"),
    ("dataset-duplicate-columns", pub(datasets=[ds(columns=["km", "km"])]), ["SSV-01.dataset"], "unique columns"),
    ("table-unknown-dataset", pub(datasets=[ds("other")]), ["SSV-01.dataset"], "a table names a dataset"),
    # SSV-01.text
    ("title-markup", pub(title="<b>Winter</b> report"), ["SSV-01.text"], "no markup"),
    ("text-link", pub(blocks=blocks({"type": "text", "text": "Read more at example.com"})), ["SSV-01.text"],
     "no link: video and audio only by reference (STD-41)"),
    ("heading-bidi", pub(blocks=blocks({"type": "heading", "text": "Week\u2067 one"})), ["SSV-01.text"],
     "no bidi isolate"),
    ("source-url", pub(datasets=[ds(source="https://example.com/data.csv")]), ["SSV-01.text"],
     "a source is named, not linked"),
    ("cell-markup", pub(datasets=[ds(rows=[["<script>", 1]])]), ["SSV-01.text"], "cells are text too"),
    ("chart-title-control", pub(blocks=blocks({"type": "chart_v2", "chart": {**CHART, "title": "Km\u0007"}},
                                              base=False)), ["SSV-01.text"], "chart text is checked"),
    ("label-entity", pub(blocks=blocks({"type": "open_experience", "experience": "beelabs.quiz",
                                        "label": "Quiz &amp; more"})), ["SSV-01.text"], "no entity"),
    ("nature-domain", pub(version=2, corrections=[{**FIX1, "nature": "See fidune.ai"}]), ["SSV-01.text"],
     "no domain"),
    # SSV-01.correction
    ("version-2-no-correction", pub(version=2), ["SSV-01.correction"], "a new version says what changed"),
    ("correction-gap", pub(version=3, corrections=[FIX2]), ["SSV-01.correction"], "every version"),
    ("correction-out-of-order", pub(version=3, corrections=[FIX2, FIX1]), ["SSV-01.correction"], "in order"),
    ("correction-beyond-version", pub(version=1, corrections=[FIX1]), ["SSV-01.correction"], "not ahead"),
    ("correction-times-backwards", pub(version=3, corrections=[FIX1, {**FIX2, "at": "2026-12-20T08:30:00Z"}]),
     ["SSV-01.correction"], "times ascend"),
    ("correction-time-not-real", pub(version=2, corrections=[{**FIX1, "at": "2026-12-32T10:00:00Z"}]),
     ["SSV-01.correction"], "a real time"),
    # SSV-18.made_by
    ("reviewed-text-without-reviewer", pub(blocks=blocks({"type": "text", "text": "Reviewed by a physio."})),
     ["SSV-18.made_by"], "SSV-18: no Reviewed by without reviewed_by"),
    ("reviewed-title-without-reviewer", pub(title="Winter report, REVIEWED  BY experts"), ["SSV-18.made_by"],
     "any case, any spacing"),
    ("reviewed-zero-width", pub(title="Winter report, reviewed\u200b by experts"), ["SSV-18.made_by"],
     "a zero-width space does not hide it"),
    ("reviewer-is-creator", pub(made_by={"creator": "BeeLabs", "reviewed_by": " beelabs"}), ["SSV-18.made_by"],
     "a reviewer is someone else"),
    # SSV-30 on a publication
    ("sponsor-regulated", pub(sponsor={"brand": "Lucky Bet", "category": "gambling"}), ["SSV-30.regulated"],
     "STV-45"),
    ("sponsor-unknown-category", pub(sponsor={"brand": "Acme", "category": "crypto"}), ["SSV-30.schema"],
     "a closed list"),
    # SSV-01.schema
    ("no-blocks", pub(blocks=[]), ["SSV-01.schema"], "at least one block"),
    ("two-hundred-one-blocks", pub(blocks=[{"type": "text", "text": "x"}] * 201, datasets=[]), ["SSV-01.schema"],
     "at most 200"),
    ("eleven-datasets", pub(datasets=[ds(f"d{i}") for i in range(11)]), ["SSV-01.schema"], "at most 10"),
    ("dataset-5001-rows", pub(datasets=[ds(columns=["n"], rows=ROWS_5000 + [[5000]])]), ["SSV-01.schema"],
     "at most 5000 rows"),
    ("dataset-no-source", pub(datasets=[ds(source=None)]), ["SSV-01.schema"], "a source"),
    ("dataset-source-201", pub(datasets=[ds(source="S" * 201)]), ["SSV-01.schema"], "at most 200"),
    ("dataset-bool-cell", pub(datasets=[ds(rows=[["2026-11-30", True]])]), ["SSV-01.schema"],
     "a cell is text, a number or null"),
    ("dataset-object-cell", pub(datasets=[ds(rows=[["2026-11-30", {"km": 1}]])]), ["SSV-01.schema"], "flat cells"),
    ("block-unknown-type", pub(blocks=blocks({"type": "video", "text": "x"})), ["SSV-01.schema"],
     "no video block: by reference only (STD-41)"),
    ("block-text-with-chart", pub(blocks=blocks({"type": "text", "text": "x", "chart": CHART})), ["SSV-01.schema"],
     "fields by type"),
    ("block-heading-121", pub(blocks=blocks({"type": "heading", "text": "H" * 121})), ["SSV-01.schema"],
     "a heading is at most 120"),
    ("block-text-4001", pub(blocks=blocks({"type": "text", "text": "t" * 4001})), ["SSV-01.schema"], "at most 4000"),
    ("chart-v1-shape", pub(blocks=blocks({"type": "chart_v2", "chart": {"title": "Km", "style": "bar",
                                                                      "series": "sessions_per_week"}})),
     ["SSV-01.schema"], "chart version 2 data"),
    ("kind-newsletter", pub(kind="newsletter"), ["SSV-01.schema"], "article or analysis"),
    ("issue-string", pub(issue="yes"), ["SSV-01.schema"], "a boolean"),
    ("members-only-string", pub(members_only="yes"), ["SSV-01.schema"], "members_only is a boolean"),
    ("members-only-number", pub(members_only=1), ["SSV-01.schema"], "1 is not true"),
    ("members-only-null", {**pub(), "members_only": None}, ["SSV-01.schema"], "null is not false: omit it instead"),
    ("version-zero", pub(version=0), ["SSV-01.schema"], "from 1"),
    ("id-upper", pub(id="Winter"), ["SSV-01.schema"], "an id"),
    ("made-by-agent-bad", pub(made_by={"creator": "BeeLabs", "agent": "coach"}), ["SSV-01.schema"],
     "an agent id"),
    ("price-field", pub(price={"credits": 5}), ["SSV-01.schema"], "a publication has no price; offers do"),
    ("url-field", pub(url="https://example.com"), ["SSV-01.schema"], "a closed record"),
    ("format-wrong", pub(format="fidune.publication.v2"), ["SSV-01.schema"], "the format"),
]
PUB_LABELS = {"reviewed-valid": "Made by BeeLabs \u00b7 Reviewed by Dr. Lan Pham",
              "reviewed-text-with-reviewer-valid": "Made by BeeLabs \u00b7 Reviewed by Dr. Lan Pham"}

SURF = {"surface": "phone", "app_build": "1.4.0 (231)", "tested_on": "2026-12-20", "by": "staff"}
SURFACE_CASES = [
    ("none-yet", [], [], False, "no record: no Works in Fidune mark"),
    ("phone", [SURF], [], True, "SSV-05: one device test"),
    ("three", [SURF, {**SURF, "surface": "tablet", "by": "creator"}, {**SURF, "surface": "mac"}], [], True,
     "phone, tablet and mac"),
    ("twice", [SURF, SURF], ["SSV-05.surfaces"], False, "a surface once"),
    ("watch", [{**SURF, "surface": "watch"}], ["SSV-05.surfaces"], False, "phone, tablet or mac"),
    ("not-real-date", [{**SURF, "tested_on": "2026-02-30"}], ["SSV-05.surfaces"], False, "a real date"),
    ("build-bidi", [{**SURF, "app_build": "1.4\u202e"}], ["SSV-05.surfaces"], False, "clean text"),
    ("build-41", [{**SURF, "app_build": "1" * 41}], ["SSV-05.surfaces"], False, "at most 40"),
    ("by-model", [{**SURF, "by": "agent"}], ["SSV-05.surfaces"], False, "a person tested it"),
    ("extra-key", [{**SURF, "device": "iPad"}], ["SSV-05.surfaces"], False, "closed"),
    ("not-list", {"phone": True}, ["SSV-05.surfaces"], False, "a list"),
]

OFFER = {"format": "fidune.offer.v1", "id": "weekly-run-plan", "space": "beelabs.space", "title": "Weekly run plan",
         "version": 1, "level": "basic", "recurs": {"every": "week", "first_on": "2027-01-04"}, "delivers": "agent",
         "personalised_from": ["progress.summary", "goal"], "allowance": {"runs": 4},
         "missing_info": "We ask you first and wait for your answer.",
         "on_cancel": "Nothing more is made after you cancel.",
         "on_missed": "A missed week is skipped, not charged.", "price": {"kind": "free"}, "backup_reviewer": False}


def off(**changes) -> dict:
    out = copy.deepcopy(OFFER)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


PRO = dict(level="pro", delivers="both", recurs={"every": "week", "weekday": 0, "first_on": "2027-01-04"},
           human={"kind": "review", "within_hours": 48}, price={"kind": "credits", "credits": 30},
           complaint_days=14, refund_decided_by="fidune")
# SSV-45 (2026-12-24): a paid offer states the days to complain and who decides a refund. App Store products: Apple.
APPLE = dict(complaint_days=14, refund_decided_by="apple")
MEMBER = dict(price={"kind": "membership", "product": "ai.fidune.member.beelabs"}, **APPLE)
BASIC_LINE = "Ready when you next open Fidune"

# (name, doc, rules, delivery line for an accepted offer, why)
OFFER_CASES = [
    ("basic-free-valid", off(), [], BASIC_LINE, "SSV-16: a basic offer, no time promised (STV-37)"),
    ("basic-monthly-valid", off(recurs={"every": "month", "first_on": "2027-01-01"}), [], BASIC_LINE, "monthly"),
    ("basic-places-valid", off(places=20), [], BASIC_LINE, "limited places"),
    ("basic-membership-valid", off(**MEMBER), [], BASIC_LINE, "members get it (D-84)"),
    ("pro-weekday-review-valid", off(**PRO), [], "Every Monday", "a pro offer may promise a day and a review"),
    ("pro-sunday-valid", off(**{**PRO, "recurs": {"every": "week", "weekday": 6, "first_on": "2027-01-03"}}), [],
     "Every Sunday", "6 = Sunday"),
    ("pro-month-day-valid", off(**{**PRO, "recurs": {"every": "month", "day": 28, "first_on": "2027-01-28"}}), [],
     "Every month on day 28", "the last day every month has"),
    ("pro-clock-text-valid", off(**{**PRO, "missing_info": "We reply by 6pm."}), [], "Every Monday",
     "a pro offer may name a time; the plane gates it (ServiceScheduler, D-80)"),
    ("pro-iap-valid", off(**{**PRO, "price": {"kind": "iap", "product": "ai.fidune.beelabs.review-4"}, **APPLE}), [],
     "Every Monday", "an in-app purchase"),
    ("pro-week-no-weekday-valid", off(**{**PRO, "recurs": {"every": "week", "first_on": "2027-01-04"}}), [],
     "Every week", "no day named"),
    # members_only (added 2026-12-22, W7; optional, default false; STQ-73, SPY-14, D-84, D-91)
    ("members-only-true-valid", off(members_only=True, **MEMBER), [], BASIC_LINE,
     "members only, behind the membership entitlement"),
    ("members-only-false-valid", off(members_only=False), [], BASIC_LINE, "false is the default, stated"),
    ("members-only-absent-valid", off(), [], BASIC_LINE, "absent reads as false: a W6 record stays valid"),
    ("numbers-not-times-valid", off(missing_info="We ask 3 questions about 12 runs."), [], BASIC_LINE,
     "numbers are not clock times"),
    # SSV-45: three promises (2026-12-24; BRD-TRS TBC-03 floor 14 days, §D / PNC-13 who decides a refund)
    ("promises-credits-valid", off(**PRO), [], "Every Monday", "credits: Fidune decides refunds"),
    ("promises-more-days-valid", off(**{**PRO, "complaint_days": 30}), [], "Every Monday",
     "a creator may give more days than the floor"),
    ("promises-120-days-valid", off(**{**PRO, "complaint_days": 120}), [], "Every Monday", "TBC-03's longest window"),
    ("promises-free-days-valid", off(complaint_days=14), [], BASIC_LINE, "a free offer may state the days"),
    ("promises-free-none-valid", off(), [], BASIC_LINE,
     "a free offer needs only the first promise (ST-C); every W6 free record stays valid"),
    ("promises-credits-missing-both", off(**{**PRO, "complaint_days": None, "refund_decided_by": None}),
     ["SSV-45.promises"], None, "an offer without the three cannot be sent for review"),
    ("promises-credits-missing-days", off(**{**PRO, "complaint_days": None}), ["SSV-45.promises"], None,
     "the days to complain"),
    ("promises-membership-missing-refund", off(**{**MEMBER, "refund_decided_by": None}), ["SSV-45.promises"], None,
     "who decides a refund"),
    ("promises-credits-apple", off(**{**PRO, "refund_decided_by": "apple"}), ["SSV-45.promises"], None,
     "bought credits: Fidune decides (§D)"),
    ("promises-iap-fidune", off(**{**PRO, "price": {"kind": "iap", "product": "ai.fidune.beelabs.review-4"},
                                   "complaint_days": 14, "refund_decided_by": "fidune"}), ["SSV-45.promises"], None,
     "an App Store product: Apple decides (§D)"),
    ("promises-free-refund", off(refund_decided_by="fidune"), ["SSV-45.promises"], None,
     "a free offer has nothing to refund"),
    ("promises-13-days", off(**{**PRO, "complaint_days": 13}), ["SSV-45.floor"], None,
     "better, not worse: at least 14 (TBC-03)"),
    ("promises-free-7-days", off(complaint_days=7), ["SSV-45.floor"], None, "the floor holds on a free offer too"),
    ("promises-days-0", off(**{**PRO, "complaint_days": 0}), ["SSV-16.schema"], None, "1..120"),
    ("promises-days-121", off(**{**PRO, "complaint_days": 121}), ["SSV-16.schema"], None, "at most 120"),
    ("promises-days-string", off(**{**PRO, "complaint_days": "14"}), ["SSV-16.schema"], None, "a whole number"),
    ("promises-refund-creator", off(**{**PRO, "refund_decided_by": "creator"}), ["SSV-16.schema"], None,
     "fidune or apple (§D: never the creator alone)"),
    # SSV-16.basic_time
    ("basic-weekday", off(recurs={"every": "week", "weekday": 0, "first_on": "2027-01-04"}), ["SSV-16.basic_time"],
     None, "a basic offer names no day (STV-37)"),
    ("basic-month-day", off(recurs={"every": "month", "day": 1, "first_on": "2027-01-01"}), ["SSV-16.basic_time"],
     None, "no day of the month"),
    ("basic-human", off(delivers="creator", human={"kind": "reply", "within_hours": 24}), ["SSV-16.basic_time"],
     None, "no reply time"),
    ("basic-clock-24h", off(missing_info="Your plan is ready at 07:30."), ["SSV-16.basic_time"], None, "HH:MM"),
    ("basic-clock-short", off(on_missed="We try again at 7:30."), ["SSV-16.basic_time"], None, "H:MM"),
    ("basic-clock-pm", off(title="Weekly plan by 6pm"), ["SSV-16.basic_time"], None, "6pm"),
    ("basic-clock-am-dots", off(on_cancel="Cancel before 9 a.m. Monday."), ["SSV-16.basic_time"], None, "9 a.m."),
    ("basic-clock-fullwidth", off(missing_info="Ready at \uff17\uff1a\uff13\uff10."), ["SSV-16.basic_time"], None,
     "fullwidth digits are ASCII digits in the text view"),
    # SSV-16.terms
    ("weekday-on-month", off(**{**PRO, "recurs": {"every": "month", "weekday": 1, "first_on": "2027-01-04"}}),
     ["SSV-16.terms"], None, "weekday is for weekly offers"),
    ("day-on-week", off(**{**PRO, "recurs": {"every": "week", "day": 3, "first_on": "2027-01-04"}}),
     ["SSV-16.terms"], None, "day is for monthly offers"),
    ("first-on-not-real", off(recurs={"every": "week", "first_on": "2027-02-29"}), ["SSV-16.terms"], None,
     "a real date"),
    ("free-with-credits", off(price={"kind": "free", "credits": 5}), ["SSV-16.terms"], None, "free is free"),
    ("credits-without-credits", off(price={"kind": "credits"}, complaint_days=14, refund_decided_by="fidune"), ["SSV-16.terms"], None, "how many"),
    ("credits-with-product", off(price={"kind": "credits", "credits": 5, "product": "x"}, complaint_days=14,
         refund_decided_by="fidune"), ["SSV-16.terms"], None,
     "one price"),
    ("iap-without-product", off(price={"kind": "iap"}, **APPLE), ["SSV-16.terms"], None, "which product"),
    ("membership-with-credits", off(price={"kind": "membership", "product": "m", "credits": 3}, **APPLE), ["SSV-16.terms"],
     None, "one price"),
    ("human-by-agent", off(**{**PRO, "delivers": "agent"}), ["SSV-16.terms"], None, "a person reviews"),
    # SSV-16.text
    ("title-markup", off(title="<i>Weekly</i> plan"), ["SSV-16.text"], None, "no markup"),
    ("on-cancel-link", off(on_cancel="See beelabs.ai/terms"), ["SSV-16.text"], None, "no link"),
    ("missing-info-bidi", off(missing_info="We ask\u202e first"), ["SSV-16.text"], None, "no bidi"),
    # SSV-16.schema
    ("backup-reviewer-true", off(backup_reviewer=True), ["SSV-16.schema"], None, "waits for SCP-08"),
    ("level-advanced", off(level="advanced"), ["SSV-16.schema"], None, "basic or pro"),
    ("every-day", off(recurs={"every": "day", "first_on": "2027-01-04"}), ["SSV-16.schema"], None, "week or month"),
    ("weekday-7", off(**{**PRO, "recurs": {"every": "week", "weekday": 7, "first_on": "2027-01-04"}}),
     ["SSV-16.schema"], None, "0..6"),
    ("day-29", off(**{**PRO, "recurs": {"every": "month", "day": 29, "first_on": "2027-01-04"}}), ["SSV-16.schema"],
     None, "1..28: every month has it"),
    ("runs-0", off(allowance={"runs": 0}), ["SSV-16.schema"], None, "at least one run"),
    ("within-hours-337", off(**{**PRO, "human": {"kind": "review", "within_hours": 337}}), ["SSV-16.schema"], None,
     "at most two weeks"),
    ("places-0", off(places=0), ["SSV-16.schema"], None, "at least one place"),
    ("price-money-kind", off(price={"kind": "usd", "credits": 5}), ["SSV-16.schema"], None,
     "no real charges in W6 (D-67)"),
    ("personalised-from-health", off(personalised_from=["Health Records"]), ["SSV-16.schema"], None, "a field key"),
    ("no-on-missed", off(on_missed=None), ["SSV-16.schema"], None, "every term is stated"),
    ("text-301", off(missing_info="m" * 301), ["SSV-16.schema"], None, "at most 300"),
    ("members-only-string", off(members_only="yes"), ["SSV-16.schema"], None, "members_only is a boolean"),
    ("members-only-number", off(members_only=1), ["SSV-16.schema"], None, "1 is not true"),
    ("members-only-null", {**off(), "members_only": None}, ["SSV-16.schema"], None,
     "null is not false: omit it instead"),
    ("unknown-field", off(sponsor={"brand": "X", "category": "food"}), ["SSV-16.schema"], None,
     "no sponsor on an offer (SSV-30.where)"),
]

# The promises as shown (offer.promise_lines), written by hand for these accepted cases.
OFFER_PROMISES = {
    "basic-free-valid": [f"{BASIC_LINE}. Up to 4 runs each week; a failed run uses none"],
    "promises-credits-valid": ["Every Monday. Up to 4 runs each week; a failed run uses none",
                               "14 days after each delivery to say something went wrong",
                               "Fidune decides refunds for this"],
    "basic-membership-valid": [f"{BASIC_LINE}. Up to 4 runs each week; a failed run uses none",
                               "14 days after each delivery to say something went wrong",
                               "Apple decides refunds for this"],
    "promises-more-days-valid": ["Every Monday. Up to 4 runs each week; a failed run uses none",
                                 "30 days after each delivery to say something went wrong",
                                 "Fidune decides refunds for this"],
    "promises-free-days-valid": [f"{BASIC_LINE}. Up to 4 runs each week; a failed run uses none",
                                 "14 days after each delivery to say something went wrong"],
}

SP = {"brand": "Trail Socks Co", "category": "apparel"}
# (name, sponsor, owner, rules, why)
SPONSOR_CASES = [
    ("experience-valid", SP, "experience", [], "SSV-30: an experience or challenge"),
    ("publication-valid", SP, "publication", [], "a publication"),
    ("series-valid", SP, "series", [], "a series"),
    ("brand-60-valid", {**SP, "brand": "B" * 60}, "experience", [], "60 characters"),
    ("brand-unicode-valid", {**SP, "brand": "C\u00e0 Ph\u00ea S\u1eefa"}, "experience", [], "Unicode"),
    ("other-valid", {**SP, "category": "other"}, "experience", [], "other"),
    ("alcohol", {**SP, "category": "alcohol"}, "experience", ["SSV-30.regulated"], "regulated (STV-45)"),
    ("gambling", {**SP, "category": "gambling"}, "experience", ["SSV-30.regulated"], "regulated"),
    ("tobacco", {**SP, "category": "tobacco"}, "publication", ["SSV-30.regulated"], "regulated"),
    ("medicines", {**SP, "category": "medicines"}, "series", ["SSV-30.regulated"], "regulated"),
    ("financial", {**SP, "category": "financial"}, "experience", ["SSV-30.regulated"], "regulated"),
    ("on-space", SP, "space", ["SSV-30.where"], "never on a Space"),
    ("on-offer", SP, "offer", ["SSV-30.where"], "never on an offer"),
    ("on-package", SP, "package", ["SSV-30.where"], "never in a package"),
    ("on-space-and-regulated", {**SP, "category": "alcohol"}, "space", ["SSV-30.regulated", "SSV-30.where"],
     "both reported"),
    ("brand-empty", {**SP, "brand": ""}, "experience", ["SSV-30.schema"], "a brand"),
    ("brand-61", {**SP, "brand": "B" * 61}, "experience", ["SSV-30.schema"], "at most 60"),
    ("category-unknown", {**SP, "category": "crypto"}, "experience", ["SSV-30.schema"], "a closed list"),
    ("category-upper", {**SP, "category": "Alcohol"}, "experience", ["SSV-30.schema"], "exact names"),
    ("label-field", {**SP, "label": "Proudly sponsored by us"}, "experience", ["SSV-30.schema"],
     "the label is fixed, never creator text"),
    ("not-object", "Trail Socks Co", "experience", ["SSV-30.schema"], "an object"),
    ("brand-link", {**SP, "brand": "trailsocks.com"}, "experience", ["SSV-30.text"], "no domain"),
    ("brand-markup", {**SP, "brand": "<b>Socks</b>"}, "experience", ["SSV-30.text"], "no markup"),
    ("brand-bidi", {**SP, "brand": "Socks\u202e"}, "experience", ["SSV-30.text"], "no bidi"),
    ("brand-zero-width-only", {**SP, "brand": "\u200b\u200b"}, "experience", ["SSV-30.text"], "visible"),
    ("brand-padded", {**SP, "brand": " Socks "}, "experience", ["SSV-30.text"], "trimmed"),
]


def _ids(problems: list[str]) -> list[str]:
    return sorted({p[1:p.index("]")] for p in problems})


def publication_doc() -> dict:
    cases, names = [], set()
    for name, doc, want, why in PUB_CASES:
        if name in names:
            raise AssertionError(f"duplicate publication vector {name}")
        names.add(name)
        got = publication.rule_ids(doc)
        if got != sorted(want):
            raise AssertionError(f"publication vector {name}: publication.py gives {got}, the vector says {want}")
        expect = {"rules": sorted(want)}
        if not want:
            expect["label"] = PUB_LABELS.get(name, MADE)
            if publication.made_by_label(doc) != expect["label"]:
                raise AssertionError(f"publication vector {name}: label {publication.made_by_label(doc)!r}")
        cases.append({"name": name, "doc": doc, "expect": expect, "why": why})
    surfaces = []
    for name, value, want, works, why in SURFACE_CASES:
        got = _ids(hosted.surfaces_problems(value))
        if got != sorted(want) or hosted.works_in_fidune(value) is not works:
            raise AssertionError(f"surfaces vector {name}: hosted.py gives {got}")
        surfaces.append({"name": name, "surfaces_tested": value,
                         "expect": {"rules": sorted(want), "works_in_fidune": works}, "why": why})
    return {"format": PUB_FORMAT, "spec": "spec/FORMAT.md#publications-fidunepublicationv1",
            "max_bytes": publication.MAX_BYTES, "surfaces": surfaces, "cases": cases}


def offer_doc() -> dict:
    cases, names = [], set()
    for name, doc, want, line, why in OFFER_CASES:
        if name in names:
            raise AssertionError(f"duplicate offer vector {name}")
        names.add(name)
        got = offer.rule_ids(doc)
        if got != sorted(want):
            raise AssertionError(f"offer vector {name}: offer.py gives {got}, the vector says {want}")
        expect = {"rules": sorted(want)}
        if not want:
            if offer.delivery_line(doc) != line:
                raise AssertionError(f"offer vector {name}: line {offer.delivery_line(doc)!r}, the vector says {line!r}")
            expect["line"] = line
            if name in OFFER_PROMISES:
                if offer.promise_lines(doc) != OFFER_PROMISES[name]:
                    raise AssertionError(f"offer vector {name}: promises {offer.promise_lines(doc)!r}")
                expect["promises"] = OFFER_PROMISES[name]
        cases.append({"name": name, "doc": doc, "expect": expect, "why": why})
    if set(OFFER_PROMISES) - names:
        raise AssertionError(f"OFFER_PROMISES names no case: {sorted(set(OFFER_PROMISES) - names)}")
    return {"format": OFFER_FORMAT, "spec": "spec/FORMAT.md#offers-fiduneofferv1", "basic_line": offer.BASIC_LINE,
            "complaint_floor": offer.COMPLAINT_FLOOR, "refund_by": dict(offer.REFUND_BY), "cases": cases}


def sponsor_doc() -> dict:
    cases, names = [], set()
    for name, sp, owner, want, why in SPONSOR_CASES:
        if name in names:
            raise AssertionError(f"duplicate sponsor vector {name}")
        names.add(name)
        got = _ids(sponsor.where_problems(owner) + sponsor.problems(sp))
        if got != sorted(want):
            raise AssertionError(f"sponsor vector {name}: sponsor.py gives {got}, the vector says {want}")
        expect = {"rules": sorted(want)}
        if not want:
            expect["label"] = f"Sponsored by {sp['brand']}"
            if sponsor.label(sp) != expect["label"]:
                raise AssertionError(f"sponsor vector {name}: label {sponsor.label(sp)!r}")
        cases.append({"name": name, "sponsor": sp, "owner": owner, "expect": expect, "why": why})
    return {"format": SPONSOR_FORMAT, "spec": "spec/FORMAT.md#sponsor-marks-sponsor-v1", "owners": list(sponsor.OWNERS),
            "regulated": list(sponsor.REGULATED), "label": sponsor.LABEL, "cases": cases}
