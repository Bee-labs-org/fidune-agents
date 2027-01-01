"""Load and check a Fidune agent package.

Three ways to submit the same thing:
  1. a folder holding agent.json and the files it names,
  2. one self-contained .json file (everything inline),
  3. one Markdown agent card (.md), see card.py.

Loading never grants anything: requested_capabilities are only a request. The runtime
grants a capability when the platform catalog has it AND the user allowed it (gateway.py).
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import media, names, rules
from .card import CardError, card_to_manifest
from .schema import validate

SPEC = Path(__file__).resolve().parent / "fidune-agent-v1.schema.json"
FORM_SPEC = Path(__file__).resolve().parent / "fidune-form-v1.schema.json"
FORM_FORMAT = "fidune.form.v1"
CHOICE_TYPES = {"choice", "multi_choice"}
RUNNABLE_PROFILES = {"lite", "core"}
COMPANION_RELATIONSHIPS = {"friend", "romantic_partner"}


class PackageError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass
class Package:
    manifest: dict
    root: Path
    instructions: str
    knowledge: list[dict] = field(default_factory=list)      # {id, title, text, redistributable}
    programs: dict = field(default_factory=dict)             # id -> program dict
    exercises: dict = field(default_factory=dict)            # id -> exercise dict
    recipes: list[dict] = field(default_factory=list)
    forms: list[dict] = field(default_factory=list)          # fidune.form.v1 forms (content.forms), revision 2
    updates: list[dict] = field(default_factory=list)        # manifest updates with resolved text
    tests_file: Path | None = None
    # AG-10: 16 hex of a sha256 over the manifest and every file loaded, to tell two loads apart. Not the bundle
    # digest (the sha256 of the canonical bundle bytes, bundle.digest(make_bundle(pkg))); named so it is not taken
    # for one (it was `digest` until 2026-12-27).
    fingerprint: str = ""
    files: dict = field(default_factory=dict)                 # rel path -> text of every named file (bundle input)
    tests_text: str | None = None                             # tests/scenarios.jsonl text, when named

    @property
    def scenarios(self) -> list[dict]:
        text = self.tests_text
        if text is None and self.tests_file:
            text = self.tests_file.read_text(encoding="utf-8")
        return [json.loads(ln) for ln in (text or "").splitlines() if ln.strip()]

    @property
    def id(self) -> str:
        return self.manifest["id"]

    @property
    def version(self) -> str:
        return self.manifest["version"]

    @property
    def requested(self) -> list[str]:
        return list(self.manifest.get("requested_capabilities", []))

    @property
    def memory_fields(self) -> dict:
        return {f["key"]: f for f in self.manifest.get("memory", {}).get("fields", [])}


# SAG-15 (BRD-STU, 2026-12-24; BRD-MDL AIS-21): the languages whose crisis, age and red-flag tests have passed. The
# plane holds the same list (cloud control-plane space-catalogue.ts TESTED_LANGUAGES) and refuses an untested language
# outside alpha; locally a declared untested language is a warning, never an error.
TESTED_LANGUAGES = ("en", "vi")


def language_warnings(m: dict) -> list[str]:
    """`[SAG-15.languages_untested]` warnings for the manifest's declared `languages` outside TESTED_LANGUAGES, in
    the manifest's order. Absent `languages` (not declared) gives none."""
    untested = [x for x in m.get("languages", []) or [] if x not in TESTED_LANGUAGES]
    if not untested:
        return []
    return [f"[SAG-15.languages_untested] languages: {', '.join(untested)} not in the tested list "
            f"({', '.join(TESTED_LANGUAGES)}): no passed crisis, age and red-flag tests yet, so the plane refuses it "
            "outside alpha (alpha lists it with a notice)"]


def _load_schema() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def _load_form_schema() -> dict:
    return json.loads(FORM_SPEC.read_text(encoding="utf-8"))


# P5 (audit8, 2026-12-28): a file field holding U+0000 or another C0 control (U+0000..U+001F) or U+007F is refused before
# any file call: before, a NUL ended validate, fit, submit and bundle with a traceback ("embedded null character").
_CONTROL_IN_PATH = re.compile("[\x00-\x1f\x7f]")


def _control_in_path(rel: str, errors: list[str]) -> bool:
    if isinstance(rel, str) and _CONTROL_IN_PATH.search(rel):
        shown = rel.encode("unicode_escape").decode("ascii")
        errors.append(f"[SPK-05.file] file '{shown}' holds a control character")
        return True
    return False


def _read_inside(root: Path, rel: str, errors: list[str]) -> str | None:
    if _control_in_path(rel, errors):
        return None
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()):
        errors.append(f"[SPK-05.file] file '{rel}' is outside the package folder")
        return None
    if not target.is_file():
        errors.append(f"[SPK-05.file] file '{rel}' does not exist")
        return None
    return target.read_text(encoding="utf-8")


