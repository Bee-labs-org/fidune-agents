# Space SDK v1: messages between a hosted bundle and the Fidune player (W4, 2026-12-20)

The protocol a [hosted bundle](hosted.md) (a game, tool or house running in the player's frame) uses to reach Fidune:
save its own progress, play ranked attempts, vote, check in, share, make a friend challenge and open other parts of
its Space (BRD-STU SPC-09, SPC-10, SPC-11, SPC-24, SBA-02; lead plan D-20, D-27, D-28). Contract owner: this repo.

- Reference client: [`sdk/fidune-space.js`](../sdk/fidune-space.js) (classic script; `sdk/fidune-space.mjs` is the ES
  module), no dependencies. Creators copy it into their bundle (a bundle loads nothing from outside).
- Host checks: [`fidune_agents/sdk_check.py`](../fidune_agents/sdk_check.py) (`Host.handle(msg)`), the reference for
  the app's host page (app phase 20) and the preview's mock host (`fidune_agents/preview_mock.js`).
- Vectors: [`spec/vectors/space-sdk-v1.json`](vectors/space-sdk-v1.json) (frozen) and, for `ai_text`,
  [`spec/vectors/space-sdk-ai-v1.json`](vectors/space-sdk-ai-v1.json) (same format; host settings `ai`, `ai_offline`). Version: `sdk: "1"` in the bundle's
  `hosted.json`; tag `space-sdk-v1`. **Small and closed:** exactly the operations below; anything else is `sdk: "2"`
  and a review. One addition kept in `sdk: "1"` (founder, 2026-12-28): `ai_text` (below), alpha and off by default.
  It is additive: an older host answers it `unsupported`, and nothing else changes.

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
frame → host   {"fidune": "1", "id": <int 1..2147483647, counting up within a page load>, "op": <op>, "args": {…}}
host → frame   {"fidune": "1", "re": <id>, "ok": true, "value": …}
               {"fidune": "1", "re": <id>, "ok": false, "err": <code>}
host → frame   {"fidune": "1", "event": "pause" | "resume"}            (no reply)
```

The host checks, in this order (`sdk_check.Host.handle`; the vectors decide):

1. Not an object, or no `fidune` key → ignored (not an SDK message).
2. `id` not an integer 1..2³¹−1 → ignored (there is no id to answer).
3. `id` not above the last id of this page load → `bad_args` (each id answers once). Ids count up, so the host keeps
   one number per page load, never a growing set of used ids.
4. More than **50 messages in a window of 1000 ms** (a fixed window that opens with its first message) → the message is
   dropped and answered `rate_limited`; the host counts every one (the preview prints them). Ignored messages (steps 1
   and 2) are not counted.
5. `fidune` not the string `"1"` → `unsupported`.
6. Keys other than exactly `fidune, id, op, args`, or `args` not an object → `bad_args`.
7. `op` not in the table → `unsupported`.
8. Paused (after a `pause` event, until `resume`) and `op` ≠ `ready` → `paused`.
9. A house (`kind: house`) and `op` not `ready` / `open_experience` → `unsupported` (SPC-24).
10. `args` not plain JSON (a non-finite number, a lone surrogate, nested deeper than 32; in the browser also anything a
   structured clone carries that JSON does not: a `Date`, `Map`, typed array, class instance or sparse array; only
   plain objects, with `Object.prototype` or a null prototype) or over 16 KiB as compact JSON in UTF-8 → `bad_args`.
   Sizes are `JSON.stringify`'s: a number is written as JS `Number.prototype.toString` writes it (`1.0` → `1`,
   `1e-7` → `1e-7`, `1e21` → `1e+21`); `sdk_check.js_number` is the Python twin and the vectors pin it.
11. The operation is outside the profile's budget → `budget` (below).
12. The experience entry lacks the service the operation needs → `unsupported`.
13. The operation's arguments are wrong → `bad_args`; `checkin` before `join` → `not_joined`.
14. The operation's own rate (below) → `budget`: `save` and `vote` at most once per 10 s, `checkin` once per 60 s,
    counted from the last call that succeeded.
15. `open_agent`, `open_booking` and `share` open a **confirmation sheet** first; the person declines → `cancelled`.
    The first `ai_text` of an experience opens one too (what is sent and to whom, SPC-36); after a yes it is not asked
    again, also after a page load. A host with no AI behind it (the preview; a device without its own model in local
    mode) then answers `not_available` (no silent fallback to another AI).

Every lookup by a name the frame sends (an op, a service, an id in the Space's lists, a reply's `re`, an event name)
is an own-property or `Map` lookup: `constructor`, `__proto__` and `toString` are never ops, services or ids (vectors
`op-constructor`, `open-experience-constructor`).

**Page loads.** Each frame document load (the first one, a reload, a link to another page of the bundle: multi-page
bundles stay supported) starts a new page load: the last id goes back to 0 and the session state (`paused`, the open
attempt, `joined`) starts again; the host sends `pause` again if the player is still paused. The rate limits (steps 4
and 14) are **not** reset by a load, so reloading never buys more messages. The app sees a load in its navigation
delegate; the preview in the frame's `load` event (vectors write it `"load"`, and a clock step `"wait:<ms>"`).

**Rate limits** (security review 2026-12-20; config defaults, the founder confirms): 50 messages per second keeps a
looping frame from flooding the host; `save`/`vote` per 10 s and `checkin` per 60 s keep a page well under the plane's
key allowance (cloud `space-wire.md`: 60 operations per 10 minutes), which the plane enforces again whatever the host
does.

**The frame never acts alone.** `open_agent`, `open_booking` and `share` reply only after the person taps the host's
sheet (Fidune's own UI, outside the frame); `open_experience` moves inside the same Space and needs no sheet. The frame
cannot navigate the app or the device by itself: the host's navigation delegate cancels every navigation of the frame
that leaves the release origin. An outside link (`<a href="https:…" rel="noopener">`, the only kind the checker
accepts, spec/hosted.md) is cancelled in the frame and opened in the system browser after a confirmation sheet.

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
| `ai_text` | `{class, messages, ref, system?, max_out?, conversation?}` → `{text, class, units: {in, cached, out}, credits, price_version}` | all but house | `ai` | device op `ai_text` → cloud `POST /v1/creator/ai-text` (`ai-wire.md`, cloud plan 20261228-1938) |
| `pause` / `resume` | host → frame events | all | – | app lifecycle (SPC-09: background, a sheet on top) |

**Moves, not scores (D-27).** `finish {moves}`: exactly the key `moves`, ≤ 200 moves, each exactly
`{"set": "/data/<id>", "value": v}` (the experience.v1 move shape). A `score` key, or any key but `moves`, is
`bad_args` before any request; the server replays the moves with the entry's `scoring` formula. `finish` without an
open attempt (`start` first) is `bad_args`; a new `start` replaces an open attempt (the plane counts the budget).

**Replaying moves does not stop forged inputs.** The frame is the creator's code on the person's device: anyone can
post moves a real game never made (a 1 ms reaction). Recomputing the score from the moves only stops a forged
*score*. What the plane adds (spec/hosted.md "Plausibility", `play.py`): the finish must come within 30 minutes of
the attempt's start, every number input of a ranked or friend-challenge entry declares a `min` and a `max` (a move
outside them is ignored, as every move is), and a move to an undeclared field (`/data/constructor` included) is
ignored. Rankings of a hosted game stay "For fun" (SPC-12) for this reason.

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
does not declare), `rate_limited` (more than 50 messages a second: slow down), `cancelled` (the person declined the
confirmation sheet; do nothing, never ask again in a loop). `ai_text` adds the gateway's errors (above).

## AI through Fidune: `ai_text` (SPC-36; alpha, off by default)

AI services stage 1 (BRD-STU SPC-36, STD-77, SRT-21..24; BRD-MDL AIS-01..21; cloud plan
`plans/20261228-1938-ai-services-stage1/phase-d-sdk-ai-text.md`). A hosted game or tool asks Fidune's AI for text;
the bundle never holds a key, a model name, a provider or an address. Off by default: until Fidune switches it on
for the creator, every call answers `not_enabled`.

- **The entry declares it.** The `ai` service and `ai: {classes, payer}` in the entry's `experience.json`
  (spec/FORMAT.md): `classes` ⊆ `text.fast`, `text.standard`, `text.deep` (SRT-22: a class, never a model);
  `payer` is `creator`, `member_allowance` or `person` (SRT-23). Only a `browser_game` or `browser_tool` (rule
  `SPC-36.ai`); a house answers `unsupported`.
- **Arguments** (else `bad_args`, before any request): exactly `class`, `messages` and `ref`, plus `system` (a string)
  and `max_out` (an integer 1..8192) when given, and `conversation` (32 lowercase hex) when given. `class` is one the entry declares. `messages`: 1..100 objects, each
  exactly `{role: "user" | "assistant", content: <non-empty string>}`. `ref`: 32 lowercase hex characters, one per
  call. The whole `args` stays under the 16 KiB limit (step 10); the gateway's own size limit is `too_large`.
- **The host adds** who, which engagement or Space, and `adult: true` (the person's 18+ answer; without it the host
  answers `consent_needed`), and sends the device op `ai_text {engagement|space, class, ref, system?, messages,
  max_out, conversation?, adult}`. The answer is the gateway's value, unchanged: the text, the class, the units counted, and the
  credits exactly as the gateway prices them (`price_version` names the price list). The SDK never computes a cost.
- **What goes where.** The first call shows the sheet (step 15). The text goes back to the frame only; the gateway
  keeps counts, never text. Calls work only inside Fidune, within the creator's cap and the person's limit.
- **Local mode.** A Free device uses its own model, `text.fast` only; without a local model the answer is
  `not_available`, never a silent cloud call.
- **`ref` and retries** (founder, 2026-12-28). The client makes a fresh `ref` per `ai.text` call. An `unknown` answer
  means the outcome is not known yet: the error carries `e.ref`, and `ai.text({..., ref: e.ref})` retries the same call
  (the gateway charges a ref once). `ai.text` waits **60 s** for an answer (a deep answer takes time), other calls 10 s;
  no answer is `offline`, also with `e.ref`.
- **`conversation`** (optional, founder 2026-12-29; PNM-18). The package's own 32-hex id for a chat or a round: the
  ledger rounds the exact cost of all the calls with the same `conversation` once (per day), not each call up on its
  own. Without it each call is its own conversation. The SDK never makes one up; reuse it for the calls that belong
  together and make a new one for a new chat.
- **Errors** (the gateway's, passed through): `not_enabled` (AI is not on for this creator or Space), `no_payer`
  (the declared payer cannot pay), `not_open` (this payer or use is not open yet), `not_sellable` (the class is not
  sold yet), `no_price`, `no_terms` (the provider's terms are not on file), `data_not_allowed` (the text may not go to
  that provider), `credits_limit` (the creator's cap or the person's limit is reached), `not_available` (no AI behind
  this host), `unknown` (retry with the same ref), `too_large`, and `bad_args`.

## The client (`sdk/fidune-space.js`)

```
<script src="fidune-space.js"></script>                // or: import { Fidune } from "./fidune-space.mjs"
const info = await Fidune.ready();                      // first call; resolves with the ready value
await Fidune.start();  …  await Fidune.finish(moves);   // ranked / friend challenge
await Fidune.save({level: 3}); const {data} = await Fidune.load();
Fidune.on("pause", stopLoop); Fidune.on("resume", startLoop);
const {text} = await Fidune.ai.text({class: "text.fast", messages: [{role: "user", content: "A hint?"}]});
```

Methods `ready start finish best board save load join checkin vote share challenge openAgent openBooking
openExperience` (camelCase for the three `open_*` ops) each return a promise; a refusal rejects with an `Error` whose
`code` is the error code and whose `message` says it in plain words (`Fidune SDK: cancelled: the person said no`);
no reply in 10 s rejects with `offline`. `Fidune.ai.text(o)` sends `ai_text` with `o` (a `conversation` as given) and a fresh `ref`
unless `o.ref` is given, waits 60 s, and its errors carry `ref`. `on(event, fn)` / `off(event, fn)` for `pause` and `resume`. Ids
count up from 1. The file is ≤ 4 KB without comments and uses no network, storage or eval (`crypto.getRandomValues`
makes the ref). The first v1 client (before `Fidune.ai`) is kept, unchanged, at `sdk/released/fidune-space-v1.0.js`:
a bundle that carries it is still a v1 bundle (`preview` accepts both copies), and the frozen `push-v1.json` was
made with it.

## The player CSP

The app's scheme handler sends this header with every file of a release (app phase 20); `preview` sends the same
string (with the host origin for `<host>`, and a `report-uri` to print violations locally):

```
default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'none'; frame-ancestors <host>; form-action 'none'; base-uri 'none'
```

So inline scripts and handlers do not run (`SPC-09.inline` says so at upload), nothing is fetched (`connect-src
'none'` also blocks JSON modules: a house's placement is a JS module, below), workers come only from bundle files, no
form posts, no `<base>`. There is no `'wasm-unsafe-eval'`, so WebAssembly cannot compile: that, not the upload scan
(`SPC-27.eval` names `WebAssembly` early), is the boundary.

**Content types (normative, security review 2026-12-20, H1).** The host serves every file of a release with
`X-Content-Type-Options: nosniff` and the exact `Content-Type` of its extension from the table in
[hosted.md](hosted.md#port-notes) (`text/javascript` only for `.js` and `.mjs`, `text/css` only for `.css`; text types
with `; charset=utf-8`), never a type sniffed from the bytes. With nosniff a browser refuses to run a `.txt`, `.json`
or `.css` file as a script, or to apply a non-`.css` file as a stylesheet, so the files the upload scan reads as JS
and CSS are the only ones that can run as code; the checker also refuses the attempt at upload (`SPC-09.type`). Any
other path is 404. The frame has no pop-ups, downloads, camera, microphone or location (app WKWebView settings,
SPC-09). Preview is **close to, not equal to, the iPhone** (desktop CSP engines differ in details); the app tests the
same string on device.

## Local preview (SBA-02)

```
python3 -m fidune_agents preview examples/hosted/reaction-game --experience examples/space/reaction-game [--port 8787] [--device se|pro-max]
```

Runs `hosted.scan` first and refuses to serve a failing bundle (prints the rule ids) unless `--anyway`. Serves, on
`127.0.0.1` only: the host page on `--port` and the bundle from the next port (two origins, like the player), only
files listed in the release manifest (no directory listing, no `hosted.json`), the very bytes the scan read, each with
the CSP above, its extension's `Content-Type`, `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`. The
frame is `sandbox="allow-scripts allow-same-origin"` (its own origin is another port, never the host page's: no forms,
pop-ups, top navigation or downloads). The servers drop a connection idle for 10 s and serve at most 16 requests at
once; `/__log` takes only the host page's Origin and `/__csp` only the frame's. The host page frames the entry at iPhone sizes
(SE 375×667, Pro Max 440×956), runs a mock host (`preview_mock.js`, in memory, deterministic seed, the checks above)
and sends `pause`/`resume` from two buttons and when the page is hidden. Every refused message and every CSP
violation is printed with its rule (`budget` → `SPC-11.profile`, a `finish` with a score → `SPC-10.scoring`, a house
op → `SPC-24.sdk`, a missing service → `SPC-10.services`, a wrong `ai_text` → `SPC-36.args`, `not_available` → `SPC-36.preview`,
other `bad_args` → `SPC-10.args`; `connect-src` →
`SPC-27.network`, `script-src` → `SPC-09.inline` or `SPC-08.remote`, other directives → `SPC-08.remote`). The mock
never calls the network (an `ai_text` answers `not_available` after its sheet); no telemetry.

**Template experiences** (2026-12-28): `preview <folder with experience.json>` (or the file) serves a template
experience on the same two origins with the same CSP. The frame origin serves only `index.html` and `__render.js`
(`preview_render.html` / `preview_render.js`, drawn with `textContent` only); `experience.json` itself is not served.
The page asks for services with the SDK messages above, answered by the same mock host (profile `ranked` when the
template uses `rankings`, else `local`; the manifest's `services`; vote options from `poll_options`), and asks for
the attempt with `{fidune_preview: "play", seq, body: {moves, joined, shared, saved}}`. The host page posts that body
to `POST /__play` (only the host page's Origin; at most 256 KiB), where the preview server runs `play.play` with every
move so far (`saved` restored with `restore_progress`; `--today` sets the day) and answers the model, result, events,
the current step's items with their bound slots evaluated, and the personal values to `save`. A refused attempt or
an ignored move is printed. What is drawn is generic (one block per component), close to the app's behaviour, not
its look.

## Houses (SPC-24) and the Fidune house templates

A house is a hosted bundle of `kind: house`, profile `local`: a scene whose items open the Space's experiences, only
through `Fidune.openExperience(id)` (and `Fidune.ready`); no login, payment or consent screen (`SPC-24.secure_input`,
`SPC-24.sdk`). Fidune ships two templates for creators who do not upload a scene: [`houses/room/`](../houses/room)
and [`houses/shelf/`](../houses/shelf) (2D CSS, no WebGL, ≤ 2 MiB, no timers; animations stop on `pause`).
Placement is `place.js`, `export default {"items": [{"slot", "experience", "label"}]};` with ≤ 24 items, slots
`1`..`24` unique, `experience` an experience id, `label` 1..40 characters (`fidune_agents/houses.py` checks it). It is
JSON after a fixed `export default ` prefix so tools edit it as JSON; it is a module, not `place.json`, because the
player CSP blocks fetching JSON.
