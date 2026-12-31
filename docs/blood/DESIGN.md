# Estate Checks in Blood

One small program that is already there when the job starts. No Semgrep, Python, Node, npm or uv.

Status: built, and compared with the version before on 84 real repositories. [Not yet known](#not-yet-known) says what is left.
[PRODUCT.md](PRODUCT.md) says what must stay the same; numbers such as P1 and C9 point there.

## What it can do that the old one could not

1. **Start at once.** Nothing is installed. The median root action took 11.0 s before, 6.3 s of it installing Semgrep.
2. **Read every file.** Semgrep gave up on 33 of the 36,324 files it opened and read 512 only in part. It mentions that in its own
   output, which our summary never repeated. The new readers found 16 more real calls in those files.
3. **Check Blood code**, which nothing did before.
4. **Survive a hostile file.** One crafted file costs only itself, and is named.
5. **Run on Arm**, and be rebuilt byte for byte by anyone who doubts it.
6. **Run before you push.** The same program gives the same answer on a laptop, in under a second for most repositories.

## Parts

Each is a package under `src/`, and only the last two touch the world.

| Package | Job |
|---|---|
| `script` | Reads JavaScript, TypeScript and JSX into one flat tree, with the names in it |
| `flow` | A workflow file as jobs, steps and triggers, with the line of each |
| `shell` | Reads shell lines as commands: which program, which options are whose, what `timeout` or `sudo` stands before, and what is only text. The install gate, the calls check, `tier` and the Blood gate all ask it |
| `source` | Lines, characters, and the allowance of steps and depth that every reader works within |
| `paths` | The three kinds of patterns that callers write |
| `calls` | Calls that can hang, in scripts, Python, shell and workflows |
| `lint` | Our 44 lint rules |
| `blood_rules` | Reads Blood, and finds what its own tools let through |
| `workflows` | The rules for workflow files, and the install gate |
| `tier` | How much testing a change needs, as one decision with its proof |
| `checks` | The commands, and everything outside: git, `curl`, the engines, the worker processes, and the one file that writes logs, summaries and outputs |
| `journeys` | Tests only: a small stand-in for GitHub's runner that reads the real manifests and runs all four actions |

- **Every other program starts in one place**, the service `Programs`. A test can make any of them fail, stop half way, or never end.
- **There is one door to git**, and it starts from nothing. Each run makes a git folder of its own, which borrows the checkout's commits and is given
  only the settings that say how those are stored. Whatever else the checkout, the account or the machine set is not there to be obeyed. A setting
  that nobody has thought of yet is therefore left out, not let in. A test fails when any other code starts git.
- **Wrong states are hard to write.** Each step fills in one `Cover`: files read, absent and unreadable, and what else is unknown. One function
  makes a `Verdict` of that and the findings, and the log, the summary, their level and the exit code all come from it. Only a whole cover gives
  "passed", and what the caller excluded is counted in it.
- **A run writes in its own folder**, the service `Desk`, under a name that no other run has, and takes it away at the end. The one file that must
  outlive a step, the first look of `tier`, has a folder of its own, and its name goes to the second step as an output.
- **Each project is indexed once.** `Project` holds the packages, folders and workspaces of all Blood code, and the workers share it. A source
  is held once: a comparison keeps short keys of the calls and findings, not a second text.
- **`cheaper` needs proof.** See [Tier](#tier).

## The three outside engines

| Engine | Whose is it | Decision | Evidence |
|---|---|---|---|
| **Semgrep** | The rules are ours; the engine is others' | Replaced by our own readers | Same findings, below |
| **oxlint**, 219 of its own rules | Others' | Kept. One pinned file, run directly | The same 206,546 findings with and without npm, in 111 s instead of 628 s |
| **Our 44 lint rules**, run by oxlint as plugins | Ours: copied in, changed, and locked | Rebuilt in Blood | The same 153,376 findings on 42,100 files, none missed and none extra. [RULES.md](RULES.md) has a row for each |
| **fallow** | Others' | Kept. One pinned file, run directly | Identical reports in 55 of 55 repositories, 244 ms instead of 447 ms |

**The trap in oxlint.** Its single-file build ignores plugins without a word and exits 0. Given our settings it runs 219
rules, not 263, and drops 153,376 of 359,922 findings: 43%. Swapping the file in would have looked like a clean success.
So our 44 rules moved first, and the program compares the number of rules oxlint says it ran with the number it expects. A mismatch is
"could not run".

## Same findings as Semgrep

Both read the same 84 real repositories, whole.

| | Call sites |
|---|---:|
| Found by both, same rule and line | 2,352 |
| Found only by Semgrep | 19 |
| Found only by the new reader | 160 |

Every difference has been read. [RULES.md](RULES.md) has them by rule:

| Count | Why | Which is right |
|---:|---|---|
| 17 only Semgrep | `curl ... \` with `--max-time 10` on the next line | New: these calls have a limit |
| 1 only Semgrep | `apt-get install curl` in a workflow, taken for a call | New |
| 1 only Semgrep | An `httpx` client with a made-up transport, which never leaves the program | New |
| 99 only new | The same function under another name, above all `promisify(execFile)`, and `request` imported from `node:http` | New |
| 34 only new | Semgrep ran out of time, or read only part of the file. Most are bundles | New |
| 14 only new | `curl` and `wget` in a `case`, a `trap`, a function with `<(..)`, or text for `bash -c` or `docker exec` | New |
| 8 only new | `until curl ...` in a script: Semgrep does not look there | New. These loops can hang |
| 5 only new | `.mts` files, which Semgrep skips | New |

`exclude-paths` means what Semgrep's `--exclude` makes of it: 1,463 answers of Semgrep 1.179.0 itself are kept in `contract/paths.tsv`. A pattern
that Semgrep cannot read stops its whole scan; here a bracket that never closes is only a bracket.

One JavaScript reader serves these rules and the 44 lint rules. The trial version read all
42,303 files, 329 MB, in 4 to 9 s on one core of a busy server. `pkg/tree_sitter` was the other candidate: it
needs a prepared table for each language and includes none, and has the scanner for JavaScript only. `pkg/syntax` colours
lines and cannot see arguments.

`pkg/yaml` reads workflows. It agreed with PyYAML on 482 of 482 readable files and refused the same five. One very large
file was left out. It cannot say what line a value is on, so 80 lines of ours work that out: right for all 340,723 values.

**Pull requests** compare with the commit where the branch left its base. A clone whose history does not reach that far compares with the base
itself, and says so. A finding is new unless the base has one with the same rule on the same text. Both sides are read by the
same code, and equal ones are counted, so a third copy of an old call is one new finding. **Workflow findings** are matched by rule and by the
names of the job and step; then by the place of the step in its job; then by the text of the whole job, for a job with another name. A renamed file is compared with its old self. 346 pull requests rebuilt from history went through both: 171 findings in both,
one only in Semgrep (a limit on a continued line), and one only here (`promisify(execFile)`).

## How the program reaches the runner

**It travels inside the action.** When a job says `@v1`, the runner downloads this repository at that commit before any step starts. The
program is in that download, so there is no second one.

- **Releases are commits of their own.** `main` holds source and no programs. `tools/release` builds both and makes a commit on top of the
  source that holds the manifests, `run.sh`, two settings files, the allowlist, the README, the licences, `bin/Linux-X64`, `bin/Linux-ARM64`, and the name of
  the source commit. The numbered tag points there, and so does `v1`.
- **Size:** 3.2 MB in the download, for both programs together. Every job that waits for its disk downloads this too, so the release holds
  nothing else. The download before was 0.6 MB, and then fetched 336 MB more.
- **What a pin fixes.** A pin to a release commit fixes every byte that runs. oxlint and fallow are fixed too: their addresses, sizes and
  SHA-256 sums are compiled in. `@v1` fixes nothing. It means "whatever this repository's writers last released", as before. A pin to a source
  commit finds no program and says so.
- **Who vouches.** At run time, only GitHub's own check that the commit is the commit. A checksum file beside the program would prove nothing,
  since whoever changed one could change the other. The proof is made at release: another machine builds both programs again.
- **A slow or failed download** is the runner's own, with its own retries, and fails the job before any step, as before.
- **Static programs.** No C library to match, so any Linux works. They are built for any processor of their kind.

| Runner | What happens |
|---|---|
| Linux x86-64 | Works. Tried on Ubuntu 24.04 and 26.04 |
| Linux Arm | Works. Tried on Debian on an Arm machine |
| Self-hosted | Works. Engines are kept in the tool cache by checksum, and checked again before each use |
| No internet, only GitHub | Our own checks all work. oxlint and fallow say "could not run" unless they are already in the cache |
| Only through a proxy | Works. `curl` reads the usual proxy variables, as npm and pip did |
| macOS, Windows | No caller uses one. Warning checks say "could not run", `tier` answers `standard`, `disk-ready` has nothing to wait for, and the install check fails, since it is a gate |

### oxlint and fallow

Fetched only when needed: oxlint when there are JavaScript or TypeScript files to check, fallow when the repository has a `package.json` at the
top. The program downloads one file with `curl`, checks its size and sum, unpacks it, checks the program inside, and runs it. A wrong sum is
refused and not tried again. Each try has 20 seconds, there are two tries, then "could not run".

They read hostile files too, so each gets 60 s and 4 GB. Past either, that check says it could not run, names the limit, and reports none of its
findings, because part of a list looks like all of it.

### Proving a release before `v1` moves

Nobody can review a program by eye. One command does it for any release made this way:

```text
tools/verify-release v2.0.0
```

It reads the source commit's name from the release, checks that this source is on `main` and is the release's parent, takes that source out
clean, builds both programs the way that source says, and compares every file: names, bytes, and which may be run. Nothing else may be in the
release. The workflow "Prove a release" does the same on GitHub's machine. It can only read.

The bytes depend on four things, so the build fixes each: Blood, by `workspace.blood`; LLVM and its linker, 21.1.8 exactly; and Ubuntu's `musl`
and `libgcc`, each fetched as one version with one sum. Every release build starts with an empty compiler store. Three machines, with two
versions of Ubuntu, gave the same X64 program, and two gave the same Arm one.

## Next to the caller's token

- Only the step that fetches a missing base commit gets the fetch token, and it runs `git` and nothing else. It is passed to
  git in the environment, as now.
- `tier` is the only command that reads the API token. It reads the API and the event file, and runs `git ls-files`.
- oxlint and fallow start with a clean environment: a path, a home, a temporary folder and nothing else. Today they inherit the
  job's.
- Git is asked in our own folder, so neither a repository's settings nor those of an earlier step can start a program. Even `git-lfs` is not
  started: large files count as they are stored.
- One call is the exception. A missing base commit is first fetched the job's own way, with the job's remote and whatever signs it in. That is the
  job's own trust, and no token of ours is in reach of it.
- Our token is used in the second try only, in our folder. It goes to the server that the caller named, and only when the checkout came from there.
- **Every call to the network goes through the runner's `curl`**, and a token is given to it on standard input. Blood's own
  encryption has had no outside review, so no token goes through it. Downloads would be safe there, since the checksum decides, but one way out is
  clearer than two. `curl` also reads the usual proxy variables, as npm and pip did.

## Hostile files

Workflow files and source come from the pull request.

| A crafted file could try to | What stops it |
|---|---|
| Use up time | Each reader has an allowance of steps, set by the file's size. Each worker has 120 s, and the whole step four minutes |
| Use up memory or the stack | Files of any size are read. Each worker has 2 GB, and one that needs more loses only its own file, by name. Nesting stops at 600. YAML has limits on depth, nodes and aliases |
| Crash the reader | Reading happens in a worker process. If it dies, that file is reported as unread and a new worker takes the rest |
| Write its own log commands | One function writes annotations. It escapes `%`, line ends, `:` and `,` in every part: path, title and message. A plain line that may hold a stranger's words goes through `relay`, which leaves neither `::` nor the older `##[`, which the runner obeys anywhere in a line |
| Break the summary | One function writes table cells. It escapes pipes, line ends and markup, and stops at 1 MB, GitHub's limit |
| Look harmless to `tier` | Every changed source, and every document that code reads, needs a test or a reason of its own. A kind of file nobody knows is `standard` |
| Bring settings or results along that hide what it adds | oxlint gets our settings only, and no `.eslintignore`. git shows changed lines whatever `.gitattributes` says. fallow's cache is kept in our own folder. fallow does obey `.fallowrc.json` and `.gitignore`, and only ever warns |
| Plant an output | Outputs are written one per line from typed values. `reason` keeps its narrow alphabet |
| Hide a finding | Only by the comments under S1 to S3 and S6, which a reviewer sees |
| Make us run something | Nothing from the repository is run. P7 |

The largest things somebody can commit went through every step: files of 200 MB, a line of 50 MB, brackets 100,000 deep, a million functions,
text that is not UTF-8, 100,000 findings in one file, and 100,000 files. No step crashed or took over 12 s. Each file was read, or named as not
read. A file that ends oxlint costs oxlint's findings for the whole run, which is said. The smaller of these run as a journey (`giants`) on every
change, and the tests cut, double and swap parts of real code thousands of times.

## When something goes wrong

| What happened | Warning checks | Install check | Hanging calls with `fail-on-findings` | `tier` | `disk-ready` |
|---|---|---|---|---|---|
| Findings | warn. Two rules for Blood code **fail** | **fail** | **fail** | | |
| Could not run, or lost a file | warn, by name | **fail** | **fail** | `standard` | |
| The program itself died | warn, from the manifest. Blood code **fails** where there is any | **fail** where there are workflows | **fail** | `standard` | **fail** |
| The disk never came | | | | | **fail** |

`run.sh`, one short file that every manifest calls, covers the third row. The program answers 0 for "carry on" and 10 for "fail this job".
Anything else means that it is missing or died, and is loud. Installing an engine can no longer fail a job. A step that
fails does not stop the checks after it. A check that is switched off can fail nothing, also when the program is missing. A check that did not run at all has a line of its own in the summary, so that its 0 is not taken for a pass.

### `disk-ready` on a disk that is being swapped

The program lies on the disk it is waiting for. So the manifest's shell asks the one question that needs no program first: is
`/var/lib/ascii-lazy` there? On nearly every runner it is not, and the step ends. Otherwise:

| The program | What happens |
|---|---|
| Is missing, or cannot be started | The shell tries again every half second, within the caller's own time limit |
| Is half there | It cannot be started, or it dies. Both count as "try again" |
| Vanishes while running | It looks once and ends, in a few milliseconds. If it dies, the shell tries again |
| Runs out of time | The shell fails the job |

Only the program's own "ready" ends the wait early, and only the time limit ends it in failure. `disk-ready/test-wait.sh` plays sixteen such
machines on every run.

## Tier

The rule: **`standard` is what you get. Anything cheaper has to be proved.**

```blood
pub enum Tier { Standard, Core { tests: Named }, None { why: NoneNeeded } }
pub struct NoneNeeded { priv because: Because }
```

`Named` and `NoneNeeded` can only be made by the package that did the search. A failed read, an unreadable file, an API error or
a short answer has nothing to make them from, so it becomes `Standard`.

Properties, over made-up repositories, changes and API answers:

1. Adding a file to a change never makes the tier cheaper.
2. Any one failure, at any call, gives `standard`. So does a file that is there and cannot be read, and a program, setting, list or test that
   the search needed and the checkout does not hold. Data that is left out is passed over. So is a list over 2 MB, as before.
3. `core` lists every test that names a changed file, or that names a program which reads a changed document. Every changed file must have one.
   For a document that several files only might read, a test of any one of them will do.
4. `none` for documents means that no other file holds their path, their name or their folder's path, and that no file which reads or lists
   others holds a pattern, an ending or a folder's name that could mean them. [What it cannot see](../../tier/README.md#what-counts-as-a-document) is written down.
5. A pass is reused only for the same tree, repository, workflow file and conclusion, all read fresh from GitHub. The run's notice says which
   tier it was. Any step can print a notice, so where two with that title differ, neither counts.
6. The commit that is searched is the commit under test. A checkout that failed can leave another one behind.

What property 5 cannot see: a workflow that prints a false notice in a job where `tier` itself does not run. Whoever can write that can also
delete the tests.

On real changes to code it gives the old answer, but for Blood files, which the old lists did not know, and for a sparse checkout that left out
programs which may read a changed document. For documents see [BESIDE-TODAY.md](BESIDE-TODAY.md#tier-every-answer).

## Blood code

`blood check` and `blood lint` already cover types, ownership, handled failures, unused names, sleeping in tests and tests that assert nothing.
`blood_rules` looks only for what they let through. [README.md](../../README.md#blood-code) lists the rules.

- **One reader.** It splits Blood as its compiler does, so code inside a string's `${..}` counts and text in quotes does not. Every rule works
  on that. Between functions nothing is guessed: a rule judges one function, one manifest, or the list of packages.
- **What fails a job, and what warns.** Two rules fail it, because each is a fact about the manifests: tests that nothing runs, and a package
  nobody listed. The others read what code seems to do, so they warn.
- **Tried on real code:** Blood projects in progress. Every finding of the two rules that fail a job was read. Of the others a part was, and
  [RULES.md](RULES.md#blood-code) says what that showed. No name is here.
- **`blood-closure-keeps-its-layer` is about a fault in Blood, still there in 0.0.28,** and goes when Blood mends it.
- **Test files** are only read for the two rules about packages, and for closures: `blood test` ends a test that hangs.

**Tier.** Today's lists do not know Blood. The new ones do:

- `package.blood`, `workspace.blood`, `package.lock` and `blood-lint.json` always need the full suite.
- **Any changed `.blood` file is `standard`.** `blood test` picks its own tests and skips those whose result cannot have changed, so a
  second guess from us saves nothing and could be wrong.

**Workflow rules.** A Blood job needs no rule of its own. The time limit, concurrency, runner and pinning rules apply as they
are, and `setup-blood` is a third-party action that a job with secrets must pin by commit. Two readings change:

- A step that runs `blood` counts as work, so the disk wait is asked for.
- "Does a later step push?" also reads the `.blood` files of a package that `blood run` starts, as it reads scripts now.

Fetching a Blood toolchain is not added to the install gate. That would turn green jobs red, and is a separate decision.

## The same checks without GitHub

`estate-checks check [folder] [base commit]` does on any Linux machine what the root action does on a pull request. It ends for a program that calls it:

| Code | Meaning |
|---:|---|
| 0 | Every check looked at everything it is for, and found nothing that fails a job. Warnings are in the log |
| 1 | The same, and something fails the job, as in the action |
| 11 | At least one check could not run, or could not read everything. The log names it, whatever the others found |
| 2 | It was asked wrongly, and nothing was checked |

- **The action only warns when a check could not run, and the command refuses.** `COULD_NOT_RUN=warn` makes it warn as well: just as loud, and it
  then ends with the action's own 0 or 1. `fail` is the same as leaving it out, and any other word is refused.
- "Everything" is every file the check is for. One that nobody can read, or that a sparse checkout leaves out, ends in 11; one that
  `INPUT_EXCLUDE_PATHS` leaves out, or a check that is switched off, does not.
- **A file that is broken on purpose,** such as a sample for a test, is named in `INPUT_EXCLUDE_PATHS`, as a path or a pattern with commas between.
  The refusal says so and names the file. Every run then says that something was left out. A workflow or a package's manifest has no such way.
- An empty base commit is refused with 11. A script hands that over when its own git found no `origin/main`.

It needs git and the base in the clone, and the network once, for oxlint and fallow; `RUNNER_TOOL_CACHE` names a folder that keeps them.

- Three rules ask what GitHub knows. Set `DEFAULT_BRANCH`, `REPO_OWNER` and `GITHUB_REPOSITORY`, and they answer as in the action. Without them no
  runner's name and no pushed branch is judged, and no entry of the allowlist for installs counts, so such an install fails.
- **`tier` is not in it.** It asks GitHub for the changed files, the labels and an earlier pass. With nobody to ask it says so and answers
  `standard`, the full suite. Working from git alone is not built.
- Time for a pull request, first run and again, on one busy rented machine, the median of three: 1.3 and 0.8 s on 117 files, 2.5 and 2.8 s on
  1,483. The action's steps took 2.2 and 1.2 s, and 3.6 and 2.6 s, beside it. Both ran fallow.

## What changes for callers

Nothing they write, and no name they read. [BESIDE-TODAY.md](BESIDE-TODAY.md) has a row for everything there was, and [KNOWN.md](KNOWN.md) for what is left as it is. These differ:

| What | Change |
|---|---|
| `rules-path` | Dropped. It takes a Semgrep file, and nobody sets it. Setting it gives "could not run" and says why |
| `semgrep-version` | Accepted and ignored, with one log line |
| Findings | The differences listed [above](#same-findings-as-semgrep) and in [RULES.md](RULES.md) |
| `fail-on-findings: true` | A file that could not be read now fails the job. Semgrep passed it in silence. None of the 84 repositories sets this |
| Files over 1 MB | Read now. Semgrep passed over them without a word |
| Files a sparse checkout leaves out | Still not read, and now counted in the summary and the log |
| Files that Git does not track | Not read by any check. Semgrep looked for hanging calls in them. In a job, they are what an earlier step made |
| Workflow warnings on a pull request | Only those it adds. Before, every warning of a file it touched |
| Text that is not UTF-8 | Named as not read, when it is UTF-16 or the reader cannot get through it |
| A step that fails | The checks after it still run |
| Blood code | A check of its own, which two of its rules can fail |
| `tier` with a sparse checkout that leaves out code | A changed document is `standard`, because nobody could search that code for its readers. Two of the 84 repositories leave some out |
| `disk-ready` with a `timeout` that is no number, or one over 999999 | A warning, and 180 is used. Bash made 0 of a word and could count past the largest number |
| An older git with a partial clone | The old files were not fetched, and nobody was told. They are fetched now |
| Message text | Titles stay. Some messages name people and past incidents; a public tool should not, so those say only the rule and the fix. The two `landmines` rules no longer print a `Budget:` line. It was the key for a list of exceptions, which this action has never read |
| Python, `uv`, PyYAML, Semgrep | No longer appear on the runner. A job that used our copy by accident would notice. None was found |

## Proof

- **The contract is data.** `contract/` holds what the version before said about made-up code: every rule, every pattern, every tier. The
  program must say the same, except where a listed change says otherwise.
- **The token.** Two journeys use real HTTPS, with a made-up server and certificate: git and `curl` bring the token to the server that the
  caller trusts, and tell one that nobody vouches for nothing at all.
- **Programs set for git.** A journey sets a hook, a file watcher, a filter, a diff program and a text converter in the checkout, sees each of them
  start when git is asked plainly, and then runs every step: none starts. The token's own test tries addresses that only look like the server.
- **Shell.** The reader was compared with a full shell parser on 3,588 scripts that Ubuntu's packages bring along. Both see some 237,000 commands start at the
  same places. One command, in backticks inside backticks, is not followed, and that script is named as not read. The reader also sees
  some 400 in text that a shell runs later, as in `trap "stop now" EXIT`, `eval`, `ssh` and `sh -c`, which a parser leaves as text.
- **Runs at once.** Every command is started twice at the same moment in one temporary folder, on the same repository and on two, and must
  say what it says alone. Two runs also fetch one base into one shallow checkout: git turns one away, which asks again.
- **Whole answers.** `contract/journeys/` holds the log, summary, outputs, steps and result of all four actions on made-up repositories, word
  for word. The tests read the real manifests and run the real release.
- **Failures.** Git, `curl`, oxlint, fallow and the readers are each made to die, lie, stop half way and never end.
- **Readers.** Real code is cut, doubled and mixed. It is read or refused, and never crashes or passes its allowance.
- **Planted mistakes.** Guards were taken away one at a time, most of them in the code that feeds a rule: which files are listed, which page is
  read, which rows are kept. A test failed for each.
- **The 84 repositories** went through both versions, whole and as pull requests rebuilt from their history. Only totals are published.

## How this repository is checked

Nothing starts by itself on GitHub. `tools/prove`, which the file `.proved` names, takes the pushed commit into a clean folder on a machine of ours, never one from somebody
else's fork, and the result stands on the commit as the status `proved`. It looks for secrets in every commit, runs `tools/check`, which is also the one
command before a push, and lets the new program check this repository. It ends with 11 when something it needs was missing, and says what. What only GitHub has stays as one workflow that a person starts.

| Proof | Protects | Runs |
|---|---|---|
| Blood's check and lint | Types, ownership, handled failures | Always |
| Rules, readers, patterns, tier properties | What each rule finds, and that nothing gets cheaper by mistake | When the code under them changed. Blood keeps each verdict and says "cached" |
| All four actions, from their manifests, over made-up repositories | The contract with callers | Always |
| `disk-ready` on sixteen made-up machines | The wait | Always |
| `tools/prove` with one thing after another taken away | That it never ends like a proof when it could not look | Always |
| `verify-release` on eleven made-up releases | That a wrong release is refused | Always |
| The actions on GitHub's own runner, X64 and Arm | That the stand-in runner tells the truth | By hand: the workflow "On GitHub's machines" |
| Both programs built again and compared | `v1` | Before `v1` moves: the same workflow, with `release` |
| Old against new on 84 repositories | The same findings | By hand: it needs private code |

On four processors of a busy rented machine `tools/check` takes about 80 s with nothing kept, and about 40 s with Blood's store from the run before.
It must stay under 2 minutes. What takes longer, such as the 84 repositories, is a command of its own.

## Moving over, and back

[README.md](../../README.md#releases) has the steps. A release is proved, then used by commit in one repository's pull request, then `v1`
moves and every caller has it on its next run. Going back is moving `v1` to the commit before, which still holds everything it needs.

## What stays outside Blood

| What | What forces it |
|---|---|
| Four `action.yml` files, and `run.sh` | GitHub starts actions this way, and something must be loud when the program is not there |
| `disk-ready/wait.sh` | The program lies on the disk it waits for |
| `tools/`: five short scripts | They build and prove the program, so they cannot be part of it |
| `actions/checkout`, `actions/upload-artifact` | Only they can use the runner's checkout and artifact services in the ways we need |
| `git` | Fetching, partial clones and sparse checkouts. `pkg/git` reads local repositories only |
| `curl`, for every call to the network | A choice, not a limit: see [the token](#next-to-the-callers-token) |
| oxlint and fallow | Other people's software that we take updates for. See [below](#oxlint-and-fallow-outside-programs) |

## oxlint and fallow: outside programs

They stay, for the TypeScript that remains. Two views, for the owner:

- **Keep them** (what this design does). They are other people's products, like Git. Copying 219 rules means following TypeScript and React for
  ever, and most of our TypeScript goes away as projects move to Blood.
- **Rebuild them one day** (the builder's wish). One program could read each file once, download nothing and lose nothing when a file is too
  much for oxlint. It is large: the 219 rules are 31,656 lines of Rust with 58,954 lines of tests, and fallow is far larger. It is worth
  it only if much TypeScript is still here in a year.

## Not yet known

- The times on GitHub's own runners. The figures here come from rented machines and a busy server.
- Whether the new actions behave on a real runner exactly as on the stand-in. The first pull request, and step 3 of a release, show it.
- macOS and Windows: no caller uses them, and there is no program for them.
- A Linux kernel or processor that is unusually old. The programs are built for any processor of their kind, and were run on Ubuntu and Debian.

