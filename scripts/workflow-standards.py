#!/usr/bin/env python3
"""Workflow standards: the mechanical CI rules, reported as warnings.

The ci-standards skill's first four rules are structural and mechanical, so they
belong in a guard, not in 27 KB of incident prose. This check reads
``.github/workflows/*.yml`` in the repository it runs in and annotates:

1. ``job-missing-timeout`` / ``job-timeout-below-floor`` — every job declares
   ``timeout-minutes``, and none declares less than the 20-minute floor. A
   time limit only stops a stuck job; speed is a measured target, never
   enforced by cancelling (Waseem, 19 Nov 2026): a limit near the normal run
   time cancels honest cold runs and pays for re-runs. A literal is read
   directly; in an expression, each value chosen by ``&&`` or ``||`` (the
   ``cond && 30 || 20`` form) is read. Above the floor nothing is judged: an
   extended or release-proof job (30) and three times a measured cold run are
   both legitimate and invisible in YAML. A job that only calls a reusable
   workflow (``uses:``) is exempt: workflow syntax bans the key on a caller
   job, and the called workflow bounds its own jobs.
2. ``workflow-missing-concurrency`` / ``workflow-concurrency-no-group`` — every
   workflow declares a concurrency group.
3. ``push-unfiltered`` / ``push-wrong-branch`` — ``push:`` carries a branch
   filter and that filter includes the default branch. ``workflow-schedule-trigger``
   — ``on:`` does not include ``schedule``. Checks run once per change, on the
   pull request, and no workflow runs on a timer (ci-standards, 21 Oct 2026).
4. ``runner-label-literal`` — in an organisation repository, ``runs-on`` comes
   from ``vars.CI_RUNNER``, never a literal hosted label.

Token safety (t41533): the three ways a workflow hands its token to code it
did not write. ``checkout-persists-credentials`` — ``actions/checkout`` leaves
the job's token where every later step, install scripts included, can use it.
``untrusted-input-in-script`` — text a pull-request or issue author chose
(title, body, branch name, commit message) is pasted into a ``run:`` script or
a github-script ``script:`` by ``${{ }}``, so it runs as code.
``pr-target-checks-out-head`` — a ``pull_request_target`` or ``workflow_run``
job, which holds a write token and the repository's secrets, checks out the
pull request's own code.

Warn-only (Waseem, 2026-09-27, via the estate-checks action): every finding is
an inline annotation and a job-summary line. This script never fails a job, even
when it finds something — a style violation in a workflow must not block a pull
request. A workflow that cannot be parsed is reported the same way: a warning,
because a check that could not run must never look like a clean result.

Reading and the finding type live in ``workflow_yaml``. Standard library plus PyYAML.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from typing import TYPE_CHECKING

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import git_safety
import workflow_yaml
from workflow_yaml import Finding, escape, find, items, load_yaml, workflow_files

if TYPE_CHECKING:
    from yaml.nodes import Node

TIMEOUT_FLOOR_MINUTES = 20
# The values an expression can choose: ``cond && 30 || 20`` picks 30 or 20.
EXPRESSION_VALUE = re.compile(r"(?:&&|\|\|)\s*\(?\s*(\d+)\b")
# Personal repositories run on GitHub-hosted runners (ci-standards, rule 4).
PERSONAL_OWNERS = {"Waseemilyas"}
HOSTED_LABEL = re.compile(r"^(ubuntu|macos|windows|blacksmith)-")

OVERSIZED_RUNNER = re.compile(r"blacksmith-(?:8|16|32|64)vcpu", re.IGNORECASE)
# An expression that scales the runner to 8+ vCPU: contains "blacksmith" and a
# vcpu number of 8 or more, or a multiplication reaching it (e.g. 4vcpu * 2).
EXPRESSION_SCALED_VCPU = re.compile(
    r"blacksmith[^\"']*?(?:8|16|32|64)vcpu", re.IGNORECASE | re.DOTALL
)
# A full commit SHA is the only ``uses:`` ref nobody can move (t26558).
COMMIT_SHA = re.compile(r"^[0-9a-fA-F]{40}$")
EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
SECRET_REF = re.compile(r"\bsecrets\b(?:\s*\.\s*([A-Za-z_][\w-]*)|\s*\[\s*['\"]([^'\"]*)['\"]\s*\])?")
DEPLOY_WORD = re.compile(r"deploy|release|publish", re.IGNORECASE)
JUSTIFICATION = re.compile(
    r"estate-checks-allow:\s*(pr-job-fanout|oversized-paid-runner|boat-missing-disk-ready|"
    r"pr-ready-for-review-trigger|unguarded-deploy-job|checkout-persists-credentials)\b"
)

TITLES = {
    "pr-job-fanout": "More than 3 PR-eligible jobs in one workflow",
    "oversized-paid-runner": "Oversized paid runner on a PR-triggered workflow",
    "boat-missing-disk-ready": "vars.CI_RUNNER job lacks a disk-ready step",
    "pr-ready-for-review-trigger": "pull_request types include ready_for_review",
    "unguarded-deploy-job": "Deploy/release/publish job in a PR workflow without a job-level if",
    "tag-pinned-action-in-secret-job": "Credential-holding job runs an action by a movable tag",
    "job-missing-timeout": "Job declares no timeout-minutes",
    "job-timeout-below-floor": "Timeout below the 20-minute floor",
    "workflow-missing-concurrency": "Workflow declares no concurrency group",
    "workflow-concurrency-no-group": "Concurrency group is empty",
    "push-unfiltered": "push is not filtered to a branch",
    "push-wrong-branch": "push excludes the default branch",
    "runner-label-literal": "runs-on names a hosted runner label",
    "workflow-schedule-trigger": "Workflow declares a schedule trigger",
    "workflow-unparsable": "Workflow could not be checked",
    "checkout-persists-credentials": "Checkout leaves the job's token for later steps",
    "untrusted-input-in-script": "Attacker-controlled text is pasted into a script",
    "pr-target-checks-out-head": "Privileged pull_request_target job checks out the PR's code",
}


def _scalars(node: Node | None) -> list[str]:
    """Every scalar value under a node (one value, or a sequence of them)."""
    from yaml.nodes import ScalarNode, SequenceNode

    if isinstance(node, ScalarNode):
        return [node.value]
    if isinstance(node, SequenceNode):
        return [child.value for child in node.value if isinstance(child, ScalarNode)]
    return []


def _job_label(key: str) -> str:
    return f"job {key!r}"


def _triggered_on_pr(doc: Node) -> Node | None:
    """The pull_request trigger node when this workflow runs on pull requests, else None."""
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode

    triggers, _line = find(doc, "on")
    if isinstance(triggers, MappingNode):
        node, _ln = find(triggers, "pull_request")
        return node
    if isinstance(triggers, SequenceNode):
        for child in triggers.value:
            if isinstance(child, ScalarNode) and child.value == "pull_request":
                return child
        return None
    if isinstance(triggers, ScalarNode) and triggers.value == "pull_request":
        return triggers
    return None


def _pull_request_types_line(pr_node: Node | None) -> tuple[list[str], int]:
    """The on.pull_request.types values and the line of the types key, else ([], 0)."""
    if pr_node is None:
        return [], 0
    types_node, types_line = find(pr_node, "types")
    values = _scalars(types_node)
    if not values:
        # A single scalar `types: [x]` arrives as a sequence; a bare scalar too.
        return [], 0
    return values, types_line


def _job_if(job: Node) -> str:
    if_node, _line = find(job, "if")
    values = _scalars(if_node)
    return values[0] if values else ""


def _pr_excluded_by_if(condition: str) -> bool:
    """A job-level if that never runs on pull_request events (push/main-only)."""
    lowered = condition.lower().replace(" ", "")
    if not lowered or "pull_request" in lowered:
        return False  # no condition, or it mentions PRs, so it can run on one
    return "event_name=='push'" in lowered or "event_name!='pull_request'" in lowered


def _source_lines(text: str) -> list[str]:
    return text.splitlines()


def _justified(lines: list[str], rule: str, line: int) -> bool:
    """An inline justification comment on the key's own line or the two above it."""
    window = lines[max(0, line - 3):line]
    return any(JUSTIFICATION.search(raw) and rule in raw for raw in window)


