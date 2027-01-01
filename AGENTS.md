# Estate Checks

**Mandatory, before you read, write or review any `.blood` file, subagents included:** read [.agents/skills/blood/SKILL.md](.agents/skills/blood/SKILL.md) in full, then the page in its `references/` for what you touch. It is the official Blood skill for the version pinned here; never edit it. Tell every subagent you start to read it too. When the pin moves, replace it in the same commit with `scripts/blood-skill.sh` from `Automancer-Ltd/automancer-ops`.

Four actions that other repositories run in their CI, as one Blood program. This repository is public: no names of people, clients, private
repositories or machines in it.

- What must stay true: [docs/blood/PRODUCT.md](docs/blood/PRODUCT.md). How it is built and proved: [docs/blood/DESIGN.md](docs/blood/DESIGN.md).
  Words: [GLOSSARY.md](GLOSSARY.md).
- `tools/check` proves everything before a push. `tools/prove` does the same to a pushed commit, from a clean clone, on a machine of
  ours. Nothing starts by itself on GitHub.
- Annotation titles, log lines, outputs and exit codes are what callers see. `contract/` holds them as they were before the program was
  rewritten, and `contract/journeys/` holds whole answers word for word. After a change you mean, record them again with
  `JOURNEYS_KEEP=1 tools/check` and read the difference.
- A check that cannot run must say so and never look clean. The action goes on after it; `estate-checks check` and `tools/prove` end with 11. `tier` that is unsure must answer `standard`.
- Before you trust a new test, take away the thing it guards and see it fail.

## Production

Production is the CI of every repository that uses these actions at `@v1`. A merge changes nothing for them; moving `v1` does, at once.
Follow [the release steps](README.md#releases) before you touch a tag.
