"""The Fidune Studio skill's files and its two doors (plan 20261219-2126 phase 21; BRD-STU SBA-09, STD-50).

One skill and two ways in (SBA-09):
- **The creator's own assistant** reads the folder `skills/fidune-studio/`.
- **Fidune's builder** (cloud ph26) loads the same bytes. The cloud syncs them at tag `skill-v3`, checked against
  `skills/fidune-studio/SHA256SUMS`, which lists every skill file plus `spec/edit-ops.md` and
  `spec/vectors/edit-ops-v1.json`. Paths are relative to the repository root, sorted bytewise, in `shasum -a 256`
  form.

Functions:

    sums(root)                     -> the SHA256SUMS text the files give now
    creator_door(root)             -> {path: bytes} as the creator's assistant reads them (the folder itself)
    builder_door(root)             -> {path: bytes} as Fidune's builder loads them: only what SHA256SUMS lists, each
                                      checked; a stale or missing file raises (fails closed)
    fingerprint(root)              -> sha256 of SHA256SUMS: the skill version an eval run is recorded against
    check_plan(request, ops, root) -> problems of a proposed plan against an eval request's `expect`

    python3 -m fidune_agents.skill_files sums --write | --check
    python3 -m fidune_agents.skill_files eval-plan <evals.json> <id> <plan.json> <out folder>

Offline only; the module touches nothing outside the repository and the out folder.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = Path("skills") / "fidune-studio"
SUMS = SKILL / "SHA256SUMS"
EXTRA = (Path("spec") / "edit-ops.md", Path("spec") / "vectors" / "edit-ops-v1.json")
LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")


class SkillFilesError(ValueError):
    pass


def _skip(rel: Path) -> bool:
    return any(part.startswith(".") or part == "__pycache__" for part in rel.parts)


def files(root: Path = ROOT) -> list[str]:
    """Every path the skill ships, relative to the repository root, sorted bytewise."""
    out = [p.relative_to(root).as_posix() for p in (root / SKILL).rglob("*")
           if p.is_file() and not _skip(p.relative_to(root)) and p.relative_to(root) != SUMS]
    out += [e.as_posix() for e in EXTRA if (root / e).is_file()]
    return sorted(out, key=str.encode)


def sums(root: Path = ROOT) -> str:
    return "".join(f"{hashlib.sha256((root / rel).read_bytes()).hexdigest()}  {rel}\n" for rel in files(root))


def write_sums(root: Path = ROOT) -> None:
    (root / SUMS).write_text(sums(root), encoding="utf-8")


def creator_door(root: Path = ROOT) -> dict[str, bytes]:
    return {rel: (root / rel).read_bytes() for rel in files(root)}


def builder_door(root: Path = ROOT) -> dict[str, bytes]:
    """What Fidune's builder loads: exactly the files SHA256SUMS names, each checked. A file whose bytes differ, a
    listed file that is gone, a line that does not parse, or a skill file the list leaves out raises."""
    path = root / SUMS
    if not path.is_file():
        raise SkillFilesError("SHA256SUMS is missing")
    out: dict[str, bytes] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LINE.fullmatch(line)
        if not m:
            raise SkillFilesError(f"bad SHA256SUMS line {line!r}")
        digest, rel = m.groups()
        if rel.startswith("/") or ".." in rel.split("/") or "\\" in rel:
            raise SkillFilesError(f"{rel}: outside the repository")
        f = root / rel
        if not f.is_file():
            raise SkillFilesError(f"{rel}: listed but missing")
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SkillFilesError(f"{rel}: bytes differ from SHA256SUMS")
        out[rel] = data
    unlisted = sorted(set(files(root)) - set(out))
    if unlisted:
        raise SkillFilesError(f"not in SHA256SUMS: {', '.join(unlisted)}")
    return out


def fingerprint(root: Path = ROOT) -> str:
    return hashlib.sha256((root / SUMS).read_bytes()).hexdigest()


# ---------------------------------------------------------------- the eval tasks (materials, edits)

def load_evals(root: Path = ROOT) -> dict:
    return json.loads((root / SKILL / "evals" / "requests.json").read_text(encoding="utf-8"))


def task(doc: dict, ask_id: str) -> dict:
    for asks in doc.get("tasks", {}).values():
        for a in asks:
            if a["id"] == ask_id:
                return a
    raise KeyError(ask_id)


def start_package(request: dict, root: Path = ROOT) -> tuple[dict, dict]:
    """(template, package) an eval task starts from: its template example, applied."""
    from . import templates as T
    t = T.load(request["start"]["job"])
    answers = json.loads((root / request["start"]["answers"]).read_text(encoding="utf-8"))
    return t, T.apply(t, answers)


def _touches(op: dict, needle: str) -> bool:
    text = json.dumps(op, ensure_ascii=False).lower()
    if needle.startswith("/"):
        ptr = op.get("pointer") if isinstance(op.get("pointer"), str) else ""
        reach = {"set_starters": "/ui/starters", "add_knowledge": "/knowledge", "remove_knowledge": "/knowledge"}
        ptr = reach.get(op.get("op"), ptr)
        return ptr == needle or ptr.startswith(needle + "/")
    return needle.lower() in text


def check_plan(request: dict, ops: list, root: Path = ROOT) -> tuple[list[str], dict | None]:
    """An eval task's proposed plan against its `expect`: (problems, the new package or None). Checks that every
    expected op kind is there (an empty `ops` expects an empty plan), no op touches a `must_not_touch` pointer or word,
    a `source` locator is used when asked, and the plan applies with no problem."""
    from . import edit_ops as E
    expect = request["expect"]
    problems: list[str] = []
    template, pkg = start_package(request, root)
    kinds = [op.get("op") for op in ops if isinstance(op, dict)]
    if not expect["ops"]:
        if ops:
            problems.append("expected no ops (the request asks for something an assistant never changes)")
        return problems, pkg if not problems else None
    for k in expect["ops"]:
        if k not in kinds:
            problems.append(f"expected a {k} op")
    for p in expect.get("pointers", []):
        if not any(isinstance(op, dict) and op.get("pointer") == p for op in ops):
            problems.append(f"expected an op at {p}")
    for needle in expect.get("must_not_touch", []):
        if any(isinstance(op, dict) and _touches(op, needle) for op in ops):
            problems.append(f"an op touches {needle}")
    if "source" in expect:
        for op in ops:
            if isinstance(op, dict) and op.get("op") == "add_knowledge":
                if not isinstance(op.get("source"), dict) or expect["source"] not in op["source"]:
                    problems.append(f"lesson {op.get('id')!r} does not cite a {expect['source']}")
    got = E.apply_ops(pkg, ops, template)
    problems += got["problems"]
    return problems, (got["package"] if not problems else None)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    from .paths import need_clone
    need_clone("fidune_agents.skill_files")  # it reads the clone's skills/ and spec/ (review A-F3)
    if args[:2] == ["sums", "--write"]:
        write_sums()
        print((ROOT / SUMS).read_text(encoding="utf-8"), end="")
        return 0
    if args[:2] == ["sums", "--check"]:
        try:
            builder_door()
        except SkillFilesError as e:
            print(f"SHA256SUMS is stale: {e}; run python3 -m fidune_agents.skill_files sums --write")
            return 1
        print(f"SHA256SUMS OK ({fingerprint()})")
        return 0
    if len(args) == 5 and args[0] == "eval-plan":
        _, evals, ask_id, plan_path, out = args
        from . import edit_ops as E
        doc = json.loads(Path(evals).read_text(encoding="utf-8"))
        plan = E.load_plan(plan_path)
        problems, pkg = check_plan(task(doc, ask_id), plan["ops"])
        for line in E.plan_words(start_package(task(doc, ask_id))[1], plan["ops"],
                                 start_package(task(doc, ask_id))[0]):
            print(f"- {line}")
        for p in problems:
            print(f"  problem: {p}")
        if problems:
            return 1
        E._write_package(pkg, Path(out))
        print(f"PLAN OK (skill {fingerprint()[:12]})")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
