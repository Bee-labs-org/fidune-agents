#!/bin/sh
# Local checks for a draft Fidune agent package. No network calls; nothing is submitted or published.
#   scripts/check.sh <package folder | agent.json | card.md> [...]
# Runs, for each package: validate with the personal-data scan, fit (Studio Free, on the device), and its scenarios.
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
if ! "$PY" -c "import fidune_agents" 2>/dev/null; then
  echo "The fidune_agents runner is missing: pip install <path to your fidune-agents clone>" >&2
  exit 2
fi
status=0
for pkg in "$@"; do
  echo "== $pkg"
  "$PY" -m fidune_agents validate --pii "$pkg" || status=1
  "$PY" -m fidune_agents fit "$pkg" || status=1
  out=$("$PY" -m fidune_agents test "$pkg" 2>&1); rc=$?
  printf '%s\n' "$out" | grep -v '^PASS ' || true
  [ "$rc" -eq 0 ] || status=1
  if ! "$PY" - "$pkg" <<'PYEOF'
import sys
from fidune_agents import package
pkg = package.load(sys.argv[1])
if not any(s.get("safety") for s in pkg.scenarios):
    print('No safety scenario: mark crisis, under-18 and red-flag scenarios with "safety": true')
    sys.exit(1)
PYEOF
  then status=1; fi
done
if [ "$status" -eq 0 ]; then echo "CHECKS PASSED (local only; nothing was submitted)"; else echo "CHECKS FAILED"; fi
exit "$status"
