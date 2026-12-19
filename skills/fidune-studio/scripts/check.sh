#!/bin/sh
# Local checks for a draft Fidune agent package. No network calls; nothing is submitted or published.
#   scripts/check.sh <package folder | agent.json | card.md> [...]
# Runs, for each package: validate --strict with the personal-data scan (money lints), fit (Studio Free, on the device),
# its scenarios, and the `submit` pre-check (which uploads nothing). Needs Python 3.10 or newer.
set -u
if [ "$#" -eq 0 ]; then
  echo "usage: $0 <package> [<package> ...]" >&2
  exit 2
fi
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
if [ -d "$ROOT/fidune_agents" ]; then  # inside a clone of fidune-agents: use its reference runner
  PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
  export PYTHONPATH
fi
PY=${PYTHON:-python3}
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3.10 or newer is needed and $PY was not found. Install Python 3.10+ (or set PYTHON=/path/to/python3)." >&2
  exit 2
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python 3.10 or newer is needed; $PY is $("$PY" -c 'import platform; print(platform.python_version())'). Set PYTHON=/path/to/python3.10+." >&2
  exit 2
fi
if ! "$PY" -c "import fidune_agents" 2>/dev/null; then
  echo "The fidune_agents runner is missing: pip install <path to your fidune-agents clone>" >&2
  exit 2
fi
status=0
for pkg in "$@"; do
  echo "== $pkg"
  "$PY" -m fidune_agents validate --strict --pii "$pkg" || status=1
  "$PY" -m fidune_agents fit "$pkg" || status=1
  out=$("$PY" -m fidune_agents test "$pkg" 2>&1); rc=$?
  printf '%s\n' "$out" | grep -v '^PASS ' || true
  [ "$rc" -eq 0 ] || status=1
  # The same pre-check staff run before a submit: money lints, the required safety scenarios (crisis, under 18,
  # "are you human?"), no unexpected pass of an xfail scenario, and the code safety floor's pending rules.
  "$PY" -m fidune_agents submit "$pkg" || status=1
done
if [ "$status" -eq 0 ]; then echo "CHECKS PASSED (local only; nothing was submitted)"; else echo "CHECKS FAILED"; fi
exit "$status"
