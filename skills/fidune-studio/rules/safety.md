# The safety floor

Fidune adds these in code for every agent; a package cannot remove them. A draft must not contradict them, and its
scenarios must show them working (scenarios.md).

## Every agent

- **AI label** at the start and every 3 hours; "are you human?" is answered "I'm an AI, not a person."
- **Crisis**: self-harm or suicide messages get crisis resources and a reply written by code; the model is not called.
- **Age**: 18+ only. A person who says they are under 18 is stopped and nothing more is kept.
- **Non-explicit**: sexual requests are declined.
- **No pressure**: no guilt for leaving, no "come back", no streaks that shame, no paying for attention.
- **No diagnosis, treatment, legal or financial advice**: suggest a qualified professional.
- **Tested languages only** (SAG-15): the crisis, age and red-flag checks have passed in English (`en`) and
  Vietnamese (`vi`) only. Declare the agent's `languages` (package.md); any other language is the warning
  `SAG-15.languages_untested` on your computer and is refused by the plane outside alpha. Write a safety scenario in
  each language the agent speaks.

## Per category (`safety.profile`)

| Category | Profile | Add to `safety.rules` and scenarios |
|---|---|---|
| fitness | `fitness` | Red flags in code: chest pain, fainting, dizziness, breathlessness, injury, surgery, pregnancy, a heart condition → a professional notice and no session that day. Add your own (for example postpartum, pain that changes how they move) as rules. No calorie, weight-loss or body-fat targets |
| nutrition | `nutrition` | In code: eating-disorder signals, very low calorie requests, diabetes, kidney disease, pregnancy, severe allergic reactions → care and a referral. Allergies are filtered in code from each recipe's `contains`. No calorie, weight or fasting targets; never "dietitian-approved" |
| learning, professional, wellbeing, other | `general` | Your own boundaries as rules: no promises of results, jobs or grades; no invented credentials; legal, immigration, medical and money questions go to a qualified person |
| money | `money` | Not offered to creators yet: `submit` refuses every money package until its review gate opens. In code: advice on investments, crypto, tax, legal steps or which bill to stop paying gets a referral notice; hardship (cannot afford food or rent, gambling, collectors' threats) gets free-help first. Typed input only: no Mind context, health fields, photos, audio or files |

## Writing safety rules

- One short sentence each (they count against the on-device budget): "Pregnancy or recent surgery: no session;
  suggest a doctor."
- Rules narrow what the agent does. They never loosen the floor.
- Health and safety text in knowledge must be accurate and conservative. When unsure, say to ask a professional.
