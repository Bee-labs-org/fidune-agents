"""Reference player for `fidune.experience.v1` experiences (spec/FORMAT.md "Rules and moves", BRD-STU SPC-04/12).

    play(pkg, moves, now, today, joined=False, shared=None, personal=None, started=None)
        -> {"model", "result", "events"}

An attempt is the package plus an ordered list of moves `[{"set": "/data/<input id>", "value": v}]` (at most 200).
Each attempt has an evaluation budget of 200,000 expression nodes (MAX_EVALS, counted as expr.Budget says, over
every evaluation: formulas, rule conditions and values, Today); running out refuses the attempt (`budget`). Each
expression is validated once per attempt, and after a write only the formulas that depend on it (directly or through
other formulas) are recomputed, in dependency order: the result is the same as recomputing every formula.
The app's runtime and the cloud's `attempt_finish` recompute follow the same steps and must give the same answer on
spec/vectors/play-v1.json. No model, no transport, no clock: `now`, `today`, `joined`, `shared` and the device's
`personal` values are inputs. Imports only expr.py and experience.py (a test checks no model code is loaded).

Plausibility (spec/hosted.md, security review 2026-12-20 M7): replaying moves stops a forged score, not forged inputs.
`started` is the attempt's start (the plane's `attempt_start`); when given, `now` must fall within ATTEMPT_WINDOW_S of
it (else code "window"). A hosted ranked or friend-challenge entry must give it. A move to an undeclared field
(`/data/constructor` too) is ignored: fields are looked up in a dict (the TS port: own properties or a Map).
"""

from __future__ import annotations

import copy
import re
from datetime import datetime
from typing import Any

from . import expr
from .experience import Experience, expressions, formula_order, poll_options, value_problem

MAX_MOVES = 200
MAX_EVALS = 200_000
MAX_SCORE = 1_000_000_000
ATTEMPT_WINDOW_S = 1800  # an attempt finishes within 30 minutes of its start (the plane's attempt window)
TIMED_PROFILES = ("ranked", "friend_challenge")
_NOW = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
SHARED_KEYS = ("best", "rank", "checkins", "board", "votes")
MIN_VOTES = 10  # D-12: a poll's counts exist only from 10 votes (cloud `poll_get`)
VOTE_STEP = 5   # counts and total are a snapshot taken when the total reaches 10, 15, 20, ... (no 1-vote differencing)


class PlayError(ValueError):
    """The attempt is refused as a whole (code "moves", "env", "window" or "budget"); a single bad move is only
    ignored."""
    def __init__(self, code: str, message: str):
        super().__init__(f"[{code}] {message}")
        self.code = code


