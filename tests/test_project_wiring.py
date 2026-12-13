import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"


class WiringTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)

    def call(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", *args], cwd=self.project,
                                env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"),
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def migrate(self, *args):
        return json.loads(self.call(SKILL / "scripts/restructure.py", self.project, *args))

    def test_repository_readiness_entry(self):
        tool = ROOT / "tools/check_harness.py"
        if not tool.is_file():
            self.fail("contributor readiness entry is disconnected")
        self.assertIn("0 issue(s)", self.call(tool, "--ready"))
        self.call(tool, "--root", self.project, "--ready", code=1)
        tools = ROOT / "tools"
        self.assertIn("selfhost-readiness", self.call(tools / "verify_behavior.py", "list"))
        self.call(tools / "check_delivery.py", "plan", "docs/exec-plans/changes/self-host-wiring.json")
        self.assertFalse(json.loads(self.call(tools / "scan_docs.py", "--ci"))["blocking"])
        workflows = ROOT / ".github/workflows"
        checks = {"harnessess.yml": ["tools/check_harness.py --ready"],
                  "test.yml": ["tools/check_delivery.py ci", "tools/check_history.py", "tools/verify_behavior.py run",
                               "tools/verify_behavior.py review"],
                  "docs-review.yml": ["tools/scan_docs.py --repo-root . --ci",
                                      "-m unittest discover -s skills/docs-review/scripts/tests"]}
        for workflow, commands in checks.items():
            lines = [line.strip() for line in (workflows / workflow).read_text(encoding="utf-8").splitlines()]
            for command in commands:
                self.assertTrue(any(line.startswith(("python ", "run: python ", "- run: python "))
                                    and command in line for line in lines), f"{workflow}: {command}")
        query = "closing-issues.graphql"
        self.assertEqual((tools / query).read_text(), (SKILL / "assets/project/tools" / query).read_text())
        print("Contributor readiness passed through the CI entry")

    def test_registered_regressions_have_delivery_records(self):
        sys.path.insert(0, str(SKILL / "assets/project/tools"))
        self.addCleanup(sys.path.pop, 0)
        from verify_behavior import catalog

        cases = catalog(ROOT)
        expected = {key for key, row in cases.items() if row["kind"] == "change" and row.get("old_failure")}
        covered = set()
        plans = ROOT / "docs/exec-plans"
        for directory in (plans / "changes", plans / "completed/receipts"):
            for path in directory.glob("*.json"):
                record = json.loads(path.read_text(encoding="utf-8"))
                self.assertIn(record["type"], {"change", "bugfix"})
                self.assertRegex(record["base"], r"^[a-f0-9]{40}(?:[a-f0-9]{24})?$")
                covered.update(record["change"])
        missing = sorted(expected - covered)
        if missing:
            print("Missing receipts:", ", ".join(missing))
            self.fail("registered regression has no delivery record")
        print("Registered regressions link to delivery history")

    def test_history_replays_original_delivery(self):
        tool = ROOT / "tools/check_history.py"
        if not tool.is_file():
            self.fail("historical receipt verification was disconnected")
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Wiring test", "-c",
                                            "user.email=test@example.invalid", *args], cwd=self.project,
                                           text=True, encoding="utf-8").strip()
        def commit(message):
            git("add", ".")
            git("commit", "-qm", message)
            return git("rev-parse", "HEAD")
        git("init", "-q")
        spec = self.project / "docs/product-specs/value.md"
        spec.parent.mkdir(parents=True)
        row = dict(id="value", kind="change", basis="user request", expect="value is 1",
                   test="test_value.py", command=["python", "test_value.py"], old_failure="incorrect value")
        spec.write_text("~~~harness-acceptance\n" + json.dumps([row]) + "\n~~~\n")
        (self.project / "test_value.py").write_text("from app import value\nprint('Value:', value)\nassert value == 1, 'incorrect value'\n")
        app = self.project / "app.py"
        app.write_text("value = 0\n")
        base = commit("old implementation")
        (self.project / "README.md").write_text("claimed delivery")
        broken = commit("document without repairing")
        app.write_text("value = 1\n")
        fixed = commit("actually deliver")
        archive = self.project / "docs/exec-plans/completed/receipts/value.json"
        archive.parent.mkdir(parents=True)
        record = dict(type="bugfix", change=["value"], base=base, work_item="value fix", recorded_on="2026-12-08",
                      evidence={"value":{"surface":"cli"}})
        archive.write_text(json.dumps(record))
        self.assertIn("delivered_commit", self.call(tool, "--root", self.project, code=1))
        archive.write_text(json.dumps(dict(record, delivered_commit=broken)))
        self.assertIn("unexpected comparison", self.call(tool, "--root", self.project, code=1))
        archive.write_text(json.dumps(dict(record, delivered_commit=fixed)))
        self.assertIn("Verified 1 retrospective", self.call(tool, "--root", self.project))
        self.call(tool, "--root", self.project, "--base", broken, code=1)
        commit("record the replay")
        self.assertIn("Verified 0 retrospective", self.call(tool, "--root", self.project, "--base", "HEAD"))
        print("Archived evidence passed only on the actual delivered commit")

    def test_active_suite_accepts_an_additional_command(self):
        suite = self.project / "tools/harness-suite.json"
        suite.parent.mkdir()
        first = ["python", "first.py"]
        second = ["python", "second.py"]
        for name in ("first", "second"):
            (self.project / (name + ".py")).write_text(f"print('{name} ran')\n")
        suite.write_text(json.dumps(dict(stage="active", commands=[first], local_option=17, reason="team decision")))
        mapping = self.project / "mapping.json"
        mapping.write_text(json.dumps({"commands": [first, second]}))
        args = ["--map", mapping]
        plan = self.migrate(*args)
        if plan["suite"]["commands"] != [first, second]:
            self.fail("active suite ignored the added command")
        self.assertEqual(json.loads(suite.read_text())["commands"], [first])
        self.migrate(*args, "--apply", "--expect", plan["preview"])
        saved = json.loads(suite.read_text())
        self.assertEqual((saved["local_option"], saved["reason"]), (17, "team decision"))
        # This fixture contains only the two test commands. Complete the migration inventory.
        self.assertIn("inventory pending", self.call("tools/verify_behavior.py", "run", code=1))
        settings = self.project / "tools/feature-audit.json"
        audit = json.loads(settings.read_text(encoding="utf-8"))
        settings.write_text(json.dumps(dict(audit, inventory="reviewed")), encoding="utf-8")
        out = self.call("tools/verify_behavior.py", "run")
        self.assertIn("first ran", out)
        self.assertIn("second ran", out)
        self.assertEqual(self.migrate(*args)["files"], [])
        print("Both registered commands ran through the generated suite")

    def test_mixed_stack_detection(self):
        (self.project / "package.json").write_text('{"scripts":{"test":"node test.js"}}')
        (self.project / "go.mod").touch()
        (self.project / "Cargo.toml").touch()
        (self.project / "pytest.ini").touch()
        commands = self.migrate()["suite"]["commands"]
        if len(commands) != 4:
            self.fail("only the first test stack was connected")
        self.assertEqual(commands, [["npm", "test"], ["go", "test", "./..."], ["cargo", "test"],
                                    ["python", "-m", "pytest"]])
        print("The migration preview included all four project test stacks")

    def test_managed_navigation_upgrade(self):
        old = (ROOT / "tests/fixtures/published-agents-e6889bb.md").read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),
                         "7eaa7a877be62bc98a5ef30960e7dd260530a321a92a53f83810e01fb86c3d9c")
        nav = "<!-- harnessess:navigation -->\n## harnessess 项目导航\n\n"
        end = "\n<!-- /harnessess:navigation -->"
        def managed(template):
            return (nav + template.split("\n", 1)[1].strip() + end).replace("\n", "\r\n").encode()
        template = (SKILL / "assets/project/AGENTS.md").read_text(encoding="utf-8")
        path = self.project / "AGENTS.md"
        prefix, suffix = b"\xef\xbb\xbf# Team\r\n\r\n", b"\r\n\r\nKeep this policy.\r\n"
        initial = prefix + managed(old) + suffix
        for entry in ("restructure", "init"):
            path.write_bytes(initial)
            if entry == "restructure":
                self.migrate("--apply")
            else:
                self.call(SKILL / "scripts/init.py", self.project, "--upgrade")
            if path.read_bytes() == initial:
                self.fail("published navigation block did not upgrade")
            self.assertEqual(path.read_bytes(), prefix + managed(template) + suffix)
        customized = initial.replace(b"## harnessess ", b"## custom ")
        path.write_bytes(customized)
        self.assertIn("AGENTS.md", self.migrate("--apply")["compare_existing"])
        self.assertEqual(path.read_bytes(), customized + "\r\n[当前工作流已激活功能清单](docs/FEATURES.md)\r\n".encode())
        self.assertEqual(self.migrate("--apply")["files"], [])
        print("Published navigation upgraded and custom instructions survived")


if __name__ == "__main__":
    unittest.main()
