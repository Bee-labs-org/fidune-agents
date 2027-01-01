"""spec/vectors/push-v2.json (builder-wire v1.4 per-part `need`, W5 phase 22, D-63): the CLI's parts for a `need`,
its refusals, and the door's `need` for held parts, replayed on remote.py and on the fake door (tests/fake_builder.py),
then end to end through `push --resume` (SBA-08: the same files give the same digest however the upload resumed)."""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from fidune_agents import remote  # noqa: E402
from tools import push_vectors
from tools.hosted_vectors import decode_files  # noqa: E402

import fake_builder  # noqa: E402
from test_cli_push import World  # noqa: E402

ROOT = HERE.parent
V1 = ROOT / "spec" / "vectors" / "push-v1.json"
V2 = ROOT / "spec" / "vectors" / "push-v2.json"
PUSH_V1_SHA = "d7b1fc95600c66e4b9ae48f3aa239cc84dab62cb4c89d4cd2f563e3ba81d9069"  # tag push-v1: frozen
CODES = {"malformed": remote.NEED_MALFORMED, "undeclared": remote.NEED_UNDECLARED, "no_part": remote.NEED_NO_PART}


def load() -> dict:
    return json.loads(V2.read_text(encoding="utf-8"))


def files_of(doc: dict, name: str) -> dict[str, bytes]:
    return decode_files(doc["sets"][name]["files"])


def calls_of(batches: list[list[dict]]) -> list[list[dict]]:
    return [[{"path": e["path"], "part": e["part"], "parts": e["parts"], "bytes": len(base64.b64decode(e["b64"]))}
             for e in b] for b in batches]


def held_draft(door: fake_builder.Builder, grant: str, plan: dict, case: dict) -> str:
    """A draft on the fake door whose store holds `held` whole and each `held_parts` part, stored `age_hours` ago."""
    r = door.upload(grant, {"files": plan["declare"]})
    draft = r["draft"]

    def put(path: str, i: int) -> dict:
        chunk = plan["parts"][path][i]
        return door.upload(grant, {"draft": draft, "files": [{"path": path, "b64": base64.b64encode(chunk).decode(),
                                                              "part": i, "parts": len(plan["parts"][path])}]})
    for path in case["held"]:
        for i in range(len(plan["parts"][path])):
            assert "err" not in put(path, i)
    for path, marks in case["held_parts"].items():
        for i, age in marks:
            door.skew = -age * fake_builder.HOUR
            put(path, i)  # the last part alone answers `incomplete`, and is kept with its mark
            door.skew = 0.0
    return draft


class Vectors(unittest.TestCase):
    def test_header_and_push_v1_pin(self):
        doc = load()
        self.assertEqual((doc["format"], doc["version"], doc["wire"]),
                         ("fidune.push-vectors.v2", "push-v2", "builder-wire v1.4"))
        self.assertEqual((doc["part"], doc["max_parts"], doc["call_raw_bytes"], doc["call_files"]),
                         (remote.PART, remote.MAX_PARTS, remote.CALL_RAW, remote.MAX_CALL_FILES))
        self.assertEqual(doc["held_hours"] * fake_builder.HOUR, fake_builder.PART_HELD_S)
        self.assertEqual(hashlib.sha256(V1.read_bytes()).hexdigest(), PUSH_V1_SHA, "push-v1.json is frozen")
        kinds = [c["kind"] for c in doc["cases"]]
        self.assertEqual(set(kinds), {"need", "server"})
        self.assertEqual({c["expect"].get("refuse") for c in doc["cases"] if c["kind"] == "need"} - {None}, set(CODES))

    def test_sets_declare_and_digest_as_a_clean_push(self):
        doc = load()
        v1 = {c["name"]: c for c in json.loads(V1.read_text())["cases"]}
        for name, s in doc["sets"].items():
            with self.subTest(name):
                plan = remote.plan_of(files_of(doc, name))
                self.assertEqual(plan["declare"], s["declare"])
                self.assertEqual(plan["digest"], s["digest"])
                self.assertEqual({p: len(c) for p, c in plan["parts"].items()}, s["parts"])
                if "same_as" in s:  # SBA-08: the same files as a push-v1 case, the same digest
                    self.assertEqual(v1[s["same_as"].split(":", 1)[1]]["expect"]["digest"], s["digest"])
        self.assertTrue(any("same_as" in s for s in doc["sets"].values()))

    def test_need_cases_on_the_cli(self):
        doc = load()
        for c in (c for c in doc["cases"] if c["kind"] == "need"):
            with self.subTest(c["name"]):
                parts = remote.plan_of(files_of(doc, c["set"]))["parts"]
                if "refuse" in c["expect"]:
                    with self.assertRaises(remote.RemoteError) as e:
                        remote.batches(parts, c["need"])
                    self.assertEqual(e.exception.code, remote.EXIT_REFUSED)
                    self.assertTrue(e.exception.message.startswith(CODES[c["expect"]["refuse"]]), e.exception.message)
                else:
                    self.assertEqual(calls_of(remote.batches(parts, c["need"])), c["expect"]["calls"])

    def test_server_cases_on_the_fake_door(self):
        """The fake door (builder-hosted.ts v1.4 twin) answers each case's `need` with `parts: true` and the v1.3
        `need` without, through the tool call as well as the store."""
        doc = load()
        for c in (c for c in doc["cases"] if c["kind"] == "server"):
            with self.subTest(c["name"]):
                door = fake_builder.Builder()
                plan = remote.plan_of(files_of(doc, c["set"]))
                draft = held_draft(door, "g", plan, c)
                d = door.drafts[draft]
                self.assertEqual(door.need(d, parts=True), c["need"])
                self.assertEqual(door.need(d), c["need_v13"])
                sc, err = door.call_tool("g", "get_review_status", {"draft": draft, "parts": True})
                self.assertFalse(err)
                self.assertEqual(sc["need"], c["need"])
                sc, _ = door.call_tool("g", "get_review_status", {"draft": draft})
                self.assertEqual(sc["need"], c["need_v13"])


