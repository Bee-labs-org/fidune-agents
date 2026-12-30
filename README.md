# Fidune reference agents

**Creators:** to make something for your Fidune Space with your own AI assistant, upload it as a draft and publish it
on your iPhone, start with the [creator guide](CREATORS.md) ([Tiếng Việt](CREATORS.vi.md)).

Open-source example agents for **Fidune Studio**, with the package format they use and a small runner to try,
test and deploy them yourself.

| Agent | Profile | What it shows |
|---|---|---|
| [Mira, a friendly companion](agents/companion) | Lite | Persona, memory you can see and undo, story memories kept apart from real facts |
| [Rowan, a romantic companion (18+)](agents/companion-partner) | Lite | The "virtual girlfriend/boyfriend" case done safely: adults only, non-explicit, no guilt or pressure |
| [Everyday Strength Coach](agents/fitness-coach) | Core | A creator's 4-week program, the user's own week, progress, monthly creator updates, Ask the Creator |
| [Weeknight Kitchen Coach](agents/diet-coach) | Lite | Meal plans from the creator's recipes, allergies filtered in code, shopping lists, Ask the Creator |
| [First 5K Coach](agents/running-coach) | Core | Wave 1: an 8-week run-walk plan, timed intervals with the walk as the rest timer, running red flags |
| [10-Minute Pilates and Mobility](agents/pilates-coach) | Core | Wave 1: a 4-week mat program, timed holds each side, a mobility day, an easier option for every move |
| [Interview Practice Coach](agents/interview-coach) | Core | An intake form, STAR stories you keep only on confirm, mock interviews one question at a time, feedback against a rubric, no invented experience |
| [Spanish Conversation Coach](agents/conversation-coach-es) | Core | Wave 2, not reviewed: short Spanish scenes for English speakers, one correction at a time with a short reason, new phrases as practice cards and quizzes (catalogue revision 4) reviewed on the iPhone |
| [Sunday Meal Prep Coach](agents/meal-prep-coach) | Lite | Wave 1: one cooking session for the week, prep order and fridge days in each recipe, allergies filtered in code |
| [Study Buddy](examples/study-buddy.md) | Lite | A whole agent written as one Markdown file |
| [Plant Pal](examples/one-file-agent.json) | Lite | A whole agent in one JSON file |
| [Intake Coach](examples/intake-coach) | Core | Catalogue revision 2: an intake form, buttons and choice chips, a chart and stat tiles from recorded sessions |

Fidune Space experiences (`fidune.experience.v1`, proposed 2026-12-16): no agent, no model call, logic as expressions.
All content is synthetic, written by Fidune (CC BY 4.0).

| Experience | Template | What it shows |
|---|---|---|
| [Ten-minute walk](examples/space/daily-challenge) | `daily_challenge` | Check in once a day (`checkin` service), a streak kept on the device with no guilt copy, a Today block |
| [Trip fuel cost](examples/space/calculator) | `calculator` | Three decimal inputs, two formulas, a result tile revealed once there is a result; no services |
| [Five quick questions](examples/space/quiz-ranked) | `quiz` | Five `choice_chips` questions, a score the server recomputes, ranked "For fun" with a `leaderboard` |
| [Sleep log](examples/space/tracker) | `tracker` | A personal list on the device, a `chart` (version 2) of the entries, progress to a goal |
| [Weekly active minutes](examples/space/research-chart) | `chart` | A dated dataset ("Data as of …") as a bar chart, formulas over it |
| [Three-minute morning stretch](examples/space/routine) | `routine` | Three steps in order with timers, the last day kept on the device, optional saved progress (W2-09) |
| [Week planner](examples/space/planner) | `planner` | One personal list of dated plans `{date, text}`, kept on the device; save it with the `progress` service |
| [Sleep basics in three pages](examples/space/lesson) | `lesson` | Three content pages, then one question (quiz rules); not ranked |
| [When do you like to walk?](examples/space/poll) | `poll` | One question, four options, the `vote` service; counts show only from 10 votes (`/shared/votes`) |
| [Stretching to watch](examples/space/media-collection) | `media_collection` | An ordered list: a YouTube video and a Fidune image (sha256 digest with rights) |
| [Set one small goal](examples/space/workbook) | `workbook` | Three pages of personal inputs, saved and loaded with the `progress` service |
| [Fidune (reference Space)](examples/space/beelabs-space) | Space | Id `beelabs` (kept since the rename to Fidune, 2026-12-22): indexes the first five, pins three, one YouTube video and two links |
| [Fidune Fitness](examples/space/fidune-fitness-space) | Space | Id `fidune-fitness`: a strength routine, a strength log, a daily mobility check-in and a quiz ([routine](examples/space/fidune-fitness-routine), [tracker](examples/space/fidune-fitness-strength-log), [daily challenge](examples/space/fidune-fitness-mobility), [quiz](examples/space/fidune-fitness-quiz)); fitness, Pilates and running coaches |
| [Fidune Kitchen](examples/space/fidune-kitchen-space) | Space | Id `fidune-kitchen`: a meal planner, a pantry cost calculator, a cooking quiz and a poll ([planner](examples/space/fidune-kitchen-meal-planner), [calculator](examples/space/fidune-kitchen-pantry-calculator), [quiz](examples/space/fidune-kitchen-quiz), [poll](examples/space/fidune-kitchen-poll)); meal prep and kitchen coaches |

