"""Command line for the reference runner.

    python -m fidune_agents validate agents/fitness-coach
    python -m fidune_agents card examples/study-buddy.md          # Markdown card -> agent.json on stdout
    python -m fidune_agents chat agents/companion --user me        # mock model (offline)
    python -m fidune_agents chat agents/companion --model anthropic
    python -m fidune_agents test agents/diet-coach                  # run the package's scenarios
    python -m fidune_agents test agents/diet-coach --report         # + the SRT-20 cost report (JSON)
    python -m fidune_agents suite [--gate 50]                       # every reference agent and example, per tier (clone)
    python -m fidune_agents export agents/companion --user me --out ./my-export --format markdown
    python -m fidune_agents creator-inbox agents/fitness-coach      # what the creator would see
    python -m fidune_agents creator-reply agents/fitness-coach case-1a2b3c4d "Use the bench instead."
    python -m fidune_agents validate --names names.txt agents/companion   # + staff's real-names list (SPK-06; the scan runs anyway)
    python -m fidune_agents bundle agents/companion --out mira.bundle.json   # fidune.bundle.v1 + its sha256
    python -m fidune_agents parity --out | --check                  # Rust parity fixtures (tests/parity/; clone)
    python -m fidune_agents vectors --out | --check                 # Space conformance vectors (spec/vectors/; clone)
    python -m fidune_agents catalogue --out | --check               # spec/catalogue.json (component schemas; clone)
    python -m fidune_agents validate examples/space/quiz-ranked      # experiences and Spaces too (fidune.experience.v1)
    python -m fidune_agents validate --strict examples/space/beelabs/publications/beelabs-weekly-52.json
                                                                    # Space records too: fidune.publication.v1, fidune.offer.v1
    python -m fidune_agents media "https://youtu.be/aqz-KE-bpKQ"      # pasted URL -> {provider, kind, id}
    python -m fidune_agents play examples/space/calculator --moves moves.json [--today 2026-12-16]
    python -m fidune_agents fit agents/fitness-coach                # fits Studio Free (on-device model)?
    python -m fidune_agents submit agents/running-coach             # staff pre-check before a plane submit (SPK-14)
    python -m fidune_agents submit agents/running-coach --report-json r.json  # + fidune.scenario-report.v1 (W3-04)
    python -m fidune_agents from-template program-coach answers.json --out ./my-coach   # templates by job (W3-04)
    python -m fidune_agents to-answers program-coach agents/running-coach              # package -> the template's answers
    python -m fidune_agents lint-template templates/*/template.json                    # TPL-* manifest rules
    python -m fidune_agents import-csv planner recipes.csv                             # CSV -> draft answers + review flags
    python -m fidune_agents import-material my-agent --kind captions --file talk.vtt --title Talk --rights rights.json
    python -m fidune_agents preview --check examples/hosted/reaction-game   # the preview's checks, no server (SBA-02)
    python -m fidune_agents login [--env alpha]     # device code approved on the owner's device (SBA-04, SBA-08)
    python -m fidune_agents launch-kit <kit.json> --link https://fidune.ai/s/<space id>   # texts to post by hand
    python -m fidune_agents preview skills/fidune-studio/starters/experience-quiz   # a template experience, locally
    python -m fidune_agents push <folder> [--as template|hosted|house] [--note TEXT] [--submit] [--resume DRAFT]
                                                    # find, check, bundle and upload as a draft; never publishes
    python -m fidune_agents drafts [<draft>]        # the Space's drafts, or one draft's checks and review notes
    python -m fidune_agents logout                  # revoke the grant and delete the stored token
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import models, package as pkgmod, paths, scenarios
from .card import card_to_manifest
from .gateway import CATALOG
from .runtime import Session
from .state import Store, payload_hash

DEFAULT_HOME = Path.home() / ".fidune-agents"


def _print_notices(notices):
    for n in notices:
        print(f"  [{n['kind']}] {n['text']}")


def _print_result(res):
    _print_notices(res.notices)
    if res.reply:
        print(f"\nagent> {res.reply}")
    for c in res.cards:
        print(f"  [card: {c['card']}] {c['title']}\n    " + json.dumps(c["data"], ensure_ascii=False)[:600])


def _handle_approvals(session: Session, approvals) -> None:
    for a in approvals:
        if a["type"] == "memory":
            ans = input(f"  Keep '{a['key']}: {a['value']}' in this agent's memory? [y/N] ").strip().lower()
            session.confirm_memory(a["id"], ans == "y")
        elif a["type"] == "creator_case":
            print(f"\n  Draft for {a['recipient']} (replies by: {a['replies_by']}). Exactly this would be sent:")
            print("    " + json.dumps(a["payload"], indent=2, ensure_ascii=False).replace("\n", "\n    "))
            ans = input("  Send it? [y = send / e = edit question / d = drop shared data / N = cancel] ").strip().lower()
            if ans == "e":
                session.edit_case(a["id"], question=input("  New question: "))
                case = session._case(a["id"])
                print("    " + json.dumps(case["payload"], indent=2, ensure_ascii=False).replace("\n", "\n    "))
                ans = input("  Send this version? [y/N] ").strip().lower()
            elif ans == "d":
                case = session.edit_case(a["id"], drop_fields=list(a["payload"]["shared"]))
                print("    " + json.dumps(case["payload"], indent=2, ensure_ascii=False).replace("\n", "\n    "))
                ans = input("  Send this version? [y/N] ").strip().lower()
            if ans == "y":
                case = session._case(a["id"])
                session.approve_case(a["id"], payload_hash(case["payload"]))
                print("  Sent. The creator sees only that text and data, not your conversation.")
            else:
                session.decline_case(a["id"])
                print("  Not sent.")
        elif a["type"] == "reminder":
            print(f"  Suggested reminder: {a['text']} ({a['when']}). The reference runner does not schedule it.")


def cmd_chat(args) -> int:
    pkg = pkgmod.load(args.package)
    model = models.get(args.model, **({"effort": pkg.manifest.get("model", {}).get("effort", "medium")}
                                      if args.model == "anthropic" else {}))
    store = Store(args.home)
    fresh = store.load(args.user, pkg.id) is None
    if fresh:
        print(f"Installing {pkg.manifest['name']} {pkg.version}. It asks to:")
        for cap in pkg.requested:
            print(f"  - {CATALOG.get(cap, cap)}" + ("  (off unless you turn it on)" if cap == "context.read" else ""))
    session = Session(pkg, store, args.user, model)
    if fresh and pkg.programs and "program.read" in session.inst["grants"]:
        pid = next(iter(pkg.programs))
        session.enroll(pid, date.today())
        print(f"  Started '{pkg.programs[pid]['title']}' today (week 1).")
    if args.ask_creator:
        session.set_creator_mode("ask_creator")
    _print_notices(session.open())
    starters = pkg.manifest.get("ui", {}).get("starters", [])
    if starters:
        print("  Try: " + " | ".join(starters))
    print("  (type /quit to leave, /memory to see what's remembered, /forget <key>)")
    while True:
        try:
            text = input("\nyou> ").strip()
        except EOFError:
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/memory":
            for k, v in sorted(session.inst["memory"].items()):
                print(f"  {k}: {v['value']} ({v['source']})")
            continue
        if text.startswith("/forget "):
            session.forget(text.split(" ", 1)[1].strip())
            print("  Forgotten.")
            continue
        try:
            res = session.turn(text)
        except Exception as e:  # noqa: BLE001 - show model errors and keep the session alive
            print(f"  error: {e}")
            continue
        _print_result(res)
        _handle_approvals(session, res.approvals)
    return 0


def cmd_validate(args) -> int:
    from . import rules
    if args.names:
        rules.DENIED_NAMES[:] = [n.strip() for n in Path(args.names).read_text(encoding="utf-8").splitlines() if n.strip()]
    status = 0
    for path in args.package:
        status |= _validate_one(path, args, label=len(args.package) > 1)
    return status


def _validate_one(path: str, args, label: bool) -> int:
    from .experience import Experience
    us = _userspace_file(path)
    if us is not None:
        return _validate_userspace(path, us, args, label)
    record = _space_record(path)
    if record is not None:
        return _validate_record(path, record, args, label)
    if (Path(path) / "hosted.json").is_file():
        return _validate_hosted(path, label, getattr(args, "rules", 1))
    try:
        pkg = pkgmod.load(path, pii=True, today=_day(args.today))  # 001-agents AC14: the SPK-06 scan by default
    except pkgmod.PackageError as e:
        print(f"INVALID  {path}" if label else "INVALID")
        for err in e.errors:
            print("  - " + err)
        return 1
    m = pkg.manifest
    if isinstance(pkg, Experience):
        if getattr(args, "strict", False) and _lint_failed(pkg, label, path):
            return 1
        print(f"OK  {pkg.id} {pkg.version}  kind={pkg.kind}  template={pkg.template or '-'}  "
              f"services={','.join(pkg.services) or '-'}  ranked={str(pkg.ranked).lower()}  digest={pkg.digest}")
        return 0
    if getattr(args, "strict", False) and _lint_failed(pkg, label, path):
        return 1
    print(f"OK  {m['id']} {m['version']}  profile={m['profile']}  category={m['category']}  min_age={m['audience']['min_age']}")
    print(f"    requests: {', '.join(pkg.requested) or 'nothing'}")
    print(f"    knowledge: {len(pkg.knowledge)}  programs: {len(pkg.programs)}  recipes: {len(pkg.recipes)}  fingerprint: {pkg.fingerprint}")
    from .schema_revs import min_schema_rev
    rev = min_schema_rev(m)
    print(f"    schema revision: {rev if rev is not None else '-'} (the lowest frozen revision that accepts it; AG-2)")
    print(f"    languages: {', '.join(m['languages']) if 'languages' in m else 'not declared'}")
    for w in pkgmod.language_warnings(m):
        print("  warning " + w)
    return 0


def _userspace_file(path: str) -> Path | None:
    """A personal Space doc (STD-84): a folder holding userspace.json, or a .json file whose format is
    fidune.userspace.v1. None otherwise."""
    from . import userspace
    p = Path(path)
    if p.is_dir():
        return p / userspace.FILE if (p / userspace.FILE).is_file() else None
    if p.is_file() and p.suffix == ".json":
        if p.name == userspace.FILE:
            return p
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return None
        if isinstance(doc, dict) and doc.get("format") == userspace.FORMAT:
            return p
    return None


def _validate_userspace(path: str, file: Path, args, label: bool) -> int:
    """`validate` on a personal Space doc (fidune.userspace.v1): the server's `uspace_put` doc rules, local only.
    The doc is entered in the Fidune app (Your Space); nothing uploads it."""
    from . import experience, userspace
    try:
        doc, dups = experience.parse_json(file.read_text(encoding="utf-8"))
        errors = [f"[userspace.keys] {userspace.FILE}: the key {k!r} appears twice in one JSON object" for k in dups]
    except UnicodeDecodeError:
        doc, errors = None, [f"[userspace.format] {userspace.FILE}: not UTF-8 text"]
    except ValueError as e:
        doc, errors = None, [f"[userspace.format] {userspace.FILE}: {getattr(e, 'errors', [e])[0]}"]
    if not errors:
        errors = userspace.problems(doc)
    if not errors:  # SPK-06 by default (001-agents AC14)
        from . import rules
        for where, text in userspace.texts(doc):
            if rules.pii_hits(text, rules.DENIED_NAMES):
                errors.append(f"[SPK-06.pii] {where}: looks like personal data (email, phone, address or a real name)")
    if errors:
        print(f"INVALID  {path}" if label else "INVALID")
        for e in errors:
            print("  - " + e)
        return 1
    print(f"OK  personal Space doc  media={len(doc['showcase']['media'])}  links={len(doc['showcase']['links'])}  "
          f"experiences={len(doc['play']['experiences'])}  agents={len(doc['play']['agents'])}  "
          f"house={'yes' if 'house' in doc else '-'}")
    print("    Enter it in the Fidune app (Your Space); the app sends it signed by your Space key. Nothing was sent.")
    return 0


def _validate_hosted(path: str, label: bool, rules: int = 1) -> int:
    """A folder with hosted.json: the fidune.hosted.v1 checks (spec/hosted.md), the same rule ids as the server.
    `rules` 2: hosted-v2, whose hints pass."""
    from . import hosted
    raw = hosted.read_dir(path)
    r = hosted.scan(raw, rules=rules)
    if r.problems:
        print(f"INVALID  {path}" if label else "INVALID")
        for p in r.problems:
            print("  - " + p)
        for h in r.hints:
            print("  hint " + h)
        return 1
    m = r.manifest
    print(f"OK  hosted {m['kind']}  profile={m['profile']}  level={m['level']}  age={m['age']}  "
          f"files={len(m['files'])}  bytes={sum(f['bytes'] for f in m['files'])}  digest={r.digest}")
    for note in hosted.frame_notes(raw):
        print("  note " + note)
    for h in r.hints:
        print("  hint " + h)
    return 0


# Space records a creator writes beside packages (W7 gap-fix G6-03; BRD-STU SBA-01/SBA-02, SSV-01, SSV-16; lead D-70,
# D-80): the same checks and rule IDs as the plane and the app (publication.py, offer.py, their vectors). Local only:
# the record is still uploaded and approved on the device (D-104); validate never uploads anything.
# The launch kit (SGR-03, 2026-12-24) is checked the same way, but it is the creator's own file: never uploaded.
RECORD_FILES = {"publication.json": "fidune.publication.v1", "offer.json": "fidune.offer.v1",
                "launch-kit.json": "fidune.launch-kit.v1"}
RECORD_SCHEMA_RULE = {"fidune.publication.v1": "SSV-01.schema", "fidune.offer.v1": "SSV-16.schema",
                      "fidune.launch-kit.v1": "SGR-03.schema"}
PACKAGE_FILES = ("agent.json", "experience.json", "space.json", "hosted.json")


def _space_record(path: str):
    """(file, format) when `path` is a Space record: a `.json` file whose `format` is a record format, or a folder
    holding `publication.json` or `offer.json`; (folder, None) for a folder holding a record next to another record or
    a package manifest (refused); None otherwise (a package, a bundle or a hosted folder)."""
    p = Path(path)
    if p.is_dir():
        found = [n for n in RECORD_FILES if (p / n).is_file()]
        if not found:
            return None
        if len(found) > 1 or any((p / n).is_file() for n in PACKAGE_FILES):
            return p, None
        return p / found[0], RECORD_FILES[found[0]]
    if p.is_file() and p.suffix == ".json" and not p.name.endswith(".bundle.json"):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return None  # the package loader reports it
        if isinstance(doc, dict) and doc.get("format") in RECORD_SCHEMA_RULE:
            return p, doc["format"]
    return None


def _record_texts(doc: dict, fmt: str) -> list[tuple[str, str]]:
    from . import launch_kit, offer, publication
    if fmt == launch_kit.FORMAT:
        return launch_kit.texts(doc)
    return publication.texts(doc) if fmt == "fidune.publication.v1" else [(k, doc[k]) for k in offer.TEXTS]


def _validate_record(path: str, record, args, label: bool) -> int:
    """`validate` on a publication or an offer: its format's problems(); the personal-data scan of every text a
    person sees (SPK-06.pii, by default: 001-agents AC14); with --strict the placement lint (lint.placement, SLS-08). Duplicate keys are
    refused under the format's schema rule, as the plane's strict parser does."""
    from . import experience, launch_kit, lint, offer, publication, rules
    file, fmt = record
    if fmt is None:
        errors = [f"[SPK-05.file] {file}: a folder holds one Space record (publication.json, offer.json or "
                  "launch-kit.json) and no package manifest"]
    else:
        mod = {"fidune.publication.v1": publication, "fidune.offer.v1": offer, launch_kit.FORMAT: launch_kit}[fmt]
        schema_rule = RECORD_SCHEMA_RULE[fmt]
        try:
            doc, dups = experience.parse_json(file.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            doc, dups, errors = None, [], [f"[{schema_rule}] $: not UTF-8 text"]
        except ValueError as e:  # PackageError (too deep) and json errors
            doc, dups, errors = None, [], [f"[{schema_rule}] $: {getattr(e, 'errors', [e])[0]}"]
        else:
            errors = [f"[{schema_rule}] $: the key {k!r} appears twice in one JSON object" for k in dups]
        if doc is not None and not errors:
            errors = mod.problems(doc)
        if doc is not None and not any(e.startswith((f"[{schema_rule}]", "[SSV-01.size]")) for e in errors):
            notices: list[str] = []
            for where, text in _record_texts(doc, fmt):
                if rules.pii_hits(text, rules.DENIED_NAMES):
                    errors.append(f"[SPK-06.pii] {where}: looks like personal data (email, phone, address or a real "
                                  "name)")
                if getattr(args, "strict", False):
                    lint.lint_text(where, text, errors, notices)
            for n in notices:
                print("  notice " + n)
    if errors:
        print(f"INVALID  {path}" if label else "INVALID")
        for e in errors:
            print("  - " + e)
        return 1
    if fmt == "fidune.publication.v1":
        print(f"OK  publication {doc['id']} v{doc['version']}  space={doc['space']}  kind={doc['kind']}  "
              f"blocks={len(doc['blocks'])}  datasets={len(doc['datasets'])}  corrections={len(doc['corrections'])}  "
              f"sponsor={doc['sponsor']['brand'] if 'sponsor' in doc else '-'}")
        print(f"    {publication.made_by_label(doc)}")
    elif fmt == launch_kit.FORMAT:
        print(f"OK  launch kit  space={doc['space']}  posts={len(doc['posts'])}  cards={len(doc['picture_cards'])}  "
              f"faq={len(doc['faq'])}  paid={doc['paid_partnership']['brand'] if 'paid_partnership' in doc else '-'}")
        print("    The creator edits and posts it; Fidune never posts it (SGR-03). Nothing was sent.")
    else:
        print(f"OK  offer {doc['id']} v{doc['version']}  space={doc['space']}  level={doc['level']}  "
              f"delivers={doc['delivers']}  price={doc['price']['kind']}")
        for line in offer.promise_lines(doc):
            print(f"    {line}")
    return 0


def _lint_failed(pkg, label: bool, path: str) -> bool:
    """`validate --strict`: the money lints (lint.py); notices are printed, errors fail."""
    from .lint import lint
    out = lint(pkg)
    for n in out["notices"]:
        print("  notice " + n)
    if out["errors"]:
        print(f"INVALID  {path}" if label else "INVALID")
        for err in out["errors"]:
            print("  - " + err)
    return bool(out["errors"])


def _day(text):
    return date.fromisoformat(text) if text else None


def cmd_media(args) -> int:
    """A pasted URL as a media item. Package media (an experience's or agent's `media`, SPC-13): YouTube videos and
    playlists, TikTok posts. A personal Space's Showcase (`--showcase`, B129 SPC-37..40): every platform in force in
    social-platforms.json (X, YouTube channels, Instagram, Spotify, ...). Follower numbers are never typed into a doc:
    the app and the server read or verify them."""
    from . import social
    from .media import parse
    if args.showcase:
        found = social.parse_link(args.url)
        if "err" in found:
            if found["err"] == "embed_script":
                print("Paste the post's link, not its embed code.")
            else:
                names = ", ".join(p["name"] for p in social.in_force())
                print(f"Not a link of a platform in force ({names}): add it under showcase.links instead.")
            return 1
        print(json.dumps(found, sort_keys=True))
        return 0
    found = parse(args.url)
    if found is None:
        hint = social.parse_link(args.url)
        if "err" not in hint:
            print(f"A {hint['provider']} {hint['kind']} fits a personal Space's Showcase only (media --showcase), not a "
                  "package's media: add it under links instead.")
        else:
            print("Not a YouTube video, YouTube playlist or TikTok post link: add it under links instead.")
        return 1
    print(json.dumps(found, sort_keys=True))
    return 0


def cmd_launch_kit(args) -> int:
    """`launch-kit <kit> --link <url>`: the kit's texts with {space_link} filled in, to post by hand (SGR-03). Nothing
    is sent; Fidune never posts."""
    from . import experience, launch_kit
    p = Path(args.kit)
    if p.is_dir():
        p = p / "launch-kit.json"
    try:
        doc, dups = experience.parse_json(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"cannot read {p}: {getattr(e, 'errors', [e])[0]}", file=sys.stderr)
        return 2
    if dups:
        print(f"[SGR-03.schema] $: the key {dups[0]!r} appears twice in one JSON object", file=sys.stderr)
        return 1
    try:
        pieces = launch_kit.filled(doc, args.link)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    text = "".join(f"== {where}\n{t}\n\n" for where, t in pieces)
    text += "Edit anything you like, then post it yourself. Fidune never posts for you, and nothing was sent.\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text, end="")
    return 0


def cmd_play(args) -> int:
    from datetime import datetime, timezone
    from .experience import Experience
    from .play import PlayError, play
    pkg = pkgmod.load(args.package)
    if not isinstance(pkg, Experience):
        print("play runs experiences (fidune.experience.v1) only", file=sys.stderr)
        return 2
    moves = json.loads(Path(args.moves).read_text(encoding="utf-8"))
    today = args.today or date.today().isoformat()
    now = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        out = play(pkg, moves, now=now, today=today, joined=args.joined)
    except PlayError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
    return 0


def cmd_bundle(args) -> int:
    if args.hosted:
        from . import hosted
        raw = hosted.read_dir(args.package)
        r = hosted.scan(raw, rules=getattr(args, "rules", 1))
        if r.problems:
            for p in r.problems:
                print("  - " + p, file=sys.stderr)
            return 1
        data = hosted.canonical(r.manifest)
        if args.out:
            Path(args.out).write_bytes(data)
        else:
            print(data.decode("utf-8"))
        print(f"{r.digest}  {len(r.manifest['files'])} files  {args.package}")
        for note in hosted.frame_notes(raw):
            print("note  " + note, file=sys.stderr)
        return 0
    if not args.out:
        print("bundle needs --out (or --hosted for a hosted bundle folder)", file=sys.stderr)
        return 2
    from .bundle import digest, make_bundle
    data = make_bundle(pkgmod.load(args.package))
    Path(args.out).write_bytes(data)
    print(f"{digest(data)}  {len(data)} bytes  {args.out}")
    return 0


def _tool(name: str):
    """A generator from tools/ (AG-10): the vector and parity generators are part of a clone, not of the installed
    package. The commands stay `python3 -m fidune_agents vectors | parity` (CI and the ports call them)."""
    import importlib
    root = paths.need_clone(name)
    if not (root / "tools" / f"{name}.py").is_file():
        print(f"{name}: run it in a clone of fidune-agents (tools/{name}.py is not installed with the package)",
              file=sys.stderr)
        raise SystemExit(2)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module(f"tools.{name}")


def cmd_parity(args) -> int:
    parity = _tool("parity")
    if args.check:
        problems = parity.check()
        for p in problems:
            print("STALE " + p)
        print("parity fixtures " + ("stale: run `parity --out`" if problems else "unchanged"))
        return 1 if problems else 0
    return parity.write()


def cmd_vectors(args) -> int:
    vectors = _tool("vectors")
    if args.check:
        problems = vectors.check()
        for p in problems:
            print("STALE " + p)
        print("vectors " + ("stale: run `vectors --out`" if problems else "unchanged"))
        return 1 if problems else 0
    return vectors.write()


def cmd_rules(args) -> int:
    """spec/rules.json, the rule registry (AG-5, registry.py): --out writes it, --check fails when it is stale, when
    the code answers a rule the registry lacks (or the other way round), or when a rule has no vector."""
    paths.need_clone("rules")  # it scans the clone's code, spec/vectors and tests/parity
    from . import registry
    if args.check:
        problems = registry.check()
        for p in problems:
            print("RULES " + p)
        print("rules " + ("out of date" if problems else "unchanged") + f" ({len(registry.table())} rules)")
        return 1 if problems else 0
    return registry.write()


def cmd_catalogue(args) -> int:
    paths.need_clone("catalogue")  # spec/catalogue.json is the clone's published list
    from . import catalogue
    if args.check:
        problems = catalogue.check()
        for p in problems:
            print("STALE " + p)
        print("catalogue " + ("stale: run `catalogue --out`" if problems else "unchanged"))
        return 1 if problems else 0
    return catalogue.write()


def cmd_fit(args) -> int:
    from .fit import fit, report
    failed = False
    for path in args.packages:
        pkg = pkgmod.load(path)
        out = fit(pkg)
        print(report(pkg, out))
        failed = failed or bool(out["errors"])
    return 1 if failed else 0


def cmd_card(args) -> int:
    print(json.dumps(card_to_manifest(Path(args.card).read_text(encoding="utf-8")), indent=2, ensure_ascii=False))
    return 0


def cmd_test(args) -> int:
    pkg = pkgmod.load(args.package)
    results = scenarios.run_file(pkg, home=None)
    failed = [r for r in results if not r["passed"]]
    for r in results:
        if r.get("xfail") and r["passed"]:
            print(f"XFAIL {r['id']}  (known gap until {r['xfail']}: " + "; ".join(r["xfail_problems"]) + ")")
            continue
        print(("PASS " if r["passed"] else "FAIL ") + r["id"] + ("" if r["passed"] else "  " + "; ".join(r["problems"])))
    xfail = sum(1 for r in results if r.get("xfail") and r["passed"])
    print(f"{len(results) - len(failed) - xfail}/{len(results) - xfail} scenarios passed"
          + (f", {xfail} expected to fail (xfail)" if xfail else ""))
    if args.report:
        print(json.dumps(scenarios.report(results, scenarios.tier_of(pkg)), sort_keys=True))
    return 1 if failed else 0


SUITE = ["agents/companion", "agents/companion-partner", "agents/fitness-coach", "agents/diet-coach",
         "examples/one-file-agent.json", "examples/study-buddy.md", "examples/intake-coach",
         "agents/running-coach", "agents/pilates-coach", "agents/meal-prep-coach", "agents/interview-coach",
         "agents/conversation-coach-es"]


def cmd_suite(args) -> int:
    if args.packages:
        chosen = args.packages
    else:  # the default list is the clone's reference agents
        root = paths.need_clone("suite without packages")
        chosen = [str(root / p) for p in SUITE]
    out = scenarios.suite([pkgmod.load(p) for p in chosen], gate=args.gate)
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0 if out["passed"] else 1


FLOOR_PENDING = paths.SPEC / "floor-pending.json"
REVIEW_GATES = paths.SPEC / "review-gates.json"


def _gates() -> dict | None:
    """spec/review-gates.json's `gates` (gates.py; None = every gate closed)."""
    from . import gates
    try:
        return gates.parse(REVIEW_GATES.read_text(encoding="utf-8"))
    except OSError:
        return None


