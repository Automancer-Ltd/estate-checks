#!/usr/bin/env bash
# run.sh <command> <warn|fail|off> <title>: runs one step of an action with the program that came in the same download.
# The program answers 0 for "carry on" and 10 for "fail this job". Anything else means that it is missing or it died, which must never
# look like a clean result: that is a warning, or a failed job where the step is a gate. A check that is switched off has no result to
# spoil, so with "off" it is only said.
home="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
program="$home/bin/${RUNNER_OS:-Linux}-${RUNNER_ARCH:-X64}"
if [ ! -d "$home/bin" ]; then
  why="this commit holds the source and no program. Use Automancer-Ltd/estate-checks@v1, or pin a release commit"
elif [ ! -x "$program" ]; then
  why="there is no program for ${RUNNER_OS:-this system} on ${RUNNER_ARCH:-this processor}"
else
  ACTION_HOME="$home" timeout 600 "$program" "$1"
  code=$?
  [ "$code" -eq 0 ] && exit 0
  [ "$code" -eq 10 ] && exit 1
  why="the program stopped before it had an answer (exit $code)"
fi
on_death=$2
if [ "$on_death" = off ]; then
  echo "$3: $why. The check is switched off, so nothing is lost."
  exit 0
fi
# A gate has nothing to guard where there is nothing for it: no Blood code, or no workflows.
here="${GITHUB_WORKSPACE:-.}"
[ "$1" != blood ] || [ -n "$(find "$here" -name .git -prune -o -name '*.blood' -print -quit 2>&1)" ] || on_death=warn
[ "$1" != installs ] || [ -e "$here/.github/workflows" ] || on_death=warn
level=warning
[ "$on_death" = fail ] && level=error
echo "::$level title=$3::$why"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  printf '## %s\n\n:warning: **The check could not run:** %s\n\n' "$3" "$why" >> "$GITHUB_STEP_SUMMARY"
fi
[ "$on_death" != fail ]
