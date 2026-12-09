import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"
ROW = "| export | 导出 | released | tests/probe.py | exported | unavailable |\n"


class FeatureRegistryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=self.root,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"),
                           capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def save(self, path, value):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(value, encoding="utf-8")

    def legacy_ledger(self):
        # Published v1 projects must keep their existing declarations and inline probes readable.
        for name in ("tools/current-release.json", "tools/feature-catalog.json"):
            (self.root / name).unlink(missing_ok=True)
        self.save("docs/FEATURES.md", "# 上线功能清单\n<!-- harness-features -->\n"
                  "| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |\n"
                  "| --- | --- | --- | --- | --- | --- |\n<!-- /harness-features -->\n")

    def test_release_is_checked_by_docs_and_real_entry(self):
        self.cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        ledger = self.root / "docs/FEATURES.md"
        if not ledger.is_file():
            self.fail("initializer omitted the shipped feature ledger")
        self.assertIn("(docs/FEATURES.md)", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.legacy_ledger()
        ledger.write_text(ledger.read_text(encoding="utf-8").replace("<!-- /harness-features -->",
                          ROW + "<!-- /harness-features -->"), encoding="utf-8")
        self.save("config/feature-gates.json", '{"export": true}')
        self.save("app.py", "import json, sys\ndef export(config):\n"
                  "    return 'exported' if json.loads(config.read_text())['export'] else 'unavailable'\n")
        self.save("tests/probe.py", "import os, sys\nfrom pathlib import Path\n"
                  "sys.path.insert(0, str(Path.cwd()))\nfrom app import export\n"
                  "print(export(Path(os.environ['HARNESS_GATE_SNAPSHOT'])))\n")
        self.save("tools/harness-suite.json", json.dumps(dict(stage="active", commands=[["python", "-V"]])))
        scan = ["tools/scan_docs.py", "--repo-root", ".", "--ci"]
        verify = ["tools/verify_behavior.py", "run"]
        self.assertEqual(json.loads(self.cli(*scan))["feature_audit"]["status"], "checked")
        self.assertIn("2 feature gate observations", self.cli(*verify))
        self.save("app.py", "def export(config): return 'exported'\n")
        self.assertIn("export off", self.cli(*verify, code=1))
        self.save("config/feature-gates.json", '{"export": false}')
        self.assertIn("released gate is off", self.cli(*scan, code=1))
        for name in ("scan_docs", "validate_docs_review"):
            self.assertIn("released gate is off", self.cli(ROOT / f"skills/docs-review/scripts/{name}.py",
                          "--repo-root", ".", "--scope", "docs/PRODUCT_SENSE.md", code=1))
        self.assertIn("released gate is off", self.cli(*verify, code=1))
        self.save("config/feature-gates.json", '{"other": true}')
        report = self.cli(*scan, code=1)
        self.assertIn("missing runtime gate", report)
        self.assertIn("missing ledger entry", report)
        print("Release documentation and the real off path were both enforced")

    def test_policy_states_release_claims_and_mirrored_sources(self):
        self.cli(SKILL / "scripts/init.py", self.root)
        self.legacy_ledger()
        file = self.root / "docs/FEATURES.md"
        table = file.read_text(encoding="utf-8")
        row = ROW.replace("released", "development")
        self.save("docs/FEATURES.md", table.replace("<!-- /harness-features -->", row + "<!-- /harness-features -->"))
        self.save("tests/probe.py", "raise SystemExit('documentation scans must never execute this')\n")
        scan = ["tools/scan_docs.py", "--repo-root", ".", "--ci"]
        for raw, expected in [('{"export":"false"}', "JSON boolean"), ('{"export":true,"export":false}', "duplicate key"),
                              ('{"export":true}', "development gate is on")]:
            self.save("config/feature-gates.json", raw)
            self.assertIn(expected, self.cli(*scan, code=1))
        self.save("config/feature-gates.json", '{"export":false}')
        self.save("docs/product-specs/launch.md", "# Launch\n~~~md\n<!-- released-feature: export -->\n~~~\n")
        self.assertEqual(json.loads(self.cli(*scan))["feature_audit"]["released"], 0)
        self.save("docs/product-specs/launch.md", "# Launch\n<!-- released-feature: export -->\n")
        self.assertIn("without a released ledger entry", self.cli(*scan, code=1))
        self.save("config/feature-gates.json", '{"export":true}')
        self.save("docs/FEATURES.md", table.replace("<!-- /harness-features -->", ROW + "<!-- /harness-features -->"))
        policy = json.loads((self.root / "tools/feature-audit.json").read_text(encoding="utf-8"))
        policy["sources"].append("config/second.json")
        policy["shared"] = {"export": policy["sources"]}
        self.save("tools/feature-audit.json", json.dumps(policy))
        self.save("config/second.json", "{}")
        self.assertIn("shared gate source", self.cli(*scan, code=1))
        self.save("config/second.json", '{"export":false}')
        self.assertIn("shipping configurations disagree", self.cli(*scan, code=1))
        self.save("config/second.json", '{"export":true}')
        self.assertEqual(json.loads(self.cli(*scan))["feature_audit"]["status"], "checked")
        self.save("config/second.json", "{}")
        self.save("tools/feature-audit.json", json.dumps(dict(policy, enabled=False)))
        self.assertEqual(json.loads(self.cli(*scan))["feature_audit"]["status"], "skipped")
        self.save("tools/harness-suite.json", '{"stage":"planning","reason":"brief","commands":[]}')
        self.assertIn("Feature audit: skipped", self.cli("tools/verify_behavior.py", "run"))

    def test_existing_project_upgrade_requires_inventory_and_keeps_navigation(self):
        self.save("app.py", "print('existing product')\n")
        self.save("AGENTS.md", "# Team\n\n~~~md\n[Example](docs/FEATURES.md)\n~~~\n")
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        nav = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(nav.endswith("[当前工作流已激活功能清单](docs/FEATURES.md)\n"))
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        self.assertEqual(nav, (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("inventory pending", self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci", code=1))
        self.assertEqual((SKILL / "assets/project/tools/feature_registry.py").read_bytes(),
                         (ROOT / "skills/docs-review/scripts/feature_registry.py").read_bytes())

    def test_feature_delivery_requires_a_registered_id(self):
        self.cli(SKILL / "scripts/init.py", self.root)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-q", "--allow-empty", "-m", "base"], cwd=self.root, check=True)
        self.save("event.json", json.dumps({"pull_request": {"base": {"sha": "HEAD"}, "number": 5,
                            "labels": [{"name": "enhancement"}]}, "repository": {"full_name": "team/project"}}))
        self.assertIn("matching delivery record", self.cli("tools/check_delivery.py", "ci",
                      "--event-file", "event.json", code=1))
        self.save("docs/exec-plans/changes/new.json", json.dumps({"work_item": "team/project#5",
                  "type": "change", "features": ["export"]}))
        self.assertIn("unknown or retired feature", self.cli("tools/check_delivery.py", "ci",
                      "--event-file", "event.json", code=1))


if __name__ == "__main__":
    unittest.main()
