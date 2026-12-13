"""Black-box checks for the verification command shipped to a fresh project."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
INIT = REPO / "skills/harnessess/scripts/init.py"
PROBE = """import json, os, subprocess, sys
from pathlib import Path
active = json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())[sys.argv[1]]
p = subprocess.run([sys.executable, 'product.py', str(active)], capture_output=True, text=True)
if p.returncode:
    raise SystemExit('broken executable')
seen = p.stdout.strip()
if not active and seen == 'delivered':
    raise SystemExit('delivered while off')
if active and seen == 'blocked':
    raise SystemExit('blocked while on')
steps = [dict(action='Request sample', result=seen)]
(Path(os.environ['HARNESS_EVIDENCE_DIR'])/'trace.json').write_text(json.dumps(steps))
print(seen)
"""


class GateMutationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = dict(os.environ, PYTHONUTF8="1", CI="false", GITHUB_ACTIONS="false")
        self.call(sys.executable, "-B", INIT, self.root)
        self.source = self.root / "product.py"
        self.source.write_text("import sys\nprint('delivered' if sys.argv[1] == 'True' else 'blocked')\n")
        self.probe = self.root / "probe.py"
        self.probe.write_text(PROBE)
        self.plan = {"file":"product.py", "find":"sys.argv[1] == 'True'", "cases":{
            "always-on":{"state":"off", "replace":"True", "diagnostic":"delivered while off"},
            "always-off":{"state":"on", "replace":"False", "diagnostic":"blocked while on"}}}
        self.feature = dict(name="Report", state="released", probe="probe.py", surface="cli",
                            entry="Sample request via product.py", entry_programs=["product.py"],
                            on="delivered", off="blocked", method="Request a sample report", mutations=self.plan)
        self.save("config/feature-gates.json", {"report": True})
        self.save("tools/harness-suite.json", dict(stage="active", commands=[["python", "-V"]]))
        self.save_catalog()

    def save(self, name, data):
        (self.root / name).write_text(json.dumps(data), encoding="utf-8")

    def save_catalog(self):
        self.save("tools/feature-catalog.json", {"report": self.feature})

    def call(self, *args, code=0):
        p = subprocess.run(args, cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def verify(self, *args, code=0):
        return self.call(sys.executable, "-B", "tools/verify_behavior.py", *args, code=code)

    def test_manual_and_incremental(self):
        first = self.verify("run")
        if "PASS mutations report" not in first:
            self.fail("registered gate mutations were not exercised")
        self.assertIn("2 detected", first)
        self.assertIn("2 feature gate observations", first)
        (self.root / "unrelated.txt").write_text("unrelated")
        again = self.verify("run")
        self.assertIn("SKIP mutations report", again)
        self.assertIn("0 feature gate observations", again)
        self.assertIn("2 detected", self.verify("mutate", "--feature", "report"))
        self.assertIn("no active mutation registration", self.verify("mutate", "--feature", "absent", code=1))
        self.source.write_text(self.source.read_text() + "# changed gate\n")
        self.assertIn("2 detected", self.verify("run"))
        self.probe.write_text(PROBE + "# changed test\n")
        self.assertIn("2 detected", self.verify("run"))
        self.plan["cases"]["always-on"]["replace"] = "bool(1)"
        self.save_catalog()
        self.assertIn("2 detected", self.verify("run"))
        print("Gate mutations reran for changed inputs and preserved both ordinary observations")

    def test_survivor_and_unrelated_errors(self):
        data = self.source.read_bytes()
        self.probe.write_text(PROBE.replace("if not active and", "if False and"))
        self.assertIn("mutation survived", self.verify("run", code=1))
        self.assertIn("mutation survived", self.verify("run", code=1))
        self.probe.write_text(PROBE)
        self.plan["cases"]["always-on"]["replace"] = "invalid syntax"
        self.save_catalog()
        self.assertIn("unexpected failure", self.verify("mutate", code=1))
        self.plan["cases"]["always-on"]["replace"] = "True"
        self.plan["cases"]["always-on"]["diagnostic"] = "wrong reason"
        self.save_catalog()
        self.assertIn("unexpected failure", self.verify("mutate", code=1))
        self.probe.write_text("raise SystemExit('delivered while off')")
        self.assertIn("clean probe failed", self.verify("mutate", code=1))
        self.assertEqual(self.source.read_bytes(), data)
        self.assertEqual(json.loads((self.root / "config/feature-gates.json").read_bytes()), {"report": True})

    def test_invalid_target(self):
        self.feature["inputs"] = ["./probe.py"]
        for path in ("probe.py", "../product.py", "./probe.py"):
            self.plan["file"] = path
            self.save_catalog()
            self.assertIn("declared product file", self.verify("mutate", code=1))
        self.feature.pop("inputs")
        self.plan["file"] = "product.py"
        self.source.write_text(self.source.read_text() * 2)
        self.save_catalog()
        self.assertIn("match exactly once", self.verify("mutate", code=1))

    def test_ci_uses_base_even_on_fresh_runner(self):
        self.verify("activate")
        self.call("git", "init", "-q")
        self.call("git", "add", ".")
        self.call("git", "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
        base = self.call("git", "rev-parse", "HEAD").strip()
        self.env.update(CI="true", GITHUB_ACTIONS="true", GITHUB_EVENT_PATH=str(self.root / "event.json"))
        self.save("event.json", {"before": base})
        self.assertIn("SKIP mutations report", self.verify("run"))
        self.save("event.json", {"pull_request": {"base": {"sha": base}}})
        self.probe.write_text(PROBE + "# changed test\n")
        self.verify("activate")
        self.assertIn("2 detected", self.verify("run"))


if __name__ == "__main__":
    unittest.main()
