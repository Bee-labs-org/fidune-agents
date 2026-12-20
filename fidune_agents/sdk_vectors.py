"""Space SDK message vectors (spec/vectors/space-sdk-v1.json), written by vectors.py.

    {"format": "fidune.space-sdk-vectors.v1", "spec": "spec/space-sdk.md", "version": "1",
     "cases": [{name, host: {profile, kind, services, index, agents, options}, msgs: [msg | "pause" | "resume"],
                expect: ["ok" | "ignored" | {"err": code}, one per msg that is not "pause"/"resume"]}]}

The host page (app phase 20), the preview's mock host and `sdk_check.Host` give the same answers. Every expectation
is written by hand; build() raises when sdk_check.py disagrees.
"""

from __future__ import annotations

from typing import Any

from .sdk_check import Host

FORMAT = "fidune.space-sdk-vectors.v1"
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
        ("vote", POLL, [m("vote", {"option": 0}), m("vote", {"option": 2})], [OK, OK]),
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
        if msg == "pause":
            host.pause()
            continue
        if msg == "resume":
            host.resume()
            continue
        r = host.handle(msg)
        out.append(IGN if r is None else OK if r["ok"] else {"err": r["err"]})
    return out


def cases() -> list[dict]:
    out, names = [], set()
    for name, h, msgs, want in cases_src():
        if name in names:
            raise AssertionError(f"duplicate sdk vector {name}")
        names.add(name)
        got = _run(h, msgs)
        if got != want:
            raise AssertionError(f"sdk vector {name}: want {want}, sdk_check gave {got}")
        out.append({"name": name, "host": h, "msgs": msgs, "expect": want})
    return out


def doc() -> dict:
    from . import sdk_check as s
    return {"format": FORMAT, "spec": "spec/space-sdk.md", "version": s.VERSION,
            "limits": {"args_bytes": s.MAX_ARGS, "save_bytes": s.MAX_SAVE, "moves": s.MAX_MOVES, "id_max": s.MAX_ID,
                       "depth": s.MAX_DEPTH},
            "cases": cases()}
