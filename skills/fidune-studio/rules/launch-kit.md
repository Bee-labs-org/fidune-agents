# Launch kit mode (`fidune.launch-kit.v1`)

A **launch kit** is what a creator posts in their first week to bring their own followers to their Space (BRD-STU
SGR-03): a note for their newsletter, a short video script, three posts, picture cards, a line for their bio, and
answers to five common questions. You draft it in about ten minutes from the creator's **own material**. The creator
edits it and posts it with the tools they already use.

**Fidune never posts for them, and neither do you.** The kit is a file on the creator's computer. No tool, connector
or script sends, schedules or uploads it, and Fidune never receives it. Never offer to post, schedule, email or
message anyone. Never ask for the creator's social, email or newsletter accounts, passwords or tokens.

Start from `starters/launch-kit/launch-kit.json`: one `launch-kit.json` per folder, or one `.json` file.

## Ask first

- **The Space**: its id (`space`), and what it holds: agents, experiences, publications and offers. Read them from
  the creator's files. Never describe something the Space does not have.
- **The material** you may use: the creator's own posts, notes, program, recipes or questions. List what you used
  in `made_from` (names, not content). Use only material the creator owns or has licensed (rules/rights.md).
- **Paid partnership**: does a brand pay the creator for anything in this kit? If yes, set
  `paid_partnership {brand}`. Never leave it out when a brand pays.

## The parts

| Field | What | Size |
|---|---|---|
| `newsletter` | A short note for the creator's own newsletter or mailing list. It carries `{space_link}` | ≤ 2000 |
| `video_script` | A 30 to 60 second script: shots and lines | ≤ 1200 |
| `posts` | Exactly three posts, each with `{space_link}` | 3 × ≤ 500 |
| `picture_cards` | 1 to 6 cards `{headline ≤ 60, line ≤ 140}`, the text Fidune draws on a picture card | |
| `bio_line` | One line for the creator's bio, with `{space_link}` | ≤ 150 |
| `faq` | Exactly five `{q ≤ 120, a ≤ 500}`: free or paid, what people get, who sees their data, what if they miss, and one about the creator's topic | |

## Rules

- **One link, and only that one** (`SGR-03.link`, SGR-01): write `{space_link}` wherever the Space's link goes; the
  newsletter, every post and the bio line need it. Fidune replaces it with the Space's permanent link by its ID,
  which never breaks when a username changes. Write no other link, address or handle (`SGR-03.text`).
- **Plain text** (`SGR-03.text`): no markup, HTML, links, control or bidi characters. Line breaks are fine.
- **Paid partnerships are labelled** (`SGR-03.label`; US rule 16 CFR 255): with `paid_partnership`, the newsletter,
  the video script, every post and every picture card's line say "Paid partnership with <brand>" exactly.
- **True and the creator's own**: only what the Space really holds and the creator really offers. No invented
  numbers ("10,000 members"), results, reviews, endorsements or before-and-after claims. No health, money or legal
  promises; keep the existing coaches' disclaimers (rules/age-and-safety.md).
- **No pressure** (SSV-42): no countdown that is not real, no "last chance", no guilt, no paid streaks. Say what is
  free and what is paid, plainly. Never name a price the creator has not set.
- **Adults only** (18+): never aim the kit at children or teens.
- **No personal data** (`SPK-06.pii`): no follower names, emails, phone numbers or addresses. Never ask for a
  contact list; the creator invites people with the tool they already use (SGR-06).
- **Words**: US English; call the person's phone or tablet their "device" (STU-13).

Rule ids `validate` names: `SGR-03.schema`, `SGR-03.text`, `SGR-03.link`, `SGR-03.label`; with `--pii`,
`SPK-06.pii`; with `--strict`, the money lints.

## Check and hand back

Run `scripts/check.sh <launch-kit.json or its folder>` until it prints `CHECKS PASSED`. When the creator wants the
texts ready to paste, `python3 -m fidune_agents launch-kit <kit> --link https://fidune.ai/s/<space id>` prints them
with `{space_link}` filled in (the kit must pass its checks first). The link must be the Space's permanent link by its
ID (the Space screen in the app shows it); a username address `fidune.ai/s/@name` is refused, because it breaks when
the username changes (SGR-01). The kit file itself keeps `{space_link}`. Hand back the file and say:
"Edit anything you like, then post it yourself. Fidune never posts for you, and nothing was sent." Advice only, never
a block (SGR-05): if the Space has fewer than three free items, nothing to try, or no date for something new, say so
once and suggest what to add.
