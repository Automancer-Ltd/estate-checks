# Every rule, before and now

Both versions read the same 84 real repositories, whole. "Both" is the same rule on the same line. Only totals are published here, because
most of that code is private. The last column covers every finding that only one of them had: each was read.

A rule with no findings in either version is proved only on made-up code, in `contract/`.

## Calls that can hang

Before: Semgrep.

| Rule | Both | Only before | Only now | Why they differ |
|---|---:|---:|---:|---|
| `fetch-no-signal` | 1,195 | 0 | 31 | 28: Semgrep ran out of time or read the file only in part, most of them bundles. 3: `.mts` files, which it skips |
| `axios-no-timeout` | 11 | 0 | 0 |  |
| `got-no-timeout` | 8 | 0 | 0 |  |
| `child-process-no-timeout` | 394 | 0 | 87 | 85: a program started under another name, above all through `promisify(execFile)`. 2: `.mts` files |
| `node-http-no-timeout` | 28 | 0 | 14 | `request` imported from `node:http`, which Semgrep's rule does not know |
| `python-requests-no-timeout` | 5 | 0 | 0 |  |
| `python-httpx-no-timeout` | 33 | 1 | 0 | A client with a made-up transport, which never leaves the program |
| `python-urllib-no-timeout` | 10 | 0 | 0 |  |
| `python-subprocess-no-timeout` | 520 | 0 | 5 | Semgrep ran out of time on one large file |
| `shell-curl-no-timeout` | 115 | 14 | 22 | Before: `--max-time` on a continued line, false alarms. Now: 8 are `until curl ...`, 13 stand in a `case`, a `trap`, a function with `<(..)` or text for `bash -c`, where Semgrep does not look, and it read one file only in part |
| `shell-wget-no-timeout` | 3 | 0 | 1 | Behind `docker compose exec`, over two lines |
| `workflow-curl-no-timeout` | 30 | 4 | 0 | False alarms: 3 have `--max-time` on a continued line, and 1 is `apt-get install curl` |
| `workflow-wget-no-timeout` | 0 | 0 | 0 |  |
| **All** | 2,352 | 19 | 160 |  |

On 346 pull requests rebuilt from history, compared with their base: 171 in both, 1 only before (`--max-time` on a continued line) and
1 only now (`promisify(execFile)`).

## Workflow files

Before: a Python script.

| Rule | Both | Only before | Only now | Why they differ |
|---|---:|---:|---:|---|
| More than 3 PR-eligible jobs in one workflow | 6 | 4 | 0 | False alarms: jobs with `if: github.event_name != 'pull_request'` were counted as if they ran on one |
| Oversized paid runner on a PR-triggered workflow | 0 | 0 | 0 |  |
| vars.CI_RUNNER job lacks a disk-ready step | 33 | 0 | 0 |  |
| pull_request types include ready_for_review | 1 | 0 | 0 |  |
| Deploy/release/publish job in a PR workflow without a job-level if | 3 | 0 | 0 |  |
| Credential-holding job runs an action by a movable tag | 20 | 0 | 0 |  |
| Job declares no timeout-minutes | 0 | 0 | 0 |  |
| Timeout below the 20-minute floor | 80 | 0 | 0 |  |
| Workflow declares no concurrency group | 8 | 0 | 0 |  |
| Concurrency group is empty | 0 | 0 | 0 |  |
| push is not filtered to a branch | 1 | 0 | 0 |  |
| push excludes the default branch | 2 | 0 | 0 |  |
| runs-on names a hosted runner label | 19 | 0 | 0 |  |
| Workflow declares a schedule trigger | 14 | 0 | 0 |  |
| Workflow could not be checked | 0 | 0 | 0 |  |
| Checkout leaves the job's token for later steps | 59 | 0 | 0 |  |
| Attacker-controlled text is pasted into a script | 0 | 0 | 0 |  |
| Privileged pull_request_target job checks out the PR's code | 0 | 0 | 0 |  |
| **All** | 246 | 4 | 0 |  |

## The install gate

Before: a Python script. "Step installs packages with no timeout" fails the job, so none of the 84 has one today. On made-up workflows and on
real ones with their limits taken out, both versions gave the same 54 findings.

## Our 44 lint rules

Before: plugins for oxlint. 42,100 files.

