# B159: the upload check looks for danger, not words (hosted-v2)

Branch `fix/b159-upload-check` (this repo; the cloud twin is on the cloud branch of the same name, its plan
`plans/20270101-0827-b159-upload-check/plan.md` there). Brief: Dat 2027-01-01 (Tony's rule B159, BRD-STU v0.22, app
main `55edfc92b`, `BRD/BRD_APP-009-STU_Fidune-Studio.md` lines 2795-2856; evidence:
`docs/reports/pickle-and-games-review-2026-12-31/REPORT.md` and `details/tests/` at the same commit).

In scope:
- **Decided:** STD-96 and SPC-57 (founder ✅ for the direction).
- **Proposals done with them:** SPC-56, SPC-58 and SPC-60 (without Unity/Godot).

Out of scope: founder items SPC-61, SPC-68 and SBS-18..20; SPC-59 (the player keeps storage, an app job).

Hard rule: the player's isolation is not loosened here. Its CSP, rule list and removals are the app's. This repo
only writes down what the player needs (§ App lane).

## Decisions (with source)

- **D1: a new rule set, `hosted-v2`; v1 stays byte for byte.**
  - Source: spec/hosted.md "Version: `hosted-v1` (tag); any rule or limit change is `hosted-v2`".
  - `scan(source, rules=1|2)`, with 1 as the default. `hosted-v1.json` is unchanged; a new `spec/vectors/hosted-v2.json` (same format) decides v2.
  - The bundle format stays `fidune.hosted.v1`. v2 adds an optional `engines` field, which v1 refuses as an unknown field.
- **D2: the server chooses v2 (cloud flag `HostedRules`, default `v1`).**
  - It turns v2 on only once the player has the § App lane items. Until then a game that v2 accepts could fail on today's player.
  - Source: STD-96 ("refuses … a danger, or can't work on the phone") and the brief ("Không nới lớp cô lập của player").
  - The kit's `validate`/`preview` take `--rules 2`.
- **D3: a word alone never refuses (STD-96). A word in a comment or a string is a hint.**
  - Live code is read with comments **and strings** blanked, by one linear tokeniser (strings, templates, regular expression literals, comments) that the TS twin ports exactly.
  - Hints come back in `Result.hints`, as `[RULE] path: message`, and they never block.
- **D4: what still refuses in live code, because it is a danger or cannot work on the phone (SPC-57 list):**
  - **Danger:** code, styles or frames from another address: HTML URL attributes, CSS `url()`/`@import`, JS `import`, and `fetch`/`XMLHttpRequest.open`/`new Worker`/`WebSocket`/`EventSource` given an absolute URL literal.
  - **Danger:** hidden keys (SPC-08.secret, unchanged); broken or disguised files (path, type, signature); service workers and `importScripts`.
  - **Cannot work on the phone:** `WebSocket`, `EventSource`, `sendBeacon`, `RTCPeerConnection`, `WebTransport` and `navigator.connection` (no server to reach; the player removes them).
  - **Cannot work on the phone:** `eval`, `Function(`, string timers, `document.write`; `WebAssembly` (no `'wasm-unsafe-eval'`: Unity/Godot are excluded, STV-60).
  - **Cannot work on the phone:** over the limits (SPC-60).
- **D5: what passes with a hint (SPC-57):**
  - a forbidden word in a comment or a text;
  - an absolute web address in a text that is not a load;
  - `data:`/`blob:` in a string;
  - `localStorage`/`sessionStorage`/`indexedDB` in live code. The hint says the storage lasts only while the game is open until the player keeps it (SPC-59).
  - Inline code, `javascript:` and `vbscript:` stay refused (SPC-09.inline): the player runs none, so the button would be dead (kit trial: "Yes: it saved a broken button").