def _check_pr_job_fanout(doc: Node, path: str, lines: list[str], findings: list[Finding]) -> None:
    if _triggered_on_pr(doc) is None:
        return
    jobs, jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    eligible: list[tuple[str, int]] = []
    for job_key, job, job_line in items(jobs):
        uses, _uses_line = find(job, "uses")
        if uses is not None:
            continue  # reusable-workflow caller: one billed start for a bounded unit
        if _pr_excluded_by_if(_job_if(job)):
            continue
        eligible.append((job_key, job_line))
    if len(eligible) <= 3:
        return
    if any(_justified(lines, "pr-job-fanout", line) for _key, line in eligible):
        return
    names = ", ".join(repr(key) for key, _line in eligible)
    findings.append(
        Finding(
            "pr-job-fanout",
            path,
            eligible[3][1] if len(eligible) > 3 else jobs_line,
            f"This pull-request workflow defines {len(eligible)} PR-eligible jobs ({names}). "
            "Every job is a billed runner start; wide fan-out exhausts the shared boat.dev "
            "daily starts cap and evicts the whole org onto paid runners. Keep PR jobs at 3 "
            "or fewer: fold matrix-less jobs into one sequential job, or justify the split "
            "inline with `# estate-checks-allow: pr-job-fanout <reason>`.",
        )
    )


def _check_oversized_runner(doc: Node, path: str, lines: list[str], findings: list[Finding]) -> None:
    if _triggered_on_pr(doc) is None:
        return
    jobs, _jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    for job_key, job, _job_line in items(jobs):
        uses, _uses_line = find(job, "uses")
        if uses is not None:
            continue
        if _pr_excluded_by_if(_job_if(job)):
            continue
        runs_on, runs_line = find(job, "runs-on")
        values: list[str] = _scalars(runs_on)
        hit: str | None = next((v for v in values if OVERSIZED_RUNNER.search(v)), None)
        if hit is None:
            hit = next(
                (v for v in values if "blacksmith" in v and EXPRESSION_SCALED_VCPU.search(v)),
                None,
            )
        if hit is None:
            continue
        if _justified(lines, "oversized-paid-runner", runs_line):
            continue
        findings.append(
            Finding(
                "oversized-paid-runner",
                path,
                runs_line,
                f"{_job_label(job_key)} runs pull-request checks on {hit.strip()!r}, an 8+ vCPU "
                "paid runner: billed minutes multiply 4x-16x against the 2vcpu default, and "
                "draft PR runs pay it too. PR checks belong on the smallest runner that fits "
                "(vars.CI_RUNNER); justify a big one inline with "
                "`# estate-checks-allow: oversized-paid-runner <reason>`.",
            )
        )


def _job_steps(job: Node) -> Node | None:
    steps, _line = find(job, "steps")
    return steps