| Rule | Both | Only before | Only now | Why they differ |
|---|---:|---:|---:|---|
| `anti-slop-effect/no-manual-effect-error-tag` | 14 | 0 | 0 |  |
| `anti-slop-effect/no-manual-tag-comparison` | 3,106 | 0 | 0 |  |
| `anti-slop-effect/no-manual-tagged-construction` | 1,662 | 0 | 0 |  |
| `anti-slop-effect/no-manual-tagged-type` | 211 | 0 | 0 |  |
| `anti-slop-effect/no-service-constructor-imports` | 141 | 0 | 0 |  |
| `anti-slop-effect/prefer-effect-match` | 2,325 | 0 | 0 |  |
| `anti-slop-effect/prefer-tagged-error-handling` | 5 | 0 | 0 |  |
| `anti-slop-effect/require-cause-when-narrowing` | 97 | 0 | 0 |  |
| `anti-slop-effect/require-operation-span` | 0 | 0 | 0 |  |
| `anti-slop/max-ternary-depth` | 2,519 | 0 | 0 |  |
| `anti-slop/no-array-filter-map` | 2,202 | 0 | 0 |  |
| `anti-slop/no-chained-type-assertions` | 3,908 | 0 | 0 |  |
| `anti-slop/no-conditional-empty-object-spread` | 10,225 | 0 | 0 |  |
| `anti-slop/no-known-value-widening` | 7,276 | 0 | 0 |  |
| `anti-slop/no-module-mocking` | 3,076 | 0 | 0 |  |
| `anti-slop/no-object-parameters` | 656 | 0 | 0 |  |
| `anti-slop/no-reduce-accumulator-copy` | 4 | 0 | 0 |  |
| `anti-slop/no-reflect-apply` | 37 | 0 | 0 |  |
| `anti-slop/no-reflect-get` | 148 | 0 | 0 |  |
| `anti-slop/no-runtime-typeof` | 25,369 | 0 | 0 |  |
| `anti-slop/no-shape-in-symbol-names` | 4,005 | 0 | 0 |  |
| `anti-slop/no-unknown-parameters` | 10,005 | 0 | 0 |  |
| `anti-slop/no-unknown-returns` | 1,924 | 0 | 0 |  |
| `anti-slop/no-unknown-type-aliases` | 13 | 0 | 0 |  |
| `anti-slop/no-unsafe-dictionary-type` | 9,017 | 0 | 0 |  |
| `anti-slop/no-widen-then-assert` | 4 | 0 | 0 |  |
| `anti-slop/require-safety-comment-for-type-assertion` | 51,396 | 0 | 0 |  |
| `effect-tests/no-manual-effect-runtime-in-tests` | 1,854 | 0 | 0 |  |
| `landmines/no-fixed-sleep` | 293 | 0 | 0 |  |
| `landmines/no-flake-masking-timeout` | 711 | 0 | 0 |  |
| `landmines/no-flake-masking` | 0 | 0 | 0 |  |
| `landmines/no-test-doubles` | 9,760 | 0 | 0 |  |
| `landmines/no-unsignaled-poll` | 132 | 0 | 0 |  |
| `no-comments/directive-reason` | 339 | 0 | 0 |  |
| `rat-stack-patterns/acquire-release-constructs-in-acquire-body` | 1 | 0 | 0 |  |
| `rat-stack-patterns/effect-try-needs-catch` | 61 | 0 | 0 |  |
| `rat-stack-patterns/hoist-schema-compile` | 48 | 0 | 0 |  |
| `rat-stack-patterns/no-hand-rolled-hex` | 42 | 0 | 0 |  |
| `rat-stack-patterns/no-module-level-mutable-state` | 695 | 0 | 0 |  |
| `rat-stack-patterns/no-shared-pending-cache` | 1 | 0 | 0 |  |
| `rat-stack-patterns/no-sleep-in-loop` | 15 | 0 | 0 |  |
| `rat-stack-patterns/retain-needs-stage-policy` | 8 | 0 | 0 |  |
| `rat-stack-patterns/shared-waiters` | 2 | 0 | 0 |  |
| `rat-stack-patterns/tagged-error-no-message-only` | 69 | 0 | 0 |  |
| **All** | 153,376 | 0 | 0 |  |

## Blood code

Today's version has no rule for Blood, so there is nothing to compare: nine new rules, listed in the README. Each is found and mended through
the action itself in `src/journeys/doors_tests.blood`.

Two fail the job: tests that nothing runs, and a package that is not listed. The others warn.

`blood-unreadable-taken-as-empty` will stay a warning. It sees that an unreadable file counts as empty, and cannot see whether a later line
refuses the empty text, for example by comparing a checksum. In a trial on real code, about 4 in 10 of the places that were read closely were
harmless for that reason.

A subtraction that can go below zero ends a Blood program too, and is not looked for. Whether it can depends on the type of the numbers, which
is not in the text.

## oxlint's 219 rules, and fallow

Both programs are the same as before and only fetched another way. oxlint gave the same 206,546 findings, and fallow the same report in 55 of 55
repositories.
