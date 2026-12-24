# Estate Checks — Living Specification

Last verified: 2026-10-21 on auto-vps

> Internal living spec. Update the relevant module section in the SAME branch
> as any behaviour change. Last verified against the code: 2026-10-21.

## North star

Give repositories a shared CI check for outside network and subprocess calls that have no time limit, for the mechanical workflow rules of `testing` (CI area), for workflow steps that install packages with no `timeout-minutes`, and for Automancer's shared lint rules, so all four are reported by a guard rather than remembered from prose.

## Key principles

- Report new findings on pull requests and all findings on full scans.
- Warn by default. Allow callers to make findings and scan failures blocking.
- Keep findings precise. Exclude test files by default and allow path exclusions.
- Treat a scan that could not run as a visible warning, not a clean result.
- Keep Python bytecode caches untracked and ignored. Script runs must not change tracked cache files.
- Install nothing into a consumer's job that is not locked by hash, and send nothing from it: Semgrep, its dependencies and PyYAML come from `requirements/`, and the scan runs with metrics and the version check off.

## Module map

### Composite action (`action.yml`)

- What it does: Sets up Semgrep, selects a pull request baseline or a full scan, applies exclusions, and runs the rule set. It supports custom rules, strict mode, and a findings count output. In the same job it runs the workflow standards check against the caller's own workflows and exposes its warning count. `check-workflows: 'false'` skips that second check. A third step runs the install-timeout gate, which fails the run on an unbounded package install; `check-installs: 'false'` skips it, and its finding count is the `install-timeout-count` output.
- A pull request's base commit missing from a shallow checkout is fetched by `scripts/fetch-base.sh`, bounded, with the checkout's own configuration first and then the `token` input through git's environment, so a consumer may check out with `persist-credentials: false` (t41533). The root and standalone fallow actions resolve the base from the explicit input or runner context. A dedicated pull request step prepares the base and any missing fallow blobs. No scanner step receives the fetch token (t43380).
- Every git call these actions make in a caller's checkout carries the same protection against the checkout's own configuration (t44702, t44824): an earlier step can point `core.hooksPath` at a folder the pull request brings along, and a fetch would run its hook with the token in its environment; the same config can name a credential helper, git proxy, askpass or fsmonitor program, a fetch runs whatever `core.alternateRefsCommand` names, and `.gitattributes` can name a filter. `scripts/git_safety.py` owns the keys (`-c` pairs and appended `GIT_CONFIG_*` environment pairs, so the token pair keeps working) and `GIT_ATTR_SOURCE` set to the empty tree; `scripts/git-env.sh` is what the shell scripts and the action manifests source, so every call site resets the same keys. `GIT_CONFIG_PARAMETERS` is removed rather than overridden: it outranks `GIT_CONFIG_COUNT`, so a parameter an earlier step set would survive the resets. `scripts/test-git-safety.py` plants every such program, the alternate-refs command included, against a token-only loopback server and proves none runs while the fetch still arrives.
- Semgrep is installed by `scripts/install-semgrep.sh` from `requirements/semgrep.txt` (every package by version and sha256, wheels only; `semgrep` and `pysemgrep` both linked, so no other pysemgrep on `PATH` runs; Python 3.12 via uv, which the installer bootstraps from the hash-locked `requirements/uv.txt` when the runner has none) and refuses a `semgrep-version` the lock does not pin. The scan passes `--metrics off --disable-version-check`.
- State: built
- Shaped by: Pull request differential scans, default warning behavior, caller configuration in the action inputs, and tracker t4456 for the blocking install gate, and t40749 for the hash-locked install and the silent scan.

### Unbounded call rules (`rules/unbounded-calls.yml`)

- What it does: Detects calls without a time limit in JavaScript, TypeScript, Python, shell scripts, and workflow steps. The rules cover common HTTP clients and subprocess calls.
- State: built
- Shaped by: The network and subprocess patterns in the rule fixtures and the precision limits in the README.

### Scan result processing (`scripts/generate-summary.py`)

- What it does: Rejects fatal or unexpectedly empty scan results, warns when exclusions hide recognizable server code, and deduplicates findings by rule and call site. It writes warning annotations, a job summary, and the findings count. With `fail-on-findings` the summary says the findings fail the job; otherwise it says they are not blocking (t44672).
- State: built
- Shaped by: The action's warning and strict modes, differential scans, and the validation cases in `scripts/test-validation.py`.

### Workflow standards check (`scripts/workflow-standards.py`, `scripts/test-workflow-standards.py`; YAML reading shared in `scripts/workflow_yaml.py`)

