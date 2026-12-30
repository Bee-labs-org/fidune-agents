"""Surface and A2UI vectors (W2-05, plan 20261219-2126 phase 09): spec/vectors/surface-v1.json.

    fidune.surface-vectors.v1: every case is
      {name, kind: "surface" | "a2ui", input, catalogue_rev, declared: {components, actions, media?, experiences?,
       lessons?},
       expect: {ok, rules: [rule id of each refusal, in order], fallback_text, surface}, why}
    surface.check(input, ...) (kind "surface") or a2ui.to_surface(input, ...) (kind "a2ui") must give exactly
    expect.ok, the refusals' rule IDs in that order, expect.fallback_text and expect.surface.

A case may also give `expand: [{pointer, text, times}]`: before running, the string at each JSON pointer into
`input` is replaced by `text` repeated `times` times (inputs too big to ship, EIF-B review 2026-12-20).

`ok`, `rules` and `fallback_text` are written by hand and `cases()` raises if the code disagrees; `surface` is the
code's output, recorded so a port matches the tree byte for byte.
"""

from __future__ import annotations

import copy

from fidune_agents import a2ui, surface

FORMAT = "fidune.surface-vectors.v1"


def btn(label: str = "Next", action: str = "reply", n: int = 1) -> dict:
    return {"c": "button", "v": 1, "id": f"button:{n}", "data": {"label": label, "action": action}, "fallback": label}


def chips(n: int = 1) -> dict:
    return {"c": "choice_chips", "v": 1, "id": f"choice_chips:{n}",
            "data": {"prompt": "How did it feel?", "options": [{"id": "o1", "label": "Easy"}, {"id": "o2", "label": "Hard"}]},
            "fallback": "How did it feel? Easy / Hard"}


def chart2(n: int = 0, title: str = "Minutes") -> dict:
    return {"c": "chart", "v": 2, "id": f"chart:{n}",
            "data": {"title": title, "style": "bar", "points": [{"x": "Mon", "value": 20}]},
            "fallback": "Minutes: Mon 20" if n == 0 else f"Chart {n}"}


def S(root) -> dict:
    return {"surface": 1, "root": root}


def stack(*children, **kw) -> dict:
    return {"layout": "stack", **kw, "children": list(children)}


def T(text: str) -> dict:
    return {"text": text}


DECL = {"components": {"button": 1, "choice_chips": 1}, "actions": []}
DECL_ACT = {"components": {"button": 1, "choice_chips": 1}, "actions": ["send_vote"]}
DECL4 = {"components": {"button": 1, "choice_chips": 1, "slider": 1, "picker": 1, "checklist": 1}, "actions": []}


def sized_chart(nbytes: int) -> dict:
    """A chart version 2 item whose canonical JSON is exactly `nbytes` bytes (the MAX_ITEM_BYTES boundary, L3)."""
    item = chart2(9, "")
    item["data"]["title"] = "x" * (nbytes - len(surface.canonical(item)))
    assert len(surface.canonical(item)) == nbytes
    return item


DECL_CHART = {"components": {"chart": 2}, "actions": []}


def chain(n: int) -> list:
    """An A2UI Column chain n deep (flat JSON: depth comes from ids), ending in a Text."""
    comps = [(("root" if i == 0 else f"c{i}"), COL(f"c{i + 1}" if i + 1 < n else "t")) for i in range(n)]
    return comps + [("t", TXT("bottom"))]


def deep(n: int) -> dict:
    node = T("leaf")
    for _ in range(n):
        node = stack(node)
    return node


def a2(components: list, root: str = "root", sid: str = "s1", extra: list | None = None) -> list:
    msgs = [{"surfaceUpdate": {"surfaceId": sid, "components": [{"id": i, "component": c} for i, c in components]}},
            {"beginRendering": {"surfaceId": sid, "root": root}}]
    return msgs + (extra or [])


def lit(s: str) -> dict:
    return {"literalString": s}


COL = lambda *ids: {"Column": {"children": {"explicitList": list(ids)}}}  # noqa: E731
ROW = lambda *ids: {"Row": {"children": {"explicitList": list(ids)}}}  # noqa: E731
TXT = lambda s: {"Text": {"text": lit(s)}}  # noqa: E731
BTN = lambda child, name: {"Button": {"child": child, "action": {"name": name}}}  # noqa: E731
MC = lambda *labels: {"MultipleChoice": {"options": [{"label": lit(x), "value": x.lower()} for x in labels],  # noqa: E731
                                         "maxAllowedSelections": 1}}

# (name, kind, input, catalogue_rev, declared, ok, rules, fallback_text, why)
class Big:
    """An input with long strings written as {pointer, text, times} (`expand`)."""
    def __init__(self, inp, *expand):
        self.inp, self.expand = inp, [{"pointer": p, "text": t, "times": n} for p, t, n in expand]


def expanded(inp, expand: list) -> object:
    inp = copy.deepcopy(inp)
    for e in expand:
        tokens = [t.replace("~1", "/").replace("~0", "~") for t in e["pointer"].split("/")[1:]]
        node = inp
        for t in tokens[:-1]:
            node = node[int(t)] if isinstance(node, list) else node[t]
        last = tokens[-1]
        node[int(last) if isinstance(node, list) else last] = e["text"] * e["times"]
    return inp


# --- Catalogue revision 5 (schema revision 3, plan 20261219-2126 phase 17; review 2026-12-20): a card shows exactly
# what its package declares. `declared` gains `media` ({id: media_card data}), `experiences`
# (tools.challenges.experiences), `session_types` (tools.booking.session_types), `lessons` ({id: {title, body_md?,
# file?}} of content.course) and `modules` ([{title, lessons: [ids]}]), as surface.declared_of builds them; a missing
# key means none.
DOC, IMG, VID = "d" * 64, "a" * 64, "b" * 64


def _media(id_: str, kind: str, title: str) -> dict:
    return {"media": id_, "kind": kind, "title": title, "rights": "Example Creator, own"}


