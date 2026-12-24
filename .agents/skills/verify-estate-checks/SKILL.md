---
name: verify-estate-checks
description: Verify Estate Checks changes or investigate wrong CI tiers, selected tests, scanner warnings or scan failures. Drives all four action manifests against made-up repositories and compares whole answers.
---

# Verify Estate Checks

```bash
blood pkg fetch && tools/check
```

It needs Blood, `shellcheck` and `actionlint`, and ends with "Ready to push" or with the output of whatever failed. To see one journey's
whole answer, read its file in `contract/journeys/`. To run one alone, build a trial release and name the test:

```bash
tools/build /tmp/trial trial
JOURNEYS_RELEASE=/tmp/trial blood test src/journeys/journeys_tests.blood
```

To try the program on a repository you have, with nothing written there:

```bash
cd <repository> && GITHUB_WORKSPACE="$PWD" RUNNER_TEMP="$(mktemp -d)" /tmp/trial/bin/Linux-X64 calls   # or workflows, lint, fallow, installs
```

The journeys play GitHub and `actions/checkout` themselves, so they cannot prove hosted permissions or the download of the action. Before
`v1` moves, try the release in a real repository's pull request, as the [release steps](../../../README.md#releases) say.

After a change to how `tier` picks tests or finds readers of documents, also replay some real pull requests whose tests failed: the failed
tests must be among `direct-tests`, or the tier must be `standard`.
