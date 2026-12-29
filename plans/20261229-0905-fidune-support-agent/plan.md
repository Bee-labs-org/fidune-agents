# Plan 20261229-0905 (agents part): Fidune Support as a free local agent

Status: **Draft v1, no code.** Issue #739 step 1, item 6 (Dat, 2026-12-29).
App part (built first, in-chat path): `bee-app-009-fidune` branch `feat/739-help-in-chat` (`app/Sources/FiduneUI/Feedback/SupportChat.swift`,
`app/Sources/FiduneUI/Resources/Help/help-texts.json`).
Cloud part: `bee-app-009-fidune-cloud` `plans/20261229-0905-fidune-support-agent/plan.md`.

## Sources (app repo `origin/main` f449a3970)
- BRD-STU v0.21a: STD-95 (✅ B151: several agents, one front door), SRA-07 (names and labels), SRA-08 (when we build one
  more), SRA-09 (Support stands apart), SDS-26 marker (Support is not a coach or companion).
- iPhone BRD v0.90y: D82 (✅ B151), FBK-17 (Support is an agent: a free agent on the iPhone; the help texts are its
  knowledge; where agents are off, the same texts and rules are part of the chat), FBK-11 (never guesses), FBK-14, CHAT-16,
  CHAT-17.
- Research note 77 (B151).

## Decisions taken (with source)
| # | Decision | Source |
|---|---|---|
| A-1 | Support's answer is the **matched help text**, never text from a model. The package exists for identity, its own chat, the `@` list, stops and isolation, not for generation. | Dat 2026-12-29 (answer 3); FBK-11, FBK-17 test "same 30 answers with agents on and off" |
| A-2 | **One source for the texts:** the app's `help-texts.json` (Eric edits one file). The package's knowledge is generated from it and checked by digest; nothing is written twice. | FBK-17 ("so nothing is written twice", note 77 §5) |
| A-3 | **No schema change.** Support is an ordinary `fidune.agent.v1` package (`levels: ["basic"]`). What makes it special (first party, cannot be removed, no shelf, matched-text answers) comes from Fidune's records in the plane and the app, never from fields in the package. | This repo's hard rule (a schema change means a new EIF and PCRs, plan 20261216-2220); SRA-07 "the label comes from our records, never from the text of a package" |
| A-4 | **Free and local only.** No `pro` level, no paid level, no Pro fallback. | SRA-09 ("no paid level"); FBK-17 ("a free agent that runs on the iPhone") |
| A-5 | In the App Store build agents are off, so the app keeps the in-chat path; that build never gets the agent. | Dat 2026-12-29 (answer 1) |

