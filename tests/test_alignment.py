import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

import test_release_evidence as release_fixture


class AlignmentTest(unittest.TestCase):
    def setUp(self):
        release_fixture.ReleaseEvidenceTest.setUp(self)
        (self.root / "docs/exec-plans/changes").mkdir(exist_ok=True)
    cli = release_fixture.ReleaseEvidenceTest.cli
    save = release_fixture.ReleaseEvidenceTest.save
    read = release_fixture.ReleaseEvidenceTest.read
    install_download = release_fixture.ReleaseEvidenceTest.install_download

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-B", "tools/check_delivery.py", *args],
                              cwd=self.root, env=dict(os.environ, PYTHONUTF8="1"),
                              capture_output=True, encoding="utf-8")

    def original(self, name, kind, entry, observed, **details):
        sha = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
        return dict(file=name, kind=kind, source="Isolated test project", entry=entry,
                    action=entry, observed=observed, sha256=sha,
                    review=dict(by="Fixture QA", digest=sha, observed=observed), **details)

    def test_prior_confirmation_still_matches(self):
        root = Path(__file__).resolve().parents[1]
        path = "docs/exec-plans/changes/alignment-review.json"
        result = subprocess.run([sys.executable, "-B", "tools/check_delivery.py", "plan", path],
                                cwd=root, capture_output=True, encoding="utf8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Scope ID: 7164e73bf9abd084", result.stdout)

    def test_development_gates(self):
        self.exercise_development("large")
        print("Development required confirmed criteria and independent reviews")

    def test_medium_delivery(self):
        self.exercise_development("medium")
        print("Medium feature required only an independent implementation review")

    def exercise_development(self, size):
        def git(*args):
            return subprocess.check_output(["git", "-c", "core.autocrlf=false", *args],
                                           cwd=self.root, encoding="utf-8", stderr=subprocess.PIPE).strip()

        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "base")
        base = git("rev-parse", "HEAD")
        self.install_download()
        file = "docs/exec-plans/changes/report.json"
        source = self.root / "brief.md"
        source.write_text("Allow report download.\n", encoding="utf-8")
        spec = self.root / "docs/product-specs/report.md"
        check = self.root / "check_report.py"
        check.write_text("from pathlib import Path\nassert Path('api.py').exists(), 'missing report entry'\nprint('Report is available')\n",
                         encoding="utf-8")
        row = dict(id="report", kind="change", basis="Report decision", expect="Report is available",
                   test=check.name, command=["python", check.name], old_failure="missing report entry")
        spec.write_text("~~~harness-acceptance\n" + json.dumps([row]) + "\n~~~\n", encoding="utf-8")
        data = dict(type="change", work_item="new reports", features=["export","future"],
                    change=["report"], base=base, scope_note="Entirely new API")
        result = self.run_tool("ci", "--base", base)
        self.save(file, data)
        if self.run_tool("plan", file).returncode == 0:
            self.fail("feature plan passed without alignment evidence")
        self.assertNotEqual(result.returncode, 0, "unlabeled catalog addition passed without a receipt")
        decision = dict(file="brief.md", quote="Allow report download.", decision="Allow download", covers=["report"])
        data.update(decisions=[decision], implementer="Builder")
        if size == "large":
            data["size"] = size  # The ordinary feature case deliberately uses the default.
        self.save(file, dict(data, size="small"))
        self.assertIn("size", self.cli("tools/check_delivery.py", "preview", file, code=1))
        self.save(file, dict(data, size="medium", risks=["permissions"]))
        self.assertIn("size", self.cli("tools/check_delivery.py", "preview", file, code=1))
        for field, wrong in (("quote", "not in the user's brief"), ("covers", []), ("covers", ["unrelated"])):
            self.save(file, dict(data, decisions=[dict(decision, **{field:wrong})]))
            self.cli("tools/check_delivery.py", "preview", file, code=1)
        self.save(file, dict(data, terms={"duplicate":{"counts":"report","excluded":"report"}}))
        self.cli("tools/check_delivery.py", "preview", file, code=1)
        self.save(file, data)
        preview = self.cli("tools/check_delivery.py", "preview", file)
        scope = re.search(r"Scope ID: (\w+)", preview)[1]
        approval = "确认 " + scope
        source.write_text("Allow report download.\n" + approval + "\n", encoding="utf-8")
        data["confirmation"] = dict(by="Owner", file="brief.md", quote=approval, reference="Fixture owner answer 1")
        self.save(file, data)
        if size == "medium":
            self.assertIn("Confirmed:", self.cli("tools/check_delivery.py", "plan", file))
            self.save(file, dict(data, size="large"))
            self.assertIn("current scope", self.cli("tools/check_delivery.py", "plan", file, code=1))
            self.save(file, data)
        else:
            self.assertIn("plan review", self.cli("tools/check_delivery.py", "plan", file, code=1))
            plan = dict(by="Plan evaluator", reference="Fixture evaluation 1", scope=scope, verdict="pass",
                        observed="The report decision covers the public download command.")
            data["reviews"] = {"plan": plan}
            self.save(file, data)
            self.cli("tools/check_delivery.py", "plan", file)
            for update in ({"by":"Builder"}, {"scope":"stale"}, {"verdict":"revise"}, {"observed":"pass"}):
                data["reviews"]["plan"] = dict(plan, **update)
                self.save(file, data)
                self.cli("tools/check_delivery.py", "plan", file, code=1)
            data["reviews"]["plan"] = plan
            self.save(file, data)
        self.cli("tools/verify_behavior.py", "capture", "--feature", "export", "--version", "v1",
                 "--target", "fixture", "--out", "trial")
        exchange = next((self.root / "trial/export").glob("*/on-http-exchange.json"))
        name = exchange.relative_to(self.root).as_posix()
        response = self.read(name)
        self.assertEqual(response["status"], 200)
        self.assertEqual(response["body_text"], "download delivered")
        data["acceptance_artifacts"] = {"report": [self.original(
            name, "http-exchange", "GET /download", response["body_text"], request="GET /download")]}
        self.save(file, data)
        pending = self.cli("tools/check_delivery.py", "verify", file, code=1)
        tree = re.search(r"Implementation ID: ([0-9a-f]+)", pending)[1]
        impl = dict(by="Implementation evaluator", reference="Fixture evaluation 2", scope=scope,
                    implementation=tree, verdict="pass", observed="The new download API is present in the diff.")
        self.assertIn("pending independent implementation review", pending)
        data.setdefault("reviews", {})
        for identity in ([" builder ", " PLAN evaluator "] if size == "large" else [" builder "]):
            data["reviews"]["implementation"] = dict(impl, by=identity)
            self.save(file, data)
            self.assertIn("independent passing verdict", self.cli("tools/check_delivery.py", "verify", file, code=1))
        data["reviews"]["implementation"] = impl
        self.save(file, data)
        self.cli("tools/check_delivery.py", "ci", "--base", base)
        (self.root / "new_module.py").write_text("value = 1\n", encoding="utf-8")
        self.assertIn("implementation review is stale", self.cli("tools/check_delivery.py", "verify", file, code=1))
        spec.write_text(spec.read_text(encoding="utf-8").replace("Report is available", "Export all rows"),
                        encoding="utf-8")
        self.assertIn("current scope", self.cli("tools/check_delivery.py", "plan", file, code=1))

    def test_delivery_release_status(self):
        self.install_download()
        file = "docs/exec-plans/changes/report.json"
        self.save(file, {"work_item":"report", "features":["export","future"]})
        args = ["status", file, "--bundle", "candidate", "--version", "v1", "--target", "production"]
        result = self.run_tool(*args)
        if result.returncode == 2:
            self.fail("delivery report omitted release inventory status")
        self.assertIn("awaiting evidence", result.stdout)
        initial = (self.root / "docs/FEATURES.md").read_bytes()
        self.cli("tools/verify_behavior.py", "capture", "--out", "candidate", "--version", "v1", "--target", "production")
        report = self.cli("tools/check_delivery.py", *args)
        self.assertIn("export: awaiting publication", report)
        self.assertIn("future: in development", report)
        self.assertIn("awaiting evidence", self.cli("tools/check_delivery.py", *[s if s != "v1" else "v2" for s in args]))
        self.assertEqual(initial, (self.root / "docs/FEATURES.md").read_bytes())
        index = self.read("candidate/bundle.json")
        self.save("deployment.json", dict(version="v1", target="production", status="success",
                  reference="https://example.invalid/deploy/1", features={"export":dict(index["features"]["export"],
                  by="Fixture QA", observed="The download request returned the expected file.")}))
        self.cli("tools/verify_behavior.py", "publish", "--deployment", "deployment.json", "--bundle", "candidate")
        report = self.cli("tools/check_delivery.py", *args)
        self.assertIn("export: published", report)
        self.assertIn("future: not in confirmed release", report)
        self.assertIn("export: published", self.cli("tools/check_delivery.py",
                      *[s if s != "candidate" else "absent" for s in args]))
        print("Delivery distinguished candidate evidence from confirmed publication")

    def test_two_reviewed_deliveries_and_first_push(self):
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c",
                                           "user.email=fixture@example.invalid", *args], cwd=self.root,
                                           encoding="utf-8", stderr=subprocess.PIPE).strip()

        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "baseline")
        base = git("rev-parse", "HEAD")
        spec = dict(id="screen", kind="preserve", basis="Readable export result", expect="Readable message",
                    manual="Open export and read result", gap="Human-readable wording")
        (self.root / "docs/product-specs/report.md").write_text(
            "~~~harness-acceptance\n" + json.dumps([spec]) + "\n~~~\n", encoding="utf-8")
        source = self.root / "brief.md"
        source.write_text("The export result was readable.\n", encoding="utf-8")
        proof = dict(file="brief.md", quote="The export result was readable.")
        output = subprocess.check_output([sys.executable, "-c", "print('The export result was readable.')"])
        (self.root / "export.txt").write_bytes(output)
        original = self.original("export.txt", "product-output", spec["manual"],
                                 output.decode().strip(), open_with="text editor")
        reports = {}
        for item in ("first", "second"):
            path = "docs/exec-plans/changes/" + item + ".json"
            data = dict(type="change", alignment=True, base=base, work_item=item, implementer="Builder",
                        preserve=["screen"], acceptance_artifacts={"screen":[original]}, scope_note="Check existing wording", manual_evidence={"screen":proof},
                        evidence={"screen": {"surface": "regression"}},
                        decisions=[dict(proof, decision="Keep wording", covers=["screen"])])
            self.save(path, data)
            output = self.cli("tools/check_delivery.py", "preview", path)
            scope = re.search(r"Scope ID: (\w+)", output)[1]
            reply = "确认 " + scope
            with source.open("a", encoding="utf-8") as log:
                print(reply, file=log)
            data["confirmation"] = dict(file="brief.md", quote=reply, by="Owner", reference="Fixture " + item)
            data["reviews"] = {"plan":dict(by="Planner QA", scope=scope, reference="Plan review " + item,
                                          observed="The stated decision covers the screen.", verdict="pass")}
            self.save(path, data)
            reports[path] = data
        for path, data in reports.items():
            output = self.cli("tools/check_delivery.py", "verify", path, code=1)
            tree = re.search(r"Implementation ID: (\w+)", output)[1]
            data["reviews"]["implementation"] = dict(data["reviews"]["plan"], by="Delivery QA",
                reference="Implementation review " + path, implementation=tree, observed="Reviewed the export screen.")
            self.save(path, data)
        git("add", ".")
        git("commit", "-qm", "both deliveries")
        sha = git("rev-parse", "HEAD")
        self.cli("tools/check_delivery.py", "ci", "--base", base)
        self.save("event.json", {"before":"0"*40,"after":sha,"commits":[{"id":sha}]})
        status = self.cli("tools/check_delivery.py", "status", "--base", "0"*40, "--event-file", "event.json")
        self.assertIn("Delivery: first", status)
        self.assertIn("Delivery: second", status)

    def test_catalog_migration_preserves_previously_registered_ids(self):
        catalog = self.root / "tools/feature-catalog.json"
        catalog.unlink()
        (self.root / "docs/FEATURES.md").write_text(
            "<!-- harness-features -->\n| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |\n"
            "| --- | --- | --- | --- | --- | --- |\n| export | 下载 | released | probe.py | on | off |\n"
            "<!-- /harness-features -->\n", encoding="utf-8")
        for args in (["init","-q"], ["add","."], ["-c","user.name=Fixture","-c",
                     "user.email=fixture@example.invalid","commit","-qm","legacy inventory"]):
            subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True)
        self.cli(release_fixture.SKILL / "scripts/init.py", self.root, "--upgrade")
        self.cli("tools/check_delivery.py", "ci", "--base", "HEAD")
        rows = self.read("tools/feature-catalog.json")
        rows["new-feature"] = dict(rows["export"])
        self.save("tools/feature-catalog.json", rows)
        self.assertIn("new-feature", self.cli("tools/check_delivery.py", "ci", "--base", "HEAD", code=1))


if __name__ == "__main__":
    unittest.main()
