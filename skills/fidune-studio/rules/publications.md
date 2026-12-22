# Publications (`fidune.publication.v1`)

A **publication** is an article or an in-depth analysis a Space publishes (BRD-STU SSV-01): text, headings, Fidune's
native charts and dated datasets, shown in the Space's Showcase and drawn by Fidune itself, so fonts and layout stay
Fidune's. It is a Space record, not a package: it never goes into an agent package or an experience (lead D-70,
D-91). The format is `spec/FORMAT.md` "Publications" in `fidune-agents`; `validate` runs the same checks and rule ids
as the server and the app (`spec/vectors/publication-v1.json`).

Start from `starters/publication/publication.json`. One record per file, or one `publication.json` per folder.

## Fields

`format: fidune.publication.v1`, `id` (`^[a-z0-9][a-z0-9-]{0,63}$`), `space` (the Space's id), `title` (≤ 120),
`kind` (`article` | `analysis`), `issue` (`true` when followers should get it as an issue; SSV-25), `version` (1, 2, …),
`blocks` (1..200), `datasets` (0..10), `corrections` (one per version after 1), `made_by {creator, reviewed_by?}`,
and an optional `sponsor {brand, category}`.

| Block | Fields |
|---|---|
| `text` | `text` 1..4000 characters, plain (newlines allowed) |
| `heading` | `text` 1..120 |
| `chart_v2` | `chart`: catalogue chart version 2 data (`spec/components/chart.v2.schema.json`) |
| `dataset_table` | `dataset`: the id of one of this publication's datasets |
| `open_experience` | `experience` (an experience id of the Space) and `label` 1..40 ("Explore this chart") |

A dataset is `{id, title, source, rights, as_of, sha256, columns, rows}`: `source` says where the numbers come from,
`rights {owner, licence, release_ref?}` says who may reuse them, `as_of` is the real date of the snapshot, and `sha256`
is the sha256 of the canonical JSON of `{columns, rows}` (`fidune_agents.publication.dataset_sha256`). At most 20
columns and 5000 rows; a cell is a string (≤ 200), a number or null. The whole record is at most 1 MiB.

## Rules

- **Only data the creator may publish** (rules/rights.md). A dataset without rights is refused (`SSV-01.rights`).
  Never publish numbers drawn from X or another platform's data without that platform's written permission (STV-36):
  use the creator's own numbers, or public or licensed data, and say so in `source`.
- **One snapshot, then corrections.** A published version is never edited. To fix it, write version `n + 1` with a
  correction `{version, at, nature}` that says when and what changed; the versions are exactly 2..`version`, in order,
  at ascending UTC times (`SSV-01.correction`).
- **Plain text only**: no markup, link, HTML, control or bidi character in any title, text, label, chart label, dataset
  title, source, column, cell, correction or name (`SSV-01.text`). Video, audio and large images stay where they are,
  linked from the Space's Showcase (STD-41); a publication has no such block.
- **Who made it** is a fixed label: "Made by <creator>", plus "Reviewed by <reviewed_by>" only when `made_by.reviewed_by`
  is set and is someone other than the creator. No text may say "reviewed by" otherwise (`SSV-18.made_by`). Never
  invent a reviewer.
- **Sponsored** (SSV-30): set `sponsor {brand, category}` only when a brand really sponsors it. Fidune
  shows "Sponsored by <brand>" itself; never write sponsor wording in the text (`validate --strict` refuses it,
  `lint.placement`). Regulated categories (`alcohol`, `gambling`, `tobacco`, `medicines`, `financial`) are refused
  (`SSV-30.regulated`); sponsored items stay staff-only until counsel's review (STV-45).
- **Nothing members-only** goes in a package; a publication for members is still a Space record, and who can open it
  is set in the Fidune app, not in the file (D-91, D-103).
- No health, money or legal advice presented as fact without a qualified reviewer; never invent results.

Rule ids `validate` names: `SSV-01.size`, `SSV-01.schema`, `SSV-01.rights`, `SSV-01.dataset`, `SSV-01.text`,
`SSV-01.correction`, `SSV-18.made_by`, `SSV-30.schema`, `SSV-30.text`, `SSV-30.regulated`; with `--pii`,
`SPK-06.pii`; with `--strict`, `lint.placement`.

## Check and hand back

Run `scripts/check.sh <publication.json or its folder>` until it prints `CHECKS PASSED`. There is no upload of a
publication from this skill or the CLI: the creator uploads it as a draft in the Fidune portal, then sees the Space,
title and version on their device and approves it there (D-104). Nothing is published by an assistant.