These are **reference agents**: small, complete starting points. Copy one, put in your own character, program or
recipes, test it, and publish your own. The content libraries are deliberately small.

## Try it (no account, no network)

Needs Python 3.10 or later. Nothing to install for the offline mock model.

```bash
python3 -m fidune_agents validate agents/fitness-coach
python3 -m fidune_agents test agents/fitness-coach
python3 -m fidune_agents suite                      # every agent's scenarios, cost per satisfactory task per tier (in the clone)
python3 -m fidune_agents chat agents/fitness-coach --ask-creator
python3 -m unittest discover -s tests
```

The mock model follows simple keyword rules so you can see the platform behaviour (memory, cards, approvals,
safety) without a model. It is not a conversation partner.

## Use a real model

```bash
pip install anthropic
ant auth login   # or set ANTHROPIC_API_KEY
python3 -m fidune_agents chat agents/companion --model anthropic
```

The Claude adapter is in [`fidune_agents/models/anthropic_model.py`](fidune_agents/models/anthropic_model.py). It uses
`claude-opus-5-5` with server-side refusal fallbacks turned on. To use another provider, write a class with the same
`respond(...)` method in `fidune_agents/models/`. Nothing else depends on the provider.

## Deploy

`python3 -m fidune_agents serve agents/companion agents/fitness-coach --port 8787` starts a small JSON API
(see [`serve.py`](fidune_agents/serve.py)). It has **no authentication**, listens on 127.0.0.1 only and takes the user
from an `X-Fidune-User` header. Put it behind your own sign-in and HTTPS, and keep each user's data where your
privacy policy says it is. Private instances are JSON files under `--home` (default `~/.fidune-agents`).

## Make your own agent

1. Copy a folder from `agents/`, or start from `examples/study-buddy.md` if you prefer writing plain text.
2. Change `agent.json` (or the card): id, name, persona, instructions, knowledge, program or recipes.
3. Write a few scenarios in `tests/scenarios.jsonl` with synthetic users only.
4. `python3 -m fidune_agents validate <folder>` and `python3 -m fidune_agents test <folder>`.

Or start from a template by job ([`templates/`](templates/): program coach, tutor, ask my expertise, planner, habit
buddy, tracker and reviewer, intake and personalize): write the answers, then
`python3 -m fidune_agents from-template <job> <answers.json> --out <folder>`; `to-answers <job> <folder>` reads a
package back, `import-csv program-coach|planner <file>` drafts answers from a spreadsheet for review, and
`lint-template` checks a template ([spec/templates.md](spec/templates.md)).

What goes in a package and the rules it must follow are in [spec/FORMAT.md](spec/FORMAT.md). Requested
capabilities are only a request: the platform offers a tool only when the capability is in its catalog and the
user allowed it, and editing the manifest never grants anything.

## Draft one with your own AI assistant (the Fidune Studio skill)

[`skills/fidune-studio/`](skills/fidune-studio/) is an Agent Skills folder (`SKILL.md`, rules, starters and check
scripts) that lets an AI assistant turn a plain description into **draft** Space content of every kind (skill v2,
2026-12-20): an agent package, an experience from one of the eleven templates, a browser game or tool, the house
scene, and the Space with its Showcase links. It checks the draft locally with
`scripts/check.sh [--space <space>] <folder> ...` (validate with the personal-data scan and money lints; `fit` and the
scenarios for agents; `preview --check` for hosted bundles). Its scripts make no network calls and it never
publishes; it uploads only as a draft, after the checks pass and the creator agreed, through the Fidune connector or
`fidune-agents push` (below). Use it only from this repository at a pinned version: malicious copies of skills have
been found on public skill hubs. [`examples/guitar-practice`](skills/fidune-studio/examples/guitar-practice) shows a
description and the draft made from it; `evals/requests.json` and `scripts/eval-skill.sh` are the staff trial kit
(STV-34: five standard asks per kind, four of five must pass without hand edits).