BODY = "Breathe in for **four** counts."
DECL5 = {"components": {"slot_picker": 1, "lesson": 1, "doc_viewer": 1, "course_outline": 1, "challenge": 2},
         "actions": [],
         "media": {DOC: _media(DOC, "document", "Workbook"), IMG: _media(IMG, "image", "Plank form"),
                   VID: _media(VID, "video", "Demo")},
         "experiences": ["beelabs.daily-walk"],
         "session_types": ["call-30"],
         "lessons": {"breathing": {"title": "Breathing", "body_md": BODY, "file": DOC},
                     "posture": {"title": "Posture", "file": VID}},
         "modules": [{"title": "Basics", "lessons": ["breathing", "posture"]}]}


def item5(c: str, data: dict, fallback: str, v: int = 1) -> dict:
    return {"c": c, "v": v, "id": f"{c}:1", "data": data, "fallback": fallback}


def lesson5(fb: str = "Breathing: " + BODY, **changes) -> dict:
    data = {"title": "Breathing", "lesson": "breathing", "body_md": BODY}
    for k, v in changes.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    return S(stack(item5("lesson", data, fb)))


def outline5(modules, fb: str = "Calm basics: Basics") -> dict:
    return S(stack(item5("course_outline", {"title": "Calm basics", "modules": modules}, fb)))


SLOT = item5("slot_picker", {"title": "Coaching call", "session_type": "call-30", "days": 7}, "Coaching call: book in the app")
CH2 = {"title": "Walk week", "start": "2026-12-21", "end": "2026-12-27", "goal": "Walk 10 minutes", "joined": False,
       "experience": "beelabs.daily-walk"}
