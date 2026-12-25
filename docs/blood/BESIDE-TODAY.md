# Today's version beside ours

Every input, output, message, rule, comment and exit code of today's version, `ffe0b59`, built from its source, and what ours does with it.

**Seen in** names where a run of the action itself, with the built program, shows it. `push` stands for `contract/journeys/push.txt`: all that such a
run printed, kept word for word. A name ending in `.blood` is a file of tests. A test fails if a line here names something that is not there, or if
any line says that something is missing or poorer.

## Entry points, inputs and outputs

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `estate-checks@v1`, `/tier`, `/fallow`, `/disk-ready` | the same | no | Nothing is installed first: no Semgrep, Python or Node. Also runs on Arm Linux | `push`, `tier-docs`, `fallow-push`, `disk-none` |
| Root `baseline-commit` | the same | no | The workflow check uses it too | `no-base`, `push-from-nowhere`, `cover_tests.blood` |
| Root `fail-on-findings`: `true` fails the job for hanging calls, or when that check could not run | the same | no | Also fails when a file could not be read, which used to pass | `strict`, `unread-strict` |
| Root `exclude-paths`, `exclude-test-paths` | the same | no | What they leave out is counted every time | `exclude`, `fair_tests.blood` |
| Root `check-workflows`, `check-installs`, `check-lint`, `check-fallow` | the same | no | The summary says that a check was switched off | `off` |
| None | Root `check-blood` | no | New: checks Blood code | `off`, `blood` |
| Root `token`: fetches the base | the same | no | Reaches git alone, in a folder that has none of the checkout's settings, and is masked in the log. A server with an unknown certificate never gets it | `private`, `private-refused`, `private-unknown`, `src/journeys/git_tests.blood` |
| tier `docs-paths`, `docs-exclude`, `docs-include`, `full-paths`, `test-globs`, `small-max-files`, `small-max-lines`, `core-max-tests`, `ci-full` | the same | no | A limit that is not a number is named | `tier_tests.blood`, `tier-doubts` |
| tier `sparse-checkout`, `sparse-checkout-cone-mode` | the same | no | A reader that the checkout left out means the full suite | `tier_tests.blood`, `tier-reasons` |
| tier `token` | the same | no | Never follows a redirect, and never goes to a server with an unknown certificate | `tier-doubts`, `tier-unknown` |
| tier `job-name`: has no effect | the same | no |  | `tier-small` |
| fallow `check-fallow`, `baseline-commit`, `token` | the same | no |  | `fallow-pull`, `fallow-plain` |
| disk-ready `timeout`, `path` | the same | no | A limit that is not a number is told, and 180 is used | `journeys_tests.blood` |
| Root outputs `findings-count`, `workflow-warnings-count`, `lint-findings-count`, `fallow-findings-count`, `install-timeout-count` | the same, and `blood-findings-count` | no |  | `push`, `pull` |
| tier outputs `tier`, `reason`, `changed-files`, `touched-files`, `direct-tests` | the same | no | `reason` is never empty | `tier-small`, `tier-setup`, `no-program` |
| fallow outputs `findings-count`, `report-dir`; the `fallow-report` artifact on the default branch | the same | no |  | `fallow-push`, `push` |

## What fails a job

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| Hanging calls with `fail-on-findings: true`, or that check not running | the same | no | And a file that could not be read | `strict`, `unread-strict` |
| An install with no time limit, a workflow that cannot be parsed, a damaged or missing allowlist | the same | no | `timeout-minutes: 0` is no limit either. Also seen: an install in `bash -c`, below `bash <<END`, in `echo .. \| sh`, in `$(..)` and behind `yarn dlx`. Not taken for one: `npm --silent run ci`, text that is kept in a file, and a message that only says `npm ci` | `install`, `unread`, `install-damaged`, `src/workflows/installs_tests.blood` |
| `disk-ready` when the disk does not arrive in time: exit code 1 | the same | no | Says when the program that looks could not run | `disk-never` |
| Semgrep that cannot be installed | Cannot happen | no | Broke the promise that findings only warn | `no-program` |
| A step that fails ends the action: the checks after it do not run | Every check runs, and the job still fails | no | One failure no longer hides the others | `strict` |
| A check that is switched off | the same | no | Also when the program is missing. A gate with nothing to guard fails nothing | `fair_tests.blood` |
| None | Blood tests that nothing runs, and a Blood package that is used and not listed | no | New | `blood`, `blood-broken` |
| `tier` never fails a job | the same | no |  | `tier-doubts`, `no-program` |

