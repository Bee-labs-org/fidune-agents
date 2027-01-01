# Hosted bundles: browser games, browser tools and the house scene (`fidune.hosted.v1`)

A hosted bundle is a finished set of static web files the Fidune player runs in a sandboxed frame on the iPhone: a
**game**, a **tool** or a **house** scene. No build step, package install or script runs on Fidune's servers; the
files are uploaded as they are. The full format is `spec/hosted.md` in `fidune-agents` (tag `hosted-v1`); the server
runs the same checks with the same rule ids (SBA-02, SBA-06), so a bundle that passes `scripts/check.sh` should pass
upload too, and one that fails names the same rule in both places.

## Layout

```
hosted.json      the manifest you write (never `files`: the checker computes it)
index.html       the entry page
fidune-space.js  the SDK, copied unchanged from sdk/fidune-space.js (rules/sdk.md)
…                scripts, styles, images, fonts, sounds, data
```

`hosted.json` (at most 16 KiB, UTF-8 JSON, no duplicate key):

| Field | Values |
|---|---|
| `format` | `fidune.hosted.v1` |
| `kind` | `game`, `tool` or `house` |
| `entry` | the HTML file the player opens, normally `index.html` |
| `level` | `basic` (the only level today; anything else is `SBA-10.level`) |
| `profile` | `local`, `ranked` or `friend_challenge` (`SPC-11.profile`: a tool and a house are always `local`) |
| `age` | `4`, `9`, `12` or `17`: the content's age band (rules/age-and-safety.md) |
| `title` | 1..60 characters, no control or bidi override characters |
| `sdk` | `"1"` |
| `perf` | house only, optional: `{fps_min 15..120, memory_mb 8..256}` |

## Limits (D-23 defaults)

- At most 200 files besides `hosted.json`; each file at most 4 MiB; at most 10 MiB in all (a house 15 MiB).
- File types (lowercase extensions only): `html css js mjs json txt png jpg jpeg webp gif woff2 m4a mp3`. **No SVG
  and no WebAssembly** at Basic (SVG can carry script; WASM is opaque code), and no inline `<svg>` or `<math>`.
- Paths: `A-Z a-z 0-9 . _ - /`, at most 160 characters and 8 segments, no segment starting with `.`, no two paths
  equal ignoring case, no symbolic links.

## What the checker refuses (rule ids)

| Rule | Refused |
|---|---|
| `SPC-08.manifest` | `hosted.json` missing, unreadable or invalid, or holding `files` |
| `SBA-10.level` | a level other than `basic` |
| `SPC-11.profile` | a tool or a house that is not `local` |
| `SPC-08.path` | a bad path, a hidden file (`.env`, a dot folder), a symbolic link, two paths equal ignoring case |
| `SPC-08.type` | a file type outside the list above (SVG, WASM) |
| `SPC-08.size` | over the file count or size limits (no content rule runs then) |
| `SPC-08.entry` | the entry file missing; a `<meta http-equiv="Content-Security-Policy">` anywhere (the player sets it) |
| `SPC-08.signature` | an image, font or sound whose first bytes are not its type; a text file that is not UTF-8 |
| `SPC-08.secret` | anything that looks like a key or token (AWS ids, private keys, JWTs, `sk-…`, `ghp_…`, `key = "<long random>"`) |
| `SPC-08.remote` | any URL that is not relative, `data:` or `blob:` in HTML, CSS or JS (scripts, styles, images, imports, `@import`, `url()`); `<meta http-equiv=refresh>`. The one exception is an outside link `<a href="https://…" rel="noopener">`, which Fidune opens in the system browser after asking (games and tools only; a house may not: `SPC-24.link`) |
| `SPC-08.worker` | `serviceWorker`, `importScripts`, a `Worker` whose URL is not a relative file |
| `SPC-09.inline` | an inline `<script>` with code, an `on…=` attribute, `javascript:` URLs, `srcdoc`, inline `<svg>`/`<math>`, a `data:`/`blob:` string in JS other than the bundle's own media types |
| `SPC-09.type` | a file loaded as code that is not of that type (`<script src="x.txt">`, a stylesheet that is not `.css`) |
| `SPC-27.network` | the words `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, `RTCPeerConnection`, `WebTransport`, `navigator.connection` (also in comments and prose: write "Play catch", not "Play fetch") |
| `SPC-27.eval` | `eval`, `Function(…)`, `setTimeout`/`setInterval` with a string, `document.write`, `WebAssembly` |
| `SPC-27.storage` | `localStorage`, `sessionStorage`, `indexedDB`, `document.cookie` (save progress with `Fidune.save`) |
| `SPC-24.secure_input` | house only: password fields, credential or card `autocomplete`, `<form action>` |
| `SPC-24.sdk` | house only: an SDK call other than `Fidune.ready` and `Fidune.openExperience` (`on`/`off` listen) |
| `SPC-24.place` | a Fidune house template's `place.js` (rules/house.md) |
| `SPC-24.link` | house only: an outside link `<a href="https://…" rel="noopener">` (a tap in a house would open nothing; outside links are for games and tools) |

The checker is an early refusal, not the sandbox: the player's content security policy (`connect-src 'none'`, no
inline script, no WebAssembly) is the real boundary. Never try to get round a rule (building a banned name at run
time, hiding a URL): the bundle would do nothing on the iPhone and review would refuse it.

**No frames.** The player makes no `iframe`, `frame`, `frameset`, `object` or `embed`. The checker does not refuse
them (`bundle --hosted` and `scripts/check.sh` print a `note` line), but on the device such a tag in your HTML shows
nothing, and making one from script (`createElement("iframe")`, `innerHTML = "<iframe…"`) throws `NotSupportedError`;
`document.write` and `window.open` do nothing useful either. To show another site, use an outside link
`<a href="https://…" rel="noopener">` in a game or tool; a house can only open the Space's own experiences
(`Fidune.openExperience`).

## How to write one

1. Copy a starter kit: `starters/reaction-game` (ranked game), `starters/quiz-game` (friend challenge),
   `starters/tip-calculator` (tool), `starters/room-house` (house). Each has `bundle/` (the files) and `entry/`
   (the experience entry that lists it in a Space).
2. Keep every file local: copy fonts, images and sounds into the bundle; no CDN, no analytics, no ads, no login.
3. Plain modern JavaScript (`<script src="…" type="module">` or classic scripts); no framework that needs a build step
   or carries `XMLHttpRequest`/`WebAssembly` in its code. Small hand-written code passes the checker most easily.
   No frame elements (`iframe`, `object`, `embed`; see "No frames" above): one page, or an outside link.
4. After any change, run `python3 -m fidune_agents bundle --hosted <bundle>`; it prints the release digest. Put that
   digest in the entry's `hosted.manifest` (else `SPC-08.release`).
5. Run `scripts/check.sh <kit>` and fix every line until `CHECKS PASSED`.

## Resuming an upload

If `fidune-agents push` stops after the draft exists, run the `fidune-agents push <bundle> --resume <draft>` line it
prints, from the same folder: only the files, or parts of files, the server still needs are sent, then the same digest
check. Never resume from a changed folder; push again for a new draft instead.

See also rules/sdk.md (what the bundle may ask Fidune), rules/house.md, rules/accessibility.md and
rules/experiences.md (the entry).
