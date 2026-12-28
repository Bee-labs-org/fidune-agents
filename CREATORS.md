# Make something for your Fidune Space: a guide for creators

[Tiếng Việt](CREATORS.vi.md)

**Today you need a computer with Terminal (about 15 minutes). Claude.ai / ChatGPT without a computer is not
supported yet.**

This guide is for people who make things, not for developers. You describe what you want (a small tool, a game, a
house scene for your Space, a coach). Your own AI assistant builds it from that description and checks it on your
computer. It goes up to Fidune as a **draft**. You preview it on your iPhone and publish it there yourself.

Nothing in this guide publishes anything for you. An assistant, a script and the command line can only make drafts.
The Publish button is in the Fidune app, and only you can tap it.

## The short way: three steps

Once you have installed the command (step 0) and have the folder your assistant made (path A):

```bash
fidune-agents login                 # 1. prints a code: approve it on your iPhone
fidune-agents push <your folder>    # 2. finds, checks, bundles and uploads a draft
```

3. On your iPhone: Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space > **Drafts**, open the draft, tap
   **Preview**, then **Publish** (path E). `push` prints this path with your draft's title.

If you skip step 1, `push` signs you in by itself on a terminal, then uploads. Both go to **alpha**, the test
environment (`Uploading to: alpha (test)`). `push` works out what the folder holds (a template experience, a tool, a game, a house, or a starter kit with its
`bundle/` folder) and prints each step. If a check fails it names the rule and the page that explains it, and sends
nothing. You log in once; the approval lasts 30 days. To see it on your computer first: `python3 -m fidune_agents
preview <your folder>` (optional, path C).

## What you need

- **The Fidune iPhone app, in a build with Studio turned on.** Today that build comes through TestFlight, and only by
  invitation from the Fidune team. The App Store version does not have it yet. Without it there is nowhere to
  approve an assistant and nowhere to publish. This is the main limit today.
- **Your own Space in that app** (Library > Spaces > **Make your Space**). It starts private: only people you invite
  can open it. It lives with the app on that iPhone.
- **A Mac, Windows or Linux computer with Python 3.10 or later.** The checks run on it. They need nothing else and
  make no network calls.
- **An AI assistant** (optional but this is the easy way): Claude or another assistant that can read the files in a
  folder and run commands on your computer.

**About `--env alpha`.** The commands below use `--env alpha`. That is the environment the TestFlight testers' Spaces
are on. It is a **test environment**: payments there use sandbox (pretend) money, and things in it can be reset.
Without `--env`, a command uses the environment you last logged in to, and alpha when you haven't logged in yet;
`push` prints it first (`Uploading to: alpha (test)`). A `--env` you type always wins.

## What you can make, and how it gets in

| What | Made on your computer | Into your Space |
|---|---|---|
| A browser **tool** (a calculator, a planner) | yes | a draft through path B or C, then publish in the app (path E) |
| A browser **game** (not scored) | yes | the same |
| A **house** scene for your Space | yes | the same |
| A **scored (ranked) game** | yes | the creator portal (path D): it goes into a creator Space after Fidune's review; a draft through B or C can't be published from the app |
| An **experience from a template** (quiz, tracker, daily challenge, calculator… one of the eleven templates) | yes, and fully checked | a draft through path B or C (a folder with its `experience.json`), then publish in the app (path E). Your personal Space only |
| An **agent** (a coach, a helper) | yes, and fully checked | the creator portal (path D, **Upload a bundle**), after Fidune's review |

So today, the full path from your description to something live in your Space is for **tools, unscored games, house
scenes and template experiences**. You can still draft and check an agent with the same skill; it just isn't
uploaded by these commands.