CH2_FB = "Walk week, 2026-12-21 to 2026-12-27: Walk 10 minutes"
LESSON_FB = "Breathing: " + BODY
MODS = [{"title": "Basics", "lessons": [{"id": "breathing", "title": "Breathing"}, {"id": "posture", "title": "Posture"}]}]
REV5_CASES = [
    ("rev5-slot-picker", "surface", S(stack(SLOT)), 5, DECL5, True, [], "Coaching call: book in the app",
     "SNX-16: the item names a session type and a window; the app draws the slots"),
    ("rev5-slot-picker-rev-4", "surface", S(stack(SLOT)), 4, DECL5, False, ["SUI-06.version"],
     "Coaching call: book in the app", "an older catalogue gets the fallback"),
    ("rev5-slot-picker-15-days", "surface", S(stack(item5("slot_picker", {**SLOT["data"], "days": 15}, "a"))), 5, DECL5,
     False, ["SNX-19.data"], "a", "at most 14 days"),
    ("rev5-slot-picker-with-a-time", "surface",
     S(stack(item5("slot_picker", {**SLOT["data"], "start": "2026-12-21T09:00"}, "a"))), 5, DECL5, False,
     ["SNX-19.data"], "a", "never a model-made time"),
    ("rev5-slot-picker-not-declared", "surface", S(stack(SLOT)), 5, {**DECL5, "components": {"lesson": 1}}, False,
     ["SUI-01.cards"], "Coaching call: book in the app", "only a declared component"),
    ("rev5-slot-picker-unknown-session-type", "surface",
     S(stack(item5("slot_picker", {**SLOT["data"], "session_type": "call-60"}, "a"))), 5, DECL5, False,
     ["SNX-16.tool"], "a", "one of the package's tools.booking.session_types"),
    ("rev5-slot-picker-title-link", "surface",
     S(stack(item5("slot_picker", {**SLOT["data"], "title": "Book at example.com"}, "a"))), 5, DECL5, False,
     ["SUI-01.text"], "a", "the free title passes the text rules"),
    ("rev5-challenge-v2", "surface", S(stack(item5("challenge", CH2, CH2_FB, 2))), 5, DECL5, True, [], CH2_FB,
     "STL-08: the card opens one of the package's experiences"),
    ("rev5-challenge-v2-other-experience", "surface",
     S(stack(item5("challenge", {**CH2, "experience": "someone.else"}, CH2_FB, 2))), 5, DECL5, False, ["STL-08.link"],
     CH2_FB, "never another creator's experience"),
    ("rev5-challenge-v2-no-experiences-declared", "surface", S(stack(item5("challenge", CH2, CH2_FB, 2))), 5,
     {k: v for k, v in DECL5.items() if k != "experiences"}, False, ["STL-08.link"], CH2_FB, "a missing key is none"),
    ("rev5-challenge-v2-without-experience", "surface",
     S(stack(item5("challenge", {k: v for k, v in CH2.items() if k != "experience"}, CH2_FB, 2))), 5, DECL5, False,
     ["SNX-19.data"], CH2_FB, "version 2 requires experience"),
    ("rev5-challenge-v2-declared-v1", "surface", S(stack(item5("challenge", CH2, CH2_FB, 2))), 5,
     {**DECL5, "components": {"challenge": 1}}, False, ["SUI-01.cards"], CH2_FB, "declared version 1 shows version 1 only"),
    ("rev5-challenge-v2-end-before-start", "surface",
     S(stack(item5("challenge", {**CH2, "end": "2026-12-20"}, CH2_FB, 2))), 5, DECL5, False, ["SNX-19.data"], CH2_FB,
     "the revision 4 date rules hold for version 2"),
    ("rev5-doc-viewer", "surface", S(stack(item5("doc_viewer", {"file": DOC, "title": "Workbook", "page": 3},
                                                 "Workbook (open in the app)"))), 5, DECL5, True, [],
     "Workbook (open in the app)", "SNX-13"),
    ("rev5-doc-viewer-other-title", "surface", S(stack(item5("doc_viewer", {"file": DOC, "title": "Free guide"}, "X"))),
     5, DECL5, False, ["SNX-13.files"], "X", "the document's own title"),
    ("rev5-doc-viewer-image", "surface", S(stack(item5("doc_viewer", {"file": IMG, "title": "Plank form"}, "Plank form"))),
     5, DECL5, False, ["SNX-13.files"], "Plank form", "a doc_viewer opens a document"),
    ("rev5-doc-viewer-unknown-file", "surface", S(stack(item5("doc_viewer", {"file": "e" * 64, "title": "X"}, "X"))), 5,
     DECL5, False, ["SNX-13.files"], "X", "only the package's own documents"),
    ("rev5-doc-viewer-page-0", "surface", S(stack(item5("doc_viewer", {"file": DOC, "title": "X", "page": 0}, "X"))), 5,
     DECL5, False, ["SNX-19.data"], "X", "pages start at 1"),
    ("rev5-lesson", "surface", lesson5(media=IMG, source={"file": DOC, "page": 2}), 5, DECL5, True, [], LESSON_FB,
     "STL-10: the package's text, an image and a page of the lesson's document"),
    ("rev5-lesson-file-only-minute-of-video", "surface",
     lesson5("Posture", title="Posture", lesson="posture", body_md=None, source={"file": VID, "minute": 4}), 5, DECL5,
     True, [], "Posture", "a file-only lesson has no body_md; a minute of its video"),
    ("rev5-lesson-without-id", "surface", S(stack(item5("lesson", {"title": "Breathing", "body_md": BODY}, LESSON_FB))),
     5, DECL5, False, ["SNX-19.data"], LESSON_FB, "the lesson id is required"),
    ("rev5-lesson-unknown-id", "surface", lesson5(lesson="extra"), 5, DECL5, False, ["STL-10.course"], LESSON_FB,
     "one of the package's lessons"),
    ("rev5-lesson-other-title", "surface", lesson5("Breathe", title="Breathe"), 5, DECL5, False, ["STL-10.course"],
     "Breathe", "the package's title exactly"),
    ("rev5-lesson-other-body", "surface", lesson5(body_md="Breathe in for five counts."), 5, DECL5, False,
     ["STL-10.course"], LESSON_FB, "the package's body_md exactly (no model-made lesson text)"),
    ("rev5-lesson-cut-body", "surface", lesson5(body_md="Breathe in"), 5, DECL5, False, ["STL-10.course"], LESSON_FB,
     "equality, never a prefix"),
    ("rev5-lesson-body-left-out", "surface", lesson5("Breathing", body_md=None), 5, DECL5, False, ["STL-10.course"],
     "Breathing", "a body the package has is shown"),
    ("rev5-lesson-body-added", "surface", lesson5("Posture", title="Posture", lesson="posture", body_md="Sit tall."), 5,
     DECL5, False, ["STL-10.course"], "Posture", "no body where the package has none"),
    ("rev5-lesson-body-over-3500-bytes", "surface", lesson5(body_md="\u1ec7" * 1167), 5, DECL5, False, ["SNX-19.data"],
     LESSON_FB, "the byte cap holds on the card too"),
    ("rev5-lesson-markdown-link", "surface", lesson5("Breathing", body_md="Read [this](guide)."), 5, DECL5, False,
     ["STL-10.course"], "Breathing", "a linked body is not the package's (and would fail SUI-01.text)"),
    ("rev5-lesson-source-other-file", "surface", lesson5(source={"file": VID, "minute": 1}), 5, DECL5, False,
     ["STL-10.course"], LESSON_FB, "the source is the lesson's own file"),
    ("rev5-lesson-page-of-video", "surface",
     lesson5("Posture", title="Posture", lesson="posture", body_md=None, source={"file": VID, "page": 2}), 5, DECL5,
     False, ["SNX-05.media"], "Posture", "a page is of a document"),
    ("rev5-lesson-minute-of-document", "surface", lesson5(source={"file": DOC, "minute": 2}), 5, DECL5, False,
     ["SNX-05.media"], LESSON_FB, "a minute is of a video or audio item"),
    ("rev5-lesson-page-and-minute", "surface", lesson5(source={"file": DOC, "page": 1, "minute": 1}), 5, DECL5, False,
     ["SNX-19.data"], LESSON_FB, "a page or a minute, not both"),
    ("rev5-lesson-media-is-a-document", "surface", lesson5(media=DOC), 5, DECL5, False, ["SNX-05.media"], LESSON_FB,
     "a lesson shows an image, video or audio item"),
    ("rev5-lesson-unknown-media", "surface", lesson5(media="e" * 64), 5, DECL5, False, ["SNX-05.media"], LESSON_FB,
     "only the package's media"),
    ("rev5-course-outline", "surface", outline5(MODS), 5, DECL5, True, [], "Calm basics: Basics", "STL-10"),
    ("rev5-course-outline-unknown-lesson", "surface", outline5([{"title": "Basics", "lessons": [
        {"id": "breathing", "title": "Breathing"}, {"id": "x", "title": "X"}]}]), 5, DECL5, False, ["STL-10.course"],
     "Calm basics: Basics", "only the package's lessons"),
    ("rev5-course-outline-other-module-title", "surface", outline5([{**MODS[0], "title": "Start here"}]), 5, DECL5, False,
     ["STL-10.course"], "Calm basics: Basics", "the package's module titles"),
    ("rev5-course-outline-other-lesson-title", "surface", outline5([{"title": "Basics", "lessons": [
        {"id": "breathing", "title": "Breathe"}, {"id": "posture", "title": "Posture"}]}]), 5, DECL5, False,
     ["STL-10.course"], "Calm basics: Basics", "the package's lesson titles"),
    ("rev5-course-outline-reordered", "surface", outline5([{"title": "Basics", "lessons": list(reversed(MODS[0]["lessons"]))}]),
     5, DECL5, False, ["STL-10.course"], "Calm basics: Basics", "the package's order"),
    ("rev5-course-outline-lesson-left-out", "surface", outline5([{"title": "Basics", "lessons": MODS[0]["lessons"][:1]}]),
     5, DECL5, False, ["STL-10.course"], "Calm basics: Basics", "the whole structure, nothing left out"),
    ("rev5-course-outline-extra-module", "surface", outline5(MODS + [{"title": "More", "lessons": [
        {"id": "x", "title": "X"}]}]), 5, DECL5, False, ["STL-10.course"], "Calm basics: Basics", "no module added"),
    ("rev5-course-outline-duplicate-lesson", "surface",
     S(stack(item5("course_outline", {"title": "C", "modules": [
         {"title": "A", "lessons": [{"id": "breathing", "title": "Breathing"}]},
         {"title": "B", "lessons": [{"id": "breathing", "title": "Breathing"}]}]}, "C: A, B"))), 5, DECL5, False,
     ["SNX-19.data"], "C: A, B", "lesson ids are unique in an outline"),
    # Review 2026-12-20: bidi embeddings, overrides and isolates are refused in every surface string (SUI-01.text).
    ("bidi-override-in-text", "surface", S(stack(T("ok"), T("abc\u202edef"))), 1, DECL, False, ["SUI-01.text"], "ok",
     "U+202E reorders what a person reads"),
    ("bidi-isolate-in-item", "surface", S(stack(btn("Go\u2066"))), 2, DECL, False, ["SUI-01.text"], "",
     "U+2066 in an item"),
    ("bidi-rlm-allowed", "surface", S(stack(T("abc\u200fdef"))), 1, DECL, True, [], "abc\u200fdef",
     "RLM stays allowed for right-to-left text"),
]

