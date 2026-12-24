#!/usr/bin/env python3
"""Runs fallow (dead code, duplication, complexity) on the caller repository, warn-only.

Warn-only (Waseem, 19 Dec 2026, on the pattern of the shared lint of 17 Dec): findings and a
check that could not run are warnings, never a failed job; the script always exits 0.

- Pull request: only when the repository has its own `.fallowrc.json`. It runs
  `fallow audit --base <PR base>` and annotates the findings the pull request introduces.
  A repository with no config gets nothing on its pull requests, so untuned noise never reaches one.
- Any other event: one full `fallow --format json` run. Counts per category go to the job summary
  and the JSON is kept (`--save`) for the weekly clean-up routine to read.

Estate defaults live in fallow/base.json. A repository's `.fallowrc.json` is layered over them
through a generated wrapper config, so the repository needs no `extends` of its own.

The cache is kept outside the checkout (`FALLOW_CACHE_DIR` under `--work`, which wins over a
repository's `cache.dir`): fallow otherwise leaves `.fallow/` in the caller's checkout, and would
believe a forged one a pull request brings along (t44616). Nothing in the checkout is changed.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_safety

MIN_NODE = 22  # fallow's package.json engines
MAX_ANNOTATIONS = 10  # GitHub shows ten warning annotations per step.
# fallow takes 1 to 7 s on the estate's repositories (median 2.6 s over 86 pull request runs,
# 20 Dec 2026). A run past this is stuck, not slow, and must not hold the job for minutes (t41677).
FALLOW_TIMEOUT = 60
TITLE = "Fallow (warning only)"
CONFIG = ".fallowrc.json"
REPORT = "fallow-report.json"
# Lists in the dead-code section that are not findings.
NOT_FINDINGS = {"workspace_diagnostics", "entry_points"}
LABEL = ("message", "export_name", "name", "package_name", "specifier", "member_name", "binary_name")

Finding = dict[str, Any]


def node_ok() -> bool:
    try:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    match = re.match(r"v(\d+)\.", out.strip())
    return bool(match) and int(match[1]) >= MIN_NODE


def install(fallow_dir: Path, work: Path) -> Path:
    """Installs the pinned fallow from the lockfile into `work`; returns its launcher."""
    work.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copy(fallow_dir / name, work / name)
    cmd = ["npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"]
    for attempt in (1, 2):
        try:
            subprocess.run(cmd, cwd=work, check=True, timeout=90)
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == 2:
                raise
    return work / "node_modules" / ".bin" / "fallow"


def config_for(root: Path, fallow_dir: Path, work: Path) -> Path:
    """A config that layers the repository's own `.fallowrc.json` over the estate base.

    `extends` paths are relative to the config file that holds them, so the wrapper sits in `work`.
    """
    sources = [fallow_dir / "base.json"]
    if (root / CONFIG).is_file():
        sources.append(root / CONFIG)
    wrapper = work / "fallow-config.json"
    wrapper.write_text(json.dumps({"extends": [os.path.relpath(s, work) for s in sources]}), encoding="utf-8")
    return wrapper


def run_fallow(fallow: Path, root: Path, config: Path, work: Path, *args: str) -> dict[str, Any]:
    """Runs fallow and returns its JSON. Exit 0 and 1 are results; anything else is an error.

    `FALLOW_CACHE_DIR` is set unconditionally under `work`, so a `.fallow/` the pull
    request brings along is neither read nor written, and the checkout is left as found.
    """
    # The protected environment also reaches any git fallow itself runs (its
    # base-tree worktree), so a checkout hook or filter cannot run there either.
    env = {**git_safety.run_env(), "FALLOW_TELEMETRY": "off", "NO_COLOR": "1", "FALLOW_CACHE_DIR": str(work / "cache")}
    if args[:1] == ("audit",):
        # The audit writes the base tree into a temporary worktree. In a partial clone (a sparse
        # checkout) Git would fetch each missing blob lazily, a few at a time, for minutes (t41677).
        # The action fetches them in one request first (scripts/fetch-base-blobs.sh); anything still
        # missing now fails at once instead.
        env["GIT_NO_LAZY_FETCH"] = "1"
    proc = subprocess.run(
        [str(fallow), *args, "--root", str(root), "--config", str(config), "--format", "json", "--quiet"],
        cwd=root, capture_output=True, text=True, timeout=FALLOW_TIMEOUT, check=False, env=env,
    )
    if "temporary worktree" in (proc.stdout or proc.stderr):
        raise RuntimeError("the pull request base's files are not all in this checkout (a sparse checkout is a "
                           "partial clone) and could not be fetched. Give the step a token that can read the "
                           "repository, or check out without sparse-checkout.")
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"fallow exited {proc.returncode}: {(proc.stdout or proc.stderr).strip()[:300]}")
    data: Any = json.loads(proc.stdout or "{}")
    if not isinstance(data, dict) or data.get("error"):
        raise RuntimeError(f"fallow reported an error: {str(data)[:300]}")
    return data


def lists(section: Any) -> Iterable[tuple[str, list[Finding]]]:
    """Every non-empty list of findings in a report section, with its category name."""
    if isinstance(section, dict):
        for key, value in section.items():
            if key not in NOT_FINDINGS and isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
                yield key, value


def counts(report: dict[str, Any]) -> Counter[str]:
    """Findings per category in a full (non-audit) report."""
    found: Counter[str] = Counter()
    for key, items in lists(report.get("check")):
        found[key] += len(items)
    health = report.get("health")
    if isinstance(health, dict) and isinstance(health.get("findings"), list):
        found["complexity"] += len(health["findings"])
    dupes = report.get("dupes")
    if isinstance(dupes, dict) and isinstance(dupes.get("clone_groups"), list):
        found["duplication"] += len(dupes["clone_groups"])
    return Counter({k: n for k, n in found.items() if n})


def label(item: Finding, category: str) -> str:
    detail = next((str(item[k]) for k in LABEL if item.get(k)), "")
    if category == "complexity":
        return f"`{item.get('name', 'function')}` is too complex (cyclomatic {item.get('cyclomatic')}, cognitive {item.get('cognitive')})"
    return f"{category.replace('_', ' ')}: {detail or item.get('path', '')}"


def introduced(report: dict[str, Any]) -> list[tuple[str, str, int, str]]:
    """(category, path, line, message) for what the audited change introduced."""
    rows: list[tuple[str, str, int, str]] = []
    for key, items in lists(report.get("dead_code")):
        for item in items:
            if item.get("introduced") is True and item.get("path"):
                rows.append((key, str(item["path"]), int(item.get("line") or 1), label(item, key)))
    complexity = report.get("complexity")
    for item in complexity.get("findings", []) if isinstance(complexity, dict) else []:
        if item.get("introduced") is True or item.get("attribution") == "worsened":
            rows.append(("complexity", str(item.get("path", "")), int(item.get("line") or 1), label(item, "complexity")))
    duplication = report.get("duplication")
    for region in duplication.get("clone_regions", []) if isinstance(duplication, dict) else []:
        if region.get("introduced") is True:
            for inst in region.get("instances", []):
                if inst.get("added"):
                    where = f"{inst.get('file')}:{inst.get('start_line')}-{inst.get('end_line')}"
                    rows.append(("duplication", str(inst.get("file", "")), int(inst.get("start_line") or 1),
                                 f"duplicated code ({where})"))
    return [r for r in rows if r[1]]


def escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotate(rows: list[tuple[str, str, int, str]]) -> None:
    for category, path, line, message in sorted(rows, key=lambda r: (r[1], r[2]))[:MAX_ANNOTATIONS]:
        title = escape(f"{TITLE}: {category}")
        print(f"::warning file={escape(path)},line={line},title={title}::{escape(message)}")


def summary(lines: list[str]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")


def output(name: str, value: int | str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write(f"{name}={value}\n")


def could_not_run(reason: str) -> int:
    print(f"::warning title=Fallow could not run::{escape(reason)}")
    summary(["## Estate Checks: Fallow", "", f":warning: **The check could not run:** {reason}"])
    print("fallow-count=0")
    return 0


def table(found: Counter[str]) -> list[str]:
    return ["| Category | Findings |", "|---|---:|", *(f"| `{k}` | {n} |" for k, n in found.most_common())]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--fallow-dir", type=Path, required=True, help="the action's fallow/ folder")
    parser.add_argument("--work", type=Path, required=True, help="scratch folder for the install and the wrapper config")
    parser.add_argument("--base", default="", help="pull request base commit; empty means a full run")
    parser.add_argument("--save", type=Path, help="folder to keep the full-run JSON in")
    parser.add_argument("--fallow", type=Path, help="use this fallow instead of installing one (tests)")
    args = parser.parse_args()
    root: Path = args.root.resolve()
    output("findings_count", 0)

    if not (root / "package.json").is_file():
        print("Fallow: no package.json at the repository root; skipped.")
        print("fallow-count=0")
        return 0
    if args.base and not (root / CONFIG).is_file():
        print(f"Fallow: this repository has no {CONFIG}, so pull requests get no fallow annotations.")
        print("fallow-count=0")
        return 0
    if not node_ok():
        return could_not_run(f"Node {MIN_NODE} or newer is needed on the runner.")

    try:
        if args.base:
            subprocess.run([*git_safety.git_prefix(), "rev-parse", "--verify", f"{args.base}^{{commit}}"], cwd=root, check=True,
                           capture_output=True, timeout=30, env=git_safety.run_env())
        fallow = args.fallow or install(args.fallow_dir, args.work)
        args.work.mkdir(parents=True, exist_ok=True)
        config = config_for(root, args.fallow_dir, args.work)
        report = run_fallow(fallow, root, config, args.work, *(["audit", "--base", args.base] if args.base else []))
    except subprocess.CalledProcessError as err:
        if args.base and err.cmd and err.cmd[0] == "git":
            return could_not_run(f"the pull request base {args.base} is not in the checkout. A pull request needs checkout with fetch-depth: 0.")
        return could_not_run(f"fallow did not complete: {err}")
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as err:
        return could_not_run(f"fallow did not complete: {err}")

    intro = ("Dead code, duplication and complexity from [fallow](https://github.com/fallow-rs/fallow). "
             "**Warning only; this never blocks.**")
    head = ["## Estate Checks: Fallow", "", intro, ""]
    if args.base:
        rows = introduced(report)
        annotate(rows)
        found = Counter(r[0] for r in rows)
        detail = [f"{len(rows)} finding(s) this pull request introduces."]
        if len(rows) > MAX_ANNOTATIONS:
            detail.append(f"GitHub shows {MAX_ANNOTATIONS} annotations; the table counts them all.")
        summary([*head, *detail, "", *(table(found) if found else [])])
        print(f"Fallow: {len(rows)} finding(s) introduced by this pull request.")
        total = len(rows)
    else:
        found = counts(report)
        total = sum(found.values())
        scope = (f"{total} finding(s) across the repository. Counts only; pull requests annotate what they "
                 f"introduce when the repository has a `{CONFIG}`.")
        summary([*head, scope, "", *(table(found) if found else [])])
        print(f"Fallow: {total} finding(s) across the repository.")
        for category, n in found.most_common():
            print(f"  {n:6}  {category}")
        if args.save:
            args.save.mkdir(parents=True, exist_ok=True)
            (args.save / REPORT).write_text(json.dumps(report), encoding="utf-8")
            output("report_dir", str(args.save))

    output("findings_count", total)
    print(f"fallow-count={total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