## Rules: hanging calls

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `fetch-no-signal` | the same | no |  | `doors_tests.blood` |
| `axios-no-timeout` | the same | no |  | `doors_tests.blood` |
| `got-no-timeout` | the same | no |  | `doors_tests.blood` |
| `child-process-no-timeout` | the same | no | Also under another name, above all `promisify(execFile)`: 85 more in 84 repositories | `doors_tests.blood` |
| `node-http-no-timeout` | the same | no | Also `request` and `get` imported from `node:http`: 14 more in 84 repositories | `doors_tests.blood` |
| `python-requests-no-timeout` | the same | no |  | `doors_tests.blood` |
| `python-httpx-no-timeout` | the same | no |  | `doors_tests.blood` |
| `python-urllib-no-timeout` | the same | no |  | `doors_tests.blood` |
| `python-subprocess-no-timeout` | the same | no |  | `doors_tests.blood` |
| `shell-curl-no-timeout` | the same | no | `--max-time` on a continued line counts: 17 false alarms fewer in 84 repositories, with the workflow rule. So does one in a list of options that `curl` is given. An option is read as `curl` reads it, so `my-module` in an address is no `-m`. Also scripts with no file ending, by their first line | `doors_tests.blood` |
| `shell-wget-no-timeout` | the same | no |  | `doors_tests.blood` |
| `workflow-curl-no-timeout` | the same | no | `--max-time` on a continued line counts | `doors_tests.blood` |
| `workflow-wget-no-timeout` | the same | no |  | `doors_tests.blood` |
| Files over 1 MB are skipped without a word | Every size is read | no | Nothing is passed over in silence | `kinds` |
| A file Semgrep cannot parse is skipped, mostly without a word | It is named in the log and the summary | no |  | `unread`, `files` |
| A call counts as new when the base has no such call where the branch left it | the same | no | fallow and the workflow check do the same, so nobody is told of what the base mended meanwhile | `fair_tests.blood` |
| `timeout: 0`, or `undefined`, passes for a limit | It is none | no | To axios and Node, 0 means no limit | `src/calls/origins_tests.blood` |
| `exclude-paths hides server code` | the same | no |  | `exclude` |
| Two calls of one rule on one line count as one finding | Each counts, with a row of its own | no | Mending one no longer hides the other | `limits_tests.blood` |