CASES = [
    # --- surface: valid shapes
    ("flat-stack", "surface", S(stack(btn())), 2, DECL, True, [], "Next", "today's flat list is one stack"),
    ("text-only", "surface", S(stack(T("Well done today."))), 1, DECL, True, [], "Well done today.", "a text leaf"),
    ("root-is-an-item", "surface", S(btn()), 2, DECL, True, [], "Next", "a root may be a single item"),
    ("root-is-text", "surface", S(T("Hello")), 1, DECL, True, [], "Hello", "a root may be text"),
    ("section-with-title", "surface", S({"layout": "section", "title": "Today", "children": [T("Rest day"), btn()]}), 2,
     DECL, True, [], "Rest day\nNext", "a titled section"),
    ("grid-2", "surface", S({"layout": "grid", "columns": 2, "children": [btn("Yes", n=1), btn("No", n=2)]}), 2, DECL, True,
     [], "Yes\nNo", "a grid of two"),
    ("grid-default-columns", "surface", S({"layout": "grid", "children": [T("a")]}), 1, DECL, True, [], "a",
     "columns default to 1"),
    ("tabs-two", "surface", S({"layout": "tabs", "children": [
        {"layout": "section", "title": "Plan", "children": [T("Week 1")]},
        {"layout": "section", "title": "Log", "children": [btn()]}]}), 2, DECL, True, [], "Week 1\nNext", "two tabs"),
    ("depth-4", "surface", S(deep(4)), 1, DECL, True, [], "leaf", "four layouts deep is the limit"),
    ("chips-and-button", "surface", S(stack(chips(), btn())), 2, DECL, True, [],
     "How did it feel? Easy / Hard\nNext", "two items"),
    ("eight-items", "surface", S(stack(*[btn(f"B{i}", n=i) for i in range(1, 9)])), 2, DECL, True, [],
     "\n".join(f"B{i}" for i in range(1, 9)), "eight items is the limit"),
    ("button-today", "surface", S(stack(btn("Open today", "today"))), 2, DECL, True, [], "Open today", "a built-in action"),
    ("text-280", "surface", S(T("y" * 280)), 1, DECL, True, [], "y" * 280, "text up to 280 characters"),
    ("chart-v2-at-rev-3", "surface", S(stack(chart2())), 3, {"components": {"chart": 2}, "actions": []}, True, [],
     "Minutes: Mon 20", "a revision 3 component at catalogue 3"),
    # --- surface: envelope
    ("not-an-object", "surface", ["stack"], 1, DECL, False, ["SUI-01.surface"], "", "a surface is an object"),
    ("wrong-version", "surface", {"surface": 2, "root": T("x")}, 1, DECL, False, ["SUI-01.surface"], "", "surface 1 only"),
    ("extra-envelope-field", "surface", {"surface": 1, "root": T("x"), "theme": "dark"}, 1, DECL, False, ["SUI-01.surface"],
     "", "exactly surface and root"),
    ("node-not-object", "surface", S(stack("hello", T("kept"))), 1, DECL, False, ["SUI-01.surface"], "kept",
     "a bad node is dropped, the rest kept"),
    # --- surface: review 2026-12-19 (H4, L1)
    ("item-c-is-a-list", "surface", S(stack(T("a"), {"c": ["button"], "v": 1, "id": "x", "data": {}, "fallback": "f"})), 2,
     DECL, False, ["SUI-01.surface"], "a\nf", "a list as c is refused, never hashed"),
    ("item-v-is-an-object", "surface", S(stack(T("a"), {"c": "button", "v": {"n": 1}, "id": "x", "data": {}, "fallback": "f"})),
     2, DECL, False, ["SUI-01.surface"], "a\nf", "an object as v is refused"),
    ("item-v-is-true", "surface", S(stack(T("a"), {**btn(), "v": True})), 2, DECL, False, ["SUI-01.surface"], "a\nNext",
     "true is not version 1"),
    ("columns-true", "surface", S({"layout": "grid", "columns": True, "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "true is not 1 column"),
    ("deep-40", "surface", S(stack(T("top"), deep(40))), 1, DECL, False, ["SUI-01.caps"], "top",
     "a 40-deep branch is cut at depth 5 and its leaves are not looked for further down"),
    ("fan-out-60", "surface", S(stack(*[T(f"line {i}") for i in range(60)])), 1, DECL, False, ["SUI-01.caps", "SUI-01.caps"],
     "\n".join(f"line {i}" for i in range(39)), "40 children read, then the node cap"),
    ("refusal-cap", "surface", S(stack(*([7] * 40))), 1, DECL, False, ["SUI-01.surface"] * 32 + ["SUI-01.caps"], "",
     "32 refusals are listed, then one line"),
    ("item-4096-bytes", "surface", S(stack(sized_chart(4096))), 3, DECL_CHART, True, [], "Chart 9",
     "an item of exactly 4096 bytes of canonical JSON is kept (the crate measures CBOR: see the port notes)"),
    ("item-4097-bytes", "surface", S(stack(sized_chart(4097))), 3, DECL_CHART, False, ["SUI-01.caps"], "Chart 9",
     "one byte more is replaced by its fallback"),
    # --- surface: layouts
    ("unknown-layout", "surface", S({"layout": "carousel", "children": [T("a"), T("b")]}), 1, DECL, False,
     ["SUI-01.surface"], "a\nb", "replaced by its leaves' text"),
    ("empty-children", "surface", S(stack(T("a"), {"layout": "stack", "children": []})), 1, DECL, False,
     ["SUI-01.surface"], "a", "children is non-empty"),
    ("layout-extra-field", "surface", S({"layout": "stack", "style": "bold", "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "no styling fields"),
    ("grid-4-columns", "surface", S({"layout": "grid", "columns": 4, "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "columns 1 to 3"),
    ("columns-on-stack", "surface", S({"layout": "stack", "columns": 2, "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "columns only on a grid"),
    ("six-tabs", "surface", S({"layout": "tabs", "children": [
        {"layout": "section", "title": f"T{i}", "children": [T(f"t{i}")]} for i in range(6)]}), 1, DECL, False,
     ["SUI-01.caps"], "\n".join(f"t{i}" for i in range(6)), "at most 5 tabs"),
    ("tab-not-a-section", "surface", S({"layout": "tabs", "children": [stack(T("a"))]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "each tab is a titled section"),
    ("tab-section-no-title", "surface", S({"layout": "tabs", "children": [{"layout": "section", "children": [T("a")]}]}), 1,
     DECL, False, ["SUI-01.surface"], "a", "each tab has a title"),
    ("depth-5", "surface", S(deep(5)), 1, DECL, False, ["SUI-01.caps"], "leaf", "five layouts deep is too deep"),
    ("title-too-long", "surface", S({"layout": "section", "title": "t" * 81, "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.surface"], "a", "titles up to 80"),
    ("title-markup", "surface", S({"layout": "section", "title": "<b>Today</b>", "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.text"], "a", "no markup"),
    ("title-url", "surface", S({"layout": "section", "title": "see www.example.com", "children": [T("a")]}), 1, DECL,
     False, ["SUI-01.text"], "a", "no links"),
    # --- surface: text leaves
    ("text-empty", "surface", S(stack(T(" "), T("b"))), 1, DECL, False, ["SUI-01.surface"], "b", "text is not empty"),
    ("text-281", "surface", S(stack(T("y" * 281), T("b"))), 1, DECL, False, ["SUI-01.surface"], "b", "text up to 280"),
    ("text-url", "surface", S(stack(T("go to https://x.example"), T("b"))), 1, DECL, False, ["SUI-01.text"], "b",
     "no links in text"),
    ("text-html", "surface", S(stack(T("<script>x</script>"), T("b"))), 1, DECL, False, ["SUI-01.text"], "b",
     "no markup in text"),
    ("text-entity", "surface", S(stack(T("a &amp; b"), T("c"))), 1, DECL, False, ["SUI-01.text"], "c",
     "no HTML entities"),
    # --- surface: items
    # SUI-01.ids (2026-12-20): unique item ids within one surface (the first kept wins), never the prefix "surface:".
    ("ids-duplicate", "surface", S(stack(btn("Yes", n=1), btn("No", n=1))), 2, DECL, False, ["SUI-01.ids"], "Yes\nNo",
     "a second item with the same id is replaced by its fallback"),
    ("ids-duplicate-across-layouts", "surface", S(stack({"layout": "section", "title": "A", "children": [btn("Yes")]},
                                                        {"layout": "grid", "children": [chips(), btn("No")]})), 2, DECL,
     False, ["SUI-01.ids"], "Yes\nHow did it feel? Easy / Hard\nNo", "ids are unique in the whole surface, not per layout"),
    ("ids-duplicate-other-component", "surface", S(stack(btn("Yes", n=7), {**chips(), "id": "button:7"})), 2, DECL, False,
     ["SUI-01.ids"], "Yes\nHow did it feel? Easy / Hard", "the same id on another component"),
    ("ids-first-refused-frees-id", "surface", S(stack({**btn("www.example.com"), "fallback": "Link"}, btn("No"))), 2,
     DECL, False, ["SUI-01.text"], "Link\nNo", "an item refused for another rule keeps no id"),
    ("ids-reserved-prefix", "surface", S(stack({**btn(), "id": "surface:root"})), 2, DECL, False, ["SUI-01.ids"], "Next",
     "the prefix surface: is reserved"),
    ("ids-reserved-prefix-alone", "surface", S(stack({**btn(), "id": "surface:"}, btn("No", n=2))), 2, DECL, False,
     ["SUI-01.ids"], "Next\nNo", "the bare prefix is reserved too"),
    ("ids-prefix-case-and-middle", "surface", S(stack({**btn(), "id": "Surface:1"}, {**btn("No"), "id": "my-surface:1"})),
     2, DECL, True, [], "Next\nNo", "only a lowercase id that starts with surface: is reserved"),
    ("ids-duplicate-after-cap", "surface", S(stack(*[btn(f"B{i}", n=i) for i in range(1, 9)], btn("B9", n=9),
                                                   btn("B10", n=9))), 2, DECL, False, ["SUI-01.caps", "SUI-01.caps"],
     "\n".join(f"B{i}" for i in range(1, 11)), "an item over the item cap keeps no id, so its twin is only over the cap"),
    ("unknown-component", "surface", S(stack({"c": "map", "v": 1, "id": "m", "data": {}, "fallback": "A map"})), 4, DECL,
     False, ["SUI-02.not_in_catalogue"], "A map", "the catalogue is the allow-list; the fallback is kept"),
    ("unknown-version", "surface", S(stack({**btn(), "v": 9})), 4, DECL, False, ["SUI-02.not_in_catalogue"], "Next",
     "an unknown version"),
    ("version-above-rev", "surface", S(stack(chart2())), 2, {"components": {"chart": 2}, "actions": []}, False,
     ["SUI-06.version"], "Minutes: Mon 20", "chart v2 needs catalogue 3"),
    ("button-at-rev-1", "surface", S(stack(btn())), 1, DECL, False, ["SUI-06.version"], "Next", "button is revision 2"),
    ("not-declared", "surface", S(stack(btn())), 2, {"components": {"choice_chips": 1}, "actions": []}, False,
     ["SUI-01.cards"], "Next", "the package does not declare button"),
    ("bad-data", "surface", S(stack({**btn(), "data": {"label": "Next"}})), 2, DECL, False, ["SNX-19.data"], "Next",
     "data against the component schema"),
    ("bad-envelope", "surface", S(stack({"c": "button", "v": 1, "data": {"label": "x", "action": "reply"}, "fallback": "x"})),
     2, DECL, False, ["SNX-19.data"], "x", "an item needs an id"),
    ("undeclared-action", "surface", S(stack({**btn(), "data": {"label": "Vote", "action": "send_vote"}, "fallback": "Vote"})),
     2, DECL, False, ["SNX-19.data"], "Vote", "button v1 carries reply or today only (schema)"),
    ("item-url-in-label", "surface", S(stack(btn("www.example.com"))), 2, DECL, False, ["SUI-01.text"], "",
     "no links; the fallback is not clean either, so nothing is kept"),
    ("item-markup-fallback", "surface", S(stack({**btn(), "fallback": "<i>Next</i>"}, T("b"))), 2, DECL, False,
     ["SUI-01.text"], "b", "a fallback with markup is dropped"),
    ("nine-items", "surface", S(stack(*[btn(f"B{i}", n=i) for i in range(1, 10)])), 2, DECL, False, ["SUI-01.caps"],
     "\n".join(f"B{i}" for i in range(1, 10)), "the ninth item becomes its fallback text"),
    ("forty-one-nodes", "surface", S(stack(*[T(f"t{i}") for i in range(40)])), 1, DECL, False, ["SUI-01.caps"],
     "\n".join(f"t{i}" for i in range(39)), "40 nodes in all, the stack included"),
    ("over-16k", "surface", S(stack(*[chart2(i, "T" * 3500) for i in range(1, 7)])), 3,
     {"components": {"chart": 2}, "actions": []}, False, ["SUI-01.caps", "SUI-01.caps"],
     "Chart 1\nChart 2\nChart 3\nChart 4", "over 16 KB in all: leaves drop from the end, one refusal each"),
    ("one-bad-of-three", "surface", S(stack(T("a"), {"c": "x", "v": 1, "id": "x", "data": {}, "fallback": "X"}, btn())), 2,
     DECL, False, ["SUI-02.not_in_catalogue"], "a\nX\nNext", "never the whole answer lost"),
    ("nested-bad-layout", "surface", S(stack(T("a"), {"layout": "grid", "columns": 9, "children": [btn(), T("c")]})), 2,
     DECL, False, ["SUI-01.surface"], "a\nNext\nc", "a bad layout's leaves become one text"),
    # --- a2ui
    ("a2ui-text-button", "a2ui", a2([("root", COL("t", "b")), ("t", TXT("Ready?")), ("bl", TXT("Start")),
                                     ("b", BTN("bl", "today"))]), 2, DECL, True, [], "Ready?\nStart", "Column, Text, Button"),
    ("a2ui-row", "a2ui", a2([("root", ROW("y", "n")), ("yl", TXT("Yes")), ("nl", TXT("No")), ("y", BTN("yl", "reply")),
                             ("n", BTN("nl", "reply"))]), 2, DECL, True, [], "Yes\nNo", "Row is a grid"),
    ("a2ui-card", "a2ui", a2([("root", {"Card": {"child": "t"}}), ("t", TXT("Inside"))]), 1, DECL, True, [], "Inside",
     "Card is a section"),
    ("a2ui-tabs", "a2ui", a2([("root", {"Tabs": {"tabItems": [{"title": lit("One"), "child": "a"},
                                                             {"title": lit("Two"), "child": "b"}]}}),
                              ("a", TXT("first")), ("b", TXT("second"))]), 1, DECL, True, [], "first\nsecond", "Tabs"),
    ("a2ui-list", "a2ui", a2([("root", {"List": {"children": {"explicitList": ["a"]}}}), ("a", TXT("item"))]), 1, DECL,
     True, [], "item", "List is a stack"),
    ("a2ui-multiple-choice", "a2ui", a2([("root", COL("q")), ("q", MC("Easy", "Hard"))]), 2, DECL, True, [],
     "Choose one Easy / Hard", "MultipleChoice is choice_chips"),
    ("a2ui-root-leaf", "a2ui", a2([("root", TXT("Only text"))]), 1, DECL, True, [], "Only text", "a leaf root is wrapped"),
    ("a2ui-data-model-ignored", "a2ui", a2([("root", TXT("Hi"))], extra=[{"dataModelUpdate": {"surfaceId": "s1",
                                                                                              "contents": []}}]),
     1, DECL, True, [], "Hi", "the data model is not read"),
    ("a2ui-image", "a2ui", a2([("root", COL("t", "i")), ("t", TXT("Look")), ("i", {"Image": {"url": lit("https://x/y.png")}})]),
     1, DECL, False, ["SUI-02.not_in_catalogue"], "Look", "Image is not in the catalogue"),
    ("a2ui-textfield", "a2ui", a2([("root", COL("f")), ("f", {"TextField": {"label": lit("Your name"), "text": {"path": "/n"}}})]),
     1, DECL, False, ["SUI-02.not_in_catalogue"], "Your name", "TextField is not in the catalogue; its label is kept"),
    ("a2ui-modal", "a2ui", a2([("root", COL("t", "m")), ("t", TXT("a")), ("m", {"Modal": {"entryPointChild": "t"}})]), 1,
     DECL, False, ["SUI-02.not_in_catalogue"], "a", "Modal is not in the catalogue"),
    ("a2ui-path-text", "a2ui", a2([("root", COL("t", "u")), ("t", {"Text": {"text": {"path": "/greeting"}}}),
                                   ("u", TXT("b"))]), 1, DECL, False, ["SUI-02.binding"], "b", "a data-bound text"),
    ("a2ui-template-children", "a2ui", a2([("root", COL("t", "l")), ("t", TXT("a")),
                                           ("l", {"List": {"children": {"template": {"dataBinding": "/items",
                                                                                     "componentId": "t"}}}})]), 1, DECL,
     False, ["SUI-02.binding"], "a", "a template list"),
    ("a2ui-button-other-action", "a2ui", a2([("root", COL("b")), ("bl", TXT("Buy now")), ("b", BTN("bl", "checkout"))]), 2,
     DECL, False, ["SUI-04.undeclared"], "Buy now", "a button starts reply or today only"),
    ("a2ui-button-declared-action", "a2ui", a2([("root", COL("b")), ("bl", TXT("Vote")), ("b", BTN("bl", "send_vote"))]), 2,
     DECL_ACT, False, ["SUI-04.undeclared"], "Vote", "a declared action cannot ride a version 1 button"),
    ("a2ui-unknown-child", "a2ui", a2([("root", COL("t", "missing")), ("t", TXT("a"))]), 1, DECL, False,
     ["SUI-01.surface"], "a", "an unknown id"),
    ("a2ui-cycle", "a2ui", a2([("root", COL("c")), ("c", COL("root", "t")), ("t", TXT("a"))]), 1, DECL, False,
     ["SUI-01.surface"], "a", "a cycle is cut"),
    ("a2ui-two-surfaces", "a2ui", a2([("root", TXT("a"))]) + [{"surfaceUpdate": {"surfaceId": "s2", "components": []}}],
     1, DECL, False, ["SUI-01.surface"], "a", "one surface per answer"),
    ("a2ui-multi-select", "a2ui", a2([("root", COL("t", "q")), ("t", TXT("a")),
                                      ("q", {"MultipleChoice": {"options": [{"label": lit("A"), "value": "a"},
                                                                           {"label": lit("B"), "value": "b"}],
                                                               "maxAllowedSelections": 2}})]), 2, DECL, False,
     ["SUI-02.binding"], "a", "one choice only"),
    ("a2ui-button-not-declared", "a2ui", a2([("root", COL("b")), ("bl", TXT("Go")), ("b", BTN("bl", "reply"))]), 2,
     {"components": {}, "actions": []}, False, ["SUI-01.cards"], "Go", "the package must declare button"),
    ("a2ui-button-rev-1", "a2ui", a2([("root", COL("b")), ("bl", TXT("Go")), ("b", BTN("bl", "reply"))]), 1, DECL, False,
     ["SUI-06.version"], "Go", "an older catalogue gets the fallback"),
    ("a2ui-text-url", "a2ui", a2([("root", COL("t", "u")), ("t", TXT("see https://x.example")), ("u", TXT("b"))]), 1, DECL,
     False, ["SUI-01.text"], "b", "no links"),
    ("a2ui-unknown-message", "a2ui", [{"deleteSurface": {"surfaceId": "s1"}}] + a2([("root", TXT("a"))]), 1, DECL, False,
     ["SUI-02.not_in_catalogue"], "a", "an unknown message is refused, the rest read"),
    ("a2ui-slider", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("How hard was it?")),
                                ("s", {"Slider": {"value": {"path": "/effort"}, "minValue": 1, "maxValue": 10}})]),
     4, DECL4, True, [], "How hard was it?\nChoose a value (1 to 10)", "Slider is slider (revision 4)"),
    ("a2ui-date", "a2ui", a2([("root", COL("p")), ("p", {"DateTimeInput": {"value": {"path": "/d"}, "enableDate": True,
                                                                          "enableTime": False}})]),
     4, DECL4, True, [], "Choose a date", "DateTimeInput with a date is a date picker"),
    ("a2ui-time", "a2ui", a2([("root", COL("p")), ("p", {"DateTimeInput": {"enableDate": False, "enableTime": True}})]),
     4, DECL4, True, [], "Choose a time", "DateTimeInput with a time is a time picker"),
    ("a2ui-date-and-time", "a2ui", a2([("root", COL("t", "p")), ("t", TXT("When?")),
                                       ("p", {"DateTimeInput": {"enableDate": True, "enableTime": True}})]),
     4, DECL4, False, ["SUI-02.not_in_catalogue"], "When?", "a picker is a date or a time, not both"),
    ("a2ui-slider-fraction", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("a")),
                                         ("s", {"Slider": {"minValue": 0, "maxValue": 1.5}})]),
     4, DECL4, False, ["SUI-01.surface"], "a", "slider bounds are whole numbers"),
    ("a2ui-slider-rev-3", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("a")),
                                      ("s", {"Slider": {"minValue": 0, "maxValue": 10}})]),
     3, DECL4, False, ["SUI-06.version"], "a\nChoose a value (0 to 10)", "slider arrives in revision 4"),
    ("a2ui-slider-not-declared", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("a")),
                                             ("s", {"Slider": {"minValue": 0, "maxValue": 10}})]),
     4, DECL, False, ["SUI-01.cards"], "a\nChoose a value (0 to 10)", "a slider the agent did not declare"),
    # --- review 2026-12-19 (H4, L1, L7): no crash, bounded work, checkbox
    ("a2ui-deep-chain-500", "a2ui", a2(chain(500)), 1, DECL, False, ["SUI-01.caps"], "",
     "a 500-deep chain is refused at depth 6, never followed"),
    ("a2ui-fan-out-60", "a2ui", a2([("root", COL(*[f"t{i}" for i in range(60)]))] + [(f"t{i}", TXT(f"line {i}")) for i in range(60)]),
     1, DECL, False, ["SUI-01.caps", "SUI-01.caps"], "\n".join(f"line {i}" for i in range(39)),
     "40 children read, then the node cap"),
    ("a2ui-slider-1e300", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("a")), ("s", {"Slider": {"minValue": 0, "maxValue": 1e300}})]),
     4, DECL4, False, ["SUI-01.surface"], "a", "a huge bound is refused, not converted"),
    ("a2ui-slider-1e20-int", "a2ui", a2([("root", COL("t", "s")), ("t", TXT("a")), ("s", {"Slider": {"minValue": 0, "maxValue": 10 ** 20}})]),
     4, DECL4, False, ["SUI-01.surface"], "a", "an integer bound past 100000"),
    ("a2ui-checkbox", "a2ui", a2([("root", COL("k")), ("k", {"CheckBox": {"label": lit("Stretch for 5 minutes"),
                                                                          "value": {"literalBoolean": True}}})]),
     4, DECL4, True, [], "Stretch for 5 minutes: 1 of 1 done", "CheckBox is a one-line checklist"),
    ("a2ui-checkbox-bound", "a2ui", a2([("root", COL("k")), ("k", {"CheckBox": {"label": lit("Drink water"),
                                                                                "value": {"path": "/done"}}})]),
     4, DECL4, True, [], "Drink water: 0 of 1 done", "a bound value starts not done"),
    ("a2ui-checkbox-rev-3", "a2ui", a2([("root", COL("t", "k")), ("t", TXT("a")),
                                       ("k", {"CheckBox": {"label": lit("Drink water")}})]),
     3, DECL4, False, ["SUI-06.version"], "a\nDrink water: 0 of 1 done", "checklist arrives in revision 4"),
    ("a2ui-nothing", "a2ui", [], 1, DECL, False, ["SUI-01.surface"], "", "nothing to draw"),
    ("a2ui-not-a-list", "a2ui", {"surfaceUpdate": {}}, 1, DECL, False, ["SUI-01.surface"], "", "messages is a list"),
    # --- EIF-B review 2026-12-20, H1: links and markup behind marks and format characters (both rules.views)
    *[(f"link-behind-mark-{i}", "surface", S(stack(T("ok"), T(t))), 1, DECL, False, ["SUI-01.text"], "ok", why)
      for i, (t, why) in enumerate([
          ("x\u0301mailto:a@b.c", "a scheme after a combining mark (spaced view)"),
          ("x\u0301javascript:alert(1)", "javascript: after a combining mark"),
          ("see example.c\u00f3m", "an accented TLD is a domain once marks are removed (joined view)"),
          ("caf\u00e9.com", "an accented label is still a domain"),
          ("\u0301example.com", "a domain after a lone mark"),
          ("e\u0301\ufe0fhttp://evil.com", "a scheme after a mark and VS16"),
          ("\u00e1https://x", "a scheme glued to an accented letter"),
          ("\u00e1www.evil.com", "www after an accented letter"),
          ("x\u094dhttps://x", "after a Devanagari virama (Mn)"),
          ("x\u20e3https://x", "after a combining keycap (Me)"),
          ("x\u200dhttps://x", "after a ZWJ (Cf)"),
          ("<\u0301script>", "markup behind a mark"),
          ("[a]\u200c(b)", "a Markdown link behind a ZWNJ"),
      ], 1)],
    ("mark-text-clean", "surface", S(stack(T("Vi\u1ec7t Nam \u0928\u092e\u0938\u094d\u0924\u0947 \u2764\ufe0f"))), 1, DECL,
     True, [], "Vi\u1ec7t Nam \u0928\u092e\u0938\u094d\u0924\u0947 \u2764\ufe0f", "marks alone are not links"),
    ("metadata-colon-clean", "surface", S(T("metadata: kept")), 1, DECL, True, [], "metadata: kept",
     "a scheme word inside a longer word is not a scheme"),
    # --- M1: U+001C..U+001F (and every other control but TAB, LF, CR) are refused in every surface string
    ("control-1f-in-markup", "surface", S(stack(T("ok"), T("<\x1fscript>"))), 1, DECL, False, ["SUI-01.text"], "ok",
     "U+001F is a control, never white space"),
    ("control-1f-only", "surface", S(stack(T("ok"), T("\x1f"))), 1, DECL, False, ["SUI-01.text"], "ok",
     "a text of U+001F only is refused as a control, not as blank"),
    ("control-1c-in-title", "surface", S({"layout": "section", "title": "Plan\x1c", "children": [T("a")]}), 1, DECL, False,
     ["SUI-01.text"], "a", "controls in a title"),
    ("control-in-item", "surface", S(stack(btn("Go\x1e"))), 2, DECL, False, ["SUI-01.text"], "", "controls in an item"),
    ("whitespace-only-text", "surface", S(stack(T("ok"), T("\u3000\u00a0 "))), 1, DECL, False, ["SUI-01.surface"], "ok",
     "Unicode White_Space only is blank"),
    # --- H2: the cost cap
    ("input-over-64k", "surface", Big(S(stack(btn("x"))), ("/root/children/0/fallback", "[", 500000)), 2, DECL, False,
     ["SUI-01.caps"], "", "an input over MAX_INPUT_BYTES is refused whole, before any pattern runs"),
    ("fallback-cut-before-tests", "surface", Big(S(stack({"c": "nope", "v": 1, "id": "n", "data": {}, "fallback": ""})),
                                                  ("/root/children/0/fallback", "[", 60000)), 2, DECL, False,
     ["SUI-02.not_in_catalogue"], "[" * 280, "a replacement text is trimmed and cut to 280 before the link tests"),
    ("fallbacks-joined-cap", "surface", S({"layout": "stack", "bad": 1, "children": [
        stack(*[T(f"{i:02d}") for i in range(1, 31)]), stack(*[T(f"{i:02d}") for i in range(31, 61)])]}), 1, DECL, False,
     ["SUI-01.surface"], "\n".join(f"{i:02d}" for i in range(1, 41)), "at most 40 leaf fallbacks are joined"),
    ("a2ui-input-over-64k", "a2ui", Big(a2([("root", COL("t")), ("t", TXT("x"))]), ("/0/surfaceUpdate/components/1/component/Text/text/literalString", "[", 70000)),
     1, DECL, False, ["SUI-01.caps"], "", "the a2ui input cap"),
    # --- L3: no crash on odd shapes
    ("a2ui-button-child-is-a-list", "a2ui", a2([("root", COL("t", "b")), ("t", TXT("a")),
                                                ("b", {"Button": {"child": ["x"], "action": {"name": "reply"}}})]),
     2, DECL, False, ["SUI-02.binding"], "a", "an unhashable Button.child is refused, never hashed"),
    ("item-c-very-long", "surface", S(stack(T("a"), {"c": "a" * 5000, "v": 1, "id": "x", "data": {}, "fallback": "f"})), 2,
     DECL, False, ["SUI-02.not_in_catalogue"], "a\nf", "a long component name never becomes a file name"),
    ("declared-version-not-a-number", "surface", S(stack(T("a"), btn())), 2,
     {"components": {"button": "1", "choice_chips": 1}, "actions": []}, False, ["SUI-01.cards"], "a\nNext",
     "a declared version that is not a whole number declares nothing"),
] + REV5_CASES


def run(kind: str, inp, rev: int, declared: dict) -> dict:
    inp = copy.deepcopy(inp)
    return surface.check(inp, rev, declared) if kind == "surface" else a2ui.to_surface(inp, rev, declared)


def cases() -> list[dict]:
    out, names = [], set()
    for name, kind, inp, rev, decl, ok, want_rules, fb, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate surface vector {name}")
        names.add(name)
        expand = []
        if isinstance(inp, Big):
            inp, expand = inp.inp, inp.expand
        got = run(kind, expanded(inp, expand), rev, decl)
        rules = [r["rule"] for r in got["refusals"]]
        if (got["ok"], rules, got["fallback_text"]) != (ok, want_rules, fb):
            raise AssertionError(f"surface vector {name}: code gives {(got['ok'], rules, got['fallback_text'])!r}, "
                                 f"the vector says {(ok, want_rules, fb)!r}")
        case = {"name": name, "kind": kind, "input": inp, "catalogue_rev": rev, "declared": decl,
                "expect": {"ok": ok, "rules": want_rules, "fallback_text": fb, "surface": got["surface"]}, "why": why}
        if expand:
            case["expand"] = expand
        out.append(case)
    return out
