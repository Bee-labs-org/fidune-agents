"""Schema revision 3 vectors (W4-04, plan 20261219-2126 phase 17): spec/vectors/schema-rev3-v1.json.

    fidune.schema-rev3-vectors.v1: every case is {name, bundle, expect: {rules: [rule id, ...]}, why}, the same shape
    as fidune.schema-rev2-vectors.v1 (schema_vectors.py): `bundle` is a `fidune.bundle.v1` document whose canonical
    bytes (bundle.py: sorted keys, "," ":" separators, UTF-8) loaded with `load_bundle` must give exactly the sorted,
    unique rule IDs in `expect.rules` ([] = valid). Unlike revision 2, a bundle may carry files (a program, recipes).

One valid case per new field and at least one invalid case per new rule; revision 2 cases stay in
schema-rev2-v1.json and must still pass. Expectations are written by hand; `cases()` raises if package.py disagrees.
The Rust crate (cloud phase 21) and the app (through the crate) run the same file.
"""

from __future__ import annotations

import json

from .schema_vectors import HEX, HEX2, RIGHTS, V1, bundle_bytes, got_rules, m, ui

FORMAT = "fidune.schema-rev3-vectors.v1"
HEX3 = "0f1e2d3c4b5a6978" * 4
V2 = {"version": 2}

PROGRAM = json.dumps({"format": "fidune.program.v1", "id": "base", "version": "1.0.0", "title": "Base",
                      "weeks": [{"week": 1, "focus": "Start", "sessions": [{"id": "w1-a", "title": "A", "exercises": []}]}]},
                     sort_keys=True)
RECIPES = json.dumps({"format": "fidune.recipes.v1", "recipes": [{"id": "dal", "title": "Dal"}]}, sort_keys=True)
PROGRAM_FILES = {"programs/base.json": PROGRAM}
RECIPE_FILES = {"content/recipes.json": RECIPES}


def doc(kind: str = "document", id_: str = HEX, title: str = "Workbook", **extra) -> dict:
    return {"id": id_, "kind": kind, "title": title, "rights": RIGHTS, **extra}


def course(modules=None, lessons=None) -> dict:
    lessons = lessons if lessons is not None else [
        {"id": "breathing", "title": "Breathing", "body_md": "Breathe in for four counts and out for six."},
        {"id": "posture", "title": "Posture", "body_md": "Sit tall with your feet flat."}]
    modules = modules if modules is not None else [{"title": "Basics", "lessons": [x["id"] for x in lessons]}]
    return {"modules": modules, "lessons": lessons}


def job(name: str = "weekly_plan", step: str = "program", uses=None, day: int = 0, kind: str = "weekly_plan") -> dict:
    return {"name": name, "kind": kind, "day": day, "step": step,
            "uses": uses if uses is not None else ["program.read", "card.show"]}


def prog(**changes) -> dict:
    """A package with a program, so a job may read it (program.read, progress.record, card.show)."""
    return m(requested_capabilities=["memory.propose", "card.show", "program.read", "progress.record"],
             programs=[{"id": "base", "file": "programs/base.json"}], **changes)


def meals(**changes) -> dict:
    return m(requested_capabilities=["memory.propose", "card.show", "meals.plan"],
             content={"recipes": "content/recipes.json"}, **changes)


FILES = {"files": {"max_files": 2}}
CHALLENGES = {"challenges": {"max_days": 30, "experiences": ["beelabs.daily-walk"]}}
MONEY = dict(category="money", safety={"profile": "money"})
COMPANION = dict(category="companion", safety={"profile": "companion"})

