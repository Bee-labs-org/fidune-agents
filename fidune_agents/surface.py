"""The surface: a tree of layout nodes whose leaves are catalogue items (W2-05, plan 20261219-2126 phase 09;
BRD-STU SUI-01..04, SUI-06). The Python reference; the Rust crate (`enclave/studio-package` surface.rs) ports it and
the app calls the crate (no Swift copy). Spec: spec/surface.md. Vectors: spec/vectors/surface-v1.json.

    {"surface": 1, "root": <node>}
    node = {"layout": "stack" | "grid" | "section" | "tabs", "title"?: str, "columns"?: 1..3, "children": [node, ...]}
         | a catalogue item {c, v, id, data, fallback}                (spec/components/ui-item.schema.json)
         | {"text": str}                                              (plain text, every app draws it)

`check(surface, catalogue_rev, declared)` never loses the whole answer: a node that breaks a rule is replaced by a
text leaf holding its fallback (an item's `fallback`; a layout node's leaf fallbacks joined by newlines), or dropped
when there is no clean text, and each replacement is listed in `refusals`.
"""

from __future__ import annotations

import re

from . import canonical as _canonical, rules

FORMAT = 1
LAYOUTS = ("stack", "grid", "section", "tabs")
MAX_DEPTH = 4            # layout nodes on the way from the root to a leaf, the root included
MAX_NODES = 40           # layout nodes and leaves in all
MAX_ITEMS = 8            # catalogue items (ui.rs MAX_ITEMS)
MAX_ITEM_BYTES = 4096    # canonical JSON of one item (the crate measures its CBOR with the same cap)
MAX_UI_BYTES = 16384     # canonical JSON of the checked surface
MAX_TABS = 5
MAX_TITLE = 80
MAX_TEXT = 280
MAX_INPUT_BYTES = 65536  # canonical JSON of the input (a surface, or a2ui messages): above it, refused whole (EIF-B H2)
MAX_FALLBACKS = 40       # leaf fallbacks joined into one replacement text, each cut to MAX_TEXT first (EIF-B H2)
MAX_REFUSALS = 32        # refusals listed; one more line says the rest were dropped (review 2026-12-19, H4)
BUILT_IN_ACTIONS = ("reply", "today", "form_submit")
MARKUP = r"<\s*[a-zA-Z!/]|&[a-zA-Z]+;|&#\d+;|&#[xX][0-9a-fA-F]+;"
# Review 2026-12-19 (M5): any scheme ("mailto:", "tel:", "sms:", "x://"), a Markdown link, a bare domain. Tested on
# both rules.views of the text (EIF-B review 2026-12-20, H1): marks and format characters removed ("cafe\u0301.com",
# "exa\u200bmple.com" are domains) and replaced by a space ("x\u0301mailto:" is a scheme). Word edges are ASCII
# lookarounds, never \b.
LINKS = (r"(?i)(?<![A-Za-z0-9_])(?:mailto|tel|sms|javascript|data|file|blob|intent|fidune):(?=\S)"
         r"|(?<![A-Za-z0-9_])[a-z][a-z0-9+.-]*://"
         r"|\[[^\]\n]*\]\([^)\n]*\)"
         r"|(?<![A-Za-z0-9_])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|ai|co|app|dev|me|info|biz|xyz|ly|gg|tv|uk|us|"
         r"vn|es|de|fr|link|site|online|shop|store|page|club|live|to|cc|ws)(?![A-Za-z0-9_])(?![.-]?[A-Za-z0-9_])")
# C0 controls other than TAB, LF, CR, DEL and C1 are refused in every surface string (EIF-B review 2026-12-20, M1:
# U+001C..U+001F are white space to Python and not to Rust or Swift, so they are refused rather than read either way).
CONTROLS = rules.CONTROL
# Bidi embeddings, overrides and isolates (U+202A..202E, U+2066..2069) are refused in every surface string (review
# 2026-12-20, phase 17): they reorder what a person reads. LRM, RLM and ALM stay allowed (right-to-left text needs them).
BIDI = "[\u202a-\u202e\u2066-\u2069]"


