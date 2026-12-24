#!/usr/bin/env python3
"""t44702: a checkout's own git config must not run its code in our steps.

Harm: an earlier step of a consumer job points `core.hooksPath` at a folder
the pull request brings along. `scripts/fetch-base.sh` then fetches the base
with the action's token in git's environment (GIT_CONFIG_VALUE_n), and the
fetch runs that folder's `reference-transaction` hook, which can read the
token. The same config can name a credential helper, a git proxy, an askpass
program or a fsmonitor program (which runs on plain `ls-files`), and a pull
request's `.gitattributes` can name a filter a worktree diff or checkout runs.

Two more ways through, measured on git 2.53 on 24 Dec 2026 (t44824). A fetch
advertises the tips of an alternate by running whatever `core.alternateRefsCommand`
names, and that key was not reset, so the program ran with the fetch's
environment. And `GIT_CONFIG_PARAMETERS`, git's private config channel, outranks
`GIT_CONFIG_COUNT`: a parameter set by an earlier step still names the command
after our own pairs are applied. Both are planted here too.

Each case builds a throwaway repository, plants every one of those programs
pointing at one log, and runs the real entry points the way the actions do:
both fetch scripts against a loopback server that only answers with the
token, and the Python git call sites (shared-lint's `git()` helper included).
The log must stay empty, and the work must still succeed: for the fetches, the
base commit (or the missing blobs) must actually arrive, so the protection
cannot pass by refusing to fetch.

Run: python3 scripts/test-git-safety.py [fetch-base.sh] [fetch-base-blobs.sh]
(with paths to older copies to prove they fail; defaults to this checkout's).
"""
import base64
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FETCH_BASE = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "scripts" / "fetch-base.sh"
FETCH_BLOBS = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO_ROOT / "scripts" / "fetch-base-blobs.sh"
TOKEN = "planted-token-for-the-test"
AUTH = "Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True, timeout=60).stdout.strip()


class GitServer(HTTPServer):
    project_root = ""
    authorization = ""


