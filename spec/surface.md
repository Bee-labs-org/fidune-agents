# The surface (fidune.native.v1, W2-05)

Status: proposed 2026-12-19 (plan 20261219-2126 phase 09; BRD-STU SUI-01 to SUI-04, SUI-06). Reference:
`fidune_agents/surface.py` and `fidune_agents/a2ui.py`. Vectors: `spec/vectors/surface-v1.json`
(`fidune.surface-vectors.v1`). The Rust crate (`enclave/studio-package`, `surface.rs`) ports both; the app calls the
crate (no Swift copy of the rules).

## Shape

```json
{"surface": 1, "root": {"layout": "stack", "children": [
  {"layout": "section", "title": "Today", "children": [{"text": "Rest day: a 20-minute walk is plenty."}]},
  {"c": "button", "v": 1, "id": "button:1", "data": {"label": "Open today", "action": "today"}, "fallback": "Open today"}]}}
```

- A node is a **layout** `{layout: stack | grid | section | tabs, title?, columns?, children}`, a **catalogue item**
  (`spec/components/ui-item.schema.json`, data checked by its component schema) or **text** `{text}`.
- `grid` takes `columns` 1 to 3 (default 1); only a grid has columns. `tabs` holds 1 to 5 sections, each with a title.
- Today's flat `ui` list is a surface with one `stack` (`surface.from_items`), so older answers stay valid.

## Caps

| Cap | Value |
|---|---|
| Layout depth (root included) | 4 |
| Nodes (layouts, items, text) | 40 |
| Catalogue items | 8 (`ui.rs` `MAX_ITEMS`) |
| One item | 4,096 bytes of canonical JSON (sorted keys, `,` `:` separators, UTF-8, no ASCII escaping); vectors `item-4096-bytes` (kept) and `item-4097-bytes` (replaced). The crate measures its CBOR with the same number: CBOR is usually shorter than JSON, so a port that checks CBOR alone can accept an item the reference refuses. A port checks this JSON length (or both) |
| The surface | 16,384 bytes of canonical JSON; leaves are dropped from the end until it fits |
| Text, title | 280, 80 characters; no C0 control but TAB, LF, CR, no DEL or C1 (`CONTROLS`; U+001C..U+001F are refused, never read as white space); no markup (`<tag`, `&entity;`, `&#N;`, `&#xH;`) and no link in any string: `rules.URL`, any scheme (`mailto:`, `tel:`, `sms:`, `x://`), a Markdown link `[t](u)`, a bare domain (`example.com`). The patterns run on both `rules.views` of the string (see "Text views") and a hit in either refuses it. Blank means only Unicode White_Space (`rules.trim`) |
| Input | 65,536 bytes of canonical JSON for `check`'s surface and for `a2ui.to_surface`'s messages (`MAX_INPUT_BYTES`); above it the input is refused whole (`SUI-01.caps`, nothing drawn) before any pattern runs |
| Replacement text | at most 40 leaf fallbacks (`MAX_FALLBACKS`), each cut to 280 code points, joined by LF, trimmed, cut to 280 code points, then tested: no pattern reads more than 280 code points of it |
| Children of one layout | 40 read; the rest dropped with one `SUI-01.caps` |
| Refusals listed | 32, then one `SUI-01.caps` line |
| Work | a layout deeper than 5 is never recursed into (its leaves are not looked for); A2UI: at most 256 messages, an id chain followed at most 5 deep |

## Text views (EIF-B review 2026-12-20)

Every link, markup, email, phone, address and pressure test (surface `clean_text`, package `SPK-03.url`, `SAG-06`,
`SPK-06.pii`, the model-text checks of `kit.model_text_ok`) runs on two views of the text and is a hit when either
view matches (`rules.views`, `rules.search`):

1. NFD; U+001C..U+001F become U+0020.
2. **joined**: every code point of general category Mn, Mc, Me or Cf removed (`caf\u00e9.com` -> `cafe.com`,
   `exa\u200bmple.com` -> `example.com`); **spaced**: each replaced by U+0020 (`x\u0301mailto:` -> `x mailto:`,
   `e\u0301\ufe0fhttp` -> `e  http`). When the text has none, the two views are the same string.

Counts (`pressure_hits`, `pii_hits`) are the larger of the two views. No pattern uses `\b` or `\w`: a word edge is the
ASCII lookaround `(?<![A-Za-z0-9_])` before and `(?![A-Za-z0-9_])` after, the only form Python `re`, Rust
`fancy-regex` and Swift `NSRegularExpression` read the same way (their `\b` and `\w` differ on marks, `Nl`/`No`
digits, `Pc` and U+001C..1F). `\s`, `\S` and `\d` stay: after step 1 they agree in all three. `rules.visible(s)`
(rights text): some code point of the NFD text that is not White_Space, M, Cf or U+001C..1F.