- **D6: SPC-56.** In v2, `fetch` and `XMLHttpRequest` of a relative or computed URL pass, because the game reads its own files. This needs the player's `connect-src 'self' blob: data:` (§ App lane).
- **D7: SPC-58, known engines.** The registry is `fidune_agents/engines.json`: name, version, file, sha256, bytes, licence.
  - First set: Three.js r170 (`three.module.min.js`, `examples/jsm/loaders/GLTFLoader.js`, `examples/jsm/utils/BufferGeometryUtils.js`), Phaser 3.88.2 (`phaser.min.js`) and PixiJS 8.6.6 (`pixi.min.mjs`).
  - The files are vendored once under `fidune_agents/engines/<name>-<version>/`, with their MIT licences, each file as `files/<sha256>` (no `build/` or `dist/` folder, which git leaves out). The phone's one copy comes from here.
  - **A known file uploaded with a game** is not searched: hint `[SPC-58.engine]`.
  - **A game names its engines** in `hosted.json` `engines: ["three@0.170.0", …]`. It imports them from `_engines/<name>-<version>/<file>`, and the check treats those paths as present. It does not upload them.
  - **Unknown versions.** An unknown engine or version refuses with `SPC-58.engine`. A modified engine file is plain code and is read like any other file.
- **D8: SPC-60 limits and types (v2).**
  - **Sizes:**
    - 30 MiB in all for a game or tool. A house stays at 15 MiB (D-23; B159 names games).
    - 1,000 files. One file at most 15 MiB.
    - **15 MiB before it starts:** the entry HTML plus what it loads statically (script `src`, stylesheet `href`, `img`/`audio`/`source` `src`, static relative `import … from` in JS, CSS `url()`/`@import`, transitively). A named engine counts at its registry size.
  - **New types:**
    - `glb` (`model/gltf-binary`, `glTF` magic, version 2), `wav` (`audio/wav`, `RIFF….WAVE`) and `ogg` (`audio/ogg`, `OggS`);
    - `svg` (`image/svg+xml`) as a picture only. A new `SPC-60.svg` rule refuses `<script`, `on…=`, `<foreignObject`, `<iframe|embed|object`, `javascript:`, `<!ENTITY`/`<!DOCTYPE`, and an `href`/`xlink:href` that is not `#…` or a relative picture.
    - `svgz` and `wasm` stay refused.
- **D9: SPC-57, "it tries the game", is the creator's check.** The server has no browser (Lambda), so it gives the same static answers (SBA-06).
  - **Static part, v2, server too.** `Result.calls` lists the SDK methods the code calls. `entry_problems(..., rules=2)` adds a hint when a call needs a service that the entry does not declare (kit trial: "the café game couldn't save").
  - **Dynamic part.** `preview --try` runs the bundle in headless Chrome (when one is installed) under the preview host's player CSP. A probe loads first and reports:
    - an error or CSP violation at start;
    - a `<button>`/`[role=button]` with no click listener on it or on an ancestor;
    - an SDK call refused by the mock host (an undeclared service, a budget).

## Phases
1. The v2 tokeniser and word rules to hints (D3-D6), `Result.hints`, tests first.
2. SPC-60 sizes and types, the SVG rule (D8).
3. SPC-58 registry, vendored engines, `engines` field (schema), the named-engine paths (D7).
4. Services hints (D9 static); `preview --try` (D9 dynamic).
5. `tools/hosted_vectors.py` writes `hosted-v2.json` (v1 unchanged); spec/hosted.md "hosted-v2"; `validate --rules 2`.

## App lane (the player; not built here)
- SPC-56: `connect-src 'self' blob: data:` (today `'none'`, PlayerHost.swift).
- SPC-58: the player serves `_engines/<name>-<version>/<file>` from one copy (from this repo's `engines/`). It keeps the copy once for all games.
- SPC-60:
  - serve `glb`, `wav`, `ogg` and `svg` with the registry's Content-Types;
  - load files side by side (HostedReleaseStore.swift loops one by one today);
  - keep a game after its first play;
  - allow 30 MiB.
- SPC-59 (storage kept), before the storage hint's words change.
- Only then `HostedRules=v2` on the cloud.

## Open
- Team: the numbers (30/15 MiB, 1,000 files, the 15 MiB per file) and the engine versions (D7, D8). The BRD says "the team for the numbers".