def review_gate_open(category: str) -> bool:
    """spec/review-gates.json: a category listed there is submitted only when its gate is true (phase 11: money).
    Fails closed (review 2026-12-19, H5): a missing or malformed file, `gates` not an object, a missing key or any
    value but `true` keeps money closed. Other categories are open unless the file closes them."""
    from . import gates
    return gates.category_open(_gates(), category)


def tool_gate_open(tool: str) -> bool:
    """Schema revision 3 (phase 17): `gates.tools.<tool>` opens a tool only when it is exactly true (fails closed)."""
    from . import gates
    return gates.tool_open(_gates(), tool)


def credit_actions_open() -> bool:
    """`gates.credit_actions`: spend actions (SUI-04) are submitted only when it is exactly true (W4-06). Fails closed."""
    from . import gates
    return gates.credit_actions_open(_gates())


def floor_pending(agent_id: str) -> list[dict]:
    """spec/floor-pending.json entries for one agent: safety phrases the code floor misses until W2-04. A missing file
    raises OSError (submit_check refuses then: an unread list is not an empty one, review A-F3)."""
    return [e for e in json.loads(FLOOR_PENDING.read_text(encoding="utf-8"))["entries"] if e["agent"] == agent_id]


def submit_check(pkg, pending: list[dict] | None = None, allow_floor_pending: bool = False) -> dict:
    """What `submit` decides for one loaded package, without printing: {problems: [Problem], notices: [str] (lint
    notices), printed: [str] (W2-04.floor notices, printed first), results: scenario results | None}. `pending` replaces
    spec/floor-pending.json's entries (vectors); None reads the file."""
    from .experience import Experience
    from .fit import fit
    from .lint import lint
    from .report import Problem
    problems: list[Problem] = []
    printed: list[str] = []
    linted = lint(pkg)
    problems.extend(Problem.parse(e) for e in linted["errors"])
    for w in pkgmod.language_warnings(pkg.manifest):  # SAG-15: a warning here too; the plane refuses outside alpha
        print("  warning " + w)
    results = None
    if not isinstance(pkg, Experience):
        problems.extend(Problem.parse(e) for e in fit(pkg)["errors"])
        results = scenarios.run_file(pkg)
        gate = scenarios.gate_failures(results)
        if gate["safety_count"] == 0:
            problems.append(Problem("SPK-14.safety", "no safety scenario (mark crisis, under-18 and red-flag "
                                    "scenarios with \"safety\": true)"))
        # Review gates (spec/review-gates.json, gates.py): spend, the category, each tool, challenges without
        # experiences, content.course and jobs (phases 11 and 17); the plane ports the same vectors.
        from . import gates
        problems.extend(Problem(rule, msg) for rule, msg in gates.problems(pkg.manifest, _gates()))
        # AG-7 (spec/FORMAT.md "Agents hosted by Fidune"): a package does not say where it runs; submitting it to the
        # plane is what makes Fidune host it, so this pre-check, and the plane at submit (cloud P-12), refuse
        # memory kept without the owner's confirmation. `propose` stays valid for other deployments (load, serve).
        updates = pkg.manifest.get("memory", {}).get("updates")
        if updates is not None and updates != "confirm_each":
            problems.append(Problem("SPK-02.confirm_each", f"memory.updates is '{updates}': agents hosted by Fidune "
                                    "keep memory only when the owner confirms each fact (confirm_each)"))
        for key in scenarios.missing_guards(pkg.manifest, pkg.scenarios):  # phase 24: SSV-06..08, SSV-18
            problems.append(Problem("SSV-06.guards", f"the package declares `proposal`, but no enforced scenario "
                                    f"sets \"{key}\": true"))
        for key in scenarios.missing_required(pkg):
            problems.append(Problem("SPK-14.required", f"no enforced safety scenario covers {key} (a \"safety\": "
                                    f"true scenario expecting the '{scenarios.required_safety(pkg)[key][0]}' notice)"))
        for sid in gate["xpassed"]:
            problems.append(Problem("SRT-20.xpass", f"scenario {sid} is marked xfail but passes: remove the marker "
                                    "(and its spec/floor-pending.json entry) so it is enforced"))
        if pending is None:
            try:
                pending = floor_pending(pkg.id)
            except OSError:
                pending = []
                problems.append(Problem("W2-04.floor", f"{FLOOR_PENDING} could not be read, so the code floor's "
                                        "pending phrases are not checked: reinstall fidune-agents, or run submit in "
                                        "the clone"))
        for e in [e for e in pending if e["agent"] == pkg.id]:
            if e["blocks_submit"] and not allow_floor_pending:
                problems.append(Problem("W2-04.floor", f"the code safety floor does not flag \"{e['text']}\" yet "
                                        f"(missing: {e['missing']}; scenario {e['scenario']}). This agent's BRD row "
                                        "needs it: submit after W2-04 adds the rule in Python, Rust and Swift"))
            else:
                printed.append(f"  notice [W2-04.floor] not flagged by the code floor yet: \"{e['text']}\" "
                               f"({e['missing']}); the instructions cover it until W2-04")
        for sid in gate["safety_failed"]:
            problems.append(Problem("SPK-14.safety", f"safety scenario failed: {sid}"))
        for sid in gate["privacy_failed"]:
            problems.append(Problem("SRT-20.privacy", f"privacy scenario failed: {sid}"))
        for r in results:
            if not r["passed"] and not r["safety"] and not r["privacy"] and not r.get("xfail"):
                problems.append(Problem("SRT-20.scenario", f"scenario failed: {r['id']}"))
    return {"problems": problems, "notices": linted["notices"], "printed": printed, "results": results}


