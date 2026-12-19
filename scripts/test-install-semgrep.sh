#!/usr/bin/env bash
# install-semgrep.sh: every package comes from the hash lock, and each install attempt is
# bounded and retried, so a stalled download ends in seconds (19 Oct 2026, automancer-ops
# run 39334640234 hung 9m23s). A stub `uv` first on PATH stands in for the real installer.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT/scripts/install-semgrep.sh"
LOCKED="$(sed -n 's/^semgrep==\([^ ]*\).*/\1/p' "$ROOT/requirements/semgrep.txt")"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
mkdir -p "$t/bin"
stub_uv() { printf '#!/bin/sh\n%s\n' "$1" >"$t/bin/uv"; chmod +x "$t/bin/uv"; }
install() {
  PATH="$t/bin:$PATH" SEMGREP_BIN_DIR="$t/out" SEMGREP_VENV="$t/venv" "$SCRIPT" "${1:-$LOCKED}"
}

# The action's default version is the one the lock pins, or every consumer's install fails.
default="$(sed -n "/semgrep-version:/,/default:/s/.*default: '\(.*\)'/\1/p" "$ROOT/action.yml")"
[ "$default" = "$LOCKED" ] || fail "action.yml installs semgrep $default but requirements/semgrep.txt pins $LOCKED"

# A working install takes every package from the hash lock, wheels only, and links the command.
stub_uv "echo \"\$@\" >>\"$t/uv.args\""
install >"$t/ok" 2>&1 || fail "a good install was refused: $(cat "$t/ok")"
grep -q -- "--require-hashes --only-binary :all: -r $ROOT/requirements/semgrep.txt" "$t/uv.args" \
  || fail "install not hash-locked: $(cat "$t/uv.args")"
[ "$(readlink "$t/out/semgrep")" = "$t/venv/bin/semgrep" ] || fail "semgrep command not linked"
grep -q "every package hash-checked (attempt 1)" "$t/ok" || fail "success not reported"

# A version the lock does not pin is refused before anything is downloaded.
rm -f "$t/uv.args"
if install 9.9.9 >"$t/unlocked" 2>&1; then fail "an unlocked version was installed"; fi
grep -q "semgrep 9.9.9 has no hash lock" "$t/unlocked" || fail "refusal not explained: $(cat "$t/unlocked")"
[ ! -e "$t/uv.args" ] || fail "the installer ran for an unlocked version"

# A flaky install that fails once then works is retried.
stub_uv "[ -e $t/flag ] || { touch $t/flag; exit 1; }"
install >"$t/flaky" 2>&1 || fail "a retry did not recover"
grep -q "attempt 2)" "$t/flaky" || fail "flaky install not recovered on attempt 2"

# An installer that hangs (the 19 Oct shape, ignoring TERM) ends in seconds, with a clear message.
# One attempt: the flaky case above already proves the retry.
stub_uv 'trap "" TERM; sleep 120'
start=$SECONDS
if SEMGREP_INSTALL_ATTEMPTS=1 SEMGREP_INSTALL_TIMEOUT=2 install >"$t/stall" 2>&1; then
  fail "a stalled install was reported as success"
fi
elapsed=$((SECONDS - start))
grep -q "attempt 1/1 failed or timed out after 2s" "$t/stall" || fail "stall not bounded and retried: $(cat "$t/stall")"
grep -q "could not install semgrep $LOCKED after 1 attempts" "$t/stall" || fail "failure not reported"
[ "$elapsed" -lt 30 ] || fail "a stalled install took ${elapsed}s"
echo "ok: install hash-locked, unlocked versions refused, bounded per attempt, retried, a stall fails in ${elapsed}s"
