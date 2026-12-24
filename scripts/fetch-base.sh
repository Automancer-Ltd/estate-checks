#!/usr/bin/env bash
# Fetch a pull request's base commit into the caller's checkout, bounded, so the
# action never depends on a token that actions/checkout left behind (t41533).
#
# The workflow standards check tells every repository to check out with
# persist-credentials: false, so later steps (package install scripts included)
# cannot use the job's token. A shallow checkout of a private repository then has
# no credentials for `git fetch origin <base>`. This script tries the checkout's own
# configuration first, then once more with FETCH_TOKEN passed to git through its
# environment (GIT_CONFIG_COUNT), never on a command line and never in .git/config.
#
# Usage: fetch-base.sh <sha> [--unshallow]
#   --unshallow  when the depth-1 fetch fails, deepen the whole history instead.
# Environment: FETCH_TOKEN (optional; the action passes github.token),
#   FETCH_BASE_TIMEOUT (seconds per git call, default 60), GITHUB_SERVER_URL.
# Exit 0 when the commit is present afterwards, 1 when it is not.
#
# Every git call carries -c core.hooksPath=/dev/null and -c core.fsmonitor=false
# (plus credential.helper=, core.gitProxy=false and core.askPass=): an earlier
# step can point the checkout's config at code the pull request brings along,
# and a fetch would run its reference-transaction hook, fsmonitor program or
# credential helper with the token in its environment (t44702). The token
# itself still travels through GIT_CONFIG_COUNT, appended after these pairs
# by git itself (environment pairs and -c pairs compose; -c wins per key).
set -uo pipefail
# Only the authenticated retry needs a header. Keep the raw token out of
# child environments, including Git's first attempt and its helpers.
export -n FETCH_TOKEN

sha="${1:-}"
mode="${2:-}"
[ -n "$sha" ] || exit 1

export GIT_TERMINAL_PROMPT=0  # a missing credential fails at once instead of waiting
seconds="${FETCH_BASE_TIMEOUT:-60}"

GIT_SAFE=(git -c core.hooksPath=/dev/null -c core.fsmonitor=false \
  -c credential.helper= -c core.gitProxy=false -c core.askPass=)
# Attributes (filters, textconv) come from the empty tree, never the checkout.
export GIT_ATTR_SOURCE=4b825dc642cb6eb9a060e54bf8d69288fbee4904

have() { "${GIT_SAFE[@]}" rev-parse --verify --quiet "${sha}^{commit}" >/dev/null 2>&1; }

bounded() {
  if command -v timeout >/dev/null 2>&1; then
    timeout "$seconds" "$@"
  else
    "$@"
  fi
}

attempt() {
  bounded "${GIT_SAFE[@]}" fetch --no-tags --depth=1 origin "$sha" >/dev/null 2>&1 && have && return 0
  if [ "$mode" = "--unshallow" ] \
     && [ "$("${GIT_SAFE[@]}" rev-parse --is-shallow-repository 2>/dev/null)" = "true" ]; then
    bounded "${GIT_SAFE[@]}" fetch --no-tags --unshallow origin >/dev/null 2>&1 && have && return 0
  fi
  return 1
}

have && exit 0
attempt && exit 0

token="${FETCH_TOKEN:-}"
[ -n "$token" ] || exit 1
basic="$(printf 'x-access-token:%s' "$token" | base64 | tr -d '\n')"
# The runner masks the token itself, not its encoding: mask the header value too.
[ -n "${GITHUB_ACTIONS:-}" ] && echo "::add-mask::${basic}"
server="${GITHUB_SERVER_URL:-https://github.com}"
(
  export GIT_CONFIG_COUNT=1
  export GIT_CONFIG_KEY_0="http.${server%/}/.extraheader"
  export GIT_CONFIG_VALUE_0="AUTHORIZATION: basic ${basic}"
  attempt
)
