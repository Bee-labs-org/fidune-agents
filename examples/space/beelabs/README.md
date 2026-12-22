# BeeLabs pilot content (W6)

Reference content for the W6 pilot (plan 20261219-2126 agents phase 25; lead D-94, BRD-STU §10 pilot order, SDS-24).
BeeLabs' Space (`beelabs`, see `../beelabs-space/space.json`), BeeLabs' agents and **synthetic people only**. Nothing
here is derived from X (STV-36): the numbers are BeeLabs' own, made up for this example.

| File | Format | What it is |
|---|---|---|
| `publications/active-minutes-winter.v1.json` | `fidune.publication.v1` | an analysis with a chart and a dated dataset (rights: BeeLabs, `own`) |
| `publications/active-minutes-winter.v2.json` | `fidune.publication.v1` | the same analysis corrected: version 2 with its correction and a new dataset snapshot |
| `publications/beelabs-weekly-52.json` | `fidune.publication.v1` | an issue (`issue: true`) |
| `offers/weekly-run-plan.json` | `fidune.offer.v1` | the free weekly coaching offer (running coach, `basic`, on the device) |
| `offers/reviewed-run-plan.json` | `fidune.offer.v1` | a `pro` reviewed offer priced in credits, for sandbox tests only |
| `catalogue-entries.json` | cloud `space-wire.md` §15.2 | what `catalogue_draft` would answer per offering (fields drafted by Studio; price from the records) |
| `samples.json` | schema rev 5 `sample` | the SDS-15 sample of each BeeLabs agent, a copy of its `agent.json` `sample` (W7 G6-04; not companion-partner, not offered at launch) |
| `synthetic-people.json` | – | 12 synthetic followers for the ST-B2 coaching rehearsal and the discovery pilot (≥ `SpaceMinGroup` 10) |
| `sponsor-example.json` | `fidune.publication.v1` + `sponsor-v1` | a sponsored article, **staff only** (`SpaceSponsored=staff`), synthetic brand "Example Brand", category `sports` |

`SHA256SUMS` lists every JSON file; `tests/parity/expected.json` `pilot` (top level, not a crate case family) repeats each file's sha256 and rule IDs
so the cloud sync script and the app demo transport can check they load the same bytes. Checks:
`tests/test_pilot_examples.py`. No real person, tester name or contact appears anywhere.