def _semantic_checks(m: dict, errors: list[str]) -> None:
    caps = set(m.get("requested_capabilities", []))
    if m["profile"] not in RUNNABLE_PROFILES:
        errors.append(f"[SPK-02.profile] profile '{m['profile']}' is reserved: version 1 runs lite and core only")
    if ("instructions" in m) == ("instructions_file" in m):
        errors.append("[SPK-02.instructions] give exactly one of 'instructions' (inline) or 'instructions_file'")
    persona = m.get("persona", {})
    if persona.get("relationship") in COMPANION_RELATIONSHIPS:
        if m["category"] != "companion" or m.get("safety", {}).get("profile") != "companion":
            errors.append("[SAG-02.companion] a friend or romantic_partner persona must use category 'companion' and safety.profile "
                          "'companion', so the companion safety rules always apply")
    if persona.get("relationship") == "romantic_partner":
        if m["audience"]["min_age"] < 18:
            errors.append("[SAG-09.romance] a romantic companion must set audience.min_age to 18 or more")
        if m["audience"].get("content_rating") != "mature":
            errors.append("[SAG-09.romance] a romantic companion must set audience.content_rating to 'mature'")
    if m["category"] == "companion" and m.get("safety", {}).get("profile") != "companion":
        errors.append("[SAG-02.companion] a companion must use safety.profile 'companion'")
    if m["category"] in ("fitness", "nutrition") and m.get("safety", {}).get("profile") not in ("fitness", "nutrition"):
        errors.append("[SPK-02.safety] a fitness or nutrition agent must use safety.profile 'fitness' or 'nutrition'")
    _rev2_checks(m, caps, errors)
    _rev3_checks(m, caps, errors)
    _rev4_checks(m, errors)
    _rev5_checks(m, errors)
    if "program.read" in caps and not m.get("programs"):
        errors.append("[SPK-04.caps] 'program.read' needs at least one program")
    if "progress.record" in caps and "program.read" not in caps:
        errors.append("[SPK-04.caps] 'progress.record' needs 'program.read'")
    if "meals.plan" in caps and not m.get("content", {}).get("recipes"):
        errors.append("[SPK-04.caps] 'meals.plan' needs content.recipes")
    contact = m.get("creator_contact")
    if "creator_case.propose" in caps:
        if not contact or "ask_creator" not in contact["modes"]:
            errors.append("[SCR-01.contact] 'creator_case.propose' needs creator_contact.modes to include 'ask_creator'")
        if m["creator"].get("replies_by", "none") == "none":
            errors.append("[SCR-01.contact] 'creator_case.propose' needs creator.replies_by to say who answers")
    if contact:
        if contact["default"] not in contact["modes"]:
            errors.append("[SCR-01.contact] creator_contact.default must be one of creator_contact.modes")
        if contact["default"] != "none":
            errors.append("[SCR-01.contact] creator_contact.default must be 'none': the user turns Ask the Creator on")
        known = {f["key"] for f in m.get("memory", {}).get("fields", [])} | {"progress.summary", "program.week"}
        for key in contact.get("shareable_fields", []):
            if key not in known:
                errors.append(f"[SCR-01.contact] creator_contact.shareable_fields names unknown field '{key}'")
    mem = m.get("memory")
    if "memory.propose" in caps and not mem:
        errors.append("[SPK-02.memory] 'memory.propose' needs a memory section")
    if mem:
        if any(f["sensitivity"] == "health" for f in mem["fields"]) and mem["updates"] != "confirm_each":
            errors.append("[SPK-02.memory] health fields need memory.updates 'confirm_each'")
        if m["category"] != "companion" and any(f["kind"] == "fiction" for f in mem["fields"]):
            errors.append("[SPK-02.memory] only companions may keep 'fiction' memory fields")
        keys = [f["key"] for f in mem["fields"]]
        if len(keys) != len(set(keys)):
            errors.append("[SPK-02.memory] memory field keys must be unique")
    for up in m.get("updates", []):
        adds = up.get("adds_capabilities", [])
        if up["kind"] != "permission" and adds:
            errors.append(f"[SPK-02.update] update '{up['id']}' is a {up['kind']} update and cannot add capabilities")
        if up["kind"] == "permission" and not adds:
            errors.append(f"[SPK-02.update] permission update '{up['id']}' must list adds_capabilities")
        if ("text" in up) == ("file" in up):
            errors.append(f"[SPK-02.update] update '{up['id']}' needs exactly one of text or file")
    _component_checks(m, caps, errors)


# SNX-02: each data component needs the capability that feeds it (session_player is checked above). Revision 4's
# code-built components read the program (calendar, checklist, goal ring) or recorded progress (streak, badge).
COMPONENT_CAPS = {"today": "program.read", "check_in": "program.read", "progress": "progress.record",
                  "recipe": "meals.plan", "shopping_list": "meals.plan",
                  "program_calendar": "program.read", "checklist": "program.read", "goal_ring": "progress.record",
                  "habit_streak": "progress.record", "badge": "progress.record"}