class FakeDoorWire(unittest.TestCase):
    """builder-wire v1.4 §7.1 on the fake door itself: `parts` must be `true`; a v1.3 door refuses it."""

    def test_parts_other_than_true_is_bad_request(self):
        door = fake_builder.Builder()
        r = door.upload("g", {"files": [{"path": "a.js", "sha": "0" * 64, "bytes": 1}]})
        for v in (False, 1, "true", None):
            self.assertEqual(door.call_tool("g", "get_review_status", {"draft": r["draft"], "parts": v}),
                             ({"err": "bad_request"}, True), v)

    def test_a_v13_door_refuses_parts_as_bad_arguments(self):
        door = fake_builder.Builder()
        door.wire = "1.3"
        r = door.upload("g", {"files": [{"path": "a.js", "sha": "0" * 64, "bytes": 1}]})
        with self.assertRaises(fake_builder.BadArguments):
            door.call_tool("g", "get_review_status", {"draft": r["draft"], "parts": True})
        self.assertEqual(door.call_tool("g", "get_review_status", {"draft": r["draft"]})[0]["need"], ["a.js"])
        door.wire = "1.4"
        with self.assertRaises(fake_builder.BadArguments):  # v1.4 adds `parts` to two tools only
            door.call_tool("g", "submit_draft", {"draft": r["draft"], "parts": True})


class ServerCasesEndToEnd(World):
    """Each `server` case's draft, finished by `push --resume`: exactly the parts the vector's `need` names are sent
    (the CLI asks with `parts: true`), and the draft reaches the set's digest, a clean push's (SBA-08)."""

    def test_resume_sends_the_named_parts_and_reaches_the_clean_digest(self):
        doc = load()
        self.login()
        (grant,) = self.door.grants
        for c in (c for c in doc["cases"] if c["kind"] == "server"):
            with self.subTest(c["name"]):
                self.door.drafts.clear()
                self.door.blobs.clear()
                folder = Path(self.tmp.name) / "s" / c["name"]
                for p, b in files_of(doc, c["set"]).items():
                    (folder / p).parent.mkdir(parents=True, exist_ok=True)
                    (folder / p).write_bytes(b)
                plan = remote.upload_plan(folder)
                draft = held_draft(self.door, grant, plan, c)
                self.door.log.clear()
                code, out, err = self.cli("push", str(folder), "--env", "local", "--resume", draft)
                self.assertEqual(code, 0, out + err)
                calls = self.mcp_calls()
                self.assertEqual([k["params"]["name"] for k in calls[:2]], ["list_space", "get_review_status"],
                                 "the rule-set question, then the draft's state")
                self.assertEqual(calls[1]["params"]["arguments"], {"draft": draft, "parts": True})
                sent = [(f["path"], f["part"]) for k in calls if k["params"]["name"] == "upload_draft"
                        for f in k["params"]["arguments"]["files"]]
                want = [(e["path"], e["part"]) for b in remote.batches(plan["parts"], c["need"]) for e in b]
                self.assertEqual(sent, want)
                self.assertEqual(self.door.drafts[draft]["digest"], doc["sets"][c["set"]]["digest"])
                self.assertIn(f"Server digest {doc['sets'][c['set']]['digest']}", out)


if __name__ == "__main__":
    unittest.main()
