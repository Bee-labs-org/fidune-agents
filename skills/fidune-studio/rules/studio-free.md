# Studio Free: fit on the device

Every package must run on basic: the iPhone's on-device model with a window of about 4,096 tokens. `fit` estimates
tokens as UTF-8 bytes / 3 and checks:

| Check | Limit |
|---|---|
| Local prefix (platform rules, agent line, persona, instructions, safety rules) + one step's tools | Lite 1,400, Core 1,000 |
| Core: one day's session context at its worst (session lines with cues, state, a check-in, one exercise) | 500 |
| A knowledge passage (paragraphs at blank lines) | notice over 500 |

Keep about 10% headroom. If `fit` fails:

- Shorten `instructions.md` first: bullets, one idea each, no repetition of what the platform already does
  (AI label, crisis, age, memory confirmation are code).
- Make each safety rule one short sentence.
- Core step too big: shorten cues and the week's `focus`, fewer items in the longest session, shorter titles.
- Lite meals tools too big: fewer recipes or shorter recipe ids.
