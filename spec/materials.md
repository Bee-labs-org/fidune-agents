# Materials structuring (`materials-v1`)

A creator uploads a material once (BRD-STU SPK-12). Its text becomes knowledge entries, and each entry names its
source: a page, a minute, a row or a section. The creator reviews every entry before it reaches the draft (SPK-07).
No model is involved. Nothing is guessed, summarised or rewritten, and Fidune keeps no original file (D-48): the
package holds only the reviewed text, the original's sha256 and the declared rights.

- Reference: `fidune_agents/materials.py`. Vectors: `spec/vectors/materials-v1.json` (`fidune.materials-vectors.v1`,
  `fidune_agents/materials_vectors.py`).
- Twin: cloud `portal/materials.js` (ph25). It must give the same result for every vector case.
- Fields written: schema rev 4 `materials[]` and `knowledge[].source` (phase 19, `spec/FORMAT.md`).
- PDF bytes are never parsed here. In the portal, the pinned WASM build `materials-pdf-wasm` extracts the page
  texts; in the CLI they come as `--pages-json`. This algorithm starts from `pages: [str]`.

## Result (frozen)

```
structure(kind, data, material_id, title, taken=[]) -> {
  "material": {"id", "title", "kind"},             title as cleaned; "" when materials.title fails
  "entries":  [{"id", "title", "text", "source"}], [] when a fatal flag is present
  "flags":    [{"code", "where"}],
  "review_required": true                          always
}
```

- `kind`: one of `pdf` (data = list of page texts), `captions` (WebVTT or SRT text), `sheet` (CSV text) or `text`
  (Markdown or plain text).
- `structure_bytes(kind, bytes, …)` (captions, sheet and text) takes the file's bytes and checks them in this order:
  1. more than `MAX_BYTES` bytes gives `materials.size`;
  2. a UTF-16 or UTF-32 BOM (`FF FE`, `FE FF`, `00 00 FE FF`) gives `materials.encoding`;
  3. strict UTF-8 decoding, where any error gives `materials.encoding`.
  The twin decodes with `TextDecoder("utf-8", {fatal: true, ignoreBOM: true})`.
- `material_id` must match `^[a-z0-9][a-z0-9-]*$` and be at most 40 characters. A bad id, an unknown kind or a
  wrong data type is a caller error (Python: `ValueError`), not a flag.
- Entry `id` = `<material id>-<n>`, with n counted from 1 and zero-padded to 3 digits (`book-001`).
- `source` = `{material, page[, to]}` for pdf, `{material, at}` for captions (whole seconds), `{material, row}` for
  sheet, and `{material, section}` for text. `to` appears only when the entry spans more than one page.
- The result never holds the original bytes, the sha256 or the rights. The caller adds those in `merge_into`.

Lengths count Unicode code points. The twin counts with `[...s]`. Only the size guard counts UTF-8 bytes.

## Constants