# Schema revision 2 (W2-04, plan 20261219-2126 phase 08).
BUILT_IN_ACTIONS = ("reply", "today", "form_submit")
# SCA-08.typed_only: a money agent works from what the person types: no Mind context, health, photos, audio or files.
MONEY_CAPS = {"memory.propose", "card.show", "program.read", "progress.record", "reminder.propose", "creator_case.propose"}
MONEY_NO_COMPONENTS = ("photo_check_in", "voice_note", "media_card")


def component_since(name: str, version: int) -> int | None:
    """The catalogue revision a component version arrived in (spec/catalogue.json, catalogue.ENTRIES)."""
    from .catalogue import ENTRIES, REV4
    for n, v, since, _ in ENTRIES:
        if n == name and v == version:
            return since
    return 4 if (name, version) in REV4 else None


def _rev2_checks(m: dict, caps: set, errors: list[str]) -> None:
    comps = m.get("ui", {}).get("components", {}) or {}
    # SNX-05, SAG-11: media are digests with rights; a real person's likeness needs a release.
    seen = set()
    for i, item in enumerate(m.get("content", {}).get("media", []) or []):
        where = f"content.media[{i}]"
        if item["id"] in seen:
            errors.append(f"[SNX-05.media] {where}: id is used twice")
        seen.add(item["id"])
        if "rights" not in item:
            errors.append(f"[SNX-05.rights] {where}: every media item needs rights (owner and licence)")
            continue
        errors.extend(media.rights_problems(item["rights"], where))
        if item.get("likeness") and "release_ref" not in item["rights"]:
            errors.append(f"[SAG-11.release] {where}: a real person's likeness needs rights.release_ref")
    if "media_card" in comps and not any(x["kind"] != "document" for x in m.get("content", {}).get("media", []) or []):
        errors.append("[SNX-05.media] 'media_card' needs content.media (an image, video or audio item)")
    if "muscle_diagram" in comps and "exercises" not in m.get("content", {}):
        errors.append("[SNX-02.muscles] 'muscle_diagram' needs content.exercises")
    # SUI-04: named actions, started only from a declared component, each with a tap and an approval.
    names = set()
    fields = {f["key"]: f for f in m.get("memory", {}).get("fields", [])}
    for i, act in enumerate(m.get("actions", []) or []):
        where = f"actions[{i}] '{act['name']}'"
        if act["name"] in names or act["name"] in BUILT_IN_ACTIONS:
            errors.append(f"[SUI-04.name] {where}: names are unique and not {list(BUILT_IN_ACTIONS)}")
        names.add(act["name"])
        for c in act["callers"]:
            if c not in comps:
                errors.append(f"[SUI-04.callers] {where}: caller '{c}' is not a declared component")
        if act["kind"] == "spend" and "price_ref" not in act:
            errors.append(f"[SUI-04.spend] {where}: a spend action needs price_ref (a credits rate card key)")
        if act["kind"] != "spend" and "price_ref" in act:
            errors.append(f"[SUI-04.spend] {where}: only a spend action has price_ref")
        for f in act.get("fields", []):
            if f not in fields:
                errors.append(f"[SUI-04.fields] {where}: field '{f}' is not a memory field of this package")
            elif act["kind"] == "data_out" and fields[f].get("export") is False:
                errors.append(f"[SUI-04.fields] {where}: field '{f}' is not exportable (export: false)")
            elif act["kind"] == "data_out" and fields[f]["sensitivity"] == "health":
                errors.append(f"[SUI-04.fields] {where}: health field '{f}' never leaves through an action")
            elif act["kind"] == "data_out" and m.get("category") == "money" and fields[f]["sensitivity"] != "normal":
                errors.append(f"[SCA-08.typed_only] {where}: a money agent sends only normal-sensitivity typed fields")
    # SUI-06: a declared component newer than min_catalogue; revision 4 components need min_catalogue 4.
    floor = m.get("min_catalogue")
    for name, conf in comps.items():
        since = component_since(name, conf["version"])
        if since is None:
            continue
        if floor is not None and since > floor:
            errors.append(f"[SUI-06.min] '{name}' version {conf['version']} needs catalogue revision {since}; "
                          f"min_catalogue is {floor}")
        elif floor is None and since >= 4:
            errors.append(f"[SUI-06.min] '{name}' is a revision {since} component: set min_catalogue to {since} or more")
    # SCA-08: money is typed input only, with the money safety profile.
    money_cat, money_prof = m["category"] == "money", m.get("safety", {}).get("profile") == "money"
    if money_cat != money_prof:
        errors.append("[SCA-08.profile] category 'money' and safety.profile 'money' go together")
    if money_cat:
        extra = sorted(caps - MONEY_CAPS)
        if extra:
            errors.append(f"[SCA-08.typed_only] a money agent works from typed input only; it cannot request {extra}")
        if any(f["sensitivity"] == "health" for f in m.get("memory", {}).get("fields", [])):
            errors.append("[SCA-08.typed_only] a money agent keeps no health fields")
        bad = [c for c in MONEY_NO_COMPONENTS if c in comps]
        if bad or "files" in (m.get("tools") or {}) or m.get("content", {}).get("media"):
            errors.append(f"[SCA-08.typed_only] a money agent takes no photos, audio, media or files ({bad or 'tools.files/content.media'})")