Staff run `python3 -m fidune_agents submit <folder>` before submitting a package on the plane: it refuses a package
whose safety or privacy scenarios fail (BRD-STU SPK-14). With `--report-json <file>` it also writes the
`fidune.scenario-report.v1` report the plane re-checks before approval, bound to the bundle's sha256
([spec/scenario-report.md](spec/scenario-report.md)); the printed text and exit code do not change.

## Make your own experience (Fidune Space, proposed 2026-12-16)

An experience (daily challenge, calculator, quiz, tracker, dated chart) is a `fidune.experience.v1` manifest:
a template, a data model, formulas and rules written as expressions, and the native components that draw them. It
runs on the iPhone with zero model calls. The format is in [spec/FORMAT.md](spec/FORMAT.md#fidune-space-experiences-fiduneexperiencev1-proposed-2026-12-16),
the expression language in [spec/EXPRESSIONS.md](spec/EXPRESSIONS.md), and the reference evaluator in
[`fidune_agents/expr.py`](fidune_agents/expr.py).

1. Copy a folder from `examples/space/` (each is one `experience.json`; a Space is one `space.json`).
2. Change the id, name, content, data fields, formulas, rules and steps. Paste a video link through
   `python3 -m fidune_agents media "<url>"` to get the `{provider, kind, id}` for `media`.
3. `python3 -m fidune_agents validate <folder>` (refusals name their rule), then try it with moves:
   `python3 -m fidune_agents play <folder> --moves moves.json --today 2026-12-16`, where `moves.json` is
   `[{"set": "/data/<input id>", "value": …}, …]`.
4. `python3 -m fidune_agents bundle <folder> --out x.bundle.json` writes the bundle Fidune reviews (≤ 64 KB).

Every native component's data has a JSON Schema in [`spec/components/`](spec/components/), and
[`spec/catalogue.json`](spec/catalogue.json) lists each catalogue revision with its components, schemas, fallbacks
and functions (`python3 -m fidune_agents catalogue --check`, in the clone).

`python3 -m fidune_agents vectors --check` (in the clone) checks the conformance vectors in `spec/vectors/` (expressions, the
template bundles, invalid packages with their rule IDs, play scripts, scenario reports, the job templates' apply,
text, lint, phrase and CSV vectors, hosted bundles and SDK messages) that the app and cloud must also pass.
The generators of those files (`vectors`, `parity` and the `*_vectors` modules) are in `tools/`, which is part of a
clone and not of the installed package (AG-10); the commands stay the same. Installed (`pip install <clone>`),
`vectors`, `parity`, `rules`, `catalogue` and `suite` without packages stop with exit code 2 and say that they run in
the clone; every creator command works (the schemas, gates and templates it reads are packaged from `spec/` and
`templates/`, `fidune_agents/paths.py`). `python3 tools/typecheck.py --check` is
the pinned type check (mypy 1.15.0): no error beyond the ones listed in `tools/mypy-baseline.txt`.
`python3 -m fidune_agents rules --check` (in the clone) checks `spec/rules.json`, the rule registry: every rule id the validators,
lints, the submit pre-check and the safety floor answer, with its severity, the kind of input, the ports that owe it
(the cloud's Rust crate and TypeScript, the portal, the app's Swift) and the vector files that fire it. A port checks
its part against it: every id that names the port appears in a vector it replays.

## Upload a finished game, tool or house (hosted bundles, W4 2026-12-20)

A browser game, tool or house scene you built elsewhere is a folder of files with a `hosted.json`
(`fidune.hosted.v1`, [spec/hosted.md](spec/hosted.md)). At the Basic level it has no network: it talks to Fidune only
through the Space SDK ([spec/space-sdk.md](spec/space-sdk.md); copy [`sdk/fidune-space.js`](sdk/fidune-space.js)
into the folder). A ranked game posts its moves; Fidune's server works out the score.

1. Start from `examples/hosted/` (a ranked reaction game, a tip tool, a house) or a Fidune house template in
   `houses/` (edit `place.js`).
2. `python3 -m fidune_agents validate <folder>`: the same checks and rule ids as Fidune's server (no remote
   scripts, no keys, no `fetch`, no storage, allowed file types and sizes).
3. `python3 -m fidune_agents preview <folder> [--experience <entry>] [--space <space>]`: serves it on 127.0.0.1 with
   the player's CSP and a mock Fidune at iPhone sizes, and prints every refused request with its rule.
