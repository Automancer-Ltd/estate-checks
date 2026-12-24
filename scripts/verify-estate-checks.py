#!/usr/bin/env python3
"""Drive the action manifests against owned synthetic consumers, retaining evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = "fixture/consumer"
TREE = "1" * 40


def command(args: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    return subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True,
                          check=True, timeout=120).stdout.strip()


class ApiServer(HTTPServer):
    routes: ClassVar[dict[str, Any]] = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        server: ApiServer = self.server  # type: ignore[assignment]
        path = self.path.split("?", 1)[0].removeprefix(f"/repos/{REPO}/")
        body = server.routes.get(path)
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, format: str, *args: Any) -> None:
        pass


class GitServer(HTTPServer):
    """A loopback git smart-HTTP remote that answers only a request carrying the token,
    as a private GitHub repository does (t41533)."""

    project_root = ""
    authorization = ""


class GitHandler(BaseHTTPRequestHandler):
    def _serve(self) -> None:
        server: GitServer = self.server  # type: ignore[assignment]
        if self.headers.get("Authorization", "").lower() != server.authorization.lower():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="fixture"')
            self.end_headers()
            return
        path, _sep, query = self.path.partition("?")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        cgi_env = {"PATH": os.environ.get("PATH", ""), "GIT_PROJECT_ROOT": server.project_root,
                   "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path, "QUERY_STRING": query,
                   "REQUEST_METHOD": self.command, "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                   "CONTENT_LENGTH": str(len(body)), "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
                   "REMOTE_ADDR": "127.0.0.1"}
        proc = subprocess.run(["git", "http-backend"], input=body, env=cgi_env,
                              capture_output=True, timeout=60, check=False)
        head, _sep, payload = proc.stdout.partition(b"\r\n\r\n")
        status = 200
        headers: list[tuple[str, str]] = []
        for line in head.decode("latin-1").split("\r\n"):
            key, _sep, value = line.partition(":")
            if key.lower() == "status":
                status = int(value.split()[0])
            elif key:
                headers.append((key, value.strip()))
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _serve
    do_POST = _serve

    def log_message(self, format: str, *args: Any) -> None:
        pass


def basic(token: str) -> str:
    import base64

    return "Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()


def action(manifest: Path, work: Path, evidence: Path, env: dict[str, str],
           inputs: dict[str, str] | None = None) -> tuple[int, dict[str, str]]:
    """Execute the published shell steps; local checkout substitutes only runner checkout."""
    spec = yaml.safe_load(manifest.read_text())
    values = {f"inputs.{key}": str(value.get("default", ""))
              for key, value in spec.get("inputs", {}).items()}
    values.update({f"inputs.{key}": value for key, value in (inputs or {}).items()})
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    values.update({"github.action_path": str(manifest.parent), "github.token": "fixture",
                   "github.event.pull_request.base.sha": event.get("pull_request", {}).get("base", {}).get("sha", ""),
                   "github.event_name": env["GITHUB_EVENT_NAME"],
                   "github.event_path": env["GITHUB_EVENT_PATH"],
                   "github.repository_owner": "Automancer-Ltd",
                   "github.repository": env.get("GITHUB_REPOSITORY", REPO),
                   "github.event.repository.default_branch": "main"})

    def resolve(expression: str) -> str:
        for part in expression.strip().split(" || "):
            part = part.strip()
            value = part[1:-1] if part.startswith("'") else values.get(part, "")
            if value.startswith("${{"):
                value = expand(value)  # an input whose default is an expression
            if value:
                return value
        return ""

    def expand(text: str) -> str:
        return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda m: resolve(m[1]), text)

    def holds(condition: str) -> bool:
        """Evaluate one `left == right` or `left != right` comparison; unknown outputs are empty."""
        for operator in (" == ", " != "):
            if operator in condition:
                left, right = condition.split(operator, 1)
                equal = resolve(left) == resolve(right)
                return equal if operator == " == " else not equal
        raise ValueError(f"Unimplemented condition: {condition}")

    code = 0
    for index, step in enumerate(spec["runs"]["steps"]):
        if "if" in step and not all(holds(part.strip()) for part in step["if"].split(" && ")):
            continue
        if "uses" in step:
            if not step["uses"].startswith("actions/checkout@"):
                raise ValueError(f"Unimplemented runner step: {step['uses']}")
            command(["git", "rev-parse", "--is-inside-work-tree"], work)
            (evidence / f"{index}-checkout.log").write_text(
                "Using owned fixture checkout; hosted checkout is proved in the consumer PR.\n")
            continue
        output = evidence / f"{index}-output.txt"
        output.touch()
        step_env = {**env, "GITHUB_OUTPUT": str(output), "GITHUB_ACTION_PATH": str(manifest.parent)}
        step_env.update({key: expand(str(value)) for key, value in step.get("env", {}).items()})
        script = expand(step["run"])
        # The private baseline credential belongs only to Git preparation, even
        # when the PR has no missing commits and the token is never used.
        if "FETCH_TOKEN" in step.get("env", {}):
            assert env["GITHUB_EVENT_NAME"] == "pull_request"
            assert "fetch-base.sh" in script and "python" not in script, step["name"]
        (evidence / f"{index}-command.sh").write_text(script)
        proc = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script],
                              cwd=work, env=step_env, capture_output=True, text=True, timeout=180, check=False)
        (evidence / f"{index}-log.txt").write_text(proc.stdout + proc.stderr)
        for line in output.read_text().splitlines():
            key, value = line.split("=", 1)
            values[f"steps.{step.get('id', index)}.outputs.{key}"] = value
        if proc.returncode:
            code = proc.returncode
            break
    (evidence / "resolved.json").write_text(json.dumps(values, indent=2))
    return code, {key: expand(value["value"]) for key, value in spec["outputs"].items()}


def fixture(work: Path, files: dict[str, str]) -> str:
    work.mkdir()
    command(["git", "init", "-q"], work)
    command(["git", "config", "user.name", "Synthetic verifier"], work)
    command(["git", "config", "user.email", "fixture@example.invalid"], work)
    (work / "README.md").write_text("Synthetic consumer\n")
    command(["git", "add", "."], work)
    command(["git", "commit", "-qm", "base"], work)
    base = command(["git", "rev-parse", "HEAD"], work)
    for name, body in files.items():
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    command(["git", "add", "."], work)
    command(["git", "commit", "-qm", "fixture", "--allow-empty"], work)
    return base


def verify(evidence: Path) -> None:
    server = ApiServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    results: list[dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="estate-consumers-", dir=evidence) as tmp:
            scratch = Path(tmp)
            common = {"src/cost.ts": "export const cost = 1;\n",
                      "tests/cost.test.ts": 'import "../src/cost";\n'}
            cases: list[tuple[str, dict[str, str], str, int, dict[str, str],
                              list[dict[str, str]], str, list[str]]] = [
                ("docs", {"docs/guide.md": "Guide\n"}, "docs/guide.md", 1, {}, [], "none", []),
                ("small", common, "src/cost.ts", 1, {}, [], "core", ["tests/cost.test.ts"]),
                # t23443: a declared brace pattern must match, not silently match nothing.
                ("brace-test-globs", common, "src/cost.ts", 1,
                 {"test-globs": "tests/**/*.test.{ts,tsx}"}, [], "core", ["tests/cost.test.ts"]),
                ("unmatched-source", {"src/new.ts": "export const value = 1;\n"},
                 "src/new.ts", 1, {}, [], "standard", []),
                ("convex", {"convex/feedback.ts": "export const submit = 1;\n",
                            "tests/access.test.ts": "t.mutation(api.feedback.submit, {});\n"},
                 "convex/feedback.ts", 1, {}, [], "core", ["tests/access.test.ts"]),
                ("unmatched", {"convex/auth.ts": "export const check = 1;\n"},
                 "convex/auth.ts", 1, {}, [], "standard", []),
                ("large", common, "src/cost.ts", 51, {}, [], "standard", []),
                ("full-path", common, "src/cost.ts", 1, {"full-paths": "src/**"}, [], "standard", []),
                ("db-test", {"workers/test_cost_postgres.py": "def test_cost():\n    pass\n"},
                 "workers/test_cost_postgres.py", 1, {}, [], "standard", []),
                ("test-setup", {"vite.config.ts": 'export default { test: { setupFiles: "./src/test/setup.ts" } };\n',
                                "src/test/setup.ts": "export {};\n"},
                 "src/test/setup.ts", 1, {}, [], "standard", []),
                ("full-label", {"docs/guide.md": "Guide\n"}, "docs/guide.md", 1, {},
                 [{"name": "ci:full"}], "standard", []),
                ("agent-skill-markdown", {
                    ".agents/skills/verify-dissidium/SKILL.md": "Verify\n"},
                 ".agents/skills/verify-dissidium/SKILL.md", 80, {}, [], "standard", []),
                ("docs-include", {
                    ".agents/skills/verify-dissidium/SKILL.md": "Verify\n",
                    "scripts/other.sh": "echo ok\n"},
                 ".agents/skills/verify-dissidium/SKILL.md", 80,
                 {"docs-include": ".agents/skills/verify-dissidium/**"}, [], "none", []),
                ("docs-include-product", {"src/README.md": "Product\n"}, "src/README.md", 80,
                 {"docs-include": "**"}, [], "standard", []),
                # A document a script reads, with no test naming it, runs the full suite:
                # the quick job would run zero tests (t44824).
                ("docs-include-read", {
                    ".agents/skills/verify-dissidium/SKILL.md": "Verify\n",
                    "scripts/read.sh": "cat .agents/skills/verify-dissidium/SKILL.md\n"},
                 ".agents/skills/verify-dissidium/SKILL.md", 4,
                 {"docs-include": ".agents/skills/verify-dissidium/**"}, [], "standard", []),
            ]
            for name, files, changed, lines, inputs, labels, want, tests in cases:
                dest = evidence / name
                dest.mkdir()
                work = scratch / name
                fixture(work, files)
                event = dest / "event.json"
                event.write_text(json.dumps({"pull_request": {"number": 3, "labels": labels},
                                             "repository": {"default_branch": "main"}}))
                ApiServer.routes = {"pulls/3/files": [{"filename": changed, "additions": lines,
                                                     "deletions": 0, "status": "modified"}],
                                   f"git/commits/{TREE}": {"tree": {"sha": TREE}}}
                env = {**os.environ, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_SHA": TREE,
                       "GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY": REPO,
                       "GITHUB_API_URL": f"http://127.0.0.1:{server.server_port}",
                       "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                       "GITHUB_STEP_SUMMARY": str(dest / "summary.md")}
                code, outputs = action(ROOT / "tier/action.yml", work, dest, env, inputs)
                assert code == 0 and outputs["tier"] == want, (name, code, outputs)
                assert json.loads(outputs["direct-tests"]) == tests, (name, outputs)
                assert json.loads(outputs["touched-files"]) == [changed], (name, outputs)
                results.append({"journey": name, "outputs": outputs})

            # A caller that checked out with fetch-depth: 0 already holds the commit:
            # the tier must keep that tree, not re-check out shallow in their workspace
            # (al-ui PR #245, t23420). No checkout step runs, and a later history step
            # (git rev-parse HEAD~1, the al-ui failure) still resolves.
            dest = evidence / "caller-full-clone"
            dest.mkdir()
            work = scratch / "caller-full-clone"
            fixture(work, common)
            head = command(["git", "rev-parse", "HEAD"], work)
            event = dest / "event.json"
            event.write_text(json.dumps({"pull_request": {"number": 3, "labels": []},
                                         "repository": {"default_branch": "main"}}))
            ApiServer.routes = {"pulls/3/files": [{"filename": "src/cost.ts", "additions": 1,
                                                   "deletions": 0, "status": "modified"}],
                                f"git/commits/{head}": {"tree": {"sha": TREE}}}
            env = {**os.environ, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_SHA": head,
                   "GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY": REPO,
                   "GITHUB_API_URL": f"http://127.0.0.1:{server.server_port}",
                   "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                   "GITHUB_STEP_SUMMARY": str(dest / "summary.md")}
            code, outputs = action(ROOT / "tier/action.yml", work, dest, env)
            assert code == 0 and outputs["tier"] == "core", (code, outputs)
            assert json.loads(outputs["direct-tests"]) == ["tests/cost.test.ts"], outputs
            assert not list(dest.glob("*-checkout.log")), "the tier re-checked out a caller that already held the commit"
            assert command(["git", "rev-parse", "--is-shallow-repository"], work) == "false"
            command(["git", "rev-parse", "HEAD~1"], work)
            results.append({"journey": "caller-full-clone", "outputs": outputs})

            # The fallow-only action (fallow/action.yml): the same warn-only step the
            # root action carries, for consumers that call only tier@v1. A pull request
            # is annotated only with the repository's own .fallowrc.json; every other
            # event runs one full count. checkout is substituted like the other actions'.
            def fallow_case(name: str, files: dict[str, str], event_name: str,
                            base: str = "") -> dict[str, Any]:
                dest = evidence / name
                dest.mkdir()
                work = scratch / name
                base_sha = fixture(work, files)
                event = dest / "event.json"
                event.write_text(json.dumps({"pull_request": {"base": {"sha": base_sha}},
                                             "repository": {"default_branch": "main"}}))
                env = {**os.environ, "GITHUB_EVENT_NAME": event_name,
                       "GITHUB_EVENT_PATH": str(event), "GITHUB_WORKSPACE": str(work),
                       "RUNNER_TEMP": str(dest), "GITHUB_STEP_SUMMARY": str(dest / "summary.md"),
                       "GITHUB_REF_NAME": "main" if event_name != "pull_request" else "9/merge"}
                code, outputs = action(ROOT / "fallow/action.yml", work, dest, env,
                                       {"baseline-commit": base} if base else None)
                assert code == 0, (name, code)
                return {"journey": name, "exit": code, "outputs": outputs}

            js_repo = {"package.json": '{"name":"t","version":"1.0.0","main":"src/index.ts"}\n',
                       "src/index.ts": 'import { a } from "./a"\nexport const used = a(1)\n',
                       "src/a.ts": "export const a = (x: number) => x + 1\n",
                       "src/dead.ts": "export const dead = 1\n"}
            # A consumer's own json.py must not interfere with baseline selection
            # or the findings count in either action.
            local_json = {"json.py": "raise ImportError('consumer module')\n"}
            pr = fallow_case("fallow-pr", {**js_repo, **local_json, ".fallowrc.json": "{}\n"}, "pull_request")
            assert int(pr["outputs"]["findings-count"]) >= 1, pr["outputs"]
            no_config = fallow_case("fallow-pr-no-config", js_repo, "pull_request")
            assert no_config["outputs"]["findings-count"] == "0", no_config["outputs"]
            full = fallow_case("fallow-full", {**js_repo, ".fallowrc.json": "{}\n"}, "push")
            assert int(full["outputs"]["findings-count"]) >= 1, full["outputs"]
            results += [pr, no_config, full]

            # Release events always run everything, and need no API read (t20703); an API
            # failure on a pull request falls back to the same answer.
            for name in ("push-main", "tag", "dispatch", "api-failure"):
                dest = evidence / name
                dest.mkdir()
                work = scratch / name
                fixture(work, common)
                event = dest / "event.json"
                event.write_text(json.dumps({"ref": "refs/tags/v1.0.0" if name == "tag" else "refs/heads/main",
                    "before": "b" * 40, "after": "a" * 40, "repository": {"default_branch": "main"},
                    "pull_request": {"number": 3, "labels": []}}))
                ApiServer.routes = {}
                env = {**os.environ, "GITHUB_EVENT_NAME": "workflow_dispatch" if name == "dispatch" else
                       "pull_request" if name == "api-failure" else "push", "GITHUB_SHA": TREE,
                       "GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY": REPO,
                       "GITHUB_API_URL": f"http://127.0.0.1:{server.server_port}",
                       "GITHUB_WORKFLOW_REF": "fixture/consumer/.github/workflows/ci.yml@refs/heads/main",
                       "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                       "GITHUB_STEP_SUMMARY": str(dest / "summary.md")}
                code, outputs = action(ROOT / "tier/action.yml", work, dest, env)
                assert code == 0 and outputs["tier"] == "standard", outputs
                results.append({"journey": name, "outputs": outputs})

            def scan_case(name: str, bad: bool, strict: bool) -> dict[str, Any]:
                dest = evidence / name
                dest.mkdir()
                work = scratch / name
                files = {"server/calls.ts": 'fetch("https://example.invalid", '
                         + ('{}' if bad else '{signal: AbortSignal.timeout(1000)}') + ');\n',
                         "server/calls.py": 'import requests\nrequests.get("https://example.invalid"'
                         + (')\n' if bad else ', timeout=1)\n'),
                         "calls.sh": 'curl ' + ('' if bad else '--max-time 1 ')
                         + 'https://example.invalid\n',
                         ".github/workflows/ci.yml": ('on: push\njobs:\n  check:\n'
                         '    runs-on: ubuntu-latest\n    steps:\n'
                         '      - run: curl https://example.invalid\n' if bad else
                         'on: pull_request\nconcurrency: ci\njobs:\n  check:\n'
                         '    runs-on: ${{ fromJSON(vars.CI_RUNNER) }}\n'
                         '    timeout-minutes: 20\n    steps:\n      - run: echo ok\n')}
                if name == "warn":
                    files.update(local_json)
                if name == "unchanged-workflows":
                    # The workflow already has warnings on the base; only calls.sh changes.
                    shell = files.pop("calls.sh")
                    fixture(work, files)
                    base = command(["git", "rev-parse", "HEAD"], work)
                    (work / "calls.sh").write_text(shell)
                    command(["git", "add", "calls.sh"], work)
                    command(["git", "commit", "-qm", "shell change"], work)
                else:
                    base = fixture(work, files)
                event = dest / "event.json"
                event.write_text(json.dumps({"pull_request": {"base": {"sha": base}}}))
                env = {**os.environ, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event),
                       "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                       "GITHUB_STEP_SUMMARY": str(dest / "summary.md"),
                       "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"}
                inputs = {"fail-on-findings": str(strict).lower()}
                if name in ("unavailable", "strict-unavailable"):
                    inputs["rules-path"] = str(dest / "missing.yml")
                if "baseline" in name:
                    inputs["baseline-commit"] = "0" * 40
                if name == "excluded-server":
                    inputs["exclude-paths"] = "server/**"
                if name == "skip-workflows":
                    inputs["check-workflows"] = "false"
                code, outputs = action(ROOT / "action.yml", work, dest, env, inputs)
                logs = "\n".join(p.read_text() for p in dest.glob("*-log.txt"))
                could_not_run = "unavailable" in name or "baseline" in name
                assert (code != 0) == strict, logs
                if could_not_run:
                    assert outputs["findings-count"] == "" and "::warning" in logs, logs
                elif name == "unchanged-workflows":
                    assert outputs["workflow-warnings-count"] == "0", outputs
                    assert "::warning file=.github/workflows/" not in logs, logs
                    assert outputs["findings-count"] == "1" and "shell-curl-no-timeout" in logs, logs
                else:
                    assert int(outputs["findings-count"]) == (2 if name == "excluded-server" else 4 if bad else 0), outputs
                    if name == "warn":
                        assert int(outputs["workflow-warnings-count"]) > 0, outputs
                    elif name == "skip-workflows":
                        assert outputs["workflow-warnings-count"] == "0", outputs
                    if name == "excluded-server":
                        assert "::warning file=server/" in logs, logs
                    elif bad:
                        for rule in ("fetch-no-signal", "python-requests-no-timeout",
                                     "shell-curl-no-timeout", "workflow-curl-no-timeout"):
                            assert rule in logs, (rule, logs)
                return {"journey": name, "exit": code, "outputs": outputs}

            # Install-timeout gate (tracker t4456): an unbounded package install
            # fails the run by default; a bounded one passes; the opt-out skips.
            install_workflow = ("on: pull_request\nconcurrency: ci\njobs:\n  check:\n"
                                "    runs-on: ${{ fromJSON(vars.CI_RUNNER) }}\n    steps:\n"
                                "      - name: Install tools\n")
            bounded_step = "        timeout-minutes: 10\n"
            install_step = ("        run: |\n          set -euo pipefail\n"
                            "          pip install --quiet requests\n          npm ci\n")
            def install_case(name: str, bounded: bool, skip: bool) -> dict[str, Any]:
                dest = evidence / name
                dest.mkdir()
                work = scratch / name
                step = bounded_step + install_step if bounded else install_step
                files = {"src/cost.ts": "export const cost = 1;\n",
                         ".github/workflows/ci.yml": install_workflow + step}
                base = fixture(work, files)
                event = dest / "event.json"
                event.write_text(json.dumps({"pull_request": {"base": {"sha": base}}}))
                env = {**os.environ, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event),
                       "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                       "GITHUB_STEP_SUMMARY": str(dest / "summary.md"),
                       "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"}
                inputs = {"check-installs": "false"} if skip else {}
                code, outputs = action(ROOT / "action.yml", work, dest, env, inputs)
                logs = "\n".join(p.read_text() for p in dest.glob("*-log.txt"))
                unbounded = not bounded and not skip
                assert (code != 0) == unbounded, logs
                assert int(outputs["install-timeout-count"]) == (2 if unbounded else 0), outputs
                return {"journey": name, "exit": code, "outputs": outputs}

            # t41533: a shallow checkout that keeps no credentials (persist-credentials:
            # false) of a private repository. The action must fetch the pull request's
            # base with its own token input; with the wrong token it cannot.
            git_server = GitServer(("127.0.0.1", 0), GitHandler)
            git_thread = threading.Thread(target=git_server.serve_forever, daemon=True)
            git_thread.start()
            git_url = f"http://127.0.0.1:{git_server.server_port}"
            token = "fixture-token-t41533"
            git_server.authorization = basic(token)

            def fetch_case(name: str, right_token: bool, _unused: bool) -> dict[str, Any]:
                dest = evidence / name
                dest.mkdir()
                source = scratch / f"{name}-source"
                base = fixture(source, {"src/cost.ts": "export const cost = 1;\n"})
                remote = scratch / f"{name}-remote" / "consumer.git"
                command(["git", "clone", "-q", "--bare", str(source), str(remote)], scratch)
                command(["git", "config", "uploadpack.allowAnySHA1InWant", "true"], remote)
                command(["git", "config", "http.receivepack", "false"], remote)
                git_server.project_root = str(remote.parent)
                work = scratch / name
                header = f"http.{git_url}/.extraheader=AUTHORIZATION: {basic(token)}"
                command(["git", "-c", header, "clone", "-q", "--depth", "1",
                         f"{git_url}/consumer.git", str(work)], scratch)
                assert command(["git", "rev-parse", "--is-shallow-repository"], work) == "true"
                assert "extraheader" not in (work / ".git" / "config").read_text()
                event = dest / "event.json"
                event.write_text(json.dumps({"pull_request": {"base": {"sha": base}}}))
                env = {**os.environ, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event),
                       "GITHUB_WORKSPACE": str(work), "RUNNER_TEMP": str(dest),
                       "GITHUB_SERVER_URL": git_url, "GIT_TERMINAL_PROMPT": "0",
                       "GITHUB_STEP_SUMMARY": str(dest / "summary.md"),
                       "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"}
                inputs = {"token": token if right_token else "wrong-token",
                          "check-lint": "false", "check-fallow": "false"}
                code, outputs = action(ROOT / "action.yml", work, dest, env, inputs)
                logs = "\n".join(p.read_text() for p in dest.glob("*-log.txt"))
                assert code == 0, logs
                assert token not in logs and "extraheader" not in (work / ".git" / "config").read_text()
                # What this journey owns is the base commit arriving. A depth-1 consumer
                # still has no merge base for Semgrep's differential scan; README asks
                # for fetch-depth: 0, which needs no fetch at all.
                fetched = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], cwd=work,
                                         capture_output=True, check=False).returncode == 0
                assert fetched == right_token, logs
                return {"journey": name, "exit": code, "outputs": outputs}

            # Each scanner journey is its own consumer and Semgrep process; two at a
            # time keep CI's verdict under a billed minute on a 2-vCPU runner.
            scan_jobs: list[tuple[Callable[[str, bool, bool], dict[str, Any]], str, bool, bool]] = [
                (scan_case, "bounded", False, False), (scan_case, "warn", True, False),
                (scan_case, "strict", True, True), (scan_case, "unavailable", False, False),
                (scan_case, "strict-unavailable", False, True),
                (scan_case, "baseline-unresolvable", False, False),
                (scan_case, "strict-baseline-unresolvable", False, True),
                (scan_case, "excluded-server", True, False), (scan_case, "skip-workflows", True, False),
                (scan_case, "unchanged-workflows", True, False),
                (install_case, "install-unbounded", False, False),
                (install_case, "install-bounded", True, False),
                (install_case, "install-skip", False, True)]
            fetch_jobs = [(fetch_case, "baseline-fetch-token", True, False),
                          (fetch_case, "baseline-fetch-wrong-token", False, False)]
            def run_job(job: tuple[Callable[[str, bool, bool], dict[str, Any]], str, bool, bool]) -> dict[str, Any]:
                return job[0](job[1], job[2], job[3])

            with ThreadPoolExecutor(max_workers=2) as pool:
                results.extend(pool.map(run_job, scan_jobs))
            try:
                # One remote at a time: the server serves one project root.
                results.extend(run_job(job) for job in fetch_jobs)
            finally:
                git_server.shutdown()
                git_server.server_close()
                git_thread.join(timeout=5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive(), "Fixture API thread did not stop"
    (evidence / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    assert not list(evidence.glob("estate-consumers-*")), "Fixture checkouts survived cleanup"
    print(f"Verified {len(results)} action journeys; consumers/API cleaned; evidence: {evidence}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=False)
    assert shutil.which("semgrep"), "Launch with the skill's pinned Semgrep environment"
    expected = yaml.safe_load((ROOT / "action.yml").read_text())["inputs"]["semgrep-version"]["default"]
    actual = command(["semgrep", "--version"], ROOT)
    assert actual == expected, f"Expected Semgrep {expected}, got {actual}; use the skill launch command"
    (evidence / "doctor.json").write_text(json.dumps({
        "source_sha": command(["git", "rev-parse", "HEAD"], ROOT),
        "working_changes": command(["git", "status", "--porcelain"], ROOT),
        "semgrep": actual,
        "sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in [ROOT / "action.yml", ROOT / "tier/action.yml", ROOT / "fallow/action.yml",
                             ROOT / "tier/classify.py",
                             ROOT / "scripts/generate-summary.py", ROOT / "scripts/workflow-standards.py",
                             ROOT / "scripts/install-timeouts.py"]},
    }, indent=2) + "\n")
    verify(evidence)


if __name__ == "__main__":
    main()
