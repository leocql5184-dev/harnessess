import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[1]
DOCS_SKILL = REPO / "skills/docs-review"


class WorkflowIntegrationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name).resolve()
        self.root = self.temp / "new project"
        self.root.mkdir()
        # A user may install only this skill. There is no sibling docs-review package here.
        self.skill = self.temp / "skills/harnessess"
        shutil.copytree(REPO / "skills/harnessess", self.skill,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def call(self, *args, code=0):
        result = subprocess.run(args, cwd=self.root, env=self.env, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def init(self, *flags):
        return self.call(sys.executable, self.skill / "scripts/init.py", self.root, *flags)

    def test_ci_exercises_registered_export_entry(self):
        self.init("--github-ci")
        workflow = (self.root / ".github/workflows/harnessess.yml").read_text(encoding="utf-8")
        step = next(line.split("run:", 1)[1].strip() for line in workflow.splitlines()
                    if "run:" in line and "tools/verify_behavior.py run" in line)
        _, *verify = shlex.split(step)
        (self.root / "exporter.py").write_text("def export(): return 'row-1'\n")
        (self.root / "test_export.py").write_text("from exporter import export\nassert export() == 'row-1'\n")
        command = ["python", "test_export.py"]
        config = self.root / "tools/harness-suite.json"
        settings = json.loads(config.read_text())
        settings.update(stage="active", commands=[command])
        config.write_text(json.dumps(settings))
        app = self.root / "app.py"
        app.write_text("raise SystemExit('unknown command: export')\n")
        spec = self.root / "docs/product-specs/export.md"
        row = dict(id="export", kind="change", expect="export yields row-1", basis="Export spec",
                   test="test_export.py", command=command,
                   entry=dict(via="app.py export", command=["python", "app.py", "export"], output_line="row-1"))
        spec.write_text("~~~harness-acceptance\n" + json.dumps([row]) + "\n~~~\n")
        self.call(sys.executable, "test_export.py")
        disconnected = subprocess.run([sys.executable, *verify], cwd=self.root, env=self.env,
                                      capture_output=True, text=True, encoding="utf-8")
        if disconnected.returncode == 0:
            self.fail("disconnected export passed entry verification")
        self.assertIn("unknown command: export", disconnected.stdout)
        app.write_text("import sys\nprint('row-1', file=sys.stderr)\nprint('row-10')\n")
        self.assertIn("missing entry output", self.call(sys.executable, *verify, code=1))
        app.write_text("import argparse\nfrom exporter import export\np = argparse.ArgumentParser()\n"
                       "p.add_argument('command', choices=['export'])\np.parse_args()\nprint(export())\n")
        self.assertIn("OBSERVED export via app.py export: row-1", self.call(sys.executable, *verify))
        self.assertIn("app.py export", self.call(sys.executable, verify[0], "list"))
        spec.unlink()
        self.assertIn("ENTRY GAP", self.call(sys.executable, *verify, code=1))
        print("Verified export through the generated CI command")

    def test_generated_project_runs_the_same_document_checks(self):
        self.init("--github-ci")
        scan = self.root / "tools/scan_docs.py"
        if not scan.is_file():
            self.fail("generated project omitted documentation scanner")
        self.assertEqual(scan.read_bytes(), (DOCS_SKILL / "scripts/scan_docs.py").read_bytes())
        self.assertEqual((self.root / "tools/docs-review-LICENSE.txt").read_text(),
                         (DOCS_SKILL / "LICENSE").read_text())
        ci = (self.root / ".github/workflows/harnessess.yml").read_text(encoding="utf-8")
        step = next(line.split("run:", 1)[1].strip() for line in ci.splitlines()
                    if "run:" in line and "tools/scan_docs.py" in line)
        def check_ci(code=0):
            command = shlex.split(step)
            self.assertEqual(command[0], "python")
            return json.loads(self.call(sys.executable, *command[1:], code=code))
        self.assertFalse(check_ci()["blocking"])
        index = self.root / "docs/exec-plans/active/README.md"
        archived = self.root / "docs/exec-plans/completed/export.md"
        archived.write_text("# Export\n", encoding="utf-8")
        index.write_text("# Index\n## 当前计划\n- [Export](../completed/export.md)\n", encoding="utf-8")
        blocker, = check_ci(1)["blocking"]
        self.assertEqual(blocker["type"], "archived_plan_listed_as_active")
        for script in ("scan_docs.py", "validate_docs_review.py"):
            result = json.loads(self.call(sys.executable, DOCS_SKILL / "scripts" / script,
                                          "--repo-root", ".", "--scope", index.relative_to(self.root), code=1))
            self.assertIn(blocker["finding_key"], [f["finding_key"] for f in result["findings"]])
        index.write_text(index.read_text(encoding="utf-8").replace("当前计划", "归档"), encoding="utf-8")
        self.assertFalse(check_ci()["blocking"])
        print("CI detected the archived plan and cleared the corrected index")

    def test_upgrade_indexes_live_plans_and_keeps_project_instructions(self):
        active = self.root / "docs/exec-plans/active"
        active.mkdir(parents=True)
        (active / "在建 plan.md").write_text("# Plan\n", encoding="utf-8")
        upstream = self.root / "docs/plans/active"
        upstream.mkdir(parents=True)
        (upstream / "legacy.md").write_text("# Legacy project\n", encoding="utf-8")
        agents = self.root / "AGENTS.md"
        agents.write_text("# Local collaboration rules\n", encoding="utf-8")
        self.init("--upgrade", "--github-ci")
        index = active / "README.md"
        scan = self.root / "tools/scan_docs.py"
        first = index.read_bytes()
        self.assertIn("在建 plan.md", first.decode())
        self.assertIn("legacy.md", (upstream / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(agents.read_bytes().decode().splitlines(), ["# Local collaboration rules", "",
                         "[当前工作流已激活功能清单](docs/FEATURES.md)"])
        self.assertIn("inventory pending", self.call(sys.executable, scan, "--repo-root", ".", "--ci", code=1))
        settings = self.root / "tools/feature-audit.json"
        config = json.loads(settings.read_text(encoding="utf-8"))
        settings.write_text(json.dumps(dict(config, inventory="reviewed")), encoding="utf-8")
        self.call(sys.executable, scan, "--repo-root", ".", "--ci")
        self.init("--upgrade", "--github-ci")
        self.assertEqual(first, index.read_bytes())

    def test_project_entry_leads_to_a_resumable_review(self):
        self.init()
        agents = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        route = re.search(r"\(([^)]+#文档审查交接)\)", agents)
        if not route:
            self.fail("project entry omitted the review handoff")
        page = self.root / route[1].split("#")[0]
        instructions = page.read_text(encoding="utf-8")
        self.assertIn("$docs-review list", instructions)
        self.assertIn("$docs-review resume", instructions)
        script = re.search(r"<docs-review 技能目录>/(scripts/[^\"]+)", instructions)[1]
        checkpoint = [sys.executable, DOCS_SKILL / script, "--repo-root", ".", "--store", self.temp / "handoffs"]
        plan = self.temp / "plan.json"
        progress = self.temp / "progress.json"
        pending = dict(stage="planning", next="Verify the export contract", pending=["Owner to confirm the scope"])
        plan.write_text('{"plan_schema_version":3}', encoding="utf-8")
        progress.write_text(json.dumps(pending), encoding="utf-8")
        self.call(*checkpoint, "save", "export", "--plan", plan, "--progress", progress)
        plan.unlink()
        names = json.loads(self.call(*checkpoint, "list"))["reviews"]
        self.assertEqual(names, ["export"])
        recovered = json.loads(self.call(*checkpoint, "resume", names[0]))
        self.assertEqual(recovered["recorded_stage"], "planning")
        self.assertEqual(recovered["progress"], pending)
        print("Recovered pending owner decision and next action from the checkpoint")

    def test_registered_withdrawal_requires_current_confirmation(self):
        self.init("--github-ci")
        tools = self.root / "tools"
        review = [sys.executable, tools / "verify_behavior.py", "review", "--base", "HEAD"]
        spec = self.root / "docs/product-specs/export.md"
        test = self.root / "export_check.py"
        test.write_text("assert 1 + 1 == 2\n", encoding="utf-8")
        cases = [dict(id=id_, kind="preserve", basis="Existing contract", expect=id_,
                      test=test.name, command=["python", test.name]) for id_ in ("export-data", "keep-format")]
        def save():
            spec.write_text("# Export\n~~~harness-acceptance\n" + json.dumps(cases) + "\n~~~\n", encoding="utf-8")
        save()
        (tools / "harness-suite.json").write_text(json.dumps(dict(stage="active",
            commands=[["python", "-c", "assert 2 + 2 == 4"]])), encoding="utf-8")
        self.call("git", "init", "-q")
        self.call("git", "add", ".")
        self.call("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline")
        self.call(sys.executable, tools / "verify_behavior.py", "run")
        # A file move which retains all registered checks is an ordinary refactor.
        moved = test.rename(test.with_name("moved.py"))
        for case in cases:
            case.update(test=moved.name, command=["python", moved.name])
        save()
        self.call(*review)
        cases[0]["command"] = ["python", "-c", "pass"]
        save()
        unbound = subprocess.run(review, cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        cases[0]["command"] = ["python", moved.name]
        save()
        # Keeping the old file on disk must not hide a switch to a different test.
        test.write_bytes(moved.read_bytes())
        moved.write_text("pass\n", encoding="utf-8")
        retargeted = subprocess.run(review, cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        test.unlink()
        moved.unlink()
        spec.unlink()
        self.call(sys.executable, tools / "verify_behavior.py", "run")
        check = subprocess.run(review, cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        if check.returncode == 0:
            self.fail("withdrawn acceptance passed without confirmation")
        self.assertEqual(check.returncode, 2, check.stdout + check.stderr)
        self.assertEqual(retargeted.returncode, 2, retargeted.stdout + retargeted.stderr)
        self.assertEqual(unbound.returncode, 2, unbound.stdout + unbound.stderr)
        phrase = re.search(r"^Confirmation: (.+)$", check.stdout, re.M)[1]
        outside = self.temp / "approved.json"
        outside.write_text(json.dumps(dict(by="Test owner", reference="fixture decision", quote=phrase)), encoding="utf-8")
        self.call(*review, "--approval-file", outside)
        # Changing the scope must reopen confirmation.
        cases.pop()
        cases[0].pop("command")
        cases[0].pop("test")
        cases[0].update(manual="Open the export", gap="Automation retired")
        save()
        self.call(*review, "--approval-file", outside, code=2)
        shutil.copyfile(outside, self.root / "self-approval.json")
        self.call(*review, "--approval-file", self.root / "self-approval.json", code=1)
        ci = (self.root / ".github/workflows/harnessess.yml").read_text(encoding="utf-8")
        self.assertRegex(ci, r'verify_behavior\.py review --base "\$BASE" --github-repo "\$GITHUB_REPOSITORY"')
        print("Review required confirmation for the withdrawn protection")

    def test_hosted_review_reads_original_human_comment(self):
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location("behavior", self.skill / "assets/project/tools/verify_behavior.py")
        behavior = module_from_spec(spec)
        # Match the CLI's sibling-module lookup for the shared runtime.
        with patch.object(sys, "path", [str(Path(spec.origin).parent), *sys.path]):
            spec.loader.exec_module(behavior)
        scope = "a" * 64
        comment = self.root / f"docs/exec-plans/protection-approvals/{scope}.json"
        comment.parent.mkdir(parents=True)
        comment.write_text('{"comment":42}', encoding="utf-8")
        payload = dict(body=f"Approve protection change {scope}", author_association="OWNER",
                       user=dict(type="User", login="owner"), html_url="https://github.com/org/project/issues/1#issuecomment-42")
        for change, expected in [({}, True), ({"body": "Approved"}, False), ({"author_association":"NONE"}, False),
                                 ({"user":{"type":"Bot"}}, False)]:
            reply = subprocess.CompletedProcess([], 0, json.dumps(dict(payload, **change)))
            with patch.object(behavior.subprocess, "run", return_value=reply) as api:
                self.assertEqual(behavior.protection_approval(self.root, scope, "org/project", None), expected)
                self.assertEqual(api.call_args.args[0], ["gh", "api", "repos/org/project/issues/comments/42"])


if __name__ == "__main__":
    unittest.main()
