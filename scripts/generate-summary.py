#!/usr/bin/env python3
"""Generates GitHub Step Summary and outputs from Semgrep JSON results, with scan validation and call-site deduplication."""

import fnmatch
import json
import os
import subprocess
import sys
from typing import TypedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_safety


class Position(TypedDict, total=False):
    line: int


class Extra(TypedDict, total=False):
    message: str


class Result(TypedDict, total=False):
    check_id: str
    path: str
    start: Position
    extra: Extra


class ScanError(TypedDict, total=False):
    level: str
    type: str
    message: str


class Paths(TypedDict, total=False):
    scanned: list[str]


class ScanData(TypedDict, total=False):
    errors: list[ScanError | str]
    paths: Paths
    results: list[Result]


IN_SCOPE_EXTENSIONS = {
    ".js", ".mjs", ".cjs", ".jsx",
    ".ts", ".mts", ".cts", ".tsx",
    ".py",
    ".sh", ".bash",
    ".yml", ".yaml",
}


def _seg_match(pat_segs: list[str], path_segs: list[str]) -> bool:
    """gitignore glob: '*' and '?' stay inside one path segment; '**' spans segments."""
    if not pat_segs:
        return not path_segs
    head, rest = pat_segs[0], pat_segs[1:]
    if head == "**":
        if not rest:
            # A trailing 'a/**' matches everything under a/, never a/ itself.
            return bool(path_segs)
        return any(_seg_match(rest, path_segs[i:]) for i in range(len(path_segs) + 1))
    return bool(path_segs) and fnmatch.fnmatchcase(path_segs[0], head) and _seg_match(rest, path_segs[1:])


def _excluded(path: str, patterns: list[str]) -> bool:
    """True when any exclude pattern matches the path, following Semgrep's
    gitignore rules: a pattern with a slash at the start or in the middle
    matches only from the repository root (a leading '/' is stripped); a
    pattern with no slash, or only a trailing one, matches at any depth.
    A trailing '/' marks a directory pattern, and a pattern matching a
    directory excludes everything under it.

    Errs towards "excluded": a wrong match can only hide a crash on a scan that had
    nothing to scan, never fail a healthy one.
    """
    parts = path.split("/")
    ancestors = [parts[:i] for i in range(1, len(parts))]
    for pat in patterns:
        dir_only = pat.endswith("/")
        pat = pat.rstrip("/")
        if pat.startswith("/"):
            pat = pat[1:]
            anchored = True
        else:
            anchored = "/" in pat
        if not pat:
            continue
        pat_segs = pat.split("/")
        if not anchored:
            pat_segs = ["**"] + pat_segs
        if not dir_only and _seg_match(pat_segs, parts):
            return True
        if any(_seg_match(pat_segs, cand) for cand in ancestors):
            return True
    return False


# Precision over recall: every marker here must mean server code. Folder names like
# src/api/ (often a browser fetch layer) and file names like actions.ts (often game
# logic) are NOT markers; "use server" in the file is what identifies an action.
SERVER_PATH_MARKERS = ("/app/api/", "/pages/api/", "/server/", "/workers/", "/functions/", "/convex/")
SERVER_ROOTS = ("app/api/", "pages/api/", "convex/", "server/", "workers/", "functions/")


def _is_next_route(path: str) -> bool:
    name = os.path.basename(path)
    return name in ("route.ts", "route.js") and ("/app/" in "/" + path)