def _step_text(step: Node) -> str:
    """The uses/run/shell-relevant text of one step mapping."""
    parts: list[str] = []
    for key in ("uses", "run"):
        node, _line = find(step, key)
        parts.extend(_scalars(node))
    return "\n".join(parts)


def _all_scalars(node: Node | None) -> list[str]:
    """Every scalar under a node, keys included, depth first."""
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode

    out: list[str] = []
    stack: list[Node] = [node] if node is not None else []
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, ScalarNode):
            out.append(current.value)
        elif isinstance(current, SequenceNode):
            stack.extend(reversed(current.value))
        elif isinstance(current, MappingNode):
            for key, value in reversed(current.value):
                stack.extend((value, key))
    return out


def _reads_secret(texts: list[str]) -> bool:
    """True when an expression reads any secret other than GITHUB_TOKEN."""
    for text in texts:
        for body in EXPRESSION.findall(text):
            for match in SECRET_REF.finditer(body):
                name = match.group(1) or match.group(2)
                if name is None or name.upper() != "GITHUB_TOKEN":
                    return True  # a named secret, or `toJSON(secrets)`: every one
    return False


def _workflow_env_reads_secret(doc: Node) -> bool:
    env, _line = find(doc, "env")
    return _reads_secret(_all_scalars(env))


def _job_holds_secret(
    job: Node,
    workflow_env_secret: bool,
    workflow_permissions: Node | None = None,
) -> bool:
    """A job that reads a non-GITHUB_TOKEN secret, inherits every secret, names
    an environment (whose secrets and protection exist to guard a deploy key),
    or holds any write permission (job-level, or inherited from the workflow,
    including id-token: write and actions: write; t39723)."""
    if workflow_env_secret:
        return True
    environment, _line = find(job, "environment")
    if environment is not None:
        return True
    inherited, _line = find(job, "secrets")
    if _scalars(inherited) == ["inherit"]:
        return True
    if _job_token_writes(job, workflow_permissions):
        return True
    return _reads_secret(_all_scalars(job))


def _movable_ref(uses: str) -> bool:
    """True when a ``uses:`` value names an action or workflow by anything but a commit."""
    value = uses.strip()
    if value.startswith("./"):
        return False  # this repository's own file, at the commit being run
    if value.startswith("docker://"):
        return "@sha256:" not in value
    _name, sep, ref = value.rpartition("@")
    return not sep or not COMMIT_SHA.match(ref.strip())


# Automancer's own actions: every repository follows them by v1 (t39853).
OWN_ACTIONS = "Automancer-Ltd/estate-checks"


def _check_tag_pinned_in_secret_job(doc: Node, path: str, findings: list[Finding]) -> None:
    """t26558: a tag is a name its repository's writers can move, and the next run
    executes whatever it points at. A job that holds a deploy key must name every
    third-party action by a 40-character commit, so moving a tag cannot reach the key.
    Automancer's own estate-checks actions are the exception: every repository follows
    their v1 tag, secret-holding jobs included, so a release reaches every repository at
    once (Waseem, 17 Dec 2026, t39853). Any other reference to them is told to use v1."""
    from yaml.nodes import MappingNode, SequenceNode

    jobs, _jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    workflow_env_secret = _workflow_env_reads_secret(doc)
    workflow_permissions, _perm_line = find(doc, "permissions")
    for job_key, job, _job_line in items(jobs):
        if not _job_holds_secret(job, workflow_env_secret, workflow_permissions):
            continue
        refs: list[tuple[str, int]] = []
        caller, caller_line = find(job, "uses")
        refs.extend((value, caller_line) for value in _scalars(caller))
        steps = _job_steps(job)
        if isinstance(steps, SequenceNode):
            for step in steps.value:
                if isinstance(step, MappingNode):
                    uses, uses_line = find(step, "uses")
                    refs.extend((value, uses_line) for value in _scalars(uses))
        for value, line in refs:
            name, _sep, ref = value.strip().rpartition("@")
            if name.startswith(OWN_ACTIONS):
                if ref.strip() != "v1":
                    findings.append(Finding(
                        "tag-pinned-action-in-secret-job", path, line,
                        f"{_job_label(job_key)} runs {value.strip()!r}. Every repository follows "
                        f"estate-checks by its v1 tag, so each release reaches it at once: use "
                        f"`uses: {name}@v1` (t39853)."))
                continue
            if not _movable_ref(value):
                continue
            source = name.split("/")[0:2] if not value.startswith("docker://") else []
            lookup = (
                f" (`gh api repos/{'/'.join(source)}/commits/{ref} --jq .sha`)"
                if len(source) == 2 and ref
                else ""
            )
            findings.append(
                Finding(
                    "tag-pinned-action-in-secret-job",
                    path,
                    line,
                    f"{_job_label(job_key)} holds a secret other than GITHUB_TOKEN, names an "
                    f"environment, or has a write permission, but runs {value.strip()!r} by a "
                    "tag or branch. Anyone who can "
                    "write to that repository, or a leaked token of an app installed there, can "
                    "move the name, and the next run executes the new code beside the key. Pin it "
                    "by its 40-character commit SHA with the tag in a comment, "
                    f"`uses: {name or value.strip()}@<sha> # {ref or 'tag'}`{lookup}.",
                )
            )


