"""The host side of spec/space-sdk.md v1: which frame -> host messages the Fidune host page answers, and how.

    host = Host(profile="ranked", kind="game", services=["attempts", "rankings"], index=[...], agents=[...])
    host.handle(msg) -> None (ignored: not an SDK message, no id to answer) | {"fidune": "1", "re": id, "ok": True}
                        | {"fidune": "1", "re": id, "ok": False, "err": code}

The reference for the app's host page (app phase 20, `PlayerHost.js`), the preview's mock host
(`fidune_agents/preview_mock.js`) and spec/vectors/space-sdk-v1.json. It decides ok/err before any request: the
budget per profile (D-28, SPC-11), the house's two operations (SPC-24), the services the experience declares
(SPC-10) and the argument shapes (a `finish` never carries a score, D-27). The values of an ok reply come from the
plane (space-wire.md) or the app; here an ok reply has no `value`. No network and no real clock: `wait(ms)` moves
the host's clock (the rate limits), `load()` is a new frame document (ids and session state start again), and
`confirms` is what the person answers on the confirmation sheet (security review 2026-12-20, M6).

`ai_text` (SPC-36, AI services stage 1, alpha and off by default): `ai` is the entry's declaration
`{"classes": [...], "payer": ...}`; the first AI call of an experience opens the sheet that says what is sent and to
whom (it is not asked again after a yes, also after a reload). `ai_offline` is a host with no AI gateway behind it
(the preview: nothing leaves the computer), which answers a well-formed call `not_available`.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

VERSION = "1"
OPS = ("ready", "start", "finish", "best", "board", "save", "load", "join", "checkin", "vote", "share", "challenge",
       "open_agent", "open_booking", "open_experience", "ai_text")
ERRORS = ("bad_args", "budget", "paused", "stopped", "not_joined", "offline", "consent_needed", "unsupported",
          "rate_limited", "cancelled")
# The gateway's answers to ai_text (cloud plan 20261228-1938 phase D; ai-wire.md). The host passes them through.
AI_ERRORS = ("not_enabled", "no_payer", "not_open", "not_sellable", "no_price", "no_terms", "data_not_allowed",
             "credits_limit", "not_available", "unknown", "too_large")
AI_CLASSES = ("text.fast", "text.standard", "text.deep")
AI_PAYERS = ("creator", "member_allowance", "person")
AI_KEYS = ("class", "messages", "system", "max_out", "ref", "conversation")
AI_MAX_MESSAGES = 100
AI_MAX_OUT = 8192          # the model route's cap on output tokens per call
_REF = re.compile(r"[0-9a-f]{32}")
PROFILES = ("local", "ranked", "friend_challenge")
KINDS = ("game", "tool", "house")
MAX_ID = 2_147_483_647
MAX_ARGS = 16 * 1024       # bytes of the args as compact JSON (UTF-8)
MAX_SAVE = 12_000          # bytes of save's `data` as compact JSON (space-wire.md progress_save)
MAX_MOVES = 200
MAX_DEPTH = 32
HOUSE_OPS = ("ready", "open_experience")
# Gameplay requests a profile may not make (budget, D-28): local makes none; ranked makes no challenge.
NOT_IN_PROFILE = {"local": ("start", "finish", "best", "board", "challenge"), "ranked": ("challenge",),
                  "friend_challenge": ()}
# The experience.v1 service an operation needs (SPC-10); without it the host answers `unsupported`.
NEEDS = {"start": "attempts", "finish": "attempts", "best": "attempts", "board": "rankings", "save": "progress",
         "load": "progress", "join": "checkin", "checkin": "checkin", "vote": "vote", "share": "share",
         "challenge": "attempts", "ai_text": "ai"}
# Operations whose args must be exactly {}.
EMPTY = ("ready", "start", "best", "board", "load", "join", "checkin", "share", "challenge")
_ID = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")
_AGENT = re.compile(r"[a-z0-9]+(\.[a-z0-9-]+)+")
_POINTER = re.compile(r"/data/[a-z0-9][a-z0-9_-]*")
# Review M6. Messages per window (a fixed window from its first message): past it the host drops the message and
# answers `rate_limited`, counting each one. The per-operation limits keep a page under the plane's key allowance
# (space-wire.md: 60 operations per 10 minutes); past one the host answers `budget`. Neither resets on a new load.
MSG_LIMIT, MSG_WINDOW_MS = 50, 1000
OP_EVERY_MS = {"save": 10_000, "vote": 10_000, "checkin": 60_000}
# A sheet the person confirms before anything happens: the frame never navigates or shares by itself (M6).
CONFIRM = ("open_agent", "open_booking", "share")


def _plain(v: Any, depth: int = 0) -> bool:
    """A JSON value: finite numbers, Unicode strings (no lone surrogate), nested at most MAX_DEPTH."""
    if depth > MAX_DEPTH:
        return False
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        try:
            return math.isfinite(float(v))  # an integer beyond the double range is Infinity in a browser
        except OverflowError:
            return False
    if isinstance(v, str):
        return not any(0xD800 <= ord(c) <= 0xDFFF for c in v)
    if isinstance(v, list):
        return all(_plain(x, depth + 1) for x in v)
    if isinstance(v, dict):
        return all(isinstance(k, str) and _plain(k) and _plain(x, depth + 1) for k, x in v.items())
    return False


def js_number(x: int | float) -> str:
    """A number as JavaScript's JSON.stringify writes it (Number::toString): 1.0 -> "1", 1e-7 -> "1e-7",
    1e21 -> "1e+21", -0.0 -> "0", 2**60 -> "1152921504606846976" (the double nearest). Python's repr gives the same
    shortest round-trip digits; only the layout differs."""
    f = float(x)
    if f == 0:
        return "0"
    sign = "-" if f < 0 else ""
    r = repr(abs(f))
    mant, _, exp = r.partition("e")
    whole, _, frac = mant.partition(".")
    digits = (whole + frac.rstrip("0")).lstrip("0") if frac != "0" else whole.lstrip("0")
    point = len(whole) + (int(exp) if exp else 0)          # value = 0.<digits> x 10^n with n = point - leading zeros
    lead = len(whole + frac) - len((whole + frac).lstrip("0"))
    n = point - lead
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        out = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return sign + out


def json_bytes(v: Any) -> int:
    """UTF-8 bytes of `JSON.stringify(v)` as a browser writes it (numbers by js_number); v is plain JSON (_plain)."""
    if isinstance(v, bool) or v is None:
        return {True: 4, False: 5, None: 4}[v]
    if isinstance(v, (int, float)):
        return len(js_number(v))
    if isinstance(v, str):
        return len(json.dumps(v, ensure_ascii=False).encode("utf-8"))
    if isinstance(v, list):
        return 2 + sum(json_bytes(x) for x in v) + max(len(v) - 1, 0)
    return 2 + sum(json_bytes(k) + 1 + json_bytes(x) for k, x in v.items()) + max(len(v) - 1, 0)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) or (isinstance(v, float) and v.is_integer())


class Host:
    def __init__(self, profile: str, kind: str = "game", services: list | tuple = (), index: list | tuple = (),
                 agents: list | tuple = (), options: int = 0, confirms: bool = True, ai: dict | None = None,
                 ai_offline: bool = False):
        if profile not in PROFILES or kind not in KINDS:
            raise ValueError("profile or kind")
        self.profile, self.kind = profile, kind
        self.services = set(services)
        self.index, self.agents, self.options = set(index), set(agents), options
        self.confirms = confirms
        self.ai = ai or {}
        self.ai_offline = ai_offline
        self.ai_agreed = False            # the person said yes to the first AI call's sheet (kept across loads)
        self.now = 0                      # ms; moved only by wait()
        self.window_start: int | None = None
        self.window_count = 0
        self.rate_limited = 0             # messages dropped by the message rate limit (counted, M6)
        self.last_op: dict[str, int] = {}  # op -> when it last succeeded (the per-operation limits)
        self.load()

    def load(self) -> None:
        """A new frame document (the first load, a reload or a navigation inside the frame): the ids and the session
        state (paused, an open attempt, joined) start again. The host sends `pause` again if the player is still
        paused. The rate limits do not reset: a reload never buys more messages."""
        self.last_id = 0                  # ids count up: one number, not a growing set of used ids (M6 cap)
        self.paused = False
        self.attempt_open = False
        self.joined = False

    def wait(self, ms: int) -> None:
        self.now += ms

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def _err(self, mid: int, code: str) -> dict:
        return {"fidune": VERSION, "re": mid, "ok": False, "err": code}

    def handle(self, msg: Any) -> dict | None:
        if not isinstance(msg, dict) or "fidune" not in msg:
            return None
        mid = msg.get("id")
        if not _is_int(mid) or not 1 <= mid <= MAX_ID:
            return None
        mid = int(mid)
        if mid <= self.last_id:
            return self._err(mid, "bad_args")
        self.last_id = mid
        if self.window_start is None or self.now - self.window_start >= MSG_WINDOW_MS:
            self.window_start, self.window_count = self.now, 0
        self.window_count += 1
        if self.window_count > MSG_LIMIT:
            self.rate_limited += 1
            return self._err(mid, "rate_limited")
        if msg["fidune"] != VERSION:
            return self._err(mid, "unsupported")
        if set(msg) != {"fidune", "id", "op", "args"} or not isinstance(msg["args"], dict):
            return self._err(mid, "bad_args")
        op, args = msg["op"], msg["args"]
        if op not in OPS:
            return self._err(mid, "unsupported")
        if self.paused and op != "ready":
            return self._err(mid, "paused")
        if self.kind == "house" and op not in HOUSE_OPS:
            return self._err(mid, "unsupported")
        if not _plain(args) or json_bytes(args) > MAX_ARGS:
            return self._err(mid, "bad_args")
        if op in NOT_IN_PROFILE[self.profile]:
            return self._err(mid, "budget")
        if op in NEEDS and NEEDS[op] not in self.services:
            return self._err(mid, "unsupported")
        code = self._args_problem(op, args)
        if code:
            return self._err(mid, code)
        if op in OP_EVERY_MS and op in self.last_op and self.now - self.last_op[op] < OP_EVERY_MS[op]:
            return self._err(mid, "budget")
        if op in CONFIRM and not self.confirms:
            return self._err(mid, "cancelled")
        if op == "ai_text":
            if not self.ai_agreed:
                if not self.confirms:
                    return self._err(mid, "cancelled")
                self.ai_agreed = True
            if self.ai_offline:
                return self._err(mid, "not_available")
        if op in OP_EVERY_MS:
            self.last_op[op] = self.now
        if op == "start":
            self.attempt_open = True
        elif op == "finish":
            self.attempt_open = False
        elif op == "join":
            self.joined = True
        return {"fidune": VERSION, "re": mid, "ok": True}

    def _args_problem(self, op: str, args: dict) -> str | None:
        if op in EMPTY:
            if args:
                return "bad_args"
            if op == "checkin" and not self.joined:
                return "not_joined"
            return None
        if op == "finish":
            moves = args.get("moves")
            if set(args) != {"moves"} or not isinstance(moves, list) or len(moves) > MAX_MOVES:
                return "bad_args"
            for mv in moves:
                if not isinstance(mv, dict) or set(mv) != {"set", "value"} or not isinstance(mv["set"], str) \
                        or not _POINTER.fullmatch(mv["set"]):
                    return "bad_args"
            return None if self.attempt_open else "bad_args"
        if op == "save":
            if set(args) != {"data"} or json_bytes(args["data"]) > MAX_SAVE:
                return "bad_args"
            return None
        if op == "ai_text":
            return self._ai_problem(args)
        if op == "vote":
            o = args.get("option")
            if set(args) != {"option"} or not _is_int(o) or not 0 <= o < self.options:
                return "bad_args"
            return None
        # open_agent / open_booking / open_experience: {id}, an id the Space lists
        i = args.get("id")
        if set(args) != {"id"} or not isinstance(i, str):
            return "bad_args"
        if op == "open_experience":
            return None if _ID.fullmatch(i) and i in self.index else "bad_args"
        return None if _AGENT.fullmatch(i) and len(i) <= 120 and i in self.agents else "bad_args"

    def _ai_problem(self, args: dict) -> str | None:
        """ai_text's arguments: {class, messages, ref} and optionally system, max_out and conversation, nothing else.
        The class is one the entry declares; messages are 1..100 turns {role: user|assistant, content: text}; ref is
        32 hex; conversation (PNM-18: the calls whose cost is rounded together) is 32 hex too."""
        if not set(args) <= set(AI_KEYS) or not {"class", "messages", "ref"} <= set(args):
            return "bad_args"
        if args["class"] not in self.ai.get("classes", ()):
            return "bad_args"
        msgs = args["messages"]
        if not isinstance(msgs, list) or not 1 <= len(msgs) <= AI_MAX_MESSAGES:
            return "bad_args"
        for t in msgs:
            if not isinstance(t, dict) or set(t) != {"role", "content"} or t["role"] not in ("user", "assistant") \
                    or not isinstance(t["content"], str) or not t["content"]:
                return "bad_args"
        if "system" in args and not isinstance(args["system"], str):
            return "bad_args"
        if "max_out" in args and not (_is_int(args["max_out"]) and 1 <= args["max_out"] <= AI_MAX_OUT):
            return "bad_args"
        if not isinstance(args["ref"], str) or not _REF.fullmatch(args["ref"]):
            return "bad_args"
        if "conversation" in args and not (isinstance(args["conversation"], str)
                                           and _REF.fullmatch(args["conversation"])):
            return "bad_args"
        return None