## Rules: workflows

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| More than 3 PR-eligible jobs in one workflow (`pr-job-fanout`) | the same | no | A job with `if: github.event_name != 'pull_request'` is no longer counted as one that runs on a pull request. Today any mention of `pull_request` in an `if:` counts, also one that keeps the job off. In 84 repositories that gives 4 false alarms, and nothing else differs | `doors_tests.blood` |
| Oversized paid runner on a PR-triggered workflow (`oversized-paid-runner`) | the same | no |  | `doors_tests.blood` |
| vars.CI_RUNNER job lacks a disk-ready step (`boat-missing-disk-ready`) | the same | no |  | `doors_tests.blood` |
| pull_request types include ready_for_review (`pr-ready-for-review-trigger`) | the same | no |  | `doors_tests.blood` |
| Deploy/release/publish job in a PR workflow without a job-level if (`unguarded-deploy-job`) | the same | no |  | `doors_tests.blood` |
| Credential-holding job runs an action by a movable tag (`tag-pinned-action-in-secret-job`) | the same | no |  | `doors_tests.blood` |
| Job declares no timeout-minutes (`job-missing-timeout`) | the same | no |  | `doors_tests.blood` |
| Timeout below the 20-minute floor (`job-timeout-below-floor`) | the same | no |  | `doors_tests.blood` |
| Workflow declares no concurrency group (`workflow-missing-concurrency`) | the same | no |  | `doors_tests.blood` |
| Concurrency group is empty (`workflow-concurrency-no-group`) | the same | no |  | `doors_tests.blood` |
| push is not filtered to a branch (`push-unfiltered`) | the same | no |  | `doors_tests.blood` |
| push excludes the default branch (`push-wrong-branch`) | the same | no |  | `doors_tests.blood` |
| runs-on names a hosted runner label (`runner-label-literal`) | the same | no |  | `doors_tests.blood` |
| Workflow declares a schedule trigger (`workflow-schedule-trigger`) | the same | no |  | `doors_tests.blood` |
| Workflow could not be checked (`workflow-unparsable`) | the same | no |  | `doors_tests.blood` |
| Checkout leaves the job's token for later steps (`checkout-persists-credentials`) | the same | no |  | `doors_tests.blood` |
| Attacker-controlled text is pasted into a script (`untrusted-input-in-script`) | the same | no |  | `doors_tests.blood` |
| Privileged pull_request_target job checks out the PR's code (`pr-target-checks-out-head`) | the same | no |  | `doors_tests.blood` |

## Rules: installs

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| Step installs packages with no timeout (`install-unbounded`) | the same | no |  | `doors_tests.blood` |
| Workflow could not be checked (`workflow-unparsable`) | the same | no |  | `unread` |
| Install timeout check could not run (`check-could-not-run`) | the same | no |  | `install-damaged` |

## Rules: lint, dead code and Blood

Each of our 44 rules is counted through the action against `contract/lint/expected.tsv`.

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `anti-slop-effect`: `no-manual-effect-error-tag`, `no-manual-tag-comparison`, `no-manual-tagged-construction`, `no-manual-tagged-type`, `no-service-constructor-imports`, `prefer-effect-match`, `prefer-tagged-error-handling`, `require-cause-when-narrowing`, `require-operation-span` | the same | no |  | `doors_tests.blood` |
| `anti-slop`: `max-ternary-depth`, `no-array-filter-map`, `no-chained-type-assertions`, `no-conditional-empty-object-spread`, `no-known-value-widening`, `no-module-mocking`, `no-object-parameters`, `no-reduce-accumulator-copy`, `no-reflect-apply`, `no-reflect-get`, `no-runtime-typeof`, `no-shape-in-symbol-names`, `no-unknown-parameters`, `no-unknown-returns`, `no-unknown-type-aliases`, `no-unsafe-dictionary-type`, `no-widen-then-assert`, `require-safety-comment-for-type-assertion` | the same | no |  | `doors_tests.blood` |
| `effect-tests`: `no-manual-effect-runtime-in-tests` | the same | no |  | `doors_tests.blood` |
| `landmines`: `no-fixed-sleep`, `no-flake-masking`, `no-flake-masking-timeout`, `no-test-doubles`, `no-unsignaled-poll` | the same | no |  | `doors_tests.blood` |
| `no-comments`: `directive-reason` | the same | no |  | `doors_tests.blood` |
| `rat-stack-patterns`: `acquire-release-constructs-in-acquire-body`, `effect-try-needs-catch`, `hoist-schema-compile`, `no-hand-rolled-hex`, `no-module-level-mutable-state`, `no-shared-pending-cache`, `no-sleep-in-loop`, `retain-needs-stage-policy`, `shared-waiters`, `tagged-error-no-message-only` | the same | no |  | `doors_tests.blood` |
| 219 rules of oxlint's own | the same program and the same settings | no | 60 seconds and 4 GB at most | `doors_tests.blood`, `push`, `fetch-wrong` |
| fallow: dead code, duplication, complexity | the same program and the same settings | no | 60 seconds and 4 GB at most | `doors_tests.blood`, `fallow-push` |
| None | `blood-tests-never-run`, `blood-package-unlisted`, `blood-toolchain-unpinned`, `blood-closure-keeps-its-layer`, `blood-process-no-timeout`, `blood-process-late-timeout`, `blood-connect-no-timeout`, `blood-http-no-timeout`, `blood-unreadable-taken-as-empty` | no | New | `doors_tests.blood` |

