# Events, drops and challenges (how they are made; not uploaded by this skill)

Events, drops and challenges are not files the skill uploads. The creator makes events and drops in the **Fidune
creator portal** (browser-signed, approved from their iPhone), and every one is reviewed by two Fidune staff before
anyone sees it. A challenge is a `daily_challenge` experience that an agent opens. You can help the creator write the
text and pick the fields; the creator enters them in the portal. Never submit, approve or publish one yourself.

Source: cloud `docs/api/creator-wire.md` §9.3, §9.4 and `docs/api/space-wire.md` §12.2 to §12.5 (BRD-STU STL-06,
STL-08, STL-11, SCR-02).

## Text rules (events and drops)

- Plain text, trimmed, no control, bidi override or isolate character, **no link** (an e-mail address is not a link)
  and nothing on the Space blocklist: a person reads it in the app.
- Adults only, no pressure, no prizes (rules/age-and-safety.md). No personal data.

## Events (portal op `creator_event_put`, STL-11)

Fields the portal sends (as one JSON document):

| Field | Rule |
|---|---|
| `title` | text, 1..80 |
| `start`, `end` | ISO 8601 UTC to the minute; `start` in the future and within 365 days; `start < end <= start + 12 h` |
| `tz` | the creator's IANA time zone (e.g. `Europe/Berlin`), for how the app shows the time |
| `mode` | `online` or `in_person` |
| `link` | only with `online`: an `https://` link (the link rules of rules/experiences.md) |
| `place` | only with `in_person`: text, at most 120 |
| `agent` or `space` | optional: one of the creator's package ids, or a Space id; neither = the creator's own event |

- At most 20 events per creator not yet ended (`limit_reached`).
- Every put (new or edited) is `pending` until two different admins approve it; followers see only approved events,
  and only while the named agent or Space is live. A withdrawn or declined event cannot be reopened: putting it again
  is a new submission, reviewed again. `creator_event_withdraw` takes it down.
- Free events first (STL-11): do not write a price or "paid" into an event.

## Drops (portal op `creator_drop_put`, STL-06, SCR-02)

A drop is a short item that appears for followers at a set moment: a workout, recipe, lesson, live Q&A or note.

| Field | Rule |
|---|---|
| `agent` or `space` | an approved package of the creator's with `tools.drops` set (rules/package.md), or a Space id |
| `when` | `{"at": "<ISO UTC>"}` (a fixed time) or `{"week": 1..52, "day": 0..6 (0 = Monday), "time": "HH:MM"}` (relative to when each person started the agent's program; the device works out each person's moment) |
| `kind` | `workout`, `recipe`, `lesson`, `live_qa` or `note` |
| `title` | text, 1..80 |
| `body` | text, 1..600, line breaks allowed |
| `ref` | optional: `{"media": <digest>}` (one of the creator's own approved files), `{"lesson": <content.course lesson id>}` or `{"exp": <an approved experience of the creator's>}` |
| `expires` | optional: ISO UTC, after `at` and within 400 days |

- Monthly cap: `tools.drops.max_per_month` of the agent (8 for a Space) per calendar month (UTC), counting pending and
  approved drops (`limit_reached` past it).
- Reviewed like events (two admins). Notifications are the person's device's own, with generic text ("New from
  <creator>"); the drop's text shows only in the app.

## Challenges (STL-08)

There is no separate challenge record. A challenge is a `daily_challenge` experience (starters/experience-daily-
challenge, rules/experiences.md) that an agent's `challenge` card opens: list its id in the agent's
`tools.challenges.experiences` (rules/components.md). The plane approves the agent only when each named experience
is a serving `daily_challenge` of the same creator. Boards are opt-in and never rank by time spent. A browser game's
friend challenge is the hosted `friend_challenge` profile (rules/sdk.md).

## What to hand back

The text and fields, and this note: "Enter it in the Fidune creator portal (Events or Drops). Fidune staff review it
before anyone sees it; nothing was sent."