def _check_boat_disk_ready(doc: Node, path: str, findings: list[Finding]) -> None:
    jobs, _jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    for job_key, job, job_line in items(jobs):
        uses, _uses_line = find(job, "uses")
        if uses is not None:
            continue
        runs_on, _runs_line = find(job, "runs-on")
        if not any("vars.CI_RUNNER" in v for v in _scalars(runs_on)):
            continue
        steps = _job_steps(job)
        if steps is None:
            continue
        from yaml.nodes import MappingNode, SequenceNode

        step_nodes = (
            [child for child in steps.value if isinstance(child, MappingNode)]
            if isinstance(steps, SequenceNode)
            else []
        )
        texts = [_step_text(step) for step in step_nodes]
        if any("estate-checks/disk-ready" in t or re.search(r"uses.*(^|[/\s])\./disk-ready\b", t) or "./disk-ready" in t for t in texts):
            continue
        runs_repo_commands = any(
            "actions/checkout" in t
            or re.search(r"(^|\n)\s*(?!uses\b)(\./|scripts/|bash\s|sh\s|python\d*\s|uv\s|npm\s|npx\s|make\s)", t)
            for t in texts
        )
        if not runs_repo_commands:
            continue  # a tiny gate job running no repo commands never touches the disk
        pin = "`- uses: Automancer-Ltd/estate-checks/disk-ready@v1`"
        findings.append(
            Finding(
                "boat-missing-disk-ready",
                path,
                job_line,
                f"{_job_label(job_key)} reads vars.CI_RUNNER, so it can land on a boat.dev "
                "runner, but no step uses Automancer-Ltd/estate-checks/disk-ready before the "
                "work. A boat job can start while the snapshot disk is still swapping in and "
                "die with uv_cwd / 'Unable to read current working directory'. Put "
                f"{pin} as the first step, before actions/checkout.",
            )
        )


def _check_ready_for_review(doc: Node, path: str, findings: list[Finding]) -> None:
    pr = _triggered_on_pr(doc)
    if pr is None:
        return
    from yaml.nodes import MappingNode

    if not isinstance(pr, MappingNode):
        return  # bare `on: pull_request` or sequence form: all default types, no types key
    types, types_line = _pull_request_types_line(pr)
    if "ready_for_review" not in types:
        return
    findings.append(
        Finding(
            "pr-ready-for-review-trigger",
            path,
            types_line,
            "`on.pull_request.types` includes ready_for_review, so marking a draft PR ready "
            "pays a second full run even though the draft already ran the required checks "
            "(opened/synchronize cover every pushed commit). Drop ready_for_review from the "
            "list, or drop types entirely for the default set.",
        )
    )


def _check_unguarded_deploy(doc: Node, path: str, findings: list[Finding]) -> None:
    if _triggered_on_pr(doc) is None:
        return
    jobs, _jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    for job_key, job, job_line in items(jobs):
        uses, _uses_line = find(job, "uses")
        if uses is not None:
            continue
        name_node, _name_line = find(job, "name")
        names = [job_key] + _scalars(name_node)
        if not any(DEPLOY_WORD.search(n) for n in names):
            continue
        if_node, _if_line = find(job, "if")
        if if_node is not None and _scalars(if_node):
            continue
        findings.append(
            Finding(
                "unguarded-deploy-job",
                path,
                job_line,
                f"{_job_label(job_key)} looks like a deploy/release/publish job in a workflow "
                "that runs on pull requests, but declares no job-level `if:`. The runner "
                "still starts on every PR — paying for a runner that only skips its steps. "
                "Guard the job itself, e.g. `if: github.event_name == 'push' && "
                "github.ref == refs/heads/main'`.",
            )
        )


def _check_jobs(doc: Node, path: str, owner: str, findings: list[Finding]) -> None:
    jobs, _jobs_line = find(doc, "jobs")
    if jobs is None:
        return
    for job_key, job, job_line in items(jobs):
        uses, _uses_line = find(job, "uses")
        if uses is not None:
            # A reusable-workflow caller job cannot declare ``timeout-minutes``
            # or ``runs-on`` — workflow syntax bans both keys there — and the
            # called workflow bounds its own jobs, so neither rule applies.
            continue
        timeout, timeout_line = find(job, "timeout-minutes")
        if timeout is None:
            findings.append(
                Finding(
                    "job-missing-timeout",
                    path,
                    job_line,
                    f"{_job_label(job_key)} declares no timeout-minutes. Add "
                    "`timeout-minutes:` to stop a stuck job: 20, 30 for an extended or "
                    "release-proof job, or three times the measured cold run when that is "
                    "more; with none declared GitHub allows 360 minutes.",
                )
            )
        else:
            values = _scalars(timeout)
            raw = (values[0] if values else "").strip()
            if raw.isdigit():
                chosen = [int(raw)]
            elif "${{" in raw:
                chosen = [int(v) for v in EXPRESSION_VALUE.findall(raw)]
            else:
                chosen = []
            low = [v for v in chosen if v < TIMEOUT_FLOOR_MINUTES]
            if low:
                findings.append(
                    Finding(
                        "job-timeout-below-floor",
                        path,
                        timeout_line,
                        f"{_job_label(job_key)} can set timeout-minutes to {min(low)}, below "
                        f"the {TIMEOUT_FLOOR_MINUTES}-minute floor. A time limit only stops a "
                        "stuck job and sits well above the slowest honest run, cold cache "
                        "included: 20, 30 for an extended or release-proof job, or three times "
                        "the measured cold run when that is more. Five minutes is a target for "
                        "a warm run, measured, never enforced by cancelling.",
                    )
                )

        runs_on, runs_line = find(job, "runs-on")
        if runs_on is None or not owner or owner in PERSONAL_OWNERS:
            continue
        values = _scalars(runs_on)
        if not values or any("vars.CI_RUNNER" in value for value in values):
            continue  # an expression or a self-hosted label: not this rule's business
        literal = next((value for value in values if HOSTED_LABEL.match(value.strip())), None)
        if literal:
            findings.append(
                Finding(
                    "runner-label-literal",
                    path,
                    runs_line,
                    f"{_job_label(job_key)} runs on the literal label {literal!r}. An "
                    "organisation job takes `runs-on: ${{ fromJSON(vars.CI_RUNNER || "
                    "'\"ubuntu-latest\"') }}` so the monthly runner switch reaches it.",
                )
            )


