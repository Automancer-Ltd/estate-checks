# Estate Checks in Blood

One small program that is already there when the job starts. No Semgrep, Python, Node, npm or uv.

Status: designed, and the risky parts tried on 84 real repositories. Nothing here is in the product yet.
[PRODUCT.md](PRODUCT.md) says what must stay the same; numbers such as P1 and C9 point there.

## What it can do that the old one could not

1. **Start at once.** Nothing is installed. The median root action takes 11.0 s today, 6.3 s of it installing Semgrep.
   Target: 3 s, with fallow.
2. **Read every file.** Semgrep gave up on 33 of the 36,324 files it opened and read 512 only in part. It mentions that in its own
   output, which our summary never repeated. The new readers found 16 more real calls in those files.
3. **Check Blood code**, which nothing does today.
4. **Survive a hostile file.** One crafted file costs only itself, and is named.
5. **Run on Arm**, and be rebuilt byte for byte by anyone who doubts it.
6. **Run before you push.** The same program gives the same answer on a laptop, in under a second for most repositories.

## Parts

| Part | Job | Touches the world |
|---|---|---|
| `checks.script` | Reads JavaScript, TypeScript and JSX into one flat tree | No |
| `checks.python`, `checks.shell`, `checks.blood` | Read just enough of each language to find calls and commands | No |
| `checks.flow` | A workflow file as jobs, steps and triggers, with the line of each | No |
| `checks.rules` | Every rule: a function from what was read to findings | No |
| `checks.tier` | How much testing a change needs, as one decision with its proof | No |
| `checks.report` | Findings to annotations, summary, outputs and log lines. The only code that writes them | No |
| `checks.Repo` | Service: tracked files, added lines, a file at the base | Git |
| `checks.GitHub` | Service: the few API reads `tier` makes | Network, through `curl` |
| `checks.Engine` | Service: fetch, check and run oxlint and fallow | Network, through `curl`; processes |
| `checks.Reader` | Service: read files in a worker process | Processes |
| `checks.main` | One command for each step, and the real layers | Everything |

- **Rules are data where they can be.** The twelve hanging-call rules are one table: which call, which argument holds the
  options, which names count as a limit. A new client library is a new row.
- **Wrong states cannot be written.** A check ends as `Clean`, `Found` with at least one finding, or `CouldNotRun` with a
  reason. "No findings because nothing ran" has no way to be said, which is P2.