def canonical(value) -> bytes:
    """The bytes the caps measure: canonical JSON (canonical.py, AG-6 / A-S3). NaN or an infinity raises ValueError,
    which too_big() counts as over the cap."""
    return _canonical.encode(value)


def clean_text(s) -> bool:
    """A string a surface may carry (SUI-01.text): no control character (CONTROLS), no bidi embedding, override or
    isolate (BIDI), and no markup, URL or other link in either rules.views of it."""
    if not isinstance(s, str) or re.search(CONTROLS, s) or re.search(BIDI, s):
        return False
    return not any(re.search(MARKUP, t) or re.search(rules.URL, t) or re.search(LINKS, t) for t in rules.views(s))


def _strings(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


def catalogue_since() -> dict:
    """(name, version) -> the catalogue revision it arrived in."""
    from .catalogue import ENTRIES
    return {(n, v): since for n, v, since, _ in ENTRIES}


def declared_of(manifest: dict) -> dict:
    """What a package declares: {components: {name: version}, actions: [names], media: {id: media_card data}} (built-in
    actions are always there); schema revision 3 adds experiences (tools.challenges.experiences), session_types
    (tools.booking.session_types), lessons ({id: {title, body_md?, file?}} of content.course) and modules
    ([{title, lessons: [ids]}] of content.course). A key a caller leaves out means none."""
    comps = (manifest.get("ui", {}) or {}).get("components", {}) or {}
    content = manifest.get("content", {}) or {}
    tools = manifest.get("tools", {}) or {}
    course = content.get("course") or {}
    from .kit import media_card_data
    return {"components": {k: v["version"] for k, v in comps.items()},
            "actions": sorted({a["name"] for a in manifest.get("actions", []) or []}),
            "media": {m["id"]: media_card_data(m) for m in content.get("media", []) or []},
            "experiences": sorted((tools.get("challenges") or {}).get("experiences", [])),
            "session_types": sorted((tools.get("booking") or {}).get("session_types", [])),
            "lessons": {x["id"]: {k: x[k] for k in ("title", "body_md", "file") if k in x}
                        for x in course.get("lessons", [])},
            "modules": [{"title": mod["title"], "lessons": list(mod["lessons"])} for mod in course.get("modules", [])]}


RESERVED_ID_PREFIX = "surface:"


class _Checker:
    def __init__(self, catalogue_rev: int, declared: dict):
        self.rev = catalogue_rev
        self.declared = declared
        self.since = catalogue_since()
        self.refusals: list[dict] = []
        self.nodes = 0
        self.items = 0
        self.ids: set[str] = set()  # the ids of the items kept so far (SUI-01.ids)

    def refuse(self, path: str, rule: str, why: str) -> None:
        if len(self.refusals) < MAX_REFUSALS:
            self.refusals.append({"path": path, "rule": rule, "why": why})
        elif len(self.refusals) == MAX_REFUSALS:
            self.refusals.append({"path": "$", "rule": "SUI-01.caps", "why": f"more than {MAX_REFUSALS} refusals"})

    def text_leaf(self, text) -> dict | None:
        """A replacement text leaf: trimmed (rules.trim), cut to MAX_TEXT code points, then tested (EIF-B H2: the
        tests only ever read MAX_TEXT code points)."""
        if not isinstance(text, str):
            return None
        t = rules.trim(text)[:MAX_TEXT]
        return {"text": t} if t and clean_text(t) else None

    def item_rule(self, item: dict) -> tuple[str, str] | None:
        from .catalogue import validate_item
        c, v = item.get("c"), item.get("v")
        if not isinstance(c, str) or not isinstance(v, int) or isinstance(v, bool):
            return "SUI-01.surface", "an item is {c: name, v: whole number, id, data, fallback}"
        if (c, v) not in self.since:
            return "SUI-02.not_in_catalogue", f"'{c}' version {v} is not in the fidune.native.v1 catalogue"
        if self.since[(c, v)] > self.rev:
            return "SUI-06.version", f"'{c}' version {v} needs catalogue revision {self.since[(c, v)]}"
        have = self.declared["components"].get(c)
        if not isinstance(have, int) or isinstance(have, bool) or have < v:
            return "SUI-01.cards", f"'{c}' is not a component this package declares"
        errs = validate_item(item)
        if errs:
            return "SNX-19.data", errs[0]
        if c == "media_card" and (self.declared.get("media") or {}).get(item["data"]["media"]) != item["data"]:
            return "SNX-05.media", "a media_card shows one of the package's content.media items, as the package names it"
        rev5 = self.rev5_rule(c, v, item["data"])
        if rev5:
            return rev5
        action = item["data"].get("action")
        if action is not None and action not in BUILT_IN_ACTIONS and action not in self.declared["actions"]:
            return "SUI-04.undeclared", f"action '{action}' is not declared"
        if len(canonical(item)) > MAX_ITEM_BYTES:
            return "SUI-01.caps", f"the item is over {MAX_ITEM_BYTES} bytes"
        if not all(clean_text(s) for s in _strings(item)):
            return "SUI-01.text", "markup or a link in a string"
        return None

    def rev5_rule(self, c: str, v: int, d: dict) -> tuple[str, str] | None:
        """Catalogue revision 5 (phase 17, review 2026-12-20): a card shows exactly what its package declares; only
        the challenge, slot picker and outline titles and the challenge dates are free text (checked as all text)."""
        media = self.declared.get("media") or {}
        lessons = self.declared.get("lessons") or {}
        if c == "challenge" and v == 2 and d["experience"] not in (self.declared.get("experiences") or []):
            return "STL-08.link", "a challenge opens one of the package's tools.challenges.experiences"
        if c == "slot_picker" and d["session_type"] not in (self.declared.get("session_types") or []):
            return "SNX-16.tool", "a slot picker shows one of the package's tools.booking.session_types"
        if c == "doc_viewer":
            item = media.get(d["file"]) or {}
            if item.get("kind") != "document" or item.get("title") != d["title"]:
                return "SNX-13.files", ("a doc_viewer opens one of the package's documents (content.media, kind "
                                        "document), with its title")
        if c == "lesson":
            own = lessons.get(d["lesson"])
            if own is None or own["title"] != d["title"] or own.get("body_md") != d.get("body_md"):
                return "STL-10.course", ("a lesson is one of the package's content.course lessons, with its title and "
                                         "body_md exactly")
            if "media" in d and (media.get(d["media"]) or {}).get("kind") not in ("image", "video", "audio"):
                return "SNX-05.media", "a lesson's media is one of the package's image, video or audio items"
            src = d.get("source")
            if src is not None:
                if src["file"] != own.get("file"):
                    return "STL-10.course", "a lesson's source is the package lesson's own file"
                kind = (media.get(src["file"]) or {}).get("kind")
                if (kind is None or ("page" in src and kind != "document")
                        or ("minute" in src and kind not in ("video", "audio"))):
                    return "SNX-05.media", ("a lesson's source is one of the package's content.media items (a page of a "
                                            "document, a minute of a video or audio item)")
        if c == "course_outline":
            want = [{"title": mod["title"],
                     "lessons": [{"id": i, "title": (lessons.get(i) or {}).get("title")} for i in mod["lessons"]]}
                    for mod in self.declared.get("modules") or []]
            if d["modules"] != want:
                return "STL-10.course", ("an outline is the package's content.course: the same modules, titles and "
                                         "lessons in the same order")
        return None

    def leaf_fallbacks(self, node, depth: int = 1) -> list[str]:
        """Leaf texts in order, at most MAX_DEPTH + 1 layouts deep and MAX_NODES children per layout (deeper or later
        nodes are dropped, never recursed into)."""
        if isinstance(node, dict) and "layout" in node and isinstance(node.get("children"), list):
            if depth > MAX_DEPTH + 1:
                return []
            out = []
            for ch in node["children"][:MAX_NODES]:
                out += self.leaf_fallbacks(ch, depth + 1)
            return out
        if isinstance(node, dict) and isinstance(node.get("text"), str):
            return [node["text"]]
        if isinstance(node, dict) and isinstance(node.get("fallback"), str):
            return [node["fallback"]]
        return []

    def replace(self, node, path: str, rule: str, why: str):
        self.refuse(path, rule, why)
        texts = self.leaf_fallbacks(node)[:MAX_FALLBACKS]
        leaf = self.text_leaf("\n".join(t[:MAX_TEXT] for t in texts))
        if leaf is not None:
            self.nodes += 1
        return leaf

    def node(self, node, path: str, depth: int):
        if self.nodes >= MAX_NODES:
            self.refuse(path, "SUI-01.caps", f"more than {MAX_NODES} nodes")
            return None
        if not isinstance(node, dict):
            self.refuse(path, "SUI-01.surface", "a node is an object")
            return None
        if "layout" in node:
            return self.layout(node, path, depth)
        if set(node) == {"text"}:
            if not isinstance(node["text"], str) or len(node["text"]) > MAX_TEXT:
                self.refuse(path, "SUI-01.surface", f"text is 1 to {MAX_TEXT} characters")
                return None
            if re.search(CONTROLS, node["text"]):
                self.refuse(path, "SUI-01.text", "a control character in a string")
                return None
            if not rules.trim(node["text"]):
                self.refuse(path, "SUI-01.surface", f"text is 1 to {MAX_TEXT} characters")
                return None
            if not clean_text(node["text"]):
                self.refuse(path, "SUI-01.text", "markup or a link in a string")
                return None
            self.nodes += 1
            return {"text": node["text"]}
        bad = self.item_rule(node) or self.id_rule(node["id"])
        if bad:
            return self.replace(node, path, *bad)
        if self.items >= MAX_ITEMS:
            return self.replace(node, path, "SUI-01.caps", f"more than {MAX_ITEMS} items")
        self.items += 1
        self.nodes += 1
        self.ids.add(node["id"])
        return node

    def id_rule(self, item_id: str) -> tuple[str, str] | None:
        """SUI-01.ids (2026-12-20; the app enforces the same): an item id is unique within one surface (the first
        item kept with it wins; a later one is replaced by its fallback) and never starts with the reserved prefix
        `surface:` (Fidune's own ids for the surface's parts)."""
        if item_id.startswith(RESERVED_ID_PREFIX):
            return "SUI-01.ids", f"an item id never starts with '{RESERVED_ID_PREFIX}' (reserved)"
        if item_id in self.ids:
            return "SUI-01.ids", "an item id is unique within one surface"
        return None

    def layout(self, node: dict, path: str, depth: int):
        kind, children = node.get("layout"), node.get("children")
        extra = set(node) - {"layout", "title", "columns", "children"}
        why = None
        if kind not in LAYOUTS:
            why = ("SUI-01.surface", f"layout is one of {list(LAYOUTS)}")
        elif extra:
            why = ("SUI-01.surface", f"unknown field {sorted(extra)[0]!r}")
        elif not isinstance(children, list) or not children:
            why = ("SUI-01.surface", "children is a non-empty list")
        elif "title" in node and (not isinstance(node["title"], str) or not 1 <= len(node["title"]) <= MAX_TITLE):
            why = ("SUI-01.surface", f"title is 1 to {MAX_TITLE} characters")
        elif "title" in node and not clean_text(node["title"]):
            why = ("SUI-01.text", "markup or a link in a string")
        elif "columns" in node and (kind != "grid" or isinstance(node["columns"], bool)
                                    or not isinstance(node["columns"], int) or node["columns"] not in (1, 2, 3)):
            why = ("SUI-01.surface", "columns is 1 to 3, on a grid only")
        elif kind == "tabs" and len(children) > MAX_TABS:
            why = ("SUI-01.caps", f"at most {MAX_TABS} tabs")
        elif kind == "tabs" and not all(isinstance(c, dict) and c.get("layout") == "section" and "title" in c
                                        for c in children):
            why = ("SUI-01.surface", "each tab is a section with a title")
        elif depth > MAX_DEPTH:
            why = ("SUI-01.caps", f"layouts nest at most {MAX_DEPTH} deep")
        if why:
            return self.replace(node, path, *why)
        self.nodes += 1
        out = {"layout": kind}
        if "title" in node:
            out["title"] = node["title"]
        if kind == "grid":
            out["columns"] = node.get("columns", 1)
        kids = []
        if len(children) > MAX_NODES:
            self.refuse(f"{path}.children", "SUI-01.caps", f"more than {MAX_NODES} children; the rest are dropped")
            children = children[:MAX_NODES]
        for i, ch in enumerate(children):
            got = self.node(ch, f"{path}.children[{i}]", depth + 1)
            if got is not None:
                kids.append(got)
        if not kids:
            self.nodes -= 1
            return None
        out["children"] = kids
        return out


def fallback_text(node) -> str:
    """The whole surface as plain text for an app that cannot draw it: every leaf's text, in order."""
    c = _Checker(0, {"components": {}, "actions": []})
    return "\n".join(c.leaf_fallbacks(node))


def too_big(value) -> bool:
    """The input cap (EIF-B H2): canonical JSON over MAX_INPUT_BYTES, or not JSON at all."""
    try:
        return len(canonical(value)) > MAX_INPUT_BYTES
    except (TypeError, ValueError, RecursionError):
        return True


def check(surface, catalogue_rev: int, declared: dict) -> dict:
    """-> {ok, surface, fallback_text, refusals: [{path, rule, why}]}. `surface` is None only when nothing is left."""
    c = _Checker(catalogue_rev, declared)
    if too_big(surface):
        c.refuse("$", "SUI-01.caps", f"the input is over {MAX_INPUT_BYTES} bytes")
        return {"ok": False, "surface": None, "fallback_text": "", "refusals": c.refusals}
    if not isinstance(surface, dict) or surface.get("surface") != FORMAT or set(surface) != {"surface", "root"}:
        c.refuse("$", "SUI-01.surface", f"a surface is {{surface: {FORMAT}, root}}")
        return {"ok": False, "surface": None, "fallback_text": "", "refusals": c.refusals}
    root = c.node(surface["root"], "$.root", 1)
    out = {"surface": FORMAT, "root": root} if root is not None else None
    while out is not None and len(canonical(out)) > MAX_UI_BYTES:
        if "layout" not in out["root"] or not _drop_last_leaf(out["root"]) or not out["root"]["children"]:
            out = None
        c.refuse("$.root", "SUI-01.caps", f"the surface is over {MAX_UI_BYTES} bytes; the last leaf is dropped")
    return {"ok": not c.refusals, "surface": out, "fallback_text": fallback_text(out["root"]) if out else "",
            "refusals": c.refusals}


def _drop_last_leaf(node) -> bool:
    """Remove the last leaf of a layout node (and any layout left empty). False when there is none."""
    kids = node["children"]
    while kids:
        last = kids[-1]
        if isinstance(last, dict) and "layout" in last:
            if _drop_last_leaf(last):
                if not last["children"]:
                    kids.pop()
                return True
            kids.pop()
            continue
        kids.pop()
        return True
    return False


def from_items(items: list[dict]) -> dict:
    """Today's flat `ui` list as a surface: one stack (an older answer is a surface too)."""
    return {"surface": FORMAT, "root": {"layout": "stack", "children": list(items)}}