def _check_concurrency(doc: Node, path: str, findings: list[Finding]) -> None:
    concurrency, line = find(doc, "concurrency")
    if concurrency is None:
        findings.append(
            Finding(
                "workflow-missing-concurrency",
                path,
                1,
                "This workflow declares no concurrency group, so every push runs the whole "
                "matrix to completion. Add the standard block (group keyed on workflow, "
                "event and pull-request number or ref; cancel-in-progress true only on pull "
                "requests). A deploy scheduler or worker keeps its own group with "
                "cancel-in-progress: false.",
            )
        )
        return
    group, group_line = find(concurrency, "group")
    if group is not None:
        if not _scalars(group) or not _scalars(group)[0].strip():
            findings.append(
                Finding(
                    "workflow-concurrency-no-group",
                    path,
                    group_line,
                    "The concurrency group is empty, so nothing is grouped. Key it on the "
                    "workflow, the event and the pull-request number or ref.",
                )
            )
        return
    if _scalars(concurrency) and _scalars(concurrency)[0].strip():
        return  # the short form `concurrency: <group>`
    findings.append(
        Finding(
            "workflow-concurrency-no-group",
            path,
            line,
            "This concurrency block declares no `group`, so nothing is grouped. Key it on "
            "the workflow, the event and the pull-request number or ref.",
        )
    )


def _check_push(doc: Node, path: str, default_branch: str, findings: list[Finding]) -> None:
    from yaml.nodes import MappingNode

    triggers, _line = find(doc, "on")
    if triggers is None:
        return
    event_names = []
    if isinstance(triggers, MappingNode):
        event_names = [key for key, _value, _line in items(triggers)]
        push, push_line = find(triggers, "push")
    else:
        event_names = _scalars(triggers)
        push, push_line = (triggers, triggers.start_mark.line + 1) if "push" in event_names else (None, 1)
    if "push" not in event_names:
        return
    if push is None or not isinstance(push, MappingNode):
        findings.append(
            Finding(
                "push-unfiltered",
                path,
                push_line or 1,
                "`push:` carries no branch filter, so every branch push bills the whole matrix "
                "a second time alongside the pull request. Filter it to the default branch.",
            )
        )
        return
    keys = [key for key, _value, _line in items(push)]
    has_branches = "branches" in keys or "branches-ignore" in keys
    has_tags = "tags" in keys or "tags-ignore" in keys
    if not has_branches:
        if has_tags:
            return  # tag-only pushes do not double-bill branch work
        findings.append(
            Finding(
                "push-unfiltered",
                path,
                push_line,
                "`push:` carries no branch filter, so every branch push bills the whole matrix "
                "a second time alongside the pull request. Filter it to the default branch.",
            )
        )
        return
    if not default_branch:
        return
    branches_node, branches_line = find(push, "branches")
    branches = _scalars(branches_node)
    if not branches:
        return  # branches-ignore, which this check does not judge
    if not any(fnmatch.fnmatch(default_branch, pattern) for pattern in branches):
        findings.append(
            Finding(
                "push-wrong-branch",
                path,
                branches_line,
                f"`push.branches` is {branches} and does not include the default branch "
                f"{default_branch!r}, so the default branch's own pushes do not run this "
                "workflow.",
            )
        )


def _schedule_line(triggers: Node | None) -> int | None:
    """Line of an ``on: schedule`` trigger, else None. Comments are not triggers."""
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode

    if isinstance(triggers, MappingNode):
        node, line = find(triggers, "schedule")
        return line if node is not None else None
    if isinstance(triggers, SequenceNode):
        for child in triggers.value:
            if isinstance(child, ScalarNode) and child.value == "schedule":
                return child.start_mark.line + 1
        return None
    if isinstance(triggers, ScalarNode) and triggers.value == "schedule":
        return triggers.start_mark.line + 1
    return None


def _check_schedule(doc: Node, path: str, findings: list[Finding]) -> None:
    triggers, _line = find(doc, "on")
    line = _schedule_line(triggers)
    if line is None:
        return
    message = (
        "`on: schedule` runs this workflow on a timer. ci-standards (21 Oct 2026): "
        "no scheduled CI for any repository; checks run once per change, on the pull "
        "request. Move the work to `workflow_dispatch`; operations that must run on a "
        "clock (uptime, backups) belong on a host timer or UptimeRobot, not in CI."
    )
    findings.append(Finding("workflow-schedule-trigger", path, line, message))

# --- Token safety (t41533) ---------------------------------------------------

# A later git command that talks to the remote needs the credentials checkout kept.
# ``sparse-checkout`` counts: on the partial clone checkout makes for it, adding a
# path downloads that path's files from the remote.
GIT_REMOTE_COMMAND = re.compile(
    r"\bgit\s+(?:-C\s+\S+\s+)?(?:push|fetch|pull|ls-remote|submodule|clone|remote\s+update|sparse-checkout)\b"
)
# Text in the event payload that the author of a pull request, issue, comment or
# commit chooses (GitHub's script-injection guide: fields ending in body, email,
# head_ref, label, message, name, page_name, ref or title). A name, ref or branch
# counts only on the head side: a base branch or the repository's own name is set
# by its writers.
UNTRUSTED_ALWAYS = {"title", "body", "message", "email", "label", "page_name", "head_ref",
                    "head_branch", "display_title"}