def excluded_server_files(root: str, excludes: list[str], limit: int = 10) -> list[str]:
    """Tracked files an exclude pattern hides that look like server code.

    Exclusions are for browser-only code; an API route, server action, worker or
    backend folder hidden by one is the mistake this catches (seen on the
    26 Sep rollout: a knowledge-graph src/** and a booking app's account/**).
    """
    if not excludes:
        return []
    proc = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, timeout=30, check=False,
                          env=git_safety.run_env())
    if proc.returncode != 0:
        return []
    hits: list[str] = []
    for path in proc.stdout.splitlines():
        if os.path.splitext(path)[1].lower() not in IN_SCOPE_EXTENSIONS or not _excluded(path, excludes):
            continue
        p = "/" + path
        suspicious = any(m in p for m in SERVER_PATH_MARKERS) or path.startswith(SERVER_ROOTS) or _is_next_route(path)
        if not suspicious and path.endswith((".ts", ".js", ".tsx", ".jsx", ".mjs")):
            try:
                with open(os.path.join(root, path), "r", encoding="utf-8", errors="ignore") as f:
                    head = f.read(400)
                suspicious = '"use server"' in head or "'use server'" in head
            except OSError:
                pass
        if suspicious:
            hits.append(path)
            if len(hits) >= limit:
                break
    return hits


