"""Experience draft vectors (spec/vectors/experience-draft-v1.json), written by vectors.py: an experience draft for a
personal Space (BRD-STU SBA-10, builder-wire v1.5; spec/push.md "Experience drafts"). hosted-v1.json and push-v1.json
stay frozen; this file adds what the cloud's `hosted-check.ts scan` and builder door must give for one
`experience.json` and no `hosted.json`.

    {"format": "fidune.experience-draft-vectors.v1", "spec": "spec/push.md#experience-drafts", "wire": "builder-wire v1.5",
     "max_bytes": 65536, "templates": [...11],
     "cases": [{name, files: {path: b64}, expect: {problems: [rule ids], digest?, manifest?}}],
     "push": [{name, files, expect: {declare, parts, calls, digest}}]}

`cases`: the scan; `expect.problems` is the sorted set of rule ids, and when empty the release `digest` and
`manifest`, whose `age` is the content band (hosted.experience_age: 17 for outside content or an audience above 18,
else 4; each case names its band by hand). Only outcomes decided before or after the experience rules themselves (size, JSON, kind and template,
Fidune media, secrets, a second file), so a port that stops at the first experience-rule refusal gives the same ids.
`push`: what `fidune-agents push` declares, cuts and sends for the folder, as push-v1's shape. Every expectation is
written by hand; build() raises when hosted.py or remote.py disagrees.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from fidune_agents import hosted, remote

FORMAT = "fidune.experience-draft-vectors.v1"
STARTERS = Path(__file__).resolve().parent.parent / "skills" / "fidune-studio" / "starters"


def _quiz(**over: Any) -> bytes:
    m = json.loads((STARTERS / "experience-quiz" / "experience.json").read_text(encoding="utf-8"))
    m.update(over)
    return json.dumps(m, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"


def _youtube_collection(**over: Any) -> bytes:
    """The media-collection starter with its Fidune media taken out: YouTube media only, as a personal Space may."""
    m = json.loads((STARTERS / "experience-media-collection" / "experience.json").read_text(encoding="utf-8"))
    m["media"] = [x for x in m["media"] if x.get("provider") != "fidune"]
    m.update(over)
    return json.dumps(m, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"


#: The hand-written content band of each valid case (spec/push.md "Experience drafts"); a valid case not named is 4.
AGES = {"valid-media-collection-youtube": 17, "valid-quiz-with-links": 17, "valid-quiz-with-creator-url": 17,
        "valid-quiz-audience-21": 17, "valid-quiz-audience-18": 4}


def _cases() -> list[tuple[str, dict, list[str]]]:
    quiz = _quiz()
    return [
        ("valid-quiz-starter", {"experience.json": quiz}, []),
        ("valid-media-collection-youtube", {"experience.json": _youtube_collection()}, []),
        ("valid-quiz-with-links", {"experience.json": _quiz(links=[{"title": "Read more", "url": "https://example.com/more"}])}, []),
        ("valid-quiz-with-creator-url", {"experience.json": _quiz(creator={"name": "Example Studio", "url": "https://example.com"})}, []),
        ("valid-quiz-audience-21", {"experience.json": _quiz(audience={"min_age": 21})}, []),
        ("valid-quiz-audience-18", {"experience.json": _quiz(audience={"min_age": 18})}, []),
        ("valid-every-other-template", {}, []),  # expanded below: one case per starter template but media_collection
        ("too-large", {"experience.json": quiz + b" " * hosted.MAX_EXPERIENCE}, ["bundle.size"]),
        ("exactly-the-limit-is-read", {"experience.json": quiz + b" " * (hosted.MAX_EXPERIENCE - len(quiz))}, []),
        ("not-json", {"experience.json": b'{"format": '}, ["SPK-02.schema"]),
        ("a-json-list", {"experience.json": b"[]"}, ["SPK-02.schema"]),
        ("bom", {"experience.json": b"\xef\xbb\xbf" + quiz}, ["SPK-02.schema"]),
        ("not-utf8", {"experience.json": quiz.replace(b"Five quick", b"Five \xff quick")}, ["SPK-02.schema"]),
        ("a-space", {"experience.json": _quiz(kind="space")}, ["SBA-10.experience"]),
        ("a-hosted-template", {"experience.json": _quiz(template="browser_game")}, ["SBA-10.experience"]),
        ("an-agent-format", {"experience.json": _quiz(format="fidune.agent.v1")}, ["SBA-10.experience"]),
        ("no-template", {"experience.json": _quiz(template=None)}, ["SBA-10.experience"]),
        ("fidune-media", {"experience.json": (STARTERS / "experience-media-collection" / "experience.json").read_bytes()},
         ["SBA-10.experience"]),
        ("a-secret", {"experience.json": _quiz(summary="Five quick questions. AKIAIOSFODNN7EXAMPLE")}, ["SPC-08.secret"]),
        ("another-file-beside-it", {"experience.json": quiz, "notes.txt": b"hello\n"}, ["SPC-08.manifest"]),
    ]


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def cases() -> list[dict]:
    raw = _cases()
    expanded: list[tuple[str, dict, list[str]]] = []
    for name, fs, want in raw:
        if name != "valid-every-other-template":
            expanded.append((name, fs, want))
            continue
        for folder in sorted(STARTERS.glob("experience-*")):
            if folder.name in ("experience-quiz", "experience-media-collection"):
                continue
            expanded.append((f"valid-{folder.name}", {"experience.json": (folder / "experience.json").read_bytes()}, []))
    out, names = [], set()
    for name, fs, want in expanded:
        if name in names:
            raise AssertionError(f"duplicate experience draft vector {name}")
        names.add(name)
        r = hosted.scan(fs)
        if r.rules != sorted(want):
            raise AssertionError(f"experience draft vector {name}: want {sorted(want)}, hosted.py gave {r.problems}")
        expect: dict[str, Any] = {"problems": sorted(want)}
        if not want:
            m = r.manifest
            if (m["kind"], m["age"], m["profile"], m["level"], [f["path"] for f in m["files"]]) != \
                    ("experience", AGES.get(name, 4), "local", "basic", ["experience.json"]):
                raise AssertionError(f"experience draft vector {name}: not an experience release {m}")
            if r.digest != hashlib.sha256(hosted.canonical(m)).hexdigest():
                raise AssertionError(f"experience draft vector {name}: digest is not the canonical manifest's")
            expect.update(digest=r.digest, manifest=m)
        out.append({"name": name, "files": {p: _b64(b) for p, b in fs.items()}, "expect": expect})
    return out


def push_cases() -> list[dict]:
    raw = (STARTERS / "experience-quiz" / "experience.json").read_bytes()
    plan = remote.plan_of({"experience.json": raw})
    if [d["path"] for d in plan["declare"]] != ["experience.json"] or len(plan["parts"]["experience.json"]) != 1:
        raise AssertionError("experience draft push: one file, one part")
    calls = [[{"path": e["path"], "part": e["part"], "parts": e["parts"], "bytes": len(base64.b64decode(e["b64"]))}
              for e in batch] for batch in remote.batches(plan["parts"], ["experience.json"])]
    if calls != [[{"path": "experience.json", "part": 0, "parts": 1, "bytes": len(raw)}]]:
        raise AssertionError("experience draft push: one continue call")
    if plan["digest"] != hosted.scan({"experience.json": raw}).digest:
        raise AssertionError("experience draft push: the plan's digest is not hosted.scan's")
    parts = [{"path": "experience.json", "parts": 1, "sizes": [len(raw)], "sha256": [hashlib.sha256(raw).hexdigest()]}]
    return [{"name": "quiz-starter", "files": {"experience.json": _b64(raw)},
             "expect": {"declare": plan["declare"], "parts": parts, "calls": calls, "digest": plan["digest"]}}]


def doc() -> dict:
    return {"format": FORMAT, "spec": "spec/push.md#experience-drafts", "wire": "builder-wire v1.5",
            "max_bytes": hosted.MAX_EXPERIENCE, "templates": list(hosted.EXPERIENCE_TEMPLATES),
            "cases": cases(), "push": push_cases()}