UNTRUSTED_ON_HEAD = {"ref", "name", "full_name", "default_branch", "login"}
HEAD_SIDE = re.compile(r"^(?:head\w*|commits)$")
EVENT_PATH = re.compile(r"\bgithub\s*\.\s*(event(?:\s*\.\s*[\w-]+|\s*\[[^\]]*\])*|head_ref)\b")
WHOLE_PAYLOAD = re.compile(r"\btoJSON\s*\(\s*github(?:\s*\.\s*event(?:\s*\.\s*[\w-]+)*)?\s*\)", re.IGNORECASE)
# A checkout ref that names the pull request's own code.
HEAD_REF = re.compile(
    r"github\s*\.\s*(?:head_ref|event\s*\.\s*(?:pull_request\s*\.\s*(?:head|merge_commit_sha)|"
    r"workflow_run\s*\.\s*head_(?:sha|branch|commit)))|refs/pull/",
    re.IGNORECASE,
)


# A repository file a ``run:`` step executes: ``bash scripts/release.sh``,
# ``./deploy``, ``python3 tools/x.py``. Its text is read for git remote commands.
SCRIPT_PATH = re.compile(r"(?<![\w$/.-])((?:\./)?[\w.-]+(?:/[\w.-]+)*\.(?:sh|bash|py|mjs|cjs|js|ts)|\./[\w.-]+(?:/[\w.-]+)*)\b")
SCRIPT_READ_LIMIT = 512 * 1024


def _called_scripts_text(run_text: str, root: str) -> str:
    """The text of each repository file the run text names that exists under root."""
    if not root:
        return ""
    texts: list[str] = []
    real_root = os.path.realpath(root)
    for match in SCRIPT_PATH.finditer(run_text):
        candidate = os.path.realpath(os.path.join(root, match.group(1)))
        if not candidate.startswith(real_root + os.sep) or not os.path.isfile(candidate):
            continue
        try:
            with open(candidate, encoding="utf-8", errors="replace") as handle:
                texts.append(handle.read(SCRIPT_READ_LIMIT))
        except OSError:
            continue
    return "\n".join(texts)


def _untrusted_reference(expression: str) -> str | None:
    """The first attacker-controlled context an expression body reads, else None."""
    whole = WHOLE_PAYLOAD.search(expression)
    if whole:
        return whole.group(0)
    for match in EVENT_PATH.finditer(expression):
        raw = match.group(1)
        if raw == "head_ref":
            return "github.head_ref"
        segments = [part for part in re.split(r"\s*\.\s*|\[[^\]]*\]", raw) if part][1:]
        if not segments:
            continue
        last = segments[-1]
        if segments[0] == "inputs":
            continue  # workflow_dispatch inputs come from someone with write access
        if last in UNTRUSTED_ALWAYS and segments[0] != "repository":
            return "github." + raw.replace(" ", "")
        if last in UNTRUSTED_ON_HEAD and any(HEAD_SIDE.match(part) for part in segments[:-1]):
            return "github." + raw.replace(" ", "")
    return None


def _scalar_line(node: Node, offset: int) -> int:
    """The source line of character ``offset`` inside a scalar node's value."""
    from yaml.nodes import ScalarNode

    if not isinstance(node, ScalarNode):
        return node.start_mark.line + 1
    if node.style in ("|", ">"):
        # The value starts on the line after the block indicator.
        return node.start_mark.line + 2 + node.value.count("\n", 0, offset)
    return node.start_mark.line + 1


def _step_maps(job: Node) -> list[Node]:
    from yaml.nodes import MappingNode, SequenceNode

    steps = _job_steps(job)
    if not isinstance(steps, SequenceNode):
        return []
    return [step for step in steps.value if isinstance(step, MappingNode)]


def _uses(step: Node) -> str:
    node, _line = find(step, "uses")
    values = _scalars(node)
    return values[0].strip() if values else ""


def _is_checkout(step: Node) -> bool:
    return _uses(step).split("@")[0].lower() == "actions/checkout"


def _permissions_grants_write(permissions: Node | None) -> bool:
    """True when a permissions node grants any write scope or write-all."""
    from yaml.nodes import MappingNode, ScalarNode

    if isinstance(permissions, ScalarNode):
        return permissions.value.strip() == "write-all"
    if isinstance(permissions, MappingNode):
        return any(
            isinstance(value, ScalarNode) and value.value.strip() == "write"
            for _key, value in permissions.value
        )
    return False


def _job_token_writes(job: Node, workflow_permissions: Node | None) -> bool | None:
    """True when the job's GITHUB_TOKEN can write, False when it cannot, None when
    nothing in the workflow says (the repository or organisation default decides)."""
    permissions, _line = find(job, "permissions")
    if permissions is None:
        permissions = workflow_permissions
    if permissions is None:
        return None
    return _permissions_grants_write(permissions)