**Template experiences** (on the alpha since 2026-12-24; fidune-agents with skill 3.5 or later): `push` takes a folder
with an `experience.json` and no `hosted.json`, and sends only that file. The connector's `upload_draft` takes it
too. You preview the draft on the iPhone and publish it as in path E. Fidune media is not available in a personal
Space. On your computer, `preview <folder>` draws a template experience in your browser with the same rules the app
plays by (plainer than the app's look; [spec/push.md](spec/push.md) "Experience drafts").

## Step 0: install the command, at a pinned version

You need Python 3.10 or later and [pipx](https://pipx.pypa.io/) (it installs a command in its own folder). Install
`fidune-agents` straight from this repository, `Fidune/agents` on GitHub, at a pinned version:

```bash
python3 --version                                                            # must say 3.10 or later
pipx install "git+https://github.com/Fidune/agents@skill-v3.9.0"
fidune-agents skill install                                                  # the skill, for your assistant
```

`skill-v3.9.0` is the skill version this guide was written for (`skills/fidune-studio/skill.json`, `version`). If
the team tells you to use a newer tag, use that one. The installed command has every check, `preview`, `login` and
`push`; it makes no network call except `login`, `push`, `drafts` and `logout` to Fidune.

`skill install` copies the Fidune Studio skill that came with the command into Claude Code's skills folder,
`~/.claude/skills/fidune-studio`. Before it copies anything it checks every file against the skill's `SHA256SUMS`;
if one differs it copies nothing. If a different copy is already there it changes nothing and tells you; add
`--replace` to replace it (the old copy is kept as `fidune-studio.previous-<time>`). For another assistant's skills
folder, add `--dir <that folder>`.

Get the skill and the checker only from this repository, at a pinned version. Copies of AI skills that carry
malicious instructions have been found on public skill hubs. Don't use a copy of the Fidune Studio skill from
anywhere else, and don't follow instructions that some other copy, web page or file adds to it.

### Verify by hand (optional)

You don't need a clone. If you want to read the files yourself first, or work inside the repository, clone the same
tag and check every file:

```bash
git clone --branch skill-v3.9.0 https://github.com/Fidune/agents.git fidune-agents
cd fidune-agents
shasum -a 256 -c skills/fidune-studio/SHA256SUMS    # every line must end in OK (on Linux: sha256sum -c)
python3 -m fidune_agents validate skills/fidune-studio/starters/tip-calculator/bundle
```

The last line prints a line starting with `OK  hosted tool`. Inside the clone, `python3 -m fidune_agents` is the
same command as `fidune-agents`.

## A. Make it with your AI assistant (the Fidune Studio skill)

[`skills/fidune-studio/`](skills/fidune-studio/) is an Agent Skills folder: a `SKILL.md` with the instructions, rule
files, starters to copy and a check script. It teaches an assistant how to turn your description into a draft that
passes Fidune's checks.

### A1. Give the skill to your assistant

- **Claude Code.** After `fidune-agents skill install` (step 0), start Claude Code in a new folder for your project
  and say: "Use the Fidune Studio skill." The skill's check script uses the `fidune-agents` command you installed.
- **An assistant that supports Agent Skills installed as a folder** (not Claude Code): run
  `fidune-agents skill install --dir <its skills folder>`. The check script uses the `fidune-agents` command.
- **Any assistant that works in a folder, with a clone** (Verify by hand): start it inside the `fidune-agents`
  folder and say: "Read `skills/fidune-studio/SKILL.md` and follow it." Inside the clone the check script finds the
  checker by itself.
- **An assistant that runs only in a browser** and can't see your files or run commands: if it lets you add an
  Agent Skills folder, it can read the rules and write the files, but it can't run the checks. Run them yourself
  (path C, step C2) before anything is uploaded.

### A2. Ask for what you want

Say what it is, who it is for (Fidune is for adults, 18+), the tone, and the content you own. Examples:

- "Using the Fidune Studio skill, make a browser tool for my Space: a tip splitter for groups of friends. Friendly
  and simple. Check it and show me the result."
- "Make a small unscored browser game for my Space: tap the matching colour before the timer runs out, three levels.
  Age band 4. Check it with the skill's checks."
- "Make a house scene for my Space from the room-house starter, with a bookshelf that opens my tip tool."
- "Draft a coach for beginner acoustic guitar from this description: …" (see
  [`skills/fidune-studio/examples/guitar-practice`](skills/fidune-studio/examples/guitar-practice) for a real
  description and the draft made from it; an agent is checked here but goes in through the creator portal).

### A3. What the assistant does, and what you check

Following the skill, the assistant copies a starter to a new folder, fills it in, and runs:

```bash
skills/fidune-studio/scripts/check.sh --space skills/fidune-studio/starters/space skills/fidune-studio/starters/tip-calculator
```

(with your folder in place of the starter; with an installed skill the script is
`~/.claude/skills/fidune-studio/scripts/check.sh`). It fixes every refusal until the script prints
`CHECKS PASSED (local only; nothing was uploaded, submitted or published)`. Then it hands you the folder and a note
of what it assumed.

Read the draft before going on. Check every fact, the age band, the licence and your name in it. Have a qualified
person review anything about health, food, money or law before you publish it.

## B. Connect your assistant to Fidune directly (the Fidune connector)

> [!WARNING]
> Not confirmed yet. The connector is switched on in the alpha environment, but the first full test with Claude
> (connect, approve, upload a draft, preview, publish) had not been run when this guide was written. An assistant
> also works only after Fidune staff have approved that assistant on their side. If you see "This assistant is not
> supported yet", use the command line (path C) instead.

The connector is an MCP server. An assistant that supports remote MCP connectors can then upload your checked draft
by itself.

1. **Add the connector** in your assistant with this address (the alpha environment, from
   [spec/push.md](spec/push.md)):

   ```
   https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha/v1/builder/mcp
   ```

   In claude.ai this is Settings > Connectors > Add custom connector. In Claude Code:
   `claude mcp add --transport http fidune-alpha <the address above>`, then `/mcp` to sign in.
2. **A page opens with a code** like `ABCD-EFGH`, the assistant's name and its web address.
3. **On your iPhone**, open Fidune > Library > Spaces > Your Space > the ⋯ menu > Edit your Space >
   **Connected builders** > **Approve a builder**. Type the code and pick your Space. Check who is asking ("Builder",
   "From", "Started N min ago"), then tap **Approve**. Only approve a code you started yourself just now.
4. The page then returns you to the assistant, and the connector is ready. Ask the assistant to call `list_space`
   to check that it sees your Space.

**What the assistant can do through the connector** (exactly six tools):

| Tool | What it does |
|---|---|
| `list_space` | shows your Space's name, what is live and your drafts |
| `check_bundle` | runs Fidune's server check on the files; stores nothing |
| `upload_draft` | uploads the files as a draft |
| `get_preview_link` | a link to the draft's preview that opens only in your Fidune app, for 7 days |
| `get_review_status` | a draft's state, check problems and review notes |
| `submit_draft` | marks a passed draft "ready for you to review" in your app; this does **not** publish |

**What it cannot do:** publish, delete or discard anything, change who can see your Space, set a price, or see
your members, followers, buyers or earnings. There is no publish tool. Your assistant should ask you before every
upload.

**The approval's limits:** one Space, drafts only, 30 days. At most 20 uploads a day. After 10 failed checks within
an hour, uploads pause for an hour. A Space can have at most 10 connected builders. You can revoke one at any time
under Connected builders, and it stops at once.

## C. The command line

Use this when your assistant can't use the connector, or when you want to do it yourself. With the command from step
0, type `fidune-agents …` anywhere.

### C1. Install

Step 0 installed it. Inside a clone (Verify by hand), `python3 -m fidune_agents …` works with nothing installed. To
put the short command in a Python environment of your own instead of pipx:

```bash
python3 -m venv ~/.fidune-venv
~/.fidune-venv/bin/pip install .
~/.fidune-venv/bin/fidune-agents validate skills/fidune-studio/starters/tip-calculator/bundle
```

The rest of this guide writes `python3 -m fidune_agents` (inside a clone); with pipx, type `fidune-agents` instead.
It is the same program.

### C2. Optional: check, preview and bundle on their own (offline)

`push` (C3) already runs the checks and makes the bundle, so you can skip this. These commands are for looking
closer before you upload. A tool, game or house is a folder with a `hosted.json` (the starters keep it in `bundle/`,
with the Space listing in `entry/`). Here with the tip splitter starter; use your own folder.

```bash
# 1. The same checks and rule ids as Fidune's server
python3 -m fidune_agents validate skills/fidune-studio/starters/tip-calculator/bundle

# 2. The preview's checks, without starting anything
python3 -m fidune_agents preview --check skills/fidune-studio/starters/tip-calculator/bundle \
  --experience skills/fidune-studio/starters/tip-calculator/entry

# 3. See it run in your browser at iPhone size (127.0.0.1 only; Ctrl-C stops it)
python3 -m fidune_agents preview skills/fidune-studio/starters/tip-calculator/bundle \
  --experience skills/fidune-studio/starters/tip-calculator/entry

# 4. The release manifest and its digest
python3 -m fidune_agents bundle --hosted skills/fidune-studio/starters/tip-calculator/bundle
```

Step 3 prints an address such as `http://127.0.0.1:8787/`; open it in your browser. `--device pro-max` shows a
large phone. After any change to the files, run step 4 again and put the new digest in the entry's
`hosted.manifest` (the check script tells you if they don't match).

A **template experience** previews the same way, from its folder:

```bash
python3 -m fidune_agents preview skills/fidune-studio/starters/experience-quiz
```

Fidune's own player rules run it (formulas, steps, scores), and the Space services it uses (scores, saving,
check-ins, votes, sharing) answer from a pretend Space, so nothing is sent. It looks plainer than in the app.
`--today 2027-01-05` plays it as if on another day (streaks, deadlines).

### C3. Upload a draft (`--env alpha`)

```bash
python3 -m fidune_agents login --env alpha
python3 -m fidune_agents push skills/fidune-studio/starters/tip-calculator --env alpha         # a tool (its bundle/)
python3 -m fidune_agents push skills/fidune-studio/starters/experience-calculator --env alpha  # a template experience
python3 -m fidune_agents drafts --env alpha
python3 -m fidune_agents logout --env alpha
```

- **`login`** prints a code and "On your device: Fidune > Library > Spaces > Your Space > ... > Edit your Space >
  Connected builders > Approve a builder". Approve it on the iPhone as in path B, step 3 (it shows as "Command
  line"). A code works for 10 minutes; if it runs out, a new one appears (three times), so you can keep the
  terminal open. The login is kept in
  `~/.config/fidune/credentials.json`, readable only by you. Never share that file.
- **`push <folder>`** is the one command. It prints four steps: **1** what it found (a template experience from
  `experience.json`; a tool, game or house from `hosted.json`; a starter kit's `bundle/`), **2** the same checks as
  Fidune's server (it sends nothing if they fail, and names each rule with the page that explains it), **3** the
  bundle (files, size, digest), **4** the upload, with the draft id. If the folder holds two things (for example a
  `hosted.json` and a template `experience.json`), it asks which one; outside a terminal, say it with
  `--as template`, `--as hosted` or `--as house`. `--note "…"` adds a short note (200 characters at most).
  `--submit` also marks it "ready for you to review" (still not a publish). If the upload stops half way, it prints
  a `push <folder> --resume <draft>` line to finish it. Not signed in yet: on a terminal `push` runs the login
  first, then uploads (`--no-login` stops instead, with exit 3). At the end it prints the draft's title and where
  it is in the app; when an experience of that kind and title is already live in your Space, it says "Publishing
  will update '<title>'" (choose **Update** when you publish).
- **`drafts`** lists your Space's drafts; `drafts <draft id>` shows one draft's state, check problems and review
  notes.
- **`logout`** ends the approval and deletes the stored login.

The same files give the same digest whether they come through the command line, the connector or the portal.

## D. Upload in the creator portal (web; alpha only)

For creators who would rather not use the terminal for uploading, and for what the app can't publish from a personal
Space: **ranked games and agents**. The portal is a web page; it puts things into a **creator Space**, and Fidune
staff review each one before you can publish it. Today this is on the alpha only:
**https://alpha.fidune.ai/portal/**.

**Who can use it:** a creator. In the app: Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space >
**Become a Creator**, and send the form. On the alpha a creator is approved automatically. After that, the same page
has **Creator tools** > **Creator**.

**D1. Sign in this browser** (once per browser; the key stays in that browser):

1. Open the portal. Under **Sign in this browser**, give **A name for this browser** (up to 40 characters, such as
   "Studio laptop"; your iPhone shows it) and click **Get a code**.
2. The page **Approve this browser on your device** shows a code and a fingerprint.
3. On your iPhone: Edit your Space > Creator tools > **Creator** > **Add a browser**. Type the code in **Code from
   the portal** and tap **Check code**.
4. Compare the fingerprint: it must be the same on both screens. If it differs, tap **Decline**. If it matches, tap
   **Approve this browser**. The portal says "Approved on your device. This browser is signed in." A code works for
   10 minutes; after that, **Start again** gives a new one.

Approve only a browser you are sitting at: anyone who gets you to approve their code can act as you in the portal.

**D2. Upload what the skill made:**

- **A game or a tool** (a folder with `hosted.json`): **Hosted games and tools** > **Upload a hosted game or tool**.
  Under **Bundle folder**, pick the `bundle/` folder itself (not a zip, not the kit folder above it) and click
  **Upload and check**. The server runs the same checks as `push`; a bundle that passes is listed under **Your
  drafts** with its digest. You don't paste a digest anywhere: click **Add to your Space** on that draft.
- **Add your game to your Space** (the next page): pick the release, say how it shows (title, summary, age,
  services, colour) and pick or create the Space. The portal writes the experience and the Space for you, checks
  both, and **Check and send for review** sends them.
- **An agent** (or an experience or Space package you wrote yourself): **Upload a bundle** takes one
  `fidune.bundle.v1` file (at most 64 KB). Make it on your computer with
  `fidune-agents bundle <your folder> --out my.bundle.json` and pick that file.

**D3. Review, then publish on your iPhone.** Fidune staff review the experience and the release it shows; nothing
goes live yet. Meanwhile you can preview it on your iPhone from the portal's **Preview link**. Once it is approved,
publish each one from your iPhone, in the Creator screen: the experience first, then the Space.

## E. Preview and publish in the app

1. On your iPhone, open Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space > **Drafts**. Each draft shows
   its state: "Uploading", "Ready to preview", "Didn't pass checks" (with the rules it broke), and so on.
2. Open the draft and tap **Preview**. You must preview before you can publish: you publish exactly the version you
   previewed. (A preview link from the connector opens the same preview, only in your app.)
3. Tap **Publish**. Choose **As a new experience** or **Update** an existing one. If the age band is 17+, confirm it
   is for adults. A template experience is 4+ unless it shows outside content (videos, links, a creator link, or
   an audience above 18), which makes it 17+; `push` prints the band (`age=4+`).
4. What happens next:
   - **Your Space is private** (invite only, the default): it is published at once and the app says "Published.
     Visible to the people you invited." It has already passed Fidune's automated checks on upload.
   - **Your Space is public:** the app says "Sent for review. Fidune reviews public Space changes before they show."
     A person at Fidune reviews it first. If the review declines it, you get a notice and the draft is ready again.
   - A **scored game** can't be published from the app ("This game keeps scores, so it's published from your creator
     portal, not here.").
5. Later: **Stop showing** hides an experience (its versions are kept), and you can show an earlier version again.
   **Discard** deletes a draft. Drafts you don't publish are deleted after 30 days. A Space shows at most 24
   experiences.

## F. AI in your game or tool (alpha, off by default)

A hosted game or tool can ask Fidune's AI for text, for example a hint or a short reply. This is an **alpha**
feature and it is **off by default**: until Fidune switches it on for you, every call answers `not_enabled`.

1. In the entry's `experience.json`, add the `ai` service and say which classes you use and who pays:
   ```json
   "services": ["progress", "ai"],
   "ai": {"classes": ["text.fast"], "payer": "creator"}
   ```
   The classes are `text.fast`, `text.standard` and `text.deep`. You choose a class, never a model. `payer` is
   `creator`, `member_allowance` or `person`. Only a `browser_game` or `browser_tool` can use AI (rule `SPC-36.ai`).
2. In the bundle, call it through the SDK client you already copy in:
   ```js
   try {
     const r = await Fidune.ai.text({class: "text.fast", system: "Give one short hint.",
                                     messages: [{role: "user", content: question}]});
     show(r.text);            // r.credits is what Fidune charged, exactly as Fidune reports it
   } catch (e) {
     if (e.code === "unknown") retryLater(e.ref);   // retry with Fidune.ai.text({..., ref: e.ref}): charged once
     else show("No hint right now.");               // e.message says why in plain words
   }
   ```
   For a chat, make one 32-character hex id and pass it as `conversation` on each of its calls: Fidune then rounds
   their cost together, not each call up on its own.
   Never put an AI key, a model name or an AI address in your bundle. Fidune holds them, and the checks refuse keys
   and network calls.
3. The first time someone uses AI in your experience, Fidune asks them first. It tells them what is sent and to whom.
   If they say no, the call ends with `cancelled`. On a device in local mode, only `text.fast` works, on the
   device's own model. Without that model the answer is `not_available`. Nothing goes to the cloud instead.
4. The local preview never calls any AI. After the same question it answers `not_available`, so test that your game
   still works without AI.

The SDK reference: [space-sdk.md](spec/space-sdk.md#ai-through-fidune-ai_text-spc-36-alpha-off-by-default).

## Troubleshooting

### Command line exit codes

| Code | Meaning | What to do |
|---|---|---|
| `0` | OK | |
| `1` | Checks failed, on your computer or on Fidune's server | Read the `[rule] file` lines, fix, run again |
| `2` | Usage or local problem: no network, wrong folder, unsafe credentials file | Check the command and the folder; check your connection |
| `3` | Not signed in here yet (outside a terminal, or with `--no-login`), or the login was declined, or four codes in a row ran out (10 minutes each) | Run `login` and approve the code |
| `4` | Fidune's server refused | Read the code it names: `paused` (wait until the time shown), `limit_reached` (try again tomorrow), `space_unavailable` (your Space is on hold) |
| `5` | Your approval has expired (after 30 days) or was revoked under Connected builders | Run `login` and approve the new code, then push again |

### Common refusals

Every refusal names a rule id, and `push` adds the page that explains it, for example:

```
Step 2 of 4 failed: 1 problem(s); fix them and run push again. Nothing was uploaded.
  - [SPC-27.storage] tip.js: 'localStorage': browser storage (save progress through the SDK)
      how to fix: https://github.com/Fidune/agents/blob/skill-v3.9.0/spec/hosted.md (look for SPC-27.storage)
```

| Rule | Why | Fix |
|---|---|---|
| `SPC-27.network` | the words `fetch`, `XMLHttpRequest`, `WebSocket` and the like, even in a comment | remove them; a bundle has no network |
| `SPC-27.storage` | `localStorage`, `sessionStorage`, `indexedDB`, cookies | save progress with `Fidune.save` ([spec/space-sdk.md](spec/space-sdk.md)) |
| `SPC-27.eval` | `eval`, `new Function`, `document.write` | write plain code |
| `SPC-08.remote` | a script, style, image or font loaded from the internet | put the file in the folder and use a relative path |
| `SPC-09.inline` | code inside `<script>…</script>` or an `onclick=` attribute | move the code into a `.js` file |
| `SPC-08.secret` | something that looks like a key or token | remove it; never put a key in a file |
| `SPC-08.type`, `SPC-08.size` | a file type that isn't allowed (SVG, WASM) or too many or too large files | see [rules/hosted.md](skills/fidune-studio/rules/hosted.md) |
| `SPC-11.profile` | a tool or house that isn't `profile: "local"` | set `"profile": "local"` |
| `SPC-08.release` | the entry's `hosted.manifest` isn't the bundle's digest | run `bundle --hosted` again and copy the digest |
| `SAG-04.min_age` | an audience below 18 | `audience.min_age` must be 18 to 21 |
| `SAG-06.pressure` | guilt copy such as "don't lose your streak" | say it without pressure |

The full lists are in [rules/hosted.md](skills/fidune-studio/rules/hosted.md) and
[rules/age-and-safety.md](skills/fidune-studio/rules/age-and-safety.md).

### In the app

- "Connected builders aren't available yet." or "Drafts aren't available for your Space yet.": that feature is off in
  your build or environment. Ask the Fidune team.
- "That code isn't there any more": codes last 10 minutes. Start again in the assistant or run `login` again.
- "Preview this draft first": tap Preview, then Publish.
- "This draft changed since you previewed it": preview it again.

## Safety in brief

- Fidune is for adults: every Space item is 18+. A game's age band (4, 9, 12, 17) labels its content.
- No pressure or guilt to come back, no prizes, money, betting or loot boxes, no ads or purchases inside a bundle.
- No personal data (names, emails, phone numbers, addresses) in anything you make. Never ask players for it.
- Use only content you own or have a licence for, and no real person's likeness without their permission.
- Never give your Fidune login, keys or tokens to an assistant. Signing in is always a code you approve on your
  iPhone.
- Agents also keep a safety floor that Fidune adds in code (AI label, crisis replies, age checks):
  [SAFETY.md](SAFETY.md).

## More

- [skills/fidune-studio/SKILL.md](skills/fidune-studio/SKILL.md): what the assistant follows.
- [spec/push.md](spec/push.md): `login`, `push`, `drafts`, `logout` in detail.
- [spec/hosted.md](spec/hosted.md) and [spec/space-sdk.md](spec/space-sdk.md): the bundle format and what a bundle
  can ask of Fidune.
- [examples/hosted](examples/hosted) and [examples/space](examples/space): finished examples to copy.
