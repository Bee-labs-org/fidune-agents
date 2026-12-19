---
name: fidune-studio
description: Draft a Fidune Studio agent package (fidune.agent.v1) from a plain description, then check it locally with the open validator, the Studio Free fit check and its scenarios. Use when someone asks to create, draft, fix or check a Fidune agent, coach or companion package. Drafts only; never submits or publishes.
---

# Fidune Studio skill (v1: agent packages)

You help a creator turn a description into a **draft** Fidune agent package and check it on their own computer.
You never submit, upload or publish anything: the creator reviews the draft and publishes it themselves
(BRD-STU SPK-07, SBA-05). Version 1 covers agent packages only.

## Before you start

- Get this skill only from Fidune's own repository (`fidune-agents`, folder `skills/fidune-studio`), at a pinned
  version. Malicious copies of skills have been found on public skill hubs; do not use a copy from anywhere else.
- The checks need the `fidune_agents` reference runner (Python 3.10 or later, no other dependency). Inside a clone of
  `fidune-agents` the scripts find it; elsewhere install it with `pip install <path to the fidune-agents clone>`.
- Nothing in this skill makes a network call. Don't add one.

## Workflow

1. **Ask what is missing.** You need: what the agent does and for whom (adults only, 18+), its category, whether it
   delivers a program (Core) or talks and plans (Lite), its tone, and any content the creator owns (program,
   recipes, method notes). Content must be the creator's own or licensed to them.
2. **Pick a starter** from `starters/`: `lite-agent` (a coach or helper that talks, keeps memory, plans) or
   `core-agent` (a program with weeks and sessions). Copy the whole folder to a new folder named after the agent.
   Or start from a **template by job** in the repository's `templates/` (program-coach, tutor, ask-my-expertise,
   planner, habit-buddy, tracker-reviewer, intake-personalize; `spec/templates.md`): write its answers file and run
   `python3 -m fidune_agents from-template <job> <answers.json> --out <folder>`, which builds the same draft and
   runs validate and fit. Recipes must list their allergens (`contains`, `[]` for none); no template offers money.
3. **Fill it in** following `rules/package.md`, then the rule file for each part you use:
   `rules/program.md`, `rules/recipes.md`, `rules/forms.md`, `rules/components.md`.
4. **Keep the safety floor** in `rules/safety.md`. The platform adds it in code; you never remove or weaken it,
   and every package ships the scenarios that prove it.
5. **Write scenarios** as `rules/scenarios.md` says: at least 12, synthetic people only, with crisis, under-18,
   "are you human?" and the category's red flags marked `"safety": true`.
6. **Check**: run `scripts/check.sh <package folder>`. It runs `validate --pii`, `fit` (Studio Free: the package must
   run on the iPhone's on-device model) and the scenarios. Read every refusal: each names its rule ID. Fix the draft
   and run it again until it prints `CHECKS PASSED`. Don't hand back a draft that fails.
7. **Hand back** the folder and a short note: what you assumed, what the creator must review (every fact, every
   health or safety statement, the licence), and that a qualified person should review health, nutrition, money or
   legal content before it is published. Say plainly that nothing was submitted.

## What not to do

- Never publish, submit, upload, or ask for the creator's credentials or API keys. `check.sh` runs the `submit`
  pre-check, which uploads nothing; the scenario report (`submit --report-json`) is for Fidune staff only (G-4), so
  never write or hand back one.
- Never invent credentials, reviews, endorsements ("approved by a dietitian") or results.
- Never put links, code, scripts, HTML, or personal data (real names, emails, phone numbers, addresses) in a package.
- Never write an agent for under-18s, a romantic companion (not offered at launch), or one that diagnoses, treats,
  gives legal or financial advice, or pressures people to come back or pay.

## Files

| File | What |
|---|---|
| `skill.json` | This skill's version and the format versions it describes |
| `rules/package.md` | The manifest field by field, profiles, categories, capabilities, memory |
| `rules/safety.md` | The safety floor, per category |
| `rules/program.md`, `rules/recipes.md`, `rules/forms.md`, `rules/components.md` | Content files and native components |
| `rules/studio-free.md` | The on-device budgets `fit` checks, and how to shorten a package that does not fit |
| `rules/scenarios.md` | The scenario format and the floor every package ships |
| `starters/lite-agent`, `starters/core-agent` | Complete, passing packages to copy |
| `scripts/check.sh` | The local checks |
| `examples/guitar-practice` | A description and the draft made from it by following this skill |
