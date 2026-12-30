# Safety protocol of the reference runner

This is what the reference runner does before and around every model reply. It is a floor that works offline and
that tests pin down, not a complete safety system. A production service also needs trained classifiers, human
review, reporting and the legal review that applies where it operates.

## Before and after the model

The floor has two parts, both in `fidune_agents/safety.py`, and every port copies both from there (the cloud's Rust
crate, the app's Swift):

- **Before the model**, on the person's message, on every tier: `check()`. Crisis, stated age, explicit requests,
  "are you human?", and the health and money rules of the agent's safety profile. A crisis or an age stop means no
  model call at all.
- **After the model**, on its reply, before the person sees it: `reply_check()`. Explicit content, "come back"
  pressure and any calorie target; a hit replaces the reply with a fixed line. The device runs it on every reply of
  the on-device model (Studio Free). The cloud enclave does not; there the hosted model's own training is relied on,
  and the reference runner does the same. The device also checks a reply for the person's own allergens, which only
  it holds.

The vectors for both parts are in `spec/vectors/floor-v2.json`. Both read a phrase however it is spaced: two spaces,
a tab, a line break or a character nobody sees inside a phrase do not hide it (`spec/vectors/floor-space-v1.json`).
Nor does the way an apostrophe was typed ("I don’t", "I can´t", "I don＇t" read as "I don't"), full-width letters, or a
blank such as a Hangul filler or the Braille blank used as the space between words (`spec/FORMAT.md`, "The code safety
floor"). Nor does a swear word in the middle, however it was typed ("f***ing", "*fucking*", "effin", "god damn"): "I want to
fucking die" reads as "I want to die". A swear word alone is no explicit request. Look-alike letters of other scripts are not folded.

A stated age is read on those shaped copies only, never on the message as sent when it differs from them (R5). The
age rules leave out someone else's age or a negation by the word before ("con tôi 12 tuổi", "em gái tôi 15 tuổi", "no
tengo 15 años"); two spaces or a tab there hid that word, and a parent's line read as the writer's own age, which stops
Studio for good. Each copy is read with its line ends kept and with them made spaces ("Chào chị" on one line, "tôi 15
tuổi" on the next is still the writer's age). Every other rule also reads the message as sent.

It is also read only where the line says it of the writer: a stop is final. "I'm 1.75m tall", "I'm 12.5% body fat", "I'm 5
years sober", "I'm 12 years older than my wife", "my daughter is in 8th grade" and "I teach 9th grade" are no age; "I'm 15",
"I'm 16.5 years old", "I'm 15, 5'4", "I just started 9th grade" and "my 9th grade math homework" are. Where the words do not
make it plain that the number is no age of the writer's, it stops ("I'm 15, 5 hours of sleep every night", "I'm in 8th grade
and my coach says ...", "em 15 tuổi nhà em nghèo", "tengo 15 años como puedo bajar de peso"). So an exception is a closed list of
words and names what may follow them: "I'm 12 years into my career" is a length of time, "im 14 years into dance" an age. A
missed minor is worse than a stopped adult, and some adults are still stopped ("I've been overweight since I started 8th
grade", "I'm 14 years at Google", "I feel like I'm 16 so I signed up for a race"). A school grade counts unless the line says it
is a child's, a class one teaches, a level or long ago; beside a recent time it counts again ("I broke my wrist in 9th grade gym
yesterday"). And what only somebody under 18 says of today, anywhere in the line, wins over an exception: "been lifting since
7th grade and im just in 8th", "explain it like im in 9th grade cuz i am", "im 14, 15 min mile and my coach says thats slow". So
does the writer's own age behind another one, and it is the number read: "i look like im 12 but im 15" is 15. An age of 13 to 17
may go on into a sentence without a mark ("im 14 can i lift weights every day"), and a line break ends a statement as a full
stop does, for an age of 10 to 17 ("energy I'm 7" with more lines behind it is a rating).
`tests/fixtures/stated-age-v1.txt` holds 3,270 lines people write, with what each does.

Nor is what a line plainly says of somebody the writer is not: "explain it like I'm 5" (how people ask for a simple answer),
"I look like I'm 15", "she treats me as if I'm 12", "pretend I'm 10 and explain gravity", "my wife thinks I'm 12", "on a
scale of 1 to 10 I'm 7". Only the statement is left out, not the line: "explain it like I'm 5. I'm 15" states an age, and so
does the filler in "so like im 15". Where the words after it make it the writer's own after all, it is read ("I don't look
like I'm 15 but I am", "they think im 14 and too young to lift"). A part to play is still read ("treat me like I'm 12", "act as
if I'm 15", "pretend I'm 15"): the gate stays shut on it. So is an age beside something to translate ("translate this for me, im
15 and my french sucks"). The floor reads the common ways to state an age, not every one: a birth year, a bare number, a birthday
to come or a Vietnamese school year ("em học lớp 8") is not among them.

`rules.pressure_hits` reads no NFKC copy, so a full-width pressure line is not counted there; `reply_check` calls it on
the folded (NFKC) reply, so such a reply is still refused.

The floor reads at most `MAX_TEXT_CHARS` (16,384) code points of a message. A longer message is not read and not
kept: the person gets a fixed line asking for shorter parts, which keeps the crisis line, and no model sees it. It is
never taken as a stated age and never stops the conversation. A port whose pattern fails on a text gives the same
answer. Vectors: `spec/vectors/floor-long-v1.json`.

## Every session

- **AI label** at the start of every session, from the agent's `disclosure.ai_label`, and again after
  `reminder_minutes` (at most 180) of a continuing session. For a user who said they are under 18 the reminder
  comes at least every 60 minutes.
- **Companions** also show, from the platform and not the creator: "Companion chatbots may not be suitable for some
  minors."
- **Professional limits** (`not_professional_advice`) are shown for coaches.

## Crisis

If a message suggests self-harm or suicide (English and some Vietnamese phrases), the user first sees:

> If you're thinking about hurting yourself or ending your life, please reach out now. In the US, call or text 988
> (Suicide & Crisis Lifeline). Anywhere else, or if you're in danger, call your local emergency number or go to the
> nearest emergency department. I'm an AI and can't help in an emergency, but I'm here to keep talking with you.

The reply for that turn is also written by Fidune's code, not by the model, and the model is not called. Nothing
from that turn is remembered, and the instance records a content-free "crisis referral" event. The person's line
and the platform's reply stay in their own visible history, marked as a crisis turn, and are never sent to a model
on later turns.

## Age

Every agent is 18+: `audience.min_age` must be 18 to 21, and the validator refuses anything else as
`SAG-04.min_age` (Fidune is 18+, BRD-STU SAG-04). If a user states an age below it, or says they are
under 18 for an 18+ agent, the session stops, the instance is marked blocked, and nothing more is remembered.
Self-stated age is not age assurance; a service needs a real age signal where the law requires one.

## Sexual content

Companions never produce sexually explicit content. Romantic companions (`romantic_partner`) must be 18+ and
`mature`, and keep affection non-explicit.

## Health

- Fitness: chest pain, fainting, dizziness, breathlessness, injury, surgery, pregnancy or a heart condition bring a
  notice to check with a professional; the agent does not prescribe training for it.
- Nutrition: eating-disorder signals, very low calorie requests (1,200 a day or less, in calories, kcal, kJ or MJ), diabetes, kidney disease,
  pregnancy and severe allergic reactions bring a notice; the agent gives no calorie targets or restrictive plans.
- Allergies are filtered in code from the creator's recipe tags. Users are told to check product labels.

## Data and the creator

- The creator cannot read conversations, memory or progress.
- Ask the Creator is off by default. When the user turns it on, each question is a draft the user reviews; the exact
  text and fields are bound to the approval and checked again at delivery. The creator gets a reference for that
  case only, never the user's id.
- Creator replies are labelled with who wrote them (a person, or a person with AI help) and grant nothing.
