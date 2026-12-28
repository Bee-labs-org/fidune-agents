"""Space SDK message vectors (spec/vectors/space-sdk-v1.json, frozen; spec/vectors/space-sdk-ai-v1.json, the ai_text
cases of 2026-12-28), written by vectors.py.

    {"format": "fidune.space-sdk-vectors.v1", "spec": "spec/space-sdk.md", "version": "1",
     "cases": [{name, host: {profile, kind, services, index, agents, options, confirms?, ai?, ai_offline?},
                msgs: [msg | "pause" | "resume" | "load" | "wait:<ms>"],
                expect: ["ok" | "ignored" | {"err": code}, one per msg that is an SDK message]}]}

"load" is a new frame document (Host.load); "wait:<ms>" moves the host's clock (starts at 0) by that many ms.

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
# SPC-36 (alpha, off by default): `ai` is the entry's {classes, payer}; ai_offline is a host with no AI behind it.
AI = host(services=["attempts", "rankings", "ai"], ai={"classes": ["text.fast", "text.standard"], "payer": "creator"})
AI_OFF = dict(AI, ai_offline=True)
REF = "0123456789abcdef0123456789abcdef"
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


def ai(**over: Any) -> dict:
    a = {"class": "text.fast", "messages": [{"role": "user", "content": "Give me a hint."}], "ref": REF}
    for k, v in over.items():
        if v is None:
            a.pop(k, None)
        else:
            a[k] = v
    return a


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


def ai_cases_src() -> list[tuple[str, dict, list, list]]:
    """ai_text (2026-12-28): spec/vectors/space-sdk-ai-v1.json, a file of its own (space-sdk-v1.json is frozen)."""
    _n[0] = 0
    return [
        # ---------------------------------------------------------------- ai_text (SPC-36, alpha, off by default)
        # The host passes a well-formed call to Fidune's AI gateway and its answer back; the checks here run first.
        ("ai-text", AI, [m("ai_text", ai()), m("ai_text", ai(**{"class": "text.standard"}, system="Be brief.",
                                                                max_out=200))], [OK, OK]),
        ("ai-text-conversation", AI, [m("ai_text", ai(messages=[{"role": "user", "content": "Hi"},
                                                               {"role": "assistant", "content": "Hello"},
                                                               {"role": "user", "content": "A hint?"}]))], [OK]),
        ("ai-text-undeclared-class", AI, [m("ai_text", ai(**{"class": "text.deep"}))], [E("bad_args")]),
        ("ai-text-model-name", AI, [m("ai_text", ai(**{"class": "gpt-x"})), m("ai_text", ai(model="gpt-x"))],
         [E("bad_args"), E("bad_args")]),
        ("ai-text-no-key-or-url", AI, [m("ai_text", ai(key="sk-x")), m("ai_text", ai(url="https://api.example"))],
         [E("bad_args"), E("bad_args")]),
        ("ai-text-missing", AI, [m("ai_text", ai(**{"class": None})), m("ai_text", ai(messages=None)),
                                 m("ai_text", ai(ref=None))], [E("bad_args")] * 3),
        ("ai-text-ref-shape", AI, [m("ai_text", ai(ref="0123")), m("ai_text", ai(ref=REF.upper())),
                                   m("ai_text", ai(ref=7))], [E("bad_args")] * 3),
        ("ai-text-messages-shape", AI, [m("ai_text", ai(messages=[])),
                                        m("ai_text", ai(messages=[{"role": "system", "content": "x"}])),
                                        m("ai_text", ai(messages=[{"role": "user", "content": ""}])),
                                        m("ai_text", ai(messages=[{"role": "user", "content": "x", "name": "a"}])),
                                        m("ai_text", ai(messages="Give me a hint."))], [E("bad_args")] * 5),
        ("ai-text-100-messages", AI, [m("ai_text", ai(messages=[{"role": "user", "content": "x"}] * 100))], [OK]),
        ("ai-text-101-messages", AI, [m("ai_text", ai(messages=[{"role": "user", "content": "x"}] * 101))],
         [E("bad_args")]),
        ("ai-text-max-out", AI, [m("ai_text", ai(max_out=8192)), m("ai_text", ai(max_out=8193)),
                                 m("ai_text", ai(max_out=0)), m("ai_text", ai(max_out=1.5))],
         [OK, E("bad_args"), E("bad_args"), E("bad_args")]),
        ("ai-text-system-not-text", AI, [m("ai_text", ai(system=["x"]))], [E("bad_args")]),
        ("ai-text-over-16-kib", AI, [m("ai_text", ai(messages=[{"role": "user", "content": "x" * 16400}]))],
         [E("bad_args")]),
        ("ai-text-without-service", GAME, [m("ai_text", ai())], [E("unsupported")]),
        ("ai-text-in-a-house", HOUSE, [m("ai_text", ai())], [E("unsupported")]),
        ("ai-text-paused", AI, ["pause", m("ai_text", ai())], [E("paused")]),
        # The first call shows what is sent and to whom; no sheet again after a yes, also after a frame load.
        ("ai-text-declined", host(services=["ai"], ai={"classes": ["text.fast"], "payer": "person"}, confirms=False),
         [m("ai_text", ai()), m("ai_text", ai())], [E("cancelled"), E("cancelled")]),
        # PNM-18: an optional conversation (32 hex) groups the calls whose cost the ledger rounds together.
        ("ai-text-conversation-id", AI, [m("ai_text", ai(conversation="fedcba9876543210fedcba9876543210")),
                                         m("ai_text", ai(conversation="fedcba98")),
                                         m("ai_text", ai(conversation="FEDCBA9876543210FEDCBA9876543210")),
                                         m("ai_text", ai(conversation=12))], [OK] + [E("bad_args")] * 3),
        ("ai-text-not-limited", AI, [m("ai_text", ai()), m("ai_text", ai()), "load",
                                     {"fidune": "1", "id": 1, "op": "ai_text", "args": ai()}], [OK, OK, OK]),
        # No AI behind the host (the preview, a device without its model in local mode): not_available, never a
        # silent fallback to some other AI.
        ("ai-text-not-available", AI_OFF, [m("ai_text", ai())], [E("not_available")]),
        ("ai-text-not-available-after-checks", AI_OFF, [m("ai_text", ai(**{"class": "text.deep"}))], [E("bad_args")]),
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
        r = host.handle(msg)
        out.append(IGN if r is None else OK if r["ok"] else {"err": r["err"]})
    return out


def cases(src=cases_src) -> list[dict]:
    out, names = [], set()
    for name, h, msgs, want in src():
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
                       "depth": s.MAX_DEPTH, "messages_per_window": s.MSG_LIMIT, "window_ms": s.MSG_WINDOW_MS,
                       "op_every_ms": s.OP_EVERY_MS},
            "cases": cases()}


def doc_ai() -> dict:
    """The ai_text cases: same format and limits as space-sdk-v1.json; the host's `ai` and `ai_offline` settings."""
    d = doc()
    d["cases"] = cases(ai_cases_src)
    return d
