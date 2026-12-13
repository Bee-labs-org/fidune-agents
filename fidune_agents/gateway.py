"""The capability gateway: the only way an agent touches state.

An agent gets a tool only when the capability is (1) in the platform catalog, (2) requested by the
package and (3) granted by the user. Every call is checked again here, in code, whatever the model
or the package text says. Editing agent.json cannot grant anything by itself.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timezone

from . import meals, program
from .state import payload_hash

CATALOG = {
    "memory.propose": "Suggest things to remember about you. You see each one and can undo or delete it.",
    "program.read": "Read the creator's program and work out which week you are on.",
    "progress.record": "Record the sessions you complete and how hard they felt.",
    "card.show": "Show plans, checklists and charts as cards.",
    "creator_case.propose": "Draft a question to the creator. Nothing is sent until you review and approve it.",
    "reminder.propose": "Suggest reminders. Nothing is scheduled until you approve it.",
    "meals.plan": "Make meal plans and shopping lists from the creator's recipes, avoiding your allergies.",
    "context.read": "Read the personal context you chose to share from Fidune Mind (off unless you turn it on).",
}
ASK_EACH_TIME = {"context.read"}  # never granted by default at install
# SRT-08: per-turn budgets. A package may lower or raise them within the schema's bounds (`limits`).
DEFAULT_LIMITS = {"model_calls": 4, "tool_calls": 6, "tokens": 6000}


def limits_of(manifest: dict) -> dict:
    return {**DEFAULT_LIMITS, **manifest.get("limits", {})}


def op_id(turn_id: str, index: int, tool: str) -> str:
    """SRT-09: a tool call's ID = sha256(turn_id|index|tool). The same turn retried gives the same IDs."""
    return hashlib.sha256(f"{turn_id}|{index}|{tool}".encode()).hexdigest()


class BudgetExceeded(RuntimeError):
    """A turn used up one of its per-turn budgets (SRT-08)."""


@dataclass
class ToolSpec:
    name: str
    capability: str
    description: str
    input_schema: dict


def default_grants(requested: list[str]) -> list[str]:
    return [c for c in requested if c in CATALOG and c not in ASK_EACH_TIME]


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


