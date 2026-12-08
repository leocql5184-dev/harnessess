import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills/harnessess"


class BehaviorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "已有 project"
        self.call(sys.executable, SKILL / "scripts/init.py", self.root)
        self.tool = self.root / "tools/verify_behavior.py"
        self.spec = self.root / "docs/product-specs/import.md"
        self.cases = [
            {"id": "dedup", "kind": "change", "expect": "a retry uses one row",
             "basis": "Requester chose to deduplicate retries", "test": "tests/accept.py",
             "command": ["python", "tests/accept.py", "retry"], "old_failure": "duplicate retry"},
            {"id": "new-job", "kind": "preserve", "expect": "distinct jobs keep their rows",
             "basis": "Existing import contract", "test": "tests/accept.py",
             "command": ["python", "tests/accept.py", "new"]},
            {"id": "layout", "kind": "preserve", "expect": "readable labels",
             "basis": "Design review", "manual": "Inspect labels at large font size", "gap": "device needed"},
        ]
        self.save()
        self.tests = self.root / "tests/accept.py"
        self.tests.parent.mkdir()
        self.app = self.root / "app.py"
        self.app.write_text("def rows(jobs):\n    return len(jobs)\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "old implementation")
        self.tests.write_text(
            "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n"
            "from app import rows\nif sys.argv[1] == 'retry':\n"
            "    assert rows(['a','a']) == 1, 'duplicate retry'\n"
            "else:\n    assert rows(['a','b']) == 2, 'lost unrelated job'\n", encoding="utf-8")
        self.app.write_text("def rows(jobs):\n    return len(set(jobs))\n", encoding="utf-8")

    def call(self, *args, code=0):
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", env=env)
        result = p.stdout + p.stderr
        self.assertEqual(p.returncode, code, result)
        return result

    def git(self, *args):
        return self.call("git", "-C", self.root, *args)

    def verify(self, *args, code=0):
        return self.call(sys.executable, self.tool, *args, code=code)

    def save(self):
        self.spec.write_text("# Import\n\n~~~harness-acceptance\n" +
                             json.dumps(self.cases) + "\n~~~\n", encoding="utf-8")

    def configure(self, stage, commands, reason=""):
        (self.root / "tools/harness-suite.json").write_text(
            json.dumps(dict(stage=stage, commands=commands, reason=reason)), encoding="utf-8")

    def test_expected_failure_preserve_and_no_worktree_mutation(self):
        if not self.tool.is_file():
            self.fail("initializer did not supply the behavior comparison command")
        old_status = self.git("status", "--porcelain")
        out = self.verify("compare", "--base", "HEAD", "dedup", "new-job")
        self.assertIn("current=0", out)
        self.assertEqual(old_status, self.git("status", "--porcelain"))
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.cases[0]["old_failure"] = "different failure"
        self.save()
        self.assertIn("unexpected comparison", self.verify("compare", "--base", "HEAD", "dedup", code=1))
        self.app.write_text("def rows(jobs):\n    return 1\n", encoding="utf-8")
        self.assertIn("lost unrelated job", self.verify("compare", "--base", "HEAD", "new-job", code=1))

    def test_suite_runs_regressions_and_reports_manual(self):
        self.assertIn("Existing import contract", self.verify("list"))
        self.verify("run", code=1)
        self.configure("active", [["python", "tests/accept.py", "new"]])
        out = self.verify("run")
        self.assertIn("MANUAL layout", out)
        self.assertEqual(out.count("RUN "), 2)
        self.app.write_text("def rows(jobs):\n    return 1\n", encoding="utf-8")
        self.assertIn("lost unrelated job", self.verify("run", code=1))
        self.configure("planning", [], "No implementation yet")
        self.verify("run", code=1)
        self.cases = self.cases[2:]
        self.save()
        self.assertIn("PLANNING", self.verify("run"))

    def test_unrelated_baseline_exception_with_assertion_source_is_not_red_evidence(self):
        self.tests.write_text(self.tests.read_text(encoding="utf-8").replace(
            "rows(['a','a'])", "rows(['a','a'], unique=True)"), encoding="utf-8")
        self.app.write_text("def rows(jobs, unique=True):\n    return len(set(jobs))\n", encoding="utf-8")
        out = self.verify("compare", "--base", "HEAD", "dedup", code=1)
        self.assertIn("TypeError", out)
        self.assertIn("unexpected comparison", out)

    def test_traceability_rejects_missing_tests_duplicates_and_incomplete_manual(self):
        self.cases[0]["test"] = "missing.py"
        self.save()
        self.assertIn("missing test", self.verify("list", code=1))
        self.cases = [self.cases[2]] * 2
        self.save()
        self.assertIn("duplicate", self.verify("list", code=1))
        self.cases.pop()
        del self.cases[0]["gap"]
        self.save()
        self.assertIn("gap", self.verify("list", code=1))

    def test_review_of_tests_and_old_contracts(self):
        self.git("add", "tests/accept.py")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "register regression")
        self.tests.write_text("import unittest\n@unittest.skip('pending')\ndef test_it(): pass\n",
                              encoding="utf-8")
        self.cases = self.cases[1:]
        self.save()
        report = self.verify("review", "--base", "HEAD", "--strict", code=2)
        for finding in ("assertion", "skip", "dedup"):
            self.assertIn(finding, report)
        self.verify("review", "--base", "HEAD")

    def test_review_of_weakened_evidence_and_removed_test(self):
        self.git("add", "tests/accept.py")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "register regression")
        self.cases[0]["old_failure"] = "Traceback"
        self.cases[1]["basis"] = "replacement decision"
        self.cases[2]["gap"] = "changed limitation"
        self.save()
        self.tests.unlink()
        report = self.verify("review", "--base", "HEAD", "--strict", code=2)
        for text in ("dedup", "new-job", "layout", "deleted test"):
            self.assertIn(text, report)
        self.verify("run", code=1)

    def test_package_in_monorepo_compares_and_reviews_its_own_paths(self):
        mono = self.root.parent / "mono"
        package = mono / "packages/prices"
        shutil.copytree(self.root, package, ignore=shutil.ignore_patterns(".git"))
        self.root = package
        self.tool = package / "tools/verify_behavior.py"
        self.spec = package / "docs/product-specs/import.md"
        self.call("git", "-C", mono, "init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "monorepo package")
        self.verify("compare", "--base", "HEAD", "new-job")
        (package / "tests/accept.py").write_text("pass\n", encoding="utf-8")
        self.cases.pop(0)
        self.save()
        report = self.verify("review", "--base", "HEAD", "--strict", code=2)
        self.assertIn("assertion", report)
        self.assertIn("dedup", report)

    @unittest.skipUnless(os.name == "posix", "checks POSIX executable mode")
    def test_executable_regression_in_baseline(self):
        test = self.root / "tests/accept.sh"
        test.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        test.chmod(0o755)
        self.cases[1].update(test="tests/accept.sh", command=["./tests/accept.sh"])
        self.save()
        self.verify("compare", "--base", "HEAD", "new-job")


if __name__ == "__main__":
    unittest.main()
