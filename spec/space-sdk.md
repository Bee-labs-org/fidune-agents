# Space SDK v1: messages between a hosted bundle and the Fidune player (W4, 2026-12-20)

The protocol a [hosted bundle](hosted.md) (a game, tool or house running in the player's frame) uses to reach Fidune:
save its own progress, play ranked attempts, vote, check in, share, make a friend challenge and open other parts of
its Space (BRD-STU SPC-09, SPC-10, SPC-11, SPC-24, SBA-02; lead plan D-20, D-27, D-28). Contract owner: this repo.

- Reference client: [`sdk/fidune-space.js`](../sdk/fidune-space.js) (classic script; `sdk/fidune-space.mjs` is the ES
  module), no dependencies. Creators copy it into their bundle (a bundle loads nothing from outside).
- Host checks: [`fidune_agents/sdk_check.py`](../fidune_agents/sdk_check.py) (`Host.handle(msg)`), the reference for
  the app's host page (app phase 20) and the preview's mock host (`fidune_agents/preview_mock.js`).
- Vectors: [`spec/vectors/space-sdk-v1.json`](vectors/space-sdk-v1.json). Version: `sdk: "1"` in the bundle's
  `hosted.json`; tag `space-sdk-v1`. **Small and closed:** exactly the operations below; anything else is `sdk: "2"`
  and a review.

## Two web origins, one bridge

```
creator frame  fidune-exp://<release digest>/   ──postMessage──▶  Fidune host page  fidune-host://player/  ──▶ app
(the bundle, player CSP, no network)            ◀──postMessage──   (Fidune code, checks every message)      (one WKScriptMessageHandler)
```

The bridge is `postMessage` between the creator frame and its parent, the Fidune host page; it is never a native
bridge (D-20). Only the host page talks to the app (app phase 20, isolated content world); this spec defines the
frame ↔ host messages. The app serves each release from the device at its own origin (one origin per release);
`preview` copies this with two localhost ports.

- Frame → host: `parent.postMessage(msg, "*")` (harmless: only the parent listens and it checks the sender).
- The host accepts a message only when `event.source === frame.contentWindow` **and** `event.origin` is the release
  origin; anything else is dropped without a reply.
- Host → frame: `frame.contentWindow.postMessage(reply, <release origin>)`, never `"*"`.

## Envelope

```
frame → host   {"fidune": "1", "id": <int 1..2147483647, unique per page load>, "op": <op>, "args": {…}}
host → frame   {"fidune": "1", "re": <id>, "ok": true, "value": …}
               {"fidune": "1", "re": <id>, "ok": false, "err": <code>}
host → frame   {"fidune": "1", "event": "pause" | "resume"}            (no reply)
```

The host checks, in this order (`sdk_check.Host.handle`; the vectors decide):

1. Not an object, or no `fidune` key → ignored (not an SDK message).
2. `id` not an integer 1..2³¹−1 → ignored (there is no id to answer).
3. `id` already used in this page load → `bad_args` (each id answers once).
4. `fidune` not the string `"1"` → `unsupported`.
5. Keys other than exactly `fidune, id, op, args`, or `args` not an object → `bad_args`.
6. `op` not in the table → `unsupported`.
7. Paused (after a `pause` event, until `resume`) and `op` ≠ `ready` → `paused`.
8. A house (`kind: house`) and `op` not `ready` / `open_experience` → `unsupported` (SPC-24).
9. `args` not plain JSON (a non-finite number, a lone surrogate, nested deeper than 32; in the browser also anything a
   structured clone carries that JSON does not: a `Date`, `Map`, typed array, class instance or sparse array; only
   plain objects, with `Object.prototype` or a null prototype) or over 16 KiB as compact JSON in UTF-8 → `bad_args`.
   Sizes are `JSON.stringify`'s: a number is written as JS `Number.prototype.toString` writes it (`1.0` → `1`,
   `1e-7` → `1e-7`, `1e21` → `1e+21`); `sdk_check.js_number` is the Python twin and the vectors pin it.
