# A personal Space (`fidune.userspace.v1`)

Everyone with Fidune has a personal Space (BRD-STU STD-84, SPC-23), private until its owner shares it. Its page is one
small JSON document, `fidune.userspace.v1`. **It is edited in the Fidune app** (Your Space), where the app signs each
change with the owner's Space key: nothing in this skill, the connector or `fidune-agents push` uploads it. You can
draft the document with the creator and check it locally; the creator then enters it in the app.

A creator's **package** Space (`space.json`, kind `space`) is a different thing, submitted in the portal
(rules/experiences.md "The Space").

## The document

```json
{"format": "fidune.userspace.v1", "name": "…", "about": "…", "cover": {"symbol": "…"}, "accent": null,
 "showcase": {"media": [], "links": []}, "play": {"experiences": [], "agents": []}, "house": {…}}
```

Exactly these keys (`house` optional); the canonical JSON at most 6144 bytes. Rule names are the server's `bad_doc`
rules (`validate` prints `[userspace.<rule>]`), checked in this order:

| Field | Rule | Limit |
|---|---|---|
| `format` | `format` | `fidune.userspace.v1` |
| keys | `keys` | exactly the keys above, at every level |
| `name` | `name`, `text` | 1..60 characters with a visible letter, number, punctuation or symbol |
| `about` | `about`, `text` | 0..300 characters; line breaks allowed |
| `cover.symbol` | `cover` | `star.fill`, `flame.fill`, `heart.fill`, `bolt.fill`, `leaf.fill`, `book.fill`, `chart.bar.fill`, `figure.run`, `fork.knife`, `brain.head.profile`, `music.note`, `sparkles` |
| `accent` | `accent` | `null` or `blue`, `green`, `indigo`, `mint`, `orange`, `pink`, `purple`, `red`, `teal`, `yellow` |
| counts | `count` | at most 12 media, 16 links, 24 experiences, 12 agents |
| `showcase.media[]` | `media`, `media_id`, `title`, `text` | `{provider, kind, id, title 1..80}` of a platform in force (below) |
| `showcase.links[]` | `title`, `text`, `link_url` | `{title 1..60, url}`: `https://`, a lowercase host name, no port, user name or IP address, at most 2048 |
| `play.experiences[]` | `experience` | experience ids (below) |
| `play.agents[]` | `agent` | agent package ids such as `com.example.coach` (at most 120) |
| repeats | `dup` | the same media item, link URL, experience or agent once only |
| `house` | `house` | below |
| size | `size` | canonical JSON at most 6144 bytes |

Text (`text`): already NFC; no control, zero-width, bidi, private-use or tag character, no space but U+0020, no
variation selector at the start or after a space. An emoji ZWJ sequence (👨‍👩‍👧) is fine.

## The ids the creator needs

- **`play.experiences`**: ids of experiences that serve now. In a personal Space these are the ids the app shows after
  the owner publishes an experience draft or a hosted bundle draft: `<space id>.h<n>` (the Space id is `u-` and 14
  letters or digits 2..7, e.g. `u-abcdefghijklmn.h1`), or ids of released experience packages. The server refuses an
  id that does not serve, or a hosted id of another Space. A house experience goes in `house`, not here.
- **`house`**: either `{"exp": "<space id>.h<n>"}`, a live hosted house of this Space (upload a house bundle as a
  draft, publish it in the app, then name it), or `{"template": "room" | "shelf", "items": [{"slot": 0..23, "exp":
  <one of play.experiences>}]}` (1..24 slots, each once). A template house is accepted only where Fidune has that
  template switched on; otherwise the app shows the server's `house` refusal.
- **`play.agents`**: agent package ids from the catalogue.

To get an experience into a personal Space: draft it (rules/experiences.md "An experience as a draft in a personal
Space", or a hosted bundle, rules/hosted.md), upload it as a draft, then the owner previews and publishes it on the
iPhone. Publishing adds its id to `play.experiences` (or sets `house`) by itself.

## Showcase (B129, SPC-37 to SPC-45)

- `showcase.media[]` names content on another platform by `{provider, kind, id}`, never a URL or embed code. The
  platforms in force are in `fidune_agents/social-platforms.json` (a copy of the server's list,
  `spec/vectors/social-platforms-v1.json`): X posts; YouTube videos, playlists and channels; TikTok posts and
  profiles; Instagram, Threads and Bluesky posts; Spotify, Vimeo and SoundCloud items. Turn a pasted link into an item
  with `python3 -m fidune_agents media --showcase "<url>"`; anything it refuses goes under `links`.
- **Showcase links are edited in the app, not through drafts**: the connector and `push` have no way to change the
  Space document.
- **Follower numbers**: never typed into the document, a post or a launch kit as fact. The app and the server read
  them from the platform or verify the owner's number (SPC-40 to SPC-43); nothing in this skill writes one.
- Nothing is fetched when the doc is checked. The app loads a platform's frame only when a person taps it.

## Check

`scripts/check.sh <folder with userspace.json, or the file>` runs `validate --strict --pii`. Hand back the document
and say: "Enter this in the Fidune app under Your Space; nothing was sent."