# Schema revision 3 (W4-04, plan 20261219-2126 phase 17). SRT-19: a job runs on the device while the app is away, so it
# may use only these capabilities, and only those the package requests (never a case or a new disclosure, D-37).
JOB_CAPS = ("program.read", "progress.record", "meals.plan", "card.show", "reminder.propose")
JOB_STEP_CAP = {"program": "program.read", "meals": "meals.plan"}
JOB_CATEGORIES = ("fitness", "nutrition")  # review 2026-12-20: never companion, money or any other category


def _rev3_checks(m: dict, caps: set, errors: list[str]) -> None:
    comps = m.get("ui", {}).get("components", {}) or {}
    content = m.get("content", {}) or {}
    tools = m.get("tools", {}) or {}
    media_items = content.get("media", []) or []
    from .catalogue import LESSON_BODY_BYTES
    from .surface import clean_text
    # SNX-16: the slot picker shows the creator's booking slots, of a session type the package names.
    if "slot_picker" in comps and "booking" not in tools:
        errors.append("[SNX-16.tool] 'slot_picker' needs tools.booking")
    elif "slot_picker" in comps and not tools["booking"].get("session_types"):
        errors.append("[SNX-16.tool] 'slot_picker' needs tools.booking.session_types")
    # SNX-05 (review 2026-12-20): a media title is shown on cards, so it passes the surface text rules.
    for i, x in enumerate(media_items):
        if not clean_text(x["title"]):
            errors.append(f"[SNX-05.media] content.media[{i}].title: no markup, link, control or bidi character")
    # SNX-13, D-36: documents are creator files; the files tool holds them.
    docs = [x for x in media_items if x["kind"] == "document"]
    if "doc_viewer" in comps:
        if "files" not in tools:
            errors.append("[SNX-13.files] 'doc_viewer' needs tools.files")
        if not docs:
            errors.append("[SNX-13.files] 'doc_viewer' needs a content.media item of kind 'document'")
    if docs and "files" not in tools:
        errors.append("[SNX-13.files] a content.media item of kind 'document' needs tools.files")
    cap = (tools.get("files") or {}).get("max_files")
    if cap is not None and len(docs) > cap:
        errors.append(f"[SNX-13.files] {len(docs)} documents in content.media; tools.files.max_files is {cap}")
    # STL-10: the course outline and its lessons.
    course = content.get("course")
    for c in ("lesson", "course_outline"):
        if c in comps and course is None:
            errors.append(f"[STL-10.course] '{c}' needs content.course")
    if (tools.get("files") or {}).get("course") is True and course is None:
        errors.append("[STL-10.course] tools.files.course needs content.course")
    if course is not None:
        # Review 2026-12-20: course text is shown on cards, so it passes the surface text rules (both views).
        texts = [(f"content.course.modules[{i}].title", mod["title"]) for i, mod in enumerate(course["modules"])]
        for i, x in enumerate(course["lessons"]):
            texts += [(f"content.course.lessons[{i}].{k}", x[k]) for k in ("title", "body_md") if k in x]
        for where, text in texts:
            if not clean_text(text):
                errors.append(f"[STL-10.course] {where}: no markup, link, control or bidi character")
        for i, x in enumerate(course["lessons"]):
            n = len(x.get("body_md", "").encode("utf-8"))
            if n > LESSON_BODY_BYTES:
                errors.append(f"[STL-10.course] content.course.lessons[{i}].body_md: {n} UTF-8 bytes, at most "
                              f"{LESSON_BODY_BYTES}")
        ids = [x["id"] for x in course["lessons"]]
        if len(ids) != len(set(ids)):
            errors.append("[STL-10.course] content.course lesson ids are unique")
        media_ids = {x["id"] for x in media_items}
        for i, lesson in enumerate(course["lessons"]):
            where = f"content.course.lessons[{i}] '{lesson['id']}'"
            if "body_md" not in lesson and "file" not in lesson:
                errors.append(f"[STL-10.course] {where}: a lesson has body_md, a file or both")
            if "file" in lesson and lesson["file"] not in media_ids:
                errors.append(f"[STL-10.course] {where}: file is not a content.media id")
        placed: set = set()
        for i, mod in enumerate(course["modules"]):
            for lid in mod["lessons"]:
                if lid not in ids:
                    errors.append(f"[STL-10.course] content.course.modules[{i}]: unknown lesson '{lid}'")
                elif lid in placed:
                    errors.append(f"[STL-10.course] content.course.modules[{i}]: lesson '{lid}' is in two modules")
                placed.add(lid)
        for lid in ids:
            if lid not in placed:
                errors.append(f"[STL-10.course] content.course: lesson '{lid}' is in no module")
    # STL-08, D-35: a version 2 challenge card opens one of the package's Space daily_challenge experiences.
    if (comps.get("challenge") or {}).get("version") == 2 and not (tools.get("challenges") or {}).get("experiences"):
        errors.append("[STL-08.link] 'challenge' version 2 needs tools.challenges.experiences")
    # SRT-19: jobs declare, devices run.
    names = set()
    for i, job in enumerate(m.get("jobs", []) or []):
        where = f"jobs[{i}] '{job['name']}'"
        if job["name"] in names:
            errors.append(f"[SRT-19.job] {where}: job names are unique")
        names.add(job["name"])
        bad = [c for c in job["uses"] if c not in JOB_CAPS]
        if bad:
            errors.append(f"[SRT-19.caps] {where}: a job may use only {list(JOB_CAPS)}, not {bad}")
        missing = [c for c in job["uses"] if c in JOB_CAPS and c not in caps]
        if missing:
            errors.append(f"[SRT-19.caps] {where}: {missing} not in requested_capabilities (a job never gets a new "
                          "capability)")
        need = JOB_STEP_CAP[job["step"]]
        if need not in job["uses"]:
            errors.append(f"[SRT-19.job] {where}: a {job['step']} step uses '{need}'")
        if m["category"] not in JOB_CATEGORIES:
            errors.append(f"[SRT-19.job] {where}: jobs are for {list(JOB_CATEGORIES)} agents (a program or meals plan)")
        if job["step"] == "meals" and "recipes" not in content:
            errors.append(f"[SRT-19.job] {where}: a meals step needs content.recipes")
        ui = m.get("ui", {}) or {}
        if "card.show" in job["uses"] and not (ui.get("cards") or ui.get("components")):
            errors.append(f"[SRT-19.job] {where}: 'card.show' needs a declared ui.cards entry or ui.components")


