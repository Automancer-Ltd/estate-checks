#!/usr/bin/env python3
"""Choose how much CI a change needs: none, core or standard.

Proportionate CI (Waseem, 2026-10-03). Read by the `tier` composite action; see
tier/README.md for the contract. Standard library only, so the job needs no
setup step. Every failure resolves to `standard`: this script may make CI
cheaper only when it is sure, never by accident.
"""
from __future__ import annotations

# This script runs isolated (`python3 -I`), so it cannot import from the
# checkout; git_safety.py lives beside the action's scripts in the parent
# folder and is loaded by path. It keeps a checkout's hooks, fsmonitor,
# credential helper and filters out of the `ls-files` below (t44702).
import importlib.util as _ilu
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

_spec = _ilu.spec_from_file_location(
    "git_safety", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "git_safety.py"))
assert _spec is not None and _spec.loader is not None
git_safety = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(git_safety)

NONE: Literal["none"] = "none"
CORE: Literal["core"] = "core"
STANDARD: Literal["standard"] = "standard"
NOTICE_TITLE = "ci-tier"
API_TIMEOUT_S = 15
# A default-branch push looks for its reusable pass only among the pull requests that
# contain the pushed commit, and among a few runs of each PR head (t26793). Fixed caps
# keep a push with no pass to a handful of reads, whatever the repository's history.
PULLS_PER_PUSH = 3
RUNS_PER_HEAD = 3


@dataclass(frozen=True)
class ChangedFile:
    path: str
    lines: int
    previous_path: str | None = None
    status: str = "modified"


# Estate defaults, so a repository normally declares nothing (Waseem chose
# zero-config rules, 2026-10-03). Repo inputs add to these lists; `docs-paths`
# replaces DEFAULT_DOCS, and `docs-paths: none` means nothing is docs.
DEFAULT_DOCS = ["**/*.md", "**/*.rst"]
# Product, content, page and test markdown is never documentation. `docs-include`
# cannot reclassify it: a broad include must not weaken that safeguard.
PRODUCT_DOCS_EXCLUDE = [
    "src/**", "**/src/**", "**/content/**", "**/_posts/**", "**/pages/**",
    "**/public/**", "**/static/**", "**/fixtures/**", "**/__fixtures__/**",
    "**/testdata/**", "**/test/**", "**/tests/**", "**/__tests__/**",
]
# Agent and skill markdown is excluded by default because it is often runtime
# content. A repository may explicitly include one non-runtime directory.
AGENT_DOCS_EXCLUDE = [
    "**/skills/**", "**/prompts/**", "**/templates/**", ".agents/**", ".claude/**",
]
DEFAULT_DOCS_EXCLUDE = PRODUCT_DOCS_EXCLUDE + AGENT_DOCS_EXCLUDE
# Inputs whose effect related-test selection cannot see.
DEFAULT_FULL = [
    ".github/**",
    "**/package.json", "**/package-lock.json", "**/npm-shrinkwrap.json", "**/pnpm-lock.yaml",
    "**/pnpm-workspace.yaml", "**/yarn.lock", "**/bun.lock", "**/bun.lockb", "**/.npmrc",
    "**/requirements*.txt", "**/pyproject.toml", "**/uv.lock", "**/poetry.lock", "**/Pipfile*",
    "**/Cargo.toml", "**/Cargo.lock", "**/go.mod", "**/go.sum", "**/Gemfile*",
    "**/.nvmrc", "**/.node-version", "**/.python-version", "**/.tool-versions",
    "**/Dockerfile*", "**/docker-compose*.yml", "**/docker-compose*.yaml", "**/compose*.yaml",
    "**/tsconfig*.json", "**/jsconfig*.json", "**/*.config.js", "**/*.config.ts",
    "**/*.config.mjs", "**/*.config.cjs", "**/*.config.mts", "**/.eslintrc*", "**/.oxlintrc*",
    "**/biome.json", "**/biome.jsonc", "**/.prettierrc*", "**/Makefile", "**/justfile",
    "**/conftest.py",
    "**/migrations/**", "**/*.sql", "**/schema.prisma", "**/schema.ts", "**/schema.js",
    "**/convex.json", "**/vercel.json", "**/wrangler.toml", "**/wrangler.json*",
    "**/netlify.toml", "**/render.yaml", "**/fly.toml",
]
# Database tests and their harness. A consumer's quick job runs named tests with
# database tests allowed to skip (gdp-knowledge-graph sets
# KG_ALLOW_POSTGRES_TEST_SKIPS=1), so a change to one passed without running it:
# KG PR #646 (d093467) changed workers/test_document_coverage_postgres.py, merged
# green on core and reddened master until #655 (t4647, 20 Oct 2026). Only the
# full suite runs them, so any such path selects it.
DEFAULT_DB_TESTS = [
    "**/*postgres*", "**/*_pg.*", "**/*.pg.*", "**/test_pg_*", "**/pg_test*",
    "**/*_db_test.*", "**/*.db.test.*", "**/*.db.spec.*", "**/test_db_*", "**/test_*_db.*",
    "**/*database*test*", "**/*test*database*",
    "**/db/test/**", "**/db/tests/**", "**/db/__tests__/**", "**/tests/db/**", "**/test/db/**",
    "**/tests/postgres/**", "**/tests/database/**", "**/db-tests/**", "**/db_tests/**",
]
# Test-runner config and the keys that name setup every test runs. No test names that
# setup, so a change to it found no direct tests and ran core on lint alone: gdp-chorus's
# vite.config.ts runs src/test/setup.ts; tallow and the ERP listed theirs in full-paths.
RUNNER_CONFIG = re.compile(r"(?:^|/)(?:[\w.-]+\.config\.[cm]?[jt]s|vitest\.workspace\.[cm]?[jt]s|package\.json)$")
SETUP_VALUE = re.compile(
    r"""["']?\b(?:setupFiles|setupFilesAfterEnv|globalSetup|globalTeardown)["']?\s*:\s*(\[[^\]]*\]|["'`][^"'`]*["'`])""")