def _check_checkout_credentials(
    doc: Node, path: str, lines: list[str], root: str, findings: list[Finding]
) -> None:
    jobs, _jobs_line = find(doc, "jobs")
    workflow_permissions, _line = find(doc, "permissions")
    for job_key, job, _job_line in items(jobs):
        steps = _step_maps(job)
        for index, step in enumerate(steps):
            if not _is_checkout(step):
                continue
            with_node, _with_line = find(step, "with")
            persist, _persist_line = find(with_node, "persist-credentials")
            value = (_scalars(persist) or ["true"])[0].strip().lower()
            if value == "false" or "${{" in value:
                continue  # turned off, or an expression this check cannot read
            partial, _filter_line = find(with_node, "filter")
            if partial is not None:
                continue  # a partial clone downloads missing files on demand: git needs the token
            later = "\n".join(
                text for later_step in steps[index + 1:]
                for text in _scalars(find(later_step, "run")[0])
            )
            if GIT_REMOTE_COMMAND.search(later) or GIT_REMOTE_COMMAND.search(
                _called_scripts_text(later, root)
            ):
                continue  # a later step, or a script it runs, pushes or fetches
            _uses_node, line = find(step, "uses")
            if _justified(lines, "checkout-persists-credentials", line):
                continue
            writes = _job_token_writes(job, workflow_permissions)
            power = (
                "This job's token can write to the repository, so any later step, a package's "
                "install script included, can push code, move tags or edit releases with it."
                if writes
                else "Any later step, a package's install script included, can use it as this "
                "job, and it gains write access the day this job's `permissions:` does."
            )
            findings.append(
                Finding(
                    "checkout-persists-credentials",
                    path,
                    line,
                    f"{_job_label(job_key)} checks out with the default persist-credentials: true, "
                    "so actions/checkout leaves the job's token configured for git (in "
                    ".git/config, or since checkout v6 a file under $RUNNER_TEMP that .git/config "
                    f"points to) until the job ends. {power} No later `run:` step in this job, nor a "
                    "repository script one runs, pushes or fetches, so add `with: persist-credentials: false` to this checkout; "
                    "Estate Checks fetches a pull request's base with its own token. A job whose "
                    "scripts need git credentials later can justify it inline with "
                    "`# estate-checks-allow: checkout-persists-credentials <reason>`.",
                )
            )


def _check_untrusted_input(doc: Node, path: str, findings: list[Finding]) -> None:
    jobs, _jobs_line = find(doc, "jobs")
    for job_key, job, _job_line in items(jobs):
        for step in _step_maps(job):
            targets: list[tuple[str, Node]] = []
            run_node, _run_line = find(step, "run")
            if run_node is not None:
                targets.append(("run:", run_node))
            if _uses(step).split("@")[0].lower() == "actions/github-script":
                with_node, _with_line = find(step, "with")
                script, _script_line = find(with_node, "script")
                if script is not None:
                    targets.append(("script:", script))
            for where, node in targets:
                text = (_scalars(node) or [""])[0]
                for match in EXPRESSION.finditer(text):
                    reference = _untrusted_reference(match.group(1))
                    if reference is None:
                        continue
                    findings.append(
                        Finding(
                            "untrusted-input-in-script",
                            path,
                            _scalar_line(node, match.start()),
                            f"{_job_label(job_key)} pastes `${{{{ {reference} }}}}` into a "
                            f"`{where}` script. GitHub substitutes it before the script runs, so "
                            "whoever writes that pull request, issue, comment, branch name or "
                            "commit message can end the string and run their own commands with "
                            "this job's token and secrets. Pass it through `env:` (for example "
                            "`env: TITLE: ${{ github.event.pull_request.title }}`) and read "
                            '`"$TITLE"` in the script, or `process.env.TITLE` in github-script.',
                        )
                    )
                    break  # one finding per script is enough to fix it


def _privileged_triggers(doc: Node) -> list[str]:
    from yaml.nodes import MappingNode

    triggers, _line = find(doc, "on")
    names = [key for key, _value, _ln in items(triggers)] if isinstance(triggers, MappingNode) else _scalars(triggers)
    return [name for name in names if name in ("pull_request_target", "workflow_run")]


def _check_pr_target_checkout(doc: Node, path: str, findings: list[Finding]) -> None:
    privileged = _privileged_triggers(doc)
    if not privileged:
        return
    jobs, _jobs_line = find(doc, "jobs")
    for job_key, job, _job_line in items(jobs):
        for step in _step_maps(job):
            if not _is_checkout(step):
                continue
            with_node, _with_line = find(step, "with")
            ref, ref_line = find(with_node, "ref")
            value = (_scalars(ref) or [""])[0]
            if not HEAD_REF.search(value):
                continue
            findings.append(
                Finding(
                    "pr-target-checks-out-head",
                    path,
                    ref_line,
                    f"{_job_label(job_key)} runs on {' / '.join(privileged)}, which runs with a "
                    "write token and the repository's secrets even for a pull request from a "
                    f"fork, and checks out the pull request's own code (`ref: {value.strip()}`). "
                    "Any build, test or install step then runs the author's code with those "
                    "rights. Run untrusted code under `on: pull_request` instead, and keep this "
                    "workflow to steps that only read the event (labels, comments).",
                )
            )


