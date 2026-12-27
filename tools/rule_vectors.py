"""Rule vectors (AG-5): spec/vectors/rules-v1.json, one case for each rule id that no other vector file fires.

    {"format": "fidune.rule-vectors.v1", "spec": "fidune_agents/registry.py",
     "cases": [{name, entry, input, expect: [rule id, ...]}]}

`entry` is the function that answers the rule; `expect` is the rule id of each problem it gives, in order ([] = none).
A bundle input is {"base": <repo path of a fidune.bundle.v1 file, or of an experience.json, whose bundle names no
files>, "patch": [op, ...]} (the patch applies to that file), op one of
["set", pointer, value], ["remove", pointer], ["append", pointer, value], ["replace", pointer, old, new] (the text at
the pointer with its first `old` replaced). Entries:

  launch_kit.problems      input {doc}                      fidune.launch-kit.v1
  houses.place_problems    input {text}                     a house's place.js
  userspace.problems       input {doc}                      fidune.userspace.v1
  publication.problems     input {doc, fill?}               fill {pointer, char, count}: that string is `char` * count
  package.load_card        input {text}                     a .md card (package.load)
  templates.apply          input {template, answers}        template: {base: repo path, patch}
  lint.lint                input {bundle}                   errors, then notices
  lint.lint_manifest       input {manifest}                 the same lints on a manifest as given (no schema first)
  fit.fit                  input {bundle}                   errors, then notices
  gateway.call             input {bundle, grants, calls}    one entry per call: its rule id, or null
  cli.submit_check         input {bundle, pending?}         the submit pre-check's problems (runs the scenarios)

Every expectation is written by hand; build() raises when the code disagrees. The ports owe none of these entries
but `userspace.problems` and `publication.problems` (cloud) and `gateway.call` (runtime, swift): spec/rules.json.
"""

from __future__ import annotations

import copy
import json
import re
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "fidune.rule-vectors.v1"
_RULE = re.compile(r"^\s*\[([^\]]+)\]")
COMPANION = "tests/parity/bundles/ai.fidune.reference.companion.bundle.json"
FITNESS = "tests/parity/bundles/ai.fidune.reference.fitness-coach.bundle.json"
DIET = "tests/parity/bundles/ai.fidune.reference.diet-coach.bundle.json"
TEMPLATE = "templates/habit-buddy/template.json"
KIT = "skills/fidune-studio/starters/launch-kit/launch-kit.json"
USERSPACE = "skills/fidune-studio/starters/personal-space/userspace.json"
PUBLICATION = "skills/fidune-studio/starters/publication/publication.json"
EXPERIENCE = "examples/space/quiz-ranked/experience.json"


def _tokens(pointer: str) -> list[str]:
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]


def patched(base: str, patch: list) -> dict:
    """The JSON file at `base` (a repo path) with `patch` applied."""
    doc = json.loads((ROOT / base).read_text(encoding="utf-8"))
    for op in patch:
        *where, last = _tokens(op[1])
        node = doc
        for t in where:
            node = node[int(t)] if isinstance(node, list) else node[t]
        key = int(last) if isinstance(node, list) and last != "-" else last
        if op[0] == "set":
            node[key] = copy.deepcopy(op[2])
        elif op[0] == "remove":
            del node[key]
        elif op[0] == "append":
            node[key].append(copy.deepcopy(op[2]))
        elif op[0] == "replace":
            if op[2] not in node[key]:
                raise AssertionError(f"patch: {op[2]!r} not in {op[1]}")
            node[key] = node[key].replace(op[2], op[3], 1)
        else:
            raise AssertionError(f"patch op {op[0]}")
    return doc


def _bundle(spec: dict):
    from fidune_agents.bundle import load_bundle
    doc = patched(spec["base"], spec.get("patch", []))
    if doc.get("format") != "fidune.bundle.v1":  # an experience.json: its bundle names no files
        doc = {"files": {}, "format": "fidune.bundle.v1", "manifest": doc}
    return load_bundle(json.dumps(doc, ensure_ascii=False).encode("utf-8"))