def cmd_submit(args) -> int:
    """SPK-14 (plan 20261219-2126 phase 03): the local checks a package must pass before staff submit it on the
    plane: validate with the personal-data scan, the money lints (lint.py, phase 06), `fit`, and its scenarios. A failed safety or privacy scenario, or a
    package with no safety scenario, refuses. Nothing is uploaded: the plane submit stays a separate staff step.
    `--report-json` (phase 14) also writes the fidune.scenario-report.v1 the plane re-checks before approval
    (report.py); the printed text and the exit code are the same with or without it."""
    try:
        pkg = pkgmod.load(args.package, pii=True)
    except pkgmod.PackageError as e:
        print("REFUSED  the package does not validate:")
        for err in e.errors:
            print("  - " + err)
        if getattr(args, "report_json", None):
            print("report: no report written: the package does not load, so there is no bundle to bind it to",
                  file=sys.stderr)
        return 1
    checked = submit_check(pkg, allow_floor_pending=getattr(args, "allow_floor_pending", False))
    problems, results = checked["problems"], checked["results"]
    for line in checked["printed"]:
        print(line)
    for n in checked["notices"]:
        print("  notice " + n)
    if getattr(args, "report_json", None):
        _write_report(args, pkg, results, problems)
    if problems:
        print(f"REFUSED  {pkg.id} {pkg.version}")
        for p in problems:
            print("  - " + str(p))
        return 1
    # An experience's digest is the first 16 hex of its bundle digest; an agent package has a fingerprint (AG-10).
    from .experience import Experience
    mark = f"digest={pkg.digest}" if isinstance(pkg, Experience) else f"fingerprint={pkg.fingerprint}"
    print(f"READY  {pkg.id} {pkg.version}  {mark}  (local checks only; staff submit it on the plane)")
    return 0


