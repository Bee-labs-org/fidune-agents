"""Space SDK message vectors (spec/vectors/space-sdk-v1.json), written by vectors.py.

    {"format": "fidune.space-sdk-vectors.v1", "spec": "spec/space-sdk.md", "version": "1",
     "cases": [{name, host: {profile, kind, services, index, agents, options, confirms?},
                msgs: [msg | "pause" | "resume" | "load" | "wait:<ms>"],
                expect: ["ok" | "ignored" | {"err": code}, one per msg that is an SDK message]}]}

"load" is a new frame document (Host.load); "wait:<ms>" moves the host's clock (starts at 0) by that many ms.

spec/vectors/space-sdk-v2.json (fidune.space-sdk-vectors.v2, AG-4): every v1 case, then cases with two more steps:
{"hold": msg} sends msg and keeps an admitted operation running (its reply not sent yet, Host.handle(msg, hold=True));
"done:<op>" sends that reply (Host.done). A second call of a running operation answers `budget`. The SDK version is
still "1": only the vector format is new; space-sdk-v1.json stays as published (tag space-sdk-v1).

The host page (app phase 20), the preview's mock host and `sdk_check.Host` give the same answers. Every expectation
is written by hand; build() raises when sdk_check.py disagrees.
"""

from __future__ import annotations

from typing import Any

from fidune_agents.sdk_check import Host

FORMAT = "fidune.space-sdk-vectors.v1"
V2_FORMAT = "fidune.space-sdk-vectors.v2"
OK, IGN = "ok", "ignored"


def E(code: str) -> dict:
    return {"err": code}


GAME = {"profile": "ranked", "kind": "game", "services": ["attempts", "rankings", "share", "progress", "checkin"],
        "index": ["beelabs.quick-quiz", "beelabs.reaction-tap"], "agents": ["ai.fidune.running-coach"], "options": 0}


def host(**over: Any) -> dict:
    h = dict(GAME)
    h.update(over)
    return h


LOCAL = host(profile="local", services=["share", "progress", "checkin"])
FRIEND = host(profile="friend_challenge")
HOUSE = host(profile="local", kind="house", services=[])
POLL = host(profile="local", services=["vote"], options=3)
_n = [0]


def m(name: str, args: Any = None, /, **over: Any) -> dict:
    _n[0] += 1
    msg = {"fidune": "1", "id": _n[0], "op": name, "args": {} if args is None else args}
    for k, v in over.items():
        if v is None:
            msg.pop(k, None)
        else:
            msg[k] = v
    return msg


def mv(i: int, v: Any) -> dict:
    return {"set": f"/data/r{i}", "value": v}


