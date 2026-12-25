# Hand-over: Blood rewrite of estate-checks

One static Linux executable (`bin/Linux-X64`, `bin/Linux-ARM64`) replaces the Python scripts, Semgrep rules, and Node lint plugins behind all four actions (`estate-checks`, `/tier`, `/fallow`, `/disk-ready`). Full behavior tables live in [BESIDE-TODAY.md](BESIDE-TODAY.md); architecture lives in [DESIGN.md](DESIGN.md).

## What changes for a project

- **Same action contract, faster runs, Arm support.** Inputs, outputs, annotations, and summaries stay compatible. Runners no longer install Python, Node, or Semgrep (only pinned `oxlint` and `fallow` are cached), cutting pull-request runs to ~1 s and adding Linux ARM64.
- **New Blood check (`check-blood`, on by default).** Flags Blood packages with unrun tests or unlisted dependencies (blocking), plus unpinned toolchains, captured-layer closures, unbounded process/connect/HTTP waits, and unreadable files taken as empty (warnings). Projects with no `.blood` files see a no-op.
- **Stricter honesty and cleaner diffs.** Pull requests report only workflow warnings they add; pushes report all. Sparse or unreadable files are never reported as `Passed` (and fail under `fail-on-findings: true`, or exit `11` from local `estate-checks check`). `tier` requires test evidence for any unknown file type and runs the full suite when a read document has no test or its reader is outside a sparse checkout.
- **Isolated Git access.** Every Git call runs through a fresh per-run Git folder that ignores checkout config, hooks, filters, and `GIT_*` variables; the caller's token is masked and never passed to checkout helpers.
- **Dropped on purpose.** `rules-path` (fails clearly), `semgrep-version` (ignored with a log line), `.semgrepignore`, untracked-file scans for hanging calls, and `install-timeouts.py --json`.

## Releasing (`v1`) and rolling back

Merging to `main` changes nothing for callers (`main` holds source only). To ship:

1. Record the current `v1` target: `git ls-remote origin refs/tags/v1`.
2. On `main`, run `tools/release` (requires LLVM 21.1.8) to build both static Linux binaries into a commit on branch `release`, and push `release`.
3. Verify byte-for-byte reproducibility with the manual workflow **On GitHub's machines** on `release` (or `tools/verify-release`), and exercise all four actions at that commit in a trial pull request.
4. Tag that `release` commit with the next immutable version (`v1.x.y`), publish the GitHub release, and fast-forward or move `v1` to it.

**Rollback:** move `v1` back to the commit recorded in step 1 (`git tag -f v1 <old-sha> && git push --force origin refs/tags/v1`). Numbered tags never move, and the prior `release` commit stays self-contained with its binaries.

## What each test layer caught beyond `blood check`

- **Unit, property, and UTF-8 fuzz tests (`src/*/*_tests.blood`, `letters_tests.blood`).** Non-ASCII byte-boundary panics in workflow expressions and commit shorteners; `timeout: 0`/`undefined`/`null` slipping past call limits; untested non-TypeScript sources and read documents reaching `core`; shell grammar cases (`esac`, arithmetic `for`, bracket patterns).
- **Contract and corpus comparisons (84 repositories, 346 PRs, 3,588 scripts).** Single-file `oxlint` silently dropping JS plugins (losing 43% of findings with exit `0`); multiline `curl --max-time`, `vercel curl ... -- --max-time`, `curl "${args[@]}"`, and `apt-get install curl` false alarms; binary executables read as shell scripts; 15 document readers missed before folder/pattern tracking.
- **Manifest journeys and adversarial tests (`src/journeys/*`).** Concurrent runs clobbering shared temp directories; strict mode printing "Not blocking" on exit `10`; sparse checkouts printing `Passed`; PRs inheriting pre-existing workflow warnings; checkout hooks/filters/`GIT_*` reaching the token; `fallow` leaving temp copies and dotfiles; git 2.56 `includeIf` keys; ARM64 `SIGBUS` (`exit 135`) handling.
- **Planted mistakes and `tools/prove`.** Duplicated numeric defaults in `tier/action.yml` hiding mutations to Blood fallback constants; `tools/prove` caught an unlisted Blood package dependency in our own tests that `tools/check` alone had passed.

The seven points from the first review are locked by: (1) `src/tier/properties_tests.blood` (`each changed file needs somebody to vouch for it, whatever kind it is`); (2) `src/journeys/cover_tests.blood` (`two runs at the same moment in one temporary folder each answer as if alone, and leave nothing`); (3 & 6) `src/journeys/cover_tests.blood` (`no step says that all is well about files it did not see...` and `the words of the calls check say whether it fails the job, strict or not`); (4) `src/journeys/cover_tests.blood` (`a pull request is told of the workflow warnings it adds...`); (5) `src/journeys/tier_tests.blood` (`the limit on files/lines/tests is the same left out, empty and written...` and `the manifest and the README name the same limits as the program`); (7) `src/calls/properties_tests.blood`, `src/blood_rules/project_tests.blood`, and `src/journeys/limits_tests.blood`.

## Old files: gone vs. kept

All legacy Python scripts (`scripts/workflow-standards.py`, `install-timeouts.py`, `shared-lint.py`, `shared-fallow.py`, `generate-summary.py`, `git_safety.py`, `verify-estate-checks.py`, `tier/classify.py`), Semgrep rules/installers, `fetch-base*.sh`, `git-env.sh`, Node/JS lint plugins (`lint/dist/`, `lint/package*.json`), old Python/JS tests, `SPEC.md`, and automatic GitHub PR CI are deleted.

What remains under `scripts/` and `lint/` is intentional:
- `scripts/fetch-gitleaks.sh` and `scripts/scan-secrets.sh` — fetched directly at `@v1` by consumer workflows for checksum-pinned gitleaks 8.30.1 (also used by `tools/prove` and `.githooks/`).
- `scripts/test-scan-secrets.sh` — tests those two scripts inside `tools/check`.
- `lint/oxlint.json` — rule configuration for oxlint's 219 upstream rules (our 44 custom rules now live in `src/lint/`).

Config/data kept by contract: `fallow/base.json` and `install-timeout-allowlist.tsv`.

## Known and left

Every known limitation and its rationale is listed in [KNOWN.md](KNOWN.md) (no token leaks; macOS/Windows runners warn; nested backticks refuse the script instead of silently passing; `check` refuses intentionally broken workflows/manifests unless excluded). Two lead-owned gates remain open in [FINISH.md](FINISH.md): the five-repository check against `ffe0b59` and the manual GitHub Actions run on Arm before moving `v1`.
