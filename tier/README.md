# CI tier — run CI in proportion to the change

Last verified: 2026-11-01 on a Boat lane VM (touched-files, t12481)

`Automancer-Ltd/estate-checks/tier@v1` decides how much CI a change needs.
Waseem's rule (2026-10-03): a docs-only change runs no CI, a small scoped fix
runs a quick core set, everything else runs the repo's normal suite. Extended
suites stay on the production-deploy path, never on pull requests. It is plain
rules, not a model: the same change always gets the same answer.

| Tier | When | The repo runs |
|---|---|---|
| `none` | a pull request whose every changed file is documentation that no code reads | nothing but the gate |
| `core` | at most `small-max-files` non-doc files and `small-max-lines` changed lines, nothing that always needs the full suite, and at most `core-max-tests` test files naming the changed code | its quick job: lint, typecheck, and the tests in `direct-tests` (target under 2–3 minutes) |
| `standard` | everything else, dispatches, tags, unmatched pushes, and any classification failure | its normal CI |

The label `ci:full` on a pull request forces `standard`, and so does a repository
variable `CI_FULL` with any non-empty value. An action cannot read the `vars` context, so the
workflow passes it: `ci-full: ${{ vars.CI_FULL }}` as an input of the tier step (a workflow-level
`env: CI_FULL: ${{ vars.CI_FULL }}` works too). A repository that has not added that line ignores the variable.

**Release proofs.** Dispatches and tags always run `standard` (t20703). A push to the
default branch may return `none` when a successful same-repository pull request run has
the same head tree and its successful CI job records `tier=standard` for that tree.
The notice names the reused PR run. Missing proof or an API error runs `standard`.
`CI_FULL` also forces `standard`.

**Unsure means full.** The quick job's test list comes from a name search, not the test runner's
dependency graph. Where the search cannot place a change with confidence the tier is `standard`:
any deleted or renamed code file; a test fixture, helper, mock or setup file (by folder or name) that
not exactly one test file names; a changed source file that no test names; a test file the scan could not read.
Source is every programming-language ending, and a script with no ending whose first line is `#!` (t44672).
A change of several source files must cover each of them: one covered file does not carry an uncovered one.

**The `reason` output holds text that came from a pull request** (file names, labels, error text).
The classifier cuts it to letters, digits, space and `. , : / # + = _ -` at the source, but a workflow must
still never write `${{ steps.tier.outputs.reason }}` into a `run:` script. Pass it as `env:`
(`env: { REASON: "${{ steps.tier.outputs.reason }}" }`) and read `"$REASON"`.

## Zero configuration by default

Most repositories pass no inputs. The built-in lists live in `classify.py`:

- **Documentation:** every `.md` and `.rst` file, except under folders where
  markdown is usually product, content or test data (`src/`, `content/`,
  `pages/`, `_posts/`, `skills/`, `prompts/`, `templates/`, `public/`,
  `static/`, `.agents/`, `.claude/`, fixtures and test folders). Product,
  content, page and test markdown stays excluded even if a repository passes
  `docs-include`. That input can name one non-runtime agent or skill directory
  (for example `.agents/skills/verify-dissidium/**`) so a Markdown-only change
  there is documentation. Code that reads an included file still makes it code.
- **Always the full suite:** CI files, dependency manifests and lockfiles,
  toolchain and runtime versions, TypeScript/lint/test/bundler config,
  Dockerfiles, schema files, SQL and migrations, and hosting config.
- **Database tests and their harness always run the full suite.** A path
  naming postgres, `pg`, `db` or `database` tests (`test_x_postgres.py`,
  `x.postgres.test.ts`, `x.db.test.ts`, `tests/db/`, `scripts/ci-postgres-tests.sh`)
  is `standard`, because a quick job may let database tests skip. KG PR #646
  changed one, passed core with them skipped, and reddened master (t4647).
- **Test setup always runs the full suite.** Every test runs it, yet no test
  names it, so core would find no tests and run lint alone. That covers pytest's
  `conftest.py`, and any file a test-runner config (`*.config.*`,
  `vitest.workspace.*`, `package.json`) names under `setupFiles`,
  `setupFilesAfterEnv`, `globalSetup` or `globalTeardown`, such as
  gdp-chorus's `src/test/setup.ts`. Consumers no longer need to list setup
  folders in `full-paths`.