def cases_src() -> list[tuple[str, dict, list, list]]:
    _n[0] = 0
    return [
        # ---------------------------------------------------------------- envelope
        ("ready", GAME, [m("ready")], [OK]),
        ("not-an-sdk-message", GAME, [{"type": "resize", "h": 300}], [IGN]),
        ("not-an-object", GAME, ["ready"], [IGN]),
        ("id-missing", GAME, [m("ready", id=None)], [IGN]),
        ("id-zero", GAME, [m("ready", id=0)], [IGN]),
        ("id-string", GAME, [m("ready", id="7")], [IGN]),
        ("id-fraction", GAME, [m("ready", id=1.5)], [IGN]),
        ("id-above-2-31", GAME, [m("ready", id=2_147_483_648)], [IGN]),
        ("id-bool", GAME, [m("ready", id=True)], [IGN]),
        ("id-reused", GAME, [{"fidune": "1", "id": 900, "op": "ready", "args": {}},
                             {"fidune": "1", "id": 900, "op": "share", "args": {}}], [OK, E("bad_args")]),
        ("id-reused-after-refusal", GAME, [{"fidune": "1", "id": 901, "op": "nope", "args": {}},
                                           {"fidune": "1", "id": 901, "op": "ready", "args": {}}],
         [E("unsupported"), E("bad_args")]),
        ("version-2", GAME, [m("ready", fidune="2")], [E("unsupported")]),
        ("version-number-1", GAME, [m("ready", fidune=1)], [E("unsupported")]),
        ("unknown-op", GAME, [m("submit_score", {"score": 10})], [E("unsupported")]),
        ("op-not-a-string", GAME, [m("ready", op=["ready"])], [E("unsupported")]),
        ("args-missing", GAME, [m("ready", args=None)], [E("bad_args")]),
        ("args-array", GAME, [m("ready", args=[])], [E("bad_args")]),
        ("extra-envelope-key", GAME, [m("ready", who="me")], [E("bad_args")]),
        ("args-over-16-kib", GAME, [m("save", {"data": "x" * 16400})], [E("bad_args")]),
        ("args-lone-surrogate", GAME, [m("save", {"data": "a\ud800"})], [E("bad_args")]),
        ("args-nested-too-deep", GAME, [m("save", {"data": _deep(40)})], [E("bad_args")]),
        ("args-not-empty", GAME, [m("ready", {"x": 1})], [E("bad_args")]),
        # ---------------------------------------------------------------- moves, not scores (D-27)
        ("ranked-start-finish", GAME, [m("start"), m("finish", {"moves": [mv(1, 250), mv(2, 300)]})], [OK, OK]),
        ("finish-carries-score", GAME, [m("start"), m("finish", {"moves": [mv(1, 250)], "score": 999})],
         [OK, E("bad_args")]),
        ("finish-score-only", GAME, [m("start"), m("finish", {"score": 999})], [OK, E("bad_args")]),
        ("finish-move-to-formula", GAME, [m("start"), m("finish", {"moves": [{"set": "/formulas/score", "value": 9}]})],
         [OK, E("bad_args")]),
        ("finish-move-extra-key", GAME, [m("start"), m("finish", {"moves": [{"set": "/data/r1", "value": 1, "t": 0}]})],
         [OK, E("bad_args")]),
        ("finish-200-moves", GAME, [m("start"), m("finish", {"moves": [mv(1, 250)] * 200})], [OK, OK]),
        ("finish-201-moves", GAME, [m("start"), m("finish", {"moves": [mv(1, 250)] * 201})], [OK, E("bad_args")]),
        ("finish-without-start", GAME, [m("finish", {"moves": []})], [E("bad_args")]),
        ("finish-twice", GAME, [m("start"), m("finish", {"moves": []}), m("finish", {"moves": []})],
         [OK, OK, E("bad_args")]),
        ("best-and-board", GAME, [m("best"), m("board")], [OK, OK]),
        # ---------------------------------------------------------------- budgets per profile (D-28, SPC-11)
        ("local-start", LOCAL, [m("start")], [E("budget")]),
        ("local-finish", LOCAL, [m("finish", {"moves": []})], [E("budget")]),
        ("local-best-board", LOCAL, [m("best"), m("board")], [E("budget"), E("budget")]),
        ("local-challenge", LOCAL, [m("challenge")], [E("budget")]),
        ("local-save-load-share", LOCAL, [m("save", {"data": {"level": 3}}), m("load"), m("share")], [OK, OK, OK]),
        ("ranked-challenge", GAME, [m("challenge")], [E("budget")]),
        ("friend-challenge", FRIEND, [m("challenge"), m("start"), m("finish", {"moves": [mv(1, 400)]})], [OK, OK, OK]),
        # ---------------------------------------------------------------- services (SPC-10)
        ("save-without-progress", host(services=["attempts", "rankings"]), [m("save", {"data": 1})], [E("unsupported")]),
        ("board-without-rankings", host(profile="friend_challenge", services=["attempts"]), [m("board")],
         [E("unsupported")]),
        ("share-without-share", host(services=["attempts", "rankings"]), [m("share")], [E("unsupported")]),
        ("save-12000-bytes", GAME, [m("save", {"data": "x" * 11998})], [OK]),
        ("save-12001-bytes", GAME, [m("save", {"data": "x" * 11999})], [E("bad_args")]),
        # Length is JSON.stringify's: 1.0 is "1", 1e-7 is "1e-7" (spec/space-sdk.md "Argument size").
        ("save-floats-11999-bytes", GAME, [m("save", {"data": [1.0] * 5999})], [OK]),
        ("save-floats-12001-bytes", GAME, [m("save", {"data": [1.0] * 6000})], [E("bad_args")]),
        ("save-exponents-11996-bytes", GAME, [m("save", {"data": [1e-7] * 2399})], [OK]),
        ("save-exponents-12001-bytes", GAME, [m("save", {"data": [1e-7] * 2400})], [E("bad_args")]),
        ("save-extra-key", GAME, [m("save", {"data": 1, "key": "best"})], [E("bad_args")]),
        ("checkin-before-join", GAME, [m("checkin"), m("join"), m("checkin")], [E("not_joined"), OK, OK]),
        ("vote", POLL, [m("vote", {"option": 0}), "wait:10000", m("vote", {"option": 2})], [OK, OK]),
        ("vote-out-of-range", POLL, [m("vote", {"option": 3}), m("vote", {"option": -1})], [E("bad_args"), E("bad_args")]),
        ("vote-not-integer", POLL, [m("vote", {"option": "a"}), m("vote", {"option": 0.5}), m("vote", {"option": True})],
         [E("bad_args"), E("bad_args"), E("bad_args")]),
        ("vote-without-service", GAME, [m("vote", {"option": 0})], [E("unsupported")]),
        # ---------------------------------------------------------------- navigation: ids the Space lists
        ("open-experience", GAME, [m("open_experience", {"id": "beelabs.quick-quiz"})], [OK]),
        ("open-experience-not-indexed", GAME, [m("open_experience", {"id": "other.game"})], [E("bad_args")]),
        ("open-experience-url", GAME, [m("open_experience", {"id": "https://evil.example"})], [E("bad_args")]),
        ("open-agent", GAME, [m("open_agent", {"id": "ai.fidune.running-coach"})], [OK]),
        ("open-booking", GAME, [m("open_booking", {"id": "ai.fidune.running-coach"})], [OK]),
        ("open-agent-not-listed", GAME, [m("open_agent", {"id": "ai.fidune.companion"})], [E("bad_args")]),
        ("open-agent-missing-id", GAME, [m("open_agent", {})], [E("bad_args")]),
        # ---------------------------------------------------------------- house (SPC-24)
        ("house-ready-open", HOUSE, [m("ready"), m("open_experience", {"id": "beelabs.reaction-tap"})], [OK, OK]),
        ("house-start", HOUSE, [m("start")], [E("unsupported")]),
        ("house-save", HOUSE, [m("save", {"data": 1})], [E("unsupported")]),
        ("house-open-agent", HOUSE, [m("open_agent", {"id": "ai.fidune.running-coach"})], [E("unsupported")]),
        ("house-share", HOUSE, [m("share")], [E("unsupported")]),
        # ---------------------------------------------------------------- pause (SPC-09)
        ("paused", GAME, ["pause", m("start"), m("ready"), "resume", m("start")], [E("paused"), OK, OK]),
        ("paused-before-budget", LOCAL, ["pause", m("start")], [E("paused")]),
        # ---------------------------------------------------------------- security review 2026-12-20 (M6, M9)
        # Ids count up within a page load (the host keeps one number, never a growing set); a new frame document
        # (reload or navigation inside the frame) starts them, and the session state, again.
        ("id-lower-than-last", GAME, [{"fidune": "1", "id": 5, "op": "ready", "args": {}},
                                      {"fidune": "1", "id": 4, "op": "ready", "args": {}}], [OK, E("bad_args")]),
        ("id-reset-on-frame-load", GAME, [{"fidune": "1", "id": 1, "op": "ready", "args": {}}, "load",
                                          {"fidune": "1", "id": 1, "op": "ready", "args": {}},
                                          {"fidune": "1", "id": 1, "op": "ready", "args": {}}], [OK, OK, E("bad_args")]),
        ("attempt-closed-by-frame-load", GAME, [m("start"), "load", {"fidune": "1", "id": 1, "op": "finish",
                                                                     "args": {"moves": []}}], [OK, E("bad_args")]),
        ("joined-reset-by-frame-load", GAME, [m("join"), "load", {"fidune": "1", "id": 1, "op": "checkin", "args": {}}],
         [OK, E("not_joined")]),
        ("pause-reset-by-frame-load", GAME, ["pause", m("start"), "load", {"fidune": "1", "id": 1, "op": "start",
                                                                          "args": {}}], [E("paused"), OK]),
        # Message rate: 50 per 1000 ms window, then dropped with rate_limited (counted); the next window is open.
        ("rate-50-per-second", GAME, [{"fidune": "1", "id": i, "op": "ready", "args": {}} for i in range(1, 52)]
         + ["wait:1000", {"fidune": "1", "id": 52, "op": "ready", "args": {}}], [OK] * 50 + [E("rate_limited"), OK]),
        ("rate-window-not-reset-by-load", GAME, [{"fidune": "1", "id": i, "op": "ready", "args": {}} for i in range(1, 51)]
         + ["load", {"fidune": "1", "id": 1, "op": "ready", "args": {}}], [OK] * 50 + [E("rate_limited")]),
        ("rate-ignored-messages-not-counted", GAME, [{"type": "resize"}] * 60 + [m("ready")], [IGN] * 60 + [OK]),
        # Per-operation limits: save and vote once per 10 s, checkin once per 60 s (budget); a refused call does not
        # count; a frame load does not reset them.
        ("save-every-10-s", GAME, [m("save", {"data": 1}), "wait:9999", m("save", {"data": 2}), "wait:1",
                                   m("save", {"data": 3})], [OK, E("budget"), OK]),
        ("save-limit-not-reset-by-load", GAME, [m("save", {"data": 1}), "load",
                                                {"fidune": "1", "id": 1, "op": "save", "args": {"data": 2}}],
         [OK, E("budget")]),
        ("save-bad-args-not-counted", GAME, [m("save", {"data": 1, "x": 2}), m("save", {"data": 1})], [E("bad_args"), OK]),
        ("vote-every-10-s", POLL, [m("vote", {"option": 0}), "wait:5000", m("vote", {"option": 1})], [OK, E("budget")]),
        ("checkin-every-60-s", GAME, [m("join"), m("checkin"), "wait:59999", m("checkin"), "wait:1", m("checkin")],
         [OK, OK, E("budget"), OK]),
        ("ready-and-load-not-limited", GAME, [m("ready"), m("load"), m("ready"), m("load")], [OK, OK, OK, OK]),
        # Confirmation sheets: open_agent, open_booking and share happen only after the person confirms.
        ("open-agent-declined", host(confirms=False), [m("open_agent", {"id": "ai.fidune.running-coach"})],
         [E("cancelled")]),
        ("open-booking-declined", host(confirms=False), [m("open_booking", {"id": "ai.fidune.running-coach"})],
         [E("cancelled")]),
        ("share-declined", host(confirms=False), [m("share")], [E("cancelled")]),
        ("open-experience-no-sheet", host(confirms=False), [m("open_experience", {"id": "beelabs.quick-quiz"})], [OK]),
        ("declined-after-checks", host(confirms=False), [m("open_agent", {"id": "ai.fidune.companion"})], [E("bad_args")]),
        # Own-property lookups (M9): names of Object.prototype are never ops, services, ids or list members.
        ("op-constructor", GAME, [m("constructor"), m("__proto__"), m("toString"), m("hasOwnProperty")],
         [E("unsupported")] * 4),
        ("open-experience-constructor", GAME, [m("open_experience", {"id": "constructor"})], [E("bad_args")]),
        ("open-agent-proto", GAME, [m("open_agent", {"id": "a.__proto__"})], [E("bad_args")]),
        ("args-proto-key", GAME, [m("ready", {"__proto__": 1})], [E("bad_args")]),
        ("save-proto-key-data", GAME, [m("save", {"data": {"__proto__": {"x": 1}, "constructor": 2}})], [OK]),
    ]