def find_in_scope_files(root: str, base_commit: str = "", excludes: list[str] | None = None, max_check: int = 10) -> list[str]:
    """Files Semgrep should have scanned: changed files since the baseline on a
    differential scan, every tracked file otherwise, minus exclusions."""
    excludes = excludes or []
    cmd = [*git_safety.git_prefix(), "diff", "--name-only", "--diff-filter=ACMR", base_commit, "HEAD"] if base_commit else [*git_safety.git_prefix(), "ls-files"]
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=30, check=False,
                          env=git_safety.run_env())
    if proc.returncode != 0:
        # Cannot tell what should have been scanned: say so rather than guess.
        raise RuntimeError(f"{' '.join(cmd)} failed: {proc.stderr.strip()}")
    found: list[str] = []
    for line in proc.stdout.splitlines():
        if os.path.splitext(line)[1].lower() in IN_SCOPE_EXTENSIONS and not _excluded(line, excludes):
            found.append(line)
            if len(found) >= max_check:
                break
    return found


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: generate-summary.py <results.json> <is_pr> [base_commit] [repo_root]", file=sys.stderr)
        return 1

    results_file = sys.argv[1]
    is_pr = sys.argv[2].lower() in ("true", "1", "yes")
    base_commit = sys.argv[3] if len(sys.argv) > 3 else ""
    repo_root = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] else os.getcwd()
    # The job fails on these findings only when the caller opted in. The summary used to say
    # "Not blocking" either way, so a red job told the reader the findings did not matter (t44672).
    blocking = os.environ.get("ESTATE_CHECKS_FAIL_ON_FINDINGS", "").lower() == "true"

    if not os.path.exists(results_file):
        print(f"::warning::Results file '{results_file}' not found.", file=sys.stderr)
        return 1

    try:
        with open(results_file, "r", encoding="utf-8") as f:
            data: ScanData = json.load(f)
    except Exception as e:  # noqa: BLE001 - any unreadable results file must become a CI warning
        print(f"::warning::Failed to parse JSON from '{results_file}': {e}", file=sys.stderr)
        return 1

    # 1. Assert JSON has no errors at level error or fatal
    errors = data.get("errors", [])
    fatal_errors = [
        e for e in errors
        if isinstance(e, dict) and str(e.get("level", "")).lower() in ("error", "fatal")
    ]
    if fatal_errors:
        err_msgs = [f"[{e.get('type', 'Error')}] {e.get('message', e)}" for e in fatal_errors]
        print(f"::warning::Semgrep scan reported fatal error(s): {'; '.join(err_msgs)}", file=sys.stderr)
        return 1

    # 2. Assert paths.scanned is not empty while repo has files in scope
    scanned = data.get("paths", {}).get("scanned", [])
    if len(scanned) == 0:
        excludes = [p.strip() for p in os.environ.get("ESTATE_CHECKS_EXCLUDES", "").replace(",", "\n").splitlines() if p.strip()]
        try:
            in_scope = find_in_scope_files(repo_root, base_commit, excludes)
        except Exception as e:  # noqa: BLE001 - a failed file-list read must become a CI warning
            print(f"::warning::Semgrep scanned 0 files and the in-scope file list could not be read: {e}", file=sys.stderr)
            return 1
        if in_scope:
            sample = ", ".join(in_scope[:3])
            print(
                f"::warning::Semgrep scanned 0 files, but {len(in_scope)} in-scope file(s) exist in repository (e.g. {sample}). Scan may have failed or crashed silently.",
                file=sys.stderr,
            )
            return 1

    # Exclusions must never hide server code: warn, naming the files.
    all_excludes = [p.strip() for p in os.environ.get("ESTATE_CHECKS_EXCLUDE_PATHS", "").replace(",", "\n").splitlines() if p.strip()]
    for path in excluded_server_files(repo_root, all_excludes):
        print(f"::warning file={path},title=exclude-paths hides server code::This file looks server-side (API route, server action, worker or backend folder) but exclude-paths skips it. Narrow exclude-paths to browser-only code.")

    # 3. Deduplicate findings by call site (check_id, path, line)
    raw_results = data.get("results", [])
    deduped_results: list[Result] = []
    seen: set[tuple[str | None, str | None, int]] = set()
    for r in raw_results:
        check_id = r.get("check_id")
        path = r.get("path")
        start = r.get("start", {})
        line_no = start.get("line", 1)
        key = (check_id, path, line_no)
        if key not in seen:
            seen.add(key)
            deduped_results.append(r)

    # Write deduplicated results back to results_file
    data["results"] = deduped_results
    try:
        with open(results_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:  # noqa: BLE001 - a failed write must become a CI warning
        print(f"::warning::Failed to update '{results_file}' with deduplicated results: {e}", file=sys.stderr)

    count = len(deduped_results)

    # One inline annotation per finding, so it shows on the PR diff as a warning.
    for r in deduped_results:
        msg = r.get("extra", {}).get("message", "").replace("\n", " ").strip()
        rule_id = r.get("check_id", "").split(".")[-1]
        print(f"::warning file={r.get('path','')},line={r.get('start', {}).get('line', 1)},title=Unbounded outside call ({rule_id})::{msg}")

    # Set step output
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path and os.path.exists(output_path):
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"findings_count={count}\n")

    summary_lines = [
        "## Estate Checks: Unbounded Outside Calls",
        "",
    ]

    if count == 0:
        summary_lines.append(
            ":white_check_mark: **Passed:** No unbounded network or subprocess calls detected."
        )
    else:
        if is_pr:
            baseline_note = f" (relative to baseline `{base_commit[:8]}`)" if base_commit else ""
            if blocking:
                summary_lines.append(
                    f":x: **Failed:** this pull request adds **{count}** call(s) without a time limit{baseline_note}. "
                    "These findings fail the job."
                )
            else:
                summary_lines.append(
                    f":warning: **Warning:** this pull request adds **{count}** call(s) without a time limit{baseline_note}. Not blocking; please address."
                )
        elif blocking:
            summary_lines.append(
                f":x: **Failed:** Found **{count}** unbounded call(s). These findings fail the job."
            )
        else:
            summary_lines.append(
                f":warning: **Report:** Found **{count}** unbounded call(s) on default branch (non-blocking)."
            )

        summary_lines.extend(
            [
                "",
                "| Rule | Location | Description & Fix |",
                "|---|---|---|",
            ]
        )

        for r in deduped_results:
            rule_id = r.get("check_id", "").split(".")[-1]
            path = r.get("path", "")
            start = r.get("start", {})
            line_no = start.get("line", 1)
            loc = f"`{path}:{line_no}`"
            msg = r.get("extra", {}).get("message", "").replace("\n", " ").strip()
            summary_lines.append(f"| `{rule_id}` | {loc} | {msg} |")

        summary_lines.extend(
            [
                "",
                "> [!TIP]",
                "> If a call is deliberately unbounded (e.g. a long-poll with its own watchdog), suppress it with a reason:",
                "> `// nosemgrep: <rule-id> - <reason>` or `# nosemgrep: <rule-id> - <reason>`.",
            ]
        )

    summary_text = "\n".join(summary_lines) + "\n"

    step_summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary_path:
        with open(step_summary_path, "a", encoding="utf-8") as f:
            f.write(summary_text)

    return 0


if __name__ == "__main__":
    sys.exit(main())
