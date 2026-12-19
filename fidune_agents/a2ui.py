"""A2UI messages to a Fidune surface (W2-05, plan 20261219-2126 phase 09; BRD-STU SUI-02: the catalogue is the
allow-list). Pure; the table is spec/a2ui-map.json; the result goes through surface.check. Vectors:
spec/vectors/surface-v1.json (cases with `a2ui`).

    to_surface(messages, catalogue_rev, declared) -> surface.check(...) result, with the mapping's own refusals first

Read: `surfaceUpdate {surfaceId, components: [{id, component: {Type: {...}}}]}` (the first surfaceId only),
`beginRendering {surfaceId, root}` (default root id "root"). `dataModelUpdate` is ignored: only literal strings are
read, and a value bound to the data model (`path`, a `template` child list) is refused (SUI-02.binding).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import surface as surf

MAP_FILE = Path(__file__).resolve().parent.parent / "spec" / "a2ui-map.json"
PROMPT = "Choose one"
SLIDER_LABEL = "Choose a value"
PICKER_LABELS = {"date": "Choose a date", "time": "Choose a time"}
SLIDER_RANGE = 100000
BUTTON_ACTIONS = ("reply", "today")


def load_map() -> dict:
    return json.loads(MAP_FILE.read_text(encoding="utf-8"))


class _Mapper:
    def __init__(self, components: dict, table: dict):
        self.components = components
        self.layouts = table["layouts"]
        self.leaves = table["leaves"]
        self.refusals: list[dict] = []
        self.seen: set[str] = set()

    def refuse(self, path: str, rule: str, why: str) -> None:
        if len(self.refusals) < surf.MAX_REFUSALS:
            self.refusals.append({"path": path, "rule": rule, "why": why})
        elif len(self.refusals) == surf.MAX_REFUSALS:
            self.refusals.append({"path": "$", "rule": "SUI-01.caps", "why": f"more than {surf.MAX_REFUSALS} refusals"})

    def literal(self, value):
        """A literalString, or None (a path binding is refused by the caller)."""
        if isinstance(value, dict) and isinstance(value.get("literalString"), str):
            return value["literalString"]
        return None

    def text_of(self, cid) -> str | None:
        if not isinstance(cid, str):   # a list or object as an id is refused, never hashed (EIF-B L3)
            return None
        comp = self.components.get(cid)
        if not isinstance(comp, dict) or len(comp) != 1:
            return None
        (kind, body), = comp.items()
        if kind == "Text" and isinstance(body, dict):
            return self.literal(body.get("text"))
        return None

    def child_ids(self, body: dict, path: str) -> list:
        ch = body.get("children")
        if isinstance(ch, dict) and isinstance(ch.get("explicitList"), list):
            if len(ch["explicitList"]) > surf.MAX_NODES:
                self.refuse(path, "SUI-01.caps", f"more than {surf.MAX_NODES} children; the rest are dropped")
            return ch["explicitList"][:surf.MAX_NODES]
        if isinstance(ch, dict) and "template" in ch:
            self.refuse(path, "SUI-02.binding", "a template child list is bound to the data model")
        else:
            self.refuse(path, "SUI-01.surface", "children.explicitList is a list of ids")
        return []

    def node(self, cid, path: str, depth: int = 1):
        if depth > surf.MAX_DEPTH + 1:   # never recurse further (review 2026-12-19, H4); surface.check refuses depth
            self.refuse(path, "SUI-01.caps", f"layouts nest at most {surf.MAX_DEPTH} deep")
            return None
        if not isinstance(cid, str) or cid not in self.components:
            self.refuse(path, "SUI-01.surface", f"unknown component id {cid!r}")
            return None
        if cid in self.seen:
            self.refuse(path, "SUI-01.surface", f"component {cid!r} is used twice (a cycle or a shared child)")
            return None
        self.seen.add(cid)
        comp = self.components[cid]
        if not isinstance(comp, dict) or len(comp) != 1 or not isinstance(next(iter(comp.values())), dict):
            self.refuse(path, "SUI-01.surface", "a component is {Type: {...}}")
            return None
        (kind, body), = comp.items()
        where = f"{path}({kind} {cid})"
        if kind in self.layouts:
            return self.layout(kind, body, cid, where, depth)
        if kind in self.leaves:
            return self.leaf(kind, body, cid, where)
        self.refuse(where, "SUI-02.not_in_catalogue", f"A2UI {kind} has no Fidune component")
        return self.keep_text(body)

    def keep_text(self, body: dict):
        t = self.literal(body.get("text")) or self.literal(body.get("label"))
        return {"text": t} if t and surf.rules.trim(t) else None

    def layout(self, kind: str, body: dict, cid: str, where: str, depth: int = 1):
        to = self.layouts[kind]["layout"]
        if kind == "Card":
            kid = self.node(body.get("child"), f"{where}.child", depth + 1)
            return {"layout": "section", "children": [kid]} if kid is not None else None
        if kind == "Tabs":
            tabs = []
            for i, t in enumerate((body.get("tabItems", []) if isinstance(body.get("tabItems"), list) else [])[:surf.MAX_TABS]):
                title = self.literal(t.get("title")) if isinstance(t, dict) else None
                kid = self.node(t.get("child"), f"{where}.tabItems[{i}]", depth + 2) if isinstance(t, dict) else None
                if title is None:
                    self.refuse(f"{where}.tabItems[{i}]", "SUI-02.binding", "a tab title is a literal string")
                    continue
                if kid is not None:
                    tabs.append({"layout": "section", "title": title, "children": [kid]})
            return {"layout": "tabs", "children": tabs} if tabs else None
        kids = []
        for i, k in enumerate(self.child_ids(body, where)):
            got = self.node(k, f"{where}.children[{i}]", depth + 1)
            if got is not None:
                kids.append(got)
        if not kids:
            return None
        out = {"layout": to, "children": kids}
        if to == "grid":
            out["columns"] = min(3, len(kids))
        return out

    def leaf(self, kind: str, body: dict, cid: str, where: str):
        if kind == "Text":
            t = self.literal(body.get("text"))
            if t is None:
                self.refuse(where, "SUI-02.binding", "text is a literal string")
                return None
            return {"text": t}
        if kind == "Button":
            label = self.text_of(body.get("child"))
            action = body.get("action", {}).get("name") if isinstance(body.get("action"), dict) else None
            if label is None:
                self.refuse(where, "SUI-02.binding", "a button's child is a Text with a literal string")
                return None
            if action not in BUTTON_ACTIONS:
                self.refuse(where, "SUI-04.undeclared", f"a button starts reply or today, not {action!r}")
                return {"text": label}
            return {"c": "button", "v": 1, "id": f"a2ui:{cid}", "data": {"label": label, "action": action},
                    "fallback": label}
        if kind == "MultipleChoice":
            opts = body.get("options") if isinstance(body.get("options"), list) else []
            labels = [self.literal(o.get("label")) if isinstance(o, dict) else None for o in opts]
            if None in labels or body.get("maxAllowedSelections", 1) != 1:
                self.refuse(where, "SUI-02.binding", "options are literal labels and one may be chosen")
                return None
            return {"c": "choice_chips", "v": 1, "id": f"a2ui:{cid}",
                    "data": {"prompt": PROMPT, "options": [{"id": f"o{i + 1}", "label": x} for i, x in enumerate(labels)]},
                    "fallback": f"{PROMPT} " + " / ".join(labels)}
        if kind == "Slider":
            lo, hi = body.get("minValue"), body.get("maxValue")
            whole = all(not isinstance(v, bool) and ((isinstance(v, int) and abs(v) <= SLIDER_RANGE) or (
                isinstance(v, float) and math.isfinite(v) and abs(v) <= SLIDER_RANGE and v.is_integer()))
                for v in (lo, hi))
            if not whole or lo >= hi:
                self.refuse(where, "SUI-01.surface", "minValue and maxValue are whole numbers, min below max")
                return None
            lo, hi = int(lo), int(hi)
            return {"c": "slider", "v": 1, "id": f"a2ui:{cid}",
                    "data": {"label": SLIDER_LABEL, "min": lo, "max": hi, "step": 1},
                    "fallback": f"{SLIDER_LABEL} ({lo} to {hi})"}
        if kind == "CheckBox":
            label = self.literal(body.get("label"))
            if label is None or not surf.rules.trim(label):
                self.refuse(where, "SUI-02.binding", "a checkbox label is a literal string")
                return None
            value = body.get("value")
            done = value.get("literalBoolean") is True if isinstance(value, dict) else False
            label = surf.rules.trim(label)[:120]
            return {"c": "checklist", "v": 1, "id": f"a2ui:{cid}",
                    "data": {"title": label[:80], "session": cid[:40] or "a2ui",
                             "items": [{"id": "i1", "label": label, "done": done}]},
                    "fallback": f"{label[:80]}: {int(done)} of 1 done"}
        if kind == "DateTimeInput":
            d, t = body.get("enableDate"), body.get("enableTime")
            if (d, t) not in ((True, False), (False, True)):
                self.refuse(where, "SUI-02.not_in_catalogue", "a picker is a date or a time, not both")
                return None
            mode = "date" if d else "time"
            return {"c": "picker", "v": 1, "id": f"a2ui:{cid}", "data": {"label": PICKER_LABELS[mode], "mode": mode},
                    "fallback": PICKER_LABELS[mode]}
        return self.extra_leaf(kind, body, cid, where)

    def extra_leaf(self, kind: str, body: dict, cid: str, where: str):
        self.refuse(where, "SUI-02.not_in_catalogue", f"A2UI {kind} has no Fidune component")
        return None


def _add(refusals: list, r: dict) -> None:
    if len(refusals) < surf.MAX_REFUSALS:
        refusals.append(r)
    elif len(refusals) == surf.MAX_REFUSALS:
        refusals.append({"path": "$", "rule": "SUI-01.caps", "why": f"more than {surf.MAX_REFUSALS} refusals"})


def parse(messages) -> tuple[dict, str | None, list[dict]]:
    """-> (components by id of the first surface, root id, refusals)."""
    refusals, comps, sid, root = [], {}, None, None
    if not isinstance(messages, list):
        return {}, None, [{"path": "$", "rule": "SUI-01.surface", "why": "messages is a list"}]
    for i, msg in enumerate(messages[:256]):   # at most 256 messages are read (review 2026-12-19, H4)
        if not isinstance(msg, dict) or len(msg) != 1:
            _add(refusals, {"path": f"$[{i}]", "rule": "SUI-01.surface", "why": "a message has one key"})
            continue
        (kind, body), = msg.items()
        if kind == "dataModelUpdate":
            continue
        if kind not in ("surfaceUpdate", "beginRendering") or not isinstance(body, dict):
            _add(refusals, {"path": f"$[{i}]", "rule": "SUI-02.not_in_catalogue", "why": f"message {kind!r} is not read"})
            continue
        if sid is None:
            sid = body.get("surfaceId")
        if body.get("surfaceId") != sid:
            _add(refusals, {"path": f"$[{i}]", "rule": "SUI-01.surface", "why": "one surface per answer"})
            continue
        if kind == "beginRendering":
            root = body.get("root")
            continue
        for j, c in enumerate(body.get("components", []) if isinstance(body.get("components"), list) else []):
            if isinstance(c, dict) and isinstance(c.get("id"), str):
                comps[c["id"]] = c.get("component")
            else:
                _add(refusals, {"path": f"$[{i}].components[{j}]", "rule": "SUI-01.surface", "why": "{id, component}"})
    return comps, (root if isinstance(root, str) else "root"), refusals


def to_surface(messages, catalogue_rev: int, declared: dict) -> dict:
    if surf.too_big(messages):
        return {"ok": False, "surface": None, "fallback_text": "", "refusals": [
            {"path": "$", "rule": "SUI-01.caps", "why": f"the input is over {surf.MAX_INPUT_BYTES} bytes"}]}
    comps, root, refusals = parse(messages)
    m = _Mapper(comps, load_map())
    m.refusals = refusals
    node = m.node(root, "$root") if comps else None
    if node is None:
        return {"ok": False, "surface": None, "fallback_text": "", "refusals": m.refusals or
                [{"path": "$", "rule": "SUI-01.surface", "why": "nothing to draw"}]}
    if "layout" not in node:
        node = {"layout": "stack", "children": [node]}
    out = surf.check({"surface": surf.FORMAT, "root": node}, catalogue_rev, declared)
    out["refusals"] = m.refusals + out["refusals"]
    out["ok"] = not out["refusals"]
    return out
