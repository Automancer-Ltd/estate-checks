# What Estate Checks is

GitHub actions that repositories run on nearly every pull request. They warn about calls that can hang, risky workflow
files, code-quality rules and dead code. They also decide how much testing a change needs.

Four actions share this repository. This list comes from their manifests, scripts, documents, tests and real job logs.
Each line has a number, so the rebuild can be checked against it.

## Promises

| # | Promise |
|---|---|
| P1 | A finding warns. Only the four cases under [What can fail a job](#what-can-fail-a-job) turn a job red, and a check that is switched off never does |
| P2 | A check that could not run says so loudly, in the log and the summary. It never looks like a clean result |
| P3 | `tier` never fails a job, and anything it is unsure of runs the full suite |
| P4 | On a pull request, only what the pull request adds is reported. Elsewhere, everything is |
| P5 | The token used to fetch history never reaches the code that reads the repository, a command line or `.git/config` |
| P6 | Nothing is installed or run unless its exact content is pinned here, and nothing about the repository is sent out |
| P7 | The scanned repository's own code, scripts and lint settings are never run, and neither is a program that somebody set for git. One exception: a missing base commit is first fetched the job's own way, without our token, and that may start what the job set to sign in. fallow alone reads the repository's `.fallowrc.json` |
| P8 | A run leaves the checkout and git's settings as they were. Only `.git` gains the commits that a comparison needs |
| P9 | A check says "passed" only when it read every file it is for. Files that the caller excludes are counted beside it. Its words, their level and the job's result always agree |
| P10 | Runs at the same moment, on one machine or in one checkout, each answer as if alone |

## What callers depend on

Entry points: `estate-checks@v1`, `/tier@v1`, `/disk-ready@v1` and `/fallow@v1`.

### Inputs

| # | Action | Input | Default | What it does |
|---|---|---|---|---|
| I1 | root | `baseline-commit` | the pull request's base | What to compare with |
| I2 | root | `fail-on-findings` | `false` | `true` makes hanging-call findings, or that check not running, fail the job. `auto` means `false` |
| I3 | root | `exclude-paths` | empty | Paths or globs, split by commas or lines. Applies to the hanging-call check and the shared lint |
| I4 | root | `exclude-test-paths` | `*.test.*, *_test.py, tests/**, __tests__/**` | The same, for tests; hanging-call check only |
| I5 | root | `check-workflows`, `check-installs`, `check-lint`, `check-fallow`, `check-blood` | `true` | `false` skips that check |
| I6 | root | `token` | the job's token | Only for fetching the base commit |
| I7 | root | `rules-path`, `semgrep-version` | empty | Left from Semgrep. The first makes the calls check say that it could not run; the second is ignored |
| I8 | tier | `docs-paths`, `docs-exclude`, `docs-include`, `full-paths`, `test-globs` | built-in lists | What counts as documentation, as always-full, and as a test |
| I9 | tier | `small-max-files`, `small-max-lines`, `core-max-tests` | empty, which means 3, 50 and 30 | Limits of a small change. The numbers stand in one place, the program |
| I10 | tier | `sparse-checkout`, `sparse-checkout-cone-mode` | empty, `true` | Passed to the checkout that `tier` makes when it needs one |
| I11 | tier | `ci-full`, `token`, `job-name` | empty, the job's token, `ci tier` | Force the full suite; read the API; `job-name` is old and has no effect |
| I12 | disk-ready | `timeout`, `path` | 180, the workspace | How long to wait, and for which folder |
| I13 | fallow | `check-fallow`, `baseline-commit`, `token` | as the root action | The same |

### Outputs

| # | Action | Outputs |
|---|---|---|
| O1 | root | `findings-count`, `workflow-warnings-count`, `lint-findings-count`, `fallow-findings-count`, `blood-findings-count`, `install-timeout-count` |
| O2 | tier | `tier` (`none`, `core` or `standard`), `reason`, `changed-files`, `touched-files`, `direct-tests` (the last three are JSON lists) |
| O3 | fallow | `findings-count`, `report-dir` |

### What appears in the log and summary

| # | Text |
|---|---|
| L1 | Annotation titles: `Unbounded outside call (RULE)`, `Unbounded outside calls`, `Workflow standards`, the 18 workflow titles, `Shared lint (warning only): RULE`, `Fallow (warning only): CATEGORY`, `Step installs packages with no timeout`, `Install timeouts`, `exclude-paths hides server code` |
| L2 | Could-not-run titles: `Estate check could not run`, `Shared lint could not run`, `Fallow could not run`, `Install timeout check could not run`, `Workflow could not be checked` |
| L3 | Log lines: `Total findings: N`, `workflow-standards-count=N`, `shared-lint-count=N`, `fallow-count=N`, `install-timeout-count=N`, `Tier: X — REASON`, `disk-ready: ...` |
| L4 | The notice `ci-tier` with `tier=X tested-tree=SHA`. A later push finds it and reuses the pass, so its text is data |
| L5 | One heading for each check in the job summary, with a table of findings or counts |
| L6 | The `fallow-report` artifact, kept 30 days, on the default branch |

### Ways to silence a finding

| # | Written as |
|---|---|
| S1 | `nosemgrep`, or `nosemgrep: RULE - reason`, on the line or alone on the line above |
| S2 | `# estate-checks-allow: RULE reason` on a workflow line or the two lines above it, for three rules |
| S3 | `oxlint-disable` and `eslint-disable` comments, with a reason after `--` |
| S4 | A row in the install allowlist kept in this repository |
| S5 | The pull request label `ci:full` and the variable `CI_FULL`, which force the full suite |
| S6 | `// estate-checks-allow: RULE - reason` in Blood code. The report shows the reason |

## The checks

| # | Check | What it does |
|---|---|---|
| C1 | Hanging calls, JavaScript and TypeScript | `fetch`, axios, got, `child_process` and `http`/`https` calls with no time limit or abort signal |
| C2 | Hanging calls, Python | requests, httpx, urllib and subprocess calls with no timeout, or `timeout=None` |
| C3 | Hanging calls, shell and workflows | `curl` and `wget` with no time limit, in scripts and in `run:` steps |
| C4 | Excluded server code | Warns when `exclude-paths` hides something that looks like server code |
| C5 | Workflow standards | Job time limits, concurrency, push filters, runner labels, no schedules |
| C6 | Workflow cost | More than 3 pull request jobs, oversized runners, a missing disk wait, needless triggers, unguarded deploy jobs |
| C7 | Workflow safety | Movable action tags beside secrets, credentials left by checkout, untrusted text pasted into scripts, privileged jobs that check out a pull request's code |
| C8 | Install time limits | A step that installs packages with no `timeout-minutes` on it or its job |
| C9 | Shared lint | 219 of oxlint's own rules and 44 of ours. Annotates added lines on a pull request; counts elsewhere |
| C10 | fallow | Dead code, duplication and complexity. On a pull request, only where the repository has a `.fallowrc.json` |
| C11 | Tier, first look | Reads the pull request's files from the API, or looks for a pass of the same workflow on the same tree after a merge |
| C12 | Tier, second look | In a checkout: which code reads the changed documents, and which tests name the changed code |
| C13 | Disk wait | On a virtual machine whose disk is still being swapped in, waits for the real one. Elsewhere, returns at once |
| C14 | Blood code | New. Tests that nothing runs, packages nobody listed, waiting without an end, unreadable files taken as empty |

Each step shows at most ten warnings, which is GitHub's limit, so every check keeps a step of its own.

## What can fail a job

| # | Case |
|---|---|
| F1 | `fail-on-findings: 'true'`, when hanging calls are found or that check could not run |
| F2 | The install check, when it finds an unbounded install, cannot read a workflow, its allowlist is damaged, or it cannot run in a repository with workflows |
| F3 | `disk-ready`, when the real disk does not arrive in time |
| F4 | New: Blood tests that nothing runs, a Blood package that is used and not listed, a Blood manifest nobody can read, or a Blood check that cannot run in a repository with Blood code |

Before, installing Semgrep could fail the job too, which broke P1.

## Where it runs

Linux, almost always x86-64, on GitHub's runners and two kinds of rented ones. In 84 repositories read on 23 December
2026, 62 call the root action, 31 call `tier` and 66 call `disk-ready`, all at `@v1`. No macOS or Windows job calls any
of them, nobody sets `rules-path` or `semgrep-version`, and no repository has a `.semgrepignore`.

## What it cost before the rebuild

From successful pull request jobs in December 2026:

| Measure | Median | 90th percentile |
|---|---:|---:|
| The whole root action (116 jobs) | 11.0 s | 17.1 s |
| ...installing Semgrep | 6.3 s | 9.0 s |
| ...finding hanging calls | 1.8 s | 2.5 s |
| ...fallow | 2.0 s | 4.3 s |
| ...shared lint | 0.8 s | 1.7 s |
| ...workflow rules | 0.10 s | 0.16 s |
| ...install limits | 0.08 s | 0.13 s |
| `tier` (440 jobs) | 1 s | 5 s |
| `disk-ready` (721 jobs) | under 1 s | 1 s |
| Everything of ours in one job (352 jobs) | 12 s of a 143 s job | 21 s |

The Semgrep install is 336 MB on disk. One 2,000-file scan used 207 MB of memory. This repository's own CI takes 59 s
a pull request at the median and 91 s at the 90th percentile (51 runs).

## For the owner

Decided here with the more ambitious choice, and easy to change:

| Decision | The other way |
|---|---|
| Semgrep, Python and Node are gone, and our own readers replace them | Keep Semgrep beside them for a while |
| With `fail-on-findings: true`, a file nobody could read fails the job. No repository sets it today | Only warn |
| Any changed Blood file means `standard` | Let `tier` pick Blood tests, as it does for other languages |
| Files that a sparse checkout leaves out are counted out loud, also in the install check. They fail nothing | Fail the install check for them |
| A changed document is `standard` when a sparse checkout left out code that may read it. Two of the 84 repositories run more tests for it | Pass over what is not there, as before |
| Two rules for Blood code fail the job, in every repository that has such code | Only warn |
| A pull request gets only the workflow warnings it adds, as with the other checks (P4) | Every warning of a file it touches, as before |
| The command `estate-checks check` fails when a check could not look at everything. The action only warns, as before | `COULD_NOT_RUN=warn`: only warn there too |
| Hanging calls are looked for in tracked files only | Also in what an earlier step of the job made, as Semgrep did |
| `execSync` and `execFileSync` with no time limit are not found, as before | Add them, which would warn in many repositories at once |
| Decided on 25 December 2026: our 44 lint rules stay as they are, warnings for JavaScript and TypeScript only, and go when the last large TypeScript products that use them have moved to Blood. A repository of Blood that carries some JavaScript can set `check-lint: false` | Drop them now, about 2,200 lines |
| oxlint and fallow stay as outside programs. [DESIGN.md](DESIGN.md#oxlint-and-fallow-outside-programs) has both views | Rebuild their rules here one day |
| Fetching a Blood compiler is not added to the install gate, since that would turn green jobs red | Add it |
| Messages no longer name people or past incidents, since the repository is public | |
| `tier` finds out by itself who reads a document, and nobody can tell it otherwise | Add an input by which a repository says "nothing reads these". It would skip more, and could be wrong without a word |