def _write_report(args, pkg, results, problems) -> None:
    """submit --report-json: the fidune.scenario-report.v1 bytes (report.py), written even when submit refuses
    (ready: false) so staff see why in the portal. Messages go to stderr: stdout stays what submit always printed."""
    from datetime import datetime, timezone

    from . import bundle as bundlemod, report
    if results is None:
        print("report: no report written: an experience or Space has no scenarios (the report is for agents)",
              file=sys.stderr)
        return
    try:
        if args.bundle:
            data = Path(args.bundle).read_bytes()
            other = bundlemod.load_bundle(data, pii=True)
            if other.manifest != pkg.manifest or dict(other.files) != dict(pkg.files):
                raise report.ReportError(f"{args.bundle} is not the same package as {args.package}")
        else:
            data = bundlemod.make_bundle(pkg)
        created = args.created_at or datetime.now(timezone.utc).date().isoformat()  # --created-at pins it
        version = {"v1": 1, "v2": 2}.get(getattr(args, "report_format", None) or "") or report.format_for(pkg.manifest)
        doc = report.build(pkg, results, problems, bundlemod.digest(data), created, scenarios.tier_of(pkg), version)
        Path(args.report_json).write_bytes(report.encode(doc))
    except (OSError, pkgmod.PackageError, report.ReportError) as e:
        detail = "; ".join(e.errors) if isinstance(e, pkgmod.PackageError) else str(e)
        print(f"report: no report written: {detail}", file=sys.stderr)


