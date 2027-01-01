"""`fidune-agents push <folder>`: the one command from a folder on your computer to a draft in your Space.

    Step 1 of 4  find what to upload: a template experience (experience.json), a hosted game or tool, or a house
                 (hosted.json); a starter kit's `bundle/` folder is found from the kit folder. Two candidates: asks
                 which one (or `--as template|hosted|house`); never guesses.
    Step 2 of 4  check it locally with the server's own rules (remote.upload_plan: hosted.scan, place.js); a failure
                 names each rule with the document that explains it, and nothing is sent.
    Step 3 of 4  bundle: the files, their bytes and the digest the server must give back.
    Step 4 of 4  upload as a draft (remote.Builder.push: the stored login from `fidune-agents login`). Not signed
                 in yet, on a terminal: the device login runs here, then the upload goes on (`--no-login`, or no
                 terminal: exit 3 as before).

Then: the draft's title and where it is in the app; when an experience of that kind and title is already live in the
Space, that publishing it can update that one. The env is printed first ("Uploading to: alpha (test)").

Exit codes are remote.py's (0 ok, 1 checks failed, 2 usage or IO, 3 not signed in or the login was declined, 4 the
server refused) plus 5: the stored login has expired or was revoked on the device (run `login` again).
`validate`, `preview` and `bundle` stay available as separate, optional commands.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Callable

from . import hosted, remote
from .experience import HOSTED_TEMPLATES

#: The skill tag these docs belong to (skills/fidune-studio/skill.json `version`; tests check they agree). Links point
#: at that tag, so they match the files SHA256SUMS signs; the same files are in every checkout of it.
SKILL_TAG = "skill-v3.8.1"
DOCS_BASE = f"https://github.com/Bee-labs-org/fidune-agents/blob/{SKILL_TAG}/"
HOSTED_DOC, FORMAT_DOC, PUSH_DOC = "spec/hosted.md", "spec/FORMAT.md", "spec/push.md"
#: Rule families explained in spec/hosted.md (bundle files, the player's sandbox, houses); exact ids first.
RULE_DOCS = {"SBA-10.experience": PUSH_DOC}
HOSTED_FAMILIES = ("SPC-08.", "SPC-09.", "SPC-24.", "SPC-27.", "SPC-58.", "SPC-60.")  # B159: engines, SVG
#: Families documented for both: hosted.md for a bundle, FORMAT.md for a template experience.
SHARED_FAMILIES = ("SPC-10.", "SPC-11.", "SPC-12.", "SBA-10.")
RULE = re.compile(r"\[([A-Z]{3}-[0-9]+\.[a-z0-9_]+)\]")
KINDS = ("template", "hosted", "house")
STEPS = 4


class Target:
    """One thing a folder can upload: `path` (the folder sent) and `kind` (template, game, tool or house)."""

    def __init__(self, path: Path, kind: str):
        self.path, self.kind = path, kind

    @property
    def family(self) -> str:
        return "template" if self.kind == "template" else "house" if self.kind == "house" else "hosted"

    def describe(self) -> str:
        return {"template": "a template experience (experience.json)", "game": "a hosted browser game (hosted.json)",
                "tool": "a hosted browser tool (hosted.json)", "house": "a house scene (hosted.json)"}.get(
            self.kind, f"a hosted bundle (hosted.json, kind {self.kind})")


def _json(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            doc = json.loads(f.read(hosted.MAX_EXPERIENCE + 1).decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _here(folder: Path) -> list[Target]:
    out = []
    if (folder / hosted.MANIFEST).is_file():
        kind = _json(folder / hosted.MANIFEST).get("kind")
        out.append(Target(folder, kind if kind in ("game", "tool", "house") else "bundle"))
    exp = folder / hosted.EXPERIENCE
    if exp.is_file() and not exp.is_symlink():
        template = _json(exp).get("template")
        # A browser_game / browser_tool / house experience.json is a hosted bundle's entry, not an upload of its own.
        if template not in HOSTED_TEMPLATES:
            out.append(Target(folder, "template"))
    return out


def candidates(folder: str | Path) -> list[Target]:
    """What `folder` can upload: itself, or (a starter kit) its direct subfolders. Sorted, no guessing."""
    p = Path(folder)
    if not p.is_dir():
        raise remote.RemoteError(remote.EXIT_USAGE, f"{folder} is not a folder")
    own = _here(p)
    if own:
        return own
    found: list[Target] = []
    for sub in sorted(p.iterdir(), key=lambda x: x.name):
        if sub.is_dir() and not sub.is_symlink() and not sub.name.startswith("."):
            found.extend(_here(sub))
    return found


def choose(folder: str | Path, as_kind: str | None, ask: Callable[[str], str] | None,
           out: Callable[[str], None]) -> Target:
    found = candidates(folder)
    if as_kind is not None:
        found = [t for t in found if t.family == as_kind]
    if len(found) == 1:
        return found[0]
    if not found:
        p = Path(folder)
        if (p / "agent.json").is_file():
            raise remote.RemoteError(remote.EXIT_USAGE, f"{folder} is an agent package: agents go in through the Fidune "
                                                        f"creator portal. `push` takes {hosted.EXPERIENCE} (a template "
                                                        f"experience) or {hosted.MANIFEST} (a game, a tool or a house)")
        what = f" of kind '{as_kind}'" if as_kind else ""
        raise remote.RemoteError(remote.EXIT_USAGE, f"nothing to upload{what} in {folder}: `push` takes a folder with "
                                                    f"{hosted.EXPERIENCE} (a template experience) or {hosted.MANIFEST} "
                                                    "(a game, a tool or a house), or a starter kit holding one")
    lines = [f"{i}. {t.describe()} in {t.path}" for i, t in enumerate(found, 1)]
    if ask is None:
        raise remote.RemoteError(remote.EXIT_USAGE, f"{folder} holds {len(found)} things to upload; say which: pass its "
                                                    "folder, or --as template|hosted|house", lines)
    out(f"{folder} holds {len(found)} things to upload:")
    for line in lines:
        out("  " + line)
    answer = ask(f"Which one? [1-{len(found)}] ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(found):
        raise remote.RemoteError(remote.EXIT_USAGE, "no choice made; nothing was uploaded")
    return found[int(answer) - 1]


def doc_for(rule: str, family: str) -> str:
    if rule in RULE_DOCS:
        return RULE_DOCS[rule]
    if rule.startswith(HOSTED_FAMILIES):
        return HOSTED_DOC
    if rule.startswith(SHARED_FAMILIES):
        return FORMAT_DOC if family == "template" else HOSTED_DOC
    return FORMAT_DOC


def with_docs(lines: list[str], family: str) -> list[str]:
    """Each problem line that names a rule gets the document explaining it (and where to find the rule in it)."""
    out = []
    for line in lines:
        m = RULE.search(line)
        if m:
            doc = doc_for(m.group(1), family)
            line = f"{line}\n      how to fix: {DOCS_BASE}{doc} (look for {m.group(1)})"
        out.append(line)
    return out


def _size(n: int) -> str:
    return f"{n} bytes" if n < 1024 else f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def run(args, builder: "remote.Builder", out: Callable[[str], None] = print) -> int:
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    ask = getattr(args, "ask", None)
    if ask is None and tty:
        ask = input
    interactive = getattr(args, "interactive", None)
    if interactive is None:
        interactive = tty
    env = builder.env  # `--env`, else the last login's, else alpha (remote.Builder)
    out(f"Uploading to: {remote.env_label(env)}")

    def step(n: int, text: str) -> None:
        out(f"Step {n} of {STEPS}  {text}")

    target = choose(args.bundle, getattr(args, "as_kind", None), ask, out)
    step(1, f"Found {target.describe()} in {target.path}")
    # The plane's rule set (HostedRules, list_space `rules`; 1 when not signed in or it cannot say). A template
    # experience is checked alike under both, so it asks nothing.
    hosted_target = target.family != "template"
    remote.check_push_args(args.note, args.resume)  # a usage error sends nothing, not even the question
    rules = _ask_rules(builder, env, out) if hosted_target else 1
    step(2, "Checking it with the same rules as Fidune's server" + (" (hosted-v2)" if rules == 2 else "")
         + " (no files are sent yet)...")

    def check(rules: int) -> dict:
        try:
            return remote.upload_plan(target.path, template=target.family == "template", rules=rules)
        except remote.RemoteError as e:
            if e.code == remote.EXIT_CHECKS:
                out(f"Step 2 of {STEPS} failed: {len(e.lines)} problem(s); fix them and run push again. Nothing was "
                    "uploaded.")
                raise remote.RemoteError(e.code, e.message, with_docs(e.lines, target.family)) from None
            raise

    plan = check(rules)
    m = plan["manifest"]
    out(f"{' ' * 13}Checked locally: {m['kind']} '{remote.shown(m['title'], 60)}'  passed")
    step(3, f"Bundled {len(plan['declare'])} file(s), {_size(plan['bytes'])}, digest={plan['digest']}  age={m['age']}+")
    if builder.creds.get(env) is None and interactive and not getattr(args, "no_login", False):
        out(f"{' ' * 13}Not signed in to {env} yet: sign in now, then the upload goes on.")
        builder.login()
        now = _ask_rules(builder, env, out) if hosted_target else 1
        if now != rules:  # signed in just now: the plane checks with the other rule set, so check again with it
            out(f"{' ' * 13}Fidune's server checks with hosted-v{now}: checking again with those rules...")
            plan = check(now)
            out(f"{' ' * 13}Checked locally: {m['kind']} '{remote.shown(m['title'], 60)}'  passed, digest={plan['digest']}")
    step(4, f"Uploading a draft to your Space on {env}...")
    try:
        done = builder.push(target.path, note=args.note, submit=args.submit, space=args.space, resume=args.resume, plan=plan,
                            hint=False)
    except remote.RemoteError as e:
        if e.code in (remote.EXIT_AUTH, remote.EXIT_AUTH_EXPIRED):
            _auth_stopped(e, env, out)
        elif e.code == remote.EXIT_CHECKS:
            out(f"Step 4 of {STEPS} failed: the server's check refused the draft.")
            raise remote.RemoteError(e.code, e.message, with_docs(e.lines, target.family)) from None
        raise
    title = remote.shown(m["title"], 60)
    out(f"Done. Draft '{title}' is in your Space. Nothing was published.")
    if done.get("state") != "published":
        out(f"In Fidune: {remote.DRAFTS_ROUTE} > '{title}' > Preview > Publish")
        if _live_same(builder, m):
            out(f"Publishing will update '{title}' (it is already live in your Space): choose Update when you publish.")
    return remote.EXIT_OK


def _auth_stopped(e: "remote.RemoteError", env: str, out: Callable[[str], None]) -> None:
    if e.code == remote.EXIT_AUTH:
        out(f"Step 4 of {STEPS} stopped: not signed in. Run `fidune-agents login --env {env}`, approve the code on "
            "your device, then run this push again.")
    else:
        out(f"Step 4 of {STEPS} stopped: your approval has expired or was revoked on the device. Run "
            f"`fidune-agents login --env {env}` and approve the new code, then run this push again.")


def _ask_rules(builder: "remote.Builder", env: str, out: Callable[[str], None]) -> int:
    """The plane's rule set (Builder.rule_set: 1 when it cannot say); an approval that expired or was revoked stops
    the push with the step-4 words, as the upload would."""
    try:
        return builder.rule_set()
    except remote.RemoteError as e:
        if e.code in (remote.EXIT_AUTH, remote.EXIT_AUTH_EXPIRED):
            _auth_stopped(e, env, out)
        raise


def _live_same(builder: "remote.Builder", m: dict) -> bool:
    """Is an experience of this kind and title already live in the Space (list_space `experiences`)? The Space lists a
    published one by its Space id and title, not by the manifest's own id, so kind and title are what match. Only a
    hint after the upload: an unreadable answer says nothing."""
    try:
        s = builder.space()
    except remote.RemoteError:
        return False
    return any(isinstance(x, dict) and x.get("title") == m["title"] and x.get("kind") == m["kind"]
               for x in s.get("experiences") or [])
