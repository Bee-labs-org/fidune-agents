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
(`validate`, `preview`) and on the server (SBA-02, SBA-06). It is **not** the sandbox: the player's CSP, its content
rule list and the frame's missing network stop network at run time (app phase 20, [space-sdk.md](space-sdk.md#the-player-csp)).
Obfuscated code (`window["fe" + "tch"]`) beats any scan; the scan never claims a bundle has no network.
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
| `SPC-08.path` | a path that is not 1..160 of `A-Z a-z 0-9 . _ - /`; an empty segment (leading `/`, `//`, trailing `/`); a segment starting with `.` (`..`, `.env`, `.git/`, `.DS_Store`); more than 8 segments; two paths equal ignoring case (including `hosted.json`); a symbolic link |
| `SPC-08.type` | an extension outside `html css js mjs json txt png jpg jpeg webp gif woff2 m4a mp3` (lowercase); **SVG and WASM are refused at Basic** (SVG carries script; WASM is opaque code, SPC-31 mining watch) |
| `SPC-08.size` | more than 200 files (besides `hosted.json`); more than 10 MiB in all (a house 15 MiB); one file over 4 MiB. When any size rule fails, no content rule runs |
| `SPC-08.entry` | `entry` not in the bundle; a `<meta http-equiv="Content-Security-Policy…">` in **any** HTML file (the player sets the policy) |
| `SPC-08.signature` | a binary file whose first bytes do not match its extension (PNG `89 50 4E 47 0D 0A 1A 0A`; JPEG `FF D8 FF`; GIF `GIF87a`/`GIF89a`; WebP `RIFF????WEBP`; woff2 `wOF2`; MP3 `ID3` or an MPEG frame sync `FF Ex`; M4A `ftyp` at byte 4); a text file (`html css js mjs json txt`) that is not strict UTF-8 or holds NUL (a UTF-8 BOM is fine) |
| `SPC-08.secret` | in any file, binary ones too, and in `hosted.json`: AWS key ids `AKIA`/`ASIA` + 16; `-----BEGIN … PRIVATE KEY-----`; a JWT `eyJ….….…`; `sk-` + 20, `sk_live_`/`rk_live_` + 16, `ghp_`/`gho_`/`ghu_`/`ghs_`/`ghr_` + 36, `xoxb-`/`xoxp-`/`xoxa-`/`xoxs-` + 10; a value of 40+ base64 characters right after a name containing `key`, `secret` or `token` and `:` or `=`, when it has ≥ 16 distinct characters, a digit, a lowercase and an uppercase letter (an integer test, no entropy float) |
| `SPC-08.remote` | HTML: a URL attribute (`src href poster action formaction data background manifest xlink:href cite longdesc codebase archive icon lowsrc dynsrc profile ping srcset imagesrcset`) or a `style` attribute / `<style>` URL that is not relative, `data:` or `blob:` (an outside link `<a href=… rel=…>` is allowed); `<meta http-equiv=refresh>`. CSS: `url()`, `@import "…"`, `image-set("…")` that is not relative/`data:`/`blob:`. JS: `import … from "<url>"`, `import "<url>"`, `export … from "<url>"`; `import(…)` of a computed or non-relative specifier; a string that starts with an absolute URL (`"https:`, `'wss:`, `` `//host``), except the W3C namespace names `http://www.w3.org/2000/svg` (and XHTML, MathML, XLink, XML, XMLNS) |
| `SPC-08.worker` | `serviceWorker`, `importScripts`; `new Worker(…)`/`SharedWorker(…)` whose URL is not a relative string literal (or `new URL("<relative>", …)`) |
| `SPC-09.inline` | an inline `<script>` with content whose `type` runs (none, `module`, `importmap`, `speculationrules`, any JavaScript MIME type; `application/json` and other data types are fine); an `on…=` attribute; a `javascript:`/`vbscript:` URL; `srcdoc`. The player's CSP (`script-src 'self'`) would block them anyway: the rule tells the creator why the page does nothing |
| `SPC-27.network` | JS (and the whole text of every HTML file): the name `fetch`; `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, `RTCPeerConnection`, `WebTransport`; `navigator.connection` |
| `SPC-27.eval` | `eval`; `Function(` (with or without `new`); `setTimeout`/`setInterval` with a string; `document.write`/`writeln` |
| `SPC-27.storage` | `indexedDB`/`IndexedDB`, `localStorage`, `sessionStorage`, `document.cookie` (the player's store is not persistent anyway; progress goes through the SDK's `save`) |
| `SPC-24.secure_input` | house only: `<input type=password>`; `autocomplete` naming `username`, `current-password`, `new-password`, `one-time-code`, `cc-*` or `webauthn`; `<form action>` (a house has no login, payment or consent screen) |
| `SPC-24.sdk` | house only: an SDK call other than `Fidune.ready`/`Fidune.openExperience` (`Fidune.on`/`off` listen), or a raw message `op` other than `ready`/`open_experience` |

**Known false positives (refused anyway at Basic, reviewer's note):** the JS words are matched in comments, strings
and HTML prose too ("Play fetch with the dog" is `SPC-27.network`; write it another way); a minified library that
mentions `XMLHttpRequest` in dead code is refused (remove it or use a smaller one); an identifier next to a non-ASCII
letter (`éfetch`) is read as `fetch`. **Known misses** (the runtime CSP is the guarantee): names built at run time
(`window["fe" + "tch"]`), URLs built at run time, the `Function` constructor reached through an object
(`x.constructor.constructor("code")`), markup a browser parses differently from the tokeniser.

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
Adversarial cases include Unicode, `..%2f` and backslash paths, a BOM-prefixed page, a full-width `ｆetch` (a different
identifier: accepted), `fetch` and `"\x66etch"` escapes (refused), URLs inside comments (accepted) and behind the
short comment `<!-->` (refused), character references and tabs in a scheme, CSS escapes, minified one-liners, a
4 MiB + 1 byte file, 200 and 201 files, a 15 MiB house and the same files as a game.

## Port notes

- Read each file's bytes as **Latin-1** (one character per byte; JS `buffer.toString("latin1")`) and run every text
  pattern on that string: Python `re` on `bytes.decode("latin-1")` and JS `RegExp` **without** the `u` flag then see
  the same characters. Every pattern is ASCII, uses explicit classes (`[A-Za-z0-9_$]`, `[ \t\r\n\f]`), no `\w \s \d \b`
  and no `.`; case-insensitive flags only where the table says. Patterns are in `hosted.py` (`SECRET_PATTERNS`,
  `NETWORK`, `EVAL`, `STORAGE`, `SERVICE_WORKER`, `WORKER`, `IMPORT_FROM`, `IMPORT_CALL`, `JS_URL`, `JS_URL_OK`,
  `SDK_CALL`, `SDK_OP`, `CSS_URL`, `CSS_IMPORT`, `CSS_IMAGE_SET`); JS lookbehind `(?<!…)` is ES2018.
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
- Manifest JSON: a duplicate key anywhere is `SPC-08.manifest` (a parser hook, not the last-wins default). Lengths
  (`title` ≤ 60, `summary`) count Unicode code points, as JSON Schema does (JS: `[...s].length`, not `s.length`);
  a schema `pattern`'s final `$` means the end of the string (`schema.py` rewrites it to Python `\Z`; JS `$` without
  the `m` flag already means that), so `"basic\n"` fails `^basic$`.
  `SECRET_ASSIGN` is the one case-insensitive pattern (`i` flag in JS).
- HTML tokeniser (`hosted.tags`): `<!--` ends at `-->` or `--!>`, and `<!-->`, `<!--->` are whole comments; `<!…>`,
  `<?…>` and end tags are skipped to `>`; a start tag is `<` + a letter, lowercase name, attributes as the HTML
  spec reads them (first of a repeated attribute wins); `script style textarea title xmp noembed noframes iframe
  noscript` hold raw text up to `</name` (case-insensitive), `plaintext` to the end. The JS rules also run over the
  whole text of every HTML file, so a tokeniser difference cannot hide a call.
- Order: manifest → paths and types → sizes (stop here on any size problem) → per file in path order: secrets, then
  signature (a file failing its signature gets no further scan), then HTML / JS / CSS rules. The set of rule ids is
  what vectors compare; messages are free text.
- The release manifest's `files[].type` comes from the extension: `html` text/html, `css` text/css, `js` `mjs`
  text/javascript, `json` application/json, `txt` text/plain, `png` image/png, `jpg` `jpeg` image/jpeg, `webp`
  image/webp, `gif` image/gif, `woff2` font/woff2, `m4a` audio/mp4, `mp3` audio/mpeg.
