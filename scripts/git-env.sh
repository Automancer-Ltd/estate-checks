# Protection for every git call these actions make in a caller's checkout
# (t44702, t44824). Source this, then call git through `git_safe`.
#
#   . scripts/git-env.sh        (or: source "$GITHUB_ACTION_PATH/scripts/git-env.sh")
#   git_safe rev-parse HEAD
#
# An earlier step can point the checkout's own config at code the pull request
# brings along, and a later git command runs it with the fetch token in its
# environment. The keys reset here:
#
#   core.hooksPath=/dev/null        no hook from the checkout runs
#   core.fsmonitor=false            no fsmonitor program runs on a read
#   credential.helper=              the empty value clears the helper list
#   core.gitProxy=false             no git:// proxy program runs
#   core.askPass=                   no askpass program runs
#   core.alternateRefsCommand=false a fetch advertises an alternate's tips by
#                                   running the command this key names; an empty
#                                   value makes git try to run a nameless
#                                   command instead of disabling it (t44824)
#
# GIT_CONFIG_PARAMETERS is git's private channel for the same pairs and it
# outranks GIT_CONFIG_COUNT, so a parameter naming one of these keys survives
# every -c reset. It is dropped; the token travels through GIT_CONFIG_COUNT,
# which is kept. GIT_ATTR_SOURCE points at the empty tree, so a filter,
# textconv or diff driver a .gitattributes names is never run.
git_safe() {
  unset GIT_CONFIG_PARAMETERS
  export GIT_ATTR_SOURCE=4b825dc642cb6eb9a060e54bf8d69288fbee4904
  command git -c core.hooksPath=/dev/null -c core.fsmonitor=false \
    -c credential.helper= -c core.gitProxy=false -c core.askPass= \
    -c core.alternateRefsCommand=false "$@"
}

# Bound one git call. `timeout` runs a program, not a shell function, so the
# function is exported and `timeout` runs `bash -c` to call it. An unset or empty
# GIT_SAFE_TIMEOUT means no limit.
git_bounded() {
  local seconds="${GIT_SAFE_TIMEOUT:-}" command_timeout
  if [ -n "$seconds" ] && command_timeout="$(command -v timeout 2>/dev/null)" \
     && [ -x "$command_timeout" ]; then
    export -f git_safe
    "$command_timeout" "$seconds" bash -c 'git_safe "$@"' git_bounded "$@"
  else
    git_safe "$@"
  fi
}