- **Who reads the docs is detected, not declared.** When the answer depends on
  documentation, the action checks out the code and searches every non-doc file
  for each changed doc's path, its file name, or a folder on the way to it. A
  document counts as unread only when nothing names it at all (t44824). The
  earlier rules asked for a path shape and missed the rest: Rust's
  `include_str!`, Go's `//go:embed` (a comment line, and comments were skipped),
  a `README` or a folder held in a constant (`NAME = "README.md"`,
  `DIR = "handbook"`), `join(__dirname, "/docs")`, pytest's `--doctest-glob=*.md`
  and markdownlint-cli2's `"**/*.md"` globs. Each of those took `none`. A name
  has to stand on its own, so `guide` does not match inside `guides`, and a name
  of one or two characters is ignored. An explicit skip is still not a read:
  `find -not -name`, `--exclude` and systemd `Documentation=`. Any other hit
  makes that doc count as code, including a mention in prose or a comment,
  because the wrong side to be unsure on is the one that skips the suite. A test
  that starts reading a doc next month is picked up without anyone editing a
  list. Records are data, not readers: `.jsonl`, `.ndjson`, `.csv`, `.tsv` and
  `.log` files are skipped, and a `.json` or `.txt` file counts only when it
  names the doc's full path, as a manifest a program loads does (t6067). A
  document that is read and that no test names is `standard`, never the quick
  job with an empty test list.

**The quick job's tests are named, not traced.** Globs — the built-in test
patterns and the `test-globs`, `docs*` and `full-paths` inputs — expand brace
alternation: `tests/**/*.test.{ts,tsx}` matches both suffixes. Before 21 Nov
2026 a declared brace pattern matched nothing silently, so every small change
in that repository ran the full suite (t23443). For a core change the action
lists the test files that refer to a changed file by folder and name
(`lib/costEnvelope`, `lib.costEnvelope`, or `engine/effects` for an index
module), including a deleted file or a renamed file's old path, plus any
changed test files that still exist, as the `direct-tests` output. Following
every import (`vitest related`) selects most of a suite when a small change
touches a widely imported module: in dungeon-master a one-line change to
`convex/lib/costEnvelope.ts` ran past six minutes on one runner. Typecheck
covers every other caller, and the full suite runs on the next standard
change. If more than `core-max-tests` (default 30) test files name the change,
it is not a low-risk change and the tier is `standard`.

Convex modules also match their generated API names: `convex/feedback.ts`
matches `api.feedback` and `internal.feedback`; nested folders become dots
(`convex/pipeline/data.ts` matches `api.pipeline.data`). Direct imports still
match. If any changed Convex file has no matching test, the tier is `standard`,
even if another changed file has tests. A Convex change cannot pass on lint
and typecheck alone.

Inputs exist for the exceptions:
- `docs-paths: none` for a repo where markdown is the product (a site,
  a skills repo).
- `full-paths` for code only a non-unit CI job exercises (playtest or deploy
  scripts, shared test harness), so a small change there still runs the full
  suite.
- `docs-paths` / `docs-exclude` to replace or narrow the documentation default.
- `docs-include` to name a non-runtime agent or skill directory as
  documentation. It does not reclassify product, content, page or test
  markdown, and it does not override `full-paths` or reader detection.

## Sparse checkout for asset-heavy repositories

The optional checkout inputs pass directly to `actions/checkout` when the
classifier needs to scan files. Defaults preserve a full checkout, so a
repository whose tree is mostly assets or records should set `sparse-checkout`:
automancer-auto's unsparse tier checkout fetched 975 MB and took about 40 s on
every push that needed a scan (t6067).

| Input | Default | Meaning |
|---|---|---|
| `sparse-checkout` | empty | Newline-separated directories (cone mode) or patterns (non-cone mode). Empty checks out the full repository. |
| `sparse-checkout-cone-mode` | `'true'` | Use cone mode. Set `'false'` for gitignore-style patterns. |

