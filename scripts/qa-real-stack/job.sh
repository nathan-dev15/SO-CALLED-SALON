#!/usr/bin/env bash
# Hand one command line to the running stack (stack.py) and print its output. The command runs with the
# stack's environment (secrets stay there). Usage: job.sh <state-dir> <command line...>
set -u
state="$1"; shift
id="j$(date +%s%N)"
printf '%s' "$*" > "$state/jobs/$id.tmp"
mv "$state/jobs/$id.tmp" "$state/jobs/$id.job"
while [ ! -f "$state/jobs/$id.done" ]; do sleep 1; done
cat "$state/jobs/$id.out"
code="$(cat "$state/jobs/$id.done")"
rm -f "$state/jobs/$id".*
exit "$code"
