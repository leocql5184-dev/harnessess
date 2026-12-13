"""Check the independent docs-review CLI, compatibility dispatch and real entry counts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "skills/docs-review/scripts"
SKILL = ROOT / "skills/harnessess"
REVIEW = "tools/review_gates.py"
BEHAVIOR = "tools/verify_behavior.py"
APP = """import sys
print('served' if sys.argv[1] != 'False' else 'blocked')
"""
PROBE = """from pathlib import Path
import json,os,subprocess,sys
flags = json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_bytes())
key = sys.argv[1]
if 'plain' in flags:
    raise SystemExit('fake switch')
active = flags.get(key)
result = subprocess.check_output([sys.executable, 'app.py', str(active)], stderr=subprocess.PIPE, text=True).strip()
if active is False and result == 'served':
    raise SystemExit('served after shutdown')
with Path('calls.txt').open('a') as log:
    log.write(key+' '+str(active)+'\\n')
out = Path(os.environ['HARNESS_EVIDENCE_DIR'])
(out/'trace.json').write_text(json.dumps([dict(action='request sample',result=result)]))
print(result)
"""


class DocsGateReviewTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.env = dict(os.environ, CI="false", GITHUB_ACTIONS="false", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        self.cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        self.calls = self.root / "calls.txt"

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env=self.env,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def save(self, name, value):
        (self.root / name).write_text(json.dumps(value), encoding="utf-8")

    def project(self):
        (self.root / "app.py").write_text(APP)
        (self.root / "probe.py").write_text(PROBE)
        self.save("tools/harness-suite.json", {"stage":"active", "commands":[["python", "-V"]]})
        self.save("config/feature-gates.json", {"optional":True})
        common = dict(name="Sample request", state="released", probe="probe.py", on="served",
                      method="Run the product and compare stdout", entry="Sample request via app.py",
                      surface="cli", entry_programs=["app.py"])
        plan = {"file":"app.py", "find":"sys.argv[1] != 'False'", "cases":{
            "always-on":{"state":"off", "replace":"True", "diagnostic":"served after shutdown"}}}
        self.rows = dict(plain=dict(common, gate=False, cli_contains={"on":"served"}),
                         optional=dict(common, off="blocked", mutations=plan))
        self.save("tools/feature-catalog.json",self.rows)

    def test_ownership(self):
        if not (self.root / REVIEW).is_file():
            self.fail("docs-review gate entry missing")
        self.project()
        behavior = self.cli(BEHAVIOR, "run", "--behavior-only")
        self.assertNotIn("docs-review:",behavior)
        self.assertFalse(self.calls.exists())
        first = self.cli(REVIEW,"run")
        self.assertIn("DETECTED optional always-on",first)
        expected = ["optional False","optional True","plain None"]
        self.assertEqual(sorted(self.calls.read_text().splitlines()), expected)
        self.calls.unlink()
        self.cli("tools/scan_docs.py","--repo-root",".","--ci")
        self.cli(DOCS / "scan_docs.py","--repo-root",".","--ci")
        self.assertFalse(self.calls.exists())
        old = self.cli(BEHAVIOR,"run")
        self.assertEqual(old.count("docs-review: checking feature entries"),1)
        self.assertIn("SKIP mutations optional",old)
        self.assertIn("0 feature gate observations", old)
        self.assertFalse(self.calls.exists())
        self.assertIn("DETECTED optional",self.cli(BEHAVIOR,"mutate","--feature","optional"))
        self.assertIn("DETECTED optional",self.cli(DOCS / "review_gates.py","--root",self.root,"mutate","--feature","optional"))
        (self.root/"probe.py").write_text(PROBE.replace("if active is False", "if False"))
        self.assertIn("mutation survived",self.cli(REVIEW,"run",code=1))
        self.assertIn("mutation survived",self.cli(BEHAVIOR,"run",code=1))
        print("Docs review verified gates once and kept ordinary scanning read-only")

    def test_permanent_entry_and_archived_publication(self):
        self.project()
        self.cli(REVIEW, "activate")
        page = (self.root/"docs/FEATURES.md").read_text(encoding="utf-8")
        self.assertIn("常驻",page)
        self.assertNotIn("plain = true",page)
        self.cli(REVIEW,"capture","--version","v","--target","local","--out","candidate")
        items = json.loads((self.root/"candidate/bundle.json").read_bytes())["features"]
        for key,info in items.items():
            record = self.root / "candidate" / key / info["digest"] / "record.json"
            states = json.loads(record.read_bytes())["states"]
            self.assertEqual(set(states),{"on"} if key=="plain" else {"on","off"})
            info.update(by="test reviewer",observed="checked the served result")
        self.save("receipt.json", dict(status="success", target="local", version="v",
                                      reference="https://example.org/release", features=items))
        self.cli(BEHAVIOR,"publish","--deployment","receipt.json","--bundle","candidate")
        self.cli("tools/scan_docs.py","--repo-root",".","--ci")
        self.assertIn("常驻",(self.root/"docs/DEPLOYED_FEATURES.md").read_text(encoding="utf-8"))
        self.save("config/feature-gates.json",{"optional":True,"plain":True})
        self.assertIn("permanent entry has a runtime gate",self.cli(REVIEW,"run",code=1))
        self.save("config/feature-gates.json",{"optional":True})
        self.rows["plain"]["mutations"] = self.rows["optional"]["mutations"]
        self.save("tools/feature-catalog.json",self.rows)
        self.assertIn("permanent entry cannot",self.cli(REVIEW,"run",code=1))
        self.rows["plain"].pop("mutations")
        self.rows["plain"].pop("gate")
        self.save("tools/feature-catalog.json",self.rows)
        self.assertIn("missing off",self.cli(REVIEW,"run",code=1))

    def test_partial_install_keeps_custom_delivery_and_adds_review_dependencies(self):
        project = self.root / "partial"
        custom = project / "tools/check_delivery.py"
        custom.parent.mkdir(parents=True)
        original = b"# project-specific delivery\n"
        custom.write_bytes(original)
        self.cli(SKILL / "scripts/init.py", project, "--upgrade", "--github-ci")
        self.assertEqual(custom.read_bytes(), original)
        self.assertTrue((project / REVIEW).is_file())
        self.cli(project / BEHAVIOR, "list")
        self.assertIn("inventory pending", self.cli(project / REVIEW, "--root", project, "run", code=1))
        policy = project / "tools/feature-audit.json"
        audit = json.loads(policy.read_bytes())
        audit["inventory"] = "reviewed"
        policy.write_text(json.dumps(audit), encoding="utf-8")
        self.cli(project / REVIEW, "--root", project, "run")

    def test_package_and_ci(self):
        for name in ("review_gates.py","gate_runtime.py","gate_mutations.py","release_features.py",
                     "entry_observation.py","feature_evidence.py","feature_registry.py",
                     "active_features.py","evidence_contract.py","scenario_review.py","review_storage.py"):
            self.assertEqual((DOCS/name).read_text(encoding="utf-8"),
                             (self.root/"tools"/name).read_text(encoding="utf-8"),name)
        for file in [self.root/".github/workflows/harnessess.yml",ROOT/".github/workflows/test.yml"]:
            workflow = file.read_text(encoding="utf-8")
            self.assertEqual(workflow.count("tools/review_gates.py run"),1)
            self.assertEqual(workflow.count("tools/verify_behavior.py run --behavior-only"),1)
        self.project()
        solo = self.root / "separate-docs-review"
        shutil.copytree(DOCS, solo, ignore=shutil.ignore_patterns("tests","__pycache__"))
        (self.root / BEHAVIOR).rename(self.root/"unused.py")
        self.assertIn("DETECTED optional",self.cli(solo/"review_gates.py","--root",self.root,"run"))
        self.assertIn("0 feature gate observations",self.cli(REVIEW,"run"))
        self.assertIn("3 feature gate observations",self.cli(REVIEW,"run","--full"))
        self.save("tools/workflow-gates.json",{"document-scan":False})
        self.assertIn("feature disabled: document-scan",self.cli(REVIEW,"run",code=1))
        self.assertIn("feature disabled: document-scan",self.cli(solo/"review_gates.py","run",code=1))


if __name__ == "__main__":
    unittest.main()