## Log, annotations and summary

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| Hanging calls: `Total findings: N`, one warning a call, one for all, `Estate check completed successfully.` | the same | no |  | `pull`, `clean` |
| `Running full repository scan`, `Running differential scan against baseline commit: SHA` | the same | no |  | `push`, `pull` |
| `Baseline commit SHA could not be resolved in git history; scanning whole working tree.` | the same | no |  | `push-from-nowhere` |
| `Pull request scanning requires a baseline commit SHA`, and `Baseline commit SHA could not be resolved` | the same | no |  | `baseless`, `no-base` |
| `Fetching baseline commit SHA...` | the same | no | Says when GitHub refused | `private`, `private-refused` |
| Summary of hanging calls: passed, warning with the base, or report; the table; the tip | the same | no |  | `clean`, `pull`, `push` |
| `Workflow standards: N warning(s) across N workflow file(s).`, `workflow-standards-count=N`, table | the same | no |  | `push`, `install` |
| Shared lint: counts for each rule on a push; the added lines on a pull request; `The changed files hold N older finding(s)` | the same | no |  | `push`, `pull`, `moved` |
| `GitHub shows 10 annotations; the table counts them all.` | the same | no |  | `many` |
| `Shared lint: no JavaScript or TypeScript files to check.` | the same | no |  | `install` |
| fallow: counts for each category; what the pull request introduces; no `package.json`; no `.fallowrc.json` | the same | no | The summary says why fallow did not run | `fallow-push`, `fallow-pull`, `install`, `fallow-plain` |
| fallow obeys the repository's `.fallowrc.json` and `.gitignore`. A `.gitignore` with `*` leaves it nothing to find | the same: it only warns, and a reviewer sees both files | no |  | `fallow-settings` |
| fallow keeps its cache outside the checkout | the same | no | In a folder of the run's own, so two runs never share one | `fallow-push`, `fallow-pull`, `cover_tests.blood` |
| Shared lint: a `.gitattributes`, an `.eslintignore`, a zero byte, an odd file name, a `++` line or a lone carriage return hides nothing | the same | no |  | `journeys_tests.blood`, `cover_tests.blood`, `checks_tests.blood` |
| `Shared lint could not check a file` for a script that is not UTF-8 | A warning that names the file, and the summary says it too | no | The summary no longer passes what oxlint could not read | `cover_tests.blood` |
| A pull request gets every warning of the workflows that it changes, old ones too | Only the warnings it adds. A push gets them all | no | Nobody is asked to mend what they did not touch | `cover_tests.blood` |
| The summary says `Passed` when files were left out of the checkout or could not be read | `Not all checked`, with how many | no | Nothing unread looks clean | `cover_tests.blood` |
| With `fail-on-findings: true`, the summary says that the findings fail the job | the same | no | So does the log | `strict` |
| Two runs at once on one machine share a folder for the lint and one for fallow | Each has a folder of its own, and removes it | no | Neither can read or spoil the other's answer | `cover_tests.blood` |
| Time the root action takes in a job, on a pull request: 6.5 s on a repository of 117 files, 6.1 s on one of 1,483. With its tools kept from a run before: 4.1 and 3.6 s | 1.0 and 1.0 s. With its tools kept: 0.4 and 0.7 s | no | About a fifth of the time, or less. Both versions by turns on one machine, the middle of three runs. Nothing but oxlint and fallow is fetched. The action itself is about 3 MB to fetch and not 0.7 | `pull` |
| The same on a push, which checks every file: 8.2 and 29.8 s. With its tools kept: 5.2 and 19.5 s | 1.1 and 1.6 s. With its tools kept: 0.4 and 1.1 s | no | As above | `push` |
| This repository's own CI: one job on GitHub for every pull request, 1.6 minutes | None on GitHub. `tools/check` takes 1 to 2 minutes on a machine of ours, by how busy that is | no | Nobody waits for a runner, and there are many more tests | `cover_tests.blood`, `letters_tests.blood` |
| From the tenth warning of a step on, GitHub drops the rest, and the last lines, such as the total, are the first to go | What could not be read, and the total, come first, and the summary says when some are not shown | no | Nothing is lost without a word | `limits_tests.blood` |
| `exclude-paths hides server code` names ten files and is silent about more | It says how many there are | no |  | `checks_tests.blood` |
| A pull request that changes no workflow: a count of 0 and not a word | The log and the summary say that the workflow check did not run | no |  | `pull` |
| A file that is very large, deeply nested or not UTF-8: read, or passed over without a word | Read, or named as not read | no | Nothing unread looks clean | `giants` |
| `Install timeouts: N unbounded install step(s)`, `install-timeout-count=N`, table | the same | no |  | `install` |
| `X skipped (check-x: false).` in the log only | the same, and `X did not run` in the summary | no | A check that was off cannot be taken for one that passed | `off` |
| `X could not run`: a warning and a line in the summary | the same | no | It names what went wrong | `fetch-fails`, `fetch-other`, `dead-program`, `git-list` |
| A folder nobody may look into: not said | Named | no | New | `locked-folder` |
| Hooks, watchers, helpers that sign in, askpass, git's own proxies and filters are switched off by name, for every call of git | Git is asked in a new folder that knows none of the checkout's settings, so there is nothing to switch off. Only the first fetch, without our token, goes the job's own way | no | Holds for every setting that names a program, also `core.sshCommand`, `ext::` addresses, `includeIf`, `GIT_*` variables, and those that git has yet to invent. Nor can a setting such as `diff.renames` change what counts as new | `src/journeys/git_tests.blood`, `journeys_tests.blood` |
| fallow leaves copies of the base's source in the temporary folder, and notes in the home folder | Nothing stays | no |  | `fair_tests.blood` |
| Files that a sparse checkout left out: not said | Counted | no | New | `sparse`, `partial` |
| A summary over 1 MB: GitHub drops all of it | Ends with the number of rows left out | no | The first rows are still shown | `checks_tests.blood` |

