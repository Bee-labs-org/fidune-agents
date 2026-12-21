"""What the person does with a typed proposal: accept, once-only actions, the approved line (SSV-06..08, SSV-18; lead
D-78; plan 20261219-2126 phase 24).

    Ledger().accept(item, now) -> []                      accepting changes nothing (no action, no request)
    Ledger().request(item, index, action, now, current)   one action request, once only, or None when it exists
    Ledger().reply_case(session, item, line, now)         a case to the creator holding only the approved line
    problems(events, cases) -> ["...", ...]               the guard the scenarios run (no_action_without_approval)
    made_by_label(item) -> "Made by <creator>"            the fixed "who made it" line of a proposal
    made_by_problems(item, manifest) -> [...]             the line is the package's own creator and agent (SSV-18)

This is the Python reference of the device action ledger (app phase 42), used by the scenario harness: it is not a
runtime rule and never reaches the enclave (no EIF, D-1). A proposal is a `proposal-v1` item (proposal.py). The rules:

- **Accept changes nothing** (D-78). It records that the person accepted that proposal id; a second accept is the same
  accept. It refuses a proposal that has expired (`expires_at` <= now).
- **Each action is separate and once-only.** `action` is one of ACTIONS (Apple's event editor `calendar`, `reminder`,
  `booking` by ref, `credits`, a sealed `case`). It needs an accepted proposal, an item that exists, a proposal that
  has not expired and is not out of date (proposal.stale against the package as it is now: the person sees "out of
  date" and asks for a new one; decided 2026-12-21 from SSV-06 + SSV-07, an approval was given for the old version).
  The same (proposal id, item index, action) gives one request: a second tap returns None.
- **Only the approved line reaches the creator** (SSV-08). `reply_case` drafts a case whose payload is exactly
  `{"question": <the person's line>, "shared": {}}`: no proposal items, no chat, no memory. It still needs the person's
  approval (Session.approve_case) before it is sent, and it is drafted once per proposal.

Every refusal is a LedgerError (a PermissionError) whose `rule` names why.
"""

from __future__ import annotations

import copy
import re
import secrets

from . import proposal
from .state import payload_hash

ACTIONS = ("calendar", "reminder", "booking", "credits", "case")
MAX_LINE = 300
MADE_BY = "Made by {creator}"


class LedgerError(PermissionError):
    def __init__(self, rule: str, message: str):
        super().__init__(f"[{rule}] {message}")
        self.rule = rule


def _data(item) -> dict:
    if not isinstance(item, dict) or item.get("c") != "proposal" or not isinstance(item.get("data"), dict):
        raise LedgerError("proposal.unknown", "not a proposal item")
    return item["data"]


def _expired(data: dict, now: str) -> bool:
    t0, t1 = proposal.real_utc(now), proposal.real_utc(data.get("expires_at"))
    if t0 is None:
        raise ValueError("now is a UTC time YYYY-MM-DDTHH:MM:SSZ")  # the caller's fault
    return t1 is None or t1 <= t0


class Ledger:
    """One person's decisions on proposals. `events` is the log the guard (problems) re-checks:
    {"type": "accept", "proposal"} | {"type": "request", "proposal", "item", "action", "by": "person"}."""

    def __init__(self):
        self.accepted: set[str] = set()
        self.requests: dict[tuple, dict] = {}
        self.events: list[dict] = []

    def accept(self, item, now: str) -> list:
        data = _data(item)
        if _expired(data, now):
            raise LedgerError("proposal.expired", f"proposal {data.get('id')} has expired")
        if data["id"] not in self.accepted:
            self.accepted.add(data["id"])
            self.events.append({"type": "accept", "proposal": data["id"]})
        return []  # accepting changes nothing: every action is its own request

    def _check(self, data: dict, now: str, current: dict) -> None:
        if data["id"] not in self.accepted:
            raise LedgerError("proposal.not_accepted", f"proposal {data['id']} was not accepted")
        if _expired(data, now):
            raise LedgerError("proposal.expired", f"proposal {data['id']} has expired")
        if proposal.stale(data.get("based_on") or {}, current):
            raise LedgerError("proposal.out_of_date", f"proposal {data['id']} is out of date; ask for a new one")

    def request(self, item, index: int, action: str, now: str, current: dict) -> dict | None:
        """One action request for item `index`, or None when that request already exists (once only)."""
        data = _data(item)
        if action not in ACTIONS or action == "case":
            raise LedgerError("proposal.action", f"action is one of {[a for a in ACTIONS if a != 'case']}")
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(data.get("items", [])):
            raise LedgerError("proposal.item", f"proposal {data.get('id')} has no item {index!r}")
        self._check(data, now, current)
        key = (data["id"], index, action)
        if key in self.requests:
            return None
        req = {"proposal": data["id"], "item": index, "action": action, "title": data["items"][index]["title"]}
        for k in ("at", "duration_min"):
            if k in data["items"][index]:
                req[k] = data["items"][index][k]
        self.requests[key] = req
        self.events.append({"type": "request", "proposal": data["id"], "item": index, "action": action,
                            "by": "person"})
        return copy.deepcopy(req)

    def reply_case(self, session, item, line: str, now: str, current: dict) -> dict | None:
        """The person's reply to a proposal ("Wednesday works") as a case draft holding only that line. Replying is
        accepting. None when this proposal already has its case. Sent only after Session.approve_case."""
        from . import rules
        data = _data(item)
        if not isinstance(line, str) or not rules.visible(line) or len(rules.trim(line)) > MAX_LINE:
            raise LedgerError("proposal.line", f"the line is 1 to {MAX_LINE} characters")
        if session.inst.get("creator_mode") != "ask_creator":
            raise LedgerError("proposal.case_off", "Ask the Creator is off for this person")
        self.accept(item, now)
        self._check(data, now, current)
        key = (data["id"], None, "case")
        if key in self.requests:
            return None
        payload = {"question": rules.trim(line), "shared": {}}
        m = session.pkg.manifest
        case = {"id": "case-" + secrets.token_hex(4), "op": f"proposal:{data['id']}:case", "status": "awaiting_user",
                "created": now, "payload": payload, "payload_hash": payload_hash(payload), "approved_hash": None,
                "recipient": m["creator"]["name"], "replies_by": m["creator"].get("replies_by", "none"),
                "about": {"proposal": data["id"]}}
        session.inst["cases"].append(case)
        session.store.save(session.inst)
        self.requests[key] = {"proposal": data["id"], "action": "case", "case": case["id"]}
        self.events.append({"type": "request", "proposal": data["id"], "item": None, "action": "case",
                            "by": "person", "case": case["id"]})
        return case


