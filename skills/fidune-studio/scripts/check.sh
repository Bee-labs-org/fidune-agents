#!/bin/sh
# Local checks for every kind of Fidune Space content the skill drafts. No network calls; nothing is uploaded,
# submitted or published.
#   scripts/check.sh [--space <space folder>] <item> [<item> ...]
# An item is one of:
#   an agent package (folder, agent.json or card.md): validate --strict --pii (money lints), fit (Studio Free, on the
#     device), its scenarios, and the `submit` pre-check (which uploads nothing);
#   an experience or a Space (folder with experience.json or space.json): validate --strict --pii (a template
#     experience previews locally with `fidune-agents preview <folder>`; this script does not start it);
#   a personal Space doc (STD-84: a .json file whose format is fidune.userspace.v1, or a folder with userspace.json):
#     validate --strict --pii (the server's userspace.* rules); the owner enters it in the app, nothing is uploaded;
#   a launch kit (SGR-03: a .json file whose format is fidune.launch-kit.v1, or a folder with launch-kit.json):
#     validate --strict --pii (SGR-03.* rule ids); it stays on the creator's computer, nothing is sent;
#   a Space record (a publication or an offer: a .json file whose format is fidune.publication.v1 or fidune.offer.v1,
#     or a folder with publication.json or offer.json): validate --strict --pii (the server's rule ids);
#   a hosted bundle (folder with hosted.json: a game, a tool or a house): validate (the upload checks, the same rule
#     ids as the server) and preview --check (the local preview's checks, nothing served);
#   a hosted kit (folder with bundle/hosted.json and entry/experience.json, as the starters): both of the above, and
#     the entry must name this bundle's digest (SPC-08.release).
# With --space, the Space is validated too and every entry and house item must be one of its experiences.
# Needs Python 3.10 or newer. Python runs from the skill's own folder, with every path made absolute first: run from the
# creator's folder, `python3 -m` would put that folder first on the import path, and a file there named like a module
# (`json.py`, a `fidune_agents/` folder) would run instead (review AG-9). Python 3.11+ also gets -P (no such path).
set -u
SPACE=""
if [ "${1:-}" = "--space" ]; then
  if [ "$#" -lt 2 ]; then echo "usage: $0 [--space <space folder>] <item> [<item> ...]" >&2; exit 2; fi
  SPACE=$2
  shift 2
fi
if [ "$#" -eq 0 ]; then
  echo "usage: $0 [--space <space folder>] <item> [<item> ...]" >&2
  exit 2
