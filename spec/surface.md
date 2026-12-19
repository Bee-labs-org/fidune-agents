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
| Text, title | 280, 80 characters; no markup (`<tag`, `&entity;`, `&#N;`, `&#xH;`) and no link in any string: `rules.URL`, any scheme (`mailto:`, `tel:`, `sms:`, `x://`), a Markdown link `[t](u)`, a bare domain (`example.com`), tested after removing zero-width and bidi controls (U+200B..200F, U+202A..202E, U+2060..2064, U+FEFF) |
| Children of one layout | 40 read; the rest dropped with one `SUI-01.caps` |
| Refusals listed | 32, then one `SUI-01.caps` line |
| Work | a layout deeper than 5 is never recursed into (its leaves are not looked for); A2UI: at most 256 messages, an id chain followed at most 5 deep |

## `check(surface, catalogue_rev, declared)`

Returns `{ok, surface, fallback_text, refusals: [{path, rule, why}]}`. A node that breaks a rule is replaced by a text
leaf with its fallback (an item's `fallback`; a layout's leaf texts joined by newlines), or dropped when that text is
not clean. The whole answer is never lost. `fallback_text` is every leaf's text in order, for an app that cannot draw
the surface.

| Rule ID | When |
|---|---|
| `SUI-01.surface` | not `{surface: 1, root}`; a bad layout (unknown, extra field, empty children, bad title or columns (`true` is not 1), a tab that is not a titled section); an item whose `c` is not a string or `v` not a whole number |
| `SUI-01.caps` | depth, node, item, byte or tab caps |
| `SUI-01.text` | markup or a link in any string |
| `SUI-01.cards` | a component the package does not declare (or an older declared version) |
| `SUI-02.not_in_catalogue` | a component or version not in the catalogue |
| `SUI-06.version` | a component newer than the app's catalogue revision |
| `SNX-19.data` | the item envelope or its data against the component schema, then `catalogue.semantic_errors` (unique ids, a quiz answer among its options, goal_ring done ≤ goal, slider min < max, real calendar dates, challenge start ≤ end, a muscle not both primary and secondary) |
| `SNX-05.media` | a `media_card` whose data is not exactly one of the package's `content.media` items as `kit.media_card_data` builds it (`declared.media`) |
| `SUI-04.undeclared` | an item action that is neither built in (`reply`, `today`, `form_submit`) nor in the package `actions` |

## A2UI

`a2ui.to_surface(messages, catalogue_rev, declared)` reads A2UI `surfaceUpdate` and `beginRendering` messages (first
surface only; `dataModelUpdate` ignored) through the allow-list `spec/a2ui-map.json`, then runs `check`. Only literal
strings are read; a value bound to the data model is refused (`SUI-02.binding`). Every A2UI type the table does not
map is refused (`SUI-02.not_in_catalogue`) and its text or label, if any, is kept as plain text. A2UI taps stay on the
device unless the action says otherwise (SUI-03): a button starts `reply` or `today`; any other action name is
`SUI-04.undeclared`. A2UI `Slider`, `DateTimeInput` and `CheckBox` map to `slider`, `picker` and a one-line
`checklist` (catalogue revision 4).

The table pins the A2UI v0.8 message shapes; the BRD names "A2UI 1.0", so re-check the table when 1.0 is published.