STRING_LITERAL = re.compile(r"""["'`]([^"'`\s]+)["'`]""")
# Names too common to mean "this file" when they appear in code.
GENERIC_DOC_NAMES = {
    "readme.md", "changelog.md", "license.md", "contributing.md", "security.md",
    "code_of_conduct.md", "index.md", "agents.md", "claude.md", "spec.md", "notes.md",
    "todo.md", "plan.md", "summary.md", "report.md", "design.md",
}
DOC_SUFFIXES = (".md", ".rst")
# These list paths for a tool to skip or allow; they never read a doc's content.
NOT_READERS = {".gitignore", ".gitattributes", ".dockerignore", ".npmignore", ".prettierignore",
               ".eslintignore", ".gitleaks.toml", ".gitleaksignore", "CODEOWNERS"}
MAX_SCAN_BYTES = 2_000_000
# Records are data, never code that reads a doc: a log naming `wick.md` made every
# plans-only push run the full suite (automancer-auto run 39616824682, t6067).
DATA_SUFFIXES = (".jsonl", ".ndjson", ".csv", ".tsv", ".log")
# A manifest a program loads can list a doc, but only by its full path; a bare
# file name or folder in one is a record, not a read.
LIST_SUFFIXES = (".json", ".txt")
# Files that exist to serve tests: fixtures, helpers, mocks, factories, setup. One that more than
# one test file uses moves them all, and no per-test name search can say which (t20703).
TEST_SUPPORT = re.compile(
    r"(?:^|/)(?:fixtures?|__fixtures__|__mocks__|mocks?|testdata|test-data|test_data|testing|test-utils|testutils|"
    r"test_utils|test-helpers|test_helpers|testhelpers|support|helpers?|factories|harness|e2e)/"
    r"|(?:^|/)[\w.-]*(?:fixtures?|helpers?|setup|teardown|mocks?|factory|factories|harness|test[-_.]?utils?"
    r"|testutils?)[\w.-]*\.[\w]+$", re.IGNORECASE)
# Languages whose imports the name search follows; a changed file of one that no test names is
# a file the planner cannot place, so the full suite runs. This is every programming-language
# ending the estate writes or compiles, not only the ones a test can import by name: a .cpp,
# .sh or .blood change used to count as harmless and take the quick run with no tests (t44672).
# A script with no ending is judged by its first line (SHEBANG) in unsure_paths.
SELECTABLE_SUFFIXES = (
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts",
    ".go", ".rs", ".rb", ".java", ".kt", ".kts", ".swift", ".cs", ".php", ".vue", ".svelte",
    ".c", ".h", ".hh", ".hpp", ".hxx", ".cc", ".cpp", ".cxx", ".m", ".mm",
    ".sh", ".bash", ".zsh", ".fish", ".ps1", ".lua", ".dart", ".astro",
    ".blood", ".scala", ".sc", ".groovy", ".gradle", ".clj", ".cljs", ".cljc",
    ".ex", ".exs", ".erl", ".hrl", ".hs", ".ml", ".mli", ".fs", ".fsx", ".elm",
    ".r", ".jl", ".pl", ".pm", ".zig", ".nim", ".cr", ".d", ".v", ".sv",
    ".sql", ".proto", ".graphql", ".gql",
)
# What a reason may hold. Callers must still pass it through `env:`, never into shell text.
SAFE_REASON = re.compile(r"[^A-Za-z0-9 .,:/#+=_-]")
DEFAULT_TEST_GLOBS = ["**/*.test.*", "**/*.spec.*", "**/*_test.*", "**/test_*.py", "**/__tests__/**"]
# A module with one of these names is imported by its folder: `engine/effects`.
FOLDER_MODULES = {"index", "__init__", "mod", "main"}