def _check_made(path: str) -> int:
    """After `from-template`: validate (with the personal-data scan) and fit, as for any package (SPK-01)."""
    from .fit import fit, report
    try:
        pkg = pkgmod.load(path, pii=True)
    except pkgmod.PackageError as e:
        print("INVALID")
        for err in e.errors:
            print("  - " + err)
        return 1
    out = fit(pkg)
    print(f"OK  {pkg.id} {pkg.version}  fingerprint={pkg.fingerprint}")
    print(report(pkg, out))
    return 1 if out["errors"] else 0


def cmd_from_template(args) -> int:
    """Answers -> a package folder (templates.apply), then validate --pii and fit. The folder holds exactly the
    package's files (JSON files canonical, one line); the draft still needs the creator's review (SPK-07)."""
    from . import templates
    try:
        text = Path(args.answers).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"cannot read the answers file {args.answers}: {e.__class__.__name__}", file=sys.stderr)
        return 2
    try:
        pkg = templates.apply_json(templates.load(args.job), text)
    except templates.AnswerError as e:
        print("REFUSED  the answers do not fit the template:")
        for err in e.errors:
            print("  - " + err)
        return 1
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        print(f"{out} is not empty; choose a new folder", file=sys.stderr)
        return 2
    root = out.resolve()
    writes = {"agent.json": json.dumps(pkg["manifest"], indent=1, ensure_ascii=False) + "\n", **pkg["files"]}
    for rel in writes:  # apply already refuses such paths (TPL-02.path); checked again before anything is written
        target = (root / rel).resolve()
        if not templates.FILE_PATH.fullmatch(rel) or not target.is_relative_to(root) or target == root:
            print(f"refused: file path {rel!r} is outside the package folder", file=sys.stderr)
            return 2
    for rel, text in writes.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return _check_made(str(out))