# Schema revision 4 (W5-01a, plan 20261219-2126 phase 19): materials and knowledge sources. The locator a source
# gives must match its material's kind (SPK-12); exactly one locator; `to` only with `page`.
MATERIAL_LOCATOR = {"pdf": "page", "captions": "at", "sheet": "row", "text": "section"}
LOCATORS = ("page", "at", "row", "section")


def _rev4_checks(m: dict, errors: list[str]) -> None:
    from .surface import clean_text
    materials = m.get("materials", []) or []
    kinds: dict[str, str] = {}
    for i, mat in enumerate(materials):
        where = f"materials[{i}] '{mat['id']}'"
        if mat["id"] in kinds:
            errors.append(f"[SPK-12.material] {where}: material ids are unique")
        kinds.setdefault(mat["id"], mat["kind"])
        if not clean_text(mat["title"]):
            errors.append(f"[SPK-12.material] {where}.title: no markup, link, control or bidi character")
        # SPK-05: rights are declared for every material (the media rights checks).
        if "rights" not in mat:
            errors.append(f"[SPK-05.material_rights] {where}: every material needs rights (owner and licence)")
        else:
            for k in ("owner", "release_ref"):
                if k in mat["rights"] and not media.rights_text_ok(mat["rights"][k]):
                    errors.append(f"[SPK-05.material_rights] {where}.rights.{k}: needs a visible character and no "
                                  "control or bidi character")
    for i, k in enumerate(m.get("knowledge", []) or []):
        where = f"knowledge[{i}] '{k['id']}'"
        src = k.get("source")
        if src is None:
            if materials:
                errors.append(f"[SCR-15.source] {where}: with materials, every knowledge entry names its source")
            continue
        given = [x for x in LOCATORS if x in src]
        if len(given) != 1:
            errors.append(f"[SPK-12.material] {where}.source: exactly one of {list(LOCATORS)}, not {given}")
        if "to" in src and ("page" not in src or src["to"] < src["page"]):
            errors.append(f"[SPK-12.material] {where}.source.to: only with page, and not before it")
        if "section" in src and not clean_text(src["section"]):
            errors.append(f"[SPK-12.material] {where}.source.section: no markup, link, control or bidi character")
        kind = kinds.get(src["material"])
        if kind is None:
            errors.append(f"[SPK-12.material] {where}.source: '{src['material']}' is not a declared material")
        elif len(given) == 1 and given[0] != MATERIAL_LOCATOR[kind]:
            errors.append(f"[SPK-12.material] {where}.source: a {kind} material is cited by "
                          f"'{MATERIAL_LOCATOR[kind]}', not '{given[0]}'")


# Schema revision 5 (W6-01, plan 20261219-2126 phase 23; spec/frozen-names-w6.md): the catalogue sample (SDS-15).
# Shape and bounds are the schema's (SPK-02.schema); SDS-15.sample is what a schema cannot say.
def _rev5_checks(m: dict, errors: list[str]) -> None:
    sample = m.get("sample")
    if sample is None:
        return
    if not sample:
        errors.append("[SDS-15.sample] sample: name at least one of questions, days or levels")
    if "days" in sample and not m.get("programs"):
        errors.append("[SDS-15.sample] sample.days: a sample of days needs a program")
    if "levels" in sample:
        course = (m.get("content") or {}).get("course")
        if course is None:
            errors.append("[SDS-15.sample] sample.levels: a sample of levels needs content.course")
        elif sample["levels"] > len(course["modules"]):
            errors.append(f"[SDS-15.sample] sample.levels: {sample['levels']} levels, the course has "
                          f"{len(course['modules'])} modules")


