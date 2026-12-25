#!/usr/bin/env bash
# Tests for verify-release, with a made-up repository whose build only copies a file: what must be proved here is the comparison.
set -uo pipefail
tools="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
unset SOURCE_COMMIT SOURCE_BRANCH
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
git init -q -b main "$tmp/r" && cd "$tmp/r" || exit 1
mkdir tools
cp "$tools/verify-release" "$tools/release" tools/
cat > tools/build <<'BUILD'
#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
[ -e packages ] || [ -n "${HERE:-}" ] || { echo "no packages were fetched" >&2; exit 1; }
mkdir -p "$1/bin"
echo program > "$1/bin/Linux-X64"; chmod +x "$1/bin/Linux-X64"
cp README.md "$1/"
echo "${SOURCE_COMMIT:-$(git rev-parse HEAD)}" > "$1/SOURCE"
BUILD
chmod +x tools/build
# A compiler that only fetches: the rebuild has to do that itself, for a clean machine has no packages.
mkdir "$tmp/bin"
# shellcheck disable=SC2016 # the words are for the script it writes
printf '#!/bin/sh\n[ "$1 $2" != "pkg fetch" ] || touch packages\n' > "$tmp/bin/blood"; chmod +x "$tmp/bin/blood"
PATH="$tmp/bin:$PATH"
echo hello > README.md
git add . && git commit -qm source
git update-ref refs/remotes/origin/main HEAD
source="$(git rev-parse HEAD)"
HERE=1 tools/release > /dev/null || exit 1
good="$(git rev-parse release)"

changed() { # <parent> <command>: the good release with something changed, as a commit
  rm -rf "$tmp/w" && mkdir "$tmp/w" && git archive "$good" | tar -x -C "$tmp/w"
  (cd "$tmp/w" && eval "$2")
  GIT_INDEX_FILE="$tmp/index" git read-tree --empty
  GIT_INDEX_FILE="$tmp/index" git --work-tree="$tmp/w" add -Af . 
  git commit-tree "$(GIT_INDEX_FILE="$tmp/index" git write-tree)" -p "$1" -m changed
}
failed=0
expect() { # <proved|words of the refusal> <name> <commit>
  local said code=0
  said="$(tools/verify-release "$3" 2>&1)" || code=$?
  if [ "$1" = proved ] && [ $code = 0 ] && [[ "$said" == *PROVED:* ]]; then echo "ok   $2"
  elif [ "$1" != proved ] && [ $code != 0 ] && [[ "$said" == *"NOT PROVED: "*"$1"* ]]; then echo "ok   $2"
  else echo "FAIL $2: exit $code: $said"; failed=1; fi
}
expect proved "an honest release" "$good"
expect "the files above differ" "one changed byte in a program" "$(changed "$source" 'echo Program > bin/Linux-X64')"
expect "the files above differ" "a file nobody expects" "$(changed "$source" 'echo x > bin/more')"
expect "the files above differ" "a missing file" "$(changed "$source" 'rm README.md')"
expect "the files above differ" "a program that may not run" "$(changed "$source" 'chmod -x bin/Linux-X64')"
expect "the files above differ" "a link in place of a file" "$(changed "$source" 'rm README.md; ln -s SOURCE README.md')"
expect "does not sit directly" "a release on another commit" "$(changed "$good" true)"
expect "names no source commit" "a commit that is no release" "$source"
expect "is not here" "a name nobody knows" v9.9.9
expect "does not hold a commit" "a source that is no commit" "$(changed "$source" 'echo main > SOURCE')"
# A build that makes nothing, and a release of it.
sed -i 's/^echo program.*/true/' tools/build && git commit -qam "builds no program" && git update-ref refs/remotes/origin/main HEAD && HERE=1 tools/release > /dev/null
expect "made no program" "a build that made nothing" release
# Source that was never on main.
echo evil > README.md && git commit -qam "not reviewed" && HERE=1 tools/release > /dev/null
expect "is not on origin/main" "source that is not on main" release
exit $failed