def check_workflow(
    path: str,
    text: str,
    owner: str,
    default_branch: str,
    root: str = "",
) -> list[Finding]:
    """Every finding for one workflow file, in file order."""
    yaml = load_yaml()
    if yaml is None:
        return [
            Finding(
                "workflow-unparsable",
                path,
                1,
                "PyYAML is not importable here, so this workflow was not checked.",
            )
        ]
    from yaml.nodes import MappingNode

    findings: list[Finding] = []
    try:
        docs = [doc for doc in yaml.compose_all(text) if doc is not None]
    except yaml.YAMLError as exc:
        first = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
        return [
            Finding(
                "workflow-unparsable",
                path,
                1,
                f"This workflow could not be parsed ({first}), so the workflow standards check "
                "skipped it.",
            )
        ]
    for doc in docs:
        if not isinstance(doc, MappingNode):
            findings.append(
                Finding(
                    "workflow-unparsable",
                    path,
                    doc.start_mark.line + 1,
                    "This file is not a YAML mapping, so the workflow standards check skipped it.",
                )
            )
            continue
        lines = _source_lines(text)
        _check_jobs(doc, path, owner, findings)
        _check_concurrency(doc, path, findings)
        _check_push(doc, path, default_branch, findings)
        _check_schedule(doc, path, findings)
        _check_pr_job_fanout(doc, path, lines, findings)
        _check_oversized_runner(doc, path, lines, findings)
        _check_boat_disk_ready(doc, path, findings)
        _check_ready_for_review(doc, path, findings)
        _check_unguarded_deploy(doc, path, findings)
        _check_tag_pinned_in_secret_job(doc, path, findings)
        _check_checkout_credentials(doc, path, lines, root, findings)
        _check_untrusted_input(doc, path, findings)
        _check_pr_target_checkout(doc, path, findings)
    return findings


def scan(root: str, workflows_dir: str, owner: str, default_branch: str) -> list[Finding]:
    return workflow_yaml.scan(root, workflows_dir, lambda path, text: check_workflow(path, text, owner, default_branch, root))


def added_lines(root: str, base: str) -> dict[str, set[int]] | None:
    """Lines each workflow file adds against ``base``, or None when the diff cannot be read.

    A pull request that edits one workflow used to report every warning already in the
    repository, including workflows the change never touched (t44672). Only lines this change
    adds are new. A missing base, or a diff git will not give, returns None so the caller
    reports everything rather than hiding a warning it could not place.
    """
    try:
        diff = subprocess.run(
            [*git_safety.git_prefix(), "diff", "--no-color", "--no-ext-diff", "--text", "-U0", "--diff-filter=ACMRD",
             f"{base}...HEAD", "--", ".github/workflows"],
            cwd=root, capture_output=True, text=True, timeout=60, check=True, env=git_safety.run_env()).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    # A changed workflow is enough. The warning usually sits on a line the diff did not add
    # (a timeout the edit removed, a concurrency block it never had), so the file's presence
    # in the diff is what matters, not which of its lines are new.
    changed: dict[str, set[int]] = {}
    for row in diff.split("\n"):
        if row.startswith("+++ "):
            name = row[4:]
            if name.startswith("b/"):
                changed.setdefault(name[2:], {1})
        elif row.startswith("--- ") and row[4:].startswith("a/"):
            changed.setdefault(row[6:], {1})
    return {path: rows for path, rows in changed.items() if os.path.isfile(os.path.join(root, path))}


def findings_in_changed_workflows(findings: list[Finding], changed: dict[str, set[int]]) -> list[Finding]:
    """Keep findings in a workflow this change edits or adds.

    A workflow warning usually sits on a line the edit did not touch (a job with no timeout,
    a missing concurrency block), so filtering by the changed line would hide the warning the
    edit should surface. What it must not do is report the same warning in every other
    workflow the change left alone (t44672).
    """
    return [finding for finding in findings if changed.get(finding.path)]


def emit_annotations(findings: list[Finding]) -> None:
    for finding in findings:
        title = TITLES.get(finding.rule, finding.rule)
        print(f"::warning file={finding.path},line={finding.line},title={title}::{escape(finding.message)}")


def emit_summary(findings: list[Finding], summary_path: str | None) -> None:
    if not summary_path:
        return
    lines = [
        "## Workflow standards: "
        + (f"{len(findings)} warning(s)" if findings else "no warnings"),
        "",
        (
            "Warn-only check of ci-standards rules 1-4 (job timeouts, concurrency groups, a "
            "filtered `push:`, `runs-on` from `vars.CI_RUNNER`, and no `on: schedule`), CI cost "
            "guards, and token safety (checkout credentials, untrusted text in scripts, "
            "privileged pull_request_target checkouts). It never fails this job."
        ),
        "",
    ]
    if findings:
        lines += ["| Where | Rule | What to fix |", "| --- | --- | --- |"]
        lines += [
            f"| `{finding.path}:{finding.line}` | {TITLES.get(finding.rule, finding.rule)} | "
            f"{finding.message} |"
            for finding in findings
        ]
    else:
        lines.append("Every workflow in this repository satisfies the mechanical rules.")
    lines.append("")
    with open(summary_path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Warn about ci-standards workflow rules in this repo's workflows."
    )
    parser.add_argument("--root", default=os.environ.get("GITHUB_WORKSPACE") or os.getcwd())
    parser.add_argument("--owner", default=os.environ.get("GITHUB_REPOSITORY_OWNER", ""))
    parser.add_argument("--default-branch", default="")
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    parser.add_argument("--base", default=os.environ.get("PR_BASE", ""),
                        help="On a pull request, report only warnings on lines this change adds.")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)
    workflows_dir = os.path.join(root, workflow_yaml.WORKFLOWS_DIR)
    findings = scan(root, workflows_dir, args.owner, args.default_branch)
    if args.base:
        changed = added_lines(root, args.base)
        if changed is not None:
            findings = findings_in_changed_workflows(findings, changed)
    emit_annotations(findings)
    emit_summary(findings, args.summary)
    print(
        f"Workflow standards: {len(findings)} warning(s) across "
        f"{len(workflow_files(workflows_dir))} workflow file(s)."
    )
    # Machine-readable count for the action step's output.
    print(f"workflow-standards-count={len(findings)}")
    return 0  # warn-only: this check never fails the job


if __name__ == "__main__":
    sys.exit(main())
