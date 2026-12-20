# `fidune-agents login`, `push`, `drafts`, `logout` (W4-05, 2026-12-20)

The command line way in for coding assistants and creators (BRD-STU SBA-08, SBA-04): a device code approved on the
owner's iPhone, then drafts uploaded through the same builder door, grants and limits as the Fidune connector. The
wire is the cloud's (`bee-app-009-fidune-cloud` `docs/api/builder-wire.md` v1.1, `space-wire.md` §10); this page is
what the client in this repo does with it. Code: [`fidune_agents/remote.py`](../fidune_agents/remote.py) (standard
library only; nothing else in the package imports it). Vectors: [`spec/vectors/push-v1.json`](vectors/push-v1.json).

## Where

`--env dev | alpha | local` picks a pinned base `B` (no `--url`: a phishing guard). `dev` is the dev stack's public
API; `alpha` is refused until its address is published in a release of this package; `local` is a plane on this
computer only, `FIDUNE_AGENTS_LOCAL_BASE=http://127.0.0.1:<port>[/<stage>]` (the cloud's `scripts/local-plane.ts`).
Issuer `I = B/v1/builder`, MCP endpoint and resource `R = I/mcp`. HTTPS with the default certificate checks; a
redirect is refused (no token or form goes to a second address); answers are read up to 4 MiB.

## login (RFC 8628)

1. `GET I/.well-known/oauth-authorization-server`: `issuer`, `token_endpoint`, `device_authorization_endpoint` and
   `revocation_endpoint` must be exactly `I`, `I/oauth/token`, `I/oauth/device_authorization`, `I/oauth/revoke`, and
   the device grant must be listed; else nothing is sent (exit 4).
2. `POST I/oauth/device_authorization` `client_id=fidune-agents`, `resource=R`, `scope=drafts`. The user code
   (`ABCD-EFGH`) is printed with "Open Fidune on your iPhone: Space > Connected builders > Approve a builder", the
   client's name and host, and "Only approve a code you started just now".
3. Poll `POST I/oauth/token` (`grant_type=urn:ietf:params:oauth:grant-type:device_code`, `device_code`,
   `client_id`, `resource`) every `interval` seconds; `slow_down` adds 5 s; `access_denied`, `expired_token` and
   anything else end the login (exit 3).
4. The refresh token is stored; the access token stays in memory. `list_space` names the Space the owner picked.
   An earlier login for the same environment is revoked (its grant ends).

There is no browser flow, PKCE or loopback redirect here: the wire gives the built-in client `fidune-agents` the
device grant and refresh only, with no redirect URI (builder-wire §2, §4.1 refuses it at authorize).

## Tokens

- `<XDG_CONFIG_HOME or ~/.config>/fidune/credentials.json`, folder 0700, file 0600, written atomically (a temporary
  file created 0600, then renamed); `{"format": "fidune.credentials.v1", "envs": {<env>: {base, refresh_token,
  space, space_name}}}`. The refresh token only: never the access token, the device code or a password. The file
  is refused when other users can read it or another user owns it (exit 2), and its `base` must be the
  environment's (else exit 3: log in again).
- Every run refreshes first (refresh tokens rotate, builder-wire §3) and saves the new refresh token before it uses
  the access token. `invalid_grant` or `invalid_client` (revoked, expired, reused, client removed) deletes the stored
  login and exits 3 at once (SBA-04). A 401 from the MCP endpoint refreshes once and retries once.
- Tokens are checked against their shapes (`fba_`/`fbr_`/`fbd_` + 43 base64url) before use, sent only in a form body
  or the `Authorization` header, never in a URL, argv, a log line or the terminal.

## push

1. Locally, before any request: the folder must hold `hosted.json` (games, tools, houses; agent packages and
   experiences go through the portal), it is read once (`hosted.read_dir`), and `hosted.scan` (plus `place.js` for a
   Fidune house template) must pass: else exit 1 with the problems, nothing sent. The bytes uploaded are the bytes
   checked. `--note` is at most 200 characters without control characters (hosted_begin's rule).
2. `tools/call upload_draft {files: declare, note?}`: `declare` is every file, `hosted.json` included, as
   `{path, sha, bytes}`, sorted by path bytewise. The answer names the `draft` and the paths the server `need`s
   (files it already holds by sha are not sent again).
3. For the needed files, continue calls `{draft, files: [{path, b64, part, parts}]}`: each file cut at
   `PART = 753664` bytes (`parts = max(1, ceil(bytes / PART))`, every part but the last exactly `PART`, at most 8),
   packed in path then part order so one call carries at most `PART` raw bytes and 200 entries (one body under
   1 MiB). Up to three rounds while the server still names needed files.
4. When nothing is needed the server checks the draft: `failed` prints the server's `[rule] path` lines (exit 1);
   `ready` must carry the same digest as `hosted.scan` locally (else exit 4: do not publish). `--submit` then calls
   `submit_draft` (the owner's list shows it as ready for review; still not a publish). The last line says to open
   Fidune on the iPhone to preview and publish.
5. `--space <id>` refuses (exit 3) unless the login is for that Space (a grant is one Space, SBA-04).

MCP: modern era `2026-07-28` (`MCP-Protocol-Version`, `Mcp-Method: tools/call`, `Mcp-Name: <tool>`, and the same
version in `params._meta["io.modelcontextprotocol/protocolVersion"]`), JSON answers only. A tool refusal
(`isError`, `structuredContent.err`) exits 4 naming the code (`paused` with its time, `limit_reached`,
`space_unavailable`, …); HTTP 429 exits 4 with the wait.

## drafts, logout

- `drafts` lists the Space (`list_space`: id, name, live hosted experiences, drafts with state, way, time, digest);
  `drafts <draft>` shows `get_review_status` (state, digest, problems, review notes). Server text is shown without
  control or bidi characters.
- `logout` revokes the refresh token at `I/oauth/revoke` (RFC 7009; it ends the whole grant) and deletes the stored
  login whatever the answer; when the server cannot be reached it says to revoke on the iPhone (exit 2).

## Exit codes

`0` ok, `1` checks failed (local or the server's), `2` usage or IO (no network, bad folder, unsafe credentials file),
`3` auth (not logged in, declined, expired, revoked: run `login` again), `4` the server refused.

## Vectors (`push-v1.json`)

`{"format": "fidune.push-vectors.v1", "part", "max_parts", "call_raw_bytes", "call_files", "cases": [{name, files,
expect: {declare, parts, calls, digest}}]}` (`fidune_agents/push_vectors.py`): what the CLI declares, how it cuts and
packs the parts, and the digest. A twin (the builder door's hosted adapter, the portal's `hosted-upload.js`) given the
same files must declare the same list and reach the same digest (SBA-08).
