#!/usr/bin/env bash
# Tests for wait.sh with the real program: test-wait.sh <program>. The cases run side by side and take about five seconds.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
real="$(realpath "$1")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export RUNNER_OS=Linux RUNNER_ARCH=X64 DISK_READY_INTERVAL=0.1

# A machine: a marker folder, and an action folder on the disk that is being swapped.
machine() { mkdir -p "$tmp/$1/lazy" "$tmp/$1/action/disk-ready" "$tmp/$1/action/bin"; cp "$here/wait.sh" "$tmp/$1/action/disk-ready/"; }
install() { cp "$real" "$tmp/$1/action/bin/.new"; mv "$tmp/$1/action/bin/.new" "$tmp/$1/action/bin/Linux-X64"; }
wait_for() { # <machine> <limit>: the exit code, then how long it took and what it said
  local from=$EPOCHREALTIME code=0
  ASCII_LAZY_DIR="$tmp/$1/lazy" DISK_READY_PATH="$tmp/$1" DISK_READY_TIMEOUT="$2" bash "$tmp/$1/action/disk-ready/wait.sh" > "$tmp/$1/said" 2>&1 || code=$?
  echo "$code $(( (${EPOCHREALTIME/./} - ${from/./}) / 1000 )) $(tr '\n' ' ' < "$tmp/$1/said")" > "$tmp/$1/result"
}
expect() { # <machine> <code> <at least ms> <at most ms> <words it says>
  local code ms said
  read -r code ms said < "$tmp/$1/result"
  if [ "$code" = "$2" ] && [ "$ms" -ge "$3" ] && [ "$ms" -le "$4" ] && [[ "$said" == *"$5"* ]]; then echo "ok   $1 (${ms} ms)"; else echo "FAIL $1: exit $code after $ms ms: $said"; touch "$tmp/failed"; fi
}

for m in no-marker-folder ready-at-once arrives still-active never program-missing-then-there program-half-there vanishes-and-returns program-never-there slow-but-in-time limit-is-kept zeros-before no-number too-large below-zero a-command; do machine "$m"; install "$m"; done

rmdir "$tmp/no-marker-folder/lazy"; rm "$tmp/no-marker-folder/action/bin/Linux-X64"
wait_for no-marker-folder 5 &
touch "$tmp/ready-at-once/lazy/hydration-done"
wait_for ready-at-once 5 &
wait_for arrives 5 & (sleep 1.5; touch "$tmp/arrives/lazy/hydration-done") &
touch "$tmp/still-active/lazy/hydration-done" "$tmp/still-active/lazy/active"
wait_for still-active 5 & (sleep 1.5; rm "$tmp/still-active/lazy/active") &
wait_for never 2 &

# The real disk is there from the start, and only the program is not.
m=program-missing-then-there; touch "$tmp/$m/lazy/hydration-done"; rm "$tmp/$m/action/bin/Linux-X64"
wait_for $m 6 & (sleep 1.5; install program-missing-then-there) &
m=program-half-there; touch "$tmp/$m/lazy/hydration-done"; head -c 700000 "$real" > "$tmp/$m/action/bin/Linux-X64"
wait_for $m 6 & (sleep 1.5; install program-half-there) &
# The whole folder goes away while it waits, and comes back later.
m=vanishes-and-returns
wait_for $m 8 & (cd "$tmp/vanishes-and-returns" && sleep 1 && mv action gone && touch lazy/hydration-done && sleep 1.5 && mv gone action) &
m=program-never-there; touch "$tmp/$m/lazy/hydration-done"; rm "$tmp/$m/action/bin/Linux-X64"
wait_for $m 2 &
# The program takes longer to start than the whole limit, on a disk that is ready.
m=slow-but-in-time; touch "$tmp/$m/lazy/hydration-done"
printf '#!/bin/bash\nsleep 3\nexec "%s" "$@"\n' "$real" > "$tmp/$m/action/bin/Linux-X64"
wait_for $m 1 &
wait_for limit-is-kept 3 &
# 010 is ten and not eight, and 08 is a number too.
wait_for zeros-before 08 & (sleep 1.5; touch "$tmp/zeros-before/lazy/hydration-done") &
# None of these may end the wait early.
for m in no-number too-large below-zero a-command; do (sleep 1.5; touch "$tmp/$m/lazy/hydration-done") & done
wait_for no-number "3 minutes" &
wait_for too-large 99999999999999999999 &
wait_for below-zero -5 &
wait_for a-command "a[\$(touch $tmp/a-command/ran)]" &
wait

expect no-marker-folder 0 0 1500 "nothing to wait for"
expect ready-at-once 0 0 1500 "real disk after"
expect arrives 0 1300 4000 "real disk after"
expect still-active 0 1300 4000 "real disk after"
expect never 1 2000 4500 "not hydrated after 2s"
expect program-missing-then-there 0 1300 4500 "real disk after"
expect program-half-there 0 1300 4500 "real disk after"
expect vanishes-and-returns 0 2300 6000 "real disk after"
expect program-never-there 1 2000 4500 "the program that looks at it did not run"
expect slow-but-in-time 0 2900 6000 "real disk after"
expect limit-is-kept 1 3000 5000 "not hydrated after 3s"
expect zeros-before 0 1300 4500 "real disk after"
for m in no-number too-large below-zero a-command; do expect $m 0 1300 4500 "so 180 is used"; done
[ ! -e "$tmp/a-command/ran" ] || { echo "FAIL a-command ran"; exit 1; }
[ ! -e "$tmp/failed" ]
