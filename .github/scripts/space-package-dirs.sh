#!/bin/sh
# Prints the package folders under a Space examples root (default examples/space), one per line, for the CI validate
# steps (D-115, 2026-12-22): a folder is a package when it holds a manifest (agent.json, experience.json, space.json
# or hosted.json) directly. Other folders (examples/space/beelabs: pilot Space content, records only) are not
# packages and are not validated here (tests/test_pilot_examples.py checks them).
# Fails (exit 1) when a manifest sits anywhere a top-level package folder does not cover, so no package slips past
# the gate, and when no package folder is found.
#   sh .github/scripts/space-package-dirs.sh [root]
set -u
ROOT=${1:-examples/space}
ROOT=${ROOT%/}
MANIFESTS="agent.json experience.json space.json hosted.json"
if [ ! -d "$ROOT" ]; then echo "space-package-dirs: no folder $ROOT" >&2; exit 1; fi
status=0
found=0
for d in "$ROOT"/*/; do
  [ -d "$d" ] || continue
  d=${d%/}
  for m in $MANIFESTS; do
    if [ -f "$d/$m" ]; then echo "$d"; found=1; break; fi
  done
done
# Every manifest must be directly inside a top-level folder (which is then printed above).
for m in $MANIFESTS; do
  find "$ROOT" -mindepth 3 -type f -name "$m" | while read -r f; do
    echo "space-package-dirs: $f is a manifest outside a top-level package folder; it would not be validated" >&2
    echo bad
  done
done | grep -q bad && status=1
if [ -n "$(find "$ROOT" -maxdepth 1 -type f \( -name agent.json -o -name experience.json -o -name space.json -o -name hosted.json \))" ]; then
  echo "space-package-dirs: a manifest directly in $ROOT is not in a package folder" >&2
  status=1
fi
if [ "$found" -eq 0 ]; then echo "space-package-dirs: no package folder under $ROOT" >&2; status=1; fi
exit "$status"