- What it does: Reads the caller's `.github/workflows/*.yml` and annotates breaches of `testing` CI rules 1-4. On a pull request it reports the warnings in the workflows the change edits and leaves the others alone (t44672) — a job with no `timeout-minutes` or one below the 20-minute floor (literal, or a value an expression chooses with `&&`/`||`), a workflow with no concurrency group, a `push:` without a branch filter or filtered away from the default branch, an organisation job whose `runs-on` is a hosted label literal instead of `vars.CI_RUNNER`, and an `on: schedule` trigger (`workflow-schedule-trigger`). A schedule has no exception (`testing` CI rule, 21 Oct 2026). Warning only: it exits 0 with findings, and a workflow it cannot parse is reported as a warning rather than a clean result. Parses with `yaml.compose` so each annotation carries the line of the key at fault. The tests pin every rule against a fixture that must be flagged and one that must not.
- State: built
- Shaped by: The `testing` CI rules, precision-over-recall (personal repositories, expressions with no literal value, self-hosted labels, tag-only pushes and any limit at or above the floor are deliberately not judged), Waseem's 2026-09-27 warn-only decision, and his 19 Nov 2026 rule that a time limit only stops a stuck job (a floor of 20, 30 extended or release-proof, replacing the 5/10-minute caps). Contradiction 7 of `/opt/automancer/auto/plans/repo-shaping-2026-10-15.md`. Waseem's 17 Dec 2026 standard (t39853): `tag-pinned-action-in-secret-job` exempts this repository's own actions at `@v1`, reports them at any other reference, and keeps the commit-pin rule for third-party actions; the disk-ready hint always suggests `@v1`. Write permissions (job-level or inherited from the workflow level, including `id-token: write` and `actions: write`, `write-all`) also trigger `tag-pinned-action-in-secret-job` as warn-only (t39723). Token safety (t41533, 20 Dec 2026): `checkout-persists-credentials`, `untrusted-input-in-script` and `pr-target-checks-out-head`, warn-only. A checkout whose later `run:` steps, or a repository script one runs, use git's remote, or that makes a partial clone, is not reported; the README lists every exemption.

### Install timeout check (`scripts/install-timeouts.py`, `scripts/test-install-timeouts.py`, `install-timeout-allowlist.tsv`; YAML reading shared in `scripts/workflow_yaml.py`)