class Gateway:
    def __init__(self, package, inst: dict, today: date, turn_id: str | None = None):
        self.pkg, self.inst, self.today = package, inst, today
        self.cards: list[dict] = []        # cards produced this turn
        self.approvals: list[dict] = []    # things waiting for the user this turn
        self.turn_id = turn_id or secrets.token_hex(16)
        self.limits = limits_of(package.manifest)
        self.used = {"model_calls": 0, "tool_calls": 0, "tokens": 0}
        self.budget_hit: str | None = None
        self.health = False  # this turn is about the person's health (Mind addendum row 29)

    def charge(self, kind: str, n: int = 1) -> None:
        """Count `n` against this turn's budget; raises BudgetExceeded past the limit."""
        self.used[kind] += n
        if self.used[kind] > self.limits[kind]:
            self.budget_hit = kind
            raise BudgetExceeded(kind)

    def start_model_call(self) -> int:
        """Charge one provider call (SRT-08) and return the output tokens it may use: what is left of `limits.tokens`
        this turn. Raises BudgetExceeded past `model_calls`, or when no tokens are left."""
        self.charge("model_calls")
        left = self.limits["tokens"] - self.used["tokens"]
        if left <= 0:
            self.budget_hit = "tokens"
            raise BudgetExceeded("tokens")
        return left

    def end_model_call(self, output_tokens: int) -> None:
        """Count the output tokens a provider call used (its `usage.output_tokens`) against `limits.tokens`. The reply
        already received is kept; the next start_model_call() stops the turn when nothing is left."""
        self.used["tokens"] += max(0, int(output_tokens or 0))

    # ---- what the model may call ---------------------------------------------------------------
    def granted(self) -> set[str]:
        return set(self.pkg.requested) & set(self.inst["grants"]) & set(CATALOG)

    def tools(self) -> list[ToolSpec]:
        g, m = self.granted(), self.pkg.manifest
        out = []
        fields = list(self.pkg.memory_fields)
        if "memory.propose" in g and fields:
            out.append(ToolSpec("memory_propose", "memory.propose",
                                "Propose remembering one thing the user told you, in one of the agent's memory fields. "
                                "Use only what the user actually said. Story events go in fiction fields.",
                                _obj({"key": {"type": "string", "enum": fields},
                                      "value": {"type": "string"},
                                      "reason": {"type": "string"}}, ["key", "value", "reason"])))
        if "program.read" in g:
            out.append(ToolSpec("program_today", "program.read",
                                "Get the user's current program week, its sessions and which are done.", _obj({}, [])))
        if "progress.record" in g:
            out.append(ToolSpec("progress_record", "progress.record",
                                "Record that the user completed a session this week, with their effort from 1 to 10.",
                                _obj({"session_id": {"type": "string"}, "effort": {"type": "integer"},
                                      "note": {"type": "string"}}, ["session_id", "effort", "note"])))
        if "card.show" in g:
            cards = m.get("ui", {}).get("cards", ["text"])
            out.append(ToolSpec("card_show", "card.show",
                                "Show a card. Data cards (plan_week, progress_chart, meal_plan, shopping_list) are filled "
                                "from saved data; give lines only for text and checklist cards.",
                                _obj({"card": {"type": "string", "enum": cards}, "title": {"type": "string"},
                                      "lines": {"type": "array", "items": {"type": "string"}}},
                                     ["card", "title", "lines"])))
        if "creator_case.propose" in g and self.inst["creator_mode"] == "ask_creator":
            shareable = m.get("creator_contact", {}).get("shareable_fields", [])
            props = {"question": {"type": "string"}}
            if shareable:
                props["include_fields"] = {"type": "array", "items": {"type": "string", "enum": shareable}}
            out.append(ToolSpec("creator_case_propose", "creator_case.propose",
                                "Draft a question for the creator when the user wants the creator's own answer. "
                                "Include only the fields the question needs. The user reviews the exact text and "
                                "data before anything is sent.",
                                _obj(props, list(props))))
        if "reminder.propose" in g:
            out.append(ToolSpec("reminder_propose", "reminder.propose",
                                "Suggest a reminder. It is only scheduled if the user approves.",
                                _obj({"text": {"type": "string"}, "when": {"type": "string"}}, ["text", "when"])))
        if "meals.plan" in g:
            out.append(ToolSpec("meals_plan", "meals.plan",
                                "Make a meal plan from the creator's recipes. Allergies, diet and dislikes saved in "
                                "memory are applied automatically.",
                                _obj({"days": {"type": "integer"}, "max_minutes": {"type": "integer"}}, ["days", "max_minutes"])))
            out.append(ToolSpec("shopping_list", "meals.plan", "Build a shopping list from the latest meal plan.",
                                _obj({"servings": {"type": "integer"}}, ["servings"])))
        if "context.read" in g:
            out.append(ToolSpec("context_read", "context.read",
                                "Read personal context the user chose to share with this agent from Fidune Mind.",
                                _obj({}, [])))
        return out

    # ---- calls --------------------------------------------------------------------------------
    def call(self, name: str, args: dict) -> tuple[str, bool]:
        index = self.used["tool_calls"]
        try:
            self.charge("tool_calls")
        except BudgetExceeded:
            return "budget: this turn used all its tool calls", True
        spec = next((t for t in self.tools() if t.name == name), None)
        if spec is None:
            return f"'{name}' is not available to this agent (not requested, not granted, or switched off).", True
        if not isinstance(args, dict):
            return "arguments must be an object", True
        oid = op_id(self.turn_id, index, name)
        done = self.inst.setdefault("ops", {})
        if oid in done:  # SRT-09: a retried turn never repeats a side effect
            return done[oid], False
        self.op = oid
        try:
            result = getattr(self, "_" + name)(**args)
        except (TypeError, ValueError, KeyError) as e:
            return f"error: {e}", True
        self.inst["events"].append({"at": _now(), "type": "tool", "name": name})
        out = json.dumps(result, ensure_ascii=False)
        done[oid] = out
        if len(done) > 512:
            for k in list(done)[: len(done) - 512]:
                del done[k]
        return out, False

    def _memory_propose(self, key: str, value: str, reason: str) -> dict:
        field = self.pkg.memory_fields[key]
        value = value.strip()[:500]
        if not value:
            raise ValueError("value is empty")
        sensitivity = "health" if self.health else field["sensitivity"]
        record = {"key": key, "value": value, "kind": field["kind"], "sensitivity": sensitivity,
                  "source": "agent proposal", "reason": reason[:200], "proposed": _now()}
        if self.pkg.manifest["memory"]["updates"] == "confirm_each":
            pid = "mem-" + secrets.token_hex(4)
            self.inst["pending_memory"].append({"id": pid, **record})
            self.approvals.append({"type": "memory", "id": pid, "key": key, "value": value})
            return {"status": "waiting for the user to confirm", "id": pid}
        prev = self.inst["memory"].get(key)
        self.inst["memory"][key] = {**record, "updated": _now(), "previous": prev["value"] if prev else None}
        return {"status": "saved; the user can see and undo it", "key": key}

    def _program_today(self) -> dict:
        enr, prog = self._enrollment()
        return program.today_plan(enr, prog, self.inst["progress"], self.today)

    def _progress_record(self, session_id: str, effort: int, note: str) -> dict:
        enr, prog = self._enrollment()
        entry = program.record(enr, prog, self.inst["progress"], session_id, int(effort), note, self.today)
        return {"recorded": entry}

    def _card_show(self, card: str, title: str, lines: list) -> dict:
        data: dict
        if card == "plan_week":
            data = self._program_today()
        elif card == "progress_chart":
            enr, prog = self._enrollment()
            data = program.summary(enr, prog, self.inst["progress"], self.today)
        elif card == "meal_plan":
            data = self.inst.get("meal_plan") or {"days": []}
        elif card == "shopping_list":
            data = self.inst.get("shopping_list") or {"aisles": {}}
        else:
            data = {"lines": [str(l)[:300] for l in lines][:20]}
        shown = {"card": card, "title": title[:80], "data": data}
        self.cards.append(shown)
        return {"shown": card}

    def _creator_case_propose(self, question: str, include_fields: list = ()) -> dict:
        shareable = self.pkg.manifest.get("creator_contact", {}).get("shareable_fields", [])
        snapshot = {}
        for key in include_fields:
            if key not in shareable:
                raise ValueError(f"'{key}' cannot be shared with the creator")
            if key == "progress.summary":
                enr, prog = self._enrollment()
                snapshot[key] = program.summary(enr, prog, self.inst["progress"], self.today)
            elif key == "program.week":
                snapshot[key] = self._program_today().get("week")
            elif key in self.inst["memory"]:
                snapshot[key] = self.inst["memory"][key]["value"]
        payload = {"question": question.strip()[:2000], "shared": snapshot}
        case = {"id": "case-" + secrets.token_hex(4), "op": self.op, "status": "awaiting_user", "created": _now(),
                "payload": payload, "payload_hash": payload_hash(payload), "approved_hash": None,
                "recipient": self.pkg.manifest["creator"]["name"],
                "replies_by": self.pkg.manifest["creator"].get("replies_by", "none")}
        self.inst["cases"].append(case)
        self.approvals.append({"type": "creator_case", "id": case["id"], "recipient": case["recipient"],
                               "payload": payload, "replies_by": case["replies_by"]})
        return {"status": "draft shown to the user; nothing is sent until they approve", "case_id": case["id"]}

    def _reminder_propose(self, text: str, when: str) -> dict:
        rid = "rem-" + secrets.token_hex(4)
        self.inst["reminders"].append({"id": rid, "text": text[:200], "when": when[:100], "status": "awaiting_user"})
        self.approvals.append({"type": "reminder", "id": rid, "text": text, "when": when})
        return {"status": "suggested; the user decides", "id": rid}

    def _meals_plan(self, days: int, max_minutes: int) -> dict:
        mem = self.inst["memory"]
        val = lambda k: mem.get(k, {}).get("value", "")
        result = meals.plan(self.pkg.recipes, int(days), allergies=val("allergies"), diet=val("diet"),
                            dislikes=val("dislikes"), max_minutes=int(max_minutes) or None)
        self.inst["meal_plan"] = result
        return result

    def _shopping_list(self, servings: int) -> dict:
        if not self.inst.get("meal_plan"):
            raise ValueError("make a meal plan first")
        result = meals.shopping_list(self.inst["meal_plan"], self.pkg.recipes, max(1, min(12, int(servings))))
        self.inst["shopping_list"] = result
        return result

    def _context_read(self) -> dict:
        return {"shared_context": self.inst.get("shared_context", {})}

    def _enrollment(self):
        enr = self.inst.get("enrollment")
        if not enr:
            raise ValueError("the user has not started a program yet")
        return enr, self.pkg.programs[enr["program_id"]]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