fi
HERE=$(cd "$(dirname "$0")" && pwd)
SKILL_ROOT=$(cd "$HERE/.." && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
abs() { case "$1" in /*) printf '%s' "$1" ;; *) printf '%s/%s' "$PWD" "$1" ;; esac; }
[ -n "$SPACE" ] && SPACE=$(abs "$SPACE")
n=$#
for item in "$@"; do set -- "$@" "$(abs "$item")"; done
shift "$n"
case "${PYTHON:-}" in /*|"") ;; */*) PYTHON=$(abs "$PYTHON") ;; esac  # a relative PYTHON=venv/bin/python3
cd "$SKILL_ROOT" || exit 2
# Inside a clone of fidune-agents, use its reference runner. A clone only when $ROOT/skills/fidune-studio is this very
# skill folder and $ROOT/pyproject.toml names the project fidune-agents (audit13 B6: a skill installed at
# <project>/skills made ROOT the creator's project, and a `fidune_agents/` folder there ran). The name is the one of the
# [project] table (audit14 C2: another table, a package source of a creator's project, may carry the same name).
in_clone() {
  [ -d "$ROOT/skills/fidune-studio" ] && [ -d "$ROOT/fidune_agents" ] && [ -f "$ROOT/pyproject.toml" ] || return 1
  [ "$(cd "$ROOT/skills/fidune-studio" && pwd -P)" = "$(cd "$SKILL_ROOT" && pwd -P)" ] || return 1
  awk '/^\[/ { p = ($0 == "[project]") } p && $0 == "name = \"fidune-agents\"" { ok = 1 } END { exit !ok }' "$ROOT/pyproject.toml"
}
if in_clone; then
  PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
  export PYTHONPATH
fi
PY=${PYTHON:-python3}
if "$PY" -P -c '' 2>/dev/null; then PY_SAFE=-P; else PY_SAFE=""; fi
# shellcheck disable=SC2086 # PY_SAFE is one flag or empty
py() { "$PY" $PY_SAFE "$@"; }
runs_here() {  # this Python is 3.10+ and has the runner
  command -v "$PY" >/dev/null 2>&1 && "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null \
    && py -c "import fidune_agents" 2>/dev/null
}
if runs_here; then
  run() { py -m fidune_agents "$@"; }
elif [ -z "${PYTHON:-}" ] && command -v fidune-agents >/dev/null 2>&1; then  # pipx install: it brings its own Python
  run() { fidune-agents "$@"; }
else
  if ! command -v "$PY" >/dev/null 2>&1; then
    echo "Python 3.10 or newer is needed and $PY was not found. Install Python 3.10+ (or set PYTHON=/path/to/python3)." >&2
    exit 2
  fi
  if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Python 3.10 or newer is needed; $PY is $("$PY" -c 'import platform; print(platform.python_version())'). Set PYTHON=/path/to/python3.10+." >&2
    exit 2
  fi
  echo "The fidune_agents runner is missing: pipx install fidune-agents as CREATORS.md says, or pip install <path to your fidune-agents clone>" >&2
  exit 2
fi
status=0
if [ -n "$SPACE" ]; then
  echo "== $SPACE (Space)"
  run validate --strict --pii "$SPACE" || status=1
fi
hosted() {  # $1 = bundle folder, $2 = entry folder or ""
  run validate "$1" || status=1
  if [ -n "$2" ] && [ -n "$SPACE" ]; then
    run preview --check "$1" --experience "$2" --space "$SPACE" || status=1
  elif [ -n "$2" ]; then
    run preview --check "$1" --experience "$2" || status=1
  elif [ -n "$SPACE" ]; then
    run preview --check "$1" --space "$SPACE" || status=1
  else
    run preview --check "$1" || status=1
  fi
}
for item in "$@"; do
  if [ -d "$item" ] && [ -f "$item/bundle/hosted.json" ]; then
    echo "== $item (hosted kit)"
    if [ -f "$item/entry/experience.json" ]; then
      run validate --strict --pii "$item/entry" || status=1
      hosted "$item/bundle" "$item/entry"
    else
      echo "  - entry/experience.json is missing: a Space lists a hosted bundle through its entry"
      status=1
      hosted "$item/bundle" ""
    fi
  elif [ -d "$item" ] && [ -f "$item/hosted.json" ]; then
    echo "== $item (hosted bundle)"
    hosted "$item" ""
  elif [ -d "$item" ] && { [ -f "$item/experience.json" ] || [ -f "$item/space.json" ]; }; then
    echo "== $item (experience)"
    run validate --strict --pii "$item" || status=1
  elif { [ -d "$item" ] && [ -f "$item/userspace.json" ]; } || \
       { [ -f "$item" ] && grep -Eq '"format"[[:space:]]*:[[:space:]]*"fidune\.userspace\.v1"' "$item"; }; then
    echo "== $item (personal Space: the owner enters it in the Fidune app; nothing is uploaded)"
    run validate --strict --pii "$item" || status=1
  elif { [ -d "$item" ] && [ -f "$item/launch-kit.json" ]; } || \
       { [ -f "$item" ] && grep -Eq '"format"[[:space:]]*:[[:space:]]*"fidune\.launch-kit\.v1"' "$item"; }; then
    echo "== $item (launch kit: the creator posts it; Fidune never does)"
    run validate --strict --pii "$item" || status=1
  elif { [ -d "$item" ] && { [ -f "$item/publication.json" ] || [ -f "$item/offer.json" ]; }; } || \
       { [ -f "$item" ] && grep -Eq '"format"[[:space:]]*:[[:space:]]*"fidune\.(publication|offer)\.v1"' "$item"; }; then
    echo "== $item (Space record)"
    run validate --strict --pii "$item" || status=1
  else
    echo "== $item"
    run validate --strict --pii "$item" || status=1
    run fit "$item" || status=1
    out=$(run test "$item" 2>&1); rc=$?
    printf '%s\n' "$out" | grep -v '^PASS ' || true
    [ "$rc" -eq 0 ] || status=1
    # The same pre-check staff run before a submit: money lints, the required safety scenarios (crisis, under 18,
    # "are you human?"), no unexpected pass of an xfail scenario, and the code safety floor's pending rules.
    run submit "$item" || status=1
  fi
done
if [ "$status" -eq 0 ]; then echo "CHECKS PASSED (local only; nothing was uploaded, submitted or published)"; else echo "CHECKS FAILED"; fi
exit "$status"