def hold(msg: dict) -> dict:
    return {"hold": msg}


def cases_v2_src() -> list[tuple[str, dict, list, list]]:
    """AG-4: an operation runs from its admission until its reply is sent (the plane's answer, or the person's tap on
    a sheet). A second call of the same operation meanwhile is `budget`; other operations run beside it."""
    _n[0] = 1000
    return [
        ("running-board-twice", GAME, [hold(m("board")), m("board")], [OK, E("budget")]),
        ("running-board-done", GAME, [hold(m("board")), "done:board", m("board")], [OK, OK]),
        ("running-best-twice", GAME, [hold(m("best")), m("best"), "done:best", m("best")], [OK, E("budget"), OK]),
        ("running-start-twice", GAME, [hold(m("start")), m("start")], [OK, E("budget")]),
        # The first finish closes the attempt when it is admitted, so a second one has no attempt (step 13 first).
        ("running-finish-twice", GAME, [m("start"), hold(m("finish", {"moves": []})), m("finish", {"moves": []})],
         [OK, OK, E("bad_args")]),
        ("running-load-twice", GAME, [hold(m("load")), m("load")], [OK, E("budget")]),
        ("running-ready-twice", GAME, [hold(m("ready")), m("ready")], [OK, E("budget")]),
        ("running-share-sheet-open", GAME, [hold(m("share")), m("share")], [OK, E("budget")]),
        ("running-open-agent-sheet-open", GAME, [hold(m("open_agent", {"id": "ai.fidune.running-coach"})),
                                                 m("open_agent", {"id": "ai.fidune.running-coach"})], [OK, E("budget")]),
        ("running-other-ops-overlap", GAME, [hold(m("board")), m("best"), m("load"), m("share")], [OK, OK, OK, OK]),
        ("running-save-limit-first", GAME, [hold(m("save", {"data": 1})), m("save", {"data": 2})], [OK, E("budget")]),
        ("running-not-reset-by-load", GAME, [hold(m("board")), "load",
                                            {"fidune": "1", "id": 1, "op": "board", "args": {}}], [OK, E("budget")]),
        ("running-not-reset-by-wait", GAME, [hold(m("board")), "wait:60000", m("board")], [OK, E("budget")]),
        ("running-refused-is-not-running", GAME, ["pause", hold(m("board")), "resume", m("board")], [E("paused"), OK]),
        ("running-declined-is-not-running", host(confirms=False), [hold(m("share")), m("share")],
         [E("cancelled"), E("cancelled")]),
        ("running-checks-before", GAME, [hold(m("board")), m("board", {"x": 1})], [OK, E("bad_args")]),
        ("running-after-done-limits-stay", GAME, [hold(m("save", {"data": 1})), "done:save", m("save", {"data": 2})],
         [OK, E("budget")]),
    ]


