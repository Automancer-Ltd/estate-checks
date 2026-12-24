#!/usr/bin/env python3
"""Self-tests for the shared fallow check (scripts/shared-fallow.py, fallow/base.json).

Each case builds a throwaway git repository and runs the script the way the composite action
does. They prove the check discriminates: a pull request is annotated only when the repository
has its own .fallowrc.json and only for what the change introduces, a full run counts findings
and keeps the JSON, the estate base config applies under the repository's own, and a check that
cannot run warns and exits 0. Needs Node 22+ and npm; the pinned fallow is installed once from
fallow/package-lock.json.
Run: python3 scripts/test-shared-fallow.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO_ROOT, "scripts", "shared-fallow.py")
FALLOW = os.path.join(REPO_ROOT, "fallow")
FETCH_BLOBS = os.path.join(REPO_ROOT, "scripts", "fetch-base-blobs.sh")

PACKAGE = '{"name":"t","version":"1.0.0","main":"src/index.ts"}\n'
INDEX = 'import { a } from "./a"\nexport const used = a(1)\n'
A = "export const a = (x: number) => x + 1\n"


def busy(name, branches):
    body = "".join(f"  if (x === {i}) {{ y += {i} }} else {{ y -= {i} }}\n" for i in range(branches))
    return f"export function {name}(x: number) {{\n  let y = 0\n{body}  return y\n}}\n"


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()


class SharedFallow(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    fallow: str

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        work = os.path.join(cls.tmp.name, "install")
        os.makedirs(work)
        for name in ("package.json", "package-lock.json"):
            with open(os.path.join(FALLOW, name), encoding="utf-8") as src, open(os.path.join(work, name), "w", encoding="utf-8") as dst:
                dst.write(src.read())
        subprocess.run(["npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"],
                       cwd=work, check=True, timeout=180)
        cls.fallow = os.path.join(work, "node_modules", ".bin", "fallow")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def repo(self, files):
        root = tempfile.mkdtemp(dir=self.tmp.name)
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
            with open(os.path.join(root, name), "w", encoding="utf-8") as out:
                out.write(text)
        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "commit", "-qm", "base")
        return root

    def run_check(self, root, base="", save=None, fallow=None):
        summary = os.path.join(root, ".summary.md")
        env = {**os.environ, "GITHUB_STEP_SUMMARY": summary, "GITHUB_OUTPUT": os.path.join(root, ".output")}
        cmd = [sys.executable, SCRIPT, "--root", root, "--fallow-dir", FALLOW, "--work", os.path.join(root, ".fallow-work"),
               "--base", base, "--fallow", fallow or self.fallow]
        if save:
            cmd += ["--save", save]
        proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=300, check=False)
        text = ""
        if os.path.exists(summary):
            with open(summary, encoding="utf-8") as handle:
                text = handle.read()
        return proc, text

    def change(self, root, files):
        git(root, "checkout", "-qb", "feature")
        for name, text in files.items():
            with open(os.path.join(root, name), "w", encoding="utf-8") as out:
                out.write(text)
        git(root, "add", ".")
        git(root, "commit", "-qm", "change")

    def test_pull_request_annotates_only_what_it_introduces(self):
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A + "export const old = 1\n",
                          ".fallowrc.json": "{}\n"})
        base = git(root, "rev-parse", "HEAD")
        self.change(root, {"src/dead.ts": "export const dead = 1\n"})
        proc, summary = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
        self.assertEqual(len(warnings), 1, proc.stdout)
        self.assertIn("file=src/dead.ts,line=1,", warnings[0])
        self.assertNotIn("old", proc.stdout)  # the unused export predates the change
        self.assertIn("1 finding(s) this pull request introduces", summary)
        self.assertIn("Warning only", summary)

    def test_pull_request_without_own_config_gets_nothing(self):
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A})
        base = git(root, "rev-parse", "HEAD")
        self.change(root, {"src/dead.ts": "export const dead = 1\n"})
        proc, summary = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("::warning ", proc.stdout)
        self.assertIn("no .fallowrc.json", proc.stdout)
        self.assertEqual(summary, "")

    def test_full_run_counts_and_keeps_the_json(self):
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A, "src/dead.ts": "export const d = 1\n"})
        save = os.path.join(root, "saved")
        proc, summary = self.run_check(root, save=save)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("::warning ", proc.stdout)
        self.assertIn("| `unused_files` | 1 |", summary)
        with open(os.path.join(save, "fallow-report.json"), encoding="utf-8") as report:
            self.assertIn("check", json.load(report))
        with open(os.path.join(root, ".output"), encoding="utf-8") as out:
            self.assertIn(f"report_dir={save}", out.read())

    def test_estate_base_applies_under_the_repository_config(self):
        files = {"package.json": PACKAGE, "src/index.ts": 'import { f } from "./busy"\nexport const x = f(1)\n',
                 "src/busy.ts": busy("f", 12)}  # cyclomatic 13: under the estate's 30
        root = self.repo(files)
        proc, summary = self.run_check(root)
        self.assertNotIn("| `complexity` |", summary)
        strict = self.repo({**files, ".fallowrc.json": '{"health":{"maxCyclomatic":5}}\n'})
        proc, summary = self.run_check(strict)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("| `complexity` | 1 |", summary)

    def test_cache_stays_outside_the_checkout_and_a_forged_one_is_not_believed(self):
        """t44616: no `.fallow/` is left behind, and one brought along is untouched."""
        import hashlib

        def checkout(root):
            seen = []
            for dirpath, dirnames, filenames in os.walk(root):
                if ".git" in dirpath.split(os.sep) or ".fallow-work" in dirpath.split(os.sep):
                    continue
                dirnames[:] = [d for d in dirnames if d not in (".git", ".fallow-work")]
                for name in sorted(filenames):
                    if name in (".summary.md", ".output"):
                        continue
                    path = os.path.join(dirpath, name)
                    with open(path, "rb") as handle:
                        seen.append((os.path.relpath(path, root), hashlib.sha256(handle.read()).hexdigest()))
            return seen

        # Plain run: the checkout is unchanged and no `.fallow/` appears.
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A, ".fallowrc.json": "{}\n"})
        base = git(root, "rev-parse", "HEAD")
        self.change(root, {"src/dead.ts": "export const dead = 1\n"})
        before = checkout(root)
        proc, summary = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("1 finding(s) this pull request introduces", summary)
        self.assertEqual(checkout(root), before)
        self.assertFalse(os.path.exists(os.path.join(root, ".fallow")))
        # The cache really was written, under the work folder.
        self.assertTrue(os.path.exists(os.path.join(root, ".fallow-work", "cache", "cache.bin")))

        # Forged cache brought along by the pull request: same findings, nothing touched,
        # and a `cache.dir` in the repository config does not pull it back in.
        forged = {".fallow/cache.bin": "forged", ".fallow/graph-cache.bin": "forged",
                  ".fallowrc.json": '{"cache":{"dir":".fallow"}}\n'}
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A, **forged})
        base = git(root, "rev-parse", "HEAD")
        self.change(root, {"src/dead.ts": "export const dead = 1\n"})
        before = checkout(root)
        proc, summary = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
        self.assertEqual(len(warnings), 1, proc.stdout)
        self.assertIn("file=src/dead.ts,line=1,", warnings[0])
        self.assertEqual(checkout(root), before)
        # `git status --porcelain --ignored`: no new ignored entry appears in the checkout.
        status = subprocess.run(["git", "status", "--porcelain", "--ignored"], cwd=root,
                                capture_output=True, text=True, check=True).stdout
        new = [l for l in status.splitlines() if l.startswith("!!") and ".fallow-work" not in l
               and ".summary" not in l and ".output" not in l]
        self.assertEqual(new, [], status)

        # Full run likewise leaves the checkout clean.
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A,
                          "src/dead.ts": "export const d = 1\n"})
        before = checkout(root)
        proc, _ = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(checkout(root), before)
        self.assertFalse(os.path.exists(os.path.join(root, ".fallow")))

    def test_no_package_json_skips_cleanly(self):
        root = self.repo({"main.py": "print(1)\n"})
        proc, summary = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("no package.json", proc.stdout)
        self.assertEqual(summary, "")

    def test_partial_clone_base_is_fetched_in_one_request(self):
        # actions/checkout makes a sparse checkout a partial clone. Fetched lazily, the base tree's
        # omitted blobs held every automancer-auto audit until its time limit (t41677).
        notes = {f"plans/note-{i}.md": f"note {i}\n" for i in range(40)}
        origin = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, "src/a.ts": A,
                            ".fallowrc.json": "{}\n", **notes})
        git(origin, "config", "uploadpack.allowFilter", "true")
        git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
        base = git(origin, "rev-parse", "HEAD")
        self.change(origin, {"src/dead.ts": "export const dead = 1\n"})
        clone = os.path.join(self.tmp.name, "partial")
        git(self.tmp.name, "clone", "-q", "--filter=blob:none", "--no-checkout", f"file://{origin}", clone)
        git(clone, "sparse-checkout", "set", "--no-cone", "/*", "!/plans/*")
        git(clone, "checkout", "-q", "--detach", "origin/feature")

        # Without the prefetch the audit cannot build the base, and says so at once.
        proc, _ = self.run_check(clone, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("::warning title=Fallow could not run::", proc.stdout)
        self.assertIn("partial clone", proc.stdout)

        fetched = subprocess.run(["bash", FETCH_BLOBS, base], cwd=clone, capture_output=True, text=True,
                                 timeout=60, check=False, env={k: v for k, v in os.environ.items() if k != "FETCH_TOKEN"})
        self.assertEqual(fetched.returncode, 0, fetched.stdout + fetched.stderr)
        self.assertIn("Fetched the 40 blob(s)", fetched.stdout)
        proc, summary = self.run_check(clone, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
        self.assertEqual(len(warnings), 1, proc.stdout)
        self.assertIn("file=src/dead.ts,line=1,", warnings[0])
        self.assertIn("1 finding(s) this pull request introduces", summary)

    def test_a_check_that_cannot_run_warns_and_exits_zero(self):
        root = self.repo({"package.json": PACKAGE, "src/index.ts": INDEX, ".fallowrc.json": "{}\n"})
        proc, summary = self.run_check(root, base="0" * 40)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("::warning title=Fallow could not run::", proc.stdout)
        self.assertIn("fetch-depth: 0", proc.stdout)
        self.assertIn("could not run", summary)
        broken = os.path.join(root, "broken-fallow")
        with open(broken, "w", encoding="utf-8") as out:
            out.write("#!/bin/sh\nexit 2\n")
        os.chmod(broken, 0o755)
        proc, _ = self.run_check(root, fallow=broken)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("fallow exited 2", proc.stdout)


if __name__ == "__main__":
    unittest.main()