## tier: every answer

Full, core and none are the tiers `standard`, `core` and `none`.

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| The notice `tier=X tested-tree=SHA`, with `reused-pr-run=N` | the same | no |  | `tier-small`, `tier-merged` |
| `Tier: X — REASON`, and the summary `CI tier: X` | the same | no |  | `tier-small` |
| Full: the label `ci:full`; the variable `CI_FULL` | the same | no |  | `tier-reasons` |
| Full: `no changed files reported` | the same | no |  | `tier-reasons` |
| Full: `F always needs the full suite` | the same | no | Blood code is on the list | `tier-reasons`, `tier-setup` |
| Full: a database test; a deleted or renamed code file | the same | no |  | `tier-reasons`, `tier-doubts` |
| Full: `N files, N lines changed`; more tests name the code than the limit | the same | no |  | `tier-reasons` |
| Full: test setup; a helper of several tests or of none; a source file that no test names, by 58 endings or a `#!` line; a test that could not be read | the same, for a file of any kind | no | A setting or data that no test names means the full suite too | `tier-reasons`, `src/tier/properties_tests.blood` |
| Core: `small change`, with the number of tests that name it | the same | no |  | `tier-reasons`, `tier-small` |
| Core: `docs read by code: F (READER)` | the same | no | A reader that is not in the checkout means the full suite | `tier-reasons` |
| None: only documents that no code reads | the same | no | Today's version now counts a document's name wherever it stands. This one asks whether the file that has the name can read it, so a name in a comment, a message or a list of what to leave out runs nothing. It also sees readers that today's version misses: a listed folder, a pattern, a path with a name filled in. On 324 changes to documents in 31 repositories, `bb2bae2` said none, quick and full 214, 101 and 9 times, before it counted every name. This one, by the count at `0cb8c7b` and the rule that a document no test names runs everything, comes to 85, 145 and 94. It has become narrower since; that was not counted again | `tier-reasons`, `tier-docs`, `src/tier/listings_tests.blood` |
| None: a push whose tree passed as a pull request | the same | no |  | `tier-merged` |
| Full: a push with no such pass, a tag, a dispatch, any other event | the same | no |  | `tier-push`, `tier-tag`, `tier-dispatch`, `tier-reasons` |
| Full: `could not classify (PythonError: ...)` | `could not classify`, with the reason in words | no | Also when GitHub leaves out a page of files | `tier-doubts` |
| `The caller's checkout already holds SHA with full history; keeping it.` | the same | no |  | `tier-reuse` |