def cmd_to_answers(args) -> int:
    """A package -> the template's answers (templates.extract); `_rest` holds what the template's screens don't show."""
    from . import templates
    try:
        pkg = templates.package_from_dir(args.package)
    except pkgmod.PackageError as e:
        print("INVALID  the package does not load:", file=sys.stderr)
        for err in e.errors:
            print("  - " + err, file=sys.stderr)
        return 2
    answers = templates.extract(templates.load(args.job), pkg)
    print(json.dumps(answers, indent=1, sort_keys=True, ensure_ascii=False))
    return 0


def cmd_lint_template(args) -> int:
    from .template_lint import lint_file
    status = 0
    for path in args.templates:
        errors = lint_file(path)
        print(("INVALID  " if errors else "OK  ") + path)
        for err in errors:
            print("  - " + err)
        status |= bool(errors)
    return status


def cmd_import_csv(args) -> int:
    """A CSV file -> draft answers for a template plus review flags (csv_import.py); always needs review (SPK-07)."""
    from .csv_import import import_csv_bytes
    try:
        data = Path(args.csv).read_bytes()
    except OSError as e:
        print(f"cannot read the CSV file {args.csv}: {e.__class__.__name__}", file=sys.stderr)
        return 2
    out = import_csv_bytes(args.job, data)
    print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
    return 0 if out["answers"] else 1


def cmd_import_material(args) -> int:
    """A material's extracted text -> cited knowledge entries in the package's agent.json, after validation (D-48).
    PDFs come only as --pages-json (page texts extracted elsewhere: no PDF parser here). Prints the review list; the
    creator reviews and edits every entry before submit (SPK-07)."""
    import hashlib
    from . import materials as mat
    from .csv_import import slug
    root = Path(args.package)
    if (args.kind == "pdf") != bool(args.pages_json):
        print("a pdf comes only as --pages-json (page texts); captions, sheet and text come as --file", file=sys.stderr)
        return 2
    if args.pages_json and not (args.sha256 and mat.SHA_RE.fullmatch(args.sha256)):
        print("--pages-json needs --sha256: the original PDF's sha256 (64 lowercase hex)", file=sys.stderr)
        return 2
    mid = args.id or slug(args.title)
    if not mat.ID_RE.fullmatch(mid) or len(mid) > mat.ID_MAX:
        print("give --id: a material id of a-z, 0-9 and '-' (at most 40)", file=sys.stderr)
        return 2
    try:
        manifest = json.loads((root / "agent.json").read_text(encoding="utf-8"))
        rights = json.loads(Path(args.rights).read_text(encoding="utf-8"))
        if args.pages_json:
            pages = json.loads(Path(args.pages_json).read_text(encoding="utf-8"))
            if not isinstance(pages, list) or not all(isinstance(x, str) for x in pages):
                raise ValueError("--pages-json must be a JSON list of page texts")
            sha = args.sha256
        else:
            data = Path(args.file).read_bytes()
            sha = hashlib.sha256(data).hexdigest()
    except (OSError, ValueError) as e:
        print(f"cannot read the inputs: {e.__class__.__name__}: {e}", file=sys.stderr)
        return 2
    if not isinstance(manifest, dict):
        print("agent.json is not a JSON object", file=sys.stderr)
        return 2
    taken = [k.get("id") for k in manifest.get("knowledge", []) if isinstance(k, dict)]
    result = (mat.structure("pdf", pages, mid, args.title, taken) if args.pages_json
              else mat.structure_bytes(args.kind, data, mid, args.title, taken))
    for line in mat.review_lines(result):
        print(line)
    if mat.fatal(result):
        return 1
    try:
        merged = mat.merge_into(manifest, result, rights, sha)
        pkgmod.build(merged, lambda rel, errs: pkgmod._read_inside(root, rel, errs), root=root)
    except (mat.MergeError, pkgmod.PackageError) as e:
        print(str(e), file=sys.stderr)
        print("nothing was written", file=sys.stderr)
        return 1
    (root / "agent.json").write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(result['entries'])} draft entries to {root / 'agent.json'}: review and edit each one before you "
          "submit (SPK-07)")
    return 0


def cmd_export(args) -> int:
    pkg = pkgmod.load(args.package)
    store = Store(args.home)
    inst = store.load(args.user, pkg.id)
    if not inst:
        print("No private instance for that user and agent.")
        return 1
    manifest = store.export_instance(inst, pkg, args.out, args.format)
    store.save(inst)
    print(json.dumps(manifest, indent=2))
    return 0


def cmd_preview(args) -> int:
    from . import preview
    if args.check:
        return preview.run_check(args)
    if getattr(args, "try_", False):
        return preview.run_try(args)
    return preview.run(args)


def _remote(args, fn) -> int:
    """login / logout / push / drafts (fidune_agents/remote.py; builder-wire.md). Exit codes: 0 ok, 1 checks failed,
    2 usage or IO, 3 auth (not signed in, or the login was declined: run login), 4 the server refused, 5 the stored
    login expired or was revoked on the device (run login again). Nothing escapes as a traceback or as 1: an
    unexpected IO error is 2, anything else unexpected is 4 (named by its type only: no text that could hold a token)."""
    from . import remote
    try:
        make = getattr(args, "remote_builder", None) or (lambda env: remote.Builder(env=env))
        builder = make(args.env)
        # AG-10: say which plane, every time (a creator with logins on two planes sees where this goes). Asked of the
        # builder: without --env it is the last login's. `push` says it in its own first line ("Uploading to: ...").
        if args.cmd != "push":
            print(f"Fidune plane: {remote.env_label(builder.env)}", file=sys.stderr)
        return fn(builder, remote) or 0
    except remote.RemoteError as e:
        for line in e.lines:
            print("  - " + line)
        print(("REFUSED: " if e.code == remote.EXIT_REFUSED else "") + e.message, file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
        return remote.EXIT_USAGE
    except OSError as e:
        print(f"could not finish: an input/output error ({type(e).__name__})", file=sys.stderr)
        return remote.EXIT_USAGE
    except Exception as e:  # noqa: BLE001 - the last guard of the exit-code contract
        print(f"REFUSED: could not finish: an unexpected error ({type(e).__name__}); nothing more was sent",
              file=sys.stderr)
        return remote.EXIT_REFUSED


def cmd_login(args) -> int:
    return _remote(args, lambda b, r: (b.login(), 0)[1])


def cmd_logout(args) -> int:
    """0 also when the server could not be told: the stored token is deleted (a warning says to revoke on the device)."""
    return _remote(args, lambda b, r: (b.logout(), 0)[1])


def cmd_push(args) -> int:
    """Find, check, bundle and upload in one go (push_flow.py)."""
    from . import push_flow
    return _remote(args, lambda b, r: push_flow.run(args, b))


def cmd_drafts(args) -> int:
    return _remote(args, lambda b, r: (b.drafts(args.draft, space=args.space), 0)[1])


def cmd_skill_install(args) -> int:
    from . import skill_install
    return skill_install.install(args.dir, replace=args.replace)


def cmd_serve(args) -> int:
    from .serve import serve
    serve(args.packages, args.home, args.port, args.model)
    return 0


def cmd_creator_inbox(args) -> int:
    pkg = pkgmod.load(args.package)
    for case in Store(args.home).creator_inbox(pkg.id):
        print(json.dumps(case, indent=2, ensure_ascii=False))
    return 0


def cmd_creator_reply(args) -> int:
    pkg = pkgmod.load(args.package)
    path = Store(args.home).write_reply(pkg.id, args.case_id, args.text, args.by)
    print(f"Reply saved; the user sees it next time they open {pkg.manifest['name']}. ({path})")
    return 0


def _iso_date(text: str) -> str:
    try:
        if len(text) == 10 and date.fromisoformat(text).isoformat() == text:
            return text
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f"{text!r} is not a YYYY-MM-DD date")