- What it does: Reads the caller's `.github/workflows/*.yml` and fails the run when a `run:` step executes a package install — `pip install` (and `pip3`, `python -m pip`), `uv pip install`, `npm ci`/`npm install`, `apt-get install`/`apt install`, `go install` — while neither the step nor its job declares `timeout-minutes`. Deliberate exceptions are rows (`repo`, workflow path, job id, reason; `*` wildcards) in the shipped `install-timeout-allowlist.tsv`; a malformed row, a missing PyYAML or an unparsable workflow fails loudly rather than passing silently. Parses with `yaml.compose` and annotates on the install command's line.
- State: built
- Shaped by: tracker t4456 (the automancer-ops release check killed 4m38s into an unbounded `pip` install, 19 Oct 2026, run 39332563829) and precision-over-recall: comments, `echo` lines, `timeout`-wrapped commands (with options or a `\`-continued line), expression timeouts and reusable-workflow caller jobs are not findings. t44703: the limit must belong to the same command as the install (split at `;`, `&&`, `||`, `|`; a trailing comment bounds nothing; an `echo` before a separator hides nothing), options may stand between the tool and its verb (`npm --prefix web ci`, `apt-get -y install x`, `pip3 --quiet install x`), and `timeout-minutes: ~`/`null` declares no limit.

### Shared lint (`lint/`, `scripts/shared-lint.py`, `scripts/test-shared-lint.py`)

- What it does: Runs Automancer's shared Oxlint rules (`lint/oxlint.json`: 44 rules copied from the Rat Stack and bundled into `lint/dist` by `lint/build.mjs`, plus 218 of Oxlint's own rules chosen from Ultracite and Cloudflare's presets by category, plus Automancer's own rules from the weekly Rules from lessons routine (t39945) (README, "Built-in rules from Ultracite and Cloudflare")) on the caller's tracked JavaScript and TypeScript. On a pull request it annotates only added lines (within GitHub's ten-annotation limit); otherwise it writes counts per rule to the job summary. It installs the pinned oxlint from the lockfile and ignores the caller's own lint config and `.eslintignore` (`--ignore-path=/dev/null`); the added-line diff is read with `git diff --text`, so a `*.ts -diff` attribute or a zero byte hides nothing, and C-quoted `+++` names (backslash, quote, tab, non-ASCII) are unquoted. Added content cannot hide findings either: hunk rows are counted, so an added `++ n` is not read as a file name; findings take Git's line number from oxlint's byte offset; and a source file oxlint cannot open is a warning
with oxlint's slash-normalised backslash spelling matched back (t44616). Warning only: it exits 0 with findings, and missing Node, an unresolved base or an oxlint failure is a "could not run" warning. `check-lint: 'false'` skips it; `lint-findings-count` is its output.
- State: built
- Shaped by: Waseem's 17 Dec 2026 decision to enforce the Rat Stack's design by shared lint rather than prose, warn-only for now, and the noise measured on six estate repositories that day (one layout rule was about 80% of findings, hence its ranking; t42140 retired that rule, `anti-slop/require-readable-spacing`, after it was 65 to 72% of full-scan findings on 21 Dec).

### Shared fallow (`fallow/`, `scripts/shared-fallow.py`, `scripts/test-shared-fallow.py`)

- What it does: Runs the pinned fallow (`fallow/package-lock.json`) on a repository with a root `package.json`, warn-only, with estate defaults from `fallow/base.json` layered under the repository's own `.fallowrc.json` by a generated wrapper config. `FALLOW_CACHE_DIR` under the scratch `--work` folder keeps fallow's cache outside the caller's checkout, so `.fallow/` is neither left behind nor believed when a pull request brings one along (t44616). On a pull request it runs only when the repository has a `.fallowrc.json`: `fallow audit --base <PR base>` annotates what the change introduces. Elsewhere it runs one full `fallow --format json`, writes counts per category to the job summary, and on the default branch uploads the JSON as the `fallow-report` artifact. In a partial clone (actions/checkout makes one for a sparse checkout) the pull request path first fetches the base tree's omitted blobs in one request (`scripts/fetch-base-blobs.sh`) and runs the audit with lazy fetching off, so a missing blob fails at once instead of being fetched one by one for minutes (t41677). fallow gets 60 s. It always exits 0; missing Node 22, an unresolved base or a fallow failure is a "could not run" warning. `check-fallow: 'false'` skips it; `fallow-findings-count` is its output.
- State: built
- Shaped by: Waseem's 19 Dec 2026 fallow rollout (phase 2, t41230), the shared lint pattern, and the pilots t41227, t41228 and t41229.

### Fallow-only action (`fallow/action.yml`)

- What it does: The same warn-only fallow step as a standalone composite action for consumers whose CI calls `tier@v1` but not the root action (which would also install Semgrep and run its other checks). It checks the repository out at `fetch-depth: 0` with `persist-credentials: false`, runs `scripts/shared-fallow.py` through the same fetch and timeout path, and keeps the `fallow-report` artifact on the default branch. Inputs: `check-fallow`, `baseline-commit`, `token`. Outputs: `findings-count`, `report-dir`.
- State: built
- Shaped by: t43238 — assisted-lives-erp's CI uses only `tier@v1`, so the root action's fallow step never ran there (t41310 found the gap).

### Secret scan (`scripts/scan-secrets.sh`, `scripts/fetch-gitleaks.sh`)

- What it does: Runs the pinned gitleaks (8.30.1, fetched by `scripts/fetch-gitleaks.sh`) and fails unless the output says it scanned at least one commit. With no arguments it scans this checkout's history (`--log-opts=HEAD`); arguments are passed through, so a caller keeps its own range, config and exit code. A finding fails with gitleaks's own exit code. A missing `gitleaks` on `PATH` fails too. `git --staged` is the exception: it scans the index and reports "0 commits scanned" even when it read it, so that mode fails only on an error line.
- Why: gitleaks 8.30.1 exits 0 and prints "no leaks found" when Git failed and it read nothing — a commit or range that is not there, a folder Git refuses ("dubious ownership", as in a container whose checkout belongs to another user), or no repository at all. It prints "0 commits scanned." each time, and an error line (` ERR `) when Git said why. A scan that also read some commits before Git failed is refused the same way: an error line means the read is not complete.
- State: built
- Shaped by: t44655. Measured on gitleaks 8.30.1 on 24 Dec 2026: all three failures exit 0. The Blood branch has the same idea as `tools/scan-secrets` (97fa48f); this is the copy repositories call, and that branch is unchanged. Pre-commit and pre-push hooks in this repository call it, because a hook that calls gitleaks directly has the same hole. A hook keeps `--exit-code 99` so a finding and a broken scan still say different things.

### Repository CI (`.github/workflows/ci.yml`)

- What it does: One required `check` job that always reports. It runs `scripts/check` (the local quick verdict) on every script test, the Semgrep rule fixtures, the scripted path (`verify-estate-checks`, evidence uploaded), and the composite action on this repository. A disposable consumer PR proves hosted behaviour before a release.
- State: built
- Shaped by: The rule fixtures, validation tests, and the composite action's public inputs.

### CI tier action (`tier/`)

- What it does: Classifies a pull request as `none`, `core` or `standard` from the changed files, docs and full-suite globs, test setup a test-runner config names, and size limits; a dispatch, a default-branch push or a tag is always `standard` (see `tier/README.md`, which owns every rule and input). Any failure resolves to `standard`. Source is every programming-language ending plus a script with no ending whose first line is `#!`; a source file no test names, or one uncovered source among several, is `standard` (t44672). A changed document counts as unread only when no tracked file names it at all — by its path, its file name or a folder on the way — so a mention in a comment, a string constant, a `//go:embed` line or a tool glob is a read (t44824). A document that is read and that no test names is `standard`: the quick job must not run zero tests. The classifier runs in Python isolated mode so caller import paths cannot affect its authenticated API reads (t43380). Estate and secret scans stay the consumer's unconditional steps.
- State: built
- Shaped by: Waseem's proportionate-CI decisions of 2026-10-03 (`auto/plans/ci-proportionate-2026-10-03.md`) and the cases in `tier/test_classify.py`.

## Open decisions

No open decisions are recorded in this repository.
