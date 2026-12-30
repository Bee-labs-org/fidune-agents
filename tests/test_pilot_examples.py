"""W6 pilot content: examples/space/beelabs/ (plan 20261219-2126 agents phase 25; lead D-94, D-67, D-80, D-85, D-91;
BRD-STU §10 pilot order, SDS-02/03/15/24, SSV-01/13/16/18/30, STV-36). Every file validates with the phase 23 rules
and is pinned by SHA256SUMS and tests/parity/expected.json `pilot`, so cloud and app fixtures load the same bytes."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import tempfile
import unicodedata
import unittest
from pathlib import Path

from fidune_agents import no_ads, offer, package, publication, rules, sponsor
from tools import parity
from fidune_agents.lint import PLACEMENT
from fidune_agents.surface import clean_text

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "examples" / "space" / "beelabs"
SPACE_MANIFEST = json.loads((ROOT / "examples" / "space" / "beelabs-space" / "space.json").read_text(encoding="utf-8"))
MIN_GROUP = 10  # SpaceMinGroup default (D-74)

# Cloud space-wire.md §15.2 (cloud ph36) entry fields as Studio drafts them (SDS-03).
CATEGORIES = {"learning", "fitness", "wellbeing", "food", "games", "creativity", "productivity", "money", "music",
              "travel", "family", "faith", "news", "other"}
DATA_ASKED = {"profile", "goals", "health", "calendar", "location", "photos", "files", "contacts", "voice"}
FIELDS = {"title", "summary", "category", "languages", "regions", "outcomes", "data_asked"}
FILTERS = {"kinds", "categories", "free_only", "credits_max", "language", "region", "delivery", "surface", "data_not",
           "age_max", "available_only"}
PERSON_KEYS = {"id", "label", "languages", "region", "plan", "goal", "progress", "follows", "enrolments", "saved",
               "search"}


def load(rel: str):
    return json.loads((PILOT / rel).read_text(encoding="utf-8"))


def publications() -> dict[str, dict]:
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted((PILOT / "publications").glob("*.json"))}


def offers() -> dict[str, dict]:
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((PILOT / "offers").glob("*.json"))]
    return {d["id"]: d for d in docs}


def strings(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, str):
        yield value


def values(value):
    """Every string value (not the keys)."""
    if isinstance(value, dict):
        for v in value.values():
            yield from values(v)
    elif isinstance(value, list):
        for v in value:
            yield from values(v)
    elif isinstance(value, str):
        yield value


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).lower())


class Pinned(unittest.TestCase):
    def test_sha256sums_cover_every_json_file(self):
        listed = {}
        for line in (PILOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            sha, rel = line.split("  ", 1)
            listed[rel] = sha
        files = sorted(p.relative_to(PILOT).as_posix() for p in PILOT.rglob("*.json"))
        self.assertEqual(sorted(listed), files)
        for rel, sha in listed.items():
            self.assertEqual(hashlib.sha256((PILOT / rel).read_bytes()).hexdigest(), sha, rel)

    def test_parity_lists_every_file_valid(self):
        expected = json.loads((ROOT / "tests" / "parity" / "expected.json").read_text(encoding="utf-8"))
        # Top level, not a `cases` family: the Rust crate checks every case family and never reads Space records.
        self.assertNotIn("pilot", expected["cases"])
        cases = expected["pilot"]
        self.assertEqual(cases, parity.pilot_cases())
        self.assertEqual(len(cases), len(list(PILOT.rglob("*.json"))))
        self.assertTrue(all(c["rules"] == [] for c in cases), cases)
        fmts = {c["file"].rsplit("/", 1)[-1]: c["format"] for c in cases}
        self.assertEqual(fmts["weekly-run-plan.json"], offer.FORMAT)
        self.assertEqual(fmts["sponsor-example.json"], publication.FORMAT)

    def test_pinned_bytes_are_not_converted_on_checkout(self):
        self.assertIn("examples/space/beelabs/** -text", (ROOT / ".gitattributes").read_text(encoding="utf-8"))


class Publications(unittest.TestCase):
    def test_all_valid_on_the_beelabs_space(self):
        pubs = publications()
        self.assertEqual(len(pubs), 3)
        for name, doc in pubs.items():
            self.assertEqual(publication.problems(doc), [], name)
            self.assertEqual(doc["space"], SPACE_MANIFEST["id"])
            self.assertEqual(doc["made_by"]["creator"], "Fidune")
            self.assertNotIn("sponsor", doc, "sponsored items live in sponsor-example.json, staff only")
            for b in doc["blocks"]:
                if b["type"] == "open_experience":
                    self.assertIn(b["experience"], SPACE_MANIFEST["experiences"], name)
            if "agent" in doc["made_by"]:
                self.assertIn(doc["made_by"]["agent"], SPACE_MANIFEST["agents"], name)

    def test_analysis_has_a_chart_and_a_dated_dataset_it_matches(self):
        doc = publications()["active-minutes-winter.v1.json"]
        self.assertEqual((doc["kind"], doc["issue"], doc["version"]), ("analysis", False, 1))
        chart = next(b["chart"] for b in doc["blocks"] if b["type"] == "chart_v2")
        (ds,) = doc["datasets"]
        self.assertEqual(ds["as_of"], chart["as_of"])
        self.assertEqual(ds["sha256"], publication.dataset_sha256(ds["columns"], ds["rows"]))
        self.assertEqual([[p["x"], p["value"]] for p in chart["points"]], [r[:2] for r in ds["rows"]])
        self.assertIn({"type": "dataset_table", "dataset": ds["id"]}, doc["blocks"])
        # Fidune-usable data (STV-36): Fidune's own numbers, and every week's group at least SpaceMinGroup.
        self.assertEqual(ds["rights"], {"owner": "Fidune", "licence": "own"})
        self.assertTrue(all(r[ds["columns"].index("people")] >= MIN_GROUP for r in ds["rows"]))
        self.assertEqual(publication.made_by_label(doc), "Made by Fidune · Reviewed by Fidune Studio staff")

    def test_correction_is_a_new_version_with_a_new_snapshot(self):  # SSV-13, D-70
        pubs = publications()
        v1, v2 = pubs["active-minutes-winter.v1.json"], pubs["active-minutes-winter.v2.json"]
        self.assertEqual((v2["id"], v2["version"]), (v1["id"], 2))
        self.assertEqual([c["version"] for c in v2["corrections"]], [2])
        self.assertNotEqual(v1["datasets"][0]["sha256"], v2["datasets"][0]["sha256"])
        changed = [i for i, (a, b) in enumerate(zip(v1["datasets"][0]["rows"], v2["datasets"][0]["rows"])) if a != b]
        self.assertEqual(len(changed), 1)
        week = v2["datasets"][0]["rows"][changed[0]][0]
        self.assertIn(week, v2["corrections"][0]["nature"])
        strip = lambda d: {k: v for k, v in d.items() if k not in ("version", "corrections", "datasets", "blocks")}
        self.assertEqual(strip(v1), strip(v2))
        # Dropping the correction makes version 2 invalid (SSV-01.correction).
        bad = {**v2, "corrections": []}
        self.assertEqual(publication.rule_ids(bad), ["SSV-01.correction"])

    def test_issue(self):
        doc = publications()["beelabs-weekly-52.json"]
        self.assertEqual((doc["kind"], doc["issue"]), ("article", True))
        self.assertEqual(publication.made_by_label(doc), "Made by Fidune")

    def test_dataset_without_rights_is_refused(self):  # SSV-01 acceptance on the pilot's own dataset
        doc = copy.deepcopy(publications()["active-minutes-winter.v1.json"])
        del doc["datasets"][0]["rights"]
        self.assertEqual(publication.rule_ids(doc), ["SSV-01.rights"])

    def test_nothing_from_x(self):  # STV-36: no X-derived data until written permission
        for name, doc in {**publications(), "sponsor-example.json": load("sponsor-example.json")}.items():
            text = " ".join(values(doc)).lower()
            for w in ("twitter", "tweet", "x.com", "retweet"):
                self.assertNotIn(w, text, name)
            self.assertNotIn("x", words(text), name)


class Offers(unittest.TestCase):
    def test_free_basic_and_pro_reviewed(self):
        docs = offers()
        self.assertEqual(sorted(docs), ["reviewed-run-plan", "weekly-run-plan"])
        for d in docs.values():
            self.assertEqual(offer.problems(d), [], d["id"])
            self.assertEqual(d["space"], SPACE_MANIFEST["id"])
            # ServiceScheduler is off (D-80, Q56): no promised weekday or day, so the plane loads both unchanged.
            self.assertNotIn("weekday", d["recurs"])
            self.assertNotIn("day", d["recurs"])
        free, pro = docs["weekly-run-plan"], docs["reviewed-run-plan"]
        self.assertEqual((free["level"], free["price"], free["delivers"]), ("basic", {"kind": "free"}, "agent"))
        self.assertEqual(offer.delivery_line(free), offer.BASIC_LINE)
        self.assertNotIn("human", free)
        self.assertEqual(pro["level"], "pro")
        self.assertEqual(pro["human"]["kind"], "review")
        # Sandbox and credits only until store products, STV-39 and a founder yes (D-67); never members-only (D-91).
        self.assertEqual(pro["price"]["kind"], "credits")
        self.assertGreaterEqual(pro["places"], 1)

    def test_basic_offer_with_a_time_is_refused(self):  # SSV-16.basic_time on the pilot offer
        free = copy.deepcopy(offers()["weekly-run-plan"])
        free["recurs"]["weekday"] = 0
        self.assertEqual(offer.rule_ids(free), ["SSV-16.basic_time"])
        free = copy.deepcopy(offers()["weekly-run-plan"])
        free["on_missed"] = "The next plan arrives at 7am."
        self.assertEqual(offer.rule_ids(free), ["SSV-16.basic_time"])


def entry_id(space: str, kind: str, offering: str) -> str:
    return "c" + hashlib.sha256(f"fidune-catalogue-entry-v1\0{space}\0{kind}\0{offering}".encode()).hexdigest()[:24]


class CatalogueEntries(unittest.TestCase):
    def setUp(self):
        self.doc = load("catalogue-entries.json")
        self.entries = self.doc["entries"]

    def test_stable_ids_and_addresses(self):  # SDS-02
        space = self.doc["space"]
        self.assertEqual(space, SPACE_MANIFEST["id"])
        ids = [e["id"] for e in self.entries]
        self.assertEqual(len(set(ids)), len(ids))
        for e in self.entries:
            self.assertEqual(set(e), {"id", "kind", "offering", "address", "fields", "price"})
            self.assertEqual(e["id"], entry_id(space, e["kind"], e["offering"]))
            self.assertEqual(e["address"], f"/s/{space}" if e["kind"] == "space" else f"/s/{space}/{e['id']}")
            self.assertNotIn("@", e["address"])  # no /s/@name until Q79 (D-87)

    def test_one_entry_per_offering_of_the_space(self):
        pubs = {d["id"] for d in publications().values()}
        got = {(e["kind"], e["offering"]) for e in self.entries}
        self.assertIn(("space", SPACE_MANIFEST["id"]), got)
        for kind, off in got:
            if kind == "experience":
                self.assertIn(off, SPACE_MANIFEST["experiences"])
            elif kind == "publication":
                self.assertIn(off, pubs)
            elif kind == "offer":
                self.assertIn(off, offers())
            else:
                self.assertEqual(kind, "space")
        self.assertEqual({o for k, o in got if k == "offer"}, set(offers()))
        self.assertEqual({o for k, o in got if k == "publication"}, pubs)
        # The sponsored example is staff only: never listed.
        self.assertNotIn(load("sponsor-example.json")["id"], {o for _, o in got})

    def test_fields_as_studio_drafts_them(self):  # SDS-03
        for e in self.entries:
            f = e["fields"]
            self.assertEqual(set(f), FIELDS, e["id"])
            for key, hi in (("title", 80), ("summary", 300)):
                self.assertTrue(1 <= len(f[key]) <= hi and "\n" not in f[key] and clean_text(f[key]), (e["id"], key))
            self.assertIn(f["category"], CATEGORIES)
            self.assertTrue(1 <= len(f["languages"]) <= 5 and len(set(f["languages"])) == len(f["languages"]))
            self.assertTrue(all(re.fullmatch(r"[a-z]{2,3}", x) for x in f["languages"]))
            self.assertTrue(len(f["regions"]) <= 20 and all(re.fullmatch(r"[A-Z]{2}", x) for x in f["regions"]))
            self.assertTrue(len(f["outcomes"]) <= 5 and all(1 <= len(o) <= 80 and clean_text(o) for o in f["outcomes"]))
            self.assertTrue(set(f["data_asked"]) <= DATA_ASKED and len(set(f["data_asked"])) == len(f["data_asked"]))
            self.assertEqual(rules.pii_hits(" ".join(strings(f))), 0)

    def test_price_comes_from_the_records(self):  # SDS-03: never typed; members-only never listed (D-91)
        recs = offers()
        for e in self.entries:
            want = recs[e["offering"]]["price"] if e["kind"] == "offer" else {"kind": "free"}
            self.assertEqual(e["price"], want, e["id"])
            self.assertNotEqual(e["price"]["kind"], "membership")


class Samples(unittest.TestCase):
    def _with_sample(self, agent_dir: Path, sample) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        dst = tmp / agent_dir.name
        shutil.copytree(agent_dir, dst)
        m = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
        m["sample"] = sample
        (dst / "agent.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return dst

    def test_each_sample_validates_on_its_agent(self):  # SDS-15, schema rev 5
        doc = load("samples.json")["samples"]
        by_id = {}
        for d in sorted((ROOT / "agents").iterdir()):
            if (d / "agent.json").is_file():
                by_id[json.loads((d / "agent.json").read_text(encoding="utf-8"))["id"]] = d
        # W7 gap-fix G6-04 (SDS-15 "every listed paid offering has a sample"): every reference agent but the romantic
        # companion (not offered at launch) declares its sample in agent.json; samples.json mirrors them.
        self.assertEqual(sorted(doc), sorted(set(by_id) - {"ai.fidune.reference.companion-partner"}))
        for agent, sample in doc.items():
            pkg = package.load(by_id[agent])
            self.assertEqual(pkg.manifest["sample"], sample)
            self.assertEqual(sample.get("questions"), 3, "BRD SDS-15: three questions to an agent")
        self.assertNotIn("sample", package.load(by_id["ai.fidune.reference.companion-partner"]).manifest)

    def test_the_parity_bundles_carry_the_sample(self):
        """The app's SampleRunner reads `manifest.sample` from the fidune.bundle.v1 it was given (SampleTerms.of(bundle:));
        the parity bundles the cloud and app copy are those bytes."""
        from fidune_agents.bundle import load_bundle
        doc = load("samples.json")["samples"]
        for agent, sample in doc.items():
            raw = (ROOT / "tests" / "parity" / "bundles" / f"{agent}.bundle.json").read_bytes()
            self.assertEqual(json.loads(raw)["manifest"]["sample"], sample, agent)
            self.assertEqual(load_bundle(raw).manifest["sample"], sample, agent)

    def test_a_sample_out_of_bounds_is_refused(self):
        agent = ROOT / "agents" / "running-coach"
        with self.assertRaises(package.PackageError) as e:
            package.load(self._with_sample(agent, {"days": 8}))
        self.assertTrue(any(x.startswith("[SPK-02.schema]") for x in e.exception.errors), e.exception.errors)
        with self.assertRaises(package.PackageError) as e:
            package.load(self._with_sample(agent, {"levels": 1}))
        self.assertTrue(any(x.startswith("[SDS-15.sample]") for x in e.exception.errors), e.exception.errors)


def v0_matches(q: str, entry: dict) -> int:
    """Cloud space-wire.md §15.5 ordering v0: 3 a title word starts with a token, 2 an outcome word or the category,
    1 a summary word."""
    f = entry["fields"]
    title, outs, summ = words(f["title"]), words(" ".join(f["outcomes"])) + [f["category"]], words(f["summary"])
    score = 0
    for t in dict.fromkeys(words(q)):
        score += 3 * any(w.startswith(t) for w in title) + 2 * any(w.startswith(t) for w in outs) \
            + any(w.startswith(t) for w in summ)
    return score


def eligible(filters: dict, entry: dict) -> bool:
    p = entry["price"]
    if filters.get("free_only") and p["kind"] != "free":
        return False
    if "credits_max" in filters and not (p["kind"] == "free" or (p["kind"] == "credits"
                                                                 and p["credits"] <= filters["credits_max"])):
        return False
    return True


class SyntheticPeople(unittest.TestCase):
    def setUp(self):
        self.doc = load("synthetic-people.json")
        self.people = self.doc["people"]

    def test_synthetic_only(self):  # D-94, phase 25 security: no tester names or contacts
        self.assertIs(self.doc["synthetic"], True)
        self.assertTrue(5 <= len(self.people) <= 20)
        self.assertEqual(len({p["id"] for p in self.people}), len(self.people))
        for p in self.people:
            self.assertEqual(set(p), PERSON_KEYS, p["id"])
            self.assertRegex(p["id"], r"^syn-[0-9]{2}$")
            self.assertRegex(p["label"], r"^Synthetic person [0-9]{1,2}$")
            for s in strings(p):
                self.assertTrue(clean_text(s), (p["id"], s))  # no link, address or markup
            self.assertEqual(rules.pii_hits(" ".join(strings(p))), 0, p["id"])

    def test_group_big_enough_for_counts(self):  # SpaceMinGroup 10 (D-74)
        self.assertEqual(self.doc["min_group"], MIN_GROUP)
        followers = [p for p in self.people if SPACE_MANIFEST["id"] in p["follows"]]
        self.assertGreaterEqual(len(followers), MIN_GROUP)

    def test_enrolments_fit_the_offers(self):  # ST-B2 rehearsal
        recs = offers()
        taken = {k: 0 for k in recs}
        for p in self.people:
            for en in p["enrolments"]:
                o = recs[en["offer"]]
                self.assertEqual(en["version"], o["version"])
                taken[en["offer"]] += 1
                if o["level"] == "pro":
                    self.assertEqual(p["plan"], "pro", p["id"])  # Pro uses the cloud; Free stays on the device
                for path in o["personalised_from"]:  # every field the offer is made from exists for this person
                    node = p
                    for part in path.split("."):
                        self.assertIn(part, node, (p["id"], path))
                        node = node[part]
            for s in p["saved"]:
                self.assertIn(s, {d["id"] for d in publications().values()})
        for k, o in recs.items():
            self.assertGreaterEqual(taken[k], 1, k)
            if "places" in o:
                self.assertLessEqual(taken[k], o["places"], k)

    def test_each_search_finds_an_entry(self):  # SDS-24 discovery pilot on the reference Space (`beelabs`)
        entries = load("catalogue-entries.json")["entries"]
        for p in self.people:
            q, filters = p["search"]["q"], p["search"]["filters"]
            self.assertTrue(set(filters) <= FILTERS, p["id"])
            self.assertTrue(len(q) <= 120)
            hits = [e for e in entries if eligible(filters, e) and v0_matches(q, e) > 0]
            self.assertTrue(hits, (p["id"], q))
            if filters.get("free_only"):
                self.assertTrue(all(e["price"]["kind"] == "free" for e in hits))


class SponsorExample(unittest.TestCase):
    def setUp(self):
        self.doc = load("sponsor-example.json")

    def test_valid_sponsored_publication(self):  # SSV-30, D-85
        self.assertEqual(publication.problems(self.doc), [])
        self.assertEqual(self.doc["sponsor"], {"brand": "Example Brand", "category": "sports"})
        self.assertNotIn(self.doc["sponsor"]["category"], sponsor.REGULATED)
        self.assertEqual(sponsor.where_problems("publication"), [])
        self.assertEqual(sponsor.label(self.doc["sponsor"]), "Sponsored by Example Brand")

    def test_label_on_every_surface_and_no_ad_wording(self):  # STD-67, SSV-32
        item = {"id": self.doc["id"], "title": self.doc["title"], "kind": "publication", "sponsor": self.doc["sponsor"]}
        self.assertEqual(no_ads.label_problems(item, no_ads.surfaces(item)), [])
        creator_text = " ".join(strings({k: v for k, v in self.doc.items() if k != "sponsor"}))
        self.assertFalse(PLACEMENT.search(creator_text))
        self.assertNotIn("example brand", creator_text.lower())  # the brand appears only in the fixed label
        self.assertEqual(no_ads.brief_lines([item]), [])  # never in the brief

    def test_regulated_category_is_refused(self):
        bad = {**self.doc, "sponsor": {"brand": "Example Brand", "category": "alcohol"}}
        self.assertEqual(publication.rule_ids(bad), ["SSV-30.regulated"])


if __name__ == "__main__":
    unittest.main()