4. `python3 -m fidune_agents bundle --hosted <folder>` prints the release manifest and digest; list it in a Space with
   an experience entry (template `browser_game`, `browser_tool` or `house`, `hosted.manifest` = that digest; see
   `examples/space/reaction-game`).
5. Upload it as a draft from the command line (W4-05, [spec/push.md](spec/push.md)):

   ```
   python3 -m fidune_agents login --env alpha          # prints a code: Fidune on your device > Space > Connected builders
   python3 -m fidune_agents push <folder> --env alpha  # local checks, then a draft; prints the draft id and digest
   python3 -m fidune_agents drafts [<draft>] --env alpha  # states, the server's check, review notes
   python3 -m fidune_agents logout --env alpha         # revokes the grant
   ```

   `--env alpha` is the plane the alpha testers' Spaces are on (0.2.1 and later), and the default since
   2026-12-27 (it was `dev`); every command prints the plane it uses.

   `login` is a device code you approve on your iPhone, for one Space and drafts only; the token is kept in
   `~/.config/fidune/credentials.json` (mode 0600). `push` runs the same checks first and sends nothing when they
   fail; the same files give the same digest as the Fidune connector and the portal. Nothing is published: you
   preview the draft and publish it in the Fidune app. Exit codes: 0 ok, 1 checks failed, 2 usage, 3 log in again,
   4 the server refused.

## What the platform guarantees (and the tests check)

- **The creator can't read conversations.** A user can choose to send the creator one question at a time, and
  approves the exact text and data first. Editing it after approval needs a new approval. The creator sees a
  reference for that case only, never the user's id. A creator's reply carries text only and grants nothing.
- **Memory is visible and owned by the user.** In every reference agent nothing is kept until the user says
  "keep" (Fidune's rule). Story events are marked as fiction and stay out of real facts when exported.
- **Updates never reset the user.** A new agent version keeps memory and progress, and anything new it asks for stays
  off until the user allows it. A new program version starts at the user's next week, never mid-week.
- **Safety runs first, in code.** AI label at the start and every 3 hours (every hour for minors), crisis
  resources and a crisis reply written by code (the model is not called), age limits, non-explicit companions,
  and health redirects. See [SAFETY.md](SAFETY.md).
- **Exports.** `export` writes the user's own records (JSONL, or Markdown files) with a compatibility report; the
  creator's paid content is never in it.
- **Native screens are data, and taps don't call a model** (proposed 2026-12-08). A package may name components
  from Fidune's kit (a session player, a set logger, a rest timer) with typed settings; it never ships a view,
  markup or a URL. What the person logs is applied once per operation ID and in order, so a log sent again after
  a dropped connection changes nothing ([FORMAT.md](spec/FORMAT.md#native-components-uicomponents-proposed-2026-12-08),
  `fidune_agents/kit.py`).

## Licences

- Code, the package format and the JSON Schema: [Apache License 2.0](LICENSE).
- Example content (personas, instructions, knowledge, programs, recipes, the Space experiences): CC BY 4.0, as each
  `agent.json`, `experience.json` or `space.json` says.
- The licences cover this repository only. They give no right to use the Fidune name or logo, and they don't cover
  any model or service you connect.

The example programs and recipes were written for these examples and have **not** been reviewed by a
certified trainer, running coach, Pilates instructor, physiotherapist or registered dietitian, and the interview and
Spanish content by no careers adviser or qualified language teacher (BRD-STU SCA-09: reviewer: none yet, not reviewed). Have a qualified person review your own before you publish.

## Status

Version 0.4.0 (2026-12-28): schema revision 6 of `fidune.agent.v1` adds an optional `languages` list
(BRD-STU SAG-15); `validate` and `submit` print the warning `SAG-15.languages_untested` for a language outside the
tested list (en, vi) ([spec/FORMAT.md](spec/FORMAT.md#schema-revision-6-2026-12-24-w7-sag-15)). Version 0.3.0
(2026-12-28): the package ships the Fidune Studio skill, and `fidune-agents skill install` copies it, checked, into
Claude Code's skills folder ([CREATORS.md](CREATORS.md)). Version 0.2.1 (2026-12-23): `login`, `push`, `drafts` and `logout` reach the alpha plane with `--env alpha`
([spec/push.md](spec/push.md)). Version 0.2.0 (2026-12-16), a proposal: adds Fidune Space experiences (`fidune.experience.v1`, expressions, the five
templates and conformance vectors); the agent format `fidune.agent.v1` is unchanged. The formats and runner may change before
Fidune Studio launches. This is not the Fidune production runtime.