## disk-ready

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `no DIR, nothing to wait for` | the same | no | Needs no program | `disk-none` |
| `real disk after Ns` | the same | no |  | `journeys_tests.blood` |
| `workspace disk not hydrated after Ns` | the same | no | Says when the program that looks could not run | `disk-never` |
| Stops looking when a look hangs, 30 seconds after the limit | the same | no |  | `journeys_tests.blood` |

## Ways to silence a finding

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `nosemgrep`, and `nosemgrep: RULE - reason`, on the line or alone above it | the same | no |  | `journeys_tests.blood` |
| `estate-checks-allow: RULE reason` in a workflow, for three rules | the same | no |  | `journeys_tests.blood` |
| `oxlint-disable` and `eslint-disable`, with a reason after `--` | the same | no |  | `journeys_tests.blood` |
| A row in `install-timeout-allowlist.tsv` | the same | no |  | `journeys_tests.blood` |
| None | `// estate-checks-allow: RULE - reason` in Blood code | no | New. The reason must be given, and the report shows it | `blood-meant` |

## Scripts that other repositories fetch

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `scripts/scan-secrets.sh`: gitleaks, and a failure when it read no commit | the same file | no |  | `scripts/test-scan-secrets.sh` |
| `scripts/fetch-gitleaks.sh`: gitleaks 8.30.1, checked by its sum | the same file | no |  | `scripts/test-scan-secrets.sh` |

## Commands for a person at a keyboard

| Today | Ours | Missing or poorer | Better | Seen in |
|---|---|---|---|---|
| `python3 scripts/workflow-standards.py`, `install-timeouts.py`, `shared-lint.py` and `shared-fallow.py`, each with its own options, and Semgrep by hand | `estate-checks check [folder] [base commit]` | no | One command runs them all, with nothing to install. Exit code 1 when a step would fail its job, and 11 when a check could not look at everything, which they passed over with 0. `COULD_NOT_RUN=warn` turns that into a warning | `journeys_tests.blood`, `looked_tests.blood` |
| `python3 tier/classify.py` | Runs only in the action, as before: it asks GitHub about an event | no |  | `tier-small` |

## Gone or different on purpose

These are not in the tables above, because each is a decision and not an oversight.

| Today | Ours | Why |
|---|---|---|
| `rules-path`: a Semgrep rules file of the caller's | The check says that it could not run | Semgrep is gone. None of the 84 repositories sets it |
| `semgrep-version` | Accepted and ignored, with one line in the log | The same |
| A `.semgrepignore` in the repository | Not read | None of the 84 has one. `exclude-paths` does it |
| `semgrep` stays installed for the steps that come after | Not there | No workflow in the 84 uses it |
| Hanging calls are also looked for in files that Git does not track | Tracked files only, as the other checks always did | In a job these are files that an earlier step made, and nobody can mend them |
| `install-timeouts.py --json` | Not there | Only this repository's own tests used it |
| An exclusion pattern that Semgrep cannot read, such as `[a`, stops its whole scan | Read as Git would: a bracket that never closes is only a bracket | One slip in a pattern should not switch the check off |
| In an exclusion, `[!a]` in the middle of a name also matches a slash | It matches one character of a name, as in Git | An oddity of Semgrep's own. None of the 84 uses it |