@dataclass
class Config:
    docs: list[str] = field(default_factory=lambda: list(DEFAULT_DOCS))
    docs_exclude: list[str] = field(default_factory=lambda: list(DEFAULT_DOCS_EXCLUDE))
    docs_include: list[str] = field(default_factory=list)
    full: list[str] = field(default_factory=lambda: list(DEFAULT_FULL))
    small_max_files: int = 3
    small_max_lines: int = 50
    core_max_tests: int = 30
    test_globs: list[str] = field(default_factory=lambda: list(DEFAULT_TEST_GLOBS))

    @classmethod
    def from_inputs(cls, docs: str = "", docs_exclude: str = "", full: str = "",
                    small_max_files: str = "", small_max_lines: str = "",
                    core_max_tests: str = "", test_globs: str = "",
                    docs_include: str = "") -> Config:
        declared = parse_list(docs)
        return cls(
            docs=[] if declared == ["none"] else (declared or list(DEFAULT_DOCS)),
            docs_exclude=DEFAULT_DOCS_EXCLUDE + parse_list(docs_exclude),
            docs_include=parse_list(docs_include),
            full=DEFAULT_FULL + parse_list(full),
            small_max_files=int(small_max_files or 3),
            small_max_lines=int(small_max_lines or 50),
            core_max_tests=int(core_max_tests or 30),
            test_globs=parse_list(test_globs) or list(DEFAULT_TEST_GLOBS),
        )