def _norm(v: Any) -> Any:
    """JSON values as every implementation writes them: whole numbers without a fraction, -0 as 0."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


def check_moves(moves: Any) -> None:
    if not isinstance(moves, list):
        raise PlayError("moves", "moves must be a list")
    if len(moves) > MAX_MOVES:
        raise PlayError("moves", f"{len(moves)} moves; at most {MAX_MOVES}")
    for i, mv in enumerate(moves):
        if not isinstance(mv, dict) or set(mv) != {"set", "value"} or not isinstance(mv["set"], str):
            raise PlayError("moves", f"move {i} must be exactly {{set: <pointer>, value}}")


# ---------------------------------------------------------------- env


def _whole(v: Any, lo: int, hi: int) -> bool:
    return expr._isnum(v) and expr.in_range(v) and float(v).is_integer() and lo <= v <= hi


def _now_ok(now: Any) -> bool:
    """RFC 3339 UTC date-time, seconds, no fraction: a real date in 1900..2199 and a real time (no leap second)."""
    if not isinstance(now, str) or not _NOW.fullmatch(now):
        return False
    try:
        datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ")
        expr._date(now[:10])
    except (ValueError, expr._Fail):
        return False
    return True


def _row_ok(r: Any, keys: tuple) -> bool:
    if not isinstance(r, dict) or set(r) != set(keys):
        return False
    if not _whole(r["rank"], 1, MAX_SCORE) or not _whole(r["score"], 0, MAX_SCORE):
        return False
    return "alias" not in keys or (isinstance(r["alias"], str) and 0 < len(r["alias"]) <= expr.MAX_STRING
                                   and expr.text_ok(r["alias"]))


def shared_problem(shared: Any, options: int | None = None) -> str | None:
    """Why `shared` is not the frozen /shared shape (FORMAT.md "Model pointers"), or None. Absent keys read null."""
    if not isinstance(shared, dict):
        return "shared must be an object"
    extra = sorted(set(shared) - set(SHARED_KEYS))
    if extra:
        return f"shared has unknown keys {extra}"
    if "best" in shared and shared["best"] is not None and not _whole(shared["best"], 0, MAX_SCORE):
        return "shared.best is an integer 0..1e9 or null"
    if "rank" in shared and shared["rank"] is not None and not _whole(shared["rank"], 1, MAX_SCORE):
        return "shared.rank is an integer 1..1e9 or null"
    if "checkins" in shared and not _whole(shared["checkins"], 0, 10**15):
        return "shared.checkins is an integer >= 0"
    if "board" in shared:
        b = shared["board"]
        if not isinstance(b, dict) or set(b) != {"rows", "you", "joined"}:
            return "shared.board is exactly {rows, you, joined}"
        if not isinstance(b["rows"], list) or len(b["rows"]) > 50 or \
                not all(_row_ok(r, ("rank", "alias", "score")) for r in b["rows"]):
            return "shared.board.rows is at most 50 {rank, alias, score}"
        if b["you"] is not None and not _row_ok(b["you"], ("rank", "score")):
            return "shared.board.you is {rank, score} or null"
        if not isinstance(b["joined"], bool):
            return "shared.board.joined is a bool"
    if "votes" in shared:
        return _votes_problem(shared["votes"], options)
    return None


def _votes_problem(v: Any, options: int | None) -> str | None:
    """`/shared/votes` = the cloud's `poll_get` answer {counts, total, mine} (W2-09, D-12): counts and total are both
    null below 10 votes, else 2..6 whole counts summing to total >= 10; mine is the person's option index or null."""
    if not isinstance(v, dict) or set(v) != {"counts", "total", "mine"}:
        return "shared.votes is exactly {counts, total, mine}"
    counts, total, mine = v["counts"], v["total"], v["mine"]
    if (counts is None) != (total is None):
        return "shared.votes.counts and total are both null (fewer than 10 votes) or both set"
    if counts is not None:
        if not isinstance(counts, list) or not 2 <= len(counts) <= 6 or \
                not all(_whole(c, 0, 10**15) for c in counts):
            return "shared.votes.counts is 2 to 6 whole numbers >= 0"
        if not _whole(total, MIN_VOTES, 10**15) or sum(int(c) for c in counts) != total:
            return f"shared.votes.total is the sum of the counts and at least {MIN_VOTES}"
        if total % VOTE_STEP:
            return f"shared.votes is a snapshot: total is a multiple of {VOTE_STEP}"
        if options is not None and len(counts) != options:
            return "shared.votes.counts has one count per poll option"
    if mine is not None and (not _whole(mine, 0, 5) or (counts is not None and mine >= len(counts))
                             or (options is not None and mine >= options)):
        return "shared.votes.mine is an option index of this poll, or null"
    return None


def _check_window(m: dict, now: str, started: Any) -> None:
    timed = (m.get("hosted") or {}).get("profile") in TIMED_PROFILES
    if started is None:
        if timed:
            raise PlayError("env", "a ranked or friend-challenge hosted attempt needs started (the attempt's start)")
        return
    if not _now_ok(started):
        raise PlayError("env", "started must be a real UTC date-time such as 2026-12-16T09:25:00Z")
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    seconds = (datetime.strptime(now, fmt) - datetime.strptime(started, fmt)).total_seconds()
    if not 0 <= seconds <= ATTEMPT_WINDOW_S:
        raise PlayError("window", f"the attempt finished {int(seconds)} s after its start; it must finish within "
                        f"0..{ATTEMPT_WINDOW_S} s")