## `check(surface, catalogue_rev, declared)`

Returns `{ok, surface, fallback_text, refusals: [{path, rule, why}]}`. A node that breaks a rule is replaced by a text
leaf with its fallback (an item's `fallback`; a layout's leaf texts joined by newlines), or dropped when that text is
not clean. The whole answer is never lost. `fallback_text` is every leaf's text in order, for an app that cannot draw
the surface.

| Rule ID | When |
|---|---|
| `SUI-01.surface` | not `{surface: 1, root}`; a bad layout (unknown, extra field, empty children, bad title or columns (`true` is not 1), a tab that is not a titled section); an item whose `c` is not a string or `v` not a whole number |
| `SUI-01.caps` | depth, node, item, byte, input or tab caps (an item over 4,096 bytes is `caps` before its strings are tested) |
| `SUI-01.text` | a control character, a bidi embedding, override or isolate (U+202A..202E, U+2066..2069; since 2026-12-20), markup or a link in any string (an all-control text is `SUI-01.text`, not blank) |
| `SUI-01.ids` | since 2026-12-20 (the app enforces the same; `surface.rs` ports it from the vectors): an item `id` already used by an item kept earlier in the same surface (the first kept wins; an item refused for any rule keeps no id), or an `id` that starts with the reserved prefix `surface:` (case-sensitive; `Surface:1` and `my-surface:1` are fine) |
| `SUI-01.cards` | a component the package does not declare (or an older declared version) |
| `SUI-02.not_in_catalogue` | a component or version not in the catalogue |
| `SUI-06.version` | a component newer than the app's catalogue revision |
| `SNX-19.data` | the item envelope or its data against the component schema, then `catalogue.semantic_errors` (unique ids, a quiz answer among its options, goal_ring done ≤ goal, slider min < max, real calendar dates, challenge start ≤ end, a muscle not both primary and secondary; revision 5: a lesson source with a page or a minute, not both, and unique lesson ids in an outline) |
| `SNX-05.media` | a `media_card` whose data is not exactly one of the package's `content.media` items as `kit.media_card_data` builds it (`declared.media`); catalogue revision 5: a `lesson` whose `media` is not a package image, video or audio item, or whose `source.file` is not a package item (a `page` only of a document, a `minute` only of a video or audio item) |
| `STL-08.link` | revision 5: a `challenge` version 2 whose `experience` is not in `declared.experiences` (`tools.challenges.experiences`) |
| `SNX-16.tool` | revision 5: a `slot_picker` whose `session_type` is not in `declared.session_types` (`tools.booking.session_types`) |
| `SNX-13.files` | revision 5: a `doc_viewer` whose `file` is not a package document (`declared.media`, kind `document`) or whose `title` is not that document's |
| `STL-10.course` | revision 5: a `lesson` whose `lesson`, `title` or `body_md` is not exactly the package's (`declared.lessons`, `{id: {title, body_md?, file?}}`) or whose `source.file` is not that lesson's file; a `course_outline` whose `modules` are not exactly the package's (`declared.modules` with the lesson titles) |
| `SUI-04.undeclared` | an item action that is neither built in (`reply`, `today`, `form_submit`) nor in the package `actions` |

The item rules run in this order, first match wins: `SUI-01.surface`, `SUI-02.not_in_catalogue`, `SUI-06.version`,
`SUI-01.cards`, `SNX-19.data`, `SNX-05.media` (media_card), the revision 5 rules (`STL-08.link`, `SNX-16.tool`,
`SNX-13.files`, then for a lesson `STL-10.course` (id, title, body), `SNX-05.media` (media), `STL-10.course` (source
file), `SNX-05.media` (source kind), then `STL-10.course` for an outline), `SUI-04.undeclared`,
`SUI-01.caps`, `SUI-01.text`, `SUI-01.ids` (reserved prefix, then duplicate); then the item count cap (`SUI-01.caps`).

## A2UI

`a2ui.to_surface(messages, catalogue_rev, declared)` reads A2UI `surfaceUpdate` and `beginRendering` messages (first
surface only; `dataModelUpdate` ignored) through the allow-list `spec/a2ui-map.json`, then runs `check`. Only literal
strings are read; a value bound to the data model is refused (`SUI-02.binding`). Every A2UI type the table does not
map is refused (`SUI-02.not_in_catalogue`) and its text or label, if any, is kept as plain text. A2UI taps stay on the
device unless the action says otherwise (SUI-03): a button starts `reply` or `today`; any other action name is
`SUI-04.undeclared`. A2UI `Slider`, `DateTimeInput` and `CheckBox` map to `slider`, `picker` and a one-line
`checklist` (catalogue revision 4).

The table pins the A2UI v0.8 message shapes; the BRD names "A2UI 1.0", so re-check the table when 1.0 is published.
