# Materials: sources, rights and citations (schema rev 4)

Materials are what a creator already has: a PDF guide, a class video's captions, a sheet of drills, or notes. The
agent answers from them, and each answer names its source: a page, a minute, a row or a section (BRD-STU SPK-12,
SCR-15). The full algorithm is in `spec/materials.md`, and the fields are in `spec/FORMAT.md`,
"Schema revision 4".

## Where materials come from

- **What is imported.**
  - A PDF's page texts (pulled in the creator's browser; a scanned PDF without a text layer is refused).
  - Captions (WebVTT or SRT).
  - A CSV sheet.
  - Markdown or plain text.
- **No transcription.** Video and audio are not transcribed by Fidune. Ask the creator for a captions file.
- **How to import.** On the creator's computer, run
  `python3 -m fidune_agents import-material <package> --kind captions|sheet|text --file F --title T --rights rights.json`.
  A PDF goes in as `--kind pdf --pages-json P --sha256 H` (a JSON list of page texts produced elsewhere, plus the
  original's sha256); there is no PDF parser here. In the portal, use the materials import.
  - Each import adds one `materials[]` entry, `{id, title, kind, sha256, rights}`.
  - It also adds knowledge entries whose `source` names that material.
  - The creator reviews every entry before it enters the draft (SPK-07).
- **What is kept.** Fidune keeps no original file: only the reviewed text, the original's sha256 and the declared
  rights.
- **Handwritten knowledge first (lead D-105).** When the package already has `knowledge` entries the creator wrote
  by hand, with no `source`, an import is refused: once a package declares a material, every entry needs a source
  (`SCR-15.source`), and schema rev 4 has no mixed packages. Check before you import, and tell the creator plainly
  that the import will not work as the package stands. Offer the two ways out:
  1. **Turn them into a text material.** Put the handwritten entries in one Markdown file, one heading per entry
     (the heading becomes the `section`), remove them from `knowledge`, and import the file with `--kind text`.
     Their rights are the creator's own (`licence: own`) only if the creator says they wrote them.
  2. **Add a source.** For an entry that restates part of the material being imported, remove it before the import;
     the import's cited entry takes its place, or add it back afterwards with `add_knowledge` and a `source` naming
     that material's page, minute, row or section. Never give an entry a source it did not come from.

  Ask which one the creator wants; do not pick for them, and never delete their entries without saying so.
- **You never add or change `materials`.** Not by hand, and not through an edit op (the `/materials` pointer is
  refused, `EDIT-01.pointer`). Materials come only from the import.

## Sources

- **When a source is needed.** When a package declares any material, every `knowledge` entry carries a `source`
  (`SCR-15.source`).
- **Its shape.** A source is `{material, page[, to] | at | row | section}`, with exactly one locator:

  | Material kind | Locator | Means |
  |---|---|---|
  | pdf | `page` (+ `to`) | Pages |
  | captions | `at` | Seconds from the start |
  | sheet | `row` | A row |
  | text | `section` | A heading, up to 80 characters |

- **The material must exist.** A source must name a declared material whose kind matches its locator
  (`SPK-12.material`). A declared material that no entry cites is a warning (`SPK-12.unused`).
- **No invented sources.** Never invent a source, a page number, a minute or a material. When the creator's
  material does not say something, leave it out or ask the creator; do not fill the gap from your own knowledge
  and label it as theirs.
- **Lessons made from materials.** A lesson you write from a material (a summary, a drill, a week of a program) is
  a proposal. Add it with `add_knowledge` and a `source` pointing at the page or minute it came from (see
  `rules/edit-ops.md`). The creator reads it before it counts.

## Rights

- **Every material declares rights** (`SPK-05.material_rights`), the same shape as Fidune media rights
  (`rules/rights.md`): `{owner, licence: own | cc-by | cc-by-sa | cc0 | licensed, release_ref?}`.
- **Ask the creator.** Ask whether they wrote the material or hold a licence to use it in an AI agent, and never
  assume. A book, a course or a video by someone else is not theirs to upload because they bought a copy.
- **What `redistributable` means.** `redistributable: true` means the creator allows a lesson to be shared whole.
  The default is false, and an edit op never sets it to true.
- The wording of the rights question is still being reviewed by counsel (SPK-05). Use the portal's text when the
  creator uses the portal.

## What citations look like

- **In the agent's turns.** The agent sees passages as `[<knowledge id>#<n>]`, and code turns the markers it writes
  back into citations shown under the answer, for example "Strength Basics, p. 12" or "Live class, 3:05" (`cite-v1`).
- **What code removes.** A marker naming a passage that was not given in that turn is removed. Code never invents a
  citation.
- **Uncovered questions.** When the materials don't cover a question, the agent says so. Ask the Creator is offered
  only when the person turned it on.
- **Scenarios.** Ship scenarios that prove both behaviours (`rules/scenarios.md`):
  - `expect.cites_include` for a cited answer;
  - `expect.uncovered: true` for a question the materials don't cover.
