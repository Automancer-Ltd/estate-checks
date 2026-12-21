# Estate Checks

Composite actions that other repositories run in their CI. [SPEC.md](SPEC.md) is
the behaviour contract and [GLOSSARY.md](GLOSSARY.md) holds the terms.

## Work and check

Run `uv sync --frozen`, then `checkq -- scripts/check`, naming only the affected
test files, for example `checkq -- scripts/check tier/test_classify.py`. CI owns
the full suite, the Semgrep rule fixtures and the composite-action checks.
`rules/` holds deliberately invalid scanner fixtures.

On Windows, set `PYTHONIOENCODING=utf-8` before the test scripts, or their `✓`
output fails on the cp1252 console codec.

To prove action behaviour or prepare a release, use
[verify-estate-checks](.agents/skills/verify-estate-checks/SKILL.md).

## Production

Production is the CI of the repositories that call these actions at `@v1`.
A merge to main changes nothing for them; moving the `v1` tag does, immediately.
Follow the release procedure in [README.md](README.md#release-process--updates)
before touching any tag: prove the candidate in a disposable consumer PR, keep the
previous `v1` SHA for rollback, and read the change working in a consumer's job log
(`Tier:` and `Total findings:` lines).
