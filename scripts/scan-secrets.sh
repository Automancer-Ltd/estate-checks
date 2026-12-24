#!/usr/bin/env bash
# Run the pinned gitleaks and fail unless it read at least one commit.
#
# gitleaks 8.30.1 exits 0 and prints "no leaks found" when Git failed and it
# read nothing: a commit or range that is not there, a folder Git refuses
# ("dubious ownership"), or no repository at all. Each time it also prints
# "0 commits scanned." A green step that read nothing is not a scan.
#
# Usage: scan-secrets.sh [gitleaks arguments...]
#   With no arguments, scans this checkout's history: git --redact --no-banner --log-opts=HEAD
#   Anything after is passed straight through, so a repository keeps its own
#   range, config and exit code. A finding fails with gitleaks's own exit code.
#
# The binary is the one on PATH. Install it first with scripts/fetch-gitleaks.sh
# (pinned 8.30.1) and put that directory on PATH.
#
# What it checks, in order:
#   1. gitleaks itself is on PATH (a missing scanner is not a clean scan).
#   2. gitleaks's own exit code (a finding, or a crash).
#   3. the output names an error (a line holding " ERR "), which is how Git's
#      refusal arrives. That fails even when gitleaks exited 0.
#   4. except for `git --staged`, which scans the index and reports
#      "0 commits scanned" even when it did read it: the output must contain
#      "N commits scanned" with N above 0.
set -uo pipefail

staged=0
for arg in "$@"; do
  [ "$arg" = "--staged" ] && staged=1
done

if ! command -v gitleaks >/dev/null 2>&1; then
  echo "scan-secrets: gitleaks is not on PATH, so nothing was scanned" >&2
  exit 1
fi

if [ "$#" -eq 0 ]; then
  set -- git --redact --no-banner --log-opts=HEAD
fi

said="$(NO_COLOR=1 gitleaks "$@" 2>&1)"
code=$?
# Colour codes hide the digits the check below looks for, so drop them. The
# plain text is what gets printed too: a log that names a secret stays redacted
# because gitleaks itself was run with --redact by the caller.
said="$(printf '%s\n' "$said" | sed -E 's/\x1B\[[0-9;]*[A-Za-z]//g')"
printf '%s\n' "$said"
[ "$code" -eq 0 ] || exit "$code"
if grep -q ' ERR ' <<<"$said"; then
  echo "scan-secrets: gitleaks read no commit, so nothing is known about them" >&2
  exit 1
fi
if [ "$staged" -eq 0 ] && ! grep -qE '(^| )[1-9][0-9]* commits scanned' <<<"$said"; then
  echo "scan-secrets: gitleaks read no commit, so nothing is known about them" >&2
  exit 1
fi
