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
        # Historical comparison copies this fixture into releases predating checkout_directory.
        sys.path.insert(0, str(SKILL / "assets/project/tools"))
        try:
            from verify_behavior import checkout_directory
        except ImportError:
            checkout_directory = tempfile.TemporaryDirectory
        finally:
            sys.path.pop(0)
        context = checkout_directory(prefix="behavior-")
        self.root = Path(context.__enter__()) / "已有 project"
        self.addCleanup(context.__exit__, None, None, None)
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
            "from app import rows\nprint(sys.argv[1], rows(['a','a'] if sys.argv[1]=='retry' else ['a','b']))\nif sys.argv[1] == 'retry':\n"
            "    assert rows(['a','a']) == 1, 'duplicate retry'\n"
            "else:\n    assert rows(['a','b']) == 2, 'lost unrelated job'\n", encoding="utf-8")
        self.app.write_text("def rows(jobs):\n    return len(set(jobs))\n", encoding="utf-8")

    def call(self, *args, code=0):
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        # Fixture repositories use their own --event-file, never the parent workflow event.
        env.pop("GITHUB_EVENT_PATH", None)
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

    def receipt(self, **fields):
        self.record = "docs/exec-plans/changes/retry.json"
        path = self.root / self.record
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(work_item="test/import#17", type="bugfix", change=["dedup"], preserve=["new-job"])
        data.update(fields)
        data["evidence"] = {key: {"surface": "cli"} for key in data["change"] or data["preserve"]}
        if "layout" in data["evidence"] and "manual_evidence" in data:
            data["evidence"]["layout"]["before_gap"] = "No earlier terminal measurement"
        path.write_text(json.dumps(data), encoding="utf-8")

    def delivery(self, *args, code=0):
        tool = self.root / "tools/check_delivery.py"
        if not tool.is_file():
            self.fail("initializer did not supply the delivery check")
        return self.call(sys.executable, tool, *args, code=code)

    def test_test_only_changes_cannot_bypass_review(self):
        old = self.root / "tests/test_old.py"
        old.write_text("assert 1 == 1\n", encoding="utf8")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        for body in ("print('removed')\n", "assert 1 == 1\n@unittest.skip('later')\n"):
            old.write_text(body, encoding="utf8")
            self.assertIn("independent implementation review", self.delivery("ci", "--base", "HEAD", code=1))
        old.unlink()
        self.assertIn("independent implementation review", self.delivery("ci", "--base", "HEAD", code=1))

    def test_review_tiers_and_test_protection(self):
        self.receipt(size="small")
        result = self.delivery("verify", self.record, "--base", "HEAD")
        self.assertIn("Independent reviews: 0", result)
        self.assertIn("baseline(", result)
        for fields in (dict(size="bogus"), dict(size="small", alignment=True),
                       dict(size="medium", risks=["external"]), dict(size="small", risks=["permissions"])):
            self.receipt(**fields)
            self.assertIn("size", self.delivery("plan", self.record, code=1))
        for stale in (dict(confirmation={"quote": "old"}), dict(reviews={"plan": {"scope": "old"}})):
            self.receipt(size="small", **stale)
            self.assertIn("size", self.delivery("plan", self.record, code=1))
            self.receipt(**stale)
            self.assertIn("source-backed decisions", self.delivery("plan", self.record, code=1))
        for size in ("medium", "large"):
            self.receipt(size=size)
            self.assertIn("source-backed decisions", self.delivery("plan", self.record, code=1))
        self.receipt(size="small", implementer="Developer")
        removed = self.root / "tests/test_prior.py"
        removed.write_text("assert True\n", encoding="utf8")
        self.git("add", "tests/test_prior.py")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "prior test")
        removed.unlink()
        pending = self.delivery("verify", self.record, "--base", "HEAD", code=1)
        self.assertIn("pending independent implementation review", pending)
        tree = pending.split("Implementation ID: ")[1].splitlines()[0]
        scope = pending.split("Scope ID: ")[1].splitlines()[0]
        self.receipt(size="small", implementer="Developer", reviews={"implementation": dict(
            by="QA", reference="Review of test removal", scope=scope, implementation=tree,
            observed="Checked replacement assertions for the removed test", verdict="pass")})
        self.assertIn("Reviewed implementation", self.delivery("verify", self.record, "--base", "HEAD"))
        print("Small changes kept regression checks and test removal required independent review")

    def test_delivery_requires_real_old_and_current_results_for_linked_bug(self):
        self.configure("active", [["python", "tests/accept.py", "new"]])
        self.verify("run")  # The existing suite is green with no record for this specific bug.
        if not (self.root / "tools/check_delivery.py").exists():
            self.fail("bugfix with no linked regression passed delivery")
        self.assertIn("matching delivery", self.delivery("ci", "--require", "bugfix", "--base", "HEAD", code=1))
        self.receipt()
        self.assertIn("baseline(", self.delivery("ci", "--require", "bugfix", "--base", "HEAD"))
        self.receipt(change=[])
        self.assertIn("change for a bugfix", self.delivery("verify", self.record, "--base", "HEAD", code=1))
        self.receipt(change=["absent"])
        self.assertIn("unknown acceptance", self.delivery("verify", self.record, "--base", "HEAD", code=1))
        # An already registered preserve case can serve as this repair's change case.
        self.cases[0]["kind"] = "preserve"
        del self.cases[0]["old_failure"]
        self.save()
        self.receipt(old_failure={"dedup": "duplicate retry"})
        self.delivery("verify", self.record, "--base", "HEAD")
        self.receipt(old_failure={"dedup": "other error"})
        self.assertIn("unexpected comparison", self.delivery("verify", self.record, "--base", "HEAD", code=1))
        self.tests.unlink()
        self.assertIn("missing test", self.delivery("verify", self.record, "--base", "HEAD", code=1))
        print("Delivery rejected missing or unrelated bug evidence")

    def test_manual_evidence_and_missing_baseline_remain_visible(self):
        self.cases[2].update(expect="The terminal reports its current column count", manual="Read width from the current console")
        self.save()
        self.receipt(change=["layout"], preserve=[])
        self.assertIn("exact quote", self.delivery("verify", self.record, code=1))
        evidence = self.root / "device.md"
        evidence.write_text("The fixture observer read the current console width.\n", encoding="utf-8")
        self.receipt(change=["layout"], preserve=[], manual_evidence={"layout": {
            "file": "device.md", "quote": evidence.read_text(encoding="utf-8").strip()}})
        self.assertIn("attach a reviewed original", self.delivery("verify", self.record, code=1))
        from hashlib import sha256
        raw = self.root / "device.log"
        measured = self.call(sys.executable, "-c", "import shutil; print(shutil.get_terminal_size().columns)")
        raw.write_text(measured, encoding="utf-8")
        digest = sha256(raw.read_bytes()).hexdigest()
        self.receipt(change=["layout"], preserve=[], implementer="fixture",
                     manual_evidence={"layout":{"file":"device.md","quote":evidence.read_text().strip()}},
                     acceptance_artifacts={"layout":[dict(file="device.log",kind="state-readback",source="terminal fixture",
                     entry="Read width from the current console",action="Read terminal width",observed=measured.strip(),object_id="console",
                     sha256=digest,review=dict(by="fixture observer",digest=digest,observed="Width returned by console"))]})
        out = self.delivery("verify", self.record)
        self.assertIn("MANUAL ONLY", out)
        self.assertIn("device needed", out)
        self.receipt()
        self.assertIn("baseline_gap", self.delivery("verify", self.record, code=1))
        self.receipt(baseline_gap="The pre-import source tree was lost.")
        self.assertIn("CURRENT ONLY", self.delivery("verify", self.record))
        self.app.write_text("def rows(jobs):\n    return 0\n", encoding="utf-8")
        self.assertIn("current command failed", self.delivery("verify", self.record, code=1))

    def test_high_impact_scope_requires_human_source_and_reconfirmation_on_changes(self):
        source = self.root / "brief.md"
        source.write_text("Keep separate jobs. Collapse only retries.\n", encoding="utf-8")
        decisions = [{"file": "brief.md", "quote": "Keep separate jobs. Collapse only retries.",
                      "decision": "Use job identity.", "covers": ["dedup", "new-job"]}]
        self.receipt(risks=["public-api"], decisions=decisions)
        self.tests.unlink()  # Before implementation the planned test does not need to exist yet.
        preview = self.delivery("preview", self.record)
        for expected in ("change dedup", "preserve new-job", "observe:", decisions[0]["quote"]):
            self.assertIn(expected, preview)
        stamp = preview.split("Scope ID: ")[1].splitlines()[0]
        self.assertIn("human confirmation", self.delivery("plan", self.record, code=1))
        confirmation = {"file": "brief.md", "quote": "确认 " + stamp, "by": "Owner", "reference": "Issue 17 comment 2"}
        review = {"implementer": "Fixture developer",
                  "reviews": {"plan": {"by": "Fixture evaluator", "reference": "Fixture review 17",
                                       "scope": stamp, "verdict": "pass",
                                       "observed": "Retry and separate job have different expectations."}}}
        self.receipt(risks=["public-api"], decisions=decisions, confirmation=confirmation, **review)
        self.assertIn("cited line", self.delivery("plan", self.record, code=1))
        with source.open("a", encoding="utf-8") as stream:
            stream.write(confirmation["quote"] + "\n")
        self.assertIn("Confirmed: Owner", self.delivery("plan", self.record))
        confirmation["quote"] = "同意按清单实施"
        self.receipt(risks=["public-api"], decisions=decisions, confirmation=confirmation, **review)
        with source.open("a", encoding="utf-8") as stream:
            stream.write("Scope ID: " + stamp + "\n" + confirmation["quote"] + "\n")
        self.assertIn("Confirmed: Owner", self.delivery("plan", self.record))
        self.cases[0]["old_failure"] = "more specific diagnostic collected during reproduction"
        self.save()
        self.assertIn("Confirmed: Owner", self.delivery("plan", self.record))
        self.cases[1]["entry"] = dict(via="Import CLI", command=["import-app", "list"], output_line="2 jobs")
        self.save()
        self.assertIn("Import CLI", self.delivery("preview", self.record))
        self.assertIn("current scope", self.delivery("plan", self.record, code=1))
        del self.cases[1]["entry"]
        self.cases[1]["expect"] = "merge distinct jobs too"
        self.save()
        self.assertIn("current scope", self.delivery("plan", self.record, code=1))
        decisions[0]["covers"] = ["dedup"]
        self.receipt(risks=["public-api"], decisions=decisions, confirmation=confirmation)
        self.assertIn("decision source", self.delivery("preview", self.record, code=1))
        print("Planning rejected confirmation after the protected scope changed")

    def test_pull_request_and_each_linked_issue_match_their_own_delivery(self):
        self.receipt()
        event = {"repository": {"full_name": "test/import"}, "pull_request": {
            "number": 21, "body": "", "base": {"sha": self.git("rev-parse", "HEAD").strip()},
            "labels": [{"name": "bugfix"}]}}
        payload = self.root / "event.json"
        payload.write_text(json.dumps(event), encoding="utf-8")
        self.assertIn("matching delivery", self.delivery("ci", "--event-file", payload, code=1))
        issue = {"number": 17, "repository": {"nameWithOwner": "test/import"},
                 "labels": {"totalCount": 1, "nodes": [{"name": "BugFix"}]}}
        refs = {"nodes": [issue]}
        pages = [{"data": {"repository": {"pullRequest": {"closingIssuesReferences": refs}}}}]
        issues = self.root / "issues.json"
        issues.write_text(json.dumps(pages), encoding="utf-8")
        self.delivery("ci", "--event-file", payload, "--linked-issues", issues)
        refs["nodes"].append(dict(issue, number=18))
        issues.write_text(json.dumps(pages), encoding="utf-8")
        self.assertIn("test/import#18", self.delivery("ci", "--event-file", payload, "--linked-issues", issues, code=1))
        event["pull_request"]["body"] = "Harness-Delivery: " + self.record
        payload.write_text(json.dumps(event), encoding="utf-8")
        self.delivery("ci", "--event-file", payload)

    def test_push_rechecks_updated_record_against_pinned_base_and_skips_history(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.receipt(base=base)
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "repair")
        self.assertIn("Verified 0 changed", self.delivery("ci", "--base", "HEAD"))
        event = self.root / "event.json"
        event.write_text(json.dumps({"before": "0" * 40, "after": self.git("rev-parse", "HEAD").strip(),
                                     "commits": []}), encoding="utf-8")
        self.assertIn("no delivered commits", self.delivery("ci", "--event-file", event))
        self.receipt(base=base, note="Record checked after the first push")
        self.assertIn("current=0", self.delivery("ci", "--base", "HEAD"))
        self.receipt(base="HEAD")
        self.assertIn("full Git commit", self.delivery("ci", "--base", "HEAD", code=1))

    def test_new_bugfix_pr_cannot_reuse_red_from_an_already_merged_repair(self):
        broken = self.git("rev-parse", "HEAD").strip()
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "previous repair")
        fixed = self.git("rev-parse", "HEAD").strip()
        self.receipt(work_item="test/import#23", base=broken)
        event = {"repository": {"full_name": "test/import"}, "pull_request": {
            "number": 23, "base": {"sha": fixed}, "labels": [{"name": "bugfix"}]}}
        payload = self.root / "event.json"
        payload.write_text(json.dumps(event), encoding="utf-8")
        out = self.delivery("ci", "--event-file", payload, code=1)
        self.assertIn(f"baseline({fixed[:10]})=0", out)
        self.assertIn("unexpected comparison", out)

    def test_setup_prepares_baseline_dependencies_in_the_isolated_checkout(self):
        self.tests.write_text("import local_test_dep\n" + self.tests.read_text(encoding="utf-8"), encoding="utf-8")
        dependency = self.tests.parent / "local_test_dep.py"
        dependency.write_text("ready = True\n", encoding="utf-8")
        out = self.verify("compare", "--base", "HEAD", "dedup", code=1)
        self.assertIn("ModuleNotFoundError", out)
        setup = ["python", "-c", "from pathlib import Path; Path('tests').mkdir(exist_ok=True); "
                                 "Path('tests/local_test_dep.py').touch()"]
        config = self.root / "tools/harness-suite.json"
        config.write_text(json.dumps({"stage": "active", "commands": [["python", "tests/accept.py", "new"]],
                                      "baseline_setup": [setup]}), encoding="utf-8")
        self.assertIn("current=0", self.verify("compare", "--base", "HEAD", "dedup"))
        self.assertEqual(dependency.read_text(encoding="utf-8"), "ready = True\n")
        config.write_text(json.dumps({"baseline_setup": [["python", "-c", "raise SystemExit(2)"]]}), encoding="utf-8")
        self.assertIn("baseline setup failed", self.verify("compare", "--base", "HEAD", "dedup", code=1))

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
        print("Comparison caught the lost job on the public verification command")

    def test_entry_evidence_is_replayed_and_withdrawal_is_reviewed(self):
        row = self.cases[1]
        row["entry"] = dict(via="Import API: rows", output_line="2",
                            command=["python", "-c", "from app import rows; print(rows(['a','b']))"])
        self.save()
        self.assertIn("current=0", self.verify("compare", "--base", "HEAD", "new-job"))
        self.receipt(baseline_gap="No release baseline")
        self.assertIn("OBSERVED new-job", self.delivery("verify", self.record))
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "entry coverage")
        row["entry"]["output_line"] = "3"
        self.save()
        self.assertIn("unexpected comparison", self.verify("compare", "--base", "HEAD", "new-job", code=1))
        self.assertIn("missing entry output", self.delivery("verify", self.record, code=1))
        self.assertIn("Protection withdrawn: entry new-job", self.verify("review", "--base", "HEAD", code=2))
        del row["entry"]
        self.save()
        self.assertIn("Protection withdrawn: entry new-job", self.verify("review", "--base", "HEAD", code=2))

    def test_manual_entry_and_invalid_entry_schema(self):
        self.cases = [self.cases[2]]
        self.cases[0]["entry"] = {"via": "Account settings > font size"}
        self.save()
        self.configure("active", [["python", "tests/accept.py", "new"]])
        config = self.root / "tools/harness-suite.json"
        config.write_text(json.dumps(dict(json.loads(config.read_text()), require_entry=True)))
        out = self.verify("run")
        self.assertIn("0 automated, 1 manual", out)
        self.assertIn("Account settings > font size", out)
        self.cases[0]["entry"]["command"] = ["python", "unused.py"]
        self.save()
        self.assertIn("entry needs via", self.verify("list", code=1))

    def test_suite_runs_regressions_and_reports_manual(self):
        self.assertIn("Existing import contract", self.verify("list"))
        self.verify("run", code=1)
        self.configure("active", [["python", "tests/accept.py", "new"]])
        out = self.verify("run")
        self.assertIn("MANUAL layout", out)
        self.assertEqual(out.count("RUN "), 2)
        self.assertIn("ENTRY GAP", out)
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
        self.assertIn("Protection scope:", self.verify("review", "--base", "HEAD", code=2))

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
