# Plan: the rest of the architecture review (agents, 2026-12-27)

Status: started 2026-12-27. Branch `fix/arch-review-2026-12-27` from main at 091833f. Local commits only; the push and the pull
request wait for the owner.
Source: the hub's review of 2026-12-25 (fidune-hub `wiki/concepts/architecture-review-2026-12-25-agents-mind-mac.md` and
`-open-items.md`). Ids such as AG-3 are that review's. The cloud repo (`bee-app-009-fidune-cloud`) and the app repo
(`bee-app-009-fidune`) have their own plan with the same folder name; this repo is the source of the shared rules, so its items come
first and theirs follow from one commit of this branch.

The owner's words (2026-12-27): "Làm tiếp đến khi xong hết". Read as: fix every remaining finding that code can close.

## 0. Rules

- Confirm on this branch that a finding still holds before changing anything; if it does not, say so here.
- Python 3.10 to 3.14, no runtime dependency (pyproject). The spec text, the Python, the vectors and the schemas change together.
- Packages that pass today keep passing, except where a rule of an item says otherwise; then name the packages it hits in
  `agents/`, `examples/`, `houses/`, `templates/` and `skills/`, and fix them in the same commit.
- A vector file that is published (a tag exists) is not edited in place: add a new one, or a new version, as `spec/` does today.
- Tests go through the command (`python3 -m fidune_agents ...`) or the function that a port copies.

## 1. Items, in this order

1. **AG-3 and IS-6, one safety floor (Medium).** The iPhone's local floor has rules the canonical floor lacks: explicit words in
   Vietnamese and more calorie forms (app repo `app/Sources/StudioLocal/LocalSafety.swift` lines marked "Local only", and what
   `LocalOutputCheck.swift` checks on the answer). Move them into `fidune_agents/safety.py` with vectors for both directions (what must
   be declined, and near misses that must not: "hat" and "hạt" are the kind of fault the ports have had); regenerate
   `floor_vectors.py`'s output as a new version. Say in `SAFETY.md` which part of the floor runs before the model and which after.
   The crisis words are counsel's: do not add or change one.
2. **AG-4, overlapping SDK calls (Medium).** The iPhone's `SDKHost.swift` refuses a call made while another is running with `budget`; the
   spec, the reference host (`sdk_check.py`), the preview mock and the vectors do not say so. Decide from `spec/space-sdk.md` and the app's
   reason for the rule which side is right; write it in the spec, the reference host, the mock and a vector, so that a game that
   passes the preview passes on a phone.
3. **AG-5, a rule registry (Medium).** `spec/rules.json`, written by a command (`python3 -m fidune_agents rules`, with `--check` in CI): every rule
   id the validators and the floor can answer, its severity, the kind of package, and which ports owe it (Rust crate, cloud
   TypeScript, Swift, portal). A test: every id in the code is in the list and the other way round, and every id has at least one
   vector that fires it. The ports check their own part against this file in their repos.
4. **AG-8, long messages (Low).** One constant for the longest text the floor reads, used by Python and published for the ports; vectors
   at the limit, one over, and far over, in one script and in mixed scripts. The answer for a text that cannot be read by a rule is
   never "age 0".
5. **AG-6, one canonical JSON (Medium).** `bundle.py` says bytes are written once and nobody writes them again; `experience.py` digests
   re-written bytes and the portal has a writer of its own (cloud `portal/lib/bundle.js`), which writes integral numbers in another way.
   One vector file for canonical JSON (numbers, escapes, key order, surrogates, depth), replayed here by every writer; correct the
   sentence in the spec. The cloud repo replays it in the portal.
6. **AG-2, schema revisions (Medium, this repo's part).** Publish the frozen schema of every revision (tags `schema-rev2` to `schema-rev5` and
   the present one) under `spec/schemas/`, and `min_schema_rev(package)` in Python with vectors: the lowest revision that accepts the
   package. The crate ports it.
7. **CR-5, a vector file for hosted bundles (this repo's part).** Obfuscated network access (computed names, `Reflect.get`, `globalThis[...]`, a string
   built from parts, WebRTC, WebTransport): what `hosted.py` answers for each, and the sentence in `spec/hosted.md` that the player, not this
   check, is what keeps a bundle from the network.
8. **AG-9, a creator's own machine (Low).** `serve.py` accepts any Host header: use the check that `preview.py` has (`host_ok`) and refuse a
   browser's cross-site POST; `skills/fidune-studio/scripts/check.sh` runs Python with the current folder first on the import path:
   run it isolated, from the skill's root. Tests for both.
9. **AG-10, packaging (Low).** The vector generators are not part of the installed package (move them to `tools/`, keep the commands that CI and
   the ports call); a type check in CI, pinned; `Package.digest` renamed so that it cannot be taken for the bundle digest; the CLI's
   default plane: `dev` is what the first release said; a creator has no use for it. Read `CREATORS.md` and the builder docs, choose the
   default they describe, and print the plane's name at each remote command.
10. **AG-7 (Low).** Read the sentence "Agents hosted by Fidune use `confirm_each` for every field" in `spec/FORMAT.md`: say how a package shows that it
    is hosted by Fidune, so that the plane can check it at submit (cloud plan P-12). A lint here if the package itself can tell.

## 2. What the other repos take from this branch

After items 1 to 7: tell the coordinator the commit. The cloud lane regenerates the crate's patterns and copies the fixtures; the app
lane refreshes its copies and deletes the Swift lists. Until this branch is merged, both record the commit of this branch.

## 3. Report

`UAGENT-REPORT.md` in the worktree root (never committed): commits; decisions with their source; the packages a new rule touched;
the trace table (review id, entry point `file:line`, test, status); what is not verified; open questions last.