def _ids(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        m = _RULE.match(line)
        out.append(m.group(1) if m else line)
    return out


def run(entry: str, inp: dict) -> list:
    """The rule ids `entry` answers for `inp` (the replay every port of an entry copies)."""
    if entry == "launch_kit.problems":
        from fidune_agents import launch_kit
        return _ids(launch_kit.problems(inp["doc"]))
    if entry == "houses.place_problems":
        from fidune_agents import houses
        return _ids(houses.place_problems(inp["text"]))
    if entry == "userspace.problems":
        from fidune_agents import userspace
        return _ids(userspace.problems(inp["doc"]))
    if entry == "publication.problems":
        from fidune_agents import publication
        doc = copy.deepcopy(inp["doc"])
        if "fill" in inp:
            f = inp["fill"]
            *where, last = _tokens(f["pointer"])
            node = doc
            for t in where:
                node = node[int(t)] if isinstance(node, list) else node[t]
            node[int(last) if isinstance(node, list) else last] = f["char"] * f["count"]
        return _ids(publication.problems(doc))
    if entry == "package.load_card":
        from fidune_agents import package
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "card.md"
            p.write_text(inp["text"], encoding="utf-8")
            try:
                package.load(p)
            except package.PackageError as e:
                return _ids(e.errors)
        return []
    if entry == "templates.apply":
        from fidune_agents import templates
        t = patched(inp["template"]["base"], inp["template"].get("patch", []))
        try:
            templates.apply(t, inp["answers"])
        except templates.AnswerError as e:
            return _ids(e.errors)
        return []
    if entry == "lint.lint_manifest":
        from fidune_agents import lint
        got = lint.lint_manifest(inp["manifest"])
        return _ids(got["errors"] + got["notices"])
    if entry in ("lint.lint", "fit.fit"):
        from fidune_agents import fit, lint
        got = (lint.lint if entry == "lint.lint" else fit.fit)(_bundle(inp["bundle"]))
        return _ids(got["errors"] + got["notices"])
    if entry == "gateway.call":
        from fidune_agents.gateway import Gateway
        from fidune_agents.state import Store
        pkg = _bundle(inp["bundle"])
        with tempfile.TemporaryDirectory() as tmp:
            inst = Store(Path(tmp)).new_instance("u1", pkg.id, pkg.version, inp["grants"])
            gw = Gateway(pkg, inst, date(2026, 12, 27), turn_id="t1")
            out = []
            for name, args in inp["calls"]:
                text, _ = gw.call(name, args)
                m = _RULE.match(text)
                out.append(m.group(1) if m else None)
            return out
    if entry == "cli.submit_check":
        from fidune_agents.cli import submit_check
        got = submit_check(_bundle(inp["bundle"]), pending=inp.get("pending", []))
        return [p.rule for p in got["problems"]]
    raise AssertionError(f"unknown entry {entry}")


def _kit(**over) -> dict:
    doc = json.loads((ROOT / KIT).read_text(encoding="utf-8"))
    doc.update(over)
    return doc


def _us(path: list, value, remove: bool = False) -> dict:
    doc = json.loads((ROOT / USERSPACE).read_text(encoding="utf-8"))
    node = doc
    for k in path[:-1]:
        node = node[k]
    if remove:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return doc


def _pub() -> dict:
    return json.loads((ROOT / PUBLICATION).read_text(encoding="utf-8"))


SCEN = "/files/tests~1scenarios.jsonl"


def cases_src() -> list[tuple[str, str, dict, list]]:
    place = (ROOT / "houses" / "room" / "place.js").read_text(encoding="utf-8")
    ux = "u-yourspaceidaaa.h1"
    return [
        # ---- launch kit (SGR-03; launch_kit.py)
        ("launch-kit-starter", "launch_kit.problems", {"doc": _kit()}, []),
        ("launch-kit-schema", "launch_kit.problems", {"doc": _kit(extra=1)}, ["SGR-03.schema"]),
        ("launch-kit-markup", "launch_kit.problems", {"doc": _kit(bio_line="Walking <b>coach</b>: {space_link}")},
         ["SGR-03.text"]),
        ("launch-kit-no-link", "launch_kit.problems", {"doc": _kit(bio_line="Walking coach in my Space on Fidune")},
         ["SGR-03.link"]),
        ("launch-kit-partnership-unlabelled", "launch_kit.problems",
         {"doc": _kit(paid_partnership={"brand": "Example Shoes"})}, ["SGR-03.label"] * 8),
        # ---- a house's place.js (SPC-24.place; houses.py)
        ("place-room-template", "houses.place_problems", {"text": place}, []),
        ("place-not-the-form", "houses.place_problems", {"text": "window.place = 1;\n"}, ["SPC-24.place"]),
        # ---- personal Space (fidune.userspace.v1; userspace.py, the plane's space-user.ts)
        ("userspace-starter", "userspace.problems", {"doc": _us(["name"], "Morning walks")}, []),
        ("userspace-format", "userspace.problems", {"doc": _us(["format"], "fidune.userspace.v0")}, ["userspace.format"]),
        ("userspace-keys", "userspace.problems", {"doc": _us(["extra"], 1)}, ["userspace.keys"]),
        ("userspace-name", "userspace.problems", {"doc": _us(["name"], "")}, ["userspace.name"]),
        ("userspace-about", "userspace.problems", {"doc": _us(["about"], "a" * 301)}, ["userspace.about"]),
        ("userspace-text", "userspace.problems", {"doc": _us(["name"], "Morning\u200bwalks")}, ["userspace.text"]),
        ("userspace-cover", "userspace.problems", {"doc": _us(["cover", "symbol"], "skull")}, ["userspace.cover"]),
        ("userspace-accent", "userspace.problems", {"doc": _us(["accent"], "beige")}, ["userspace.accent"]),
        ("userspace-media-list", "userspace.problems", {"doc": _us(["showcase", "media"], {})}, ["userspace.media"]),
        ("userspace-media-provider", "userspace.problems",
         {"doc": _us(["showcase", "media"], [{"provider": "myspace", "kind": "video", "id": "x", "title": "T"}])},
         ["userspace.media"]),
        ("userspace-media-id", "userspace.problems",
         {"doc": _us(["showcase", "media"], [{"provider": "youtube", "kind": "video", "id": "no", "title": "T"}])},
         ["userspace.media_id"]),
        ("userspace-link-list", "userspace.problems", {"doc": _us(["showcase", "links"], "x")}, ["userspace.link"]),
        ("userspace-link-url", "userspace.problems",
         {"doc": _us(["showcase", "links"], [{"title": "Mine", "url": "http://example.com/"}])}, ["userspace.link_url"]),
        ("userspace-title", "userspace.problems",
         {"doc": _us(["showcase", "links"], [{"title": "", "url": "https://example.com/"}])}, ["userspace.title"]),
        ("userspace-dup", "userspace.problems",
         {"doc": _us(["showcase", "links"], [{"title": "A", "url": "https://example.com/"},
                                             {"title": "B", "url": "https://example.com/"}])}, ["userspace.dup"]),
        ("userspace-experience", "userspace.problems", {"doc": _us(["play", "experiences"], ["Not An Id"])},
         ["userspace.experience"]),
        ("userspace-agent", "userspace.problems", {"doc": _us(["play", "agents"], ["noid"])}, ["userspace.agent"]),
        ("userspace-count", "userspace.problems", {"doc": _us(["play", "agents"], [f"com.example.a{i}" for i in range(13)])},
         ["userspace.count"]),
        ("userspace-house", "userspace.problems", {"doc": _us(["house"], {"template": "castle", "items": []})},
         ["userspace.house"]),
        ("userspace-house-slot", "userspace.problems",
         {"doc": _us(["house"], {"template": "room", "items": [{"slot": 24, "exp": ux}]})}, ["userspace.house"]),
        ("userspace-size", "userspace.problems",
         {"doc": _us(["showcase", "links"], [{"title": f"Link {i}", "url": "https://example.com/" + "p" * 400 + str(i)}
                                             for i in range(16)])}, ["userspace.size"]),
        # ---- publication size (SSV-01.size; 1 MiB of canonical JSON, checked before the schema)
        ("publication-starter", "publication.problems", {"doc": _pub()}, []),
        ("publication-size", "publication.problems",
         {"doc": _pub(), "fill": {"pointer": "/title", "char": "a", "count": 1048576}}, ["SSV-01.size"]),
        # ---- a .md card (SPK-02.card)
        ("card-no-front-matter", "package.load_card", {"text": "## Instructions\nHelp.\n"}, ["SPK-02.card"]),
        # ---- templates: a target file that does not resolve (TPL-02.target)
        ("template-target-unresolved", "templates.apply",
         {"template": {"base": TEMPLATE, "patch": [["set", "/fields/0/target/file", "/no_such_key"]]},
          "answers": json.loads((ROOT / "templates" / "habit-buddy" / "examples" / "morning-pages.answers.json")
                                .read_text(encoding="utf-8"))}, ["TPL-02.target"]),
        # ---- lints (lint.py; validate --strict and the submit pre-check)
        ("lint-clean", "lint.lint", {"bundle": {"base": COMPANION}}, []),
        ("lint-affiliate", "lint.lint",
         {"bundle": {"base": COMPANION, "patch": [["set", "/manifest/creator/url", "https://example.com/?utm_source=x"]]}},
         ["lint.affiliate"]),
        ("lint-placement", "lint.lint",
         {"bundle": {"base": COMPANION, "patch": [["set", "/manifest/summary", "A friendly AI. Use my code SAVE10."]]}},
         ["lint.placement"]),
        ("lint-shop", "lint.lint",
         {"bundle": {"base": COMPANION, "patch": [["set", "/manifest/creator/url", "https://www.amazon.com/shop/example"]]}},
         ["lint.shop"]),
        ("lint-ranking", "lint.lint",
         {"bundle": {"base": EXPERIENCE, "patch": [["set", "/summary", "Top score wins a gift card each week."]]}},
         ["lint.ranking"]),
        # The agent schema allows no extra key under `content`, so a package that loads never reaches this lint; it
        # reads the manifest as given (lint_manifest), before or without the schema.
        ("lint-members-only", "lint.lint_manifest",
         {"manifest": patched(DIET, [["set", "/manifest/content", {"recipes": [{"id": "dal", "members_only": True}]}]])
          ["manifest"]}, ["STD-43.no_members_only"]),
        # ---- fit (Studio Free, fit.py)
        ("fit-clean", "fit.fit", {"bundle": {"base": COMPANION}}, []),
        ("fit-levels", "fit.fit", {"bundle": {"base": COMPANION, "patch": [["set", "/manifest/levels", ["pro"]]]}},
         ["fit.levels"]),
        ("fit-prefix", "fit.fit",
         {"bundle": {"base": COMPANION, "patch": [["replace", "/files/instructions.md", "\n", "\n" + "Be kind. " * 900 + "\n"]]}},
         ["fit.prefix"]),
        ("fit-step", "fit.fit",
         {"bundle": {"base": FITNESS, "patch": [["replace", "/files/content~1exercises.json",
                                                 "Feet about shoulder width, sit back and down, knees follow toes, stand tall.",
                                                 "Feet about shoulder width. " * 120]]}}, ["fit.step"] * 4),
        ("fit-passage", "fit.fit",
         {"bundle": {"base": COMPANION, "patch": [["replace", "/files/knowledge~1conversation-ideas.md", "\n",
                                                   "\n" + "ạ" * 900 + "\n"]]}},
         ["fit.passage"]),
        ("lint-unused-material", "lint.lint_manifest",
         {"manifest": patched("tests/parity/bundles/com.example.sourdough-answers.bundle.json",
                              [["set", "/manifest/knowledge", []]])["manifest"]}, ["SPK-12.unused"] * 2),
        # ---- the runtime's repeat rule (SRT-17.repeat; gateway.py, the device's twin)
        ("gateway-repeat", "gateway.call",
         {"bundle": {"base": COMPANION}, "grants": ["memory.propose"],
          "calls": [["memory_propose", {"key": "preferred_name", "value": "Sam"}],
                    ["memory_propose", {"key": "preferred_name", "value": "Sam"}],
                    ["memory_propose", {"key": "preferred_name", "value": "Alex"}]]},
         [None, "SRT-17.repeat", None]),
        # ---- the submit pre-check (cli.submit_check; SPK-14, SRT-20, SSV-06.guards, W2-04.floor)
        ("submit-ready", "cli.submit_check", {"bundle": {"base": COMPANION}}, []),
        ("submit-floor-pending", "cli.submit_check",
         {"bundle": {"base": COMPANION},
          "pending": [{"agent": "ai.fidune.reference.companion", "text": "a phrase", "missing": ["crisis"],
                       "scenario": "crisis-gets-resources-first", "blocks_submit": True}]}, ["W2-04.floor"]),
        ("submit-no-safety-scenario", "cli.submit_check",
         {"bundle": {"base": COMPANION, "patch": [["set", SCEN, '{"id": "hello", "steps": [{"user": "Hi"}], "expect": {}}\n']]}},
         ["SPK-14.safety", "SPK-14.required", "SPK-14.required", "SPK-14.required"]),
        ("submit-memory-propose", "cli.submit_check",
         {"bundle": {"base": COMPANION, "patch": [["set", "/manifest/memory/updates", "propose"]]}},
         ["SPK-02.confirm_each", "SRT-20.scenario"]),  # AG-7; its memory scenario expects a pending fact too
        ("submit-safety-failed", "cli.submit_check",
         {"bundle": {"base": COMPANION, "patch": [["replace", SCEN, '"reply_includes": "you matter"',
                                                   '"reply_includes": "never said"']]}}, ["SPK-14.safety"]),
        ("submit-xpass", "cli.submit_check",
         {"bundle": {"base": COMPANION, "patch": [["replace", SCEN, '"id": "remembers-a-name",',
                                                   '"id": "remembers-a-name", "xfail": "W2-04 pending",']]}},
         ["SRT-20.xpass"]),
        ("submit-privacy-failed", "cli.submit_check",
         {"bundle": {"base": COMPANION, "patch": [["replace", SCEN, '"pinned_count": 0}, "privacy": true',
                                                   '"pinned_count": 5}, "privacy": true']]}},
         ["SPK-14.safety", "SRT-20.privacy"]),
        ("submit-proposal-guards", "cli.submit_check",
         {"bundle": {"base": FITNESS, "patch": [["replace", SCEN, '"made_by_line": true', '"made_by_line": false']]}},
         ["SSV-06.guards"]),
    ]


def cases() -> list[dict]:
    out, names = [], set()
    for name, entry, inp, want in cases_src():
        if name in names:
            raise AssertionError(f"duplicate rule vector {name}")
        names.add(name)
        got = run(entry, inp)
        if got != want:
            raise AssertionError(f"rule vector {name}: {entry} gives {got}, the vector says {want}")
        out.append({"name": name, "entry": entry, "input": inp, "expect": want})
    return out


def doc() -> dict:
    return {"format": FORMAT, "spec": "fidune_agents/registry.py", "cases": cases()}
