#!/usr/bin/env bash
# scan-secrets.sh refuses a scan that read nothing, and passes one that read commits.
#
# The stand-in gitleaks prints what 8.30.1 prints (measured 24 Dec 2026): exit 0
# and "no leaks found" for a missing commit, a folder Git refuses, and no
# repository at all, each with "0 commits scanned." The real binary then proves
# the same three, plus a clean history, so a stand-in that drifts from gitleaks
# cannot keep the test green.
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
script="$root/scripts/scan-secrets.sh"
# /tmp, not the default: the refused-folder case runs as another user, and the
# default temporary directory sits under a home that user cannot enter.
tmp="$(mktemp -d /tmp/scan-secrets.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
failed=0

say() { printf '%s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1" >&2; failed=1; }

# <expected exit> <name> <what the stand-in prints> <its exit code> [args...]
expect() {
  local want="$1" name="$2" text="$3" its="$4"
  shift 4
  printf '#!/bin/sh\ncat <<'"'"'SAID'"'"'\n%s\nSAID\nexit %s\n' "$text" "$its" >"$tmp/gitleaks"
  chmod +x "$tmp/gitleaks"
  local code=0
  PATH="$tmp:$PATH" "$script" "$@" >/dev/null 2>"$tmp/err" || code=$?
  if [ "$code" = "$want" ]; then
    say "ok   $name"
  else
    fail "$name: exit $code, wanted $want"
    sed 's/^/       /' "$tmp/err" >&2
  fi
}

none='2:08PM INF 0 commits scanned.
2:08PM INF no leaks found'

expect 0 "a clean history, coloured" $'2:08PM \033[32mINF\033[0m \033[1m312 commits scanned.\033[0m
2:08PM INF no leaks found' 0
expect 0 "a clean history" '2:08PM INF 312 commits scanned.
2:08PM INF no leaks found' 0
expect 1 "a secret" '2:08PM INF 312 commits scanned.
2:08PM WRN leaks found: 1' 1
expect 1 "a missing commit" "2:08PM ERR [git] fatal: bad object deadbeef
$none" 0
expect 1 "a folder Git refuses" "2:08PM ERR [git] fatal: detected dubious ownership in repository at '/repo'
$none" 0
expect 1 "no repository" "2:08PM ERR [git] fatal: not a git repository
$none" 0
expect 1 "git failed after some commits" '2:08PM ERR [git] fatal: bad object
2:08PM INF 12 commits scanned.
2:08PM INF no leaks found' 0
expect 1 "nothing said" "" 0
expect 1 "scanned zero commits with no error line" "$none" 0

# git --staged scans the index and says "0 commits scanned" even when it read it,
# so that mode is judged on the error line, not the count.
expect 0 "staged changes, nothing committed yet" '2:08PM INF 0 commits scanned.
2:08PM INF scanned ~2 bytes (2 bytes) in 89ms
2:08PM INF no leaks found' 0 git --staged --redact
expect 1 "staged scan Git refused" "2:08PM ERR [git] fatal: dubious ownership
$none" 0 git --staged --redact

# A repository's own range and config are passed through unchanged.
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >"%s/args"\necho "1:00PM INF 4 commits scanned."\necho "1:00PM INF no leaks found"\n' "$tmp" >"$tmp/gitleaks"
chmod +x "$tmp/gitleaks"
PATH="$tmp:$PATH" "$script" git --redact --config .gitleaks.toml --log-opts='BASE..HEAD' . >/dev/null 2>&1
got="$(cat "$tmp/args")"
want="git --redact --config .gitleaks.toml --log-opts=BASE..HEAD ."
if [ "$got" = "$want" ]; then say "ok   arguments passed through"; else fail "arguments: [$got]"; fi

# No arguments means the default history scan.
PATH="$tmp:$PATH" "$script" >/dev/null 2>&1
got="$(cat "$tmp/args")"
want="git --redact --no-banner --log-opts=HEAD"
if [ "$got" = "$want" ]; then say "ok   default is a history scan"; else fail "default: [$got]"; fi

# A missing gitleaks is a failure, not a clean scan. The stand-in is removed and
# PATH has no other one.
rm -f "$tmp/gitleaks"
code=0
PATH="$tmp:/usr/bin:/bin" "$script" >/dev/null 2>&1 || code=$?
if [ "$code" -ne 0 ]; then say "ok   no gitleaks"; else fail "no gitleaks: exit 0"; fi

# The real binary, where this machine has it. A machine without it still proves
# the decision above; CI has the pin and runs this too.
real="$(command -v gitleaks || true)"
if [ -n "$real" ]; then
  ver="$("$real" version 2>/dev/null || true)"
  case "$ver" in
    *8.30.1*) say "ok   real gitleaks is 8.30.1" ;;
    *) fail "real gitleaks is '$ver', not the pinned 8.30.1" ;;
  esac
  # gitleaks colours its count unless told not to, and a coloured "1" is not the
  # digit the check looks for. CI runs it the same way.
  export NO_COLOR=1

  repo="$tmp/repo"
  git -C "$tmp" init -q "$repo"
  git -C "$repo" config user.email t@example.com
  git -C "$repo" config user.name t
  echo clean >"$repo/f"
  git -C "$repo" add f
  git -C "$repo" commit -qm c

  run_real() { # <dir> [gitleaks args...]
    local dir="$1"
    shift
    (cd "$dir" && "$script" "$@") >"$tmp/out" 2>&1
  }

  code=0
  run_real "$repo" git --staged --redact --no-banner || code=$?
  if [ "$code" -eq 0 ]; then
    say "ok   real binary, staged scan of a clean index"
  else
    fail "real binary, staged scan: exit $code"
    sed 's/^/       /' "$tmp/out" >&2
  fi

  code=0
  run_real "$repo" || code=$?
  if [ "$code" -eq 0 ] && grep -qE '[1-9][0-9]* commits scanned' "$tmp/out"; then
    say "ok   real binary, clean history"
  else
    fail "real binary, clean history: exit $code"
    sed 's/^/       /' "$tmp/out" >&2
  fi

  code=0
  run_real "$repo" git --redact --no-banner --log-opts=deadbeefdeadbeefdeadbeefdeadbeefdeadbeef || code=$?
  if [ "$code" -ne 0 ]; then say "ok   real binary, missing commit"; else fail "real binary, missing commit: exit 0"; fi

  code=0
  run_real "$tmp" || code=$?
  if [ "$code" -ne 0 ]; then say "ok   real binary, no repository"; else fail "real binary, no repository: exit 0"; fi

  # A folder Git refuses. Another user owns nothing here, so Git is told the
  # checkout is not safe: the message is the same one a container prints.
  code=0
  (cd "$repo" && git -c safe.directory= status >/dev/null 2>"$tmp/giterr" || true)
  if grep -q 'dubious ownership' "$tmp/giterr"; then
    (cd "$repo" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='' \
      "$script") >"$tmp/out" 2>&1 || code=$?
    if [ "$code" -ne 0 ] && grep -q 'dubious ownership' "$tmp/out"; then
      say "ok   real binary, folder Git refuses"
    else
      fail "real binary, folder Git refuses: exit $code"
      sed 's/^/       /' "$tmp/out" >&2
    fi
  else
    # This git trusts its owner outright. Prove the refusal as another user.
    if id nobody >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1 \
      && sudo -n -u nobody true 2>/dev/null; then
      chmod -R a+rX "$repo" "$script"
      # nobody can run only what is readable outside this checkout: copy both.
      cp "$real" "$tmp/gitleaks"
      cp "$script" "$tmp/scan-secrets.sh"
      chmod a+rX "$tmp/gitleaks" "$tmp/scan-secrets.sh" "$tmp" "$repo"
      code=0
      sudo -n -u nobody env PATH="$tmp:/usr/bin:/bin" NO_COLOR=1 \
        bash -c "cd '$repo' && '$tmp/scan-secrets.sh'" >"$tmp/out" 2>&1 || code=$?
      # The redirect is the test's, on purpose: nobody cannot write this file.
      if [ "$code" -ne 0 ] && grep -q 'dubious ownership' "$tmp/out"; then
        say "ok   real binary, folder Git refuses"
      else
        fail "real binary, folder Git refuses: exit $code"
        sed 's/^/       /' "$tmp/out" >&2
      fi
    else
      fail "could not make Git refuse a folder, so that case was not run"
    fi
  fi
else
  say "skip real gitleaks: none on PATH"
fi

exit "$failed"
