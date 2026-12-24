# Automancer Estate Checks

Last verified: 2026-10-20 on automancer-vps

Shared mechanical CI checks for the Automancer estate, centralized in a single repository and invoked by version tag across all estate projects.

The check inspects code for **unbounded outside network and subprocess calls**—the estate's most repeated failure pattern, where an unconstrained supplier call, hanging HTTP request, or blocked subprocess halts a background job, locks an event loop, freezes a user-facing page, or consumes entire CI runner quotas.

The repository also ships [`tier`](tier/README.md), a second action that decides how much CI a change needs (none, core or standard) so docs-only changes and already-tested merges skip the suite, and [`fallow`](fallow/action.yml), a third action that runs only the fallow code-health step for consumers that call `tier` but not the root action.

The same action runs a second, pure-Python check: **workflow standards**, the mechanical rules 1-4 of the `testing` skill (CI area) plus rule 3's ban on a `schedule` trigger, CI cost guards and token safety, read from this repository's own `.github/workflows` and reported as inline annotations. See [Workflow standards](#workflow-standards-testing-ci-rules-1-4).

It runs a third check, **install timeouts**: a workflow step that installs packages must declare `timeout-minutes` on the step or its job, and an unbounded install fails the run. See [Install timeouts](#install-timeouts-workflow-steps-that-install-packages).

---

## What the Check Catches

Rules are defined in [`rules/unbounded-calls.yml`](rules/unbounded-calls.yml) and tested via `semgrep --test`:

### JavaScript / TypeScript
- **`fetch-no-signal`**: Calls to `fetch(...)`, `window.fetch(...)`, or `globalThis.fetch(...)` with no `signal`.
  - *Fix*: Pass `signal: AbortSignal.timeout(ms)` or an `AbortController.signal` in the request options.
- **`axios-no-timeout`**: Direct `axios` calls (`axios(...)`, `axios.get`, `axios.post`, etc.) and client initializations (`axios.create()`) without `timeout` or `signal`.
  - *Fix*: Provide `timeout: <milliseconds>` (or `signal: AbortSignal.timeout(ms)`) in request config or client defaults.
- **`got-no-timeout`**: `got(...)` calls and instances (`got.extend()`) without `timeout` or `signal`.
  - *Fix*: Pass `timeout: { request: <ms> }` or `timeout: <ms>` in the options argument.
- **`child-process-no-timeout`**: Synchronous or execution subprocess calls (`child_process.exec`, `execFile`, `spawnSync`) without `timeout` or `signal`.
  - *Fix*: Pass `timeout: <milliseconds>` (or `signal`) in the options object.
- **`node-http-no-timeout`**: `http.request`, `https.request`, `http.get`, or `https.get` without `timeout` or `signal`.
  - *Fix*: Pass `timeout: <milliseconds>` or `signal` in the request options. The rule does not recognize a later `req.setTimeout(...)` call as a suppression (verified 2026-10-05).

### Python
- **`python-requests-no-timeout`**: `requests.*` HTTP methods without `timeout=` or with explicit `timeout=None`.
  - *Fix*: Add `timeout=<seconds>` (e.g. `timeout=10` or a connect/read tuple `(5, 30)`).
- **`python-httpx-no-timeout`**: Direct `httpx.*` HTTP calls or `httpx.Client()` / `httpx.AsyncClient()` initializations without `timeout=` or with `timeout=None`.
  - *Fix*: Pass `timeout=<seconds>` in the request call or client constructor.
- **`python-urllib-no-timeout`**: `urllib.request.urlopen` calls without a timeout argument or with `timeout=None`.
  - *Fix*: Pass `timeout=<seconds>`.
- **`python-subprocess-no-timeout`**: `subprocess.run`, `subprocess.check_output`, and `subprocess.check_call` without `timeout=` or with `timeout=None`.
  - *Fix*: Add `timeout=<seconds>` (e.g. `timeout=30`).

### Shell Scripts & CI Workflows
- **`shell-curl-no-timeout`**: Shell script `curl` invocations without `--max-time <sec>` or `-m <sec>`.
  - *Fix*: Add `--max-time <seconds>` or `-m <seconds>` (or pass via a named timeout variable/array).
- **`shell-wget-no-timeout`**: Shell script `wget` invocations without `--timeout=<sec>` or `-T <sec>`.
  - *Fix*: Add `--timeout=<seconds>` or `-T <seconds>`.
- **`workflow-curl-no-timeout`**: GitHub Actions `run:` steps invoking `curl` without `--max-time` or `-m`.
  - *Fix*: Add `--max-time <seconds>` or `-m <seconds>`.
- **`workflow-wget-no-timeout`**: GitHub Actions `run:` steps invoking `wget` without `--timeout` or `-T`.
  - *Fix*: Add `--timeout=<seconds>` or `-T <seconds>`.

---

## Workflow standards (`testing` CI rules 1-4)

`testing` (CI area) states four structural rules. They are mechanical, so this repository carries them
as a check instead of as prose: it reads the caller repository's own `.github/workflows/*.yml` and
annotates every breach, **warn-only** (Waseem, 2026-09-27) — a finding never fails the job,
whatever `fail-on-findings` says for the unbounded-call scan.
On pull requests, the action skips these warnings when the diff contains no changes under
`.github/workflows/`. When the diff does change a workflow, it reports the warnings in the
workflows that change and leaves the others alone: editing one workflow no longer reprints
every warning already in the repository (t44672). It checks all workflows on other runs, or
when the diff cannot be read.

| Annotation | Rule | What is wrong |
| --- | --- | --- |
| `job-missing-timeout` | 1 | a job declares no `timeout-minutes` (GitHub's default is 360 minutes) |
| `job-timeout-below-floor` | 1 | a job's `timeout-minutes` (a literal, or a value an expression can choose with `&&`/`\|\|`) is below the 20-minute floor |
| `workflow-missing-concurrency` | 2 | a workflow declares no `concurrency:` group |
| `workflow-concurrency-no-group` | 2 | a concurrency block carries no non-empty `group` |
| `push-unfiltered` | 3 | `push:` carries no `branches`/`branches-ignore` filter, so every branch push bills the whole matrix twice |
| `push-wrong-branch` | 3 | `push.branches` does not include the default branch |
| `runner-label-literal` | 4 | an organisation job's `runs-on` names a hosted label (`ubuntu-*`, `macos-*`, `windows-*`, `blacksmith-*`) instead of `vars.CI_RUNNER` |
| `workflow-schedule-trigger` | 3 | `on:` includes `schedule`, so the workflow runs on a timer. Checks run once per change, on the pull request |
| `workflow-unparsable` | — | the workflow could not be parsed, so it was not checked (never a silent pass) |

### CI cost guards (November 2026 audit)

Five further warn-only findings pin the anti-patterns behind ~$400+/mo of avoidable Blacksmith
and GitHub Actions overflow in the 24–25 Nov 2026 spend audit. Each is annotated the same way —
a warning, never a failure.

| Annotation | What is wrong |
| --- | --- |
| `pr-job-fanout` | a `pull_request` workflow defines more than 3 PR-eligible jobs. Every job is a billed runner start; wide fan-out exhausts the shared boat.dev daily starts cap and evicts the whole org onto paid runners. Reusable-workflow callers and jobs gated to `push` events by their `if:` do not count |
| `oversized-paid-runner` | a PR-eligible job's `runs-on` names (or an expression scales to) `blacksmith-8vcpu` or larger: billed minutes multiply 4x–16x, and draft PR runs pay it too |
| `boat-missing-disk-ready` | a job reading `vars.CI_RUNNER` can land on boat.dev, but no step uses `Automancer-Ltd/estate-checks/disk-ready` (or the local `./disk-ready`) before checkout — the uv_cwd / disk-swap failure that previously forced repos off boat. Tiny gate jobs that run no repo commands are exempt |
| `pr-ready-for-review-trigger` | `on.pull_request.types` includes `ready_for_review`, so marking a draft PR ready pays a second full run even though the draft already ran the required checks |
| `unguarded-deploy-job` | in a PR-triggered workflow, a job whose id or name indicates deploy/release/publish declares no job-level `if:` — a paid runner still starts on every PR only to skip its steps |

Two of the five accept an inline justification comment on the key line or the two lines above,
because a legitimate exception exists and lives with the workflow: `# estate-checks-allow:
pr-job-fanout <reason>` and `# estate-checks-allow: oversized-paid-runner <reason>`.

### Supply-chain pin for secret-holding jobs (t26558)

| Annotation | What is wrong |
| --- | --- |
| `tag-pinned-action-in-secret-job` | a job that reads a secret other than `GITHUB_TOKEN` (an expression naming `secrets.X`, `secrets['X']` or `toJSON(secrets)`, `secrets: inherit`, or a workflow-level `env:` that does), names an `environment:`, or holds any `write` or `write-all` permission (job-level, or inherited from the workflow level, including `id-token: write` and `actions: write`; t39723), runs a third-party `uses:` that is not a 40-character commit SHA. A tag or branch is a name that anyone with write access to the action's repository, or a leaked token of an app installed there, can move; the next run then executes the new code in the job that holds the key or token. Local `./` actions are exempt; a `docker://` image needs an `@sha256:` digest. It also reports an `Automancer-Ltd/estate-checks` action named by anything but `@v1` |

### Token safety (t41533, 20 Dec 2026)

Three warn-only findings cover the ways a workflow hands its token, and often its secrets, to code
it did not write. On 20 Dec 2026, 38 of the 88 `actions/checkout` steps in Automancer-Ltd's default-branch
workflows kept the job's token for every later step; 7 of those jobs could write with it. No
workflow pasted untrusted text into a script or checked out a pull request's code under
`pull_request_target`; the other two rules keep it that way.

| Annotation | What is wrong |
| --- | --- |
| `checkout-persists-credentials` | `actions/checkout` runs with the default `persist-credentials: true`, so the job's token stays configured for git (in `.git/config`, or since checkout v6 in a file under `$RUNNER_TEMP` that `.git/config` points to) until the job ends. Every later step can use it, including a package's install script. The message says when the job's token can write. Fix: `with: persist-credentials: false` |
| `untrusted-input-in-script` | a `run:` script, or the `script:` of `actions/github-script`, contains `${{ }}` that reads text a pull request, issue, comment or commit author chose: a title, body, message, email, label, page name, `github.head_ref`, or a head-side ref, name or label, or `toJSON(github.event)`. GitHub substitutes it before the script runs, so it runs as code. Fix: pass it through `env:` and read the variable |
| `pr-target-checks-out-head` | a `pull_request_target` or `workflow_run` job, which holds a write token and the secrets even for a fork's pull request, checks out the pull request's own code (`ref:` naming the head, `github.head_ref`, the merge commit or `refs/pull/`) |

A checkout is not reported when its job needs the credentials or the check cannot read the value:

- A later `run:` step in the same job, or a repository script one of those steps runs (`bash scripts/release.sh`,
  `./deploy`, `python3 tools/x.py`; read one level deep), runs `git push`, `fetch`, `pull`, `ls-remote`,
  `submodule`, `clone`, `remote update` or `sparse-checkout`.
- The checkout makes a partial clone (`filter:`), which downloads missing files from the remote on demand.
- `persist-credentials` is an expression.
- An inline `# estate-checks-allow: checkout-persists-credentials <reason>` on the `uses:` line or the two above it.

Turning credentials off does not break this action. When a shallow checkout lacks the pull request's
base commit, a single pull request step fetches it with the action's `token` input (default
`github.token`). `scripts/fetch-base.sh` tries the checkout's own git configuration first, then passes the
token to git through its environment (`GIT_CONFIG_COUNT`), never on a command line or in `.git/config`.
Each fetch is bounded and never prompts. Both the root and standalone fallow actions read the
base SHA from the runner. Only the Git preparation step receives the fetch input. The scan,
lint and fallow steps run separately so a Python import from the checkout cannot inherit it.
The tier action uses its own API token and runs its standard-library classifier in isolated mode.

Every git call these actions make in the checkout goes through `scripts/git-env.sh` (`git_safe`),
which sets `-c core.hooksPath=/dev/null`, `-c core.fsmonitor=false`, `credential.helper=`,
`core.gitProxy=false`, `core.askPass=` and `core.alternateRefsCommand=`, drops `GIT_CONFIG_PARAMETERS`,
and reads attributes from the empty tree. So a hooks folder, helper, proxy, fsmonitor, filter or
alternate-refs command that an earlier step configured from the pull request's own files never runs,
with the token in its environment or without (t44702, t44824, `scripts/git_safety.py`).

Pin a third-party action with the tag in a comment, for example
`- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`;
`gh api repos/OWNER/REPO/commits/TAG --jq .sha` gives the commit.

**This repository's own actions are the exception: every repository follows `@v1`**, secret-holding jobs
included (Waseem, 17 Dec 2026, t39853). A commit pin or a per-repository allowlist meant a release reached
a repository only when someone bumped it, and some never did. A repository that requires SHA pinning in
its GitHub Actions settings turns that off and keeps third-party pins in its own workflows and tests;
an allowlist names `Automancer-Ltd/estate-checks@*`, `/tier@*`, `/disk-ready@*` and `/fallow@*`. The protection that
remains: only this repository's writers can move `v1`, every release is proved in a disposable consumer
before it moves, and the previous commit is recorded for an immediate rollback.

The two rules that need judgement stay in the skill, not here: the five-minute target for a warm run is
measured over a whole run and never enforced by cancelling (this check only reads the declared limits), and a deploy scheduler keeping its own
group with `cancel-in-progress: false` is correct while a test workflow needs the standard block.

What the check deliberately does not judge, because a warning that is wrong gets ignored:

- **Personal repositories.** `Waseemilyas` repositories run on GitHub-hosted runners, so a literal
  `ubuntu-latest` there is correct and is not reported. Every organisation repository is.
- **Expressions and self-hosted labels.** `runs-on: ${{ matrix.os }}`, `runs-on: [self-hosted, linux]`
  and a literal that is not a hosted label are left alone; only a hosted-label literal is reported.
- **Timeouts at or above the floor.** A time limit only stops a stuck job (Waseem, 19 Nov 2026: speed
  is a measured target, never enforced by cancelling; a limit near the normal run time cancels honest
  cold runs and pays for re-runs). 20 is the floor; 30 for an extended or release-proof job and three
  times a measured cold run are both legitimate and not visible in YAML, so nothing above 20 is
  judged. An expression with no literal value (`${{ fromJSON(vars.X) }}`) is not judged either.
- **`branches-ignore`, tag-only `push:`, and concurrency keys.** A `push:` with only `tags:` does not
  double-bill branch work, and a different group key may be right for a deploy workflow.
- **The wrong-branch refinement needs the default branch.** It comes from the event payload; when it
  is unavailable, only the presence of a branch filter is checked.
- **A schedule that is not a trigger.** The word `schedule` in a comment, a job name or a step is
  not a timer. Dependabot's own `schedule:` in `.github/dependabot.yml` is not a workflow trigger
  and is not read.

`on: schedule` has no exception: `testing`'s CI rule bans scheduled CI in every repository (Waseem,
21 Oct 2026), and a comment in the workflow does not silence the warning. The same holds for the
three cost guards with no justification form: a real exception is a redesign of the workflow, not
a comment.

Disable the check entirely on a repository that needs to deviate, and say why in that repository:

```yaml
      - name: Run Estate Checks
        uses: Automancer-Ltd/estate-checks@v1
        with:
          check-workflows: 'false'
```

The number of workflow warnings is on the action's `workflow-warnings-count` output. Its tests
(`scripts/test-workflow-standards.py`) pin each rule against a fixture that must be flagged and one
that must not, so the check is proven to discriminate rather than to exist.

---

## Install timeouts (workflow steps that install packages)

A package install is the one CI step that talks to an index for minutes on end, so an install with
no time limit is the one step that can hold a job until GitHub cancels it. The automancer-ops
release check died exactly there on 19 Oct 2026 (run 39332563829, job 118334064821): killed 4m38s
in while a `pip` install was still running, the release PR red and unlanded. The estate had
already bounded its own installs (semgrep in #38, the gitleaks download in #40, pi-harness in #52)
— but nothing stopped the *next* repository adding an unbounded one.

This check reads the caller repository's `.github/workflows/*.yml` and **fails the run** when a
`run:` step executes a package install — `pip install` (including `pip3` and `python -m pip`),
`uv pip install`, `npm ci`/`npm install`, `apt-get install`/`apt install` or `go install` — while
neither the step nor its job declares `timeout-minutes`:

| Annotation | What is wrong |
| --- | --- |
| `install-unbounded` | a step runs a package install with no `timeout-minutes` on the step or the job |
| `workflow-unparsable` | the workflow could not be parsed, so its installs are not proven bounded (never a silent pass) |

Unlike the unbounded-call scan and the workflow-standards warnings this check **blocks by
default** (tracker t4456): the failure it prevents is a red, unlanded release PR, so catching it
in the pull request that introduces it is the point. `fail-on-findings` does not apply to it; a
check that cannot run (PyYAML missing, a workflow that will not parse, a malformed allowlist row)
fails loudly for the same reason.

The fix is the job's own `timeout-minutes`, which every job declares anyway (rule 1) and which
bounds every step in it:

```yaml
  build:
    timeout-minutes: 20
    steps:
      - run: pip install --quiet -r requirements.txt
```

A step limit is optional. If you add one, it guards a hang and sits at several times the install's
slowest honest time (a cold cache, a slow mirror), never near its normal time: an install cut off
while it is still downloading fails a correct change and pays for a re-run.

### Deliberate exceptions

An exception is a row in [`install-timeout-allowlist.tsv`](install-timeout-allowlist.tsv) —
`repo<TAB>workflow path<TAB>job id<TAB>reason`, with `*` wildcards — added by a pull request to
this repository. The allowlist is the estate's shared record: a comment in the caller's workflow
silences nothing, and a row without a reason fails the check rather than passing silently. The
list ships empty; every row needs a reason a reviewer can check.

### Precision decisions

- **A bounded command is not an install.** A command wrapped in coreutils `timeout 300 …`
  (or `timeout 5m …`, `timeout -k 5 300 …`, `timeout --signal=KILL 5m …`, or `timeout 300 \`
  with the install on the next line) is bounded and passes without touching the workflow.
  The limit must belong to the same command as the install: a line is split at `;`, `&&`,
  `||` and `|`, so `timeout 5 true; npm ci` and `npm ci # timeout 5` are unbounded.
- **Options may stand between the tool and its verb.** `npm --prefix web ci`, `apt-get -y
  install x` and `pip3 --quiet install x` are installs.
- **Comments and echoes are not commands.** `# pip install …` and `echo "npm install …"` do not
  run an install, so they are not findings. An `echo` before a separator hides nothing:
  `echo start; npm ci` is an unbounded install.
- **A null timeout declares no limit.** `timeout-minutes: ~` (or `null`) is not a declaration.
- **Reusable-workflow caller jobs are exempt.** Workflow syntax bans `timeout-minutes` on a job
  that calls a reusable workflow; the callee bounds its own jobs.
- **`uses:` steps install nothing.** Marketplace actions own their own time limits.
- **Expressions count as declarations.** `timeout-minutes: ${{ matrix.minutes }}` declares a
  limit its author chose; judging values is the `testing` CI budget rule's business, not this
  check's.
- **The command set is fixed.** `yarn`, `pnpm`, `cargo`, `uv sync` and friends are not scanned;
  adding a tool trades recall for false positives on every consumer, so it is a deliberate change
  with tests, not a drive-by.

The finding count is on the action's `install-timeout-count` output. Disable the check on a
repository that needs to deviate, and say why there:

```yaml
      - name: Run Estate Checks
        uses: Automancer-Ltd/estate-checks@v1
        with:
          check-installs: 'false'
```

The tests (`scripts/test-install-timeouts.py`) pin every rule against a fixture that must be
flagged and one that must not, including the allowlist wildcards and the exit codes, and the
verify driver drives the real composite action red on an unbounded fixture and green on the
bounded and skipped ones.

---

## Shared lint rules (from the Rat Stack)

The action runs Automancer's shared Oxlint rules (263: 44 from the Rat Stack, 218 of Oxlint's own, 1 of Automancer's own, which has an Executor app override) on every JavaScript and TypeScript file, **warn-only**
(Waseem, 17 Dec 2026). They come from [Joel's Rat Stack](https://github.com/joelhooks/rat-stack), the stack the
estate aims at, so its design is checked by a machine instead of remembered from a skill.

- **On a pull request** it annotates only the lines the pull request adds, so an author sees what the change
  introduced, not the file's history. GitHub shows ten annotations per step; the job summary counts all of them.
- **On any other event** it scans every tracked file and writes counts per rule to the job summary. Those counts are
  the evidence for keeping, fixing or retiring a rule.
- It needs Node 20.19+ on the runner. It installs the pinned `oxlint` from `lint/package-lock.json` (about one second).
  Missing Node, an unresolved base commit or an oxlint failure is a "could not run" warning, never a failure.
  A pull request needs `actions/checkout` with `fetch-depth: 0`, as the unbounded-call scan already does.
- Each repository's own lint config is ignored here (`--disable-nested-config`), and a repository's
  `.eslintignore` hides nothing either (`--ignore-path=/dev/null`): files listed for this check are checked
  under the estate config's own `ignorePatterns` only. What a pull request adds cannot be hidden by what else
  it adds — the added-line diff is read with `git diff --text`, so a `*.ts -diff` line in `.gitattributes`
  or a zero byte in a file does not hide new lines either (t44616). A name git C-quotes on the `+++` line
  (a backslash, quote, tab or non-ASCII character) is unquoted, and oxlint's slash-normalised spelling of a
  backslash name is matched back, so oddly named files keep their findings too. Nor does added content: a line
  such as `++ n` (`+++ n` in the diff), a lone carriage return or an image in the same pull request hides
  nothing, and a source file that is not UTF-8 gets a "could not check a file" warning (t44663).

### What is in it

| Plugin | Rules | What it stops |
|---|---:|---|
| `anti-slop` | 19 | Type escapes: chained or unexplained `as` casts, `unknown` contracts, `Reflect.*`, runtime `typeof` instead of decoding, module mocking, and dense code |
| `anti-slop-effect` | 9 | Hand-rolled `_tag` handling, errors that drop their `cause`, operations with no span |
| `rat-stack-patterns` | 10 | Module-level mutable state, sleeping retry loops, resources built outside `acquireRelease`, `Effect.try` with no `catch`, message-only tagged errors, `RemovalPolicy.retain` with no stage policy |
| `landmines` | 5 | Fixed sleeps, retries and timeouts that hide flaky tests, test doubles, polls with no completion signal |
| `effect-tests` | 1 | Hand-made Effect runtimes in tests instead of `@effect/vitest` |
| `no-comments` | 1 | An `oxlint-disable` or `eslint-disable` with no reason after `--` |

The rule names are in [`lint/oxlint.json`](lint/oxlint.json). The Rat Stack enables 14 more custom rules that are left out
because they depend on its own layout or helpers: its six layer-boundary rules, and `contract-binding-matches-name`,
`watch-effect-actors`, `learn-snippet-idiom`, `audited-content-regex`, `flag-removal-date`, `effect-ui-view-boundaries`,
its blanket comment ban (the `codebase` skill rules one out) and `xstate-effect/no-inline-effect`. Built-in
Oxlint rules from Ultracite and Cloudflare's presets are below.

### Automancer's own rules

Rules written from the estate's own lessons. The factory's weekly "Rules from lessons" routine (t39945) adds them: it reads
the week's new instructions in skills and `AGENTS.md`, turns each one about code into a rule here with a failing and a
passing example in `scripts/test-shared-lint.py`, and shortens the prose to a line naming the rule.

| Rule | The lesson it enforces |
|---|---|
| `no-restricted-imports` | Never introduce Next.js, Clerk or Supabase (Waseem, 30 Nov 2026). Flags `next`, `next/*`, `clerk`, `@clerk/*`, `supabase` and `@supabase/*`; `next-auth` and other look-alikes pass |
| `no-restricted-imports`, Executor app override | An Executor app is plain async TypeScript: no `effect`, `@effect/*`, `xstate` or `@xstate/*` (Waseem's per-app caps, 20 Dec 2026; `executor` skill, `authoring/GUIDE.md`; t42140). Applies under `**/executor/apps/**`, `**/executor-app/**` and the files directly in an `executor/` folder; the same imports elsewhere pass |

### Retired rules

| Rule | Why it went | Evidence |
|---|---|---|
| `anti-slop/require-readable-spacing` (Rat Stack) | A blank-line layout rule: a formatter's job, which this action leaves out for every built-in rule, and its message names the Rat Stack's own `pnpm fix`, which estate repositories do not have. It was most of every count, so substantive findings sank under it. Retired by the Rules from lessons routine (t42140); its broken example stays in `scripts/test-shared-lint.py` as a case that must now pass. | Full scans on 21 Dec 2026: chorus 11,310 of 15,782 findings (72%), rochdale-self-storage 23,939 of 36,879 (65%), on code already formatted (chorus runs oxfmt in its own check) |

### Built-in rules from Ultracite and Cloudflare (17 Dec 2026)

218 of Oxlint's own rules, taken from [Ultracite](https://github.com/haydenbleasel/ultracite) core 8.3.2 and
[Cloudflare's preset](https://github.com/cloudflare/oxlint-config) 0.3.0. The two switch on 532 distinct rules. The rule for
choosing, applied to each rule's Oxlint category:

- **Taken:** every rule either preset switches on in `correctness` (code that is wrong), `suspicious` (probably wrong)
  or `perf`, and `pedantic` or `restriction` rules only where both presets switch them on. Where both set one, Ultracite's
  options win. `jest/no-focused-tests` stands in for Cloudflare's `no-only-tests` plugin: a left-over `.only` skips the rest of a suite.
- **Left out:** `style` rules (taste and layout, a formatter's job), `nursery` rules (unstable), type-aware rules (the action
  has no installed dependencies, so they would misreport; a repository runs them in its own config, see the `codebase`
  skill's lint page), Cloudflare's `quality` plugin (the anti-slop rules above) and `@nkzw` (React and `instanceof` taste).
- **Removed after measuring:** `eslint/no-redeclare`, which flags Effect's own `const X = Schema...` plus `type X` pair;
  TypeScript already refuses a real redeclaration. `jsdoc/check-tag-names` accepts `@vitest-environment`, which it
  otherwise flagged in 143 files.

Measured on six estate repositories before release: 42,778 new findings from 80 of the rules, led by
`typescript/no-non-null-assertion`, `eslint/no-shadow`, `eslint/no-await-in-loop`, `unicorn/no-array-sort` and
`eslint/eqeqeq`. Checking time rose by up to 3.2 seconds per repository (AL erp, 21.7 to 24.9 s); the others moved under a second.

### Changing a rule

The sources are copied under [`lint/vendor/rat-stack`](lint/vendor/rat-stack/UPSTREAM.md), which records the upstream
commit and every local change. After changing a source, run `cd lint && npm ci && npm run build` and commit `lint/dist`;
CI rebuilds it and fails on a stale bundle. Add a case to `scripts/test-shared-lint.py` that the change must flag and
one it must not.

### Fallow: dead code, duplication, complexity (19 Dec 2026)

The action runs [fallow](https://github.com/fallow-rs/fallow) (MIT) on JavaScript and TypeScript repositories, **warn-only**
(Waseem, 19 Dec 2026; estate-checks warns only, whatever `fail-on-findings` says). It finds unused files, exports and
dependencies, duplicated code, import cycles and overly complex functions.

- **Which repositories:** any with a `package.json` at the root. Others skip it with a one-line note.
- **On a pull request:** only when the repository has its own `.fallowrc.json`. It runs `fallow audit --base <PR base>` and
  annotates the findings the pull request introduces (ten per step; the summary counts all). A repository with no
  `.fallowrc.json` gets no pull request annotations at all, so untuned noise never reaches a pull request. A pull request needs
  `actions/checkout` with `fetch-depth: 0`. A sparse checkout is a partial clone: the action fetches the base tree's omitted
  files in one request first (`scripts/fetch-base-blobs.sh`), because fetched one at a time they held every audit on
  automancer-auto for its full 180 s (t41677). fallow gets 60 s.
- **On any other event:** one full `fallow --format json` run. Counts per category go to the job summary. On the default branch
  the JSON is kept as the `fallow-report` artifact (30 days), for the weekly clean-up routine to read.
- **Estate defaults** are in [`fallow/base.json`](fallow/base.json): `ignoreExportsUsedInFile: true`, and health limits of
  cyclomatic 30, cognitive 30 and CRAP 100000 (CRAP needs coverage data the step does not have, so it is off in practice).
  A repository's `.fallowrc.json` is layered over them by a wrapper config the step generates, so the repository needs no
  `extends` line. Arrays and scalars in the repository's file replace the base's values; objects merge field by field.
  Only `.fallowrc.json` is read; other config names are ignored here.
- **Cost:** it installs the pinned fallow from `fallow/package-lock.json` (`npm ci --ignore-scripts`, bounded and retried, about
  two seconds) and runs in one to three seconds. Fallow's telemetry is off and the step sets `FALLOW_TELEMETRY=off`.
  The cache is kept outside the checkout (`FALLOW_CACHE_DIR` under the step's scratch folder, which wins over
  a repository's `cache.dir`), so a run leaves no `.fallow/` in the caller's checkout and a `.fallow/` a
  pull request brings along is neither read nor written (t44616).
  It needs Node 22+; missing Node, an unresolved base or a fallow failure is a "could not run" warning, never a failure.
  On the booking pilot it gave the same results with or without `node_modules`.
- **Tuning a repository:** write its `.fallowrc.json` (`entry` points, `ignorePatterns`, `ignoreDependencies`, framework
  settings) until a full run's counts are findings worth fixing, then pull request annotations switch on by themselves.
- **Move the version:** change `fallow/package.json`, run `npm install --package-lock-only --ignore-scripts` in `fallow/`,
  and run `scripts/test-shared-fallow.py`.
- `check-fallow: 'false'` skips it; `fallow-findings-count` is its output.

Repositories whose CI calls only `tier@v1` — and so never runs the root action's
fallow step — call [`fallow`](fallow/action.yml) instead:
`uses: Automancer-Ltd/estate-checks/fallow@v1`. It is the same warn-only step
(checkout at `fetch-depth: 0`, the shared script, the `fallow-report` artifact on
the default branch) with none of the root action's other checks, so it adds no
Semgrep install and no gate. Its inputs are `check-fallow`, `baseline-commit` and
`token`; its outputs are `findings-count` and `report-dir`. A consumer running
both the root action and this one should set `check-fallow: 'false'` on the root
action to avoid a second run.

## Known Gaps & Precision Decisions

Under Automancer CI standards, **precision beats recall**: a check that produces false positives will be ignored or disabled. The following patterns are intentionally out of scope:

1. **Third-Party SDK Clients**: High-level SDKs (e.g. AWS SDK, Stripe, OpenAI, Anthropic, Convex) that implement internal retry policies, exponential backoffs, and client-level timeouts are not flagged.
2. **Streaming Subprocesses**: Asynchronous long-lived subprocesses started via `spawn(...)` without synchronous completion waits (such as background daemons or piped streams with custom lifecycle management) are not flagged by the sync/exec rules.
3. **Internal Helper Wrappers**: Generic wrapper functions accepting an options object (e.g. `function customFetch(url, init)`) are not flagged at caller sites when the helper encapsulates the configuration.
4. **Low-Level Socket APIs**: Direct TCP/TLS socket connections via `net.connect` or `tls.connect` with custom event listeners are not parsed.

For the workflow standards check the precision decisions are listed in
[its own section](#workflow-standards-testing-ci-rules-1-4).

---

## Scope: Server vs. Browser & Test Files

### Priority on Server, Queues, and Workflows
The estate checks primarily protect **backend servers, queue workers, background schedulers, and CI workflows**. An unshielded call in these environments risks indefinite hangs, frozen processing loops, blocked deployment queues, or consumed runner budgets.

### Browser UI Code & Scoping
In frontend client applications (e.g. React/Vite single-page apps, authoring canvases, or internal dashboards), calls to `fetch()` frequently query local development backends or same-origin APIs. While bounding browser fetches is good practice, repositories can cleanly scope out browser-only directories using the `exclude-paths` input without needing inline suppression comments on every UI call:

```yaml
- uses: Automancer-Ltd/estate-checks@v1
  with:
    exclude-paths: 'tools/**, src/ui/**, frontend/**'
```

### Warnings, not failures
By default (Waseem, 2026-09-27) the check never fails a job. Each finding is an inline warning annotation on the PR diff, plus a row in the job summary that says the findings are not blocking. A check that could not run (Semgrep crashed, the baseline was missing, the scan result was invalid) is a loud "could not run" warning, never a silent pass. Address the warnings in the PR or a follow-up. A repo can opt into blocking with `fail-on-findings: 'true'`, which also makes "could not run" fail; the summary then says the findings fail the job instead of calling them non-blocking (t44672).

### Exclusions must not hide server code
When `exclude-paths` covers a file that is recognisably server-side (a Next.js `app/api/` or `pages/api/` route, a `route.ts` under `app/`, a file declaring `"use server"`, or a `convex/`, `server/`, `workers/` or `functions/` folder), the check raises a warning naming the file. Exclude browser-only code, never server code.

### Test Files Excluded by Default
By default, test directories and test files (`*.test.*`, `*_test.py`, `tests/**`, `__tests__/**`) are excluded from scanning. Test suites are already bounded by the test runner's global timeout (e.g. Jest, Vitest, pytest), so testing subprocesses and assertions does not require duplicate manual timeouts. To customize or disable this exclusion, override `exclude-test-paths`.

---

## Secret scan that read nothing (t44655)

`scripts/scan-secrets.sh` runs gitleaks and fails unless the output says it scanned
at least one commit. gitleaks 8.30.1 exits 0 and prints "no leaks found" when Git
failed and it read nothing: a commit or range that is not there, a folder Git
refuses ("dubious ownership", which is what a container sees when the checkout
belongs to another user), or no repository at all. It prints "0 commits scanned."
each time. A green step that read nothing is not a scan.

Fetch the pin and the step, then call it with the same arguments the repository
already gives gitleaks. With no arguments it scans this checkout's history.

```yaml
- name: Scan for secrets
  timeout-minutes: 5
  run: |
    set -euo pipefail
    curl -fsSL --max-time 60 -o "$RUNNER_TEMP/fetch-gitleaks.sh" \
      https://raw.githubusercontent.com/Automancer-Ltd/estate-checks/v1/scripts/fetch-gitleaks.sh
    curl -fsSL --max-time 60 -o "$RUNNER_TEMP/scan-secrets.sh" \
      https://raw.githubusercontent.com/Automancer-Ltd/estate-checks/v1/scripts/scan-secrets.sh
    bash "$RUNNER_TEMP/fetch-gitleaks.sh" 8.30.1 "$RUNNER_TEMP"
    PATH="$RUNNER_TEMP:$PATH" bash "$RUNNER_TEMP/scan-secrets.sh" \
      git --redact --no-banner --config .gitleaks.toml --log-opts=HEAD
```

A repository that scans a range passes that range through in place of
`--log-opts=HEAD`. A finding fails with gitleaks's own exit code, so a hook that
separates findings with `--exit-code 99` keeps doing so. A missing `gitleaks`
fails the step rather than passing.

`git --staged` is the one call this does not judge by the commit count: gitleaks
reports "0 commits scanned" for it even when it read the index, so that mode
fails only when the output carries an error line. `scripts/test-scan-secrets.sh`
proves the refusal on a missing commit, a refused folder and no repository, and
the pass on a clean history.

---

## Adoption

Repos adopt the check via the GitHub Actions composite action.

### GitHub Actions Workflow Snippet

Add the scanner as a step in the existing CI job, after its checkout, including
for docs-only changes. It needs full history for differential scanning:

```yaml
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - name: Run Estate Checks
        uses: Automancer-Ltd/estate-checks@v1
```

Keep the caller's existing required job. The scanner needs no job or gate of its
own. CI trigger, runner and timeout rules live in the estate's `testing` skill (CI area).

### Action Inputs

| Input | Description | Default |
|---|---|---|
| `baseline-commit` | Baseline commit SHA to diff against on pull requests. Auto-detected from `github.event.pull_request.base.sha` on PRs. | `""` |
| `check-installs` | Set to `'false'` to skip the install-timeout gate (a step installing packages with no `timeout-minutes` on the step or its job fails the run; see [Install timeouts](#install-timeouts-workflow-steps-that-install-packages)). | `'true'` |
| `check-fallow` | Set to `'false'` to skip the fallow warnings (dead code, duplication, complexity; see [Shared fallow check](#fallow-dead-code-duplication-complexity-19-dec-2026)). | `'true'` |
| `check-lint` | Set to `'false'` to skip the shared lint warnings (Automancer's Oxlint rules from the Rat Stack; see [Shared lint rules](#shared-lint-rules-from-the-rat-stack)). | `'true'` |
| `check-workflows` | Set to `'false'` to skip the workflow standards warnings (`testing` CI rules 1-4, cost guards and token safety, warn-only). | `'true'` |
| `exclude-paths` | Comma- or newline-separated paths or glob patterns to exclude from scanning (e.g. browser UI folders). | `""` |
| `exclude-test-paths` | Comma- or newline-separated test paths or globs to exclude (set to empty to disable default test exclusions). | `'*.test.*, *_test.py, tests/**, __tests__/**'` |
| `fail-on-findings` | `false` (default): warnings only. `true`: findings and "could not run" fail the job. `auto` is a legacy alias for `false`. | `false` |
| `rules-path` | Custom path to Semgrep rules file. | Bundled `rules/unbounded-calls.yml` |
| `token` | Fetches a pull request's base commit when a shallow checkout lacks it and keeps no credentials (`persist-credentials: false`). It reaches git through the environment, never `.git/config`. | `${{ github.token }}` |
| `semgrep-version` | Pinned Semgrep CLI version. Only the version `requirements/semgrep.txt` locks installs; another version must already be on the runner (see [What the action installs](#what-the-action-installs-and-what-it-sends)). | `1.179.0` |

### Pull Requests vs. Default Branch Behavior
- **Pull Requests**: The action automatically detects `github.event.pull_request.base.sha` and invokes Semgrep with `--baseline-commit`. **Only newly introduced unbounded calls are reported, as warnings on the PR.** Existing baseline findings in the repository are ignored, enabling incremental adoption without blocking ongoing work.
  > [!IMPORTANT]
  > Differential scanning requires a resolvable base commit in git history. `actions/checkout` must be configured with `fetch-depth: 0`. If the baseline commit cannot be resolved on a pull request, the action raises a "could not run" warning with the fix, rather than falling back to a full repository scan.
- **Default Branch (`main`)**: The action scans the entire codebase and publishes a report to the GitHub Actions Job Summary without failing the build (`fail-on-findings: false`).

---

## What the action installs, and what it sends

The action runs inside the consumer's job, next to that job's `GITHUB_TOKEN` and any secret
the job reads, so everything it installs is locked by hash (19 Dec 2026, t40749):

- **Semgrep and every dependency** come from `requirements/semgrep.txt`: exact versions and
  sha256 hashes, wheels only, into a separate environment linked at `~/.local/bin/semgrep`.
  `pysemgrep` is linked beside it: `semgrep` runs `pysemgrep` by name from `PATH`, so a copy already
  on the runner would otherwise run instead of the locked one (t41533).
  Until then only Semgrep itself was pinned, and its 65 other packages resolved fresh on every
  run, so a hijacked or newly released dependency would have run in every consumer job. A
  changed hash or a dependency missing from the lock now stops the install
  (`scripts/test-install-semgrep.sh` pins the refusal of an unlocked version).
  When the runner has no `uv`, the installer first installs the hash-locked `uv`
  from `requirements/uv.txt` into a throwaway environment and lets it fetch
  Python 3.12 — a runner whose `python3` is newer than the locked wheels
  (3.15, 19 Dec 2026) still gets the same interpreter the uv path uses.
- **PyYAML**, installed only when the runner's Python lacks it, comes from `requirements/pyyaml.txt`
  the same way.
- **oxlint** for the shared lint comes from `lint/package-lock.json` (integrity hashes, `npm ci
  --ignore-scripts`).
- **fallow** comes from `fallow/package-lock.json` the same way.

The scan reads only the bundled rules file and runs with `--metrics off --disable-version-check`,
and the setup step's `semgrep --version` runs with `SEMGREP_ENABLE_VERSION_CHECK=0`. The action
makes no call to semgrep.dev, even on a runner with a Semgrep login or `SEMGREP_SEND_METRICS` set.

To move Semgrep to a new version, change `requirements/semgrep.in` and the `semgrep-version`
default together, then regenerate the lock with the command at the top of `requirements/semgrep.txt`.
CI fails while the two disagree. `requirements/uv.txt` locks the `uv` the no-uv fallback
bootstraps; regenerate it the same way from `requirements/uv.in`.

---

## Suppressions

For rare cases where an outside call is deliberately unbounded—such as an intentional server-sent event (SSE) stream or a long-poll managed by an external watchdog timer—suppress the rule inline with an explanatory reason:

### JavaScript / TypeScript
```javascript
// nosemgrep: fetch-no-signal - intentional long-poll stream with external abort watchdog
const response = await fetch("https://stream.example.com/events");
```

### Python
```python
# nosemgrep: python-requests-no-timeout - legacy migration worker with outer process watchdog
response = requests.get("https://internal.service/export")
```

### Shell & Workflows
```bash
# nosemgrep: shell-curl-no-timeout - watchdog service running health poll
curl -sS "http://localhost:8080/health"
```

---

## Release Process & Updates

### Releases and Tagging

A merge updates source; consumers execute `v1`. Before changing it:

1. Confirm the candidate merge tree passed this repo's required `check` job.
2. In an owned disposable consumer PR, pin both actions to the candidate SHA.
   Prove tier outputs and scanner annotations in the runner, then close the PR
   unmerged. Keep its CI link in the release notes. A consumer without a tier
   step (inbox-labeller since its #36) needs one added in that PR, and its
   workflow `permissions:` need `pull-requests`, `actions` and `checks: read`,
   or the tier reads HTTP 403 and falls back to `standard` (inbox-labeller#37).
3. Record the old `v1` SHA with `git ls-remote --tags origin refs/tags/v1`.
4. Push the next semver tag (for example `v1.12.3`) at that candidate as an
   ordinary tag push, then publish its GitHub release. Never force-push a semver
   tag: the repository ruleset `protect-semver-release-tags` (ID 28360478)
   blocks every update and deletion of `refs/tags/v1.*` with no bypass actor,
   and immutable releases lock the published release and its tag. Read the
   release back and require its `.immutable` field to be `true`:

   ```sh
   gh api repos/Automancer-Ltd/estate-checks/releases/tags/<tag> --jq .immutable
   ```
5. Move `v1` to the same candidate with a forced tag push. `v1` is deliberately
   outside the ruleset, so it remains the only moving name. The estate git guard
   refuses that forced push; set
   `GIT_GUARD_ALLOW=1 GIT_GUARD_REASON='<release, rollback SHA>'` on that push only.
   Read both remote tags back and require the candidate SHA.
6. Invoke `v1` in the disposable consumer once more. A release is verified when
   the runner downloaded the new SHA and its checks behaved correctly.

The two protections are independent. The ruleset refuses a moved or deleted
`v1.x.y` tag for every app and person, so deleting a release cannot unlock its
tag. Immutable releases also lock the release's assets to the published commit
and generate a release attestation. `v1` matches neither the ruleset nor a
release, so it stays the only name that moves. Both are repository-admin
settings; an installed app with `contents: write` cannot change them.

Rollback: move `v1` back to the recorded previous SHA and read it back. Semver
tags cannot be moved or deleted, so a bad numbered release is superseded by a new
semver tag and only `v1` moves for a rollback. `deploy.json` exposes the live `v1`
revision for Guardian at
`https://api.github.com/repos/Automancer-Ltd/estate-checks/commits/v1` (`.sha`).

The checkout belongs to tracker project `estate-ops` as an additional repository.
That project's primary repo stays `Automancer-Ltd/automancer-ops`.

Web-only estate-watch deploy checks do not apply. They stay visible as warnings
until a web surface exists, and that visibility is the record:

- no Sentry project, because nothing serves errors to a browser
- no UptimeRobot monitor, because there is no public URL
- no `projects.json` or obs `apps.json` registry entry, so `deploy.start` warns
  that the product is not in the registry

Do not register a fake web product to clear those warnings.

## disk-ready: wait for the real disk on boat (t23520)

A job on a boat.dev `ci-base` VM can start while boat is still swapping in the snapshot disk; a step then loses its working directory (`uv_cwd`, "Unable to read current working directory"). Put this as the first step of every job that can run on boat:

```yaml
steps:
  - uses: Automancer-Ltd/estate-checks/disk-ready@v1
  - uses: actions/checkout@v7
```

Every job uses `@v1`, including one that holds a deploy key (t39853).

It runs the same test as `boat-job` (t10986): `/var/lib/ascii-lazy` absent, or `hydration-done` present, no `active` marker, and the workspace filesystem not fuse. It waits up to `timeout` seconds (default 180) and then fails the job. Where `/var/lib/ascii-lazy` does not exist (GitHub-hosted, Blacksmith) it returns at once. Roll back by removing the step.