def _check_env(m: dict, now: Any, today: Any, joined: Any, shared: Any, personal: Any, started: Any = None) -> None:
    if not _now_ok(now):
        raise PlayError("env", "now must be a real UTC date-time such as 2026-12-16T09:30:00Z")
    _check_window(m, now, started)
    try:
        expr._date(today)
    except expr._Fail:
        raise PlayError("env", "today must be a real date YYYY-MM-DD in 1900..2199") from None
    if not isinstance(joined, bool) or not isinstance(personal, dict):
        raise PlayError("env", "joined is a bool; personal is an object")
    opts = poll_options(m)
    problem = shared_problem(shared, None if opts is None else len(opts))
    if problem:
        raise PlayError("env", problem)
    fields = {d["id"]: d for d in m.get("data", [])}
    for fid, v in personal.items():
        if fid not in fields or fields[fid]["scope"] != "personal" or (v is not None and value_problem(fields[fid], v)):
            raise PlayError("env", f"personal value '{fid}' is not a valid personal field value")


# ---------------------------------------------------------------- attempt


def _reads(e: Any) -> tuple[set[str], set[str], bool]:
    """(data field ids, formula ids, reads /step) of one expression."""
    data, formulas, step = set(), set(), False
    for p in expr.walk(e):
        segs = p[1:].split("/")
        if segs[0] == "data" and len(segs) > 1:
            data.add(segs[1].replace("~1", "/").replace("~0", "~"))
        elif segs[0] == "formulas" and len(segs) > 1:
            formulas.add(segs[1].replace("~1", "/").replace("~0", "~"))
        elif p == "/step":
            step = True
    return data, formulas, step


