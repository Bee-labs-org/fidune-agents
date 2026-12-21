#!/bin/sh
# The staff trial of the skill (BRD-STU STV-34): five standard asks per kind of content, an assistant that has only
# this skill, and a pass rate of at least 4 of 5 per kind without hand edits. A person runs it; it is not CI.
# No network calls; nothing is uploaded.
#
#   scripts/eval-skill.sh                 print how to run the trial
#   scripts/eval-skill.sh <results>       check every answer and print the pass rate per kind
#
# <results>/<id>/ holds what the assistant produced for the ask <id> of evals/*.json (agent-1 … links-5), exactly
# as it handed it back: an agent package folder, an experience folder, a hosted kit (bundle/ + entry/) or a Space
# folder; for a materials or edit task, either the changed package folder or <results>/<id>/plan.json (a
# fidune.edit-plan.v1 plan, the builder door), applied to the task's start package and checked. A Space the answer needs goes in <results>/<id>/space/ (checked with --space). The person writes the
# file <results>/<id>/HAND_EDITS when they had to change anything by hand (that answer fails), and
# <results>/<id>/APP_FAIL when the draft did not work in the app's test (that answer fails too).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
CHECK="$HERE/check.sh"
EVALS=$(ls "$HERE/../evals/"*.json | head -n 1)
PY=${PYTHON:-python3}
if [ "$#" -eq 0 ]; then
  cat <<'TXT'
Fidune Studio skill: staff trial (STV-34)

1. Give a fresh assistant session only this skill folder (skills/fidune-studio) and a clone of fidune-agents.
2. For each ask in evals/*.json, start a new conversation, paste the ask as written, answer its questions as a
   creator would, and save what it hands back in <results>/<id>/ (see the header of this script for the layout).
   Do not edit the files. If you had to, write <results>/<id>/HAND_EDITS with what you changed.
3. Open each passing draft in the app's test (the preview on the iPhone); write <results>/<id>/APP_FAIL if it fails.
4. Run: scripts/eval-skill.sh <results>. A kind passes with at least 4 of its 5 asks. Record the table, the skill
   version and the assistant used in the trial notes.
TXT
  exit 0
fi
RESULTS=$1
if [ ! -d "$RESULTS" ]; then echo "no such folder: $RESULTS" >&2; exit 2; fi
"$PY" -c 'import json, sys
doc = json.load(open(sys.argv[1], encoding="utf-8"))
for kind, asks in list(doc["kinds"].items()) + list(doc.get("tasks", {}).items()):
    for a in asks:
        print(kind.replace(" ", "_") + " " + a["id"])' "$EVALS" > "${TMPDIR:-/tmp}/fidune-evals.$$" || exit 2
summary=""
all_ok=0
last=""
pass=0
total=0
flush() {
  if [ -n "$last" ]; then
    verdict="PASS"
    [ "$pass" -ge 4 ] || { verdict="FAIL"; all_ok=1; }
    summary="$summary$(printf '%-16s %d of %d  %s' "$last" "$pass" "$total" "$verdict")
"
  fi
}
while read -r kind id; do
  if [ "$kind" != "$last" ]; then flush; last=$kind; pass=0; total=0; fi
  total=$((total + 1))
  dir="$RESULTS/$id"
  if [ ! -d "$dir" ]; then echo "$id: no answer"; continue; fi
  if [ -e "$dir/HAND_EDITS" ]; then echo "$id: hand edits"; continue; fi
  if [ -e "$dir/APP_FAIL" ]; then echo "$id: failed in the app"; continue; fi
  item=$dir
  if [ -f "$dir/plan.json" ]; then
    # Fidune's builder door: a plan of typed edit ops (rules/edit-ops.md), applied to the task's start package.
    rm -rf "$dir/applied"
    if ! "$PY" -m fidune_agents.skill_files eval-plan "$EVALS" "$id" "$dir/plan.json" "$dir/applied" > "$dir/plan.log" 2>&1; then
      echo "$id: plan refused or off the request (see $dir/plan.log)"; continue
    fi
    item=$dir/applied
  fi
  if [ -d "$dir/space" ] && [ -f "$dir/space/space.json" ]; then
    set -- --space "$dir/space"
  else
    set --
  fi
  if sh "$CHECK" "$@" "$item" > "$dir/check.log" 2>&1; then
    echo "$id: checks passed"
    pass=$((pass + 1))
  else
    echo "$id: checks failed (see $dir/check.log)"
  fi
done < "${TMPDIR:-/tmp}/fidune-evals.$$"
flush
rm -f "${TMPDIR:-/tmp}/fidune-evals.$$"
printf '\n%s' "$summary"
if [ "$all_ok" -eq 0 ]; then echo "STV-34 PASSED (every kind at least 4 of 5)"; else echo "STV-34 NOT YET (a kind below 4 of 5)"; fi
exit "$all_ok"
