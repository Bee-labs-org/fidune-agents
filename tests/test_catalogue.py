"""Component JSON Schemas and the catalogue version list (BRD-STU SNX-10, SNX-19, SUI-06; plan 20261219-2126 phase 04).
Run: python3 -m unittest discover -s tests."""

from __future__ import annotations

import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from fidune_agents import catalogue, kit, package, program, schema
from fidune_agents.experience import SLOTS
from fidune_agents.models.mock import MockModel
from fidune_agents.runtime import Session
from fidune_agents.state import Store

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
START = date(2026, 12, 7)
KEYWORDS = schema.SUPPORTED


def walk_keywords(node, path="$"):
    """Every keyword of a schema, recursively (the validator raises only on keywords it visits)."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield path, k
            if k == "properties":
                for name, sub in v.items():
                    yield from walk_keywords(sub, f"{path}.{name}")
            elif k == "items":
                yield from walk_keywords(v, f"{path}[]")


class Schemas(unittest.TestCase):
    def test_every_schema_uses_the_supported_subset(self):
        for p in sorted(catalogue.COMPONENTS.glob("*.schema.json")):
            doc = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(doc["$id"], f"https://fidune.ai/schemas/components/{p.name}")
            for where, k in walk_keywords(doc):
                self.assertIn(k, KEYWORDS, (p.name, where))
            if p.name != "ui-item.schema.json":
                self.assertIs(doc["additionalProperties"], False, p.name)
                self.assertIn("Fallback", doc["description"], p.name)

    def test_catalogue_is_up_to_date(self):
        self.assertEqual(catalogue.check(), [])

    def test_every_catalogue_entry_has_a_schema_a_fallback_and_a_version(self):
        """SNX-19: every catalogue entry has a schema, a fallback and a version."""
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        on_disk = {p.name for p in catalogue.COMPONENTS.glob("*.v*.schema.json")}
        listed = set()
        for c in cat["components"]:
            self.assertTrue((catalogue.SPEC / c["schema"]).is_file(), c)
            self.assertTrue(c["fallback"].startswith("Fallback"), c)
            self.assertGreaterEqual(c["version"], 1)
            listed.add(Path(c["schema"]).name)
        self.assertEqual(listed, on_disk)

    def test_agent_components_equal_the_package_schema_list(self):
        """Agents may declare exactly the components of revisions 1-2 the agent schema names."""
        agent_schema = json.loads((ROOT / "fidune_agents" / "fidune-agent-v1.schema.json").read_text(encoding="utf-8"))
        declared = set(agent_schema["properties"]["ui"]["properties"]["components"]["properties"])
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        agents = {c["name"] for c in cat["components"] if "agents" in c["used_by"]}
        # Schema revision 2 froze the revision 4 names before their data schemas (phase 08 -> phase 10).
        agents |= {n for n, _ in catalogue.REV4}
        self.assertEqual(agents, declared)
        self.assertLessEqual(set(kit.REVISION_2), agents)

    def test_experience_components_and_slots_equal_the_experience_code(self):
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        exp = {c["name"]: c["slots"] for c in cat["components"] if "experiences" in c["used_by"]}
        self.assertEqual(set(exp), set(SLOTS))
        for name, slots in exp.items():
            self.assertEqual(set(slots), SLOTS[name], name)

    def test_revisions_only_add(self):
        cat = json.loads(catalogue.OUT.read_text(encoding="utf-8"))
        prev: list = []
        for r in cat["revisions"]:
            names = [(c["name"], c["version"]) for c in r["components"]]
            self.assertEqual(names[:len(prev)], prev)
            prev = names
        self.assertEqual(cat["revision"], cat["revisions"][-1]["revision"])


class EmittedDataValidates(unittest.TestCase):
    """SNX-10 acceptance: the reference agents' component data validate against the component schemas."""

    def items_from_sessions(self) -> list[dict]:
        items: list[dict] = []
        lines = ["hi", "What's my workout today?", "done, 6", "Show my chart", "Give me some options",
                 "Open the intake form", "Plan my meals this week", "Show my progress"]
        for p in sorted(AGENTS.iterdir()) + [ROOT / "examples" / "intake-coach"]:
            pkg = package.load(p)
            if not kit.components(pkg):
                continue
            for days_later in (0, 9):
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    store, today = Store(tmp), START + timedelta(days=days_later)
                    s = Session(pkg, store, "synthetic-user", MockModel(), today=today)
                    if pkg.programs:
                        s.enroll(next(iter(pkg.programs)), START)
                    s.open()
                    items += s.open_ui()
                    for line in lines:
                        items += s.turn(line).ui
        return items

    def test_every_ui_item_from_the_reference_agents_validates(self):
        items = self.items_from_sessions()
        kinds = {i["c"] for i in items}
        self.assertLessEqual({"form", "chart", "stat_tile", "choice_chips"}, kinds)
        for item in items:
            self.assertEqual(catalogue.validate_item(item), [], item)

    def test_parity_ui_cases_validate(self):
        expected = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))
        n = 0
        for case in expected["cases"]["ui"]:
            for item in case["items"]:
                self.assertEqual(catalogue.validate_item(item), [], item)
                n += 1
        self.assertGreater(n, 20)

    def test_model_requested_items_validate(self):
        for item in (kit.button("Easy walk", "reply", 1), kit.button("Open today", "today", 2),
                     kit.choice_chips("What next?", ["Walk", "Rest"], 1)):
            self.assertEqual(catalogue.validate_item(item), [], item)

    def test_kit_sessions_validate_as_session_player(self):
        sp = catalogue.load_schema("session_player", 1)
        for p in sorted(AGENTS.iterdir()):
            pkg = package.load(p)
            if "session_player" not in kit.components(pkg):
                continue
            prog = pkg.programs[kit.components(pkg)["session_player"]["program"]]
            enr = program.enroll(prog, START)
            for w in prog["weeks"]:
                for sess in w["sessions"]:
                    ks = kit.kit_session(pkg, enr, [], START + timedelta(days=7 * (w["week"] - 1)), sess["id"])
                    self.assertEqual(schema.validate(ks, sp), [], (p.name, sess["id"]))
                    for part in ("set_logger", "rest_timer"):
                        if part in ks["kit"]:
                            self.assertEqual(schema.validate(ks["kit"][part], catalogue.load_schema(part, 1)), [])

    def test_experience_shapes_validate(self):
        vectors = json.loads((ROOT / "spec" / "vectors" / "play-v1.json").read_text(encoding="utf-8"))
        # The cases play accepts (a case without `expect` is a refused env, such as a board missing `joined`).
        boards = [c["env"]["shared"]["board"] for c in vectors["cases"] if "board" in c["env"]["shared"] and "expect" in c]
        self.assertTrue(boards)
        for b in boards:
            self.assertEqual(schema.validate(b, catalogue.load_schema("leaderboard", 1)), [], b)
        exp = json.loads((ROOT / "examples" / "space" / "research-chart" / "experience.json").read_text(encoding="utf-8"))
        data = {"title": exp["content"]["chart_title"], "style": "bar", "points": exp["dataset"]["series"],
                "as_of": exp["dataset"]["as_of"]}
        self.assertEqual(schema.validate(data, catalogue.load_schema("chart", 2)), [])

    def test_schemas_refuse_unknown_fields_and_bad_values(self):
        item = kit.button("Easy walk", "reply", 1)
        bad = {**item, "data": {**item["data"], "url": "x"}}
        self.assertTrue(catalogue.validate_item(bad))
        self.assertTrue(catalogue.validate_item({**item, "data": {"label": "Buy now", "action": "purchase"}}))
        self.assertTrue(catalogue.validate_item({**item, "fallback": "x" * 281}))
        self.assertTrue(catalogue.validate_item({**item, "c": "web_view"}))


if __name__ == "__main__":
    unittest.main()
