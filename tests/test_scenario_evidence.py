"""End-to-end tests of the installed commands, original terminal sessions and retention."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "skills/harnessess/scripts/init.py"
REVIEW = "tools/review_gates.py"
PROBE = """import json, os, subprocess, sys
from pathlib import Path
key = os.environ['HARNESS_SCENARIO']
enabled = json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_bytes())[sys.argv[1]]
with Path('calls').open('a') as log:
    print(key, enabled, file=log)
if Path('interrupt').exists():
    os._exit(8)
cmd = [sys.executable, 'product.py', key, str(enabled)]
result = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
out = Path(os.environ['HARNESS_EVIDENCE_DIR'])
assert not list(out.iterdir())
(out/'trace.json').write_text(json.dumps([dict(action='request '+key,result=result)]))
print(result)
"""
PRODUCT = """import sys
print('allowed' if sys.argv[2]=='True' else 'denied')
"""


class ScenarioEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.TemporaryDirectory()
        self.addCleanup(self.base.cleanup)
        self.root = Path(self.base.name).resolve()
        self.out = self.root / ".harnessess/evidence"
        self.env = dict(os.environ, CI="false", GITHUB_ACTIONS="false", PYTHONUTF8="1")
        self.command(INIT, self.root)
        self.write("probe.py", PROBE)
        self.write("product.py", PRODUCT)
        self.write("config/feature-gates.json", dict(export=True, upload=True))
        rows = {}
        for key in ("export", "hint", "upload"):
            self.write(key+".txt", "example")
            rows[key] = dict(name=key, state="released", surface="cli", entry="Request sample via product.py",
                             method="Inspect the actual product output", entry_programs=["product.py"],
                             probe="probe.py", inputs=[key+".txt"], on="allowed", off="denied")
        rows["hint"]["scenario_of"] = "export"
        self.write("tools/feature-catalog.json", rows)

    def write(self, name, value):
        (self.root / name).write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def command(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env=self.env,
                           capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout+p.stderr)
        return p.stdout+p.stderr

    def read(self):
        return json.loads((self.out/"bundle.json").read_bytes())

    def check(self, expected, *args, code=0):
        self.write("calls", "")
        result = self.command(REVIEW, "run", *args, code=code)
        data = self.read()
        calls = (self.root/"calls").read_text().splitlines()
        self.assertEqual(calls, [key+" "+value for key in expected for value in ("True", "False")])
        self.assertEqual(data["selected"], expected)
        print("run", *args, "exit", code, "observed", calls, "status", data["review_status"])
        if code:
            print(result[-350:])
            return data
        self.assertEqual(set(data["features"]), set(expected))
        self.assertEqual(data["review_status"], "passed")
        for key in expected:
            item = data["results"][key]
            self.assertEqual(item["id"], data["id"])
            folder = self.out/key/item["digest"]
            for state, value in [("on", "allowed"), ("off", "denied")]:
                session = json.loads((folder/(state+"-terminal-session.json")).read_bytes())["commands"][0]
                self.assertEqual(session["stdout"].strip(), value)
                self.assertEqual(session["exit"],0)
                self.assertIn(key,session["argv"])
        return data

    def test_modes(self):
        if not (self.root/"tools/scenario_review.py").exists():
            self.fail("scenario evidence entry missing")
        all_keys = ["export","hint","upload"]
        first = self.check(all_keys)
        self.check([])
        self.write("hint.txt","changed")
        update = self.check(["hint"])
        self.assertEqual(first["results"]["export"], update["results"]["export"])
        self.assertFalse((self.out/"hint"/first["features"]["hint"]["digest"]).exists())
        self.check(["export","hint"], "--feature","export")
        full = self.check(all_keys, "--full")
        self.assertIn("on-terminal-session.json", (self.out/"index.html").read_text(encoding="utf-8"))
        self.assertNotEqual(first["id"],full["id"])
        self.assertEqual(len(list(self.out.glob("*/*/record.json"))),3)
        self.assertEqual(len(list((self.root/"docs/evidence/features").glob("*/*/record.json"))),3)
        self.write("product.py", PRODUCT.replace("'denied'", "'allowed'"))
        failed = self.check(["export","hint"],"--feature","export", code=1)
        self.assertEqual(failed["review_status"], "failed")
        self.assertNotIn("export",failed["features"])
        self.assertEqual(failed["results"]["export"]["status"],"failed")
        self.assertIn("allowed", (self.out/"index.html").read_text(encoding="utf-8"))
        self.assertNotIn("export", json.loads((self.root/"tools/active-evidence.json").read_bytes()))
        self.write("product.py",PRODUCT)
        self.check(["export","hint"])
        snapshot = (self.out/"bundle.json").read_bytes()
        preview = json.loads(self.command(REVIEW,"history-preview"))
        self.assertEqual(preview["mode"],"preview")
        self.assertEqual((self.out/"bundle.json").read_bytes(), snapshot)
        print("Observed fresh targeted and full runs, incremental selection and failed replacement")

    def test_protected_references_and_corruption(self):
        first = self.check(["export","hint","upload"])
        keep = self.out/"export"/first["features"]["export"]["digest"]
        changed = self.out/"hint"/first["features"]["hint"]["digest"]
        self.write("docs/source.md", "original "+str(keep))
        (changed/"on-terminal-session.json").write_text("edited")
        self.check(["hint"])
        self.assertTrue((changed/"on-terminal-session.json").exists())
        self.check(["export","hint"],"--feature","export")
        self.assertTrue((keep/"record.json").exists())
        self.assertEqual(len(list((self.out/"upload").iterdir())),1)
        self.assertIn("unknown or retired",self.command(REVIEW,"run","--feature","absent",code=1))

    def test_interrupt_requires_new_measurement(self):
        self.check(["export","hint","upload"])
        # Wait for the actual child, not the runner's pre-launch log. A process already
        # started on Windows can outlive the killed coordinator and race the retry.
        self.write("probe.py", """import time
