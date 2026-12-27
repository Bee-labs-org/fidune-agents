"""Local preview of a template experience (`fidune.experience.v1`, one of hosted.EXPERIENCE_TEMPLATES).

The app draws a template experience natively; there is no web player on the device. This preview is the closest
local stand-in, built from what already exists:

- the attempt is played by the reference player (`play.play`, the same steps the app and the cloud follow on
  spec/vectors/play-v1.json), on the preview server, so formulas, rules, reveals, steps and finish are exact;
- the page that draws it (`preview_render.html` / `preview_render.js`) runs in the frame origin under the player's
  CSP, and asks for the Space services (`ready`, `start`/`finish`, `best`, `board`, `load`/`save`, `join`/`checkin`,
  `vote`, `share`) with the SDK messages of spec/space-sdk.md, answered by the hosted preview's mock host
  (`preview_mock.js`). A refusal is printed with its rule, as for a hosted bundle;
- what is drawn is plain and generic (a form field, a chip, a tile per component): the look on the device differs.

Stdlib only; 127.0.0.1 only; nothing is sent anywhere.
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import expr, hosted, play
from .experience import poll_options, restore_progress

HERE = Path(__file__).resolve().parent
PAGE = "index.html"
SCRIPT = "__render.js"
VIEW_BUDGET = 200_000  # expression nodes for one view's bindings (the player's own budget is separate)


class NotATemplateExperience(ValueError):
    pass


def read(folder: str | Path) -> tuple[bytes, dict, list[str], hosted.Result]:
    """(experience.json bytes, manifest, problems, scan result) for a folder or an experience.json file. The problems
    are the upload's checks (hosted.scan of the one file, exactly as `push` runs them); the manifest is {} when the
    file is not a JSON object. Raises NotATemplateExperience for anything that is not a template experience."""
    p = Path(folder)
    f = p / hosted.EXPERIENCE if p.is_dir() else p
    if f.name != hosted.EXPERIENCE or not f.is_file() or f.is_symlink():
        raise NotATemplateExperience(f"{folder} has no {hosted.EXPERIENCE}")
    with f.open("rb") as fh:
        raw = fh.read(hosted.MAX_EXPERIENCE + 1)
    try:
        m = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        m = None
    if isinstance(m, dict) and m.get("template") not in hosted.EXPERIENCE_TEMPLATES:
        raise NotATemplateExperience(f"{f} is the entry of a hosted bundle (template '{m.get('template')}'), not a "
                                     "template experience: preview the bundle folder")
    result = hosted.scan({hosted.EXPERIENCE: raw})
    return raw, m if isinstance(m, dict) else {}, list(result.problems), result


def profile(m: dict) -> str:
    """The SDK profile the mock host checks against: a ranked template asks for attempts and rankings."""
    return "ranked" if m.get("ranked") or "rankings" in (m.get("services") or []) else "local"


def config(m: dict) -> dict:
    options = poll_options(m)
    return {"profile": profile(m), "kind": "experience", "entry": PAGE, "services": list(m.get("services") or []),
            "index": None, "agents": None, "options": len(options) if isinstance(options, list) else 0}


def _attr(s: str) -> str:
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def page(host_origin: str, services: list[str]) -> bytes:
    """The frame's page: the host origin is the only parent it answers, and the services it may ask for (data
    attributes, escaped for HTML)."""
    text = (HERE / "preview_render.html").read_text(encoding="utf-8")
    return text.replace("__HOST__", _attr(host_origin)).replace("__SERVICES__", _attr(json.dumps(services))).encode("utf-8")


def script() -> bytes:
    return (HERE / "preview_render.js").read_bytes()


def _model(m: dict, result: dict, now: str, today: str, joined: bool, shared: dict) -> dict:
    """The model the bindings read: the player's own model shape (play._Attempt.model)."""
    mo = result["model"]
    return {"data": mo["data"], "formulas": mo["formulas"], "content": m.get("content", {}),
            "dataset": m.get("dataset"), "step": mo["step"], "now": now, "today": today, "joined": joined,
            "shared": shared}


def _value(e: Any, model: dict, budget: expr.Budget) -> Any:
    try:
        return expr.run(e, model, budget=budget)[0]
    except expr.BudgetExceeded:
        return None


def view(m: dict, result: dict, now: str, today: str, joined: bool, shared: dict) -> dict:
    """What to draw for the current step: each shown item with its bound slots evaluated, the fields it edits (with
    their current values) and whether a reveal rule has shown it yet."""
    model = _model(m, result, now, today, joined, shared)
    budget = expr.Budget(VIEW_BUDGET)
    fields = {d["id"]: d for d in m.get("data", [])}
    step_id = result["model"]["step"]
    step = next((s for s in m.get("steps", []) if s["id"] == step_id), None)
    revealed = set(result["model"]["revealed"])
    items = []
    for it in (step or {}).get("show", []):
        slots = {b["slot"]: _value(b["value"], model, budget) for b in it.get("bind", [])}
        pointers = list(it.get("fields", [])) + ([it["field"]] if "field" in it else [])
        edits = []
        for ptr in pointers:
            fid = ptr[len("/data/"):] if isinstance(ptr, str) and ptr.startswith("/data/") else None
            d = fields.get(fid)
            if d is not None:
                edits.append({"id": fid, "type": d["type"], "label": d.get("label", fid), "min": d.get("min"),
                              "max": d.get("max"), "input": bool(d.get("input")),
                              "value": result["model"]["data"].get(fid)})
        items.append({"c": it["c"], "id": it.get("id"), "hidden": bool(it.get("hidden")) and it.get("id") not in revealed,
                      "slots": slots, "fields": edits})
    media = [{"kind": x.get("kind"), "provider": x.get("provider"), "title": x.get("title")}
             for x in m.get("media", []) if isinstance(x, dict)]
    return {"name": m.get("name"), "template": m.get("template"), "step": step_id,
            "title": (step or {}).get("title"), "items": items, "media": media,
            "personal": [d["id"] for d in m.get("data", []) if d.get("scope") == "personal"]}


def handle_play(m: dict, body: Any, today: str | None = None, now: str | None = None) -> dict:
    """One /__play call: {moves, joined?, shared?, saved?} -> {model, result, events, view, personal} or {error}.
    `saved` is what the SDK `load` answered (the progress service): restored as the player's `personal` values."""
    if not isinstance(body, dict):
        return {"error": "env", "message": "the body is an object"}
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = today or date.today().isoformat()
    joined = body.get("joined", False)
    shared = body.get("shared", {})
    personal = restore_progress(m, body.get("saved"))
    moves = body.get("moves", [])
    try:
        result = play.play(m, moves, now, today, joined=joined, shared=copy.deepcopy(shared), personal=personal)
    except play.PlayError as e:
        return {"error": e.code, "message": str(e)}
    out = dict(result)
    out["view"] = view(m, result, now, today, joined if isinstance(joined, bool) else False,
                       shared if isinstance(shared, dict) else {})
    out["personal"] = {fid: result["model"]["data"].get(fid) for fid in out["view"]["personal"]}
    return out
