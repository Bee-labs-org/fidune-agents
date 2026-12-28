# Experiences, the Space and Showcase links (`fidune.experience.v1`)

An **experience** is something people do in a Space, drawn by Fidune's own native screens from a declarative
`experience.json` (no code). A **Space** (`space.json`) lists the experiences, agents, a house, featured media and
links. The format is `spec/FORMAT.md` "Fidune Space experiences" in `fidune-agents`; `validate` checks it.

## Fields every experience and Space has

`format: fidune.experience.v1`, `kind` (`experience` | `space`), `id` (lowercase, `^[a-z0-9][a-z0-9.-]{0,63}$`, your
own prefix such as `com.example.`), `version` (`1.0.0`), `name` (≤ 60), `summary` (≤ 300), `creator {name, url?}`,
`license {code, content, notes?}`, `audience {min_age: 18}` (18..21, `SAG-04.min_age`), `accent` (`blue`, `green`,
`indigo`, `mint`, `orange`, `pink`, `purple`, `red`, `teal`, `yellow`), `media[]`, `links[]`.

## The eleven templates (one starter each: `starters/experience-<template>`)

| Template | Starter | Needs |
|---|---|---|
| `daily_challenge` | `experience-daily-challenge` | the `checkin` service (join and check in) |
| `calculator` | `experience-calculator` | an input and a formula |
| `quiz` | `experience-quiz` (unranked) | a step showing `choice_chips`; may be ranked "For fun" in a creator package (portal only) |
| `tracker` | `experience-tracker` | a personal `list` field |
| `chart` | `experience-chart` | a dated `dataset {as_of, source_title, series}`, always shown as "Data as of …" |
| `routine` | `experience-routine` | ≥ 2 steps in order; a personal `date` or `list` of dates; steps may have a `timer` |
| `planner` | `experience-planner` | exactly one personal `list` input of `{date, text}` items; no `checkin` |
| `lesson` | `experience-lesson` | ≥ 2 content steps; an optional question step |
| `poll` | `experience-poll` | the `vote` service; one `choice_chips` over 2..6 `/content` options; counts only from 10 votes |
| `media_collection` | `experience-media-collection` | ≥ 1 `media[]` item; no `checkin` |
| `workbook` | `experience-workbook` | the `progress` service; a step with an input; every input personal; no `checkin` |

`routine`, `planner`, `poll`, `media_collection` and `workbook` are never scored or ranked. Rule ids: `SPC-04.kind`
(the first five), `SPC-06.<template>` (the other six), `SPC-05.*` (expressions), `SPC-07.scope`, `SPC-10.services`,
`SPC-12.ranked`, `SPC-15.today`.

- `data[]` fields are `session` (gone after the attempt) or `personal` (kept on the iPhone, encrypted when saved
  with `progress`). The server never sees a personal value.
- Expressions (`formulas`, `rules`, `today`, bindings) are the JSON operations of `spec/EXPRESSIONS.md`: `var`,
  arithmetic, comparisons, `if`, `in`, `count`, `sum`, dates, `concat`. Nothing else runs.
- `ranked: true` needs `scoring {score: <formula id>, label: "For fun"}` and the `attempts` and `rankings` services;
  the score formula reads only session inputs, formulas and `content`, and gives a whole number.
- **A personal Space can't publish a ranked or scored experience; leave ranked off.** No `ranked`, `scoring`,
  `attempts` or `rankings` in an experience for a personal Space (the starters are unranked). A ranked quiz or a
  scored game is published from a creator package in the Fidune portal.

## Hosted entries: `browser_game`, `browser_tool`, `house`

A hosted bundle (rules/hosted.md) is listed through an entry with one of these templates and
`hosted {manifest: <the bundle's release digest>, profile, level: "basic"}`, and **no** `ui`, `steps`, `rules`,
`today` or `dataset` (the bundle draws itself). `data`, `formulas`, `content`, `services`, `ranked`, `scoring`,
`media` and `links` stay. The template matches the bundle kind (`game` ↔ `browser_game`, `tool` ↔ `browser_tool`,
`house` ↔ `house`) and `hosted.profile`/`level` equal the bundle's (`SPC-08.release`). A `browser_tool` and a
`house` are `local`; `local` has no `ranked`, `scoring`, `attempts` or `rankings`; `ranked` needs `ranked: true`;
`friend_challenge` needs `attempts`; both need `scoring` with `min`/`max` on every number input (`SPC-10.scoring`).

## The Space (`starters/space/space.json`)

`cover {symbol}` (e.g. `sparkles`), `experiences` (1..64 ids: the index), `pinned` (≤ 6 of them), `agents` (≤ 12
agent package ids), optional `house` (one of `experiences`, template `house`). Every experience id a house places or
an `open_experience` names must be in `experiences`.

## Showcase links (the Showcase tab)

The Showcase tab shows the owner's content from other platforms, read-only (SPC-13, SPC-14):

- `media[]` (≤ 12): `{provider: youtube | tiktok | fidune, kind, id, title ≤ 80}`, never a URL or embed code. Turn a
  pasted URL into `{provider, kind, id}` with `python3 -m fidune_agents media "<url>"`; anything it refuses goes under
  `links`. `fidune` media is a file the creator uploaded, named by its sha256, and needs `rights` (rules/rights.md).
- `links[]` (≤ 16): `{title ≤ 60, url}`, `https://` only, a plain lowercase host, no port, user name or IP address
  (`SPC-14.links`). Links appear only in the labelled links section; no step, rule or text may contain one.
- Nothing is fetched when the Space is checked; Fidune names the provider and loads a player only on a tap. No
  reward, streak or check-in is tied to watching.

This section is a **package** Space's `space.json` (a creator's Space submitted in the portal). A person's **personal
Space** (`fidune.userspace.v1`) has a wider Showcase (B129: X, YouTube channels, Instagram, Threads, Bluesky, Spotify,
Vimeo, SoundCloud, …; `python3 -m fidune_agents media --showcase "<url>"`) and is edited in the Fidune app, never
uploaded: rules/personal-space.md. Follower numbers are never typed into any file: the app and the server read or
verify them (SPC-40 to SPC-43).

## An experience as a draft in a personal Space (SBA-10)

The owner of a personal Space can upload one of the eleven template experiences as a **draft**: the folder holding
its `experience.json` (no `hosted.json`), with the connector's `upload_draft` or `fidune-agents push <folder>`. The
server runs the same experience rules, refuses Fidune media (`fidune` provider: not in a personal Space) and anything
else in the folder is not sent. The draft's age band comes from its content (`push` prints `age=4+` or `age=17+`):
17 when it shows outside content (the `media_collection` template, any `media`, `links` or `creator.url`, or
`audience.min_age` above 18), else 4; review may raise it. The owner previews the draft on the device (Space > Drafts)
and publishes it; the app then shows its id, `<space>.h<n>`. Locally, `fidune-agents preview <folder>` plays a template experience in the
browser (the reference player's rules and a pretend Space; plainer than the app), and `scripts/check.sh` validates
it. A creator's package Space submits its experiences in the portal.

Run `scripts/check.sh --space <space folder> <every experience and kit>` before handing back.