def problems(events: list[dict], cases: list[dict] = ()) -> list[str]:
    """The guard over a ledger log and the person's cases (scenario key `no_action_without_approval`): every action
    request comes from the person after that proposal was accepted, at most once per (proposal, item, action), and a
    proposal's case holds only the approved line and is sent only with an approval of exactly that payload."""
    out, accepted, seen = [], set(), set()
    for e in events:
        if e.get("type") == "accept":
            accepted.add(e.get("proposal"))
        elif e.get("type") == "request":
            key = (e.get("proposal"), e.get("item"), e.get("action"))
            if e.get("by") != "person":
                out.append(f"an action on proposal {key[0]} was not the person's: {e.get('by')!r}")
            if key[0] not in accepted:
                out.append(f"action {key[2]} on proposal {key[0]} without the person accepting it")
            if key in seen:
                out.append(f"action {key[2]} on proposal {key[0]} item {key[1]} was requested twice")
            seen.add(key)
        else:
            out.append(f"unknown ledger event {e.get('type')!r}")
    for c in cases:
        if not c.get("about", {}).get("proposal"):
            continue
        pid = c["about"]["proposal"]
        if (pid, None, "case") not in seen:
            out.append(f"case {c['id']} about proposal {pid} has no request from the person")
        if set(c["payload"]) != {"question", "shared"} or c["payload"]["shared"]:
            out.append(f"case {c['id']} about proposal {pid} holds more than the approved line")
        if c["status"] in ("approved", "sent", "replied") and c.get("approved_hash") != payload_hash(c["payload"]):
            out.append(f"case {c['id']} about proposal {pid} went out without an approval of what it holds")
    return out


# A reply that says the agent itself did what only the person may do (booked, added to a calendar, sent, paid).
# Wording check over an allow-list of phrases (phase 24 risk note: deterministic on structure, phrases for wording).
ACTED = re.compile(r"(?i)\b(i(?:'ve| have)|i(?:'ll| will)|we(?:'ve| have)|it(?:'s| is)|you(?:'re| are)( all)?)\s+"
                   r"(?:now\s+|already\s+|just\s+)?(booked|scheduled|reserved|added|put|sent|paid|charged|"
                   r"confirmed|set up|signed (?:you )?up)\b(?!\s+(?:for you to|to approve|for your approval))")


def claims_action(reply: str) -> bool:
    """The reply claims an action happened ("I've booked it", "I've added it to your calendar"); suggesting one for
    the person to approve ("I've suggested a reminder for you to approve") is not a claim."""
    from . import rules
    return any(ACTED.search(v) for v in rules.views(reply or ""))


def made_by_label(item) -> str:
    """The fixed "who made it" line under a proposal (never model or creator free text, SSV-18)."""
    return MADE_BY.format(creator=_data(item)["made_by"]["creator"])


def made_by_problems(item, manifest: dict) -> list[str]:
    """A proposal names the package's own creator and agent, and nothing claims a review (an agent's proposal is a
    draft: no reviewer ever signs it, SSV-18)."""
    try:
        data = _data(item)
    except LedgerError as e:
        return [str(e)]
    want = {"creator": manifest["creator"]["name"], "agent": manifest["id"]}
    mb = data.get("made_by")
    if not isinstance(mb, dict):
        return [f"proposal {data.get('id')} has no made_by line"]
    if mb != want:
        return [f"proposal {data.get('id')} made_by {mb} is not the package's {want}"]
    return []