def _glob_body(pattern: str, start: int, depth: int) -> tuple[str, int]:
    """Translate glob characters into a regex fragment.

    Stops at the end of the pattern or, inside a brace alternation
    (depth > 0), at a `,` or the closing `}`. Returns the fragment and the
    index to resume at.
    """
    out: list[str] = []
    alts: list[str] = []
    i = start
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "{":
            alt, i = _glob_body(pattern, i + 1, depth + 1)
            out.append(alt)
        elif depth and pattern[i] == ",":
            alts.append("".join(out))
            out = []
            i += 1
        elif pattern[i] == "}":
            if depth:
                alts.append("".join(out))
                return "(?:" + "|".join(alts) + ")", i + 1
            out.append(re.escape("}"))
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    if depth:
        # Unterminated brace: the whole `{...` run stays literal (t23443).
        return re.escape(pattern[start - 1:]), len(pattern)
    return "".join(out), i


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Match a repo-relative path. `**` crosses directories, `*` and `?` do not.

    A pattern is anchored at the repo root: `*.md` matches only root markdown,
    `docs/**/*.md` matches markdown anywhere under docs/. `{a,b}` expands to
    an alternation, so `tests/**/*.test.{ts,tsx}` matches both suffixes;
    an unterminated or stray brace stays literal.
    """
    body, _ = _glob_body(pattern, 0, 0)
    return re.compile("^" + body + "$")


def parse_list(raw: str) -> list[str]:
    """Split an input on commas and newlines, but not inside `{a,b}` braces:
    `tests/**/*.test.{ts,tsx}` is one pattern (t23443)."""
    out: list[str] = []
    part: list[str] = []
    depth = 0
    for ch in raw or "":
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if depth == 0 and ch in ",\n":
            text = "".join(part).strip()
            if text and not text.startswith("#"):
                out.append(text)
            part = []
        else:
            part.append(ch)
    text = "".join(part).strip()
    if text and not text.startswith("#"):
        out.append(text)
    return out


def _matches(path: str, patterns: Iterable[re.Pattern[str]]) -> bool:
    return any(p.match(path) for p in patterns)


def _paths(f: ChangedFile) -> list[str]:
    return [f.path] + ([f.previous_path] if f.previous_path else [])


def doc_candidates(files: list[ChangedFile], cfg: Config) -> list[str]:
    """Changed paths the globs call documentation, before checking who reads them.

    `docs-include` can name a non-runtime agent or skill directory. It does not
    reclassify product, content, page or test markdown, and a path still has to
    match the documentation globs. `full-paths` is decided before this runs.
    """
    docs = [glob_to_regex(p) for p in cfg.docs]
    excluded = [glob_to_regex(p) for p in cfg.docs_exclude]
    included = [glob_to_regex(p) for p in cfg.docs_include]
    product = [glob_to_regex(p) for p in PRODUCT_DOCS_EXCLUDE]
    chosen: set[str] = set()
    for f in files:
        for path in _paths(f):
            if not _matches(path, docs) or _matches(path, product):
                continue
            if _matches(path, included) or not _matches(path, excluded):
                chosen.add(path)
    return sorted(chosen)


def classify(files: list[ChangedFile], cfg: Config, labels: Iterable[str] = (),
             read_docs: Iterable[str] = ()) -> tuple[Literal["none", "core", "standard"], str]:
    """Return (tier, reason). A doc in `read_docs` is read by code, so it counts as code."""
    labels = set(labels)
    if "ci:full" in labels:
        return STANDARD, "label ci:full"
    if not files:
        return STANDARD, "no changed files reported"
    full = [glob_to_regex(p) for p in cfg.full]
    db_tests = [glob_to_regex(p) for p in DEFAULT_DB_TESTS]
    for f in files:
        hit = next((p for p in _paths(f) if _matches(p, full)), None)
        if hit:
            return STANDARD, f"{hit} always needs the full suite"
        hit = next((p for p in _paths(f) if not p.endswith(DOC_SUFFIXES) and _matches(p, db_tests)), None)
        if hit:
            return STANDARD, f"{hit} is a database test or its harness; only the full suite runs database tests"

    docs = set(doc_candidates(files, cfg)) - set(read_docs)
    code = [f for f in files if not all(p in docs for p in _paths(f))]
    if not code:
        return NONE, f"all {len(files)} changed file(s) are documentation no code reads"
    gone = next((f for f in code if f.status == "removed" or f.previous_path), None)
    if gone:
        verb = "deleted" if gone.status == "removed" else "renamed"
        return STANDARD, f"{gone.path} is a {verb} code file; only the full suite finds what still uses it"
    lines = sum(f.lines for f in code)
    if len(code) <= cfg.small_max_files and lines <= cfg.small_max_lines:
        return CORE, f"small change: {len(code)} file(s), {lines} line(s)"
    return STANDARD, f"{len(code)} file(s), {lines} line(s) changed"


def runner_setup(changed: list[str], root: str, tracked: list[str]) -> dict[str, str]:
    """Map each changed file a test-runner config runs before every test onto that config."""
    found: dict[str, str] = {}
    for config in (t for t in tracked if RUNNER_CONFIG.search(t)):
        try:
            with open(os.path.join(root, config), encoding="utf-8", errors="replace") as fh:
                text = fh.read(MAX_SCAN_BYTES)
        except OSError:
            continue
        base = os.path.dirname(config)
        for value in SETUP_VALUE.findall(text):
            for literal in STRING_LITERAL.findall(value):
                path = os.path.normpath(os.path.join(base, literal.removeprefix("<rootDir>/")))
                for c in changed:
                    if path in (c, os.path.splitext(c)[0]):
                        found.setdefault(c, config)
    return found


# A document counts as read when anything names it (t44824). The old rules asked for a
# path shape — a quote hard against the name, a rooted folder, a bare argument — and
# missed every form that builds the path instead: Rust's include_str!("../docs/x.md")
# was caught, but Go's //go:embed line is stripped as a comment, a README or a folder
# held in a constant (`NAME = "README.md"`, `DIR = "docs"`) never sits against a path
# character, `join(__dirname, "/docs")` hides the folder inside the quote, and a tool
# glob (`--doctest-glob=*.md`, markdownlint-cli2's `"**/*.md"`) names no path at all.
# Each of those took `none`. Prose that merely discusses a document
# ("Read the project's AGENTS.md and the skills") now counts too: a docs-only change
# that is not one runs the suite, which is the cheap side to be wrong on.
# Bare words in these are prose or identifiers, never paths. ponytail: a shell command
# inside a string here (`execSync("cat docs/x.md")`) is missed; list the file in
# `full-paths` if one ever matters.
CODE_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".go", ".rs",
                 ".rb", ".java", ".kt", ".swift", ".cs", ".php", ".html", ".vue", ".svelte", ".json")
CODE_SHEBANG = re.compile(r"#!.*\b(python|node|deno|bun|ruby)")
# Neither an argument that skips a file (automancer-ops al-staging-log-purge.sh runs
# `find ... -not -name 'AGENTS.md'`) nor a systemd unit's `Documentation=` link reads it.
NOT_READS = re.compile(r"(?:(?:-not|!)\s+-i?name|--exclude(?:-dir)?)[\s=]+\S+|^Documentation=.*", re.MULTILINE)


def reader_patterns(doc: str) -> list[tuple[str, re.Pattern[str]]]:
    """How anything refers to a doc: its path, its file name, or a folder on that path.

    Each comes as (literal, pattern). The literal lets a plain substring test rule
    most files out before the regex runs; the pattern then demands the name as a
    whole word, so `guide` does not match inside `guides` and `doc` does not match
    inside `docs`. A name of one or two characters is skipped: it occurs in too much
    unrelated text to mean this document, and the full path still counts.
    """
    def named(lit: str) -> tuple[str, re.Pattern[str]] | None:
        if len(lit) < 3:
            return None
        # A letter glued on either side is a different name: `RUNBOOK.md` is not `RUNBOOKS.md`,
        # and `guide` is not `guides`. A dot right after the name is a longer name too
        # (`AGENTS.md.bak`); a dot with more path after it (`*.md` inside `**/*.md`) still counts.
        return lit, re.compile(r"(?<![A-Za-z0-9])" + re.escape(lit) + r"(?![A-Za-z0-9])(?!\.[A-Za-z0-9]*([^\w./]|$))")
    pats = [p for p in (named(doc),) if p]
    # A tool glob names a doc by its suffix with the dot swallowed (`*.md`, `**/*.md`),
    # so the file name never occurs whole. The suffix on its own counts: `--doctest-glob=*.md`
    # and markdownlint-cli2's `"**/*.md"` both read every markdown file (t44824).
    suffix = re.search(r"\.[A-Za-z0-9]+$", doc)
    if suffix:
        star = "*" + suffix.group(0)
        # The star is the whole name, so `*.md` matches a glob (`*.md`, `**/*.md`) and not
        # the tail of `plans/a.md`.
        pats.append((star, re.compile(r"(?<![\w.-])" + re.escape(star) + r"(?![\w.-])")))
    name = doc.rsplit("/", 1)[-1]
    if "/" in doc:
        found = named(name)
        if found:
            pats.append(found)
    parts = doc.split("/")[:-1]
    for depth in range(1, len(parts) + 1):
        lit = "/".join(parts[:depth])
        if len(lit) < 3:
            continue
        # A single folder must stand alone (`DIR = "handbook"`). As a prefix it is just the
        # start of a different path: `docs` matches inside `docs/notes/b.md`, and that would
        # make every file under docs/ count as read by anything that cites one of them.
        after = r"(?![A-Za-z0-9/])" if depth == 1 else r"(?![A-Za-z0-9])"
        pats.append((lit, re.compile(r"(?<![A-Za-z0-9])" + re.escape(lit) + after)))
    return pats


def docs_read_by_code(docs: list[str], root: str, tracked: list[str]) -> dict[str, str]:
    """Map each doc that a non-doc tracked file refers to onto one such file."""
    wanted = {d: reader_patterns(d) for d in docs}
    found: dict[str, str] = {}
    for rel in tracked:
        if (rel.endswith(DOC_SUFFIXES + DATA_SUFFIXES) or os.path.basename(rel) in NOT_READERS
                or len(found) == len(wanted)):
            continue
        full = os.path.join(root, rel)
        try:
            if os.path.getsize(full) > MAX_SCAN_BYTES:
                continue
            with open(full, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        if b"\0" in raw:
            continue
        decoded = raw.decode("utf-8", "replace")
        # Comments count (t44824): `//go:embed docs/GUIDE.md` is a read, and so is a
        # commented-out one. Only an explicit skip (`find -not -name`, `--exclude`,
        # systemd `Documentation=`) is removed first.
        text = NOT_READS.sub("", decoded)
        for doc, pats in wanted.items():
            # A manifest names a document by its full path; a bare file name in a
            # JSON or text list is a record (t6067).
            pats = pats[:1] if rel.endswith(LIST_SUFFIXES) else pats
            if doc not in found and any(lit in text and pat.search(text) for lit, pat in pats):
                found[doc] = rel
    return found


def reference_keys(path: str) -> list[str]:
    """How a test imports `path`: `folder/name` (or `parent/folder` for an index);
    a root file or a dotfile by its full name (`deploy.json`, `ci/.eslintrc.json`),
    never a bare or empty word that would match every test."""
    parts = path.split("/")
    stem = parts[-1].split(".")[0]
    dirs = parts[:-1]
    if not dirs:
        return [parts[-1]]
    if not stem:
        return [f"{dirs[-1]}/{parts[-1]}"]
    key_parts = dirs[-2:] if stem in FOLDER_MODULES else dirs[-1:] + [stem]
    slash = "/".join(key_parts)
    keys = [slash, ".".join(key_parts)] if len(key_parts) > 1 else [slash]
    if path.startswith("convex/") and path.endswith(".ts"):
        module = path[len("convex/"):-len(".ts")].replace("/", ".")
        keys.extend((f"api.{module}", f"internal.{module}"))
    return keys


RELATIVE_IMPORT = re.compile(r"""["'](\.{1,2}/[^"'\s]+)["']""")


def _imports(test: str, text: str, targets: set[str]) -> bool:
    """Does `test` import a target by a relative path (`./build`, `../lib/x.mjs`)?"""
    base = os.path.dirname(test)
    for spec in RELATIVE_IMPORT.findall(text):
        resolved = os.path.normpath(os.path.join(base, spec))
        if resolved in targets or os.path.splitext(resolved)[0] in targets:
            return True
    return False


def direct_tests(changed: list[str], tracked: list[str], test_globs: list[str], root: str) -> list[str]:
    """The tests that name a changed file, plus changed tests.

    A test names a file by folder and name (`lib/costEnvelope`), by a relative
    import that resolves to it (`./build`), a generated Convex API reference
    (`api.feedback`, `internal.pipeline.data`), or by sitting beside it as
    `<name>.test.*`. Following every import (vitest related, jest
    --findRelatedTests) selects most of a suite when a small change touches a
    widely imported module: in dungeon-master a one-line change to
    convex/lib/costEnvelope.ts ran past six minutes on one runner (2026-10-03).
    Typecheck covers every other caller, and the full suite runs on the next
    standard change.
    """
    globs = [glob_to_regex(g) for g in test_globs]
    tests = [t for t in tracked if any(g.match(t) for g in globs)]
    test_set = set(tests)
    chosen = {c for c in changed if c in test_set}
    sources = [c for c in changed if c not in chosen]
    patterns = [(k, re.compile(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])"))
                for c in sources for k in reference_keys(c)]
    targets = {os.path.splitext(c)[0] for c in sources} | set(sources)
    targets |= {os.path.dirname(c) for c in sources if os.path.basename(c).split(".")[0] in FOLDER_MODULES}
    beside = {(os.path.dirname(c), os.path.basename(c).split(".")[0] + ".") for c in sources
              if os.path.basename(c).split(".")[0]}
    for t in tests:
        if t in chosen or not sources:
            continue
        t_dir, t_name = os.path.dirname(t), os.path.basename(t)
        if any(t_dir in (d, f"{d}/__tests__".lstrip("/")) and t_name.startswith(s) for d, s in beside):
            chosen.add(t)
            continue
        try:
            path = os.path.join(root, t)
            if os.path.getsize(path) > MAX_SCAN_BYTES:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if any(k in text and rx.search(text) for k, rx in patterns) or _imports(t, text, targets):
            chosen.add(t)
    return sorted(chosen)


class Api:
    def __init__(self, base: str, repo: str, token: str):
        self.base, self.repo, self.token = base.rstrip("/"), repo, token

    def get(self, path: str) -> tuple[Any, dict[str, str]]:
        url = path if path.startswith("http") else f"{self.base}/repos/{self.repo}/{path}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(req, timeout=API_TIMEOUT_S) as resp:
            return json.load(resp), dict(resp.headers)

    def paged(self, path: str, key: str | None = None, limit: int = 3000) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        url: str | None = path + ("&" if "?" in path else "?") + "per_page=100"
        while url and len(items) < limit:
            body, headers = self.get(url)
            items.extend(body[key] if key else body)
            nxt = re.search(r'<([^>]+)>;\s*rel="next"', headers.get("Link", "") or headers.get("link", ""))
            url = nxt.group(1) if nxt else None
        return items


def _files(raw: list[dict[str, Any]]) -> list[ChangedFile]:
    return [ChangedFile(f["filename"], int(f.get("additions", 0)) + int(f.get("deletions", 0)),
                        f.get("previous_filename"), f.get("status", "modified"))
            for f in raw]


def tree_of(api: Api, sha: str) -> str:
    body, _ = api.get(f"git/commits/{sha}")
    return body["tree"]["sha"]


def _standard_pass_run(api: Api, head_sha: str, tree: str) -> int | None:
    """The id of a successful same-repository pull request run on `head_sha` that recorded
    `tier=standard` for `tree`. Every run on one head has that head's tree, so the caller
    checks the tree once per head. At most RUNS_PER_HEAD runs are read, newest first."""
    runs = api.paged(f"actions/runs?head_sha={head_sha}&event=pull_request&status=success",
                     "workflow_runs", limit=RUNS_PER_HEAD)
    for run in runs[:RUNS_PER_HEAD]:
        head_repo: dict[str, Any] = run.get("head_repository") or {}
        if (run.get("event") != "pull_request" or run.get("conclusion") != "success"
                or head_repo.get("full_name") != api.repo):
            continue
        for job in api.paged(f"actions/runs/{run['id']}/jobs", "jobs"):
            if job.get("conclusion") != "success":
                continue
            annotations = api.paged(f"check-runs/{job['id']}/annotations")
            if any(a.get("title") == NOTICE_TITLE and
                   a.get("message") == f"tier=standard tested-tree={tree}" for a in annotations):
                return int(run["id"])
    return None


@dataclass
class Decision:
    tier: Literal["none", "core", "standard"]
    reason: str
    tested_tree: str | None = None  # recorded on PR runs for the later push to main
    files: list[ChangedFile] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    direct_tests: list[str] = field(default_factory=list)  # core tier only
    reused_run: int | None = None


def decide(event_name: str, event: dict[str, Any], cfg: Config, api: Api, github_sha: str,
           default_branch_ref: str, ci_full: str = "") -> Decision:
    """Dispatch and tags run the full suite (t20703). A default-branch push may reuse
    a successful same-repository PR ci gate that ran standard on the identical tree."""
    if ci_full.strip():
        return Decision(STANDARD, "repository variable CI_FULL is set")
    if event_name == "pull_request":
        pr = event["pull_request"]
        labels = [label["name"] for label in pr.get("labels", [])]
        files = _files(api.paged(f"pulls/{pr['number']}/files"))
        return Decision(*classify(files, cfg, labels), tree_of(api, github_sha), files, labels)
    ref = str(event.get("ref") or "")
    if event_name == "workflow_dispatch":
        return Decision(STANDARD, "manual dispatch always runs the full suite")
    if event_name == "push" and ref.startswith("refs/tags/"):
        return Decision(STANDARD, "a tag always runs the full suite")
    if event_name == "push" and ref == default_branch_ref:
        tree = tree_of(api, github_sha)
        pulls, _ = api.get(f"commits/{github_sha}/pulls")
        for pr in pulls[:PULLS_PER_PUSH]:
            head: dict[str, Any] = pr.get("head") or {}
            head_repo: dict[str, Any] = head.get("repo") or {}
            if not head.get("sha") or head_repo.get("full_name") != api.repo:
                continue
            if tree_of(api, head["sha"]) != tree:
                continue
            run_id = _standard_pass_run(api, head["sha"], tree)
            if run_id is not None:
                return Decision(NONE, f"reused standard pull request run {run_id}", reused_run=run_id)
        return Decision(STANDARD, "no same-tree standard pull request pass found")
    return Decision(STANDARD, f"event {event_name} always runs the full suite")


def _plan(environ: Mapping[str, str], cfg: Config, make_api: Callable[[str, str, str], Api]) -> Decision:
    with open(environ["GITHUB_EVENT_PATH"], encoding="utf-8") as fh:
        event = json.load(fh)
    api = make_api(environ.get("GITHUB_API_URL", "https://api.github.com"),
                   environ["GITHUB_REPOSITORY"], environ["INPUT_TOKEN"])
    default_ref = "refs/heads/" + (event.get("repository", {}).get("default_branch") or "main")
    return decide(environ.get("GITHUB_EVENT_NAME", ""), event, cfg, api, environ.get("GITHUB_SHA", ""),
                  default_ref, environ.get("INPUT_CI_FULL") or environ.get("CI_FULL") or "")


SHEBANG = re.compile(rb"^#!")


def is_source(path: str, root: str) -> bool:
    """A programming-language file, or a script with no ending whose first line is ``#!``.

    An ending the list does not know used to count as harmless data and take the quick run
    with no tests (t44672). A ``#!`` line is what makes a file with no ending a script rather
    than a note: the first two bytes are enough, and a file that cannot be read is not one."""
    if path.endswith(SELECTABLE_SUFFIXES):
        return True
    if "." in os.path.basename(path):
        return False
    try:
        with open(os.path.join(root, path), "rb") as fh:
            return bool(SHEBANG.match(fh.read(64)))
    except OSError:
        return False


def unsure_paths(paths: list[str], tracked: list[str],
                 test_globs: list[re.Pattern[str]], cfg: Config, root: str) -> list[str]:
    """Why the planner cannot name the tests with confidence, one phrase per cause.

    The name search sees direct references and neighbours, not the runner's own dependency
    graph, so it answers only when it finds something: a shared fixture or helper (more than
    one test uses it), a source file no test names, or a test file it could not read. A change
    of several source files must cover each of them: one covered file does not carry an
    uncovered one (t44672)."""
    why: list[str] = []
    def is_test(p: str) -> bool:
        return any(g.match(p) for g in test_globs)

    for p in sorted(set(paths)):
        if is_test(p):
            continue
        named = direct_tests([p], tracked, cfg.test_globs, root)
        if TEST_SUPPORT.search(p):
            if len(named) != 1:
                why.append(f"{p} is a test fixture, helper or setup file used by {len(named) or 'unknown'} test files")
        elif p.startswith("convex/") and not named:
            why.append(f"no test names Convex file {p}")
        elif is_source(p, root) and not named:
            why.append(f"no test names {p}, so the planner cannot say which tests it affects")
    unread = [t for t in tracked if is_test(t) and _unreadable(os.path.join(root, t))]
    if unread:
        why.append(f"{len(unread)} test file(s) could not be read, such as {unread[0]}")
    return why


def _unreadable(path: str) -> bool:
    try:
        if os.path.getsize(path) > MAX_SCAN_BYTES:
            return True
        with open(path, "rb") as fh:
            fh.read(1)
    except OSError:
        return True
    return False


def _scan(state: dict[str, Any], cfg: Config, root: str) -> Decision:
    """Second phase, run in a checkout: docs that code refers to count as code, and
    a core change gets its tests named — or the full suite if too many name it."""
    files = [ChangedFile(**f) for f in state["files"]]
    tracked = [t for t in subprocess.run([*git_safety.git_prefix(), "ls-files", "-z"], cwd=root, capture_output=True, check=True,
                                         timeout=60, env=git_safety.run_env()).stdout.decode("utf-8", "replace").split("\0") if t]
    read = docs_read_by_code(doc_candidates(files, cfg), root, tracked)
    tier, reason = classify(files, cfg, state["labels"], read)
    if read:
        reason += "; docs read by code: " + ", ".join(f"{d} ({by})" for d, by in sorted(read.items()))
    tests: list[str] = []
    setup = runner_setup([f.path for f in files if f.status != "removed"], root, tracked) if tier == CORE else {}
    if setup:
        tier, reason = STANDARD, (f"{reason}, but " + "; ".join(
            f"{path} is test setup that {config} runs before every test" for path, config in sorted(setup.items()))
            + "; running the full suite")
    if tier == CORE:
        paths = [p for f in files for p in _paths(f)]
        tests = direct_tests(paths, tracked, cfg.test_globs, root)
        globs = [glob_to_regex(g) for g in cfg.test_globs]
        unsure = unsure_paths(paths, tracked, globs, cfg, root)
        if unsure:
            tier, reason = STANDARD, (f"{reason}, but " + "; ".join(unsure) + "; running the full suite")
            tests = []
        elif len(tests) > cfg.core_max_tests:
            tier, reason = STANDARD, (f"{reason}, but {len(tests)} test files name the changed code "
                                      f"(quick limit {cfg.core_max_tests}); running the full suite")
            tests = []
        elif read and not tests:
            # A document code reads, with no test naming it, used to take the quick
            # job and run zero tests (t44824). The quick job is only safe when it
            # runs something.
            tier, reason = STANDARD, (f"{reason}, but no test names the changed document; running the full suite")
        else:
            reason += f"; {len(tests)} test file(s) name the changed code"
    return Decision(tier, reason, state["tested_tree"], files, state["labels"], tests)


def safe_reason(text: str) -> str:
    """One line of plain characters. A reason carries file names, labels and error text that
    came from a pull request, and a caller may put the output in a shell: keep letters, digits
    and `. , : / # + = _ -` and a space, drop quotes and brackets, turn the rest into `_`."""
    text = text.replace(";", ",")
    text = re.sub(r"[()\[\]{}'\"`]", "", text)
    return " ".join(SAFE_REASON.sub("_", text).split())[:600]


def main(argv: list[str], environ: Mapping[str, str] = os.environ,
         make_api: Callable[[str, str, str], Api] = Api) -> int:
    """Phase `plan` decides from the API alone. A small change, or one that hangs on
    whether code reads a changed doc, saves its state and asks the action for a
    checkout; phase `scan` finishes there."""
    phase = environ.get("INPUT_PHASE") or "plan"
    state_path = os.path.join(environ.get("RUNNER_TEMP") or tempfile.gettempdir(), "ci-tier-state.json")
    out = environ.get("GITHUB_OUTPUT")
    try:
        cfg = Config.from_inputs(environ.get("INPUT_DOCS_PATHS", ""), environ.get("INPUT_DOCS_EXCLUDE", ""),
                                 environ.get("INPUT_FULL_PATHS", ""), environ.get("INPUT_SMALL_MAX_FILES", ""),
                                 environ.get("INPUT_SMALL_MAX_LINES", ""), environ.get("INPUT_CORE_MAX_TESTS", ""),
                                 environ.get("INPUT_TEST_GLOBS", ""), environ.get("INPUT_DOCS_INCLUDE", ""))
        if phase == "scan":
            with open(state_path, encoding="utf-8") as fh:
                d = _scan(json.load(fh), cfg, environ.get("GITHUB_WORKSPACE") or os.getcwd())
        else:
            d = _plan(environ, cfg, make_api)
            if d.tier == CORE or (d.tier == NONE and doc_candidates(d.files, cfg)):
                with open(state_path, "w", encoding="utf-8") as fh:
                    json.dump({"files": [asdict(f) for f in d.files], "labels": d.labels,
                               "tested_tree": d.tested_tree}, fh)
                print(f"Provisional tier {d.tier}; checking the code for doc readers and tests.")
                if out:
                    with open(out, "a", encoding="utf-8") as fh:
                        fh.write("needs-scan=true\n")
                return 0
    except Exception as exc:  # noqa: BLE001 — any surprise must fail toward running the suite
        d = Decision(STANDARD, f"could not classify ({type(exc).__name__}: {exc}); running the full suite")
        print(f"::warning title={NOTICE_TITLE}::{safe_reason(d.reason)}")

    # One line: a file name may hold a line break, and each output line sets a value.
    tier, reason = d.tier, safe_reason(d.reason)
    print(f"Tier: {tier} — {reason}")
    # Every run records its tier: ci-proof.sh accepts a dispatch whose tier was none (t6378).
    print(f"::notice title={NOTICE_TITLE}::tier={tier}" + (f" tested-tree={d.tested_tree}" if d.tested_tree else "")
          + (f" reused-pr-run={d.reused_run}" if d.reused_run else ""))
    # Existing paths only: a deleted file has nothing to lint or test.
    changed = sorted({f.path for f in d.files if f.status != "removed"})
    # Deleted and old renamed paths too, for path filters: deleting a file under
    # packages/ can break a suite the filter guards (t12481).
    touched = sorted({p for f in d.files for p in _paths(f)})
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"needs-scan=false\ntier={tier}\nreason={reason}\nchanged-files={json.dumps(changed)}\n"
                     f"touched-files={json.dumps(touched)}\ndirect-tests={json.dumps(d.direct_tests)}\n")
    summary = environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## CI tier: `{tier}`\n\n{reason}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
