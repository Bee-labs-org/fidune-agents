"""The host side of spec/space-sdk.md v1: which frame -> host messages the Fidune host page answers, and how.

    host = Host(profile="ranked", kind="game", services=["attempts", "rankings"], index=[...], agents=[...])
    host.handle(msg) -> None (ignored: not an SDK message, no id to answer) | {"fidune": "1", "re": id, "ok": True}
                        | {"fidune": "1", "re": id, "ok": False, "err": code}

The reference for the app's host page (app phase 20, `PlayerHost.js`), the preview's mock host
(`fidune_agents/preview_mock.js`) and spec/vectors/space-sdk-v1.json. It decides ok/err before any request: the
budget per profile (D-28, SPC-11), the house's two operations (SPC-24), the services the experience declares
(SPC-10) and the argument shapes (a `finish` never carries a score, D-27). The values of an ok reply come from the
plane (space-wire.md) or the app; here an ok reply has no `value`. No network, no clock.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

VERSION = "1"
OPS = ("ready", "start", "finish", "best", "board", "save", "load", "join", "checkin", "vote", "share", "challenge",
       "open_agent", "open_booking", "open_experience")
ERRORS = ("bad_args", "budget", "paused", "stopped", "not_joined", "offline", "consent_needed", "unsupported")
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
         "challenge": "attempts"}
# Operations whose args must be exactly {}.
EMPTY = ("ready", "start", "best", "board", "load", "join", "checkin", "share", "challenge")
_ID = re.compile(r"[a-z0-9][a-z0-9.-]{0,63}")
_AGENT = re.compile(r"[a-z0-9]+(\.[a-z0-9-]+)+")
_POINTER = re.compile(r"/data/[a-z0-9][a-z0-9_-]*")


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
                 agents: list | tuple = (), options: int = 0):
        if profile not in PROFILES or kind not in KINDS:
            raise ValueError("profile or kind")
        self.profile, self.kind = profile, kind
        self.services = set(services)
        self.index, self.agents, self.options = set(index), set(agents), options
        self.ids: set[int] = set()
        self.paused = False
        self.attempt_open = False
        self.joined = False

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
        if mid in self.ids:
            return self._err(mid, "bad_args")
        self.ids.add(mid)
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