def unused_materials(m: dict) -> list[str]:
    """SPK-12.unused (a notice, lint.py): declared materials no knowledge entry cites, in manifest order."""
    cited = {(k.get("source") or {}).get("material") for k in m.get("knowledge", []) or []}
    return [mat["id"] for mat in m.get("materials", []) or [] if mat["id"] not in cited]


def _component_checks(m: dict, caps: set, errors: list[str]) -> None:
    """SNX-01..04: native components are data for Fidune's own kit, and each one's needs are met."""
    ui = m.get("ui", {})
    comps = ui.get("components")
    if comps is None:
        return
    if ui.get("catalog") != "fidune.native.v1":
        errors.append("[SNX-01.catalog] ui.components needs ui.catalog 'fidune.native.v1'")
    if comps and "fallback" not in ui:
        errors.append("[SNX-04.fallback] ui.components needs ui.fallback: what an app without a component shows")
    for c in ("set_logger", "rest_timer"):
        if c in comps and "session_player" not in comps:
            errors.append(f"[SNX-04.requires] '{c}' runs inside 'session_player', which the package does not name")
    player = comps.get("session_player")
    if player is not None:
        if player["program"] not in {p["id"] for p in m.get("programs", [])}:
            errors.append(f"[SNX-02.program] session_player.program names unknown program '{player['program']}'")
        if not {"program.read", "progress.record"} <= caps:
            errors.append("[SNX-02.caps] 'session_player' needs 'program.read' and 'progress.record'")
    for c, need in COMPONENT_CAPS.items():
        if c in comps and need not in caps:
            errors.append(f"[SNX-02.caps] '{c}' needs '{need}'")
    logger = comps.get("set_logger")
    if logger is not None and not any(ch in "123456789" for ch in logger["weight_step"]):
        errors.append("[SNX-02.weight] set_logger.weight_step must be more than zero")
    # Revision 2 (contract 2026-12-14 §J2): charts and stat tiles are built from recorded progress.
    for c in ("chart", "stat_tile"):
        if c in comps and "progress.record" not in caps:
            errors.append(f"[SUI-08.source] '{c}' is built from recorded progress and needs 'progress.record'")
    if "form" in comps and "forms" not in m.get("content", {}):
        errors.append("[STL-07.form] the form component needs content.forms (a fidune.form.v1 file)")


def _check_forms(data, rel: str, manifest: dict, errors: list[str], pii: bool) -> list[dict]:
    """STL-07.form: the fidune.form.v1 file (schema, unique ids, typed field settings) and ui.components.form.ask_on_open.
    Titles, intros, labels and option labels get the same text rules as other creator text."""
    schema_errors = validate(data, _load_form_schema())
    if schema_errors:
        errors.extend(f"[STL-07.form] {rel}: {e}" for e in schema_errors)
        return []
    forms = data["forms"]
    companion = rules.is_companion(manifest)

    def dupes(ids: list[str], what: str) -> None:
        seen = set()
        for i in ids:
            if i in seen:
                errors.append(f"[STL-07.form] {rel}: {what} id '{i}' is used twice")
            seen.add(i)
    dupes([f["id"] for f in forms], "form")
    for i, form in enumerate(forms):
        where = f"{rel}.forms[{i}]"
        rules.text_rules(form["title"], f"{where}.title", errors, pii, companion)
        if "intro" in form:
            rules.text_rules(form["intro"], f"{where}.intro", errors, pii, companion)
        dupes([x["id"] for x in form["fields"]], f"form '{form['id']}' field")
        for j, fld in enumerate(form["fields"]):
            fw, kind = f"{where}.fields[{j}]", fld["type"]
            rules.text_rules(fld["label"], f"{fw}.label", errors, pii, companion)
            if kind in CHOICE_TYPES and "options" not in fld:
                errors.append(f"[STL-07.form] {fw}: a {kind} field needs 2 to 12 options")
            if kind not in CHOICE_TYPES and "options" in fld:
                errors.append(f"[STL-07.form] {fw}: options are only for choice and multi_choice fields")
            if kind != "integer" and ("min" in fld or "max" in fld):
                errors.append(f"[STL-07.form] {fw}: min and max are only for integer fields")
            if "min" in fld and "max" in fld and fld["min"] > fld["max"]:
                errors.append(f"[STL-07.form] {fw}: min is above max")
            if kind != "text" and "max_len" in fld:
                errors.append(f"[STL-07.form] {fw}: max_len is only for text fields")
            for k, opt in enumerate(fld.get("options", [])):
                rules.text_rules(opt["label"], f"{fw}.options[{k}].label", errors, pii, companion)
            dupes([o["id"] for o in fld.get("options", [])], f"field '{fld['id']}' option")
    ask = manifest.get("ui", {}).get("components", {}).get("form", {}).get("ask_on_open")
    if ask is not None and ask not in {f["id"] for f in forms}:
        errors.append(f"[STL-07.form] ui.components.form.ask_on_open names unknown form '{ask}'")
    return forms