def _deep(n: int) -> Any:
    v: Any = 1
    for _ in range(n):
        v = [v]
    return v


def _run(h: dict, msgs: list) -> list:
    host = Host(**h)
    out = []
    for msg in msgs:
        if msg in ("pause", "resume", "load"):
            getattr(host, msg)()
            continue
        if isinstance(msg, str) and msg.startswith("wait:"):
            host.wait(int(msg[5:]))
            continue
        if isinstance(msg, str) and msg.startswith("done:"):
            host.done(msg[5:])
            continue
        if isinstance(msg, dict) and set(msg) == {"hold"}:
            r = host.handle(msg["hold"], hold=True)
            out.append(IGN if r is None else OK if r["ok"] else {"err": r["err"]})
            continue
        r = host.handle(msg)
        out.append(IGN if r is None else OK if r["ok"] else {"err": r["err"]})
    return out


def cases(v2: bool = False) -> list[dict]:
    out, names = [], set()
    for name, h, msgs, want in cases_src() + (cases_v2_src() if v2 else []):
        if name in names:
            raise AssertionError(f"duplicate sdk vector {name}")
        names.add(name)
        got = _run(h, msgs)
        if got != want:
            raise AssertionError(f"sdk vector {name}: want {want}, sdk_check gave {got}")
        out.append({"name": name, "host": h, "msgs": msgs, "expect": want})
    return out


def doc() -> dict:
    from fidune_agents import sdk_check as s
    return {"format": FORMAT, "spec": "spec/space-sdk.md", "version": s.VERSION,
            "limits": {"args_bytes": s.MAX_ARGS, "save_bytes": s.MAX_SAVE, "moves": s.MAX_MOVES, "id_max": s.MAX_ID,
                       "depth": s.MAX_DEPTH, "messages_per_window": s.MSG_LIMIT, "window_ms": s.MSG_WINDOW_MS,
                       "op_every_ms": s.OP_EVERY_MS},
            "cases": cases()}


def doc_v2() -> dict:
    d = doc()
    d["format"] = V2_FORMAT
    d["cases"] = cases(v2=True)
    return d
