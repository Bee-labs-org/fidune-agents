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


def _starter() -> dict:
    return {p: b for p, b in sorted(hosted.read_dir(STARTER).items())}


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