from pathlib import Path
Path('probe-started').touch()
for _ in range(300):
    if Path('probe-stop').exists():
        Path('probe-stopped').touch()
        raise SystemExit(8)
    time.sleep(0.05)
raise SystemExit('test coordinator did not signal stop')
""")
        def wait_for(marker):
            deadline = time.monotonic() + 10
            while not (self.root/marker).exists():
                self.assertLess(time.monotonic(), deadline, marker)
                time.sleep(0.025)
        proc = subprocess.Popen([sys.executable,"-B",REVIEW,"run","--full"],cwd=self.root,env=self.env,
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            self.assertIn("checking feature",proc.stdout.readline())
            self.assertTrue(proc.stdout.readline().startswith("RUN "))
            wait_for("probe-started")
            self.assertEqual(self.read()["review_status"],"running")
            self.assertEqual(self.read()["features"],{})
            self.assertNotIn("已实测", (self.out/"index.html").read_text(encoding="utf-8"))
        finally:
            proc.kill()
            (self.root/"probe-stop").touch()
            proc.communicate(timeout=10)
        wait_for("probe-stopped")
        self.assertEqual(self.read()["review_status"],"running")
        self.assertEqual(self.read()["features"],{})
        self.write("probe.py",PROBE)
        self.check(["export","hint","upload"])

    def test_shared_gate_and_isolated_dependencies(self):
        self.check(["export","hint","upload"])
        self.write("config/feature-gates.json",dict(export=True,hint=True,upload=True))
        self.assertIn("shares the parent gate",self.command(REVIEW,"run",code=1))
        self.assertEqual(self.read()["review_status"],"blocked")
        self.assertEqual(self.read()["features"],{})

    def test_protect_edited_report(self):
        self.check(["export","hint","upload"])
        (self.out/"index.html").write_text("personally edited")
        self.assertIn("edited index.html",self.command(REVIEW,"run",code=1))
        self.assertEqual((self.out/"index.html").read_text(),"personally edited")

    def test_live_only_and_model_review(self):
        catalog = json.loads((self.root/"tools/feature-catalog.json").read_bytes())
        catalog["upload"].update(state="development",interactive=True)
        catalog["export"]["model_check"]=dict(reason="special output", criterion="read both response strings")
        self.write("config/feature-gates.json", dict(export=True,upload=False))
        self.write("tools/feature-catalog.json",catalog)
        self.command(REVIEW,"run")
        pending = self.read()
        self.assertEqual(pending["deferred"],["upload"])
        self.assertEqual(pending["review_status"],"pending")
        self.assertEqual(pending["selected"],["export","hint"])
        item=pending["results"]["export"]
        self.write("review.json", {"export":dict(verdict="pass", digest=item["active"],
                    criterion="read both response strings",model="test reviewer",
                    artifact="on-terminal-session.json", observation="allowed when enabled, denied when disabled")})
        self.command(REVIEW,"activate","--model-reviews","review.json")
        self.check([])
        self.check(["upload"],"--feature","upload")
        self.command(REVIEW,"run","--full")
        self.assertEqual(self.read()["selected"],["export","hint","upload"])

    def test_disconnected_noninteractive_scenario_and_release(self):
        self.check(["export","hint","upload"],"--release")
        self.write("config/feature-gates.json", dict(export=True,upload=False))
        self.assertIn("released gate is off",self.command(REVIEW,"run",code=1))
        self.assertEqual(self.read()["features"],{})
        self.write("config/feature-gates.json", dict(export=True,upload=True))
        self.check(["export","hint","upload"])
        self.check([])
        self.assertIn("上次原件",(self.out/"index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
