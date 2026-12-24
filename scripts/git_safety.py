#!/usr/bin/env python3
"""Keep a checkout's own git configuration from running its code in our steps.

An earlier step of a consumer job can point `core.hooksPath` at a folder the
pull request brings along. Every later `git fetch` then runs that folder's
`reference-transaction` hook with the fetch token in its environment
(GIT_CONFIG_VALUE_n carries the AUTHORIZATION header), because that hook is
part of fetching, not of committing. The same config can name a credential
helper, a git proxy or an askpass program, and a fsmonitor program runs on
plain reads (`ls-files`). Measured 24 Dec 2026 (t44702); the fix is the same
for every git call these actions make in a checkout, token or no token:

- `core.hooksPath=/dev/null` — no hook from the checkout runs;
- `core.fsmonitor=false` — no fsmonitor program from the config runs;
- `credential.helper=` — the empty value resets the helper list, so a helper
  the config named never sees the token (a helper named after the reset, by
  our own command line, would still run; we never name one);
- `core.gitProxy=false` — the proxy program a config named for `git://`
  remotes never runs (an empty value does not disable it);
- `core.askPass=` — the askpass program a config named never runs;
- `core.alternateRefsCommand=false` — a fetch advertises tips from an alternate
  by running the command this key names, with the fetch's environment, so a
  checkout that sets it runs that program with the token (t44824). An empty
  value does not disable it: git then tries to run a command with no name and
  warns. `false` names no command and warns nothing.

`GIT_CONFIG_PARAMETERS` is removed. It is git's private channel for the same
key/value pairs and it outranks `GIT_CONFIG_COUNT`: an earlier step can set
`core.alternateRefsCommand` there and neither our `-c` resets nor the token
pair displace it, because a parameter and a `-c` pair are both command line
and the parameter is applied last. The token itself travels through
`GIT_CONFIG_COUNT`, which is kept. Measured on git 2.53, 24 Dec 2026.

`GIT_ATTR_SOURCE` is set to the empty tree, so attribute lookup (filters,
textconv, diff drivers named by a pull request's `.gitattributes` or by
`.git/info/attributes`) finds nothing: git reads no filter program for a
worktree diff or a checkout. Committed diffs never ran filters; this closes
the dirty-worktree and worktree-creating paths as well.

This module is imported by path from its sibling scripts (generate-summary,
shared-lint, shared-fallow, workflow-standards) and by tier/classify.py,
which runs with `python3 -I` and so cannot import from the checkout. The
protection itself is git's environment configuration, appended after any
pairs already present, so callers that pass the fetch token through
GIT_CONFIG_COUNT keep working: our pairs only reset the keys above.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

# The empty tree: an object every repository holds by construction, in both
# SHA-1 and SHA-256 object formats. A digest that names no tree is also
# accepted by git (attributes then simply find nothing), verified 24 Dec 2026.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

_PROTECT: tuple[tuple[str, str], ...] = (
    ("core.hooksPath", "/dev/null"),
    ("core.fsmonitor", "false"),
    ("credential.helper", ""),
    ("core.gitProxy", "false"),
    ("core.askPass", ""),
    ("core.alternateRefsCommand", "false"),
)

# The same keys as command-line `-c` pairs, for shell call sites.
GIT_ARGS: tuple[str, ...] = tuple(f"{key}={value}" for key, value in _PROTECT)


def git_prefix() -> list[str]:
    """`git -c ...` arguments that carry the protection."""
    prefix = ["git"]
    for pair in GIT_ARGS:
        prefix += ["-c", pair]
    return prefix


def protected_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment with the protection appended to any GIT_CONFIG_* pairs.

    Pairs already present keep their order and the fetch token's
    `http.<server>/.extraheader` among them still works; the protection pairs
    come last, so they win for the keys they reset. A malformed existing
    block (a count with a missing pair) is dropped rather than misaligned.
    """
    env = dict(os.environ if base is None else base)
    pairs: list[tuple[str, str]] = []
    try:
        count = int(env.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        count = 0
    for index in range(max(count, 0)):
        key = env.get(f"GIT_CONFIG_KEY_{index}")
        value = env.get(f"GIT_CONFIG_VALUE_{index}")
        if key is None or value is None:
            pairs = []
            break
        pairs.append((key, value))
    pairs.extend(_PROTECT)
    env["GIT_CONFIG_COUNT"] = str(len(pairs))
    for index, (key, value) in enumerate(pairs):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    env.pop("GIT_CONFIG_PARAMETERS", None)
    env["GIT_ATTR_SOURCE"] = EMPTY_TREE
    return env


def run_env() -> dict[str, str]:
    """`protected_env` over this process's environment."""
    return protected_env(os.environ)