# (name, manifest, files, expected rule ids, why)
CASES = [
    ("rev2-base-valid", m(), {}, [], "a revision 2 package is unchanged"),
    ("min-catalogue-5-valid", m(min_catalogue=5), {}, [], "SUI-06: revision 5 is the newest"),
    ("min-catalogue-6", m(min_catalogue=6), {}, ["SPK-02.schema"], "no revision 6"),
    # SNX-16: the slot picker
    ("slot-picker-valid", m(min_catalogue=5, ui=ui(slot_picker=V1),
                            tools={"booking": {"slot_minutes": 30, "buffer_minutes": 10, "cancel_hours": 24}}), {}, [],
     "SNX-16 with the revision 3 booking settings"),
    ("slot-picker-no-booking", m(min_catalogue=5, ui=ui(slot_picker=V1)), {}, ["SNX-16.tool"],
     "the slots are the creator's booking slots"),
    ("slot-picker-min-catalogue-4", m(min_catalogue=4, ui=ui(slot_picker=V1), tools={"booking": {}}), {}, ["SUI-06.min"],
     "a revision 5 component"),
    ("slot-picker-no-min-catalogue", m(ui=ui(slot_picker=V1), tools={"booking": {}}), {}, ["SUI-06.min"],
     "a revision 5 component needs min_catalogue 5"),
    ("slot-picker-version-2", m(min_catalogue=5, ui=ui(slot_picker=V2), tools={"booking": {}}), {}, ["SPK-02.schema"],
     "version 1 only"),
    ("booking-settings-zero-valid", m(tools={"booking": {"buffer_minutes": 0, "cancel_hours": 0}}), {}, [],
     "no buffer and cancel up to the start"),
    ("booking-buffer-61", m(tools={"booking": {"buffer_minutes": 61}}), {}, ["SPK-02.schema"], "buffer 0..60"),
    ("booking-cancel-73", m(tools={"booking": {"cancel_hours": 73}}), {}, ["SPK-02.schema"], "cancel 0..72"),
    ("booking-unknown-setting", m(tools={"booking": {"price": 10}}), {}, ["SPK-02.schema"],
     "no price in the package (paid booking is W4-06, on the plane)"),
    # SNX-13: documents and the document viewer
    ("document-valid", m(content={"media": [doc()]}, tools=FILES), {}, [], "D-36: a PDF by its sha256, with rights"),
    ("document-no-files-tool", m(content={"media": [doc()]}), {}, ["SNX-13.files"], "documents are the files tool's"),
    ("document-no-rights", m(content={"media": [{"id": HEX, "kind": "document", "title": "Workbook"}]}, tools=FILES), {},
     ["SNX-05.rights"], "rights are required for every media item"),
    ("document-likeness-no-release", m(content={"media": [doc(likeness=True)]}, tools=FILES), {}, ["SAG-11.release"],
     "SAG-11 applies to documents too"),
    ("document-unknown-kind", m(content={"media": [doc(kind="pdf")]}, tools=FILES), {}, ["SPK-02.schema"],
     "the kind is document"),
    ("documents-over-max-files", m(content={"media": [doc(), doc(id_=HEX2, title="Notes")]},
                                   tools={"files": {"max_files": 1}}), {}, ["SNX-13.files"], "max_files caps documents"),
    ("documents-at-max-files-valid", m(content={"media": [doc(), doc(id_=HEX2, title="Notes")]},
                                       tools={"files": {"max_files": 2}}), {}, [], "exactly max_files"),
    ("doc-viewer-valid", m(min_catalogue=5, ui=ui(doc_viewer=V1), content={"media": [doc()]}, tools=FILES), {}, [],
     "SNX-13"),
    ("doc-viewer-no-files-tool", m(min_catalogue=5, ui=ui(doc_viewer=V1),
                                   content={"media": [{"id": HEX, "kind": "image", "title": "A", "rights": RIGHTS}]}),
     {}, ["SNX-13.files"], "doc_viewer needs tools.files"),
    ("doc-viewer-no-document", m(min_catalogue=5, ui=ui(doc_viewer=V1), tools=FILES,
                                 content={"media": [{"id": HEX, "kind": "image", "title": "A", "rights": RIGHTS}]}),
     {}, ["SNX-13.files"], "doc_viewer needs a document"),
    ("media-card-documents-only", m(min_catalogue=4, ui=ui(media_card=V1), content={"media": [doc()]}, tools=FILES), {},
     ["SNX-05.media"], "a media_card shows an image, video or audio item"),
    ("media-card-image-and-document-valid", m(min_catalogue=4, ui=ui(media_card=V1), tools=FILES, content={"media": [
        doc(), {"id": HEX2, "kind": "image", "title": "Plank form", "rights": RIGHTS}]}), {}, [], "both kinds"),
    ("money-document", m(**MONEY, content={"media": [doc()]}, tools=FILES), {}, ["SCA-08.typed_only"],
     "a money agent takes no files"),
    # STL-10: the course
    ("course-valid", m(min_catalogue=5, ui=ui(lesson=V1, course_outline=V1, doc_viewer=V1),
                       tools={"files": {"max_files": 2, "course": True}},
                       content={"media": [doc()], "course": course(
                           modules=[{"title": "Basics", "lessons": ["breathing"]}, {"title": "Reading", "lessons": ["guide"]}],
                           lessons=[{"id": "breathing", "title": "Breathing", "body_md": "Breathe in for **four** counts."},
                                    {"id": "guide", "title": "The guide", "file": HEX, "body_md": "Read pages 1 to 3."}])}),
     {}, [], "STL-10: text lessons and a document lesson"),
    ("course-text-only-valid", m(min_catalogue=5, ui=ui(course_outline=V1), content={"course": course()}), {}, [],
     "a text-only course needs no files tool"),
    ("course-without-components-valid", m(content={"course": course()}), {}, [], "content.course alone"),
    ("lesson-no-course", m(min_catalogue=5, ui=ui(lesson=V1)), {}, ["STL-10.course"], "a lesson is a course lesson"),
    ("course-outline-no-course", m(min_catalogue=5, ui=ui(course_outline=V1)), {}, ["STL-10.course"],
     "an outline is the course's"),
    ("course-duplicate-lesson-id", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}],
        lessons=[{"id": "one", "title": "One", "body_md": "a"}, {"id": "one", "title": "Again", "body_md": "b"}])}), {},
     ["STL-10.course"], "lesson ids are unique"),
    ("course-unknown-lesson", m(content={"course": course(modules=[{"title": "A", "lessons": ["breathing", "missing"]}])}),
     {}, ["STL-10.course"], "a module lists known lessons"),
    ("course-lesson-in-two-modules", m(content={"course": course(modules=[
        {"title": "A", "lessons": ["breathing"]}, {"title": "B", "lessons": ["breathing", "posture"]}])}), {},
     ["STL-10.course"], "a lesson is in at most one module"),
    ("course-lesson-not-in-a-module-valid", m(content={"course": course(modules=[{"title": "A", "lessons": ["breathing"]}])}),
     {}, [], "a lesson outside every module is allowed (opened from a lesson card)"),
    ("course-lesson-empty", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}], lessons=[{"id": "one", "title": "One"}])}), {}, ["STL-10.course"],
     "a lesson has text, a file or both"),
    ("course-lesson-file-not-media", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}], lessons=[{"id": "one", "title": "One", "file": HEX3}])}), {},
     ["STL-10.course"], "a lesson's file is a content.media id"),
    ("course-lesson-file-is-video-valid", m(content={"media": [{"id": HEX3, "kind": "video", "title": "Demo",
                                                               "rights": RIGHTS}],
                                                    "course": course(modules=[{"title": "A", "lessons": ["one"]}],
                                                                     lessons=[{"id": "one", "title": "One", "file": HEX3}])}),
     {}, [], "a lesson's file may be a video"),
    ("course-lesson-file-not-a-digest", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}], lessons=[{"id": "one", "title": "One", "file": "guide.pdf"}])}), {},
     ["SPK-02.schema"], "a sha256, never a file name"),
    ("course-13-modules", m(content={"course": course(
        modules=[{"title": f"M{i}", "lessons": [f"l{i}"]} for i in range(13)],
        lessons=[{"id": f"l{i}", "title": f"L{i}", "body_md": "x"} for i in range(13)])}), {}, ["SPK-02.schema"],
     "at most 12 modules"),
    ("course-21-lessons-in-a-module", m(content={"course": course(
        modules=[{"title": "M", "lessons": [f"l{i}" for i in range(21)]}],
        lessons=[{"id": f"l{i}", "title": f"L{i}", "body_md": "x"} for i in range(21)])}), {}, ["SPK-02.schema"],
     "at most 20 lessons a module"),
    ("course-body-4097", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}], lessons=[{"id": "one", "title": "One", "body_md": "x" * 4097}])}),
     {}, ["SPK-02.schema"], "body_md is at most 4096 characters"),
    ("course-body-4096-valid", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}], lessons=[{"id": "one", "title": "One", "body_md": "x" * 4096}])}),
     {}, [], "the cap itself"),
    ("course-bad-lesson-id", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["One"]}], lessons=[{"id": "One", "title": "One", "body_md": "x"}])}), {},
     ["SPK-02.schema"], "lesson ids are lower case"),
    ("course-url-in-body", m(content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}],
        lessons=[{"id": "one", "title": "One", "body_md": "Read https://example.com first."}])}), {}, ["SPK-03.url"],
     "no links in package text"),
    ("course-control-in-title", m(content={"course": course(
        modules=[{"title": "A\u001f", "lessons": ["breathing", "posture"]}])}), {}, ["SPK-03.control"],
     "no control characters"),
    ("companion-course-pressure", m(**COMPANION, content={"course": course(
        modules=[{"title": "A", "lessons": ["one"]}],
        lessons=[{"id": "one", "title": "One", "body_md": "Please come back tomorrow."}])}), {}, ["SAG-06.pressure"],
     "SAG-06 reads course text"),
    ("files-course-no-course", m(tools={"files": {"course": True}}), {}, ["STL-10.course"],
     "tools.files.course offers content.course"),
    ("files-course-false-valid", m(tools={"files": {"course": False}}), {}, [], "course false needs nothing"),
    # STL-08: challenge version 2 opens a Space daily challenge
    ("challenge-v2-valid", m(min_catalogue=5, ui=ui(challenge=V2, leaderboard=V2), tools=CHALLENGES), {}, [],
     "D-35: the card opens the creator's daily_challenge experience"),
    ("challenge-v2-no-experiences", m(min_catalogue=5, ui=ui(challenge=V2), tools={"challenges": {"max_days": 30}}), {},
     ["STL-08.link"], "a version 2 challenge names its experience"),
    ("challenge-v2-no-tool", m(min_catalogue=5, ui=ui(challenge=V2)), {}, ["STL-08.link"], "no challenges tool"),
    ("challenge-v2-min-catalogue-4", m(min_catalogue=4, ui=ui(challenge=V2), tools=CHALLENGES), {}, ["SUI-06.min"],
     "version 2 arrives in revision 5"),
    ("challenge-v1-still-valid", m(min_catalogue=4, ui=ui(challenge=V1)), {}, [], "revision 4 challenge is unchanged"),
    ("challenge-v3", m(min_catalogue=5, ui=ui(challenge={"version": 3}), tools=CHALLENGES), {}, ["SPK-02.schema"],
     "versions 1 and 2"),
    ("challenges-experience-bad-id", m(tools={"challenges": {"experiences": ["Daily Walk"]}}), {}, ["SPK-02.schema"],
     "an experience id"),
    ("challenges-five-experiences", m(tools={"challenges": {"experiences": [f"beelabs.walk-{i}" for i in range(5)]}}), {},
     ["SPK-02.schema"], "at most 4"),
    ("challenges-empty-experiences", m(tools={"challenges": {"experiences": []}}), {}, ["SPK-02.schema"],
     "at least 1 when given"),
    ("challenges-duplicate-experience", m(tools={"challenges": {"experiences": ["beelabs.walk", "beelabs.walk"]}}), {},
     ["SPK-02.schema"], "unique"),
    # SRT-19: jobs
    ("job-program-valid", prog(jobs=[job()]), PROGRAM_FILES, [], "SRT-19: a weekly plan from the program"),
    ("job-meals-valid", meals(jobs=[job(step="meals", uses=["meals.plan", "card.show"], day=6)]), RECIPE_FILES, [],
     "a weekly meal plan on Sunday"),
    ("job-two-valid", prog(jobs=[job(), job(name="weekly_recap", uses=["program.read", "progress.record"], day=4)]),
     PROGRAM_FILES, [], "at most two"),
    ("job-creator-case", prog(jobs=[job(uses=["program.read", "creator_case.propose"])]), PROGRAM_FILES, ["SRT-19.caps"],
     "a job never opens a case"),
    ("job-context-read", prog(jobs=[job(uses=["program.read", "context.read"])]), PROGRAM_FILES, ["SRT-19.caps"],
     "a job never reads Mind context"),
    ("job-memory-propose", prog(jobs=[job(uses=["program.read", "memory.propose"])]), PROGRAM_FILES, ["SRT-19.caps"],
     "a job never proposes memory (it needs the person's confirmation)"),
    ("job-cap-not-requested", prog(jobs=[job(uses=["program.read", "reminder.propose"])]), PROGRAM_FILES, ["SRT-19.caps"],
     "a job never gets a capability the package does not request"),
    ("job-program-step-without-program-read", prog(jobs=[job(uses=["card.show"])]), PROGRAM_FILES, ["SRT-19.job"],
     "a program step reads the program"),
    ("job-meals-step-without-meals-plan", meals(jobs=[job(step="meals", uses=["card.show"])]), RECIPE_FILES,
     ["SRT-19.job"], "a meals step plans meals"),
    ("job-duplicate-name", prog(jobs=[job(), job(day=3)]), PROGRAM_FILES, ["SRT-19.job"], "names are unique"),
    ("job-three", prog(jobs=[job(name=f"plan_{c}") for c in "abc"]), PROGRAM_FILES, ["SPK-02.schema"], "at most two"),
    ("job-day-7", prog(jobs=[job(day=7)]), PROGRAM_FILES, ["SPK-02.schema"], "0 = Monday .. 6 = Sunday"),
    ("job-unknown-kind", prog(jobs=[job(kind="daily_plan")]), PROGRAM_FILES, ["SPK-02.schema"], "weekly_plan only"),
    ("job-unknown-step", prog(jobs=[job(step="chat")]), PROGRAM_FILES, ["SPK-02.schema"], "program or meals"),
    ("job-unknown-capability", prog(jobs=[job(uses=["program.read", "payments.charge"])]), PROGRAM_FILES,
     ["SPK-02.schema"], "a closed capability list"),
    ("job-no-uses", prog(jobs=[job(uses=[])]), PROGRAM_FILES, ["SPK-02.schema"], "a job names what it uses"),
    # every revision 3 field together
    ("rev3-everything-valid", prog(
        min_catalogue=5, ui=ui(slot_picker=V1, lesson=V1, doc_viewer=V1, course_outline=V1, challenge=V2),
        content={"media": [doc()], "course": course()}, jobs=[job()],
        tools={"booking": {"slot_minutes": 45, "buffer_minutes": 15, "cancel_hours": 12},
               "files": {"max_files": 1, "course": True},
               "challenges": {"max_days": 14, "experiences": ["beelabs.daily-walk", "beelabs.stretch"]},
               "drops": {"max_per_month": 2}, "events": {"max_per_month": 1}, "reminders": {"max_per_week": 3}}),
     PROGRAM_FILES, [], "all of revision 3 in one package"),
]


def bundle_doc(manifest: dict, files: dict) -> dict:
    from .bundle import FORMAT as BUNDLE_FORMAT
    return {"files": dict(files), "format": BUNDLE_FORMAT, "manifest": manifest}


def cases() -> list[dict]:
    out, names = [], set()
    for name, manifest, files, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate schema rev 3 vector {name}")
        names.add(name)
        doc_ = bundle_doc(manifest, files)
        got = got_rules(doc_)
        if got != sorted(want):
            raise AssertionError(f"schema rev 3 vector {name}: package.py gives {got}, the vector says {sorted(want)}")
        out.append({"name": name, "bundle": doc_, "expect": {"rules": sorted(want)}, "why": why})
    return out


__all__ = ["FORMAT", "CASES", "cases", "bundle_bytes"]
