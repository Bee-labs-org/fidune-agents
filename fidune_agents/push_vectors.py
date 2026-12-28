"""Upload-plan vectors (spec/vectors/push-v1.json), written by vectors.py: what `fidune-agents push` sends through the
builder door's `upload_draft` for a bundle, so the cloud (builder door, hosted pipeline) and the portal's
`hosted-upload.js` can check they declare, cut and digest the same files the same way (SBA-08: the same files give
the same draft digest through the CLI, the connector and the portal).

    {"format": "fidune.push-vectors.v1", "spec": "spec/push.md", "version": "push-v1", "part": 753664,
     "max_parts": 8, "call_raw_bytes": 753664, "call_files": 200,
     "cases": [{name, files: {path: b64 | {"$repeat": b64, "times": n}},
                expect: {declare: [{path, sha, bytes}], parts: [{path, parts, sizes: [n], sha256: [hex]}],
                         calls: [[{path, part, parts, bytes}]], digest}}]}

`declare` is the begin call's `files` (every file, `hosted.json` included, sorted by path bytewise); `parts` cuts each
file at `part` bytes (`parts = max(1, ceil(bytes / part))`, every part but the last exactly `part`); `calls` are the
continue calls when the server needs every file (parts packed in path then part order, at most `call_raw_bytes` raw
bytes and `call_files` entries a call); `digest` is the release digest (`hosted.scan`, spec/hosted.md). Every
expected part count and digest equality below is written by hand; build() raises when remote.py disagrees.
"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

from . import hosted, remote
from .hosted_vectors import PNG, Rep, _b64, man

FORMAT = "fidune.push-vectors.v1"
ROOT = Path(__file__).resolve().parent.parent
STARTER = ROOT / "skills" / "fidune-studio" / "starters" / "reaction-game" / "bundle"
HTML = (b'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Push</title>\n'
        b'<script src="game.js" defer></script>\n</head>\n<body>\n<p id="say">Ready</p>\n</body>\n</html>\n')
JS = b'document.getElementById("say").textContent = "Tap to start";\n'
P64 = PNG + b"\x00" * (64 - len(PNG))  # 64 bytes; 753664 = 64 * 11776


def _base(**extra: Any) -> dict:
    return {"hosted.json": man(), "index.html": HTML, "game.js": JS, **extra}


# push-v1.json is frozen (tag push-v1): its starter case keeps the first released SDK v1 client, which the starter
# carried then. The starter itself now carries the client with Fidune.ai (2026-12-28, SPC-36).
FIRST_V1_CLIENT = ROOT / "sdk" / "released" / "fidune-space-v1.0.js"


def _starter() -> dict:
    files = dict(hosted.read_dir(STARTER))
    files["fidune-space.js"] = FIRST_V1_CLIENT.read_bytes()
    return {p: b for p, b in sorted(files.items())}


# (name, files, {path: expected part count}, expected number of continue calls)
CASES: list[tuple[str, dict, dict, int]] = [
    ("starter-reaction-game", _starter(), {"fidune-space.js": 1, "game.js": 1, "hosted.json": 1, "index.html": 1,
                                            "style.css": 1}, 1),
    ("file-exactly-one-part", _base(**{"img/a.png": Rep(P64, 11776)}), {"img/a.png": 1}, 3),
    ("file-over-a-part-two-parts", _base(**{"img/a.png": Rep(P64, 11776), "sound/b.mp3": Rep(b"ID3" + b"\x00" * 1021, 737)}),
     {"img/a.png": 1, "sound/b.mp3": 2}, 5),
    ("file-of-4-mib-six-parts", _base(**{"music.mp3": Rep(b"ID3" + b"\x00" * 1021, 4096)}), {"music.mp3": 6}, 7),
    ("empty-file-is-one-empty-part", _base(**{"data/empty.txt": b""}), {"data/empty.txt": 1}, 1),
    ("paths-sorted-bytewise", _base(**{"B.js": JS, "a.js": JS, "img/Z.png": PNG, "img/a.png": PNG, "_x.js": JS}),
     {"B.js": 1, "a.js": 1, "_x.js": 1}, 1),
    ("two-hundred-files-two-calls", _base(**{f"lib/m{i:03d}.js": JS for i in range(198)}), {"lib/m000.js": 1}, 2),
]


def case(name: str, fs: dict, want_parts: dict, want_calls: int) -> dict:
    plain = {p: (v.bytes() if isinstance(v, Rep) else v) for p, v in fs.items()}
    plan = remote.plan_of(plain)
    declare = plan["declare"]
    if [d["path"] for d in declare] != sorted(plain, key=lambda s: s.encode()):
        raise AssertionError(f"push vector {name}: declare is not every file sorted bytewise")
    parts = []
    for d in declare:
        chunks = plan["parts"][d["path"]]
        if b"".join(chunks) != plain[d["path"]] or any(len(c) != remote.PART for c in chunks[:-1]):
            raise AssertionError(f"push vector {name}: {d['path']} is not cut at PART")
        if d["path"] in want_parts and len(chunks) != want_parts[d["path"]]:
            raise AssertionError(f"push vector {name}: {d['path']} want {want_parts[d['path']]} parts, got {len(chunks)}")
        parts.append({"path": d["path"], "parts": len(chunks), "sizes": [len(c) for c in chunks],
                      "sha256": [hashlib.sha256(c).hexdigest() for c in chunks]})
    calls = [[{"path": e["path"], "part": e["part"], "parts": e["parts"], "bytes": len(base64.b64decode(e["b64"]))}
              for e in batch] for batch in remote.batches(plan["parts"], [d["path"] for d in declare])]
    if len(calls) != want_calls:
        raise AssertionError(f"push vector {name}: want {want_calls} continue calls, got {len(calls)}")
    for c in calls:
        if sum(e["bytes"] for e in c) > remote.CALL_RAW or len(c) > remote.MAX_CALL_FILES:
            raise AssertionError(f"push vector {name}: a call over the body budget")
    if plan["digest"] != hosted.scan(plain).digest:
        raise AssertionError(f"push vector {name}: the plan's digest is not hosted.scan's")
    return {"name": name, "files": {p: _b64(v) for p, v in fs.items()},
            "expect": {"declare": declare, "parts": parts, "calls": calls, "digest": plan["digest"]}}


def cases() -> list[dict]:
    out = [case(*c) for c in CASES]
    names = [c["name"] for c in out]
    if len(set(names)) != len(names):
        raise AssertionError("duplicate push vector names")
    return out


def doc() -> dict:
    return {"format": FORMAT, "spec": "spec/push.md", "version": "push-v1", "part": remote.PART,
            "max_parts": remote.MAX_PARTS, "call_raw_bytes": remote.CALL_RAW, "call_files": remote.MAX_CALL_FILES,
            "cases": cases()}


# ------------------------------------------------------------------ push-v2: per-part `need` (builder-wire v1.4)
#
# spec/vectors/push-v2.json (push-v1.json stays as pinned): what the CLI sends for a `need` that names parts
# (`path#<part>`, 0-based; builder-wire v1.4 `parts: true`), and what the door answers as `need` for a draft whose
# store holds some parts. W5 phase 22 (D-63); SBA-08 (the same files give the same digest however they were resumed).
#
#     {"format": "fidune.push-vectors.v2", "spec": "spec/push.md", "version": "push-v2", "wire": "builder-wire v1.4",
#      "part", "max_parts", "call_raw_bytes", "call_files", "held_hours": 23,
#      "sets": {name: {files, declare, parts: {path: n}, digest, same_as?}},
#      "cases": [{kind: "need", name, set, need, expect: {calls: [[{path, part, parts, bytes}]]} | {refuse: code}},
#                {kind: "server", name, set, held: [path], held_parts: {path: [[part, age_hours]]}, need, need_v13}]}
#
# `need` cases: the CLI's continue calls for a server `need` (remote.batches): a bare path is every part of the file,
# `path#<n>` one part (`0 <= n < parts`, decimal without leading zeros); duplicates dropped; path (bytes) then part
# order; the same packing as push-v1. Any bad entry refuses the whole list before anything is sent: `malformed` (not a
# list of strings), `undeclared` (a path the begin call did not declare), `no_part` (a part the file does not have).
# `server` cases: the door's `need` for an open draft with `parts: true` (`need`) and without (`need_v13`), when the
# store holds the files `held` whole and the parts `held_parts`, each stored `age_hours` ago (a mark older than
# `held_hours` is not held). Every expectation is written by hand; build() raises when remote.py disagrees with a
# `need` case; tests/test_push_v2.py replays the `server` cases on the fake door (tests/fake_builder.py).

FORMAT_V2 = "fidune.push-vectors.v2"
MP3 = b"ID3" + b"\x00" * 1021  # 1 KiB

SETS_V2: dict[str, tuple[dict, dict, str | None]] = {
    # name: (files, {path: expected part count}, the push-v1 case with the same files)
    "mixed": (_base(**{"img/a.png": Rep(P64, 11776), "music.mp3": Rep(MP3, 2900), "sound/b.mp3": Rep(MP3, 737)}),
              {"game.js": 1, "hosted.json": 1, "img/a.png": 1, "index.html": 1, "music.mp3": 4, "sound/b.mp3": 2},
              None),
    "six-parts": (_base(**{"music.mp3": Rep(MP3, 4096)}), {"game.js": 1, "hosted.json": 1, "index.html": 1,
                                                          "music.mp3": 6}, "file-of-4-mib-six-parts"),
}

M, S = "music.mp3", "sound/b.mp3"
# (name, set, need, the (path, part) entries sent in order and the number of calls | the refusal code)
NEED_V2: list[tuple[str, str, Any, Any]] = [
    ("v13-whole-files", "mixed", [S, M], ([(M, 0), (M, 1), (M, 2), (M, 3), (S, 0), (S, 1)], 6)),
    ("stopped-after-part-1-of-4", "mixed", [f"{M}#1", f"{M}#2", f"{M}#3"], ([(M, 1), (M, 2), (M, 3)], 3)),
    ("mixed-whole-and-parts", "mixed", ["index.html", f"{M}#3", S, "game.js"],
     ([("game.js", 0), ("index.html", 0), (M, 3), (S, 0), (S, 1)], 3)),
    ("bare-path-means-every-part", "mixed", [f"{M}#2", M], ([(M, 0), (M, 1), (M, 2), (M, 3)], 4)),
    ("duplicates-dropped-path-then-part", "mixed", [f"{S}#1", f"{M}#3", f"{S}#1", f"{M}#2", f"{M}#3"],
     ([(M, 2), (M, 3), (S, 1)], 2)),
    ("last-part-only", "mixed", [f"{M}#3"], ([(M, 3)], 1)),
    ("one-part-file-as-part-0", "mixed", ["img/a.png#0"], ([("img/a.png", 0)], 1)),
    ("nothing-needed", "mixed", [], ([], 0)),
    ("six-parts-stopped-at-part-2", "six-parts", [f"{M}#2", f"{M}#3", f"{M}#4", f"{M}#5"],
     ([(M, 2), (M, 3), (M, 4), (M, 5)], 4)),
    ("part-past-the-last", "mixed", [f"{M}#4"], "no_part"),
    ("part-of-a-one-part-file", "mixed", ["img/a.png#1"], "no_part"),
    ("part-with-leading-zero", "mixed", [f"{M}#01"], "no_part"),
    ("part-negative", "mixed", [f"{M}#-1"], "no_part"),
    ("part-empty", "mixed", [f"{M}#"], "no_part"),
    ("part-not-decimal", "mixed", [f"{M}#1.0"], "no_part"),
    ("part-with-space", "mixed", [f"{M}# 1"], "no_part"),
    ("part-non-ascii-digit", "mixed", [f"{M}#\uff11"], "no_part"),
    ("part-huge", "mixed", [f"{M}#" + "9" * 30], "no_part"),
    ("one-bad-entry-refuses-the-list", "mixed", ["game.js", f"{M}#9"], "no_part"),
    ("undeclared-path", "mixed", ["nope.js"], "undeclared"),
    ("undeclared-path-part", "mixed", ["nope.js#0"], "undeclared"),
    ("two-hashes", "mixed", [f"{M}#1#2"], "undeclared"),
    ("hash-only", "mixed", ["#0"], "undeclared"),
    ("need-not-a-list", "mixed", M, "malformed"),
    ("entry-not-a-string", "mixed", [M, 3], "malformed"),
    ("entry-null", "mixed", [None], "malformed"),
]

SMALL = ["game.js", "hosted.json", "img/a.png", "index.html"]
# (name, set, held whole, held parts {path: [[part, age_hours]]}, need with `parts: true`, need without)
SERVER_V2: list[tuple[str, str, list, dict, list, list]] = [
    ("nothing-held", "mixed", [], {}, SMALL + [M, S], SMALL + [M, S]),
    ("stopped-after-part-1-of-4", "mixed", SMALL, {M: [[0, 0]]}, [f"{M}#1", f"{M}#2", f"{M}#3", S], [M, S]),
    ("parts-of-two-files", "mixed", SMALL, {M: [[0, 1], [1, 1], [2, 1]], S: [[0, 2]]}, [f"{M}#3", f"{S}#1"], [M, S]),
    ("gap-in-held-parts", "mixed", ["hosted.json"], {M: [[0, 0], [2, 0]]},
     ["game.js", "img/a.png", "index.html", f"{M}#1", f"{M}#3", S], ["game.js", "img/a.png", "index.html", M, S]),
    ("last-part-held-is-still-listed", "mixed", SMALL + [S], {M: [[3, 0]]},
     [f"{M}#0", f"{M}#1", f"{M}#2", f"{M}#3"], [M]),
    ("mark-older-than-23-h-is-not-held", "mixed", SMALL + [S], {M: [[0, 23.5], [1, 22.5]]},
     [f"{M}#0", f"{M}#2", f"{M}#3"], [M]),
    ("every-mark-old-is-the-whole-file", "mixed", SMALL + [S], {M: [[0, 24], [1, 30]]}, [M], [M]),
    ("nothing-needed", "mixed", SMALL + [M, S], {}, [], []),
    ("six-parts-stopped-at-part-2", "six-parts", ["game.js", "hosted.json", "index.html"], {M: [[0, 0], [1, 0]]},
     [f"{M}#2", f"{M}#3", f"{M}#4", f"{M}#5"], [M]),
]

REFUSALS = {"malformed": remote.NEED_MALFORMED, "undeclared": remote.NEED_UNDECLARED, "no_part": remote.NEED_NO_PART}


def refusal(parts: dict, need: Any) -> str | None:
    """The push-v2 code of remote.need_parts' refusal of `need`, or None when it is taken."""
    try:
        remote.need_parts(parts, need)
    except remote.RemoteError as e:
        for code, msg in REFUSALS.items():
            if e.message.startswith(msg):
                return code
        raise
    return None