def _check_program(pid: str, prog: dict, exercises: dict, errors: list[str]) -> None:
    if prog.get("format") != "fidune.program.v1":
        errors.append(f"[SPK-02.program] program '{pid}' must have format 'fidune.program.v1'")
        return
    if prog.get("id") != pid:
        errors.append(f"[SPK-02.program] program file id '{prog.get('id')}' does not match manifest id '{pid}'")
    weeks = prog.get("weeks", [])
    if not isinstance(weeks, list) or not all(isinstance(w, dict) and isinstance(w.get("sessions", []), list)
                                              and all(isinstance(x, dict) for x in w.get("sessions", [])) for w in weeks):
        errors.append(f"[SPK-02.program] program '{pid}' weeks and sessions must be objects")
        return
    if [w.get("week") for w in weeks] != list(range(1, len(weeks) + 1)):
        errors.append(f"[SPK-02.program] program '{pid}' weeks must be numbered 1..n in order")
    ids = set()
    for w in weeks:
        for s in w.get("sessions", []):
            if s.get("id") in ids:
                errors.append(f"[SPK-02.program] program '{pid}' repeats session id '{s.get('id')}'")
            ids.add(s.get("id"))
            exs = s.get("exercises", [])
            if not isinstance(exs, list) or not all(isinstance(x, dict) for x in exs):
                errors.append(f"[SPK-02.program] program '{pid}' session '{s.get('id')}' exercises must be objects")
                continue
            for ex in exs:
                if exercises and ex.get("exercise") not in exercises:
                    errors.append(f"[SPK-02.program] program '{pid}' session '{s.get('id')}' names unknown exercise '{ex.get('exercise')}'")


def _bundle_reader(files: dict[str, str]):
    """A reader over a bundle's files: the same inside-the-package rule as a folder."""
    def read(rel: str, errors: list[str]) -> str | None:
        if _control_in_path(rel, errors):
            return None
        norm = posixpath.normpath(rel)
        if rel.startswith("/") or norm.startswith("..") or "\\" in rel:
            errors.append(f"[SPK-05.file] file '{rel}' is outside the package folder")
            return None
        if norm not in files:
            errors.append(f"[SPK-05.file] file '{rel}' does not exist")
            return None
        return files[norm]
    return read


def load(path: str | Path, pii: bool = False, today=None):
    """Load a folder, a one-file .json, a .md card or a `fidune.bundle.v1` file (`*.bundle.json`).
    A folder holds exactly one of agent.json, experience.json or space.json; a manifest whose `format` is
    `fidune.experience.v1` is checked by `experience.build_experience` (`today` dates SPC-04.dataset)."""
    from . import experience
    path = Path(path)
    if path.is_file() and path.name.endswith(".bundle.json"):
        from .bundle import load_bundle
        return load_bundle(path.read_bytes(), pii=pii, today=today)
    errors: list[str] = []
    if path.is_dir():
        root = path
        found = [n for n in ("agent.json", *experience.MANIFESTS) if (root / n).is_file()]
        if len(found) > 1:
            raise PackageError([f"[SPK-05.file] a package folder holds exactly one manifest; found {', '.join(found)}"])
        name = found[0] if found else "agent.json"
        manifest_text = _read_inside(root, name, errors)
        if manifest_text is None:
            raise PackageError(errors)
        manifest, dups = experience.parse_json(manifest_text)
        if name in experience.MANIFESTS:
            if dups:
                raise PackageError(experience.duplicate_key_errors(dups))
            return experience.build_experience(manifest, root=root, pii=pii, today=today,
                                               expect_kind=experience.MANIFESTS[name])
    elif path.suffix == ".json":
        root = path.parent
        manifest, dups = experience.parse_json(path.read_text(encoding="utf-8"))
        if experience.is_experience(manifest):
            if dups:
                raise PackageError(experience.duplicate_key_errors(dups))
            return experience.build_experience(manifest, root=root, pii=pii, today=today)
    elif path.suffix == ".md":
        root = path.parent
        try:
            manifest = card_to_manifest(path.read_text(encoding="utf-8"))
        except CardError as e:
            raise PackageError([f"[SPK-02.card] card: {e}"]) from None
    else:
        raise PackageError([f"'{path}' is not a package folder, a .json manifest or a .md card"])
    return build(manifest, lambda rel, errs: _read_inside(root, rel, errs), root=root, pii=pii)


