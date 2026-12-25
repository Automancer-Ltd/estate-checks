#!/usr/bin/env bash
# Tests for tools/prove: whatever is taken away from it, it says what and ends with 11, never like a proof and never like a finding. The repository,
# the downloads and the programs are made up; git is the real one.
set -uo pipefail
tools="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/packed" "$tmp/r/tools" "$tmp/r/scripts"
# Only what is linked here is on this machine.
for t in bash env git tar gzip dirname mktemp chmod rm mkdir mv cat sed head grep sleep cut timeout; do ln -s "$(command -v $t)" "$tmp/bin/$t"; done
fake() { printf '#!/bin/bash\n%s\n' "$2" > "$tmp/bin/$1"; chmod +x "$tmp/bin/$1"; }
for t in actionlint gitleaks; do printf '#!/bin/bash\necho "3 commits scanned."\n' > "$tmp/packed/$t"; done
mkdir "$tmp/packed/v" && cp "$tmp/packed/actionlint" "$tmp/packed/v/shellcheck" && chmod +x "$tmp"/packed/{actionlint,gitleaks,v/shellcheck}
(cd "$tmp/packed" && tar -czf actionlint.tgz actionlint && tar -czf shellcheck.tgz v && tar -czf gitleaks.tgz gitleaks) || exit 1
# The last word is the address or the file, whichever way it is asked.
good_curl="for a in \"\$@\"; do [ \"\$p\" = -o ] && out=\$a; case \$a in https:*) name=\$(echo \"\$a\" | grep -oE 'actionlint|shellcheck|gitleaks' | head -n 1);; esac; p=\$a; done; cat '$tmp/packed/'\$name.tgz > \"\$out\""
# shellcheck disable=SC2016  # it is text for another script
good_sum='for a in "$@"; do last=$a; done; case $last in --quiet) cat > /dev/null;; *) echo "$GITLEAKS_SHA256  $last";; esac'
fresh() { fake curl "$good_curl"; fake sha256sum "$good_sum"; fake blood 'exit 0'; fake clang 'exit 0'; }  # nosemgrep: shell-curl-no-timeout - a made-up curl

cd "$tmp/r" || exit 1
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
git init -q -b main .
cp "$tools/prove" tools/
cp "$tools"/../scripts/{fetch-gitleaks,scan-secrets}.sh scripts/
cat > tools/check <<'CHECK'
#!/bin/bash
[ -z "$CHECK_ENDS" ] || exit "$CHECK_ENDS"
mkdir -p "$1/bin"
printf '#!/bin/bash\necho "checked against $3"\nexit ${PROGRAM_ENDS:-0}\n' > "$1/bin/Linux-X64"; chmod +x "$1/bin/Linux-X64"
CHECK
chmod +x tools/check
git add . && git commit -qm one && git branch base && git checkout -qb work && echo two > two && git add . && git commit -qm two
first="$(git rev-parse base)"
head="$(git rev-parse HEAD)"
git clone -q --bare . "$tmp/hub" && git clone -q --bare . "$tmp/no-main" && git -C "$tmp/no-main" branch -qm main other
git -C "$tmp/hub" branch -qf main "$first"

failed=0
expect() { # <code> <words> <name> [VARIABLE=value...]: runs it as it is now, and says whether it ended so
  local code=0 said wanted="$1" words="$2" name="$3"
  shift 3
  said="$(env -i PATH="$tmp/bin" HOME="$tmp" GITLEAKS_SHA256=made-up GITLEAKS_FETCH_ATTEMPTS=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 \
    GIT_CONFIG_KEY_0="url.$tmp/hub.insteadOf" GIT_CONFIG_VALUE_0=https://github.com/Automancer-Ltd/estate-checks "$@" tools/prove 2>&1)" || code=$?
  if [ "$code" = "$wanted" ] && [[ "$said" == *"$words"* ]] && { [ "$code" = 0 ] || [[ "$said" != *Proved* ]]; }; then echo "ok   $name"; else
    echo "FAIL $name: ended with $code, not $wanted ($words)"; echo "     ${said//$'\n'/$'\n'     }"; failed=1
  fi
}
fresh
expect 0 "checked against $first" "a clean commit is proved, against where it left main"
expect 0 "Proved $head" "and says which one it was"
for t in git curl tar sha256sum blood clang; do
  mv "$tmp/bin/$t" "$tmp/away"
  expect 11 "$t is not on this machine" "no $t"
  mv "$tmp/away" "$tmp/bin/$t"
done
fake curl 'exit 6';                         expect 11 "actionlint could not be fetched" "no download"
fake curl "case \"\$*\" in *shellcheck*) exit 6;; esac; $good_curl"; expect 11 "shellcheck could not be fetched" "no shellcheck"  # nosemgrep: shell-curl-no-timeout - a made-up curl
fake curl "case \"\$*\" in *gitleaks*) exit 6;; esac; $good_curl";   expect 11 "gitleaks could not be fetched" "no gitleaks"  # nosemgrep: shell-curl-no-timeout - a made-up curl
fresh; fake sha256sum 'exit 1';             expect 11 "actionlint could not be fetched" "a download that is something else"
fresh; fake blood 'exit 1';                 expect 11 "the packages could not be fetched" "no packages"
fresh
expect 11 "GitHub did not give the repository" "no answer from GitHub" GIT_CONFIG_KEY_0="url.$tmp/nowhere.insteadOf"
expect 11 "there is no origin/main" "no main to compare with" GIT_CONFIG_KEY_0="url.$tmp/no-main.insteadOf"
echo three > three; expect 11 "no pushed commit holds exactly these files" "a commit that was not pushed"; rm three
expect 11 "" "a proof that could not look" CHECK_ENDS=11
expect 11 "" "a check that could not look" PROGRAM_ENDS=11
expect 1 "" "a proof that failed" CHECK_ENDS=1
expect 1 "" "a check that found something" PROGRAM_ENDS=1
exit $failed
