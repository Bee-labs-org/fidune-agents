# The house scene (SPC-24)

A house is the optional scene a Space shows first: a hosted bundle of `kind: house`, profile `local`, whose items
open the Space's experiences. The native frame (the owner's name, Follow, Report, Block, the Showcase and Play tabs,
and a plain list of everything) always stays around it, and the Space works fully without it.

- **Only two SDK calls**: `Fidune.ready()` and `Fidune.openExperience(id)` (listen with `Fidune.on`/`off`).
  Anything else is `SPC-24.sdk`; each `id` must be one of the Space's `experiences`.
- **No secure input**: no password field, no credential or card `autocomplete`, no `<form action>`
  (`SPC-24.secure_input`). A house has no login, payment or consent screen.
- **Performance budget**: at most 15 MiB; declare `perf {fps_min, memory_mb}` in `hosted.json` (checked on the
  device). Prefer 2D CSS over WebGL, no timers, and stop every animation on `pause` and when
  `prefers-reduced-motion` is set.
- **List it** in the Space: an entry with template `house` (its `hosted.manifest` = the bundle digest), that id in
  the Space's `experiences`, and `house: <that id>` in `space.json` (`SPC-24.house`).

## Fidune's house templates

`starters/room-house` is Fidune's room template (`houses/room` in `fidune-agents`; `houses/shelf` is the other):
2D CSS, a 4 x 6 grid of slots. You edit only `place.js`:

```
export default {"items": [{"slot": 2, "experience": "com.example.morning-stretch", "label": "Morning stretch"}]};
```

Exactly `export default ` + a JSON object `{"items": [...]}` + `;` and a final newline (`SPC-24.place`): at most 24
items, each `{slot 1..24 (unique), experience (an experience id), label (1..40 characters)}`. It is a module, not a
JSON file, because the player blocks fetching JSON. `scripts/check.sh --space <space> <kit>` also checks that every
placed experience is in the Space.
