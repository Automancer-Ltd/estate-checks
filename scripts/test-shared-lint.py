#!/usr/bin/env python3
"""Self-tests for the shared lint check (scripts/shared-lint.py, lint/oxlint.json).

Each case builds a throwaway git repository and runs the script the way the composite
action does. The cases prove the check discriminates: a pull request is annotated only on
the lines it adds, older findings stay out of the annotations, every configured rule
loads, and a check that cannot run warns and exits 0 instead of failing the job.
Needs Node 20.19+ and npm; the pinned oxlint is installed once from lint/package-lock.json.
Run: python3 scripts/test-shared-lint.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO_ROOT, "scripts", "shared-lint.py")
LINT = os.path.join(REPO_ROOT, "lint")

BASE = "export const a = 1\nlet old = 0\nexport const b = () => old\n"
ADDED = "export const c = (v: string) => v as unknown as number\n"
CLEAN = "export const add = (x: number, y: number): number => x + y\n"


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()


class SharedLint(unittest.TestCase):
    tmp: tempfile.TemporaryDirectory[str]
    oxlint: str

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        work = os.path.join(cls.tmp.name, "install")
        os.makedirs(work)
        for name in ("package.json", "package-lock.json"):
            with open(os.path.join(LINT, name), encoding="utf-8") as src, open(os.path.join(work, name), "w", encoding="utf-8") as dst:
                dst.write(src.read())
        subprocess.run(["npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"],
                       cwd=work, check=True, timeout=180)
        cls.oxlint = os.path.join(work, "node_modules", ".bin", "oxlint")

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

    def run_check(self, root, base="", oxlint=None):
        summary = os.path.join(root, ".summary.md")
        env = {**os.environ, "GITHUB_STEP_SUMMARY": summary, "GITHUB_OUTPUT": os.path.join(root, ".output")}
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--root", root, "--lint-dir", LINT, "--work", os.path.join(root, ".install"),
             "--base", base, "--oxlint", oxlint or self.oxlint],
            cwd=root, env=env, capture_output=True, text=True, timeout=300, check=False,
        )
        with open(summary, encoding="utf-8") as handle:
            text = handle.read() if os.path.exists(summary) else ""
        return proc, text

    def test_pull_request_annotates_only_added_lines(self):
        root = self.repo({"src/x.ts": BASE, "src/clean.ts": CLEAN})
        base = git(root, "rev-parse", "HEAD")
        git(root, "checkout", "-qb", "feature")
        with open(os.path.join(root, "src/x.ts"), "a", encoding="utf-8") as out:
            out.write(ADDED)
        git(root, "commit", "-qam", "change")
        proc, summary = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
        self.assertTrue(warnings, proc.stdout)
        self.assertTrue(all("file=src/x.ts,line=4," in w for w in warnings), warnings)
        self.assertIn("anti-slop/no-chained-type-assertions", proc.stdout)
        self.assertNotIn("no-module-level-mutable-state", proc.stdout)  # line 2 predates the change
        self.assertIn("on lines this pull request adds", summary)
        self.assertIn("Warning only", summary)

    def test_full_scan_counts_without_annotating(self):
        directive = "// oxlint-disable-next-line no-console\nconsole.log(1)\n"
        root = self.repo({"src/x.ts": BASE + ADDED, "src/d.ts": directive, "README.md": "x"})
        proc, summary = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("::warning ", proc.stdout)
        self.assertIn("rat-stack-patterns/no-module-level-mutable-state", summary)
        self.assertIn("no-comments/directive-reason", summary)
        self.assertNotIn("require-readable-spacing", summary)  # retired (t42140)
        self.assertIn("shared-lint-count=", proc.stdout)

    def test_clean_change_reports_nothing(self):
        root = self.repo({"src/clean.ts": CLEAN})
        base = git(root, "rev-parse", "HEAD")
        with open(os.path.join(root, "src/more.ts"), "w", encoding="utf-8") as out:
            out.write(CLEAN)
        git(root, "add", ".")
        git(root, "commit", "-qm", "more")
        proc, _ = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("::warning ", proc.stdout)
        self.assertIn("shared-lint-count=0", proc.stdout)

    def test_ten_annotations_at_most_and_the_retired_spacing_rule_stays_quiet(self):
        root = self.repo({"src/clean.ts": CLEAN})
        base = git(root, "rev-parse", "HEAD")
        # The retired rule's broken example: statements with no blank line between them (t42140).
        lines = "".join(f"const v{i} = {i}\nexport const w{i} = v{i}\n" for i in range(12))
        lines += "".join(f"export const c{i} = (v: string) => v as unknown as number\n" for i in range(12))
        with open(os.path.join(root, "src/many.ts"), "w", encoding="utf-8") as out:
            out.write(lines)
        git(root, "add", ".")
        git(root, "commit", "-qm", "many")
        proc, summary = self.run_check(root, base)
        warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
        self.assertEqual(len(warnings), 10)
        self.assertIn("no-chained-type-assertions", warnings[0])
        self.assertNotIn("require-readable-spacing", proc.stdout + summary)
        self.assertIn("the table counts them all", summary)

    def test_preset_rules_catch_bugs_and_spare_known_patterns(self):
        schema = 'import { Schema } from "effect"\nexport const PlainText = Schema.Struct({ text: Schema.String })\nexport type PlainText = typeof PlainText.Type\n'
        root = self.repo({
            "src/eq.ts": "export const same = (a: string, b: string) => a == b\n",
            "src/focus.test.ts": "import { it } from 'vitest'\nit.only('runs alone', () => {})\n",
            "src/schema.ts": schema,  # Effect's value-and-type pair: TypeScript checks real redeclarations
            "src/env.test.ts": "/**\n * @vitest-environment jsdom\n */\nexport const a = 1\n",
        })
        proc, summary = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("eslint/eqeqeq", summary)
        self.assertIn("jest/no-focused-tests", summary)  # a left-over .only silently skips the rest of the suite
        self.assertNotIn("no-redeclare", summary)
        self.assertNotIn("check-tag-names", summary)

    def test_banned_frameworks_are_flagged_and_lookalikes_are_not(self):
        root = self.repo({
            "src/page.ts": "import Link from 'next/link'\nimport { auth } from '@clerk/nextjs'\nexport { Link, auth }\n",
            "src/db.ts": "import { createClient } from '@supabase/supabase-js'\nexport const c = createClient\n",
            "src/ok.ts": "import NextAuth from 'next-auth'\nimport { Button } from '@nextui-org/react'\nimport cors from 'nextjs-cors'\nexport { NextAuth, Button, cors }\n",
        })
        proc, summary = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("eslint/no-restricted-imports", summary)
        self.assertIn("| `eslint/no-restricted-imports` | 3 |", summary)  # next/link, @clerk/nextjs, @supabase/supabase-js; not the look-alikes

    def test_executor_apps_stay_plain_async_typescript(self):
        """Waseem's per-app caps (20 Dec 2026): no effect or xstate in an Executor app; the same imports pass elsewhere."""
        root = self.repo({
            "executor/apps/probe/index.ts": "import { Effect } from 'effect'\nimport { createMachine } from 'xstate'\nexport const a = [Effect, createMachine]\n",
            "ops/watch/executor/index.ts": "import { Schema } from 'effect/Schema'\nexport const s = Schema\n",
            "scripts/executor-app/index.ts": "import * as P from '@effect/platform'\nexport const p = P\n",
            "executor/apps/probe/ok.ts": "import { defineApp } from 'apps'\nexport const d = defineApp\n",
            "src/app.ts": "import { Effect } from 'effect'\nimport { createMachine } from 'xstate'\nexport const a = [Effect, createMachine]\n",
            "executor/apps/probe/web.ts": "import Link from 'next/link'\nexport const l = Link\n",
        })
        proc, summary = self.run_check(root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        # effect and xstate in the app (2), effect/Schema beside an app's executor/ (1), @effect/platform (1),
        # and the estate ban still holds inside an app (next/link, 1); src/app.ts and apps' own import pass.
        self.assertIn("| `eslint/no-restricted-imports` | 5 |", summary)

    def test_brought_along_files_cannot_hide_added_lines(self):
        """t44616: `.gitattributes` (`-diff`), a zero byte and ignore files hide nothing."""
        counts = []
        for name, extra, zero in [
            ("plain", {}, False),
            ("gitattributes", {".gitattributes": "*.ts -diff\n"}, False),
            ("zero-byte", {}, True),
            ("eslintignore", {".eslintignore": "*\n"}, False),
            ("oxlintignore", {".oxlintignore": "*\n"}, False),
        ]:
            with self.subTest(case=name):
                start = "export const a = 1\n" + ("// \x00\n" if zero else "")
                root = self.repo({"src/x.ts": start, **extra})
                base = git(root, "rev-parse", "HEAD")
                with open(os.path.join(root, "src/x.ts"), "a", encoding="utf-8") as out:
                    out.write(ADDED)
                git(root, "commit", "-qam", "change")
                proc, _ = self.run_check(root, base)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
                found = [l for l in proc.stdout.splitlines() if l.startswith("shared-lint-count=")]
                self.assertTrue(warnings, proc.stdout)
                self.assertEqual(found, ["shared-lint-count=3"], proc.stdout)
                counts.append(len(warnings))
        self.assertEqual(len(set(counts)), 1)

    def test_added_content_cannot_hide_added_lines(self):
        """t44663: an added line that looks like a diff header, a lone carriage return, and
        bytes that are not UTF-8 in another file (an image, a Latin-1 note) hide nothing."""
        for case, first, files in [
            ("plus-plus", b"++n\n++ n\n", {}),
            ("carriage-returns", b"// a" + b"\r" * 20 + b"\n", {}),
            ("header-after-carriage-return", b"// a\r// +++ /dev/null\n", {}),
            ("image", b"", {"logo.png": b"\x89PNG\r\n\x1a\n\x00\xff\n"}),
            ("latin-1-beside", b"", {"notes.txt": b"caf\xe9\n"}),
        ]:
            with self.subTest(case=case):
                old = "export const start = 1\n" + "".join(f"export const k{i} = {i}\n" for i in range(9))
                root = self.repo({"src/x.ts": old})
                base = git(root, "rev-parse", "HEAD")
                head, rest = old.encode().split(b"\n", 1)
                for name, data in {"src/x.ts": head + b"\n" + first + rest + ADDED.encode(), **files}.items():
                    with open(os.path.join(root, name), "wb") as out:
                        out.write(data)
                git(root, "add", ".")
                git(root, "commit", "-qm", "change")
                proc, _ = self.run_check(root, base)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                line = 11 + first.count(b"\n")
                self.assertIn(f"file=src/x.ts,line={line},title=Shared lint (warning only): anti-slop/no-chained", proc.stdout)

    def test_a_source_file_that_is_not_utf8_warns(self):
        """t44663: oxlint cannot open such a file; that is a warning naming it, never a silent zero."""
        root = self.repo({"src/x.ts": CLEAN})
        base = git(root, "rev-parse", "HEAD")
        with open(os.path.join(root, "src/x.ts"), "ab") as out:
            out.write(b"// caf\xe9\n" + ADDED.encode())
        git(root, "commit", "-qam", "change")
        proc, _ = self.run_check(root, base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stdout, "::warning title=Shared lint could not check a file::.*src/x.ts")

    def test_added_lines_in_oddly_named_files(self):
        """t44616 item 4: git C-quotes `+++` names (backslash, quote, tab, non-ASCII) and
        oxlint reports a backslash name with a slash; added lines must still match."""
        for name in ("src/we\\ird.ts", 'src/we"ird.ts', "src/we ird.ts", "src/we\tird.ts", "src/caf\u00e9.ts"):
            with self.subTest(file=name):
                root = self.repo({name: "export const a = 1\n"})
                base = git(root, "rev-parse", "HEAD")
                with open(os.path.join(root, name), "a", encoding="utf-8") as out:
                    out.write(ADDED)
                git(root, "commit", "-qam", "change")
                proc, _ = self.run_check(root, base)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                warnings = [line for line in proc.stdout.splitlines() if line.startswith("::warning ")]
                self.assertTrue(warnings, proc.stdout)
                self.assertTrue(all("no-chained-type-assertions" in w or "require-safety" in w for w in warnings), warnings)
                self.assertIn("shared-lint-count=3", proc.stdout)

    def test_every_configured_rule_loads(self):
        with open(os.path.join(LINT, "oxlint.json"), encoding="utf-8") as handle:
            configured = len(json.load(handle)["rules"])
        root = self.repo({"src/clean.ts": CLEAN})
        proc = subprocess.run(
            [self.oxlint, "-c", os.path.join(LINT, "oxlint.json"), "--disable-nested-config", "-f", "json", "src"],
            cwd=root, capture_output=True, text=True, timeout=120, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["number_of_rules"], configured)

    def test_cannot_run_warns_and_exits_zero(self):
        root = self.repo({"src/x.ts": BASE})
        proc, summary = self.run_check(root, base="0" * 40)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("::warning title=Shared lint could not run::", proc.stdout)
        self.assertIn("could not run", summary)
        proc, _ = self.run_check(root, oxlint=os.path.join(root, "missing-oxlint"))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Shared lint could not run", proc.stdout)


if __name__ == "__main__":
    unittest.main()