10. The operation is outside the profile's budget → `budget` (below).
11. The experience entry lacks the service the operation needs → `unsupported`.
12. The operation's arguments are wrong → `bad_args`; `checkin` before `join` → `not_joined`.

The host fills in who, which release and which round (SPC-10): no message carries an id the frame could forge (no
user, key, experience, version or attempt id); the host answers from the release it loaded.

## Operations

| op | args → value | profiles | service | maps to (cloud `space-wire.md`) |
|---|---|---|---|---|
| `ready` | `{}` → `{sdk, profile, round, joined, best, safeArea: {top, right, bottom, left}, textScale, reduceMotion}` | all | – | none (host state) |
| `start` | `{}` → `{attempt, seed, round, best}` | ranked, friend | `attempts` | `attempt_start` |
| `finish` | `{moves}` → `{finished, score, best}` | ranked, friend | `attempts` | `attempt_finish` |
| `best` | `{}` → `{best}` | ranked, friend | `attempts` | `board_get` (`you`) |
| `board` | `{}` → `{rows, you}` | ranked, friend | `rankings` | `board_get` (joining a board is Fidune's alias sheet, never the frame) |
| `save` | `{data}` (any JSON, ≤ 12,000 bytes compact) → `{}` | all | `progress` | `progress_save` (the app encrypts; D-11) |
| `load` | `{}` → `{data}` (`null` when nothing is saved) | all | `progress` | `progress_load` |
| `join` | `{}` → `{joined, checkins}` | all | `checkin` | `join` |
| `checkin` | `{}` → `{joined, checkins}`; before `join` → `not_joined` | all | `checkin` | `checkin` |
| `vote` | `{option}` (integer index into the entry's `content.options`) → `{counts}` (`null` under 10 votes) | all | `vote` | `vote` |
| `share` | `{}` → `{}` (Fidune's share sheet) | all | `share` | `share` |
| `challenge` | `{}` → `{}` (Fidune's sheet makes the link) | friend | `attempts` | `challenge_create` (cloud phase 20) |
| `open_agent` | `{id}` → `{}` | all but house | – | app navigation; `id` in the Space's `agents` |
| `open_booking` | `{id}` → `{}` | all but house | – | app navigation to the agent's booking; `id` in the Space's `agents` |
| `open_experience` | `{id}` → `{}` | all | – | app navigation; `id` in the Space's `experiences` |
| `pause` / `resume` | host → frame events | all | – | app lifecycle (SPC-09: background, a sheet on top) |

**Moves, not scores (D-27).** `finish {moves}`: exactly the key `moves`, ≤ 200 moves, each exactly
`{"set": "/data/<id>", "value": v}` (the experience.v1 move shape). A `score` key, or any key but `moves`, is
`bad_args` before any request; the server replays the moves with the entry's `scoring` formula. `finish` without an
open attempt (`start` first) is `bad_args`; a new `start` replaces an open attempt (the plane counts the budget).

**Budgets per profile (D-28, SPC-11).** Visible to creators, enforced by the host (the mock too, so a mistake shows in
preview first) and again by the plane whatever the bundle does:

| profile | refused with `budget` | the plane's caps (cloud phase 20) |
|---|---|---|
| `local` | `start`, `finish`, `best`, `board`, `challenge` (zero gameplay requests) | none needed |
| `ranked` | `challenge` | one `start` + one `finish` per attempt; ≤ 4 attempts per 30 minutes |
| `friend_challenge` | – | as ranked, plus ≤ 5 challenges a day |

**Errors.** `bad_args` (fix the call), `budget` (the profile or the plane's cap; show "try later" or nothing),
`paused` (wait for `resume`), `stopped` (the release or creator was disabled: end the game), `not_joined`,
`offline` (no answer in 10 s, or the plane is unreachable), `consent_needed` (the person must agree in Fidune first:
the host shows the sheet), `unsupported` (unknown op, another SDK version, a house op, or a service the experience
does not declare).

## The client (`sdk/fidune-space.js`)

```
<script src="fidune-space.js"></script>                // or: import { Fidune } from "./fidune-space.mjs"
const info = await Fidune.ready();                      // first call; resolves with the ready value
await Fidune.start();  …  await Fidune.finish(moves);   // ranked / friend challenge
await Fidune.save({level: 3}); const {data} = await Fidune.load();
Fidune.on("pause", stopLoop); Fidune.on("resume", startLoop);
```

Methods `ready start finish best board save load join checkin vote share challenge openAgent openBooking
openExperience` (camelCase for the three `open_*` ops) each return a promise; a refusal rejects with an `Error` whose
`code` is the error code; no reply in 10 s rejects with `offline`. `on(event, fn)` / `off(event, fn)` for `pause`
and `resume`. Ids count up from 1. The file is ≤ 4 KB without comments and uses no network, storage or eval.

## The player CSP

The app's scheme handler sends this header with every file of a release (app phase 20); `preview` sends the same
string (with the host origin for `<host>`, and a `report-uri` to print violations locally):

```
default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'none'; frame-ancestors <host>; form-action 'none'; base-uri 'none'
```

So inline scripts and handlers do not run (`SPC-09.inline` says so at upload), nothing is fetched (`connect-src
'none'` also blocks JSON modules: a house's placement is a JS module, below), workers come only from bundle files, no
form posts, no `<base>`. The frame has no pop-ups, downloads, camera, microphone or location (app WKWebView settings,
SPC-09). Preview is **close to, not equal to, the iPhone** (desktop CSP engines differ in details); the app tests the
same string on device.

## Local preview (SBA-02)

```
python3 -m fidune_agents preview examples/hosted/reaction-game --experience examples/space/reaction-game [--port 8787] [--device se|pro-max]
```

Runs `hosted.scan` first and refuses to serve a failing bundle (prints the rule ids) unless `--anyway`. Serves, on
`127.0.0.1` only: the host page on `--port` and the bundle from the next port (two origins, like the player), only
files listed in the release manifest (no directory listing, no `hosted.json`), each with the CSP above,
`X-Content-Type-Options: nosniff` and `Cache-Control: no-store`. The host page frames the entry at iPhone sizes
(SE 375×667, Pro Max 440×956), runs a mock host (`preview_mock.js`, in memory, deterministic seed, the checks above)
and sends `pause`/`resume` from two buttons and when the page is hidden. Every refused message and every CSP
violation is printed with its rule (`budget` → `SPC-11.profile`, a `finish` with a score → `SPC-10.scoring`, a house
op → `SPC-24.sdk`, a missing service → `SPC-10.services`, other `bad_args` → `SPC-10.args`; `connect-src` →
`SPC-27.network`, `script-src` → `SPC-09.inline` or `SPC-08.remote`, other directives → `SPC-08.remote`). The mock
never calls the network; no telemetry.

## Houses (SPC-24) and the Fidune house templates

A house is a hosted bundle of `kind: house`, profile `local`: a scene whose items open the Space's experiences, only
through `Fidune.openExperience(id)` (and `Fidune.ready`); no login, payment or consent screen (`SPC-24.secure_input`,
`SPC-24.sdk`). Fidune ships two templates for creators who do not upload a scene: [`houses/room/`](../houses/room)
and [`houses/shelf/`](../houses/shelf) (2D CSS, no WebGL, ≤ 2 MiB, no timers; animations stop on `pause`).
Placement is `place.js`, `export default {"items": [{"slot", "experience", "label"}]};` with ≤ 24 items, slots
`1`..`24` unique, `experience` an experience id, `label` 1..40 characters (`fidune_agents/houses.py` checks it). It is
JSON after a fixed `export default ` prefix so tools edit it as JSON; it is a module, not `place.json`, because the
player CSP blocks fetching JSON.
