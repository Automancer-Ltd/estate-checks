#!/usr/bin/env bash
# Waits until a virtual machine's real disk has arrived. Anywhere else there is nothing to wait for, and no program is needed to say so.
#
# The program that looks at the disk lies on that disk, so for a while it may be missing, half there or gone again. Only its own
# "ready" (exit 0) ends the wait early, and only the time limit ends it in failure. Everything else means: look again.
#
# Settings: DISK_READY_TIMEOUT seconds (180), DISK_READY_PATH (the workspace), DISK_READY_INTERVAL seconds (0.5), DISK_READY_HANG seconds (30),
# ASCII_LAZY_DIR.
set -uo pipefail
dir="${ASCII_LAZY_DIR:-/var/lib/ascii-lazy}"
path="${DISK_READY_PATH:-${GITHUB_WORKSPACE:-$HOME}}"
limit="${DISK_READY_TIMEOUT:-180}"
program="${DISK_READY_PROGRAM:-$(dirname "${BASH_SOURCE[0]}")/../bin/${RUNNER_OS:-Linux}-${RUNNER_ARCH:-X64}}"

if [ ! -d "$dir" ]; then
  echo "disk-ready: no $dir, nothing to wait for"
  exit 0
fi

# A number the shell can count with, up to eleven days. Anything else would end the wait at once, or never.
if [[ "$limit" =~ ^0*([0-9]{1,6})$ ]]; then
  limit="${BASH_REMATCH[1]}"
else
  echo "::warning::disk-ready: the timeout is not a whole number of seconds up to 999999, so 180 is used"
  limit=180
fi

SECONDS=0
# A look that hangs is stopped 30 seconds after the limit, as the whole step always was.
until timeout "$((limit - SECONDS + ${DISK_READY_HANG:-30}))" "$program" disk "$dir" "$path" "$SECONDS" 2>/dev/null; do
  code=$?
  # SECONDS can be up to a second ahead, so equal is not yet over.
  if [ "$SECONDS" -gt "$limit" ]; then
    why="workspace disk not hydrated after ${limit}s"
    # 3 is the program's own "not yet".
    [ "$code" -eq 3 ] || why="$why, and the program that looks at it did not run (exit $code)"
    echo "::error::disk-ready: $why" >&2
    exit 1
  fi
  sleep "${DISK_READY_INTERVAL:-0.5}"
done
