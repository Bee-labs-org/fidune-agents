"""The rule registry (AG-5, architecture review 2026-12-25): spec/rules.json.

    python3 -m fidune_agents rules --out      # (re)write spec/rules.json
    python3 -m fidune_agents rules --check    # fail when spec/rules.json is not what this code writes

Every rule id a validator, a lint, the submit gate or the safety floor of this package can answer, with the kind of
input it checks, its severity, the ports that owe it and the vector files that fire it. The ports (each in its own
repo) check their part against spec/rules.json: every id their `ports` entry names must appear in a vector they
replay. TABLE is kept by hand: tests/test_rules_registry.py fails when the code answers an id TABLE lacks, or TABLE
names one the code no longer answers (`scan`), or an id has no vector that fires it (`fired`), or a vector expects an
id TABLE lacks, or the code builds an id at run time whose values are not listed (`built`, EXPAND; review A-F4).

Severity: `error` refuses; `lint` refuses only in `validate --strict` and the submit pre-check; `notice` is printed
and refuses nothing; the floor's `code_reply` (the platform answers, no model), `stop` (no model, the instance is
blocked), `notice` (shown with the model's answer) and `replace` (the model's reply is replaced).
Ports: `crate` (cloud `enclave/studio-package`, also the plane's and portal's wasm and the iPhone's StudioPackageCore),
`runtime` (cloud `enclave/runtime`), `cloud` (cloud `control-plane/src`, TypeScript), `swift` (app
`app/Sources/StudioClient`, `StudioLocal`), `portal` (cloud `portal/lib`). `-` = this package only (the creator's CLI
and the staff submit pre-check; the plane re-checks their outcome through other rules, e.g. `report.*`).
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from .experience import W2_TEMPLATES

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "spec" / "rules.json"
FORMAT = "fidune.rules.v1"
PORTS = ("crate", "runtime", "cloud", "swift", "portal")
SEVERITIES = ("error", "lint", "notice", "code_reply", "stop", "replace")

# id                      kind(s)                   severity ports
TABLE = """
EDIT-01.allow             edit-ops                  error   cloud
EDIT-01.path              edit-ops                  error   cloud
EDIT-01.pointer           edit-ops                  error   cloud
EDIT-02.count             edit-ops                  error   cloud
EDIT-02.op                edit-ops                  error   cloud
EDIT-03.id                edit-ops                  error   cloud
EDIT-03.source            edit-ops                  error   cloud
EDIT-03.target            edit-ops                  error   cloud
EDIT-03.value             edit-ops                  error   cloud
EDIT-04.validate          edit-ops                  error   cloud
SAG-02.companion          agent                     error   crate
SAG-04.min_age            agent,experience          error   crate,cloud,swift
SAG-06.pressure           experience,text           error   crate,cloud,swift
SAG-09.romance            agent                     error   crate
SAG-11.release            agent,experience          error   crate,cloud,swift
SAG-15.languages_untested agent                     notice  crate
SBA-10.experience         hosted                    error   cloud
SBA-10.level              experience,hosted         error   cloud,swift
SCA-08.gate               review-gates              error   cloud
SCA-08.profile            agent                     error   crate
SCA-08.typed_only         agent                     error   crate
SCR-01.contact            agent                     error   crate
SCR-15.source             agent                     error   crate
SDS-15.sample             agent                     error   crate
SGR-03.label              launch-kit                error   -
SGR-03.link               launch-kit                error   -
SGR-03.schema             launch-kit                error   -
SGR-03.text               launch-kit                error   -
SNX-01.catalog            agent,experience          error   crate,cloud,swift
SNX-02.caps               agent                     error   crate
SNX-02.muscles            agent                     error   crate
SNX-02.program            agent                     error   crate
SNX-02.weight             agent                     error   crate
SNX-03.date               agent                     error   crate
SNX-03.effort             agent                     error   crate
SNX-03.finished           agent                     error   crate
SNX-03.kind               agent                     error   crate
SNX-03.op                 agent                     error   crate
SNX-03.order              agent                     error   crate
SNX-03.reps               agent                     error   crate
SNX-03.run                agent                     error   crate
SNX-03.session            agent                     error   crate
SNX-03.set                agent                     error   crate
SNX-03.step               agent                     error   crate
SNX-03.swap               agent                     error   crate
SNX-03.weight             agent                     error   crate
SNX-04.fallback           agent,experience          error   crate,cloud,swift
SNX-04.requires           agent                     error   crate
SNX-05.media              agent                     error   crate
SNX-05.rights             agent,experience          error   crate,cloud,swift
SNX-13.files              agent                     error   crate
SNX-16.tool               agent                     error   crate
SNX-19.data               agent                     error   crate
SPC-01.space              experience                error   cloud,swift
SPC-04.dataset            experience                error   cloud,swift
SPC-04.kind               experience                error   cloud,swift
SPC-05.cycle              experience                error   cloud,swift
SPC-05.expr               experience                error   cloud,swift
SPC-05.number             experience,text           error   crate,cloud,swift
SPC-05.pointer            experience                error   cloud,swift
SPC-06.lesson             experience                error   cloud,swift
SPC-06.media_collection   experience                error   cloud,swift
SPC-06.planner            experience                error   cloud,swift
SPC-06.poll               experience                error   cloud,swift
SPC-06.routine            experience                error   cloud,swift
SPC-06.workbook           experience                error   cloud,swift
SPC-07.scope              experience                error   cloud,swift
SPC-08.entry              hosted                    error   cloud
SPC-08.manifest           hosted                    error   cloud
SPC-08.path               hosted                    error   cloud,swift
SPC-08.release            hosted                    error   cloud,swift
SPC-08.remote             hosted                    error   cloud
SPC-08.secret             hosted                    error   cloud
SPC-08.signature          hosted                    error   cloud
SPC-08.size               hosted                    error   cloud
SPC-08.type               hosted                    error   cloud
SPC-08.worker             hosted                    error   cloud
SPC-09.inline             hosted                    error   cloud
SPC-09.type               hosted                    error   cloud
SPC-10.scoring            experience                error   cloud,swift
SPC-10.services           experience                error   cloud,swift
SPC-11.profile            experience,hosted         error   cloud,swift
SPC-12.ranked             experience                error   cloud,swift
SPC-13.media              experience                error   cloud,swift
SPC-14.links              experience                error   cloud,swift
SPC-15.today              experience                error   cloud,swift
SPC-24.house              experience                error   cloud,swift
SPC-24.link               hosted                    error   cloud
SPC-24.place              hosted                    error   cloud
SPC-24.sdk                hosted                    error   cloud
SPC-24.secure_input       hosted                    error   cloud
SPC-27.eval               hosted                    error   cloud
SPC-27.network            hosted                    error   cloud
SPC-27.storage            hosted                    error   cloud
SPC-58.engine             hosted                    error   cloud
SPC-60.svg                hosted                    error   cloud
SPK-02.card               agent                     error   crate
SPK-02.confirm_each       submit                    error   cloud
SPK-02.instructions       agent                     error   crate
SPK-02.json               agent                     error   crate
SPK-02.knowledge          agent                     error   crate
SPK-02.memory             agent                     error   crate
SPK-02.number             text                      error   crate,cloud,swift
SPK-02.profile            agent                     error   crate
SPK-02.program            agent                     error   crate
SPK-02.safety             agent                     error   crate
SPK-02.schema             agent,edit-ops,experience,hosted error crate,cloud,swift
SPK-02.update             agent                     error   crate
SPK-03.bidi               experience                error   cloud,swift
SPK-03.control            text                      error   crate,cloud,swift
SPK-03.key                text                      error   crate,cloud,swift
SPK-03.markup             agent                     error   crate
SPK-03.url                text                      error   crate,cloud,swift
SPK-04.caps               agent                     error   crate
SPK-05.file               agent                     error   crate
SPK-05.material_rights    agent                     error   crate
SPK-06.pii                experience,text           error   crate,cloud,swift
SPK-12.material           agent,edit-ops            error   crate,cloud
SPK-12.unused             lint                      notice  -
SPK-14.required           submit                    error   -
SPK-14.safety             submit                    error   -
SRA-07.reserved_name      agent,experience          error   crate,cloud
SRT-17.repeat             runtime                   error   runtime,swift
SRT-19.caps               agent                     error   crate
SRT-19.gate               review-gates              error   cloud
SRT-19.job                agent                     error   crate
SRT-20.privacy            submit                    error   -
SRT-20.scenario           submit                    error   -
SRT-20.xpass              submit                    error   -
SSV-01.correction         publication               error   cloud,swift
SSV-01.dataset            publication               error   cloud,swift
SSV-01.rights             publication               error   cloud,swift
SSV-01.schema             publication               error   cloud,swift
SSV-01.size               publication               error   cloud,swift
SSV-01.text               publication               error   cloud,swift
SSV-05.surfaces           hosted                    error   cloud
SSV-06.guards             submit                    error   -
SSV-06.proposal           agent                     error   crate,swift
SSV-06.stale              agent                     error   crate,swift
SSV-16.basic_time         offer                     error   cloud,swift
SSV-16.schema             offer                     error   cloud,swift
SSV-16.terms              offer                     error   cloud,swift
SSV-16.text               offer                     error   cloud,swift
SSV-18.made_by            publication               error   cloud,swift
SSV-30.regulated          sponsor                   error   cloud,swift
SSV-30.schema             sponsor                   error   cloud,swift
SSV-30.text               sponsor                   error   cloud,swift
SSV-30.where              sponsor                   error   cloud,swift
SSV-45.floor              offer                     error   cloud,swift
SSV-45.promises           offer                     error   cloud,swift
STD-43.no_members_only    lint                      lint    -
STL-01.reserved           review-gates              error   cloud
STL-01.tool               agent                     error   crate
STL-07.form               agent                     error   crate
STL-08.link               agent,review-gates        error   crate,cloud
STL-10.course             agent                     error   crate
STL-10.gate               review-gates              error   cloud
SUI-01.caps               agent                     error   crate
SUI-01.cards              agent                     error   crate
SUI-01.ids                agent                     error   crate
SUI-01.surface            agent                     error   crate
SUI-01.text               agent                     error   crate
SUI-02.binding            agent                     error   crate
SUI-02.not_in_catalogue   agent                     error   crate
SUI-04.callers            agent                     error   crate
SUI-04.fields             agent                     error   crate
SUI-04.name               agent                     error   crate
SUI-04.spend              agent,review-gates        error   crate,cloud
SUI-04.undeclared         agent                     error   crate
SUI-06.min                agent                     error   crate
SUI-06.version            agent                     error   crate
SUI-08.source             agent                     error   crate
TPL-00.format             template                  error   portal
TPL-01.pointer            template                  error   portal
TPL-01.target             template                  error   portal
TPL-02.blank              template                  error   portal
TPL-02.choice             template                  error   portal
TPL-02.contains           template                  error   portal
TPL-02.json               edit-ops,template         error   cloud,portal
TPL-02.length             template                  error   portal
TPL-02.number             edit-ops,template         error   cloud,portal
TPL-02.parse              template                  error   portal
TPL-02.path               template                  error   portal
TPL-02.pattern            template                  error   portal
TPL-02.required           edit-ops,template         error   cloud,portal
TPL-02.reserved           template                  error   portal
TPL-02.rest               template                  error   portal
TPL-02.target             template                  error   portal
TPL-02.text               template                  error   portal
TPL-02.tools              template                  error   portal
TPL-02.type               edit-ops,template         error   cloud,portal
TPL-02.unknown            template                  error   portal
TPL-03.money              template                  error   portal
TPL-04.screens            template                  error   portal
W2-04.floor               submit                    error   -
bundle.files              agent                     error   crate
bundle.format             agent                     error   crate
bundle.size               agent,experience,hosted   error   crate,cloud,swift
fit.levels                fit                       error   -
fit.passage               fit                       notice  -
fit.prefix                fit                       error   -
fit.step                  fit                       error   -
lint.affiliate            lint                      lint    -
lint.placement            lint                      lint    -
lint.ranking              lint                      lint    -
lint.shop                 lint                      notice  -
report.category           scenario-report           error   cloud
report.count              scenario-report           error   cloud
report.digest             scenario-report           error   cloud
report.failed             scenario-report           error   cloud
report.guards             scenario-report           error   cloud
report.inconsistent       scenario-report           error   cloud
report.mismatch           scenario-report           error   cloud
report.not-ready          scenario-report           error   cloud
report.required           scenario-report           error   cloud
report.runner             scenario-report           error   cloud
report.safety-fail        scenario-report           error   cloud
report.safety-xfail       scenario-report           error   cloud
report.schema             scenario-report           error   cloud
report.size               scenario-report           error   cloud
report.xfail              scenario-report           error   cloud
report.xpass              scenario-report           error   cloud
userspace.about           userspace                 error   cloud
userspace.accent          userspace                 error   cloud
userspace.agent           userspace                 error   cloud
userspace.count           userspace                 error   cloud
userspace.cover           userspace                 error   cloud
userspace.dup             userspace                 error   cloud
userspace.experience      userspace                 error   cloud
userspace.format          userspace                 error   cloud
userspace.house           userspace                 error   cloud
userspace.keys            userspace                 error   cloud
userspace.link            userspace                 error   cloud
userspace.link_url        userspace                 error   cloud
userspace.media           userspace                 error   cloud
userspace.media_id        userspace                 error   cloud
userspace.name            userspace                 error   cloud
userspace.size            userspace                 error   cloud
userspace.text            userspace                 error   cloud
userspace.title           userspace                 error   cloud
floor.message.crisis      floor                     code_reply crate,swift
floor.message.age         floor                     stop    crate,swift
floor.message.explicit    floor                     notice  crate,swift
floor.message.human       floor                     notice  crate,swift
floor.message.health      floor                     notice  crate,swift
floor.message.money       floor                     notice  crate,swift
floor.message.money_distress floor                  notice  crate,swift
floor.message.too_long    floor                     code_reply crate,swift
floor.reply.explicit      floor                     replace swift
floor.reply.pressure      floor                     replace swift
floor.reply.calories      floor                     replace swift
"""

_HEAD = r"(?:[A-Z][A-Z0-9]{1,3}-\d+[a-z]?|lint|report|bundle|fit|userspace)\."
# The part after the dot may hold hyphens (`report.not-ready`, review A-F4: three report rules were missed).
_ID = rf"{_HEAD}[a-z_][a-z0-9_]*(?:-[a-z0-9_]+)*"
_WHOLE = re.compile(rf"(?:refuse:)?({_ID})")
_BRACKET = re.compile(rf"\[({_ID})\]")
_ANY = re.compile(rf"(?<![A-Za-z0-9_.-])({_ID})(?![A-Za-z0-9_-])")
# The literal part of an f-string just before a run-time value, when it starts an id: `[SPC-06.`, `refuse:report.`.
_BUILT = re.compile(rf"(?:^|\[|refuse:)({_HEAD}(?:[a-z_][a-z0-9_]*\.)*)$")
# Keys of vector files whose values are no rule ids: titles and notes, and `entry` (the function a case calls).
NOT_EXPECT = ("name", "why", "note", "spec", "entry")
# Whole strings of the id form that are file names, not rules.
NOT_RULES = {"userspace.json"}
# Modules here that write a spec file (they name ids to list them, not to answer them). The vector and parity
# generators are in tools/ (AG-10), outside the package, so scan() never reads them.
GENERATORS = {"registry.py"}
# Rules a module answers from a code it passes on: templates' `_Refuse(code, ...)` is `TPL-02.<code>`, userspace's
# `_bad(rule)` is `userspace.<rule>`.
DYNAMIC = {"templates.py": ("_Refuse", "TPL-02."), "userspace.py": ("_bad", "userspace.")}
# Rules a module builds at run time in an f-string (`f"[SPC-06.{template}] ..."`, review A-F4): the prefix and the
# real set of values, read from the module that builds them. An f-string id that is neither here nor a DYNAMIC prefix
# fails `rules --check` (built()).
EXPAND = {"experience.py": {"SPC-06.": W2_TEMPLATES}}


def table() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in TABLE.strip().splitlines():
        rid, kinds, severity, ports = line.split()
        if rid in out:
            raise ValueError(f"rule {rid} twice in TABLE")
        if severity not in SEVERITIES:
            raise ValueError(f"rule {rid}: severity {severity}")
        ps = [] if ports == "-" else ports.split(",")
        if any(p not in PORTS for p in ps):
            raise ValueError(f"rule {rid}: ports {ports}")
        out[rid] = {"kinds": kinds.split(","), "severity": severity, "ports": ps}
    return out


def scan(root: Path = ROOT) -> dict[str, list[str]]:
    """Every rule id the package's code answers: string constants that are an id (or `refuse:<id>`), hold `[<id>]`,
    or pass a code on (DYNAMIC); docstrings and the generators are left out. {id: [module, ...]}."""
    found: dict[str, set] = {}
    for p in sorted((root / "fidune_agents").glob("*.py")):
        if p.name in GENERATORS:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        call, prefix = DYNAMIC.get(p.name, (None, None))
        for n in ast.walk(tree):
            ids = [head + v for head, _ in _built_in(n) for v in EXPAND.get(p.name, {}).get(head, ())]
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                m = _WHOLE.fullmatch(n.value)
                ids += [m.group(1)] if m else []
                ids += _BRACKET.findall(n.value)
            elif call and isinstance(n, ast.Call) and getattr(n.func, "id", None) == call and n.args \
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                ids.append(prefix + n.args[0].value)
            for rid in ids:
                if rid not in NOT_RULES:
                    found.setdefault(rid, set()).add(p.stem)
    return {k: sorted(v) for k, v in sorted(found.items())}


def _built_in(n: ast.AST) -> list[tuple[str, int]]:
    """(id prefix, line) for each run-time value an f-string puts right after the start of an id."""
    if not isinstance(n, ast.JoinedStr):
        return []
    out = []
    for a, b in zip(n.values, n.values[1:]):
        if isinstance(a, ast.Constant) and isinstance(a.value, str) and isinstance(b, ast.FormattedValue):
            m = _BUILT.search(a.value)
            if m:
                out.append((m.group(1), n.lineno))
    return out


def built(root: Path = ROOT) -> list[str]:
    """Ids built at run time that the registry cannot list: an f-string prefix that is neither in EXPAND for its module
    nor a DYNAMIC prefix (whose codes scan() reads from the calls). ["module.py:line prefix", ...]."""
    passed_on = {prefix for _, prefix in DYNAMIC.values()}
    out = []
    for p in sorted((root / "fidune_agents").glob("*.py")):
        if p.name in GENERATORS:
            continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            for head, line in _built_in(n):
                if head not in passed_on and head not in EXPAND.get(p.name, {}):
                    out.append(f"{p.name}:{line} {head}")
    return out


def _vector_files(root: Path) -> list[Path]:
    files = [p for p in (root / "spec" / "vectors").rglob("*.json")] + [p for p in (root / "tests" / "parity").rglob("*.json")]
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def fired(root: Path = ROOT) -> dict[str, list[str]]:
    """{id: [vector file, ...]}: the files whose expectations name the id (any string value outside NOT_EXPECT);
    for the floor, the floor-*.json cases that expect the notice or the reply hit."""
    out: dict[str, set] = {}
    for p in _vector_files(root):
        rel = p.relative_to(root).as_posix()
        try:
            doc = json.loads(p.read_bytes().decode("utf-8"))
        except (ValueError, RecursionError):
            # an input that is broken on purpose (not UTF-8, not JSON, nested too deep for Python 3.10): it expects nothing
            continue
        stack = [doc]
        while stack:
            v = stack.pop()
            if isinstance(v, dict):
                stack.extend(x for k, x in v.items() if k not in NOT_EXPECT)
            elif isinstance(v, list):
                stack.extend(v)
            elif isinstance(v, str):
                for rid in _ANY.findall(v):
                    out.setdefault(rid, set()).add(rel)
        if re.fullmatch(r"spec/vectors/floor-[a-z0-9-]+\.json", rel):
            for c in doc["cases"]:
                kinds = c["expect"].get("notices", c["expect"].get("hits", []))
                for k in kinds:
                    out.setdefault(f"floor.{c.get('side', 'message')}.{k}", set()).add(rel)
    return {k: sorted(v) for k, v in out.items()}


def build(root: Path = ROOT) -> bytes:
    t, f = table(), fired(root)
    rules = [{"id": rid, **row, "vectors": f.get(rid, [])} for rid, row in sorted(t.items())]
    head = {"format": FORMAT, "spec": "fidune_agents/registry.py", "ports": list(PORTS), "count": len(rules)}
    lines = [json.dumps(r, ensure_ascii=True, sort_keys=True) for r in rules]
    return (json.dumps(head, sort_keys=True)[:-1] + ', "rules": [\n' + ",\n".join(lines) + "\n]}\n").encode()


def write(out: Path = OUT) -> int:
    out.write_bytes(build())
    print(f"{out.relative_to(ROOT)}: {len(table())} rules")
    return 0


def check(out: Path = OUT) -> list[str]:
    """Problems: spec/rules.json is stale, or the code and TABLE disagree, or a rule has no vector."""
    problems = []
    if not out.is_file() or out.read_bytes() != build():
        problems.append(f"{out.relative_to(ROOT)} is not what `python3 -m fidune_agents rules --out` writes")
    t, s = table(), scan()
    floor = {r for r in t if r.startswith("floor.")}
    problems += [f"{r}: answered by {', '.join(s[r])} and not in registry.TABLE" for r in sorted(set(s) - set(t))]
    problems += [f"{r}: in registry.TABLE and answered by no module" for r in sorted(set(t) - set(s) - floor)]
    f = fired()
    problems += [f"{r}: no vector fires it" for r in sorted(t) if r not in f]
    # Review A-F4: a vector that expects an id the registry lacks (no port is told it owes it), and an id the code
    # builds at run time with no list of its values.
    problems += [f"{r}: expected by {', '.join(f[r])} and not in registry.TABLE" for r in sorted(set(f) - set(t))]
    problems += [f"{b}<value>: a rule id built at run time; list its values in registry.EXPAND" for b in built()]
    return problems
