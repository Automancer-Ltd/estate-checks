# Upstream

Copied from [joelhooks/rat-stack](https://github.com/joelhooks/rat-stack) at commit
`c7aca40d0eb62290ac49126e1856e026eadd4771` (17 Dec 2026). MIT licensed; see `LICENSE`. The Rat Stack's own copies of
anti-slop and landmines carry their upstream notes and licences beside them.

Only the lint plugins are copied: `tools/oxlint/anti-slop`, `tools/oxlint/landmines`, and
`scripts/oxlint-plugin-{effect-tests,no-comments,patterns}.ts`, plus `apps/site/scripts/source-regex-policy.ts`, which the
patterns plugin imports for a rule this repository does not enable. Rule tests and landmines' baseline files were left out.

To take upstream changes, copy the new revision of these paths beside this one, reapply the local changes below, rebuild
(`cd lint && npm ci && npm run build`) and run `python3 scripts/test-shared-lint.py`. Never overwrite blindly.

## Local changes

- `scripts/oxlint-plugin-patterns.ts`: `repoRoot` is `process.cwd()` rather than the folder above the plugin file,
  because Oxlint runs from the consumer repository while this file lives in the action.
- `scripts/oxlint-plugin-patterns.ts`: `isRuntimeSource` also accepts a root `src/` and skips colocated
  `*.test.*`, `*.spec.*` and `__tests__/` files. Upstream only knows `apps/*/src` and `packages/*/src`, so most
  estate repositories would otherwise get no pattern findings at all.