- **`cheaper` needs proof.** See [Tier](#tier).

## The three outside engines

| Engine | Whose is it | Decision | Evidence |
|---|---|---|---|
| **Semgrep** | The rules are ours; the engine is others' | Replaced by our own readers | Same findings, below |
| **oxlint**, 219 of its own rules | Others' | Kept. One pinned file, run directly | The same 206,546 findings with and without npm, in 111 s instead of 628 s |
| **Our 44 lint rules**, run by oxlint as plugins | Ours: copied in, changed, and locked | Rebuilt in Blood | 5 rules tried on 42,303 files: none of 93,417 findings missed. The only extras are in generated files that oxlint skips |
| **fallow** | Others' | Kept. One pinned file, run directly | Identical reports in 55 of 55 repositories, 80 ms instead of 616 ms |

**The trap in oxlint.** Its single-file build ignores plugins without a word and exits 0. Given today's settings it runs 219
rules, not 263, and drops 153,376 of 359,922 findings: 43%. Swapping the file in would have looked like a clean success.
So our 44 rules are rebuilt first, and the program compares the number of rules oxlint says it ran with the number it
expects. A mismatch is "could not run".

**No finding is lost on the way.** A rule moves to Blood when it gives the same findings as today's rule on the 84
repositories, or every difference has a written reason. [RULES.md](RULES.md) has a row for each. Until then the old route
stays for that rule: oxlint's npm package, fetched by checksum, run by the runner's own Node 20.19 or newer. While any
rule needs it, a caller needs Node for the shared lint, as today, and pays for it: 4.5 s instead of 0.5 s for a median
repository scanned whole. When the last rule has moved, the route and that need go together.

## Same findings as Semgrep

The same files went through both: every file Semgrep opened in 84 repositories.

| | Call sites |
|---|---:|
| Found by both, same rule and line | 2,362 |
| Found only by Semgrep | 2 |
| Found only by the new reader | 25 |

Every difference has been read:

| Count | Why | Which is right |
|---:|---|---|
| 12 | Semgrep ran out of time on a large file | New |
| 7 | Semgrep could not read all of the file | New for 4. The other 3 were errors in the trial: two calls whose limit is on the next line, and a function named `curl` |
| 6 | `until curl ...` in a script: Semgrep does not look there | New. These loops can hang |
| 1 | Semgrep took a local function for the imported one it shares a name with | New |
| 1 | Another library imported under the name `httpx` | New |

Two more differences are chosen, and not counted above:

- **A limit on a continued line counts.** Semgrep warns about `curl ... \` with `--max-time 10` on the next line. That is 17 of
  its 163 `curl` findings, all false alarms.
- **`.mts` and `.cts` files are read.** Semgrep skips them. Five new findings in 74 files.

One JavaScript reader serves these rules and the 44 lint rules. The trial version is about 1,400 lines. It read all
42,303 files, 329 MB, in 4 to 9 s on one core of a busy server. `pkg/tree_sitter` was the other candidate: it
needs a prepared table for each language and includes none, and has the scanner for JavaScript only. `pkg/syntax` colours
lines and cannot see arguments.

`pkg/yaml` reads workflows. It agreed with PyYAML on 482 of 482 readable files and refused the same five. One very large
file was left out. It cannot say what line a value is on, so 80 lines of ours work that out: right for all 340,723 values.

**Pull requests** compare as today: a finding is new unless the base has one with the same rule, file and text. Both sides are
read by the same code. A renamed file is compared with its old self.

## How the program reaches the runner

**It travels inside the action.** When a job says `@v1`, the runner downloads this repository at that commit before any
step starts. The program is in that download, so there is no second one.

```yaml
- run: '"$GITHUB_ACTION_PATH/bin/$RUNNER_OS-$RUNNER_ARCH" scan'
```

- **Releases are commits of their own.** `main` holds source and no programs. The release job builds both, then makes a
  commit on top of the source commit holding the four manifests, `bin/Linux-X64`, `bin/Linux-ARM64`, the licence, the README and
  the source commit's name. The numbered tag points there, and so does `v1`.
- **Size:** the two trial programs are 1.75 MB and 1.26 MB, 1.4 MB together in the download. Every job that waits for its disk
  downloads this too, so the release commit carries nothing else. Today's whole
  download is 0.6 MB, so this one is bigger. A test holds it under 3 MB.
- **What a pin fixes.** A pin to a release commit fixes every byte that runs, because the program is part of it. oxlint and
  fallow are fixed too: their addresses, sizes and SHA-256 sums are compiled in. `@v1` fixes nothing. It means "whatever
  this repository's writers last released", as it does now. A pin to a source commit finds no program and says to use `@v1`.
- **Who vouches.** At run time, only GitHub's own checks that the commit is the commit. A checksum file beside the program would
  prove nothing, since whoever changed one could change the other. The proof is made at release: two clean machines build
  each program and must agree byte for byte, and GitHub signs where it was built. Four clean builds in two folders gave the
  same file. Anyone can repeat it.
- **A slow or failed download** is the runner's own, with its own retries, and fails the job before any step, as today.
- **Static programs.** No C library to match, so any Linux works. They are built for any processor of their kind.

| Runner | What happens |
|---|---|
| Linux x86-64 | Works. Tried on Ubuntu |
| Linux Arm | Works. Tried on Debian on an Arm machine: the same output as x86-64 for 436 files, crafted ones included |
| Self-hosted | Works. Engines are kept in the tool cache by checksum, and checked again before each use |
| No internet, only GitHub | Our own checks all work. oxlint and fallow say "could not run" unless they are already in the cache |
| Only through a proxy | Works. `curl` reads the usual proxy variables, as npm and pip do today |
| macOS, Windows | No caller uses one. Warning checks say "could not run", `tier` answers `standard`, `disk-ready` has nothing to wait for, and the install check fails, since it is a gate |

### oxlint and fallow

Fetched only when needed: oxlint when there are JavaScript or TypeScript files to check, fallow under its existing rule. The program
downloads one file with `curl`, checks its size and sum, unpacks it and runs it. On our server oxlint (7.0 MB) is ready in about
0.2 s and fallow (32 MB) in 0.8 s. A wrong sum is refused. Each try has 20 seconds, there are two tries, then "could not run".

They read hostile files too, so they get limits: 60 s and 4 GB each, as whole process groups. Past either, that check says it could
not run, names the limit, and reports none of its findings, because part of a list looks like all of it.

### Proving a release before `v1` moves

Nobody can review a program by eye. One command does it for any release, old ones included:

```text
tools/verify-release v2.0.0
```

It reads the source commit's name from the release commit, checks that commit out clean, builds both programs with the compiler that
commit pins, and compares every byte. It then checks that the release commit's parent is that source, and that it holds the
expected files and no others, each manifest and document the same as the source's. The release job runs it on a second machine
before the tag exists. A person runs it again before moving `v1`.

## Next to the caller's token

- Only the step that fetches a missing base commit gets the fetch token, and it runs `git` and nothing else. It is passed to
  git in the environment, as now.
- `tier` is the only command that reads the API token. It reads the API and the event file, and runs `git ls-files`.
- oxlint and fallow start with a clean environment: a path, a home, a temporary folder and nothing else. Today they inherit the
  job's.
- Git runs with no external diff, no text conversion and no prompts, so a repository's settings cannot start a program.
- **Every call to the network goes through the runner's `curl`**, and a token is given to it on standard input. Blood's TLS has had
  no outside review, and this program runs inside jobs that can read private code. Downloads do not need that care, since the
  checksum decides, but a second way out would double the program (3.6 MB, not 1.8) and cannot use a proxy.

## Hostile files

Workflow files and source come from the pull request.

| A crafted file could try to | What stops it |
|---|---|
| Use up time | Each reader has a budget of steps, set by the file's size. Each worker has 60 s |
| Use up memory or the stack | Files over 1 MB are skipped, as today. Nesting stops at 600. YAML has limits on depth, nodes and aliases |
| Crash the reader | Reading happens in a worker process. If it dies, that file is reported as unread and a new worker takes the rest |
| Write its own log commands | One function writes annotations. It escapes `%`, line ends, `:` and `,` in every part: path, title and message |
| Break the summary | One function writes table cells. It escapes pipes, line ends and markup, and stops at 1 MB, GitHub's limit |
| Plant an output | Outputs are written one per line from typed values. `reason` keeps its narrow alphabet |
| Hide a finding | Only by the comments under S1 to S3, which a reviewer sees |
| Make us run something | Nothing from the repository is run. P7 |

335 crafted files were tried: deep nesting, unclosed text, alias bombs and random bytes. The JavaScript and YAML readers
came through all of them, the slowest in 0.3 s. The trial shell and Python readers had no such limits and crashed on 19.
That is why the limits belong to a shared base that every reader is built on, and why there is a worker.

## When something goes wrong

| What happened | Warning checks | Install check | Hanging calls with `fail-on-findings` | `tier` | `disk-ready` |
|---|---|---|---|---|---|
| Findings | warn | **fail** | **fail** | | |
| Could not run, or lost a file | warn, by name | **fail** | **fail** | `standard` | |
| The program itself died | warn, from the manifest | **fail** | **fail** | `standard` | **fail** |
| The disk never came | | | | | **fail** |

The manifest line that starts each command covers the third row, so even a missing program is loud. Installing an engine can no
longer fail a job.

### `disk-ready` on a disk that is being swapped

The program lies on the disk it is waiting for. So the manifest's shell asks the one question that needs no program first: is
`/var/lib/ascii-lazy` there? On nearly every runner it is not, and the step ends. Otherwise:

| The program | What happens |
|---|---|
| Is missing, or cannot be started | The shell tries again every half second, within the caller's own time limit |
| Is half there | It cannot be started, or it dies. Both count as "try again" |
| Vanishes while running | It holds all of itself in memory before it looks at anything. If it dies all the same, the shell tries again |
| Runs out of time | It says so and fails the job. So does the shell, at the same moment, if the program never ran |

Only the program's own "ready" ends the wait early, and only the time limit ends it in failure. A slow disk that passes today passes
here.

## Tier

The rule: **`standard` is what you get. Anything cheaper has to be proved.**

```blood
pub enum Tier { Standard { why: str }, Core { tests: NamedTests }, None { proof: NoneNeeded } }
pub enum NoneNeeded { OnlyDocs { read_by_nobody: Vec<str> }, SameTreePassed { run: u64 } }
```

`NamedTests` and `NoneNeeded` can only be made by the code that did the search. A failed read, an unreadable file, an API error or
a short answer has nothing to make them from, so it becomes `Standard`.

Properties, over made-up repositories, changes and API answers:

1. Adding a file to a change never makes the tier cheaper.
2. Any one failure, at any call, gives `standard`.
3. `core` lists every test that names a changed file.
4. `none` for documents means no other tracked file uses their paths.
5. A pass is reused only for the same tree, repository and conclusion.
6. The new answer is never cheaper than the old one on the recorded changes, unless it is on a short written list.

Planted mistakes that must be caught: reading an API error as "no files"; ignoring the next page; treating a deleted file as
documentation; skipping an unreadable test; comparing the commit and not the tree; dropping one entry of the always-full
list.

## Blood code

| Question | Answer |
|---|---|
| Which rules have a Blood version? | **`blood-process-no-timeout`**: a command made and run in one function with no `std.sys.timeout`, `timeout_ns` or `with_timeout`. **`blood-connect-no-timeout`**: `Net.connect` given `.None`. **`blood-http-no-timeout`**: an HTTP limit set to 0 |
| Which do not need one? | HTTP calls: Blood's client has a 60 s limit unless it is turned off |
| Tried on real code? | Yes, the first two, on 3,778 files: Blood's own source, a framework, and Blood projects in progress. 43 findings. All 16 that were read fit the rule; one hands over to a person on purpose and would be silenced. A command that arrives as a parameter is left to its maker |
| What do `blood check` and `blood lint` cover? | Types, ownership, handled failures and effects. Lint has unused names, swallowed failures, to-dos, sleeping in tests and tests that assert nothing, so our matching lint rules are not repeated. An out-of-date `package.lock` is refused by `blood check` |
| What do they miss that we add? | Time limits, and **`blood-toolchain-unpinned`**: a project whose manifest names no compiler version, which `blood check` accepts |
| Test files? | `*_tests.blood`, `*_spec.blood`, `tests.blood` and `test` blocks are skipped, as other tests are |

**Tier.** Today's lists do not know Blood. The new ones do:

- `package.blood`, `workspace.blood`, `package.lock` and `blood-lint.json` always need the full suite.
- **Any changed `.blood` file is `standard`.** `blood test` picks its own tests and skips those whose result cannot have changed, so a
  second guess from us saves nothing and could be wrong.

**Workflow rules.** A Blood job needs no rule of its own. The time limit, concurrency, runner and pinning rules apply as they
are, and `setup-blood` is a third-party action that a job with secrets must pin by commit. Two readings change:

- A step that runs `blood` counts as work, so the disk wait is asked for.
- "Does a later step push?" also reads the `.blood` files of a package that `blood run` starts, as it reads scripts now.

Fetching a Blood toolchain is not added to the install gate. That would turn green jobs red, and is a separate decision.

## What changes for callers

Nothing they write, and no name they read. These differ:

| What | Change |
|---|---|
| `rules-path` | Dropped. It takes a Semgrep file, and nobody sets it. Setting it gives "could not run" and says why |
| `semgrep-version` | Accepted and ignored, with one log line |
| Findings | The differences listed [above](#same-findings-as-semgrep) and in [RULES.md](RULES.md) |
| `fail-on-findings: true` | A file that could not be read now fails the job. Semgrep passed it in silence. None of the 84 repositories sets this |
| Files over 1 MB | Still not read, but counted in the summary and the log. The 84 repositories hold 5 |
| Message text | Titles stay. Some messages name people and past incidents; a public tool should not, so those say only the rule and the fix |
| Python, `uv`, PyYAML, Semgrep | No longer appear on the runner. A job that used our copy by accident would notice. None was found |

## Proof

- **The contract is data.** `contract/` holds made-up repositories with the log, summary, outputs and exit code the current version
  gives. The new program must match, line for line, except where a listed change says otherwise.
- **The 84 repositories** go through both, whole and as pull requests rebuilt from their history. Only totals are published.
- **Readers:** a file made from a random tree reads back as that tree. Cutting or changing bytes never crashes, and never passes
  the budget.
- **Rules:** each has code it must flag and code it must not, from today's fixtures.
- **Failures:** Git, the API, the engines and the worker are services, so tests make each one fail at each call.

## CI for this repository

One required job, `check`, at most a minute on a pull request. It always reports. Blood's cache is kept between runs, and there is one
release build, used by everything after it.

| Proof | Protects | Runs |
|---|---|---|
| Check, lint, tests | Every rule, the tier, the report, failures of each service | Every pull request; Blood skips tests whose result cannot have changed |
| The four actions, from their manifests, on made-up repositories | The contract with callers | Every pull request |
| Hostile files, long run | Readers and limits | When a reader, a limit or its tests change |
| Two clean builds compared | That a release can be rebuilt | When the build, the toolchain or packages change |
| Release check on a second machine | `v1` | Every release |
| Old against new on the 84 repositories | The same findings | By hand: it needs private code |

The program picks the slow proofs itself, from the changed files. If it cannot tell, it runs them. A skipped proof says which and why.
`tools/check` runs everything above the last two lines before a push.

## Moving over, and back

1. Release a numbered version. `v1` does not move.
2. One consumer pull request uses that version by commit, next to `@v1`, and the two are compared.
3. `v1` moves. Every caller has it on its next run.

Going back is moving `v1` to the previous commit, which still holds everything it needs. No data moves.

## What stays outside Blood

| What | What forces it |
|---|---|
| Four `action.yml` files, with one line of shell for each step | GitHub starts actions this way |
| `actions/checkout`, `actions/upload-artifact` | Only they can use the runner's checkout and artifact services in the ways we need |
| `git` | Fetching, partial clones and sparse checkouts. `pkg/git` reads local repositories only |
| `curl`, for every call to the network | A choice, not a limit: see [the token](#next-to-the-callers-token) |
| oxlint and fallow | Other people's software that we take updates for |

## Not yet known

- The new times on a real runner. The figures here come from a busy server, and the 3 s is a target.
- 39 of the 44 lint rules, and comparing a pull request with its base. Both are built and proved before anything else.