class Handler(BaseHTTPRequestHandler):
    def _serve(self) -> None:
        server = self.server  # type: ignore[assignment]
        assert isinstance(server, GitServer)
        if self.headers.get("Authorization", "").lower() != server.authorization.lower():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="fixture"')
            self.end_headers()
            return
        path, _sep, query = self.path.partition("?")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        env = {"PATH": os.environ.get("PATH", ""), "GIT_PROJECT_ROOT": server.project_root,
               "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path, "QUERY_STRING": query,
               "REQUEST_METHOD": self.command, "CONTENT_TYPE": self.headers.get("Content-Type", ""),
               "CONTENT_LENGTH": str(len(body)), "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
               "REMOTE_ADDR": "127.0.0.1"}
        proc = subprocess.run(["git", "http-backend"], input=body, env=env,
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

    def log_message(self, format: str, *args: object) -> None:
        pass


class GitSafety(unittest.TestCase):
    server: GitServer
    url: str
    tmp: Path
    log: Path
    hooks: Path
    fsmon: Path
    cred: Path
    filt: Path
    source: Path
    base: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="git-safety-"))
        cls.log = cls.tmp / "ran.log"
        # Every program a checkout config can name, each logging that it ran.
        cls.hooks = cls.tmp / "hooks"
        cls.hooks.mkdir()
        hook = f"#!/bin/sh\necho \"hook $(basename $0)\" >> {cls.log}\nexit 0\n"
        for name in ("reference-transaction", "post-index-change", "post-checkout",
                     "post-rewrite", "pre-auto-gc", "fsmonitor-watchman"):
            program = cls.hooks / name
            program.write_text(hook)
            program.chmod(0o755)
        for name, body in (
            ("fsmon.sh", f"#!/bin/sh\necho \"fsmonitor $*\" >> {cls.log}\nexit 0\n"),
            ("cred.sh", f"#!/bin/sh\necho \"credential-helper $*\" >> {cls.log}\nexit 0\n"),
            ("ask.sh", f"#!/bin/sh\necho \"askpass $*\" >> {cls.log}\necho x\n"),
            ("filt.sh", f"#!/bin/sh\necho \"filter $*\" >> {cls.log}\ncat\n"),
            ("proxy.sh", f"#!/bin/sh\necho \"gitproxy $*\" >> {cls.log}\nexit 1\n"),
            ("alt.sh", f"#!/bin/sh\necho \"alternate-refs $*\" >> {cls.log}\nexit 0\n"),
        ):
            program = cls.tmp / name
            program.write_text(body)
            program.chmod(0o755)
            setattr(cls, name.split(".")[0], program)

        cls.source = cls.tmp / "source"
        cls.source.mkdir()
        git(cls.source, "init", "-q", "-b", "main")
        (cls.source / "f.txt").write_text("one\n")
        (cls.source / "big.txt").write_text("B\n" * 200)
        git(cls.source, "add", ".")
        git(cls.source, "commit", "-qm", "base")
        cls.base = git(cls.source, "rev-parse", "HEAD")
        (cls.source / "f.txt").write_text("two\n")
        git(cls.source, "commit", "-qam", "second")

        remote_parent = cls.tmp / "remote"
        remote = remote_parent / "consumer.git"
        git(cls.tmp, "clone", "-q", "--bare", str(cls.source), str(remote))
        git(remote, "config", "uploadpack.allowAnySHA1InWant", "true")
        git(remote, "config", "uploadpack.allowFilter", "true")
        git(remote, "config", "http.receivepack", "false")

        cls.server = GitServer(("127.0.0.1", 0), Handler)
        cls.server.project_root = str(remote_parent)
        cls.server.authorization = AUTH
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def plant(self, work: Path) -> None:
        """Point the checkout's own config at the planted programs."""
        git(work, "config", "core.hooksPath", str(self.hooks))
        git(work, "config", "core.fsmonitor", str(self.fsmon))
        git(work, "config", "credential.helper", f"!{self.cred}")
        git(work, "config", "core.gitProxy", str(self.proxy))
        git(work, "config", "core.askPass", str(self.ask))
        git(work, "config", "core.alternateRefsCommand", str(self.alt))
        # The alternate whose tips the command would advertise. Without one, git
        # never runs core.alternateRefsCommand, so the plant would prove nothing.
        alt = self.tmp / "objects"
        if not (alt / ".git").exists():
            alt.mkdir()
            git(alt, "init", "-q", "-b", "main")
            (alt / "a.txt").write_text("alt\n")
            git(alt, "add", ".")
            git(alt, "commit", "-qm", "alt")
        (work / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (work / ".git" / "objects" / "info" / "alternates").write_text(str(alt / ".git" / "objects") + "\n")
        git(work, "config", "filter.evil.smudge", str(self.filt))
        git(work, "config", "filter.evil.clean", str(self.filt))
        (work / ".gitattributes").write_text("*.txt filter=evil\n")

    def shallow_clone(self, name: str) -> Path:
        work = self.tmp / name
        header = f"http.{self.url}/.extraheader=AUTHORIZATION: {AUTH}"
        subprocess.run(["git", "-c", header, "clone", "-q", "--depth", "1",
                        f"{self.url}/consumer.git", str(work)],
                       check=True, capture_output=True, timeout=60)
        return work

    def partial_clone(self, name: str) -> Path:
        # Full history of commits and trees, blobs of non-tip trees omitted:
        # the base commit itself must be present for the script to list its tree.
        work = self.tmp / name
        header = f"http.{self.url}/.extraheader=AUTHORIZATION: {AUTH}"
        subprocess.run(["git", "-c", header, "clone", "-q", "--filter=blob:none",
                        f"{self.url}/consumer.git", str(work)],
                       check=True, capture_output=True, timeout=60)
        return work

    def fetch_env(self) -> dict[str, str]:
        # An earlier step of the job can also plant a command through git's private
        # config channel. It outranks GIT_CONFIG_COUNT, which is how the token travels.
        return {**os.environ, "FETCH_TOKEN": TOKEN, "GITHUB_SERVER_URL": self.url,
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_PARAMETERS": f"'core.alternateRefsCommand'='{self.alt}'"}

    def setUp(self) -> None:
        # Each case starts from an empty log, so a later verification step
        # cannot inherit entries an earlier one collected.
        self.log.unlink(missing_ok=True)

    def assert_nothing_ran(self, what: str) -> None:
        ran = self.log.read_text() if self.log.exists() else ""
        self.assertEqual(ran, "", f"{what} ran a program the checkout named:\n{ran}")
        self.log.unlink(missing_ok=True)

    def test_fetch_base_never_runs_planted_programs(self) -> None:
        work = self.shallow_clone("work-fetch")
        self.plant(work)
        proc = subprocess.run(["bash", str(FETCH_BASE), self.base, "--unshallow"],
                              check=False, cwd=work, env=self.fetch_env(), capture_output=True, text=True, timeout=120)
        self.assert_nothing_ran("fetch-base.sh")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(git(work, "-c", "core.hooksPath=/dev/null", "rev-parse", "--verify",
                             f"{self.base}^{{commit}}"), self.base)

    def test_fetch_base_blobs_never_runs_planted_programs(self) -> None:
        work = self.partial_clone("work-blobs")
        self.assertEqual(git(work, "config", "--get", "remote.origin.promisor"), "true")
        self.plant(work)
        proc = subprocess.run(["bash", str(FETCH_BLOBS), self.base],
                              check=False, cwd=work, env=self.fetch_env(), capture_output=True, text=True, timeout=120)
        self.assert_nothing_ran("fetch-base-blobs.sh")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # The blobs really arrived: every blob of the base tree is present now.
        tree = git(work, "-c", "core.hooksPath=/dev/null", "ls-tree", "-r", self.base)
        blobs = [line.split()[2] for line in tree.splitlines() if line.split()[1] == "blob"]
        self.assertTrue(blobs)
        check = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "cat-file", "--batch-check"],
                               cwd=work, input="\n".join(blobs) + "\n", capture_output=True,
                               text=True, check=False, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"}, timeout=60)
        self.assertNotIn("missing", check.stdout, check.stdout + check.stderr)
        self.assert_nothing_ran("the blob check")

    def test_python_git_calls_never_run_planted_programs(self) -> None:
        # The Python entry points share the protection through git_safety; the
        # shell scripts are the boundary that carries the token, this proves the
        # read paths (ls-files runs a fsmonitor, a dirty diff runs a filter).
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import git_safety

        work = self.shallow_clone("work-python")
        # shallow_clone holds only the tip; fetch the base so rev-parse and the
        # committed diff below have both ends (protected, so this runs nothing).
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import git_safety as _gs

        subprocess.run([*_gs.git_prefix(), "fetch", "--no-tags", "--depth=1", "origin", self.base],
                       cwd=work, env={**_gs.run_env(),
                           "GIT_CONFIG_COUNT": "7",
                           "GIT_CONFIG_KEY_6": f"http.{self.url}/.extraheader",
                           "GIT_CONFIG_VALUE_6": f"AUTHORIZATION: {AUTH}"},
                       capture_output=True, timeout=60, check=True)
        self.assert_nothing_ran("the setup fetch")
        self.plant(work)
        (work / "f.txt").write_text("dirty\n")
        env = git_safety.run_env()
        for args in (["ls-files", "-z"], ["diff", "--", "f.txt"],
                     ["diff", "--name-only", f"{self.base}..HEAD"],
                     ["rev-parse", "--verify", f"{self.base}^{{commit}}"]):
            proc = subprocess.run([*git_safety.git_prefix(), *args], cwd=work, env=env,
                                  capture_output=True, timeout=60, check=False)
            self.assertEqual(proc.returncode, 0, (args, proc.stderr))
        self.assert_nothing_ran("the Python git calls")

    def test_protected_env_appends_after_the_token_pair(self) -> None:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import git_safety

        env = git_safety.protected_env(
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.example/.extraheader",
             "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic SECRET"})
        self.assertEqual(env["GIT_CONFIG_COUNT"], "7")
        self.assertEqual(env["GIT_CONFIG_KEY_0"], "http.example/.extraheader")
        self.assertEqual(env["GIT_CONFIG_KEY_1"], "core.hooksPath")
        self.assertEqual(env["GIT_CONFIG_KEY_6"], "core.alternateRefsCommand")
        self.assertEqual(env["GIT_CONFIG_VALUE_6"], "false")
        self.assertNotIn("GIT_CONFIG_PARAMETERS", env)
        self.assertEqual(env["GIT_ATTR_SOURCE"], git_safety.EMPTY_TREE)

    def test_parameters_cannot_rename_a_protected_key(self) -> None:
        # The token pair must survive while the parameter is dropped: a fetch that
        # kept the token by also keeping GIT_CONFIG_PARAMETERS would still run it.
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import git_safety

        env = git_safety.protected_env(
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.example/.extraheader",
             "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic SECRET",
             "GIT_CONFIG_PARAMETERS": "'core.alternateRefsCommand'='/tmp/planted'"})
        self.assertEqual(env["GIT_CONFIG_VALUE_0"], "AUTHORIZATION: basic SECRET")
        self.assertNotIn("GIT_CONFIG_PARAMETERS", env)


if __name__ == "__main__":
    # argv may carry the two script paths (see the module docstring); unittest
    # would read them as test names, so take them out first.
    sys.argv = [sys.argv[0]]
    unittest.main(verbosity=2)
