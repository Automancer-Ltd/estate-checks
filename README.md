# Estate Checks

Four GitHub actions for a repository's CI. They run one small program, written in [Blood](https://github.com/anomalyco/blood), that comes with
the action. A job needs no Python, Node, npm or Semgrep for them.

| Action | What it does | Can it fail your job? |
|---|---|---|
| [`estate-checks`](#the-six-checks) | Calls that can hang, risky workflow files, shared lint, dead code, Blood code, installs with no time limit | For an install with no time limit, and for two faults in Blood code. For more if you ask |
| [`estate-checks/tier`](tier/README.md) | Decides how much testing a change needs | No |
| [`estate-checks/fallow`](#dead-code-duplication-and-complexity) | The dead-code check alone | No |
| [`estate-checks/disk-ready`](#disk-ready) | Waits for a virtual machine's real disk | Yes, when the disk never comes |

They run on Linux, on X64 and Arm processors.

## Use it

```yaml
jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0 # a pull request is compared with its base
          persist-credentials: false
      - uses: Automancer-Ltd/estate-checks@v1
```

Follow `@v1`. Its releases are commits that hold only the action and its programs. `main` holds the source and no program: an action used from
there says so and checks nothing.

A check that could not run, or a file that could not be read, is always a warning that says "could not", and never looks like a clean result.
The summary also says which checks did not run, and why. One check that fails does not stop the others.

The checks run safely beside your tests: none writes, moves or removes a file of your checkout, not even for a moment. Only `.git` gains the base
commit, as with any `git fetch`, when the checkout lacks it. Run `tier` before your tests, not beside them: without the full history it checks the
commit out again.

Each check's part of the summary begins with one of five words. **Passed** means that every file it is for was read. **Not all checked** means that
nothing was found and some files were not read, such as those a sparse checkout leaves out. **Nothing to check** means that there was no such file,
or that `exclude-paths` leaves out all of them. What the exclusions leave out is counted every time.
**Warning only** and **Failed** come with findings, and only **Failed** ends the job. Whatever was not read is counted, also beside findings.

### Inputs

| Input | Default | What it does |
|---|---|---|
| `fail-on-findings` | `false` | `true` makes hanging calls, files the calls check could not read, and a calls check that could not run fail the job. `auto` means `false` |
| `exclude-paths` | | Paths or patterns to leave out of the calls check and the lint, split by commas or lines |
| `exclude-test-paths` | `*.test.*, *_test.py, tests/**, __tests__/**` | Test files to leave out of the calls check. Set it to nothing to read them too |
| `baseline-commit` | the pull request's base | The commit to compare with |
| `check-workflows`, `check-installs`, `check-lint`, `check-fallow`, `check-blood` | `true` | `false` switches that check off |
| `token` | the job's own | Used once, by `git` and over HTTPS, to fetch the base commit when the checkout lacks it and the job's own way to the server did not bring it. It is never written down or shown to another program. [More](#how-git-is-asked) |
| `semgrep-version` | | No longer used, and ignored |
| `rules-path` | | No longer used. Setting it makes the calls check say that it could not run |

### Outputs

`findings-count`, `workflow-warnings-count`, `lint-findings-count`, `fallow-findings-count`,
`blood-findings-count` and `install-timeout-count`.

## The six checks

On a pull request each one shows what the change adds since it left its base, so nobody is told of what the base did meanwhile. On any other event it looks at the whole repository. Findings are annotations on the
lines they are about, and rows in the job's summary.

### Calls that can hang

A call to the outside with no time limit can hold a job, a worker or a page for ever.

| Rule | It finds | The fix |
|---|---|---|
| `fetch-no-signal` | `fetch(...)` with no `signal` | `signal: AbortSignal.timeout(ms)` |
| `axios-no-timeout`, `got-no-timeout` | Calls and clients with no `timeout` or `signal`. To axios and Node, a `timeout` of 0 is none | `timeout: ms` |
| `node-http-no-timeout` | `http` and `https` `request` and `get` with neither. A later `req.setTimeout()` is not seen | `timeout: ms` |
| `child-process-no-timeout` | `exec`, `execFile`, `spawnSync` with neither | `timeout: ms` |
| `python-requests-no-timeout`, `python-httpx-no-timeout`, `python-urllib-no-timeout` | No `timeout=`, or `timeout=None` | `timeout=seconds` |
| `python-subprocess-no-timeout` | `subprocess.run`, `check_output`, `check_call` with none | `timeout=seconds` |
| `shell-curl-no-timeout`, `workflow-curl-no-timeout` | `curl` with no `--max-time` or `-m` | `--max-time seconds` |
| `shell-wget-no-timeout`, `workflow-wget-no-timeout` | `wget` with no `--timeout` or `-T` | `--timeout=seconds` |

If a call is meant to have no limit, say why on its line, or alone on the line above:

```ts
// nosemgrep: fetch-no-signal - a long poll with its own watchdog
```

**Under another name.** Inside one JavaScript or TypeScript file, a call is also found through what gives back the same function: a renamed or
whole-module import, `require(..)` and `await import(..)`, a constant that is only another name, `promisify(exec)` and `promisify(execFile)`
from `node:util` or another library, and `.bind(..)`. Options in a constant are looked up. Where the file does not say what a name or its options
hold, there is no finding by this way.

It does not look at: SDKs that bring their own limits, long-lived `spawn(...)` processes, functions you wrote around these, raw sockets, and
folders such as `node_modules`, `vendor`, `dist` and `test`.

When `exclude-paths` hides a file that clearly runs on a server, such as `app/api/` or a file that says `"use server"`, that is a warning:
exclusions are for code that runs in a browser.

### Workflow files

Warnings about `.github/workflows`. A pull request gets only those it adds: a file it touches is compared with the same file before the change,
by rule, job and step, so moving or renaming old work warns of nothing. When the base is not there to compare with, it gets them all, and that is
said. Any other event gets every warning.

| Rule | What is wrong |
|---|---|
| `job-missing-timeout` | A job has no `timeout-minutes`. GitHub's own limit is six hours |
| `job-timeout-below-floor` | The limit is under 20 minutes. A limit is for a stuck job, not for a slow one |
| `workflow-missing-concurrency`, `workflow-concurrency-no-group` | Old runs go on beside new ones |
| `push-unfiltered`, `push-wrong-branch` | `push:` runs on every branch, or not on the default one. Tag-only pushes are fine |
| `runner-label-literal` | An organisation's job names a hosted runner instead of `vars.CI_RUNNER` |
| `workflow-schedule-trigger` | The workflow runs on a timer |
| `pr-job-fanout` | More than three jobs start for each pull request |
| `oversized-paid-runner` | A pull request pays for a machine with eight processors or more |
| `boat-missing-disk-ready` | A job that may land on a virtual machine does not wait for its disk |
| `pr-ready-for-review-trigger` | Marking a draft ready pays for the same run again |
| `unguarded-deploy-job` | A deploy job with no `if:` starts on every pull request |
| `tag-pinned-action-in-secret-job` | A job with a secret, an `environment:` or write access runs somebody else's action by a name that can move. Pin the commit. This repository's own actions follow `@v1` |
| `checkout-persists-credentials` | The checkout leaves the job's token where every later step can use it. Not reported when a later step needs git's remote |
| `untrusted-input-in-script` | A script contains text that a stranger can choose. Pass it through `env:` |
| `pr-target-checks-out-head` | A job with secrets checks out a stranger's code |
| `workflow-unparsable` | Nobody could read the file, so it was not checked |

Three accept a reason, on the line or in the two above it: `# estate-checks-allow: pr-job-fanout <reason>`, and the same for
`oversized-paid-runner` and `checkout-persists-credentials`. Expressions whose value cannot be known are not judged.

### Blood code

What `blood check`, `blood lint` and `blood test` accept, and should not. A repository without Blood code pays nothing for it.

| Rule | It finds | Fails the job |
|---|---|---|
| `blood-tests-never-run` | Tests in a package that its workspace does not name, so `blood test` passes whatever they say. A command that tests that folder, in a script, a workflow or a Dockerfile, counts. Words that only mention it do not, and `exclude-paths` does not switch this off | Yes |
| `blood-package-unlisted` | A package that is used and not listed in `package.blood`. Blood then holds it to no limit, even under `caps: []` | Yes |
| `blood-process-no-timeout` | A function that makes a command and waits for it with no limit. One that arrives as an argument is its maker's business | No |
| `blood-process-late-timeout` | A limit that starts only after the input is written. Whether the input is small enough to be safe cannot be seen, so the message says when it is | No |
| `blood-connect-no-timeout`, `blood-http-no-timeout` | `Net.connect` given `.None`, and `total_ms: 0` beside `idle_ms: 0` | No |
| `blood-unreadable-taken-as-empty` | `Fs.read_text(..) ?? ""` and its like: a refused permission looks like an empty file | No |
| `blood-closure-keeps-its-layer` | A closure called inside `provide`, which never sees what is provided there. Often harmless, and nobody can tell from outside | No |
| `blood-toolchain-unpinned` | A project that names no compiler version | No |

On a pull request the warnings are only for added lines. If a finding is meant, say why on its line or right above. The report shows the reason:

```blood
// estate-checks-allow: blood-process-no-timeout - a server, and it is meant to run
```

For a package that must stay as it came, the reason stands in `workspace.blood`:
`// estate-checks-allow: blood-tests-never-run <folder> - <reason>`.

### Installs with no time limit

**This one fails the job**, whatever `fail-on-findings` says: a `run:` step that installs packages (`pip install`, `uv pip install`, `npm ci`,
`npm install`, `apt-get install`, `go install`) while neither the step nor its job has `timeout-minutes`. So does a workflow nobody could read.
`timeout 300 npm ci` is fine, and bounds that one command only. Scripts are read by the shell's own grammar: `bash -c "npm ci"` and `echo "npm ci" | sh` are installs, and `echo "npm ci"`, `notify "npm ci failed"` and text that `cat <<END` puts in a file are not. A script that ends inside a quote or a bracket is named as one that could not be read. A `timeout-minutes` that is no number above 0 is no limit. An exception is a row, with its reason, in
[`install-timeout-allowlist.tsv`](install-timeout-allowlist.tsv) here.

### Shared lint

263 rules for JavaScript and TypeScript, warnings only: 219 of [oxlint](https://oxc.rs)'s own, run by oxlint, and 44 about types, Effect and
tests from the [Rat Stack](https://github.com/joelhooks/rat-stack), which this program runs itself. [docs/blood/RULES.md](docs/blood/RULES.md)
lists the 44, and [licences/README.md](licences/README.md) says whose they were. On a pull request only added lines count. Your own lint
settings are not used here, and `oxlint-disable` and `eslint-disable` comments work as usual. A script that is not UTF-8 text gets our 44 rules or
none, and is named. Bundles named `.min.` are passed over.

### Dead code, duplication and complexity

[fallow](https://github.com/fallow-rs/fallow), warnings only, for repositories with a `package.json` at the top. A pull request gets it only
when the repository has a `.fallowrc.json`, which is laid over [`fallow/base.json`](fallow/base.json). A push to the default branch keeps the
whole report as the `fallow-report` artifact.

A repository that uses `tier` and not the main action can call `Automancer-Ltd/estate-checks/fallow@v1` alone. It does its own checkout.

## How git is asked

Git runs programs that its settings name: hooks, watchers, filters, diff programs, helpers that sign in. An earlier step, or the pull request
itself, could have set one. So nothing here asks git in your repository. Each run makes a git folder of its own, which borrows the commits of
yours, is given the few settings that say how those are stored, and is gone when the run ends. Your `.git` gains the commits that a comparison
needs and nothing else.

A base commit that the checkout lacks is fetched in two tries:

1. The job's own way to the server, with your repository's remote, and whatever signs your job in. Our token is not in reach of anything then.
2. With `token`, from a folder that knows none of your settings but a proxy and its certificates. It goes to the server that the checkout came
   from, over HTTPS, and to no other.

A repository that is stored in a way this program does not know is not guessed at. The checks that need git say that they could not run.

## What it fetches

oxlint and fallow, each one exact release, checked against a sum that is part of this program before it runs. They are kept in the runner's
tool cache, see no token and nothing else of the job, and are stopped after 60 seconds or 4 GB, which is then a "could not run". Nothing is
sent anywhere.

## A secret scan that read nothing

gitleaks 8.30.1 says "no leaks found" and ends well also when git failed and it read nothing: a commit that is not there, or a folder that git
refuses to open. `scripts/scan-secrets.sh` runs it, and fails unless it read at least one commit. It takes gitleaks's own arguments, and with
none it reads the whole history. A finding gives gitleaks's own exit code. `git --staged` is judged by its errors alone, since gitleaks counts
no commits there.

```yaml
- name: Scan for secrets
  timeout-minutes: 5
  run: |
    set -euo pipefail
    for f in fetch-gitleaks.sh scan-secrets.sh; do
      curl -fsSL --max-time 60 -o "$RUNNER_TEMP/$f" "https://raw.githubusercontent.com/Automancer-Ltd/estate-checks/v1/scripts/$f"
    done
    bash "$RUNNER_TEMP/fetch-gitleaks.sh" 8.30.1 "$RUNNER_TEMP"
    PATH="$RUNNER_TEMP:$PATH" bash "$RUNNER_TEMP/scan-secrets.sh" git --redact --no-banner --log-opts=HEAD
```

## disk-ready

Some virtual machines start a job while their real disk is still on its way. Make this the first step of a job that may land on one:

```yaml
      - uses: Automancer-Ltd/estate-checks/disk-ready@v1
```

It waits until the disk is there, for `timeout` seconds at most (180), and then fails the job. On any other machine it is done at once.

## Work on it

You need Blood 0.0.20, a C compiler (`clang`), `shellcheck` and `actionlint`. One command proves everything before a push:

```sh
tools/check
```

[docs/blood/PRODUCT.md](docs/blood/PRODUCT.md) says what must stay true, and [docs/blood/DESIGN.md](docs/blood/DESIGN.md) how it is built and
proved. To try your copy on another repository: `tools/build /tmp/release trial`, then `/tmp/release/bin/Linux-X64 check <folder> [base commit]`. It ends with
0 for good, 1 for a finding that fails a job, and 11 when a check could not look at everything.

`tools/prove` in a copy of a pushed commit does the same in a clean folder, with every commit searched for secrets. `.proved` names it, and its
result stands on the commit as the status `proved`. No workflow starts by itself: a pull request waits for no machine of GitHub's.

### Releases

A merge changes nothing for callers. Moving `v1` does, at once.

1. On `main`, run `tools/release`. It builds both programs and makes one commit on top of the source, on the local branch `release`. This needs
   LLVM 21.1.8. Push the branch.
2. Run the workflow "On GitHub's machines" with `release`. A clean machine builds it again from its source and compares every byte.
   `tools/verify-release <tag or commit>` does the same anywhere, for any release made this way.
3. In a repository of your own, open a pull request that uses all four actions at that commit. Read their results, and close it.
4. Write down where `v1` is: `git ls-remote origin refs/tags/v1`. Tag the commit with the next number, publish its release, and check that it
   is immutable.
5. Move `v1` to it. To go back, move `v1` to the commit you wrote down. Numbered tags never move.
