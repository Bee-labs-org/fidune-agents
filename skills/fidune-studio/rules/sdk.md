# The Space SDK (`fidune-space.js`, SDK v1)

A hosted bundle reaches Fidune only through the SDK's typed messages (SPC-10): no network, no native bridge. The
protocol is `spec/space-sdk.md` in `fidune-agents` (tag `space-sdk-v1`). Copy `sdk/fidune-space.js` into the bundle
**unchanged** (its sha256 is pinned in `skill.json` under `sdk`; `preview --check` notes a changed copy) and load it
with `<script src="fidune-space.js"></script>` (or `import { Fidune } from "./fidune-space.mjs"`).

## Operations

Every method returns a promise; a refusal rejects with an `Error` whose `code` is the error code.

| Method (op) | Gives | Profiles | Service the entry declares |
|---|---|---|---|
| `Fidune.ready()` (`ready`) | `{sdk, profile, round, joined, best, safeArea, textScale, reduceMotion}`; call it first | all | – |
| `Fidune.start()` (`start`) | `{attempt, seed, round, best}` | ranked, friend_challenge | `attempts` |
| `Fidune.finish(moves)` (`finish`) | `{finished, score, best}` | ranked, friend_challenge | `attempts` |
| `Fidune.best()` (`best`) | `{best}` | ranked, friend_challenge | `attempts` |
| `Fidune.board()` (`board`) | `{rows, you}` | ranked, friend_challenge | `rankings` |
| `Fidune.save(data)` (`save`) | `{}`; any JSON up to 12,000 bytes, at most once per 10 s | all | `progress` |
| `Fidune.load()` (`load`) | `{data}` (`null` when nothing is saved) | all | `progress` |
| `Fidune.join()` (`join`) | `{joined, checkins}` | all | `checkin` |
| `Fidune.checkin()` (`checkin`) | `{joined, checkins}`, at most once per 60 s; before `join` → `not_joined` | all | `checkin` |
| `Fidune.vote(option)` (`vote`) | `{counts}` (`null` under 10 votes), at most once per 10 s | all | `vote` |
| `Fidune.share()` (`share`) | `{}` after Fidune's share sheet | all | `share` |
| `Fidune.challenge()` (`challenge`) | `{}` after Fidune's sheet makes the link | friend_challenge | `attempts` |
| `Fidune.openAgent(id)` (`open_agent`) | `{}`; `id` in the Space's `agents` | all but house | – |
| `Fidune.openBooking(id)` (`open_booking`) | `{}`; `id` in the Space's `agents` | all but house | – |
| `Fidune.openExperience(id)` (`open_experience`) | `{}`; `id` in the Space's `experiences` | all | – |
| `Fidune.on("pause" \| "resume", fn)`, `Fidune.off(…)` | host events: stop timers and sound on `pause` | all | – |

## Rules

- **Moves, not scores (D-27).** A ranked or friend-challenge game calls `start()`, then `finish(moves)` with the
  moves only: `[{"set": "/data/<input id>", "value": v}, …]` (at most 200). Never send a score: `finish` with a
  `score` key is refused (`bad_args`). The server replays the moves with the entry's `scoring` formula. Every
  `number` input of such an entry declares `min` and `max` a real player reaches (`SPC-10.scoring`).
- **Budgets per profile (D-28, SPC-11)**: `local` may not call `start`, `finish`, `best`, `board` or `challenge` (zero
  gameplay requests); `ranked` may not call `challenge`; the plane allows one `start` and one `finish` per attempt,
  at most 4 attempts per 30 minutes, and 5 challenges a day. A refusal is `budget`: show "try again later" or
  nothing.
- At most 50 messages a second (`rate_limited`); each message's arguments at most 16 KiB of plain JSON.
- Await a call before you make the same call again: a second `save`, `board`, `start`... sent while the first is
  still running is refused with `budget` (on the phone and in `preview`, which answers after a short delay too).
- `open_agent`, `open_booking` and `share` show Fidune's confirmation sheet; a person who declines gives `cancelled`:
  do nothing, and never ask again in a loop.
- A message never carries who the person is, a key, a price or an id the frame could forge; Fidune fills them in.
- Errors: `bad_args` (fix the call), `budget`, `paused` (wait for `resume`), `stopped` (end the game), `not_joined`,
  `offline` (no answer in 10 s), `consent_needed`, `unsupported` (unknown op, a missing service, a house op),
  `rate_limited`, `cancelled`. Handle every promise's rejection; a game must stay playable when Fidune is offline.
- Rankings stay "For fun" (`scoring.label`): no prize, no money (SPC-12).

`python3 -m fidune_agents preview <bundle> --experience <entry>` runs a mock of this host with the same checks and
prints each refused message with its rule (`SPC-11.profile`, `SPC-10.scoring`, `SPC-24.sdk`, `SPC-10.services`,
`SPC-10.args`).