def sets_v2() -> tuple[dict, dict]:
    out, plans = {}, {}
    v1 = {c[0]: c for c in CASES}
    for name, (fs, want_parts, same_as) in SETS_V2.items():
        plain = {p: (v.bytes() if isinstance(v, Rep) else v) for p, v in fs.items()}
        plan = remote.plan_of(plain)
        got = {p: len(c) for p, c in plan["parts"].items()}
        if got != want_parts:
            raise AssertionError(f"push-v2 set {name}: want parts {want_parts}, got {got}")
        if plan["digest"] != hosted.scan(plain).digest:
            raise AssertionError(f"push-v2 set {name}: the plan's digest is not hosted.scan's")
        entry = {"files": {p: _b64(v) for p, v in fs.items()}, "declare": plan["declare"], "parts": got,
                 "digest": plan["digest"]}
        if same_as is not None:  # SBA-08: the same files, the same digest as the pinned push-v1 case
            if case(*v1[same_as])["expect"]["digest"] != plan["digest"]:
                raise AssertionError(f"push-v2 set {name}: not push-v1 {same_as}'s digest")
            entry["same_as"] = f"push-v1:{same_as}"
        out[name], plans[name] = entry, plan
    return out, plans


def doc_v2() -> dict:
    sets, plans = sets_v2()
    need_cases = []
    for name, set_name, need, want in NEED_V2:
        parts = plans[set_name]["parts"]
        got = refusal(parts, need)
        if isinstance(want, str):
            if got != want:
                raise AssertionError(f"push-v2 need {name}: want refusal {want}, got {got}")
            need_cases.append({"kind": "need", "name": name, "set": set_name, "need": need,
                               "expect": {"refuse": want}})
            continue
        if got is not None:
            raise AssertionError(f"push-v2 need {name}: refused ({got})")
        entries, n_calls = want
        calls = [[{"path": e["path"], "part": e["part"], "parts": e["parts"],
                   "bytes": len(base64.b64decode(e["b64"]))} for e in batch] for batch in remote.batches(parts, need)]
        if [(e["path"], e["part"]) for c in calls for e in c] != entries or len(calls) != n_calls:
            raise AssertionError(f"push-v2 need {name}: want {entries} in {n_calls} call(s), got {calls}")
        for c in calls:
            if sum(e["bytes"] for e in c) > remote.CALL_RAW or len(c) > remote.MAX_CALL_FILES:
                raise AssertionError(f"push-v2 need {name}: a call over the body budget")
            for e in c:
                if e["parts"] != len(parts[e["path"]]) or e["bytes"] != len(parts[e["path"]][e["part"]]):
                    raise AssertionError(f"push-v2 need {name}: {e} is not the plan's part")
        need_cases.append({"kind": "need", "name": name, "set": set_name, "need": need, "expect": {"calls": calls}})
    server = []
    for name, set_name, held, held_parts, need, need_v13 in SERVER_V2:
        declared = set(sets[set_name]["parts"])
        if not set(held) <= declared or not set(held_parts) <= declared or set(held) & set(held_parts):
            raise AssertionError(f"push-v2 server {name}: held files are not declared, or both whole and in parts")
        for kind, n in (("need", need), ("need_v13", need_v13)):
            if refusal(plans[set_name]["parts"], n) is not None or n != sorted(n, key=_need_key):
                raise AssertionError(f"push-v2 server {name}: {kind} is not a valid sorted need")
        server.append({"kind": "server", "name": name, "set": set_name, "held": held, "held_parts": held_parts, "need": need,
                       "need_v13": need_v13})
    names = [c["name"] for c in need_cases]
    if len(set(names)) != len(names) or len({c["name"] for c in server}) != len(server):
        raise AssertionError("duplicate push-v2 vector names")
    return {"format": FORMAT_V2, "spec": "spec/push.md", "version": "push-v2", "wire": "builder-wire v1.4",
            "part": remote.PART, "max_parts": remote.MAX_PARTS, "call_raw_bytes": remote.CALL_RAW,
            "call_files": remote.MAX_CALL_FILES, "held_hours": 23, "sets": sets, "cases": need_cases + server}


def _need_key(e: str) -> tuple[bytes, int]:
    """builder-wire v1.4 order: path bytes, then part (a bare path sorts as its own path)."""
    path, _, no = e.rpartition("#") if "#" in e else (e, "", "-1")
    return path.encode(), int(no)