| Name | Value | Use |
|---|---|---|
| `MAX_BYTES` | 2,097,152 | UTF-8 bytes of the text (pdf: all pages together) |
| `MAX_PAGES` | 500 | pdf pages |
| `MAX_ENTRIES` | 200 | entries per material (also the schema's `knowledge` maximum) |
| `MAX_FLAGS` | 100 | flags shown before `materials.flags_truncated` |
| `ENTRY_CHARS` | 2,400 | pdf pages and plain-text blocks merge while the entry stays within this |
| `CUE_WINDOW` | 120 | seconds per captions entry |
| `TITLE_MAX` | 120 | material title; sheet and text entry titles are cut to it |
| `SECTION_MAX` | 80 | `source.section` is cut to it |
| `HEADING_MAX` | 80 | a longer pdf line is never heading-like |
| `REPEAT_MIN_PAGES`, `REPEAT_SHARE` | 3, 3/5 | header and footer removal |

## Flags

`where` depends on the kind:
- pdf: the page (from 1);
- captions and text: the line (from 1, counted after CRLF/CR → LF);
- sheet: the CSV record (header = 0, first data record = 1, blank records counted).

`where` = 0 means the whole material.

Non-fatal flags are de-duplicated on (code, where) and sorted by `where` (stable). Past 100, the list is cut to 100
and one `{materials.flags_truncated, 0}` is added. The fatal flag, if any, comes last, and processing stops there.

| Code | Fatal | When |
|---|---|---|
| `materials.title` | yes | title empty after cleaning, not visible (`rules.visible`), over 120, or holding a bidi or tag character |
| `materials.pages` | yes | more than 500 pages (checked before the size) |
| `materials.size` | yes | more than `MAX_BYTES` (a lone surrogate counts 3 bytes) |
| `materials.encoding` | yes | bytes only: not UTF-8 |
| `csv.quote`, `csv.cr` | yes | sheet: `csv_import.records()` refused the CSV (`where` = record) |
| `materials.empty` | yes | no entry. For a PDF this usually means no text layer: "export it with text or paste the text" |
| `materials.entries` | yes | a 201st entry |
| `materials.id_taken` | yes | an entry id is in `taken` (the package's knowledge ids) |
| `materials.bidi` | no | U+202A–202E or U+2066–2069 removed (the SPK-03.bidi set) |
| `materials.hidden` | no | U+E0000–E007F (tags) or U+FFF9–FFFB removed |
| `materials.link` | no | a word holding a link (`rules.URL`, the SPK-03.url test) removed |
| `materials.repeated` | no | pdf: header or footer lines removed (`where` 0, once) |
| `materials.cues` | no | captions: a block with no timing line or a malformed one, skipped (`where` = its first line) |

## Cleaning a line

All kinds clean their text one line at a time, in this order:

1. Lines are split at CRLF, CR and LF.
2. Code points, one at a time:
   - These become U+0020: U+0009, 000B, 000C, 0085, 00A0, 1680, 2000–200A, 2028, 2029, 202F, 205F and 3000.
   - Bidi controls are dropped and flagged `materials.bidi`.
   - Tag characters are dropped and flagged `materials.hidden`.
   - These are dropped without a flag: other C0 and C1 controls, surrogates, U+FEFF, private use (U+E000–F8FF and
     planes 15–16) and noncharacters.
   - Everything else is kept, including ZWJ, ZWSP, soft hyphen, LRM and RLM, and ligatures such as U+FB01.
3. Captions only: every `<…>` span on the line is removed. A `<` with no later `>` is kept, along with the rest of
   the line. Then `&amp; &lt; &gt; &nbsp;` are decoded in one pass.
4. NFC. This is not NFKC, so `ﬁ` stays `ﬁ`; retrieval folds with NFKD anyway.
5. The line is split at U+0020. Empty words are dropped, and so is any word that holds a link (flagged). The words
   are joined with one space.

A *block* is a list of lines with empty lines removed at both ends and each run of empty lines kept as one. Line
breaks inside a block are kept, so a hyphenated line end (`exam-\nple`) stays as it is.

## pdf

1. Pages over 500 gives `materials.pages`. More than `MAX_BYTES` in all pages gives `materials.size`.
2. Each page is cleaned into a block. A page with no text is empty.
3. Headers and footers. This step runs only when at least 3 pages have text.
   - For each page with text, take its first and last line. The key of a line is the line with each run of ASCII
     digits replaced by `#`.
   - A key is *repeated* when it is the first or last line of at least 3/5 of the pages with text (`count * 5 >=
     pages * 3`). Each page counts once per key.
   - When any key is repeated, flag `materials.repeated` (where 0). On every page, remove the first line if its key
     is repeated, then the last line if its key is repeated, then re-block the page.
4. Grouping. Walk the pages with text in order. A page starts a new entry when:
   - it is the first page with text, or
   - its first line is heading-like, or
   - the current entry's length + 2 + the page's length would pass `ENTRY_CHARS`.
   Otherwise the page joins the current entry after `\n\n`, and the entry's `to` becomes this page. Empty pages
   between joined pages fall inside the range. A single page over `ENTRY_CHARS` is one entry on its own: it is not
   cut, and the runtime splits it into passages.
5. Heading-like: the line is at most 80 characters and, with words split at U+0020, one of these holds:
   - the first word is 1–6 `#` and there is a second word;
   - the first word, ASCII-lowercased, is one of `chapter section part lesson module unit appendix`, and the second
     word matches `^(?:[0-9]{1,3}|[IVXLC]{1,6}|[A-Z])[.:]?$`;
   - the first word matches `^[0-9]{1,3}(?:\.[0-9]{1,3})*\.?$` and the second word starts with a `Lu` letter;
   - the line has no `Ll` or `Lt` code point and at least 3 `Lu` code points.
6. Entry title: `<title>, p. <page>`, or `<title>, p. <page>–<to>` with an EN DASH (U+2013).

## captions

1. Blocks are runs of lines that are not blank after cleaning steps 2 and 5.
2. Some blocks are skipped:
   - the first block, when its first line starts with `WEBVTT`;
   - any block whose first line is `NOTE`, `STYLE` or `REGION`, or starts with one of them followed by a space.
3. The timing line is the block's first line if it holds `-->`, else its second line if it does. With no timing
   line, flag `materials.cues` and skip the block.
4. Timing: `start --> end[ settings]`.
   - Each timestamp matches `^(?:([0-9]{1,3}):)?([0-5][0-9]):([0-5][0-9])[.,]([0-9]{3})$`, so VTT and SRT,
     hours, commas and dots are all read.
   - Settings after the end timestamp are ignored.
   - Malformed if either timestamp fails to match, `end < start` or `start > 86400`: flag `materials.cues` and
     skip the block.
5. Cue text: the block's lines after the timing line, each cleaned with the captions markup step. Empty lines are
   dropped and the rest joined with one space. A cue with no text is skipped with no flag.
6. Windows: cues in file order, not sorted. A cue joins the current window when `floor(start) < window.at +
   CUE_WINDOW`; otherwise it starts a new window with `at = floor(start)`. So overlapping and out-of-order cues stay
   in file order. Each window's cue texts are joined with `\n`.
7. Entry title: `<title>, <mm>:<ss>`, with `mm = at div 60`, at least 2 digits (`62:03` after an hour), and `ss`
   2 digits. Source: `{at}`.

## sheet

1. One leading U+FEFF is dropped. Then `csv_import.records()` (RFC 4180; see `csv_import.py` step 3) splits the
   records. A refusal is fatal, with its code and record.
2. Record 0 is the header. Each header cell is cleaned as a block, with line breaks turned into spaces and spaces
   collapsed.
3. Each later record, numbered from 1 (blank records counted), gives one entry:
   - Each cell is cleaned as a block. A record whose cells are all empty is skipped.
   - Text: one line `<name>: <value>` per non-empty cell, in column order, joined with `\n`. `name` is the header
     cell, or `Column <i>` (counted from 1) when that header is empty or missing.
   - Title: the first cell with line breaks turned into spaces and spaces collapsed, cut to 120. When that is
     empty, the title is `<title>, row <n>`.
   - Source: `{row}`.
4. A cell is never evaluated: `=1+1` stays text.

## text

1. Each line is cleaned.
2. A line starting with ```` ``` ```` or `~~~` toggles a fence. Lines inside a fence are never headings.
3. Headings: a line starting with `# ` or `## ` (`###` and deeper are not split points). The heading text is the
   rest of the line. A closing run of `#` is dropped when it is the whole text or follows a space. An empty heading
   is no heading.
4. When the material has any heading:
   - Each heading starts a section, and its body is the following lines up to the next heading, as a block.
   - Text before the first heading is a section named after the material title.
   - A section with an empty body is skipped.
   - Entry title: the heading cut to 120. Source: `{section}`, the heading cut to 80.
5. Without headings, the text is plain:
   - It is split into blocks at empty lines.
   - Blocks are packed in order: a block joins the entry after `\n\n` while the entry's length + 2 + the block's
     length stays within `ENTRY_CHARS`. A block over that is an entry on its own.
   - Title: the entry's first line cut to 120. Section: that line cut to 80.
6. Cutting: keep the first n code points, then drop any trailing U+0020 and U+200D.

## merge_into(manifest, result, rights, sha256)

`merge_into` returns a new manifest and does not change the input. It appends `{id, title, kind, sha256, rights}`
to `materials` and the entries to `knowledge`, as inline `text` with `source`.

It refuses (`MergeError`, with a code) when:
- the result has a fatal flag or no entries (`materials.empty`);
- `sha256` is not 64 lowercase hex characters (`materials.sha256`);
- `rights` is not an object (`materials.rights`);
- the material id or an entry id is already in the package (`materials.id_taken`);
- the package would have more than 50 materials (`materials.count`) or more than 200 knowledge entries
  (`materials.entries`).

The caller then validates the manifest with `package.build`. Phase 19's rules apply there: `SPK-12.material`,
`SCR-15.source`, `SPK-05.material_rights`, the schema's TEXT limits and the rights shape.

## CLI

```
python -m fidune_agents import-material <package dir> --kind captions|sheet|text --file F --title T --rights rights.json [--id ID]
python -m fidune_agents import-material <package dir> --kind pdf --pages-json pages.json --sha256 <hex> --title T --rights rights.json [--id ID]
```

- Uses only the standard library, and has no PDF parser. `--pages-json` is a JSON list of page texts extracted
  elsewhere.
- The material id defaults to `csv_import.slug(title)`. sha256 is computed from `--file`; a pdf gives its own with
  `--sha256`.
- Prints the review list: one line per entry, then one per flag with its message. When the result is not fatal and
  the merged manifest validates, it writes `agent.json`. Otherwise nothing is written.
- Exit codes: 0 written, 1 refused (fatal flag, merge refusal or validation error), 2 bad arguments or unreadable
  input.

## Changing this

A change to the grouping constants or rules means new vectors and a twin update. It is not a schema change.