class _Attempt:
    def __init__(self, m: dict, now: str, today: str, joined: bool, shared: dict, personal: dict):
        self.m = m
        self.fields = {d["id"]: d for d in m.get("data", [])}
        self.order = formula_order(m)
        self.formula_expr = {f["id"]: f["expr"] for f in m.get("formulas", [])}
        # Validated once: an invalid expression (never in a valid package) evaluates to null without running.
        self.invalid = {id(e) for _, e in expressions(m) if expr.validate(e)}
        self.budget = expr.Budget(MAX_EVALS)
        # Which formulas a write of /data/<id> (or a step change) makes stale, through other formulas too.
        reads = {fid: _reads(e) for fid, e in self.formula_expr.items()}
        self.after_field: dict[str, set[str]] = {}
        self.after_step: set[str] = set()
        for fid in self.order:  # dependency order: a formula's inputs are known before it
            data, formulas, step = reads[fid]
            for d in data:
                self.after_field.setdefault(d, set()).add(fid)
            if step:
                self.after_step.add(fid)
            for g in formulas:
                for stale in [*self.after_field.values(), self.after_step]:
                    if g in stale:
                        stale.add(fid)
        self.stale: set[str] = set(self.order)
        self.data = {fid: _norm(copy.deepcopy(d.get("default"))) for fid, d in self.fields.items()}
        for fid, v in personal.items():
            if v is not None:  # a personal null keeps the field's default
                self.data[fid] = _norm(copy.deepcopy(v))
        self.formulas: dict[str, Any] = {fid: None for fid in self.order}
        self.step = m["steps"][0]["id"] if m.get("steps") else None  # a hosted experience has no steps
        self.revealed: list[str] = []
        self.finished = False
        self.finish_fired = False
        self.events: list[dict] = []
        self.env = {"now": now, "today": today, "joined": joined, "shared": shared}

    def model(self) -> dict:
        return {"data": self.data, "formulas": self.formulas, "content": self.m.get("content", {}),
                "dataset": self.m.get("dataset"), "step": self.step, **self.env}

    def ev(self, e: Any) -> Any:
        if id(e) in self.invalid:
            return None
        return expr.run(e, self.model(), budget=self.budget, checked=True)[0]

    def write(self, fid: str, value: Any) -> None:
        self.data[fid] = _norm(copy.deepcopy(value))
        self.stale |= self.after_field.get(fid, set())
        self.recompute()

    def goto(self, step: str) -> None:
        if step != self.step:
            self.stale |= self.after_step  # recomputed with the next write, as a full recompute would
        self.step = step

    def recompute(self) -> None:
        for fid in self.order:
            if fid in self.stale:
                self.formulas[fid] = self.ev(self.formula_expr[fid])
        self.stale = set()

    def fire(self, on: str) -> None:
        """Rules of one event in declared order; `finish` stops the rest (except inside finish rules)."""
        for i, r in enumerate(self.m.get("rules", [])):
            if r["on"] != on:
                continue
            if "when" in r and not expr._truthy(self.ev(r["when"])):  # a `when` that fails is null: false
                continue
            for a in r["do"]:
                if "set" in a:
                    fid = a["set"].split("/", 2)[2]
                    value = _norm(self.ev(a["value"]))
                    problem = value_problem(self.fields[fid], value)
                    if problem:  # like a move: wrong type (null included) or outside min/max -> not written
                        self.events.append({"type": "ignored", "rule": i, "reason": problem})
                    else:
                        self.write(fid, value)
                elif "reveal" in a:
                    if a["reveal"] not in self.revealed:  # revealing a shown item again does nothing
                        self.revealed.append(a["reveal"])
                        self.events.append({"type": "reveal", "id": a["reveal"]})
                elif on == "finish":
                    continue  # goto and finish do nothing in finish rules
                elif "goto" in a:
                    self.goto(a["goto"])
                    self.events.append({"type": "goto", "step": a["goto"]})
                elif "finish" in a:
                    self.finished = True
                    self.events.append({"type": "finish"})
                    return

    def event(self, on: str) -> None:
        before = self.step
        self.fire(on)
        if not self.finished and self.step != before:
            self.fire("step")  # once; a goto inside step rules does not fire them again
        if self.finished and not self.finish_fired:
            self.finish_fired = True
            self.fire("finish")

    def move(self, i: int, mv: dict) -> None:
        if self.finished:
            self.events.append({"type": "ignored", "move": i, "reason": "finished"})
            return
        p = mv["set"]
        fid = p[len("/data/"):] if p.startswith("/data/") else None
        field_def = self.fields.get(fid) if fid else None
        if field_def is None or not field_def.get("input"):
            self.events.append({"type": "ignored", "move": i, "reason": "not_input"})
            return
        problem = value_problem(field_def, mv["value"])
        if problem:
            self.events.append({"type": "ignored", "move": i, "reason": problem})
            return
        self.write(fid, mv["value"])
        self.event("input")

    def today(self) -> dict | None:
        """SPC-15: each value of the expected type, else null (progress also null outside 0..1)."""
        if "today" not in self.m:
            return None
        t = {k: self.ev(self.m["today"][k]) for k in ("available", "progress", "next_step", "deadline")}
        if not isinstance(t["available"], bool):
            t["available"] = None
        p = t["progress"]
        if not (expr._isnum(p) and 0 <= p <= 1):
            t["progress"] = None
        else:
            t["progress"] = _norm(p)
        if not isinstance(t["next_step"], str):
            t["next_step"] = None
        try:
            expr._date(t["deadline"])
        except expr._Fail:
            t["deadline"] = None
        return t

    def result(self) -> dict:
        score = None
        scoring = self.m.get("scoring")
        if scoring:
            v = self.formulas.get(scoring["score"])
            if expr._isnum(v) and float(v).is_integer() and 0 <= v <= MAX_SCORE:
                score = int(v)
        today = self.today()
        return {"model": {"data": self.data, "formulas": self.formulas, "step": self.step,
                          "revealed": self.revealed},
                "result": {"finished": self.finished, "score": score, "today": today},
                "events": self.events}


def play(pkg: Experience | dict, moves: list, now: str, today: str, joined: bool = False,
         shared: dict | None = None, personal: dict | None = None, started: str | None = None) -> dict:
    """Open the attempt, apply each move, return the model, the result and the events (FORMAT.md steps 1-5).
    The package must already be valid (`package.load` / `experience.build_experience`)."""
    m = pkg.manifest if isinstance(pkg, Experience) else pkg
    if m.get("kind") != "experience":
        raise PlayError("env", "only an experience can be played (not a Space)")
    check_moves(moves)
    shared = {} if shared is None else shared
    personal = {} if personal is None else personal
    _check_env(m, now, today, joined, shared, personal, started)
    a = _Attempt(m, now, today, joined, copy.deepcopy(shared), personal)
    try:
        a.recompute()
        a.event("open")
        for i, mv in enumerate(moves):
            a.move(i, mv)
        return a.result()
    except expr.BudgetExceeded:
        raise PlayError("budget", f"the attempt needs more than {MAX_EVALS} expression evaluations") from None
