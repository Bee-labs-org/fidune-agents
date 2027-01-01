# `fidune-agents login`, `push`, `drafts`, `logout` (W4-05, 2026-12-20)

The command line way in for coding assistants and creators (BRD-STU SBA-08, SBA-04): a device code approved on the
owner's iPhone, then drafts uploaded through the same builder door, grants and limits as the Fidune connector. The
wire is the cloud's (`bee-app-009-fidune-cloud` `docs/api/builder-wire.md` v1.2, `space-wire.md` §10); this page is
what the client in this repo does with it. Code: [`fidune_agents/remote.py`](../fidune_agents/remote.py) (standard
library only; nothing else in the package imports it). Vectors: [`spec/vectors/push-v1.json`](vectors/push-v1.json).

## Where

`--env dev | alpha | local` picks a pinned base `B` (no `--url`: a phishing guard). Without `--env` a command uses
the env of the last login (credentials.json `default`, while that login is stored), else `alpha` (while only alpha
takes creators; `remote.DEFAULT_CREATOR_ENV`); an explicit `--env` always wins, and `push` prints it first
(`Uploading to: alpha (test)`). `dev` is the dev stack's public API; `alpha` (since 0.2.1, issue #665) is the alpha stack's public API,
`https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha`, the issuer and resource its door publishes at
`https://alpha.fidune.ai/v1/builder/.well-known/oauth-authorization-server` (the door names the execute-api host,
never the custom domain, so `B` is that host); a version without an address refuses it (exit 2); `local` is a plane on this
computer only, `FIDUNE_AGENTS_LOCAL_BASE=http://127.0.0.1:<port>[/<stage>]` (the cloud's `scripts/local-plane.ts`).
Issuer `I = B/v1/builder`, MCP endpoint and resource `R = I/mcp`. HTTPS with the default certificate checks; a
redirect is refused (no token or form goes to a second address); answers are read up to 4 MiB, with 30 s per socket
operation and 120 s for the whole request (connect, send and every read: a server that drips its answer is cut).
Any failure to get a whole answer (network, TLS, a dropped or short answer) is exit 2.

## login (RFC 8628)

1. `GET I/.well-known/oauth-authorization-server`: `issuer`, `token_endpoint`, `device_authorization_endpoint` and
   `revocation_endpoint` must be exactly `I`, `I/oauth/token`, `I/oauth/device_authorization`, `I/oauth/revoke`, and
   the device grant must be listed; else nothing is sent (exit 4).
2. `POST I/oauth/device_authorization` `client_id=fidune-agents`, `resource=R`, `scope=drafts`. The user code
   (`ABCD-EFGH`) is printed with "On your device: Fidune > Library > Spaces > Your Space > ... > Edit your Space >
   Connected builders > Approve a builder" (`remote.APPROVE_ROUTE`, one string), the client's name and host, "Only
   approve a code you started just now" and "works for 10 min; a new code appears if it runs out".
3. Poll `POST I/oauth/token` (`grant_type=urn:ietf:params:oauth:grant-type:device_code`, `device_code`,
   `client_id`, `resource`) every `interval` seconds (at most 60 s, also after slowing down); `slow_down` and an
   HTTP 429 (a gateway throttle) add 5 s; up to 3 transient failures in a row (no answer, or a 5xx without an OAuth
   error) are polled through, a 4th ends the login (exit 2 or 4); `access_denied` and anything else end the login
   (exit 3). A code that runs out (`expired_token`, or its `expires_in` passed) is replaced: a new device
   authorization and a new code are printed, `remote.MAX_NEW_CODES` (3) times; then the login ends (exit 3).
4. The refresh token is stored; the access token stays in memory. If it cannot be stored, the new refresh token is
   revoked at once (best effort: no grant is left that nobody holds) and the login exits 2. `list_space` names the
   Space the owner picked, and this env becomes the `default`. An earlier login for the same environment is revoked
   (its grant ends).

There is no browser flow, PKCE or loopback redirect here: the wire gives the built-in client `fidune-agents` the
device grant and refresh only, with no redirect URI (builder-wire §2, §4.1 refuses it at authorize).

## Tokens

- `<XDG_CONFIG_HOME or ~/.config>/fidune/credentials.json` (a relative `XDG_CONFIG_HOME` is ignored, as the XDG
  spec says), folder 0700, file 0600, written atomically (a temporary file created 0600, fsynced, renamed, then the
  folder fsynced; removing the last entry unlinks the file instead of rewriting it);
  `{"format": "fidune.credentials.v1", "envs": {<env>: {base, refresh_token, space, space_name}}}`. The refresh token
  only: never the access token, the device code or a password. It is read through one descriptor opened with
  `O_NOFOLLOW` (no link is followed), and that descriptor is checked with `fstat`: a plain file, not readable by
  others, owned by this user (else exit 2). Its `base` must be the environment's (else exit 3: log in again). Any
  IO failure on it is exit 2.
- Read-modify-write holds an exclusive `flock` on the sibling `credentials.json.lock` (0600); so does a whole
  refresh (read, token request, write), so two runs at once take turns and the second uses the token the first
  stored instead of replaying the spent one (a replay outside the grace revokes the grant). No lock on Windows.
- Every run refreshes first (refresh tokens rotate, builder-wire §3) and saves the new refresh token before it uses
  the access token. A refresh whose answer is lost (no answer, or a 5xx) is sent once more at once: within the
  wire's 30 s grace the same refresh token gets the same pair again. If the rotated token cannot be saved, the
  write is tried once more; failing that, the token is kept in memory for the rest of the run, the spent stored
  token is removed if possible (a later run presenting it after the grace would revoke the grant), and one line
  says `warning: could not save the login (...); this run continues, then run fidune-agents login again`.
- `invalid_grant` or `invalid_client` (revoked, expired, reused, client removed) deletes the stored login, only while
  it still holds the token this run sent, and exits 5 at once (SBA-04; `EXIT_AUTH_EXPIRED`, before 2026-12-28 it
  was 3). When another run has already stored a newer token, the stored login is kept and the exit is 3 (run again).
  A 401 from the MCP endpoint refreshes once and retries once.
- Tokens are checked against their shapes (`fba_`/`fbr_`/`fbd_` + 43 base64url) before use, sent only in a form body
  or the `Authorization` header, never in a URL, argv, a log line or the terminal.

## push

`push <folder>` is the one command (`fidune_agents/push_flow.py`, 2026-12-28). It prints `Step n of 4` lines:

- **1, find.** The folder itself, or else each direct subfolder (a starter kit: `bundle/` with `hosted.json` next to
  `entry/`), is a candidate when it holds `hosted.json` (named by its `kind`: game, tool or house) or an
  `experience.json` whose `template` is one of the eleven (a `browser_game` / `browser_tool` / `house`
  experience.json is a hosted entry, never an upload of its own). One candidate is taken. Two or more: on a
  terminal it lists them and asks which (a number); otherwise exit 2 naming them; `--as template|hosted|house`
  picks without asking. None: exit 2 (an `agent.json` folder is pointed to the portal). Nothing is sent.
- **2, check** (point 1 below). A failure prints each `[rule]` line with `how to fix: <doc link> (look for <rule>)`,
  the document that explains it: `spec/hosted.md` for `SPC-08`, `SPC-09`, `SPC-24` and `SPC-27`, `spec/push.md` for
  `SBA-10.experience`, `spec/FORMAT.md` for the rest (and for `SPC-10`/`11`/`12` and `SBA-10.level` when the upload
  is a template experience; `spec/hosted.md` for a bundle). A test keeps every rule id the checks can emit present
  in the document it links to. The server's `failed` lines (point 4) get the same links.
- **3, bundle:** files, size and the digest the server must give back.
- **4, upload** (points 2 to 5), with the stored login. Not signed in: on a terminal (stdin and stdout), the login
  above runs here, after the local checks, and the upload goes on; with `--no-login` or without a terminal, exit 3
  with the `login` line to run. A stored login that no longer works: exit 5.
- **Then:** `Done. Draft '<title>' is in your Space. Nothing was published.` and `In Fidune: <remote.DRAFTS_ROUTE> >
  '<title>' > Preview > Publish`; when `list_space` lists a live experience of the same kind and title (the Space
  names a published one by its Space id, not the manifest's id), `Publishing will update '<title>'`.

The chosen candidate decides what is read: a template experience sends only `experience.json` even when the folder
also holds `hosted.json` (`remote.upload_plan(folder, template=True)`), and the plan checked in step 2 is the plan
uploaded in step 4. `validate`, `preview` and `bundle --hosted` stay as separate, optional commands.

1. Locally, before any file is sent: the folder must hold `hosted.json` (games, tools, houses) or, for a personal
   Space, `experience.json` (a template experience, "Experience drafts" below; agent packages and a creator package
   Space's experiences go through the portal). `--note` is at most 200 characters without control characters
   (hosted_begin's rule) and `--resume` names a draft id: else exit 2, before any request. For a hosted bundle, when
   signed in, the CLI then asks the plane its rule set: `tools/call list_space` `rules` (1 or 2, the plane's
   `HostedRules`). Not signed in, no `rules` in the answer (an older plane), another value, or a failed call: 1. An
   approval that expired or was revoked stops the push (exit 5) as the upload would. A template experience asks
   nothing (checked alike under both). The folder is read once (`hosted.read_dir`), and `hosted.scan` with that rule
   set (plus `place.js` for a Fidune house template) must pass: else exit 1 with the problems, no file sent. Under
   rule set 2 the digest expected is the release manifest's with `rules: 2`, which the plane signs into it
   (space-wire v1.118 §10.14). Signed in during the push (a terminal), the CLI asks again and, when the answer
   differs, checks again before step 2. The bytes uploaded are the bytes checked. (`list_space` `rules` is asked of
   the cloud's builder-wire; until a plane sends it, every plane reads as 1, which is today's `HostedRules` default.)
2. `tools/call upload_draft {files: declare, note?}`: `declare` is every file, `hosted.json` included, as
   `{path, sha, bytes}`, sorted by path bytewise. The answer names the `draft` and the paths the server `need`s
   (files it already holds by sha are not sent again).
3. For the needed files, continue calls `{draft, files: [{path, b64, part, parts}]}`: each file cut at
   `PART = 753664` bytes (`parts = max(1, ceil(bytes / PART))`, every part but the last exactly `PART`, at most 8),
   packed in path then part order so one call carries at most `CALL_RAW` raw bytes and 200 entries. `CALL_RAW =
   min(PART, cap)`, where `cap = (3 * (1 MiB - envelope - 200 * entry) - 8 * 200) / 4` (floored) is computed from
   the worst case: the envelope with a 64-character draft id and a 13-digit request id, 200 entries each with a
   160-character path (paths are ASCII, no JSON escaping) and two base64 padding characters (`b64(n) <= (4n + 8) /
   3`). Today `cap = 755540 >= PART`, so `CALL_RAW = PART` (the vectors' `call_raw_bytes`) and every body stays
   <= 1 MiB (a test encodes that worst case). Up to three rounds while the server still names needed files.
4. When nothing is needed the server checks the draft: `failed` prints the server's `[rule] path` lines (exit 1);
   `ready` must carry the digest of step 1's check (else exit 4: do not publish). `--submit` then calls
   `submit_draft` (the owner's list shows it as ready for review; still not a publish). The last line says to open
   Fidune on the iPhone to preview and publish.
5. `--space <id>` refuses (exit 3) unless the login is for that Space (a grant is one Space, SBA-04).

### Experience drafts (SBA-10, builder-wire v1.5, 2026-12-24)

A personal Space's owner may also draft a **template experience**: a folder whose `experience.json` is a
`fidune.experience.v1` manifest of kind `experience` with one of the eleven templates (`daily_challenge`,
`calculator`, `quiz`, `tracker`, `chart`, `routine`, `planner`, `lesson`, `poll`, `media_collection`, `workbook`)
and no `hosted.json`. Only `experience.json` is read and sent (other files in the folder are ignored); it travels the
same draft, check, preview and owner-publishes path as a hosted bundle (`upload_draft`, `check_bundle`, `push`).

`hosted.scan` (and the server's `hosted-check.ts scan`) take this branch when the upload is exactly one file,
`experience.json`, and there is no `hosted.json` (any other file next to it is the hosted `SPC-08.manifest` problem).
Checks in this order; the first failing one of 1 to 3 ends the scan:

1. `[bundle.size] experience.json: <n> bytes; at most 65536`.
2. `[SPK-02.schema] experience.json: …`: strict UTF-8 (no BOM) JSON whose top level is an object.
3. `[SBA-10.experience] experience.json: only an experience from one of the eleven templates uploads as a draft`:
   `format` is `fidune.experience.v1`, `kind` is `experience` and `template` is one of the eleven.
4. `[SBA-10.experience] experience.json: Fidune media (provider 'fidune') is not available in a personal Space`:
   any object anywhere in the manifest with `"provider": "fidune"`.
5. The experience rules (`experience.build_experience`, the validator's rule ids, each line naming
   `experience.json`). The server stops at the first refusal; the CLI lists every one: compare rule ids, not counts.
6. `[SPC-08.secret] experience.json: looks like a secret (…)` (the hosted secret patterns over the Latin-1 view).

When nothing fails, the release manifest is (canonical JSON as for hosted, `hosted.canonical`):
`{"age": <band>, "entry": "experience.json", "files": [{"bytes", "path": "experience.json", "sha256", "type":
"application/json"}], "format": "fidune.hosted.v1", "kind": "experience", "level": "basic", "profile": "local",
"sdk": "1", "title": <the manifest's name>}`, and the digest is its sha256. `age` is the content band (SPC-19), from the
template and the content (`hosted.experience_age`, the cloud's `experienceAge`): **17** when the experience shows
outside content or names an audience above 18 (the `media_collection` template; a non-empty `media` or `links`; a
`creator.url`; `audience.min_age` above 18, the platform's own minimum), since outside content is content no review saw (App Store "unrestricted web access"
is 16+, which rounds up to Fidune's 17 band); otherwise **4** (calculator, poll, tracker, quiz and the other templates
carry only the creator's own text, which review checks like any label). At 17 the owner confirms "for adults" at
publish. The
server signs it as any release; the owner previews it from Drafts on the iPhone and publishes it into the Space
(`<space>.h<n>`). Locally, `preview <folder>` serves a template experience (`fidune_agents/experience_preview.py`):
the same two origins and player CSP as a hosted bundle; the frame page draws each step's components generically,
the preview server plays every move with the reference player (`play.play`, host page `POST /__play`), and the Space
services go as SDK messages to the hosted preview's mock host (`preview_mock.js`), so refusals print with their rule.
It is close to the app's behaviour, not its look. `preview --check` runs the same checks as `push`.
Only a user Space (`u:` owner) publishes one; on a creator package Space the server fails the draft with
`SBA-10.experience` (a package Space's experiences are submitted in the portal). Showcase links and the rest of the
personal Space are not drafts: the owner edits them in the app (`rules/personal-space.md`).

### A stopped upload: `--resume <draft>`

When the upload stops after the draft exists (no answer, a refusal, Ctrl-C), the error keeps its exit code and adds
the draft id and `fidune-agents push <folder> --resume <draft>`: the draft stays open and counts toward the
open-draft limit (builder-wire §7.4). The builder door never deletes (SBA-03): the owner discards a draft in Fidune
on the iPhone, else it is deleted after 30 days. `push` without `--resume` still starts a new draft (files the server
holds by sha are not sent again).

`push <folder> --resume <draft>` (builder-wire v1.2: `get_review_status` answers `need`; v1.4: per part):

1. The same local checks and plan as a new push (step 1); `--note` is refused (exit 2: a continue call carries no
   note). The folder must be the one the draft was pushed from: the begin call declared its files.
2. `tools/call get_review_status {draft, parts: true}`; the answer must name the same draft. By `state`:
   - `open` with `need`: continue calls (step 3) for what is needed only, up to three rounds. With `parts: true`
     (builder-wire v1.4, W5 phase 22) an entry is `path` (every part of the file) or `path#<n>` (one 0-based part,
     decimal without leading zeros: the door lists the parts it does not hold of a partly held file, always with
     the last part, which assembles it); a bare path and parts of the same file mean the whole file; duplicates are
     dropped; parts go in path (bytes) then part order with the same packing. Before anything is sent the whole
     list is checked: a path the folder does not declare, or a part outside `0 <= n < parts`, is exit 4 ("the
     server asked for a part that does not exist"). A v1.3 door refuses `parts` as bad arguments (JSON-RPC
     `-32602`, which does nothing): the CLI asks again without it and, for the rest of the run, sends whole files
     (every part of a needed file again; the server keeps the last copy of each part). A `-32602` after the door
     took `parts` is a refusal (exit 4). A new push sends `parts: true` on every `upload_draft` call too.
   - `open` with nothing needed (the same bytes arrived through another draft, or the call that would have run the
     check stopped): one continue call with the smallest one-part file, which the server already holds, so it
     writes nothing and runs the check.
   - `checking`: exit 4, see `drafts <draft>` later. `discarded`: exit 4, push again for a new draft; nothing sent.
   - `ready`, `submitted`, `published`, `failed`: nothing is uploaded; on to step 4.
3. Any continue call that reaches a draft no longer open (made whole by files of the same bytes before the client's
   last packed call) writes nothing and answers the draft as it is; one that reaches a draft discarded meanwhile is
   the tool error `draft_state` (exit 4). A draft another login began is `not_yours` (exit 4): a new `login` is a new
   grant, so resume with the login that started the draft.
4. As step 4 of a new push: `failed` prints the server's problems (exit 1); a checked draft (`ready`, `submitted` or
   `published`) must carry this folder's `hosted.scan` digest (under the plane's rule set, step 1), else exit 4 (the folder changed since the draft began,
   or the server checks another format version: do not publish), before `--submit` calls `submit_draft` (not for a
   `published` draft). `drafts <draft>` also prints the `--resume` line for an open draft that still needs files.

### Limits (builder-wire §7.1, checked against the cloud's `builder-hosted.ts` and `mcp.ts`)

| Limit | Wire | Here |
|---|---|---|
| part | 753664 raw bytes, every part but the last exactly that | `remote.PART` |
| parts | `max(1, ceil(bytes / 753664))`, at most 8 per file | `remote.MAX_PARTS` (a file is at most 4 MiB = 6 parts, `hosted.MAX_FILE`) |
| files | at most 201, `hosted.json` included (`files` maxItems) | `remote.MAX_FILES` = `hosted.MAX_FILES + 1` |
| entries per continue call | at most 201 (`files` maxItems) | `remote.MAX_CALL_FILES` = 200, and `CALL_RAW` = one part of raw bytes |
| note | at most 200 characters, no control characters | `remote.MAX_NOTE` |
| request body | 1 MiB | `call_raw_cap` (step 3) |

MCP: modern era `2026-07-28` (`MCP-Protocol-Version`, `Mcp-Method: tools/call`, `Mcp-Name: <tool>`, and the same
version in `params._meta["io.modelcontextprotocol/protocolVersion"]`), JSON answers only. An answer must carry the
request's JSON-RPC `id` (an error may carry `null`), else exit 4. A 502, 503 or 504 (the gateway's busy answers,
builder-wire §10.1) is tried once more after 1 s; a retried begin may leave one extra open draft. A tool refusal
(`isError`, `structuredContent.err`) exits 4 naming the code (`paused` with its time, `limit_reached`,
`space_unavailable`, …); HTTP 429 exits 4 with the wait.

## drafts, logout

- `drafts` lists the Space (`list_space`: id, name, live hosted experiences, drafts with state, way, time, digest);
  `drafts <draft>` shows `get_review_status` (state, digest, problems, review notes). Server text is shown without
  control or bidi characters.
- `logout` revokes the refresh token at `I/oauth/revoke` (RFC 7009; it ends the whole grant) and deletes the stored
  login whatever the answer; when the server cannot be told it prints a warning to revoke on the iPhone (Space >
  Connected builders) and still exits 0: this computer holds no token any more, which is what `logout` promises
  locally.

## Exit codes

`0` ok, `1` checks failed (local or the server's), `2` usage or IO (no network, bad folder, unsafe credentials file,
no choice made between two candidates), `3` auth (not logged in here, a login code declined or expired, another
Space than `--space`, a token another run spent at the same moment: run `login` or run again), `4` the server
refused, `5` the stored login expired or was revoked (the token endpoint answers `invalid_grant` / `invalid_client`
for the stored token, or a tool call is 401 again with a fresh access token; the stored login is deleted: run `login`
again; added 2026-12-28, before it these were `3`). Nothing ends in a
traceback or in `1` by accident: an unexpected IO error is `2`, any other unexpected error `4`, named by its type
only (no text that could hold a token).

## Vectors (`push-v1.json`, `push-v2.json`)

`{"format": "fidune.push-vectors.v1", "part", "max_parts", "call_raw_bytes", "call_files", "cases": [{name, files,
expect: {declare, parts, calls, digest}}]}` (`tools/push_vectors.py`): what the CLI declares, how it cuts and
packs the parts, and the digest. A twin (the builder door's hosted adapter, the portal's `hosted-upload.js`) given the
same files must declare the same list and reach the same digest (SBA-08). Frozen at tag `push-v1`.

`experience-draft-v1.json` (`fidune.experience-draft-vectors.v1`, builder-wire v1.5, 2026-12-24,
`tools/experience_draft_vectors.py`): `cases` give one `experience.json` (and no `hosted.json`) to the scan
and expect its rule ids, or the experience release manifest and digest; `push` is what the CLI declares, cuts and
sends for the quiz starter, in push-v1's shape. The cloud's `hosted-check.ts` and builder door replay both.

`push-v2.json` (`fidune.push-vectors.v2`, builder-wire v1.4 per-part `need`, `push_vectors.doc_v2`): `sets` of files
(each with its `declare`, part counts and digest; `same_as` names a push-v1 case with the same files and digest), and
`cases` of two kinds. `need`: a server `need` -> the continue calls `push --resume` sends, or the refusal `malformed`,
`undeclared` or `no_part` (nothing sent). `server`: a draft whose store holds `held` files whole and `held_parts`
(`[part, age_hours]`; a mark older than `held_hours` = 23 is not held) -> the door's `need` with `parts: true` and
without (`need_v13`). The cloud's builder door replays the `server` cases; `tests/test_push_v2.py` replays both on
the CLI and the fake door, and resumes every `server` draft to the set's digest.
