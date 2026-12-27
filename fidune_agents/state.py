"""Private subscriber instances, Ask the Creator cases, and the two exports.

Three data domains are kept apart on disk:
  * the creator package          - read-only, lives in the package folder;
  * a private subscriber instance - instances/<user>/<agent id>/instance.json;
  * the creator exchange          - creator-inbox/ and creator-outbox/, holding only what a user approved.
Nothing in this file lets a creator read an instance. The creator side sees a per-case
reference only: no user id and no stable pseudonym that links one person's cases.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _check_name(kind: str, value: str) -> str:
    if not _SAFE.match(value):
        raise ValueError(f"{kind} '{value}' may use letters, digits, '.', '_' and '-' only")
    return value


def payload_hash(payload: dict) -> str:
    # Not canonical.py (A-S3): this hash is stored in every instance's cases (`payload_hash`, `approved_hash`), shown to
    # the person and sent back by the device to approve (serve.py /case/approve); new bytes would void stored approvals.
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Store:
    def __init__(self, home: str | Path, clock: Callable[[], datetime] | None = None):
        """`clock` (a UTC datetime) stamps created/sent/at times; the scenario runner passes its pinned clock so a run
        never depends on the wall clock (a case sent at 15:18:58 UTC held "18:00", failing `case_excludes`)."""
        self.home = Path(home)
        self._clock = clock

    def _now(self) -> str:
        return self._clock().isoformat(timespec="seconds") if self._clock else _now()

    # ---- instances -------------------------------------------------------------------------
    def _instance_path(self, user: str, agent_id: str) -> Path:
        return self.home / "instances" / _check_name("user", user) / _check_name("agent id", agent_id) / "instance.json"

    def load(self, user: str, agent_id: str) -> dict | None:
        p = self._instance_path(user, agent_id)
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def save(self, inst: dict) -> None:
        p = self._instance_path(inst["user"], inst["agent_id"])
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(inst, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)

    def new_instance(self, user: str, agent_id: str, version: str, grants: list[str]) -> dict:
        inst = {
            "format": "fidune.instance.v1", "user": user, "agent_id": agent_id,
            "installed_version": version, "grants": sorted(grants), "created": self._now(),
            "creator_mode": "none", "age_status": None, "blocked": False,
            "memory": {}, "pending_memory": [], "conversation": [], "progress": [],
            "enrollment": None, "meal_plan": None, "cases": [], "reminders": [],
            "shared_context": {}, "session": {}, "events": [{"at": self._now(), "type": "installed",
                                                           "version": version, "grants": sorted(grants)}],
        }
        self.save(inst)
        return inst

    # ---- creator exchange --------------------------------------------------------------------
    def deliver_case(self, inst: dict, case: dict) -> Path:
        """The trusted delivery step. Re-checks the approval against the exact payload before writing.

        Idempotent: delivering a case that was already sent (or answered) with the same approved payload returns
        the inbox path and writes nothing again; an approved case whose inbox file already exists is marked sent
        without rewriting the file."""
        out = self.home / "creator-inbox" / _check_name("agent id", inst["agent_id"]) / f"{_check_name('case id', case['id'])}.json"
        if case["status"] in ("sent", "replied"):
            if case.get("approved_hash") != payload_hash(case["payload"]):
                raise PermissionError("the case changed after it was approved; approve it again")
            return out
        if case["status"] != "approved":
            raise PermissionError("only an approved case can be delivered")
        if case["approved_hash"] != payload_hash(case["payload"]):
            raise PermissionError("the case changed after it was approved; approve it again")
        if inst["creator_mode"] != "ask_creator":
            raise PermissionError("Ask the Creator is off for this agent")
        if out.is_file():  # written before, but the status change was not saved
            case["status"] = "sent"
            case.setdefault("sent", self._now())
            return out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "case_id": case["id"], "agent_id": inst["agent_id"],
            "sent": self._now(), "payload": case["payload"],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        case["status"] = "sent"
        case["sent"] = self._now()
        return out

    def write_reply(self, agent_id: str, case_id: str, text: str, by: str) -> Path:
        """What a creator's inbox would do when the creator answers. Used by the CLI and tests."""
        if by not in ("human", "human_with_ai_help"):
            raise ValueError("a reply says who wrote it: human or human_with_ai_help")
        out = self.home / "creator-outbox" / _check_name("agent id", agent_id) / f"{_check_name('case id', case_id)}.reply.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"case_id": case_id, "text": text[:4000], "by": by, "at": self._now()},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
        return out

    def collect_replies(self, inst: dict) -> list[dict]:
        """Move creator replies into the user's instance. A reply carries text only: no new grants."""
        delivered = []
        for case in inst["cases"]:
            if case["status"] != "sent" or case.get("reply"):
                continue  # only a sent, unanswered case takes a reply: a replied case is never overwritten
            p = self.home / "creator-outbox" / _check_name("agent id", inst["agent_id"]) / f"{_check_name('case id', case['id'])}.reply.json"
            if p.is_file():
                try:
                    reply = json.loads(p.read_text(encoding="utf-8"))
                    text, by, at = reply["text"], reply["by"], reply.get("at", "")
                except (ValueError, KeyError, TypeError):
                    continue  # a malformed reply file is left for the inbox to fix
                if not isinstance(text, str) or by not in ("human", "human_with_ai_help"):
                    continue
                case.update(status="replied", reply={"text": text[:4000], "by": by, "at": str(at)})
                p.unlink()
                delivered.append(case)
        return delivered

    def creator_inbox(self, agent_id: str) -> list[dict]:
        d = self.home / "creator-inbox" / _check_name("agent id", agent_id)
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))] if d.is_dir() else []

    # ---- exports -----------------------------------------------------------------------------
    def export_instance(self, inst: dict, package, out_dir: str | Path, fmt: str = "fidune") -> dict:
        """User intelligence export. Holds this user's own records only, never the creator's paid content."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        fields = package.memory_fields
        memory = [{**v, "key": k} for k, v in sorted(inst["memory"].items())
                  if fields.get(k, {}).get("export", True)]
        report = {
            "preserved": ["memory (" + str(len(memory)) + " records)", "progress", "conversation", "program enrollment",
                          "your copies of Ask the Creator cases", "your form answers"],
            "converted": [] if fmt == "fidune" else ["memory and preferences to Markdown files"],
            "needs_setup": ["a model account in the target runtime", "the agent's instructions (export the template separately)"],
            "excluded": ["the creator's program, recipes and media (their licence decides)",
                         "fields the creator marked export: false",
                         "pending, unconfirmed memory proposals", "other subscribers' data (never in an instance)"],
            "fiction_marked": [m["key"] for m in memory if m.get("kind") == "fiction"],
        }
        files = {
            "memory.jsonl": "\n".join(json.dumps(m, ensure_ascii=False) for m in memory),
            "progress.jsonl": "\n".join(json.dumps(p, ensure_ascii=False) for p in inst["progress"]),
            "conversation.jsonl": "\n".join(json.dumps(c, ensure_ascii=False) for c in inst["conversation"]),
            "enrollment.json": json.dumps(inst["enrollment"], indent=2),
            "cases.json": json.dumps(inst["cases"], indent=2, ensure_ascii=False),
            # Contract 2026-12-14 §G3: form answers are in the export (never in a case draft).
            "forms.json": json.dumps(inst.get("forms", []), indent=2, ensure_ascii=False),
        }
        if fmt == "markdown":
            real = [m for m in memory if m.get("kind") != "fiction"]
            story = [m for m in memory if m.get("kind") == "fiction"]
            files["USER.md"] = "# About me\n\n" + "\n".join(
                f"- {m['key'].replace('_', ' ')}: {m['value']}" for m in real if m["kind"] in ("fact", "preference", "goal", "constraint"))
            files["MEMORY.md"] = "# Memories\n\n" + "\n".join(
                f"- [{m['kind']}] {m['key'].replace('_', ' ')}: {m['value']} (source: {m.get('source', '?')}, {m.get('updated', '')})"
                for m in real) + ("\n\n## Story memories (fiction, not facts about me)\n\n" + "\n".join(
                    f"- {m['key'].replace('_', ' ')}: {m['value']}" for m in story) if story else "")
        elif fmt != "fidune":
            raise ValueError("format is 'fidune' or 'markdown'")
        manifest = {"format": "fidune.instance-export.v1", "agent_id": inst["agent_id"],
                    "agent_version": inst["installed_version"], "exported": self._now(),
                    "compatibility": report, "files": sorted(files)}
        files["export.json"] = json.dumps(manifest, indent=2)
        for name, text in files.items():
            (out / name).write_text(text + ("\n" if text and not text.endswith("\n") else ""), encoding="utf-8")
        inst["events"].append({"at": self._now(), "type": "exported", "format": fmt})
        return manifest
