#!/usr/bin/env bash
# Tests for scan-secrets, with a gitleaks that says what the real one says (8.30.1).
set -uo pipefail
tools="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
failed=0
expect() { # <exit code> <name> <what gitleaks says> <its exit code>
  printf '#!/bin/sh\ncat <<"SAID"\n%s\nSAID\nexit %s\n' "$3" "$4" > "$tmp/gitleaks"
  chmod +x "$tmp/gitleaks"
  local code=0
  PATH="$tmp:$PATH" "$tools/scan-secrets" > /dev/null 2>&1 || code=$?
  if [ $code = "$1" ]; then echo "ok   $2"; else echo "FAIL $2: exit $code"; failed=1; fi
}
none='2:08PM INF 0 commits scanned.
2:08PM INF no leaks found'
expect 0 "commits, and no secret" '2:08PM INF 312 commits scanned.
2:08PM INF no leaks found' 0
expect 1 "a secret" '2:08PM INF 312 commits scanned.
2:08PM WRN leaks found: 1' 1
expect 1 "no repository" "2:08PM ERR [git] fatal: not a git repository
$none" 0
expect 1 "no commit" "$none" 0
expect 1 "git failed half way" '2:08PM ERR [git] fatal: bad object
2:08PM INF 12 commits scanned.
2:08PM INF no leaks found' 0
expect 1 "nothing said" "" 0
rm "$tmp/gitleaks"
code=0
PATH="$tmp:/usr/bin:/bin" "$tools/scan-secrets" > /dev/null 2>&1 || code=$?
if [ $code != 0 ] || command -v gitleaks > /dev/null; then echo "ok   no gitleaks"; else echo "FAIL no gitleaks"; failed=1; fi
exit $failed
