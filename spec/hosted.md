# Hosted bundles, `fidune.hosted.v1` (W4, 2026-12-20)

An uploaded, finished browser bundle: a **game**, a **tool** or a **house** scene a creator built elsewhere and
uploads as files (BRD-STU SPC-08 "uploaded finished", SPC-24 house, SPC-27 Basic; lead plan D-19..D-24). It is a new
format beside `fidune.experience.v1` (the declarative Space format, [FORMAT.md](FORMAT.md#fidune-space-experiences-fiduneexperiencev1-proposed-2026-12-16));
a Space lists a hosted bundle through an experience.v1 entry with template `browser_game`, `browser_tool` or `house`
([below](#the-experience-entry)). Neither format reaches the enclave, so neither is a package-schema revision (D-1).

Contract owner: this repo. Reference checker: [`fidune_agents/hosted.py`](../fidune_agents/hosted.py)
(`scan(files) -> {manifest, digest, problems}`). Schema:
[`fidune_agents/fidune-hosted-v1.schema.json`](../fidune_agents/fidune-hosted-v1.schema.json). Vectors:
[`spec/vectors/hosted-v1.json`](vectors/hosted-v1.json). Twin: cloud `control-plane/src/hosted-check.ts` (D-22), which
must give the same rule ids, manifest and digest on every vector. Messages the bundle may send:
[space-sdk.md](space-sdk.md). Version: `hosted-v1` (tag); any rule or limit change is `hosted-v2`.

**What the checker is and is not.** It is an early refusal that names the rule the same way on the creator's Mac
(`validate`, `preview`) and on the server (SBA-02, SBA-06). It is **not** the sandbox. The player, not this check,
keeps a bundle from the network: its CSP (`connect-src 'none'`, `script-src 'self'`, `img-src 'self' data: blob:`),
its content rule list (every load but the player's own schemes is blocked), its navigation policy, and, for WebRTC,
whose ICE goes below both, the removal of `RTCPeerConnection`, `webkitRTCPeerConnection`, `WebTransport` and
`EventSource` from every document the player serves before bundle code runs, with no frame element the page could
make to get them back ([No frames](#no-frames); app phase 20 and review IS-3,
[space-sdk.md](space-sdk.md#the-player-csp)). Obfuscated code (`window["fe" + "tch"]`, `Reflect.get`,
`globalThis[...]` with a name built from parts) beats any scan; the scan never claims a bundle has no network.
`spec/vectors/hosted-network-v1.json` lists such bundles: what this check answers for each (often nothing) and which
layer of the player stops it.
The checker never runs bundle code, reads text as strict UTF-8, checks sizes before any content scan (bounded work)
and compares paths case-insensitively (iOS file systems).

## Layout

```
hosted.json        the manifest the creator writes (no `files`)
index.html         the entry (any .html path the manifest names)
…                  every other file: scripts, styles, images, fonts, sounds, data
```

A folder is read file by file; `.DS_Store`, `Thumbs.db` and `desktop.ini` are left out when reading a folder (an
upload never carries them; if one is uploaded it fails `SPC-08.path`). A symbolic link is refused, never followed.

## The manifest

`hosted.json` (≤ 16 KiB, UTF-8 without a byte-order mark, JSON object, no duplicate key, nesting ≤ 8):

| Field | Values |
|---|---|
| `format` | `fidune.hosted.v1` |
| `kind` | `game` \| `tool` \| `house` (experience templates `browser_game`, `browser_tool`, `house`) |
| `entry` | the HTML file the player opens: a bundle path ending `.html` (normally `index.html`) |
| `level` | `basic`; `advanced` is refused (`SBA-10.level`, D-24: Basic only in W4) |
| `profile` | `local` \| `ranked` \| `friend_challenge` (SPC-11); a tool or a house is `local` (`SPC-11.profile`) |
| `age` | `4` \| `9` \| `12` \| `17`: the content's age band (SPC-19 labels), checked by review |
| `title` | 1..60 characters, no control character, no bidi embedding, override or isolate (U+202A..202E, U+2066..2069; LRM, RLM and ALM are fine) |
| `sdk` | `"1"`: the [space-sdk.md](space-sdk.md) version |
| `perf` | house only, optional: `{fps_min 15..120, memory_mb 8..256}`, checked on the device (STV-30) |

A number with a fraction or exponent that is a whole number (`4.0`) reads as that integer, as every JavaScript parser
does. `files` is **not** written by the creator (`SPC-08.manifest` if present): the checker computes it.

**Release manifest and digest.** The checker adds `files: [{path, sha256, bytes, type}]`, one per bundle file except
`hosted.json`, sorted by path (bytewise; paths are ASCII), `type` from the extension (table below). The release digest
is `sha256(canonical(release manifest))`, canonical = keys sorted by code point, separators `,` `:`, UTF-8, no
insignificant space (the same as `fidune_agents/templates.dump_json`). Same files, any order, any way in (portal,
connector, CLI) → same digest (SBA-08, D-21). The digest and manifest are returned only when there is no problem.

## Rules

Every problem is `[RULE] path: message`; `problems` lists each rule at most once per file. Limits are D-23 config
defaults (the founder confirms); vectors carry them under `limits`.

| ID | Refused |
|---|---|
| `SPC-08.manifest` | `hosted.json` missing, over 16 KiB, not UTF-8, a BOM, not JSON, a duplicate key, deeper than 8, not an object, `files` given, a schema error (unknown field, enum, bounds, `entry` not `.html`), a title with a lone surrogate, a control or a bidi embedding, override or isolate character, `perf` on a game or tool |
| `SBA-10.level` | `level` other than `basic` |
| `SPC-11.profile` | a tool or a house not `local` |
| `SPC-08.path` | a path that is not 1..160 of `A-Z a-z 0-9 . _ - /`; an empty segment (leading `/`, `//`, trailing `/`); a segment starting with `.` (`..`, `.env`, `.git/`, `.DS_Store`); more than 8 segments; two paths equal ignoring case (including `hosted.json`); a path that is also a folder of another path, ignoring case (`lib` and `lib/a.js`, `hosted.json/x.js`); a symbolic link; an entry that is not a plain readable file (a socket, a FIFO, unreadable) or a path that is not text |
| `SPC-08.type` | an extension outside `html css js mjs json txt png jpg jpeg webp gif woff2 m4a mp3` (lowercase); **SVG and WASM are refused at Basic** (SVG carries script; WASM is opaque code, SPC-31 mining watch) |
| `SPC-08.size` | more than 200 files (besides `hosted.json`); more than 10 MiB in all (a house 15 MiB); one file over 4 MiB. When any size rule fails, no content rule runs |
| `SPC-08.entry` | `entry` not in the bundle; a `<meta http-equiv="Content-Security-Policy…">` in **any** HTML file (the player sets the policy) |
| `SPC-08.signature` | a binary file whose first bytes do not match its extension (PNG `89 50 4E 47 0D 0A 1A 0A`; JPEG `FF D8 FF`; GIF `GIF87a`/`GIF89a`; WebP `RIFF????WEBP`; woff2 `wOF2`; MP3 `ID3` or an MPEG frame sync `FF Ex`; M4A `ftyp` at byte 4); a text file (`html css js mjs json txt`) that is not strict UTF-8 or holds NUL (a UTF-8 BOM is fine) |
| `SPC-08.secret` | in any file, binary ones too, and in `hosted.json`: AWS key ids `AKIA`/`ASIA` + 16; `-----BEGIN … PRIVATE KEY-----`; a JWT `eyJ….….…`; `sk-` + 20, `sk_live_`/`rk_live_` + 16, `ghp_`/`gho_`/`ghu_`/`ghs_`/`ghr_` + 36, `xoxb-`/`xoxp-`/`xoxa-`/`xoxs-` + 10; a value of 40+ base64 characters right after a name containing `key`, `secret` or `token` and `:` or `=`, when it has ≥ 16 distinct characters, a digit, a lowercase and an uppercase letter (an integer test, no entropy float) |
| `SPC-08.remote` | HTML: a URL attribute (`src href poster action formaction data background manifest xlink:href cite longdesc codebase archive icon lowsrc dynsrc profile ping srcset imagesrcset`) or a `style` attribute / `<style>` URL that is not relative, `data:` or `blob:`, except an **outside link**: `<a href="https:…" rel="… noopener …">` (scheme `https:` only, case-insensitive; `rel` holds the token `noopener`; `http:`, `//host`, `mailto:` and an `<a>` without `noopener` are refused; the host opens it in the system browser after a confirmation, [space-sdk.md](space-sdk.md#envelope); never in a house: `SPC-24.link`); `<meta http-equiv=refresh>`. CSS: `url()`, `@import "…"`, `@import url(…)` (quoted or not), `image-set("…")` that is not relative/`data:`/`blob:`. JS: `import … from "<url>"`, `import "<url>"`, `export … from "<url>"`; `import(…)` (or `` import`…` ``) of a computed or non-relative specifier; a string that starts with an absolute URL (`"https:`, `'wss:`, `` `//host``), except the W3C namespace names `http://www.w3.org/2000/svg` (and XHTML, MathML, XLink, XML, XMLNS); a string that starts with `file:`, `about:`, `fidune:` or `fidune-exp:` (case-insensitive) |
| `SPC-08.worker` | `serviceWorker`, `importScripts`; `new Worker(…)`/`SharedWorker(…)` whose URL is not a relative string literal (or `new URL("<relative>", …)`); `` Worker`…` `` |
| `SPC-09.inline` | an inline `<script>` with content whose `type` runs (none, `module`, `importmap`, `speculationrules`, any JavaScript MIME type; `application/json` and other data types are fine); an `on…=` attribute; a `javascript:`/`vbscript:` URL; `srcdoc`; **inline `<svg>` and `<math>`** (refused at Basic like `.svg` files; an `<img src="data:image/svg+xml,…">` is fine: an image context runs no script); in JS, a string that starts with `data:`, `blob:`, `javascript:` or `vbscript:` (case-insensitive), except a `data:` URL of the bundle's own media types (`data:image/png`, `image/jpeg`, `image/gif`, `image/webp`, `audio/mp4`, `audio/mpeg`, `font/woff2`, then `;` or `,`). The player's CSP (`script-src 'self'`) would block most of them anyway: the rule tells the creator why the page does nothing |
| `SPC-09.type` | a file loaded as code that is not of that type: `<script src>` not ending `.js`/`.mjs`; `<link rel=modulepreload>` or `<link rel=preload as=script\|worker>` not `.js`/`.mjs`; `<link rel=stylesheet>` or `rel=preload as=style` not `.css`; a `Worker`/`SharedWorker` literal not `.js`/`.mjs`; an `import`/`export … from`/`import()` specifier starting `./`, `../` or `/` not `.js`/`.mjs` (a bare specifier never resolves: there is no import map); an `@import` not `.css`. Relative URLs only (others are `SPC-08.remote`/`SPC-09.inline`), compared after dropping tabs and line breaks and cutting `?…` and `#…`. Together with the host's exact `Content-Type` and `nosniff` ([Serving](#serving)) this keeps `.txt`, `.json` and `.css` files, which the scan does not read as JS, from running |
| `SPC-27.network` | JS (and the whole text of every HTML file): the name `fetch`; `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, `RTCPeerConnection`, `WebTransport`; `navigator.connection` |
| `SPC-27.eval` | `eval`; `Function(` or `` Function` `` (with or without `new`); `setTimeout`/`setInterval` with a string or a template literal (`` setTimeout`…` ``); `document.write`/`writeln`; `WebAssembly` (the player CSP has no `'wasm-unsafe-eval'`, which is the real boundary) |
| `SPC-27.storage` | `indexedDB`/`IndexedDB`, `localStorage`, `sessionStorage`, `document.cookie` (the player's store is not persistent anyway; progress goes through the SDK's `save`) |
| `SPC-24.secure_input` | house only: `<input type=password>`; `autocomplete` naming `username`, `current-password`, `new-password`, `one-time-code`, `cc-*` or `webauthn`; `<form action>` (a house has no login, payment or consent screen) |
| `SPC-24.link` | house only (130-ip AC05, 079-ip AC14, 2027-01-01): an outside link `<a href="https:…" rel="noopener">`, which a game or tool may carry (`SPC-08.remote`), is refused in a house: the house never opens an outside link, a tap on it opens nothing and no sheet shows. Other links in a house are read as before (`http:` or no `noopener` is `SPC-08.remote`; a relative link passes) |
| `SPC-24.sdk` | house only: an SDK call other than `Fidune.ready`/`Fidune.openExperience` (`Fidune.on`/`off` listen), or a raw message `op` other than `ready`/`open_experience` |
| `SPC-24.place` | a Fidune house template's `place.js` (`fidune_agents/houses.py`): exactly `export default <JSON object>;` and a final newline; the object is `{"items": [...]}`, at most 24 items, each exactly `{slot, experience, label}` with a slot 1..24 used once, an experience id and a label of 1..40 characters; with a Space (`preview --check --space`), each experience must be one of the Space's experiences |

**Known false positives (refused anyway at Basic, reviewer's note):** the JS words are matched in comments, strings
and HTML prose too ("Play fetch with the dog" is `SPC-27.network`; write it another way); a minified library that
mentions `XMLHttpRequest` or `WebAssembly` in dead code is refused (remove it or use a smaller one); an identifier
next to a non-ASCII letter (`éfetch`) is read as `fetch`; a JS string that starts with a scheme-like word (`"About:
…"`, `"Data: …"`, `"File: …"`) is read as that scheme; in the comment-free reading a string holding `//` or `/*` loses
its tail, so `new Worker("a//b.js")` reads as computed. **Known misses** (the runtime CSP is the guarantee): names built at run time
(`window["fe" + "tch"]`), URLs built at run time, the `Function` constructor reached through an object
(`x.constructor.constructor("code")`), markup a browser parses differently from the tokeniser.

## Serving

Normative for the app's scheme handler (app phase 20) and the preview: every file of a release is served with
`X-Content-Type-Options: nosniff` and the exact `Content-Type` of its extension (the `files[].type` table in
[Port notes](#port-notes); text types add `; charset=utf-8`), never a sniffed type, plus the player CSP
([space-sdk.md](space-sdk.md#the-player-csp)). A path outside the release manifest is 404; `hosted.json` is never
served. `SPC-09.type` at upload and this header at run time together decide which files can run as script or style
(security review 2026-12-20, H1).

### No frames

Beside the CSP (which allows no frame source), the device's player makes no frame element below its host page (app
`PlayerHost.noPeerScript` part 2 and `PlayerSchemeHandler.inertHTML`, review IS-3, 2026-12-27). A frame whose load is
refused keeps WebKit's initial empty document, which gets no player script, so its window would still hold the
constructors removed above. So: `createElement`/`createElementNS` of `iframe`, `frame`, `frameset`, `object` or
`embed` throws `NotSupportedError`, and so does markup holding such a tag set through `innerHTML`, `outerHTML`,
`insertAdjacentHTML`, `createContextualFragment`, `setHTMLUnsafe`, `parseHTMLUnsafe` or `execCommand("insertHTML")`;
`DOMParser` and XSLT results come back without them; `document.write`/`writeln` always throw; `window.open` returns
`null`. In the HTML files served, those tags get an `x` before their name (an unknown element that shows nothing),
and an HTML file starting with a UTF-16 byte order mark or holding a NUL byte is 404 (the upload check already refuses
both as `SPC-08.signature`). **The upload check does not refuse frame elements**: hosted-v1 is frozen and replayed by
the twin, and bundles live today may hold one. `hosted.frame_notes` prints a warning line instead (`validate`,
`bundle --hosted` on stderr, `preview` and `preview --check`, so the skill's `check.sh`); it is local only, not part
of `scan` and not a port contract. The preview does not copy this: a desktop browser makes the frame (the frame CSP
still loads nothing into it), and `preview` says so in one line.

## Plausibility (ranked and friend challenge)

Recomputing the score from the moves (D-27) stops a forged score, **not forged inputs**: the frame is the creator's
code on the person's device, and anyone can post moves no real game made. So, for an entry with profile `ranked` or
`friend_challenge` (security review 2026-12-20, M7):

- every `input` field of type `number` declares `min` and `max` (`SPC-10.scoring`); a move outside them is ignored
  (`range`), so "a 1 ms reaction" never reaches the score. Choose bounds a real player reaches (the reaction game
  uses 100..2000 ms);
- the plane passes the attempt's start time: `play(…, started=<RFC 3339 UTC>)` refuses the attempt (`window`) unless
  `started <= now <= started + 30 minutes` (`play.ATTEMPT_WINDOW_S` = 1800). For a hosted ranked or friend-challenge
  entry `started` is required (`env` without it); for any other experience it is checked when given;
- a move to a field the entry does not declare as an input is ignored (`not_input`), whatever its name:
  `/data/constructor`, `/data/__proto__`, `/data/toString` included. The plane looks fields up as own properties or in
  a `Map` (vector `hosted-reaction-proto-moves` in `play-v1.json`, for `space-play.ts`).

Rankings stay "For fun" (`scoring.label`, SPC-12): no prize and no money, because a determined cheater can still post
plausible moves.

## The experience entry

An experience.v1 manifest with template `browser_game`, `browser_tool` or `house` (FORMAT.md "Experience fields"):

- needs `hosted: {manifest: <release digest, 64 lowercase hex>, profile, level}` and has **no** `ui`, `steps`, `rules`,
  `today` or `dataset` (`SPC-04.kind`; the bundle draws itself). `data`, `formulas`, `content`, `services`, `ranked`,
  `scoring`, `media`, `links` stay. `hosted` on any other template is `SPC-04.kind`.
- `hosted.level` other than `basic` → `SBA-10.level`.
- `SPC-11.profile`: a `browser_tool` or `house` is `local`; `local` has no `ranked`, no `scoring`, no `attempts` or
  `rankings` service (zero gameplay requests); `ranked` needs `ranked: true` (and so `attempts` + `rankings`,
  `SPC-10.services`); `friend_challenge` needs the `attempts` service.
- `SPC-10.scoring`: profile `ranked` or `friend_challenge` needs `scoring`. The game posts moves
  `{"set": "/data/<id>", "value": v}`; the server replays them with `play.py` (= `space-play.ts`) and the scoring
  formula; JS never sends a score (D-27). The existing `SPC-12.ranked` rules then hold: the score formula reads only
  session input fields, formulas and `content`, and gives a whole number.
- An attempt of a hosted experience starts at step `null` (there are no steps); everything else in `play` is
  unchanged (vectors `hosted-reaction-*` in `play-v1.json`).
- `services`: `progress` needs no personal field here (the SDK saves the frame's own JSON); `vote` is allowed when
  `content.options` holds 2..6 unique options (strings or `{id, label}`, labels 1..80), which the SDK's
  `vote {option}` indexes (`SPC-10.services`).
- A Space's optional `house: <experience id>` names its one house; it must be in `experiences` (`SPC-24.house`).

**Entry ↔ release** (`hosted.entry_problems(entry, release, digest)`, `SPC-08.release`): `hosted.manifest` equals the
release digest; the template matches the bundle kind (`game` ↔ `browser_game`, `tool` ↔ `browser_tool`, `house` ↔
`house`); `hosted.profile` and `hosted.level` equal the bundle's. The plane checks this at publish (cloud phase 19);
`tests/test_hosted.py` checks the examples.

## CLI

```
python3 -m fidune_agents validate examples/hosted/reaction-game     # a folder with hosted.json: the scan
python3 -m fidune_agents bundle --hosted examples/hosted/reaction-game   # the release manifest, then the digest
```

## Vectors (`spec/vectors/hosted-v1.json`)

`{"format": "fidune.hosted-vectors.v1", "spec", "version": "hosted-v1", "limits", "cases": [{name, files, expect}],
"entries": [{name, entry, release, digest, expect}]}`. `files` is `{path: <standard base64>}` exactly as uploaded
(`hosted.json` included), or `{path: {"$repeat": <base64 chunk>, "times": n}}` for the decoded chunk repeated n times.
`expect.problems` is the sorted set of rule ids; when empty, `expect.digest` and `expect.manifest` are the release.
An experience draft (one `experience.json` and no `hosted.json`; spec/push.md "Experience drafts", 2026-12-24) has
its own file, `spec/vectors/experience-draft-v1.json`; this one stays frozen.
Adversarial cases include Unicode, `..%2f` and backslash paths, a BOM-prefixed page, a full-width `ｆetch` (a different
identifier: accepted), `fetch` and `"\x66etch"` escapes (refused), URLs inside comments (accepted) and behind the
short comment `<!-->` (refused), character references and tabs in a scheme, CSS escapes, minified one-liners, a
4 MiB + 1 byte file, 200 and 201 files, a 15 MiB house and the same files as a game.

`spec/vectors/hosted-link-v1.json` (same format, `"extends": "hosted-v1.json"`, 2027-01-02): cases added after
hosted-v1.json was frozen, with names not used there: `SPC-24.link` (a house's outside link, in any case or spacing),
the same link over `http:` (`SPC-08.remote`) and a relative link in a house (valid). A twin replays both files.

`spec/vectors/hosted-network-v1.json` (`fidune.hosted-network-vectors.v1`, CR-5): the same `files` and `expect`, plus
`stopped_by`, for 30 bundles whose `game.js` reaches the network through names built at run time, `Reflect.get`,
`globalThis[...]`, strings built from parts, WebRTC (a data channel, a fresh frame) and WebTransport. Most answers are
`[]`: they are misses on purpose, and `stopped_by` names the player layer that stops each one (`csp-connect-src`,
`csp-img-src`, `csp-script-src`, `rule-list`, `navigation`, `peer-removed`, `no-frames`: a bundle that makes a frame is
stopped by [No frames](#no-frames), not by the removed constructors). The twin must give the same answers; the
app's player tests probe the layers.

## hosted-v2: danger, not words (2027-01-01)

Rule set 2 of `scan(files, rules=2)`; vectors [`spec/vectors/hosted-v2.json`](vectors/hosted-v2.json) (same format,
`"version": "hosted-v2"`, plus `hints` and `calls` in each `expect`, and `entry_hints` cases). hosted-v1 above is
unchanged and stays the default; the server's rule set chooses (1 unless the server says 2). BRD-STU STD-96, SPC-56,
SPC-57, SPC-58, SPC-60.

**The rule:** each thing the check refuses is a danger or cannot work on the phone. A word alone refuses nothing.
`Result.hints` holds `[RULE] path: message` lines that pass (the digest is given); a rule that refuses a file gives
no hint on it too.

**The reading.** `js_reading(t)` reads JS once, left to right, and knows:
- strings, which end at their quote or at the line end;
- templates, where `${ … }` is code, nested to any depth;
- regular expression literals (`/` after punctuation or an expression keyword; otherwise it divides): their text
  counts as code, and a quote inside one opens no string;
- comments.

The rules read the **code view**: every comment and all string and template text blanked, with positions kept. Ports
follow it exactly. Known miss: a regular expression right after `)` (`if (x) /re/`) is read as a division.

| Rule | v2 refuses | v2 hint (passes) |
|---|---|---|
| `SPC-27.network` | in code: `WebSocket`, `EventSource`, `sendBeacon`, `RTCPeerConnection`, `WebTransport`, `navigator.connection` (no server to reach) | any network word in a comment or a text; `fetch` and `XMLHttpRequest` in code pass without a hint (a game reads its own files, SPC-56; the player needs `connect-src 'self' blob: data:`) |
| `SPC-27.eval` | in code: as v1 (`eval`, `Function(`, string timers, `document.write`, `WebAssembly`) | the words in a comment or a text |
| `SPC-27.storage` | nothing | `localStorage`, `sessionStorage`, `indexedDB`, `document.cookie` in code: "kept only while the game is open, until the player keeps it (SPC-59)"; in a comment or a text |
| `SPC-08.worker` | in code: `serviceWorker`, `importScripts`; a worker from a computed, data or remote URL | the words in a comment or a text |
| `SPC-08.remote` | HTML and CSS as v1; JS `import`/`export … from`, `import()` as v1; `fetch(…)` or `x.open(method, …)` whose URL literal is absolute | an address in a text anywhere, or a `file:`, `about:` or `fidune:` string |
| `SPC-09.inline` | as v1 in HTML; a `javascript:` / `vbscript:` string | a `data:` / `blob:` string that is not a media `data:` URL |
| `SPC-08.type` | `.svgz`, `.wasm` (Unity and Godot wait for STV-60), any other unlisted type | |
| `SPC-08.size` | more than 1,000 files; more than 30 MiB in all (a house 15 MiB); one file over 15 MiB; more than 15 MiB **before it starts**: the entry, what its tags load (`script src`, `link href`, `img`/`audio`/`video`/`source src`, `video poster`, `input src`), static relative imports of those scripts, CSS `url()`/`@import`, transitively; a named engine counts all its files | |
| `SPC-08.signature` | also `.glb` (`glTF` then version 2 little-endian), `.wav` (`RIFF….WAVE`), `.ogg` (`OggS`); `.svg` is text (strict UTF-8, no NUL) | |
| `SPC-60.svg` | an `.svg` with `<script`, `<foreignObject`, `<iframe`, `<embed`, `<object`, `<frame`, `<base`, `<link`, `<meta`, `<!DOCTYPE`, `<!ENTITY`, `<?xml-stylesheet`, `javascript:`, `vbscript:`, `data:text/`, `@import`, an `on…=` attribute, an `href`/`xlink:href` that is not `#…` or a relative `.png/.jpg/.jpeg/.gif/.webp`, a `url(…)` not `#…` (entities decoded first) | |
| `SPC-58.engine` | `hosted.json` `engines` naming an engine or version not in [`fidune_agents/engines.json`](../fidune_agents/engines.json); a file uploaded under `_engines/`; a static reference under `_engines/` that is not a file of a named engine | an uploaded file whose sha256 is a known engine file: "a known engine (not searched)", and no text rule reads it; a bare import of an engine's name (`"three"`) that `engines` does not name |
| `SPC-10.services` (entry) | | `entry_hints(entry, calls)`: an SDK call in code (`Result.calls`: `Fidune.x(` or a raw `op: "x"`) whose service (`start finish best challenge` attempts, `board` rankings, `save load` progress, `join checkin` checkin, `vote`, `share`) the entry does not declare |

**Types added:**

| Extension | Content-Type | Signature |
|---|---|---|
| `glb` | `model/gltf-binary` | `glTF`, then version 2 |
| `wav` | `audio/wav` | `RIFF` … `WAVE` |
| `ogg` | `audio/ogg` | `OggS` |
| `svg` | `image/svg+xml` | text; a picture only (`SPC-60.svg`) |

**Engines (SPC-58).** [`fidune_agents/engines.json`](../fidune_agents/engines.json) holds, for each engine: name,
version, licence, source, import map entries, and its files (path, sha256, bytes).

- **The set, checked once:** Three.js 0.170.0, Phaser 3.88.2 and PixiJS 8.6.6, all from npm. The files match byte for
  byte on jsdelivr and unpkg (2027-01-01).
- **Vendored:** [`fidune_agents/engines/`](../fidune_agents/engines), with the MIT licences. Each file is
  `<name>-<version>/files/<sha256>`, named by its hash so that no folder git leaves out (`build/`, `dist/`) holds it.
  This is the one copy the player serves.
- **Naming engines:** `engines` in `hosted.json` lists 1–4 different `name@version` strings. v1 refuses the field.
- **Loading a named engine:** the game imports it from `_engines/<name>-<version>/<path>`. It may instead use the
  bare name (`three`, `three/addons/…`) through the player's import map. The game does not carry the engine, and the
  release manifest keeps `engines`.

**The try (SPC-57), the creator's side.** `preview --try [--rules 2] [--seconds N]` opens the bundle in headless
Chrome. It runs under the preview's player CSP (the v2 CSP with `--rules 2`) and its mock host, with
`preview_probe.js` first in the entry. It prints:
- `TRY error` (an error or a failed promise at the start);
- `TRY dead_button` (a visible button that no click listener on it, or on an ancestor or the window, would hear);
- `REFUSED` (an SDK call the phone refuses, such as an undeclared service);
- `BLOCKED` (a CSP violation).

It exits 1 when it found any. The server cannot run it, because there is no browser there. It gives the same static
answers (SBA-06).

**Before a server checks with rule set 2 (the player, not this repo):**
- `connect-src 'self' blob: data:` (SPC-56);
- serving `_engines/` from one copy, with the import map entries (SPC-58);
- the four new Content-Types, files loaded side by side, a game kept after its first play, 30 MiB (SPC-60);
- storage kept (SPC-59), before the storage hint's words change.

## Port notes

- Read each file's bytes as **Latin-1** (one character per byte; JS `buffer.toString("latin1")`) and run every text
  pattern on that string: Python `re` on `bytes.decode("latin-1")` and JS `RegExp` **without** the `u` flag then see
  the same characters. Every pattern is ASCII, uses explicit classes (`[A-Za-z0-9_$]`, `[ \t\r\n\f]`), no `\w \s \d \b`
  and no `.`; case-insensitive flags only where the table says. Patterns are in `hosted.py` (`SECRET_PATTERNS`,
  `NETWORK`, `EVAL`, `STORAGE`, `SERVICE_WORKER`, `WORKER`, `IMPORT_FROM`, `IMPORT_CALL`, `JS_URL`, `JS_URL_OK`,
  `JS_SCHEME`, `JS_DATA_MEDIA`, `SDK_CALL`, `SDK_OP`, `CSS_URL`, `CSS_IMPORT`, `CSS_IMAGE_SET`); JS lookbehind
  `(?<!…)` is ES2018.
- **Case-insensitive matching is ASCII-only.** Python patterns with `re.I` also set `re.A` (a Unicode `re.I` lets
  U+212A KELVIN SIGN match `k`); JS `i` without `u` folds only ASCII here. The Latin-1 view holds no code point above
  U+00FF anyway (vector `m10-kelvin-is-not-k`).
- **JS is read twice** (review M1): as written, and with comments blanked (`js_blank_comments`: `/* … */` and `// …`
  up to, not including, CR or LF become one space; an unclosed `/*` drops the rest; a linear scan that does not know
  strings or regular expressions). Every JS rule except the two string rules (`JS_URL`, `JS_SCHEME`, which read only
  the as-written text: a comment cannot split a string) runs on both readings; a problem in either counts, once per
  rule. So `import/**/("//host")` and `Function/**/("…")` are caught.
- Before the JS patterns, one left-to-right pass where each backslash takes what follows it: `\uXXXX`, `\u{…}`
  (leading zeros dropped, then 1–6 hex digits) and `\xXX` that spell an ASCII character become that character (a
  non-ASCII one stays as written); `\b \t \n \v \f \r \0` become their control character; any other character
  after a backslash (except CR and LF) is itself (`"\/\/host"`, `"htt\ps:"`, `\\`). Before the CSS patterns, CSS
  escapes `\HHHHHH ` and `\c` do the same. In HTML attribute values, `&#N;`, `&#xH;` (leading zeros dropped, then
  ≤ 8 digits, the `;` optional, result < 0x80) and `&colon; &sol; &period; &Tab; &NewLine; &amp; &quot; &apos; &lt;
  &gt;` are decoded first.
- CSS is read twice: as written, and with every `/* … */` replaced by one space (a linear scan; an unclosed `/*` drops
  the rest). A problem in either reading counts, so `@import/**/"//host"` and a URL after `content: "/*"` are both
  caught. An `@import` of a `data:` URL is `SPC-09.inline`.
- A URL's kind: drop every tab, LF and CR, then leading characters `0x00..0x20`; `//` or `\\` (any mix) at the start
  is remote; a scheme `[A-Za-z][A-Za-z0-9+.-]*:` is `data`/`blob`, `javascript`/`vbscript` (`SPC-09.inline`) or
  remote; anything else is relative. A `data:` or `blob:` URL is fine only as media, the `(tag, attribute)` pairs in
  `hosted.DATA_OK` (`img src/srcset`, `source src/srcset`, `audio src`, `video src/poster`, `track src`, `input src`,
  SVG `image href/xlink:href`) and CSS `url()`; anywhere else (`script src`, `iframe src`, `link href`, `object
  data`, …) it is `SPC-09.inline`.
- Manifest bytes: a BOM is the bytes `EF BB BF` at the start, checked before decoding (not a decoded U+FEFF test).
- Manifest JSON: a duplicate key anywhere is `SPC-08.manifest` (a parser hook, not the last-wins default), keys
  compared **after** JSON unescaping (`"t\u0069tle"` and `"title"` are the same key; vector
  `m9-manifest-escaped-duplicate-key`). Every field and enum lookup is an own-key check (`Object.hasOwn`, a `Map` or a
  null-prototype object): `__proto__`, `constructor` and `toString` are unknown fields and `kind: "constructor"` is no
  kind (vectors `m9-manifest-*`). Use a parser that keeps `__proto__` as an own key. Lengths
  (`title` ≤ 60, `summary`) count Unicode code points, as JSON Schema does (JS: `[...s].length`, not `s.length`);
  a schema `pattern`'s final `$` means the end of the string (`schema.py` rewrites it to Python `\Z`; JS `$` without
  the `m` flag already means that), so `"basic\n"` fails `^basic$`.
  `SECRET_ASSIGN` is the one case-insensitive pattern (`i` flag in JS).
- HTML tokeniser (`hosted.tags`): `<!--` ends at `-->` or `--!>`, and `<!-->`, `<!--->` are whole comments; `<!…>`,
  `<?…>` and end tags are skipped to `>`; a start tag is `<` + an **ASCII** letter (`[A-Za-z]`: a non-ASCII byte
  never starts a tag, as in a browser; vector `m10-tag-name-non-ascii`), lowercase name, attributes as the HTML
  spec reads them (first of a repeated attribute wins); `script style textarea title xmp noembed noframes iframe
  noscript` hold raw text up to `</name` (case-insensitive), `plaintext` to the end. The JS rules also run over the
  whole text of every HTML file, so a tokeniser difference cannot hide a call.
- Order: manifest → paths and types → folder prefixes → sizes (stop here on any size problem) → per file in path
  order: secrets, then signature (a file failing its signature gets no further scan), then HTML / JS / CSS rules. The
  set of rule ids is what vectors compare; messages are free text.
- **Messages are printable ASCII** (review M5), escaped in one place at the end of `scan` (`hosted.printable`): each
  code point outside `0x20..0x7E` becomes `\xNN` (≤ 0xFF), `\uNNNN` (≤ 0xFFFF) or `\UNNNNNNNN`, lowercase hex, as
  Python's `repr` writes them. A bundle's bytes never reach a terminal, a log or the portal as control sequences or
  bidi overrides. The TS port escapes the same way, in one place.
- An upload is `{path: bytes}`. Anything else (a path that is not text, a value that is not bytes) is `SPC-08.path`,
  never an exception (review L2).
- The release manifest's `files[].type` comes from the extension: `html` text/html, `css` text/css, `js` `mjs`
  text/javascript, `json` application/json, `txt` text/plain, `png` image/png, `jpg` `jpeg` image/jpeg, `webp`
  image/webp, `gif` image/gif, `woff2` font/woff2, `m4a` audio/mp4, `mp3` audio/mpeg. There is no fallback type: a
  file of any other extension is `SPC-08.type` (so there is no digest), and the refused release manifest the checker
  returns for `preview --anyway` lists only files of these types.
