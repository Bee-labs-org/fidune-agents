# Fidune reference agents

Open-source example agents for **Fidune Studio**, with the package format they use and a small runner to try,
test and deploy them yourself.

| Agent | Profile | What it shows |
|---|---|---|
| [Mira, a friendly companion](agents/companion) | Lite | Persona, memory you can see and undo, story memories kept apart from real facts |
| [Rowan, a romantic companion (18+)](agents/companion-partner) | Lite | The "virtual girlfriend/boyfriend" case done safely: adults only, non-explicit, no guilt or pressure |
| [Everyday Strength Coach](agents/fitness-coach) | Core | A creator's 4-week program, the user's own week, progress, monthly creator updates, Ask the Creator |
| [Weeknight Kitchen Coach](agents/diet-coach) | Lite | Meal plans from the creator's recipes, allergies filtered in code, shopping lists, Ask the Creator |
| [Study Buddy](examples/study-buddy.md) | Lite | A whole agent written as one Markdown file |
| [Plant Pal](examples/one-file-agent.json) | Lite | A whole agent in one JSON file |
| [Intake Coach](examples/intake-coach) | Core | Catalogue revision 2: an intake form, buttons and choice chips, a chart and stat tiles from recorded sessions |

These are **reference agents**: small, complete starting points. Copy one, put in your own character, program or
recipes, test it, and publish your own. The content libraries are deliberately small.

## Try it (no account, no network)

Needs Python 3.10 or later. Nothing to install for the offline mock model.

```bash
python3 -m fidune_agents validate agents/fitness-coach
python3 -m fidune_agents test agents/fitness-coach
python3 -m fidune_agents suite                      # every agent's scenarios, cost per satisfactory task per tier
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

What goes in a package and the rules it must follow are in [spec/FORMAT.md](spec/FORMAT.md). Requested
capabilities are only a request: the platform offers a tool only when the capability is in its catalog and the
user allowed it, and editing the manifest never grants anything.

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
- Example content (personas, instructions, knowledge, programs, recipes): CC BY 4.0, as each `agent.json` says.
- The licences cover this repository only. They give no right to use the Fidune name or logo, and they don't cover
  any model or service you connect.

The example fitness program and recipes were written for these examples and have **not** been reviewed by a
certified trainer or a registered dietitian. Have a qualified person review your own before you publish.

## Status

Version 0.1.0 (2026-12-06), a proposal. The format and runner may change before
Fidune Studio launches. This is not the Fidune production runtime.
