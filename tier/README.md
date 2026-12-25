# CI tier

`Automancer-Ltd/estate-checks/tier@v1` says how much testing a change needs. It follows plain rules: the same change always gets the same
answer. Whenever it is unsure, or anything goes wrong, the answer is `standard`. It never fails the job.

| Tier | When | What to run |
|---|---|---|
| `none` | Every changed file is a document that no code reads, or the same content already passed `standard` | Nothing |
| `core` | At most 3 files and 50 lines of code, none of them on the list below, named by at most 30 tests | Lint, types, and `direct-tests` |
| `standard` | Everything else | The whole suite |

## Use it

```yaml
permissions:
  contents: read
  pull-requests: read
  actions: read
  checks: read

jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - id: tier
        uses: Automancer-Ltd/estate-checks/tier@v1
        with:
          ci-full: ${{ vars.CI_FULL }}
      - uses: actions/checkout@v7
      - if: steps.tier.outputs.tier == 'standard'
        run: npm test
      - if: steps.tier.outputs.tier == 'core'
        env:
          TESTS: ${{ steps.tier.outputs.direct-tests }}
        run: jq -r '.[]' <<< "$TESTS" | xargs -d '\n' npm test --
```

Keep scans for secrets and the main `estate-checks` action outside these conditions: they are for every change.

The label `ci:full` on a pull request means `standard`. So does any value of `ci-full`: an action cannot read a repository's variables, so
the workflow passes it.

| Output | What it holds |
|---|---|
| `tier`, `reason` | The answer, and why |
| `changed-files` | JSON list of the changed files that still exist, to lint or test |
| `touched-files` | The same, with deleted files and the old names of moved ones. Use this one to decide whether a step runs, and run the step when it is `[]`: then no list was needed |
| `direct-tests` | For `core`: JSON list of the tests to run |

`reason` holds text from the pull request. It is cut down to harmless characters, and still belongs in `env:`, never in a script.

## What always means `standard`

- A manual run, a tag, and any event but a pull request or a push to the default branch.
- CI files, dependency lists and lock files, tool settings, Docker files, schemas, SQL, migrations and hosting settings.
- Blood files. `blood test` already skips tests that cannot have changed.
- Tests that need a database, since a quick job may skip them without a word.
- Code that was deleted or moved: only the whole suite finds what still uses it.
- Files that a test runner's settings run before every test (`setupFiles`, `globalSetup` and the like), and pytest's `conftest.py`.
- A fixture, helper, mock or setup file, unless exactly one test names it.
- A file that no test names, whatever it is: source in any language, settings, data. Only a document or a picture that no code names is let
  off.
- A document, picture or font that code reads, unless a test names it, or names every file that reads it.
- A document that code only might read, unless a test names it or one of those files.
- A test file that could not be read.

## What counts as a document

Every `.md` and `.rst` file, except where such files are usually part of the product: `src/`, `content/`, `pages/`, `_posts/`, `public/`,
`static/`, fixtures, tests, `skills/`, `prompts/`, `templates/`, `.agents/` and `.claude/`.

A document that code reads counts as code. The action looks through every other file of the repository for whatever could read it, and tells two
kinds apart:

| What the other file holds | What the changed document gets |
|---|---|
| Its path or its name, or the path of a folder it is in, such as `docs/` | It counts as code: the tests of what reads it, or the whole suite |
| Only a hint: an ending such as `*.md`, a name with a hole such as `${name}.md`, or the bare word `"docs"`, in a file that also reads or lists files | The tests that name it, hold the hint or name such a file, or the whole suite when there is none |
| Neither | Nothing. When this holds for every changed file, `none` |

Names in prose and in comments do not count, and neither does a list of what to leave out. A path that a program only compares, as in
`path.startsWith("docs/")`, does not count either, unless that program goes through a whole tree. Nor does what looks like a hint and cannot mean the
document: a name with a hole in another folder, as in `join("notes", `${name}.md`)`, the addresses `**/*` in a browser test, a list of kinds such as
`[".ts", ".md"]` in a program that looks for no files, or a bundler's table.

Settings in a `.json` at the top of the repository, such as `.release-notes.json`, read nothing here when no other file names them or starts a program
called `release-notes`: the answer names them. The menu of a documentation site, `docs.json` or `mint.json`, does count.

A common name such as `README.md` counts only at the top of the repository. Files that are not text are searched for the name and the path too. A file that cannot be opened means `standard`.

What it cannot see, so `none` does not speak for it:

- A program from outside the repository that reads such settings, and through them the document.
- Other markdown files, lock files, `.csv` and `.jsonl` that name the document. They are taken for text and records, not for readers.
- A command that a program puts together from pieces, or that it reads from outside the repository.
- A path that one file holds under a name of its own choice, and another file uses.
- A tool that goes through every file by itself, such as `prettier --check .`.
- An order to include a document that stands only in the prose of another document.

It also runs tests for some documents that nothing reads: a script that sorts changed files by `.endsWith(".md")`, a file name made up inside a test, or
a name with a hole whose folder is not written beside it.

## How tests are found

`direct-tests` lists the tests that name a changed file by its folder and name (`lib/cost`, `lib.cost`), import it by a relative path, or sit
beside it, and every changed test. It does not follow imports from file to file: your type check covers those callers.

## Using a pass again

A push to the default branch gives `none` when a pull request run of the same repository passed `standard` on exactly the same content. It
looks at three pull requests and three runs of each at most. No proof means `standard`.

## On your own machine

A script that runs before a push can ask too. Without a pull request there is no list of changed files and no label to ask GitHub for, so the
answer is then always `standard`. Leave the choice to the action.

## Inputs

| Input | What it does |
|---|---|
| `docs-paths` | Patterns that are documents, instead of the rule above. `none` when markdown is your product |
| `docs-exclude` | More patterns that are never documents |
| `docs-include` | Agent or skill folders that are only documents. It cannot name product text or tests |
| `full-paths` | More patterns that always mean `standard` |
| `small-max-files`, `small-max-lines`, `core-max-tests` | The limits of `core`: 3, 50 and 30. An empty value means the same |
| `test-globs` | Patterns that are tests, instead of `*.test.*`, `*.spec.*`, `*_test.*`, `test_*.py` and `__tests__/` |
| `sparse-checkout`, `sparse-checkout-cone-mode` | Passed on to the checkout, for repositories full of large files |
| `token` | Needs to read contents, pull requests, actions and checks. The job's own is the default |
| `job-name` | No longer used |

Patterns are split by commas or lines, start at the top of the repository, and know `*`, `**`, `?` and `{a,b}`.

A sparse checkout should keep all code, tests, documents and settings. The action cannot search what is not there, so when some of it is
missing, a changed document means `standard`.

When the workspace already holds the commit with its whole history, the action uses it and does not check out again.
