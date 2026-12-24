#!/usr/bin/env python3
"""Runs Automancer's shared Oxlint rules (lint/oxlint.json) on the caller repository.

Warn-only (Waseem, 17 Dec 2026): findings and a check that could not run are warnings,
never a failed job. On a pull request it annotates only the lines the pull request adds,
so an agent sees what its own change introduced. Elsewhere it scans every tracked file
and records counts per rule in the job summary, the evidence for keeping or retiring a rule.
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
from fnmatch import fnmatch
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_safety

SOURCE = re.compile(r"\.(?:[cm]?[jt]sx?)$")
SOURCE_PATHS = [f"*.{prefix}{kind}s{x}" for prefix in ("", "c", "m") for kind in "jt" for x in ("", "x")]  # SOURCE, for git
MIN_NODE = (20, 19)
MAX_ANNOTATIONS = 10  # GitHub shows ten warning annotations per step.
CHUNK = 400  # files per oxlint call, well under any argument limit.
TITLE = "Shared lint (warning only)"
# Layout rules a formatter could settle. They still count; they just take the last
# annotation slots, so a substantive finding on the same change is never hidden. Empty since
# t42140 retired the only one, anti-slop/require-readable-spacing (README, "Retired rules").
LAYOUT: set[str] = set()


class Label(TypedDict, total=False):
    span: dict[str, int]


class Diagnostic(TypedDict, total=False):
    code: str
    message: str
    help: str
    filename: str
    labels: list[Label]


class Finding(TypedDict):
    rule: str
    path: str
    line: int
    message: str


def git(root: Path, *args: str) -> str:
    """Git's output as written: a byte that is not UTF-8 must not stop the check, and a lone
    carriage return is content, not the end of a row (`text=True` would get both wrong)."""
    out = subprocess.run([*git_safety.git_prefix(), *args], cwd=root, check=True, capture_output=True, timeout=60,
                         env=git_safety.run_env()).stdout
    return out.decode("utf-8", errors="surrogateescape")


def node_ok() -> bool:
    try:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    match = re.match(r"v(\d+)\.(\d+)", out.strip())
    return bool(match) and (int(match[1]), int(match[2])) >= MIN_NODE


def excluded(path: str, patterns: list[str]) -> bool:
    return any(fnmatch(path, p) or path.startswith(p.rstrip("/") + "/") for p in patterns)


def tracked_sources(root: Path, patterns: list[str]) -> list[str]:
    files = git(root, "ls-files", "-z").split("\0")
    return [f for f in files if SOURCE.search(f) and not excluded(f, patterns) and (root / f).is_file()]


def unquote(name: str) -> str:
    """A path as on disk. Git C-quotes a `+++` name holding a quote, backslash,
    control character or non-ASCII byte (octal escapes); undo that, else a file
    whose name holds a backslash loses its added lines entirely (t44616)."""
    name = name.split("\t", 1)[0] if not name.startswith('"') else name  # git appends a tab after a name with a space
    if len(name) < 2 or not name.startswith('"') or not name.endswith('"'):
        return name
    body = name[1:-1].encode("utf-8", errors="surrogatepass")
    out = bytearray()
    i = 0
    while i < len(body):
        if body[i] != 0x5C:  # backslash
            out.append(body[i])
            i += 1
            continue
        nxt = body[i + 1] if i + 1 < len(body) else 0
        if 0x30 <= nxt <= 0x37 and i + 3 < len(body) and all(0x30 <= c <= 0x37 for c in body[i + 1 : i + 4]):
            out.append(((nxt & 3) << 6) | ((body[i + 2] & 7) << 3) | (body[i + 3] & 7))
            i += 4
            continue
        out.append({ord("a"): 7, ord("b"): 8, ord("t"): 9, ord("n"): 10, ord("v"): 11, ord("f"): 12, ord("r"): 13}.get(nxt, nxt))
        i += 2
    return bytes(out).decode("utf-8", errors="surrogateescape")


def oxlint_name(path: str) -> str:
    """The filename oxlint reports for `path`. It normalises a backslash to a
    slash, so a file called `we\\ird.ts` comes back as `we/ird.ts`; matchings
    must use this spelling or such a file loses its added lines (t44616)."""
    return path.replace("\\", "/")


def added_lines(root: Path, base: str, patterns: list[str]) -> dict[str, set[int]]:
    """Lines each changed source file adds relative to the merge base with `base`.

    `--text` (and no textconv): a `*.ts -diff` line in the pull request's own
    `.gitattributes`, or a zero byte in a file, would otherwise make git call the
    file binary and show no added lines at all, hiding its findings (t44616).
    Only source paths are asked for, so `--text` never prints an image.
    """
    diff = git(root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "-U0", "--diff-filter=ACMR",
               f"{base}...HEAD", "--", *SOURCE_PATHS)
    lines: dict[str, set[int]] = {}
    current = ""
    content = 0  # rows left in this hunk: an added `++ n` reads `+++ n` there and is not a file name (t44663)
    for row in diff.split("\n"):
        if content and row.startswith(("+", "-")):
            content -= 1
        elif row.startswith("+++ "):
            name = unquote(row[4:])
            current = name[2:] if name.startswith("b/") else ""
            if current and (not SOURCE.search(current) or excluded(current, patterns)):
                current = ""
        elif hunk := re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", row):
            start, count = int(hunk[2]), int(hunk[3] or "1")
            content = int(hunk[1] or "1") + count
            if current:
                lines.setdefault(current, set()).update(range(start, start + count))
    return {path: rows for path, rows in lines.items() if rows and (root / path).is_file()}


def install(lint_dir: Path, work: Path) -> Path:
    """Installs the pinned oxlint from the lockfile into `work` and returns its binary."""
    work.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copy(lint_dir / name, work / name)
    cmd = ["npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"]
    for attempt in (1, 2):
        try:
            subprocess.run(cmd, cwd=work, check=True, timeout=120)
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == 2:
                raise
    return work / "node_modules" / ".bin" / "oxlint"


def lint(root: Path, oxlint: Path, config: Path, files: list[str]) -> tuple[list[Finding], int]:
    """Findings, and how many files oxlint checked after the config's ignore patterns."""
    findings: list[Finding] = []
    checked = 0
    names: dict[str, list[str]] = {}
    for name in files:
        names.setdefault(oxlint_name(name), []).append(name)
    sources: dict[str, bytes] = {}
    for i in range(0, len(files), CHUNK):
        # Read the exit code directly; never through a pipe, which would hide a failure.
        # `--ignore-path=/dev/null`: the caller's `.eslintignore` must not hide files
        # from this check (t44616). An empty ignore file, so no repository file hides
        # a file explicitly listed here; the estate config's own ignorePatterns stand.
        proc = subprocess.run(
            [str(oxlint), "-c", str(config), "--ignore-path=/dev/null", "--disable-nested-config", "-f", "json", "--", *files[i : i + CHUNK]],
            cwd=root, capture_output=True, text=True, timeout=300, check=False,
        )
        if proc.returncode not in (0, 1):
            raise RuntimeError(f"oxlint exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        data: dict[str, list[Diagnostic] | int] = json.loads(proc.stdout or "{}")
        count = data.get("number_of_files", 0)
        checked += count if isinstance(count, int) else 0
        diagnostics = data.get("diagnostics", [])
        for diag in diagnostics if isinstance(diagnostics, list) else []:
            path = diag.get("filename", "")
            if not path:  # a file oxlint could not open (not UTF-8): say so, never a silent zero (t44663)
                reason = diag.get("message", "").replace(f"{root}/", "")
                print(f"::warning title=Shared lint could not check a file::{escape(reason)}")
                continue
            span = (diag.get("labels") or [{}])[0].get("span", {})
            # Git's line number, from the byte offset: oxlint also ends a line at a lone carriage
            # return, which would move a finding off the lines the diff says were added (t44663).
            if path not in sources:
                real = names.get(path, [])
                try:
                    sources[path] = (root / real[0]).read_bytes() if len(real) == 1 else b""
                except OSError:
                    sources[path] = b""
            line = sources[path].count(b"\n", 0, span.get("offset", 0)) + 1 if sources[path] else span.get("line", 1)
            rule = re.sub(r"^([\w-]+)\((.+)\)$", r"\1/\2", diag.get("code", "unknown"))
            message = diag.get("message", "")
            if diag.get("help"):
                message += " " + diag.get("help", "")
            findings.append({"rule": rule, "path": path, "line": line, "message": message})
    return findings, checked


def escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotate(findings: Iterable[Finding]) -> None:
    ranked = sorted(findings, key=lambda f: (f["rule"] in LAYOUT, f["path"], f["line"]))
    for f in ranked[:MAX_ANNOTATIONS]:
        title = escape(f"{TITLE}: {f['rule']}")
        print(f"::warning file={escape(f['path'])},line={f['line']},title={title}::{escape(f['message'])}")


def summary(lines: list[str]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")


def output(name: str, value: int) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as out:
            out.write(f"{name}={value}\n")


def could_not_run(reason: str) -> int:
    print(f"::warning title=Shared lint could not run::{escape(reason)}")
    summary(["## Estate Checks: Shared lint", "", f":warning: **The check could not run:** {reason}"])
    print("shared-lint-count=0")
    return 0


def table(counts: Counter[str]) -> list[str]:
    return ["| Rule | Findings |", "|---|---:|", *(f"| `{rule}` | {n} |" for rule, n in counts.most_common())]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--lint-dir", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="scratch folder for the oxlint install")
    parser.add_argument("--base", default="", help="pull request base commit; empty scans every tracked file")
    parser.add_argument("--exclude", default="", help="comma- or newline-separated paths or globs")
    parser.add_argument("--oxlint", type=Path, help="use this oxlint instead of installing one (tests)")
    args = parser.parse_args()
    root: Path = args.root.resolve()
    patterns = [p.strip() for p in re.split(r"[,\n]", args.exclude) if p.strip()]
    output("findings_count", 0)

    if not node_ok():
        return could_not_run(f"Node {MIN_NODE[0]}.{MIN_NODE[1]} or newer is needed on the runner.")
    try:
        if args.base:
            changed = added_lines(root, args.base, patterns)
            files = sorted(changed)
        else:
            changed = {}
            files = tracked_sources(root, patterns)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
        return could_not_run(f"git could not list the files to check ({err}). A pull request needs checkout with fetch-depth: 0.")
    if not files:
        print("Shared lint: no JavaScript or TypeScript files to check.")
        print("shared-lint-count=0")
        return 0

    try:
        oxlint = args.oxlint or install(args.lint_dir, args.work)
        findings, checked = lint(root, oxlint, args.lint_dir / "oxlint.json", files)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
        return could_not_run(f"oxlint did not complete: {err}")

    head = ["## Estate Checks: Shared lint", "",
            "Automancer's shared rules, from the Rat Stack. **Warning only; this never blocks.**", ""]
    if args.base:
        # Findings carry oxlint's normalised name; match added lines under that spelling,
        # and put the real name back on the annotation where it is unambiguous (t44616).
        by_oxlint: dict[str, set[int]] = {}
        real_of: dict[str, str] = {}
        ambiguous: set[str] = set()
        for path, rows in changed.items():
            normalised = oxlint_name(path)
            by_oxlint.setdefault(normalised, set()).update(rows)
            if normalised in real_of and real_of[normalised] != path:
                ambiguous.add(normalised)
            real_of.setdefault(normalised, path)
        for finding in findings:
            if finding["path"] not in ambiguous and finding["path"] in real_of:
                finding["path"] = real_of[finding["path"]]
        new = [f for f in findings if f["line"] in by_oxlint.get(oxlint_name(f["path"]), set())]
        annotate(new)
        counts = Counter(f["rule"] for f in new)
        detail = [f"{len(new)} finding(s) on lines this pull request adds, in {checked} changed file(s) checked."]
        if len(new) > MAX_ANNOTATIONS:
            detail.append(f"GitHub shows {MAX_ANNOTATIONS} annotations; the table counts them all.")
        if findings and not new:
            detail.append(f"The changed files hold {len(findings)} older finding(s); none is on an added line.")
        summary([*head, *detail, "", *(table(counts) if counts else [])])
        print(f"Shared lint: {len(new)} finding(s) on added lines ({len(findings)} in the changed files).")
        total = len(new)
    else:
        counts = Counter(f["rule"] for f in findings)
        scope = (f"{len(findings)} finding(s) across {checked} file(s) checked. "
                 "Counts only; pull requests annotate the lines they add.")
        summary([*head, scope, "", *(table(counts) if counts else [])])
        print(f"Shared lint: {len(findings)} finding(s) across {checked} file(s) checked.")
        for rule, n in counts.most_common():
            print(f"  {n:6}  {rule}")
        total = len(findings)

    output("findings_count", total)
    print(f"shared-lint-count={total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