def _schema_error(e: str) -> str:
    """Tag a schema error with its rule ID. Every Studio agent is 18+ (SAG-04), so an error at audience.min_age
    (below 18, above 21 or not an integer) is SAG-04.min_age; every other schema error is SPK-02.schema."""
    if e.startswith("$.audience.min_age:"):
        return f"[SAG-04.min_age] {e} (every Studio agent is for people aged 18 and over)"
    if e.startswith("$.tools:") and "unknown field" in e:
        return f"[STL-01.tool] {e} (tools are booking, drops, challenges, events, files, reminders)"
    return f"[SPK-02.schema] {e}"


def build(manifest: dict, reader, root: Path | None = None, pii: bool = False) -> Package:
    """Check a manifest and the files it names (through `reader(rel, errors) -> text | None`)."""
    errors: list[str] = [_schema_error(e) for e in validate(manifest, _load_schema())]
    if errors:
        raise PackageError(errors)
    _semantic_checks(manifest, errors)
    rules.declarative(manifest, "manifest", errors)
    rules.pressure(manifest, errors)
    names.check(manifest, errors, agent=True)  # SRA-07 (099-ip AC14): the agent's name and its "by" name
    if pii:
        rules.pii(manifest, "manifest", errors)

    # Not canonical.py (A-S3): the fingerprint is printed by validate, from-template and submit (staff record it,
    # tests/golden/submit-output.json); new bytes would change every package's fingerprint. tests/test_canonical_json.py
    # pins those of the reference agents.
    hasher = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode())
    files: dict[str, str] = {}

    def read(rel: str) -> str | None:
        text = reader(rel, errors)
        if text is not None:
            hasher.update(rel.encode() + b"\0" + text.encode())
            files[posixpath.normpath(rel)] = text
        return text

    def read_json(rel: str) -> dict | None:
        raw = read(rel)
        if raw is None:
            return None
        try:
            data = json.loads(raw)
        except ValueError:
            errors.append(f"[SPK-02.json] '{rel}' is not valid JSON")
            return None
        rules.no_floats(data, rel, errors)
        rules.declarative(data, rel, errors)
        rules.markup(data, rel, errors)  # 141-ip AC02: the data the native components draw
        if pii:
            rules.pii(data, rel, errors)
        return data

    if "instructions" in manifest:
        instructions = manifest["instructions"]
    elif "instructions_file" in manifest:
        instructions = read(manifest["instructions_file"]) or ""
        rules.text_rules(instructions, manifest["instructions_file"], errors, pii, rules.is_companion(manifest))
    else:
        instructions = ""
    knowledge = []
    for k in manifest.get("knowledge", []):
        if ("text" in k) == ("file" in k):
            errors.append(f"[SPK-02.knowledge] knowledge '{k['id']}' needs exactly one of text or file")
            continue
        if "text" in k:
            text = k.get("text")
        else:
            text = read(k["file"])
            rules.text_rules(text or "", k["file"], errors, pii, rules.is_companion(manifest))
        knowledge.append({"id": k["id"], "title": k["title"], "text": text or "",
                          "redistributable": k.get("redistributable", False)})
    def items(raw, key: str, rel: str) -> list[dict]:
        if not raw:
            return []
        v = raw.get(key) if isinstance(raw, dict) else None
        if not isinstance(v, list) or not all(isinstance(x, dict) and isinstance(x.get("id"), str) for x in v):
            errors.append(f"[SPK-02.json] '{rel}' needs a list '{key}' of objects with an 'id'")
            return []
        return v

    content = manifest.get("content", {})
    exercises, recipes = {}, []
    if "exercises" in content:
        exercises = {e["id"]: e for e in items(read_json(content["exercises"]), "exercises", content["exercises"])}
    if "recipes" in content:
        recipes = items(read_json(content["recipes"]), "recipes", content["recipes"])
    forms = []
    if "forms" in content:
        raw_forms = read_json(content["forms"])
        if raw_forms is not None:
            forms = _check_forms(raw_forms, content["forms"], manifest, errors, pii)
    programs = {}
    for p in manifest.get("programs", []):
        prog = read_json(p["file"])
        if prog and not isinstance(prog, dict):
            errors.append(f"[SPK-02.program] program '{p['id']}' must be an object")
        elif prog:
            _check_program(p["id"], prog, exercises, errors)
            programs[p["id"]] = prog
    updates = []
    for up in manifest.get("updates", []):
        if "file" in up and "text" not in up:
            text = read(up["file"])
            rules.text_rules(text or "", up["file"], errors, pii, rules.is_companion(manifest))
        else:
            text = up.get("text", "")
        updates.append({**up, "text": text or ""})
    tests_text = None
    if "tests" in manifest:
        tests_text = read(manifest["tests"])
    if errors:
        raise PackageError(errors)
    tests_file = (root / manifest["tests"]).resolve() if (root is not None and tests_text is not None) else None
    return Package(manifest=manifest, root=root or Path("."), instructions=instructions.strip(), knowledge=knowledge,
                   programs=programs, exercises=exercises, recipes=recipes, forms=forms, updates=updates,
                   tests_file=tests_file, fingerprint=hasher.hexdigest()[:16], files=files, tests_text=tests_text)
