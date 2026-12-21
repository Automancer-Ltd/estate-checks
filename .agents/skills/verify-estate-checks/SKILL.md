---
name: verify-estate-checks
description: Verify Estate Checks changes or investigate wrong CI tiers, selected tests, scanner warnings or scan failures. Drives both action manifests against synthetic consumer repositories and retains commands, outputs and logs.
---

# Verify Estate Checks

From a clean checkout:

```bash
uv sync --frozen
SEMGREP_BIN_DIR="$PWD/.audit/bin" SEMGREP_VENV="$PWD/.audit/semgrep" scripts/install-semgrep.sh 1.179.0
PATH="$PWD/.audit/bin:$PATH" checkq -- uv run --frozen python scripts/verify-estate-checks.py --evidence .audit/verify-run
```

The install puts a hash-locked Semgrep under `.audit/` and leaves the host's
alone. Use a new evidence directory each time; the driver will not overwrite one.
A clean proof has an empty `working_changes` in `doctor.json`, and `results.json`
exists only if every journey passed.

If every scan fails with `Semgrep failed with exit code 2` and a direct run prints
`io_uring_queue_init: Cannot allocate memory`, the host refused io_uring: prefix
the command with `EIO_BACKEND=posix`.

The driver fakes the GitHub API and `actions/checkout`, so it cannot prove hosted
permissions or the action downloader. Before moving `v1`, run the candidate in a
real consumer PR as [README.md](../../../README.md#release-process--updates)
describes.

For a change to test selection or doc-reader detection, also replay recent failed
pull-request runs from real consumers through `classify` and `_scan` in
`tier/classify.py` (file list from `pulls/<n>/files`, tree from `git archive` of
the PR head, and every tier input that consumer sets). The tests that failed must
be in `direct-tests`, or the tier must be `standard`.