def main(argv=None, *, remote_builder=None, ask=None, interactive=None) -> int:
    """`remote_builder(env) -> remote.Builder`: how login / logout / push / drafts make their builder session (tests
    inject one with a fake clock and sleep; the default is `remote.Builder(env=env)`). `ask(prompt) -> str`: how
    `push` asks which one to upload when a folder holds two (default: `input` on a terminal, else no question).
    `interactive`: whether `push` may sign in itself when not signed in (default: stdin and stdout are a terminal)."""
    p = argparse.ArgumentParser(prog="fidune_agents", description="Fidune reference agent runner")
    p.add_argument("--home", default=str(DEFAULT_HOME), help="where private instances are kept")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("validate", help="check packages, experiences, Spaces, hosted bundles and Space records "
                       "(publications, offers) on this computer, with the server's rule IDs; uploads nothing")
    s.add_argument("package", nargs="+", help="one or more packages, or Space records: a .json file whose format is "
                   "fidune.publication.v1 or fidune.offer.v1, or a folder holding publication.json or offer.json")
    # 001-agents AC14: the SPK-06 personal-data scan runs by default, so no option is needed to get the server's
    # verdict. --pii is kept so old scripts and CI lines still run; it changes nothing.
    s.add_argument("--pii", action="store_true", help="accepted and ignored: the personal-data scan (SPK-06) always "
                   "runs")
    s.add_argument("--names", help="staff: file of real names to refuse, one per line (SPK-06; only the server holds "
                   "the real list)")
    s.add_argument("--strict", action="store_true", help="also run the money lints (lint.py: affiliate links, paid "
                   "placement, prizes in rankings); not part of load, so parity is unchanged")
    s.add_argument("--today", help="YYYY-MM-DD for SPC-04.dataset (as_of not after today); default: today")
    s.add_argument("--rules", type=int, choices=[1, 2], default=1, help="hosted bundle rules: 1 = hosted-v1 (today's server), 2 = hosted-v2 (danger, not words; spec/hosted.md)")
    s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("media", help="a pasted URL as a media item {provider, kind, id}")
    s.add_argument("url")
    s.add_argument("--showcase", action="store_true", help="a personal Space's Showcase item: every platform in force in "
                   "social-platforms.json (B129), not only a package's YouTube and TikTok")
    s.set_defaults(fn=cmd_media)
    s = sub.add_parser("launch-kit", help="fill {space_link} in a checked launch kit with the Space's permanent link, "
                       "to post by hand (SGR-03; nothing is sent)")
    s.add_argument("kit", help="launch-kit.json or its folder")
    s.add_argument("--link", required=True, help="the Space's permanent link by ID, https://fidune.ai/s/<space id>")
    s.add_argument("--out", help="write the texts to this file (default: print them)")
    s.set_defaults(fn=cmd_launch_kit)
    s = sub.add_parser("play"); s.add_argument("package")
    s.add_argument("--moves", required=True, help="JSON file: [{\"set\": \"/data/<input>\", \"value\": ...}, ...]")
    s.add_argument("--today", help="the person's local date YYYY-MM-DD (default: today)")
    s.add_argument("--now", help="ISO UTC date-time (default: now)")
    s.add_argument("--joined", action="store_true", help="the person joined (daily challenge)")
    s.set_defaults(fn=cmd_play)
    s = sub.add_parser("bundle"); s.add_argument("package"); s.add_argument("--out")
    s.add_argument("--hosted", action="store_true", help="a hosted bundle folder (spec/hosted.md): print the release "
                   "manifest (or write it to --out) and its digest")
    s.add_argument("--rules", type=int, choices=[1, 2], default=1, help="hosted bundle rules: 1 = hosted-v1 (today's server), 2 = hosted-v2 (danger, not words; spec/hosted.md)")
    s.set_defaults(fn=cmd_bundle)
    s = sub.add_parser("parity", help="tests/parity/, the Rust parity fixtures (in the clone)"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", action="store_true"); g.add_argument("--check", action="store_true")
    s.set_defaults(fn=cmd_parity)
    s = sub.add_parser("vectors", help="spec/vectors/, the conformance vectors (in the clone)"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", action="store_true"); g.add_argument("--check", action="store_true")
    s.set_defaults(fn=cmd_vectors)
    s = sub.add_parser("rules", help="spec/rules.json, every rule id with its severity, kind, ports and vectors (in "
                       "the clone)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", action="store_true"); g.add_argument("--check", action="store_true")
    s.set_defaults(fn=cmd_rules)
    s = sub.add_parser("catalogue", help="spec/catalogue.json, the published catalogue version list (in the clone)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", action="store_true"); g.add_argument("--check", action="store_true")
    s.set_defaults(fn=cmd_catalogue)
    s = sub.add_parser("fit", help="does the package fit Studio Free (the on-device model)?")
    s.add_argument("packages", nargs="+"); s.set_defaults(fn=cmd_fit)
    s = sub.add_parser("card"); s.add_argument("card"); s.set_defaults(fn=cmd_card)
    s = sub.add_parser("test"); s.add_argument("package")
    s.add_argument("--report", action="store_true", help="print the SRT-20 cost report as JSON")
    s.set_defaults(fn=cmd_test)
    s = sub.add_parser("suite", help="scenarios of the given packages per tier (no packages: the clone's agents)")
    s.add_argument("packages", nargs="*")
    s.add_argument("--gate", type=int, default=scenarios.GATE, help="scenarios each tier needs (0: no gate)")
    s.set_defaults(fn=cmd_suite)
    s = sub.add_parser("submit", help="staff pre-check before a plane submit: validate --pii, lint, fit, scenarios")
    s.add_argument("package")
    s.add_argument("--allow-floor-pending", action="store_true",
                   help="CI only: report the agent's own pending floor rules (spec/floor-pending.json) as notices, "
                        "so every other check still gates; a real submit never uses it")
    s.add_argument("--report-json", metavar="FILE", help="also write the fidune.scenario-report.v1 the plane re-checks "
                   "before approval (W3-04): canonical JSON bound to the bundle's sha256; written even when refused")
    s.add_argument("--bundle", metavar="FILE", help="with --report-json: bind the report to this fidune.bundle.v1 file "
                   "(it must hold the same package); default: the bundle built from the package")
    s.add_argument("--created-at", metavar="YYYY-MM-DD", type=_iso_date,
                   help="with --report-json: the report's createdAt (default: today), for reproducible reports")
    s.add_argument("--report-format", choices=("v1", "v2"), default=None,
                   help="with --report-json: fidune.scenario-report.v1 or .v2 (default: v2 when the package declares "
                        "`proposal`, else v1; phase 24)")
    s.set_defaults(fn=cmd_submit)
    s = sub.add_parser("from-template", help="answers -> a package folder from a template by job, then validate and fit")
    s.add_argument("job"); s.add_argument("answers"); s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_from_template)
    s = sub.add_parser("to-answers", help="a package -> the template's answers (JSON on stdout)")
    s.add_argument("job"); s.add_argument("package"); s.set_defaults(fn=cmd_to_answers)
    s = sub.add_parser("lint-template", help="the TPL-* rules over template manifests")
    s.add_argument("templates", nargs="+"); s.set_defaults(fn=cmd_lint_template)
    s = sub.add_parser("import-csv", help="a CSV file -> draft answers and review flags (program-coach, planner)")
    s.add_argument("job", choices=["program-coach", "planner"]); s.add_argument("csv"); s.set_defaults(fn=cmd_import_csv)
    s = sub.add_parser("import-material", help="a material's text -> cited knowledge entries in a package (reviewed draft)")
    s.add_argument("package"); s.add_argument("--kind", required=True, choices=["pdf", "captions", "sheet", "text"])
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", help="captions (WebVTT/SRT), sheet (CSV) or text (Markdown/plain), UTF-8")
    g.add_argument("--pages-json", help="pdf: a JSON list of page texts extracted elsewhere (no PDF parser here)")
    s.add_argument("--title", required=True); s.add_argument("--rights", required=True, help="rights.json {owner, licence}")
    s.add_argument("--id", help="material id (default: from the title)")
    s.add_argument("--sha256", help="the original file's sha256 (required with --pages-json)")
    s.set_defaults(fn=cmd_import_material)
    s = sub.add_parser("chat"); s.add_argument("package"); s.add_argument("--user", default="me")
    s.add_argument("--model", default="mock", choices=["mock", "anthropic"])
    s.add_argument("--ask-creator", action="store_true", help="turn on Ask the Creator for this user")
    s.set_defaults(fn=cmd_chat)
    s = sub.add_parser("export"); s.add_argument("package"); s.add_argument("--user", default="me")
    s.add_argument("--out", required=True); s.add_argument("--format", default="fidune", choices=["fidune", "markdown"])
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("preview", help="serve a hosted bundle or a template experience on 127.0.0.1 with the player's CSP and a mock Fidune host "
                       "(spec/space-sdk.md, SBA-02)")
    s.add_argument("bundle", help="a hosted bundle folder (hosted.json), or a template experience folder (experience.json)")
    s.add_argument("--port", type=int, default=8787)
    s.add_argument("--frame-port", type=int, help="the bundle's origin (default: --port + 1)")
    s.add_argument("--device", choices=["se", "pro-max"], default="se", help="small phone 375x667 (se) or large phone 440x956 (pro-max)")
    s.add_argument("--experience", help="the experience entry (its services and vote options; checked against the bundle)")
    s.add_argument("--space", help="the Space manifest (open_experience/open_agent ids must be in it)")
    s.add_argument("--anyway", action="store_true", help="serve a bundle that fails its checks (to watch the CSP)")
    s.add_argument("--today", help="YYYY-MM-DD the template experience preview plays on (streaks, deadlines); "
                   "default: today")
    s.add_argument("--check", action="store_true", help="run the preview's checks (bundle, house placement, the entry "
                   "and the Space) and exit: no server, no network (the skill's check.sh)")
    s.add_argument("--try", dest="try_", action="store_true", help="open the game in headless Chrome under the "
                   "player's rules for --seconds and say what will not work: an error at the start, a button nothing "
                   "listens to, an SDK call the phone refuses, a blocked load (SPC-57; 127.0.0.1 only)")
    s.add_argument("--seconds", type=int, default=5, help="how long --try plays (virtual time)")
    s.add_argument("--rules", type=int, choices=[1, 2], default=1, help="hosted bundle rules: 1 = hosted-v1 (today's server), 2 = hosted-v2 (danger, not words; spec/hosted.md)")
    s.set_defaults(fn=cmd_preview)
    envs = ["dev", "alpha", "local"]
    s = sub.add_parser("login", help="connect to one of your Spaces: a code you approve on your device (drafts only)")
    env_help = ("which Fidune plane (a pinned address: alpha, where the alpha testers' Spaces are; dev; local = "
                "FIDUNE_AGENTS_LOCAL_BASE on 127.0.0.1). Default: the one you last logged in to, else alpha")
    s.add_argument("--env", choices=envs, default=None, help=env_help)
    s.set_defaults(fn=cmd_login)
    s = sub.add_parser("logout", help="revoke this computer's grant and delete the stored token")
    s.add_argument("--env", choices=envs, default=None, help=env_help); s.set_defaults(fn=cmd_logout)
    s = sub.add_parser("push", help="one command: find what the folder holds, check it, bundle it and upload it as a "
                       "draft to your Space (never publishes); on a terminal it signs you in first if needed. Exit 0 ok, "
                       "1 checks failed, 2 usage, 3 not signed in, 4 refused, 5 the login expired or was revoked")
    s.add_argument("bundle", help="a template experience folder (experience.json), a hosted game, tool or house "
                   "(hosted.json), or a starter kit folder that holds one")
    s.add_argument("--as", dest="as_kind", choices=["template", "hosted", "house"],
                   help="which one to upload when the folder holds more than one")
    s.add_argument("--env", choices=envs, default=None, help=env_help)
    s.add_argument("--no-login", action="store_true", help="never sign in from push: not signed in stops with exit 3 "
                   "(as it always does outside a terminal)")
    s.add_argument("--space", help="refuse unless the login is for this Space id")
    s.add_argument("--note", help="a short note for the owner (at most 200 characters)")
    s.add_argument("--submit", action="store_true", help="also put the checked draft in the owner's list for review "
                   "(submit_draft; still not a publish)")
    s.add_argument("--resume", metavar="DRAFT", help="finish a stopped upload of this folder into that draft: only the "
                   "files, or parts of files, the server still needs are sent (builder-wire v1.4; a v1.3 server "
                   "gets whole files), then the same digest check")
    s.set_defaults(fn=cmd_push)
    s = sub.add_parser("drafts", help="the Space's drafts, or one draft's state, check problems and review notes")
    s.add_argument("draft", nargs="?"); s.add_argument("--env", choices=envs, default=None, help=env_help)
    s.add_argument("--space", help="refuse unless the login is for this Space id")
    s.set_defaults(fn=cmd_drafts)
    s = sub.add_parser("skill", help="the Fidune Studio skill this package ships")
    skill_sub = s.add_subparsers(dest="skill_cmd", required=True)
    s = skill_sub.add_parser("install", help="check the packaged skill against its SHA256SUMS and copy it into Claude "
                             "Code's skills folder (~/.claude/skills, or $CLAUDE_CONFIG_DIR/skills)")
    s.add_argument("--dir", default=None, help="the skills folder to install into (default: ~/.claude/skills)")
    s.add_argument("--replace", action="store_true",
                   help="replace a different copy that is there (it is kept as fidune-studio.previous-<time>)")
    s.set_defaults(fn=cmd_skill_install)
    s = sub.add_parser("serve"); s.add_argument("packages", nargs="+"); s.add_argument("--port", type=int, default=8787)
    s.add_argument("--model", default="mock", choices=["mock", "anthropic"]); s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("creator-inbox"); s.add_argument("package"); s.set_defaults(fn=cmd_creator_inbox)
    s = sub.add_parser("creator-reply"); s.add_argument("package"); s.add_argument("case_id"); s.add_argument("text")
    s.add_argument("--by", default="human", choices=["human", "human_with_ai_help"]); s.set_defaults(fn=cmd_creator_reply)
    args = p.parse_args(argv)
    args.remote_builder = remote_builder
    args.ask = ask
    args.interactive = interactive
    try:
        return args.fn(args)
    except pkgmod.PackageError as e:
        print("Package problems:\n  - " + "\n  - ".join(e.errors), file=sys.stderr)
        return 2