Retain every file the classifier reads: code, tests, docs and configuration.
Exclude only binary asset trees that cannot contain source, tests or doc
readers. Missing readers or tests can produce an incorrect tier or an incomplete
`direct-tests` output. The classifier cannot detect that a consumer omitted them.

For example, a repository whose classifier-readable files are all in the
listed directories or at the root can use:

```yaml
- id: tier
  uses: Automancer-Ltd/estate-checks/tier@v1
  with:
    sparse-checkout: |
      .github
      src
      tests
      docs
      config
```

Cone mode also includes root files. Adapt the list to the repository; include
all other source, test, documentation and configuration directories. To exclude
an asset directory with patterns, set `sparse-checkout-cone-mode: 'false'`.
These inputs affect only the tier action's conditional checkout. They do not
configure checkout in other jobs or change history depth or tier selection.

**The tier never shallows the caller's checkout.** Repositories that need git
history (gitleaks scans, merge-base checks) check out with `fetch-depth: 0`, as
`estate-checks@v1` itself requires. When the workspace already holds the commit
at full history (`HEAD` is `GITHUB_SHA` and the clone is not shallow), the tier
skips its own checkout and scans that tree, so later steps keep their history
(al-ui PR #245 hit `unknown revision` on `git rev-parse HEAD~1` before this).
Only a workspace that misses the commit gets the tier's own shallow checkout.

## Path-filtering steps on what a change touched

`touched-files` is the output to path-filter steps on: a JSON array of every
path the change touched, including a deleted file and the old path of a rename.
`changed-files` lists only paths that still exist, for a step that lints or
tests them, so a filter on it misses a change that deletes a file under the
folder it guards (t12481). Both are `[]` when the tier needs no file list (an
already-tested push, a classification failure, 300+ files on a push), so a
filter must run its step on `[]`:

```yaml
- if: >-
    steps.tier.outputs.tier != 'none' && (steps.tier.outputs.touched-files == '[]' ||
    contains(steps.tier.outputs.touched-files, 'packages/'))
```

`contains` matches a substring of the JSON text, so `'packages/'` also matches
`apps/x/packages/y.ts`. Where that matters, anchor on the opening quote
(`'"packages/'`) to match only the top-level folder.

## How each tier is decided

- **Pull request:** the PR's file list from the REST API. A rename counts as
  both its old and new path, so moving code into `docs/` is not docs, and a
  renamed or deleted code file is `standard`.
- **Push to the default branch:** reuse a same-tree successful standard PR CI job,
  or run `standard` if no proof is found. The lookup starts from the pull requests
  that contain the pushed commit (`commits/{sha}/pulls`), reads at most three of them,
  and at most three runs on each head, so a push with no proof makes a fixed handful
  of API reads, not one per PR run (t26793).
- **Dispatch or tag:** `standard`, without an API read.
- **Anything else** (`schedule`, another branch, an API error, a failed checkout): `standard`. The action never fails the job.

## Wiring a workflow

Use one job when the complete verdict is under about five minutes. A later push checks the successful PR job's tested-tree notice. Scanners run
even on documentation-only changes. The job has no dependency or job-level
condition, so it always reports and can be the required context.

```yaml
permissions:
  contents: read
  pull-requests: read
  actions: read
  checks: read

jobs:
  check:
    name: check
    runs-on: ${{ fromJSON(vars.CI_RUNNER || '"ubuntu-latest"') }}
    timeout-minutes: 5
    steps:
      - id: tier
        uses: Automancer-Ltd/estate-checks/tier@v1
        with:
          job-name: check
          ci-full: ${{ vars.CI_FULL }}
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: Automancer-Ltd/estate-checks@v1
      # Add the repo's existing setup/lint/typecheck steps here, conditional on
      # steps.tier.outputs.tier != 'none'. For core, pass direct-tests to the
      # existing test runner as paths; for standard, run the normal suite.
```

A consumer must connect every tier to its actual commands; this snippet only
shows action placement. CI structure, including the measured exception for
parallel jobs and deploy workflows, lives in the estate's `testing` skill (CI area).
