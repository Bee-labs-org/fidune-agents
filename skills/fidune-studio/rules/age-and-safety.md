# Age labels and safety for Space content

Agents keep the safety floor in rules/safety.md. This file covers experiences, Spaces and hosted bundles.

## Age

- Fidune is 18+ today: every experience and Space has `audience.min_age` 18..21 (`SAG-04.min_age`). Never write
  content aimed at children or teens.
- A hosted bundle's `age` (`4`, `9`, `12`, `17`) is the content's age band, as App Store age ratings label content
  (SPC-19): violence, fear, crude humour, references to alcohol or gambling raise it. Pick the honest band; review
  checks it. It labels the content, it does not open the app to minors.

## No pressure, no gambling, no prizes

- No guilt about missed days or a lost streak in any copy (`SAG-06.pressure`): "you missed", "you didn't",
  "don't lose your streak", "no excuses". A pause is fine; "Come back tomorrow for the next one" is fine.
- Rankings are "For fun" (`scoring.label`); no prize, cash, payout or "win money" anywhere (`SPC-12.ranked`).
- No loot boxes, gacha, chance-based rewards, wagers, betting or simulated gambling; no countdowns or "only today"
  offers that push people; no in-bundle purchases or ads (a hosted bundle has no payment screen at all).

## Content

- No sexual content, graphic violence, self-harm content, hate or harassment, weapons or drug instructions, and no
  medical, legal or financial advice dressed as a game or tool. A health or fitness experience gives general,
  everyday guidance and says to see a qualified person for anything beyond it.
- No personal data in content (`SPK-06.pii` with `validate --pii`): real names, emails, phone numbers, addresses.
- Never ask the person for personal or health information in a hosted bundle; a game needs none. Progress goes
  through `Fidune.save`, which the app encrypts on the device.
- No real person's likeness without their release (rules/rights.md, `SAG-11.release`); never imitate Fidune's name or
  look, and never pretend to be Fidune, Apple or another company.
- Text in names, titles and labels: no links, code, control or bidi override characters (`SPK-03.*`).