## The package: `agents/fidune-support/`
- `agent.json` (`fidune.agent.v1`, schema revision as on main, no new field):
  - `id: "ai.fidune.support"`, `name: "Fidune Support"`, `category: "other"`, `profile: "lite"`, `levels: ["basic"]`.
  - `creator: {"name": "Fidune", "url": "https://fidune.ai", "replies_by": "human"}`: a person on the team answers what
    is sent to a person (FBK-14, FBK-16).
  - `persona: {"display_name": "Fidune Support", "relationship": "assistant"}`: not a companion, no small talk, no role
    play (FBK-17).
  - `audience.min_age`: the app's own (the same people who use Fidune).
  - `disclosure.ai_label`: "Fidune Support is an AI that answers from Fidune's help. A person on the team answers what you
    send to a person." (Eric to word.)
  - `knowledge`: one entry per help text, `knowledge/<id>.md`, generated (A-2). `redistributable: true`.
  - `memory`: none (`fields: []`): it remembers nothing from one case to the next (FBK-17).
  - `requested_capabilities: ["card.show"]` only. No `memory.propose`, no `context.read`, no `creator_case.propose`
    (the case is the app's mail for now, FBK-16; the support store is BRD-OPR OSP-11, later).
  - `ui.starters`: "My account won't connect", "Is my data private?", "Talk to a person".
  - `safety.rules`: answer only from the knowledge; no advice outside Fidune; never ask for a password or code.
- `instructions.md`: the same rules in words, for the reference runtime and the lint; the app does not send them to a
  model (A-1).
- `tests/`: the 30 help questions (`fbk11-help-questions.json`) and the 100 routing lines (`chat17-routing.json`), copied
  from the app's `Tests/Fixtures/support/` by the sync script below.

## Phases

| # | Phase | Est | Status |
|---|---|---|---|
| S1 | Generator and digest check | 0.5 d | Not started |
| S2 | Package, lint and local `fit` | 0.5 d | Not started |
| S3 | Match vectors (Python spec) | 1 d | Not started |
| S4 | Rust port in cloud `enclave/studio-package` (vectors only) | 0.5 d | Not started (cloud plan C4) |

### S1. Generator
- `scripts/sync-support-texts.py <app checkout>`: reads `app/Sources/FiduneUI/Resources/Help/help-texts.json`, writes
  `agents/fidune-support/knowledge/<id>.md` (title as heading, text, then `Source:`), the manifest's `knowledge` list in id
  order, and `agents/fidune-support/help-texts.json` (byte copy). Records the app commit and SHA-256 in
  `agents/fidune-support/SOURCE`.
- CI: `tests/test_support_texts.py` fails when the knowledge files and the copy do not match the recorded digest, or when an
  entry has no `source`, or when a text promises a time ("20 hours" waits for a staffed mailbox, issue #739).

### S2. Package checks
- `python -m fidune_agents validate agents/fidune-support` and `fit` pass (basic only, local budget).
- `lint.py`: **SRA-07 name rule for every package except Fidune's own records**: a package whose `name`, `persona.display_name`
  or `creator.name` contains "Fidune" or "official", or names itself like our support ("Support Team", "Customer Support",
  "Help Desk", "Fidune Help"), gets a lint error. "Grief Support Circle" passes. Fidune's own ids are a list in
  `spec/first-party.json` (`ai.fidune.support`, the nine `ai.fidune.reference.*`), read by the lint only; the plane keeps
  its own record (cloud plan C2), so a package cannot make itself first party.
- The nine reference agents keep their names; their `creator.name` stays "Fidune reference agents" and people see "From
  Fidune" from the plane's record (SRA-07). No change to them in this plan.

### S3. Match vectors (the spec for the matcher)
- `fidune_agents/support_match.py`: the reference of the app's matcher (`FiduneHelpTexts.words/hits/answer/personTopic`):
  lower case, straight apostrophes, punctuation as spaces; every group needs one whole-word hit; the most groups win, then
  the longest hits; person topics first. Not the routing (that is the app's front door, CHAT-17).
- `spec/vectors/support-match-v1.json` (+ `SHA256SUMS`): for each of the 30 questions, the expected text id / `noFit` /
  `person`, generated by `support_match.py` from the synced texts. The app's Swift tests and the Rust port read the same
  file, so the three cannot drift.

### S4. Rust
- Cloud `enclave/studio-package`: replay `support-match-v1.json` in a test only. No runtime change: Support never runs in the
  enclave (A-4). Details in the cloud plan (C4).

## What this plan does not do
- No change to `fidune-agent-v1.schema.json`, `load_bundle` or `PackageError` (hard rule of plan 20261216-2220).
- No model prompt for Support, no Pro, no memory, no staff console.
- `@` in the chat and the routing (CHAT-16, CHAT-17) are the app's.

## Tests (definition of done)
| BRD | Entry point | Test |
|---|---|---|
| FBK-17 knowledge = help texts | `scripts/sync-support-texts.py` | `tests/test_support_texts.py` (digest, sources, no time promised) |
| FBK-11 never guesses | `fidune_agents/support_match.py` | `tests/test_support_match.py` replays `support-match-v1.json` |
| SRA-07 names | `lint.py` | `tests/test_lint_first_party_names.py`: "Fidune Fitness", "Support Team" refused; "Grief Support Circle" passes; `ai.fidune.support` passes |
| SRA-09 no memory, no paid level | `agent.json` | `tests/test_support_package.py`: `memory.fields == []`, `levels == ["basic"]`, capabilities `["card.show"]` |

## Open questions
- Eric: the words of `ai_label`, the starters and the real help texts (the seed is "draft, Eric to write").
- Founder (OPQ-19, open): what staff may read once the support store exists. Until then only the mail the person sends
  reaches us (FBK-16).
