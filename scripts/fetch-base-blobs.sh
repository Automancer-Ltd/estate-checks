#!/usr/bin/env bash
# In a partial clone, fetch every blob of a pull request's base tree that the clone
# omitted, in one request, before fallow audits against that base (t41677).
#
# actions/checkout makes a sparse checkout a partial clone (--filter=blob:none), so
# files outside the sparse patterns have no blobs locally. `fallow audit` writes the
# whole base tree into a temporary worktree with `git cat-file --batch`, and Git then
# fetches each missing blob lazily, a few at a time. On automancer-auto (about 4,800
# omitted blobs under plans/) every pull request's audit hit its 180 s limit: a local
# reproduction made 1,357 separate fetches in 240 s. One batched fetch takes about 2 s.
#
# Tries the checkout's own Git configuration first, then once more with FETCH_TOKEN
# passed through the environment (GIT_CONFIG_COUNT), as scripts/fetch-base.sh does:
# never on a command line and never in .git/config.
#
# Usage: fetch-base-blobs.sh <sha>
# Environment: FETCH_TOKEN (optional), FETCH_BASE_TIMEOUT (seconds per git call,
#   default 60), GITHUB_SERVER_URL.
# Exit 0 when nothing of the base tree is missing afterwards (including a full clone),
# 1 when blobs are still missing.
#
# Every git call carries the same protection as scripts/fetch-base.sh
# (core.hooksPath=/dev/null, core.fsmonitor=false, credential.helper=,
# core.gitProxy=false, core.askPass=, attributes from the empty tree): the
# authenticated fetch runs a checkout hook or helper with the token in its
# environment otherwise (t44702).
set -uo pipefail
# Only the authenticated retry needs a header. Keep the raw token out of
# child environments, including Git's first attempt and its helpers.
export -n FETCH_TOKEN

sha="${1:-}"
[ -n "$sha" ] || exit 1

GIT_SAFE=(git -c core.hooksPath=/dev/null -c core.fsmonitor=false \
  -c credential.helper= -c core.gitProxy=false -c core.askPass=)
# Attributes (filters, textconv) come from the empty tree, never the checkout.
export GIT_ATTR_SOURCE=4b825dc642cb6eb9a060e54bf8d69288fbee4904

# A full clone has every blob already.
[ "$("${GIT_SAFE[@]}" config --get remote.origin.promisor 2>/dev/null)" = "true" ] || exit 0

export GIT_TERMINAL_PROMPT=0  # a missing credential fails at once instead of waiting
seconds="${FETCH_BASE_TIMEOUT:-60}"
list="$(mktemp)"
trap 'rm -f "$list"' EXIT

bounded() {
  if command -v timeout >/dev/null 2>&1; then
    timeout "$seconds" "$@"
  else
    "$@"
  fi
}

# Writes the base tree's missing blob ids to $list. GIT_NO_LAZY_FETCH keeps the check
# itself from fetching the blobs one by one.
missing() {
  "${GIT_SAFE[@]}" ls-tree -r --full-tree --format='%(objecttype) %(objectname)' "$sha" 2>/dev/null \
    | awk '$1 == "blob" { print $2 }' \
    | GIT_NO_LAZY_FETCH=1 "${GIT_SAFE[@]}" cat-file --batch-check='%(objectname)' 2>/dev/null \
    | awk '$2 == "missing" { print $1 }' >"$list"
}

fetch() {
  bounded "${GIT_SAFE[@]}" -c fetch.negotiationAlgorithm=noop fetch origin --no-tags --no-write-fetch-head \
    --recurse-submodules=no --filter=blob:none --stdin <"$list" >/dev/null 2>&1
}

missing
[ -s "$list" ] || exit 0
count="$(wc -l <"$list" | tr -d ' ')"

done_ok() {
  missing
  if [ ! -s "$list" ]; then
    echo "Fetched the $count blob(s) of the base tree that this partial clone omitted."
    exit 0
  fi
}

fetch && done_ok

token="${FETCH_TOKEN:-}"
if [ -n "$token" ]; then
  basic="$(printf 'x-access-token:%s' "$token" | base64 | tr -d '\n')"
  # The runner masks the token itself, not its encoding: mask the header value too.
  [ -n "${GITHUB_ACTIONS:-}" ] && echo "::add-mask::${basic}"
  server="${GITHUB_SERVER_URL:-https://github.com}"
  (
    export GIT_CONFIG_COUNT=1
    export GIT_CONFIG_KEY_0="http.${server%/}/.extraheader"
    export GIT_CONFIG_VALUE_0="AUTHORIZATION: basic ${basic}"
    fetch
  ) && done_ok
fi

echo "Could not fetch the $count blob(s) of the base tree that this partial clone omitted."
exit 1
