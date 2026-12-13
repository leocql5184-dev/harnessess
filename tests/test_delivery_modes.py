"""Exercise installation readback and the CI split through generated project commands."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "skills/harnessess/scripts/init.py"
DELIVERY = "tools/check_delivery.py"


class DeliveryModesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        for name in ("GITHUB_EVENT_PATH", "GITHUB_SHA", "HARNESS_EVIDENCE_VERSION", "HARNESS_EVIDENCE_TARGET", "CI"):
            self.env.pop(name, None)

    def cli(self, *args, code=0):
        process = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env=self.env,
                                 capture_output=True, encoding="utf8")
        self.assertEqual(code, process.returncode, process.stdout + process.stderr)
        return process.stdout + process.stderr

    def test_delivery_modes(self):
        log = self.cli(INIT, self.root, "--github-ci")
        for workflow in [ROOT/".github/workflows/test.yml", self.root/".github/workflows/harnessess.yml"]:
            source = workflow.read_text(encoding="utf8")
            if "HARNESS_RELEASE_ENABLED" not in source or "review_gates.py run --release" in source:
                self.fail("ordinary CI still forces release verification")
            self.assertEqual(source.count("tools/review_gates.py run"), 1)
            self.assertEqual(source.count("tools/verify_behavior.py run --behavior-only"), 1)
            self.assertIn("refs/tags/harnessess-release-", source)
            self.assertIn("vars.HARNESS_RELEASE_ENABLED == 'true' && github.event_name == 'deployment_status'", source)
            self.assertIn("actions/cache/restore@", source)
            self.assertIn("actions/cache/save@", source)
            self.assertIn("harnessess-daily-", source)
            self.assertIn("harnessess-feature-evidence", source)
        self.assertIn("Installation verified", log)
        self.assertIn("Runtime: unverified", log)
        self.assertIn("docs/FEATURES.md", self.cli(DELIVERY, "status", "--daily"))
        self.assertNotIn("Current release:", self.cli(DELIVERY, "status", "--daily"))
        self.assertIn("Current release:", self.cli(DELIVERY, "status"))
        self.assertTrue((self.root/"docs/FEATURES.md").is_file())
        src, dest = self.root/"source", self.root/"installed"
        src.mkdir()
        dest.mkdir()
        product = b"hello\n"
        (src/"product.txt").write_bytes(product)
        (dest/"product.txt").write_bytes(product)
        check = [DELIVERY, "installed", "--source", src, "--installed", dest, "--file", "product.txt"]
        smoke = [*check, "--expect", "HELLO", "--probe", "python", "readback.py"]
        # Simulate a persistent service. Reading the current file again would hide a pending reload.
        (dest/"readback.py").write_text(
            "import hashlib,json\nfrom pathlib import Path\nb=Path('loaded').read_bytes()\n"
            "print(json.dumps(dict(loaded={'product.txt':hashlib.sha256(b).hexdigest()},"
            "observed=b.decode().strip().upper())))\n", encoding="utf8")
        self.assertIn("Runtime: unverified", self.cli(*check))
        (dest/"loaded").write_bytes(b"previous")
        before = self.cli(*smoke, code=1)
        print(before.strip())
        self.assertIn("Runtime: reload required", before)
        (dest/"loaded").write_bytes(product)
        after = self.cli(*smoke)
        print(after.strip())
        self.assertIn("Runtime: verified", after)
        self.assertIn(hashlib.sha256(product).hexdigest(), after)
        (dest/"product.txt").write_bytes(b"altered")
        self.assertIn("installed file differs", self.cli(*smoke, code=1))
        print("Verified daily CI, optional release and installed runtime evidence")

    def test_daily_restore_and_isolated_publication(self):
        from test_scenario_evidence import ScenarioEvidenceTest
        project = ScenarioEvidenceTest()
        self.addCleanup(project.doCleanups)
        project.setUp()
        project.env.update(GITHUB_ACTIONS="true", HARNESS_CI_DAILY_CACHE="true", CI="true",
                           HARNESS_EVIDENCE_VERSION="a"*40, HARNESS_EVIDENCE_TARGET="candidate")
        project.command("tools/review_gates.py", "activate")
        page = (project.root/"docs/FEATURES.md").read_bytes()
        archive = project.root/"docs/DEPLOYED_FEATURES.md"
        initial = archive.read_bytes()
        keys = ["export", "hint", "upload"]
        daily = project.check(keys)
        project.check([])
        bad = project.out/"export"/daily["features"]["export"]["digest"]/"on-terminal-session.json"
        bad.write_bytes(b"corrupt")
        project.check(["export"])
        (project.out/"bundle.json").write_bytes(b"corrupt")
        project.check(keys)
        publish = ["tools/verify_behavior.py", "publish", "--deployment", "receipt.json",
                   "--bundle", project.out, "--require-release"]
        self.assertIn("fresh release run", project.command(*publish, code=1))
        project.env.update(HARNESS_EVIDENCE_TARGET="production", HARNESS_CI_DAILY_CACHE="false")
        first = project.check(keys, "--release")
        current = project.check(keys, "--release")
        self.assertNotEqual(first["id"], current["id"])
        items = {k:dict(v, by="Offline reviewer", observed="Observed allowed and denied commands")
                 for k, v in current["features"].items()}
        receipt = dict(status="success", version="a"*40, target="production",
                       reference="https://example.org/deploy/1", features=items)
        for override in (dict(status="failure"), dict(version="b"*40), dict(target="staging")):
            project.write("receipt.json", dict(receipt, **override))
            print(project.command(*publish, code=1).strip())
            self.assertEqual(archive.read_bytes(), initial)
        project.write("receipt.json", receipt)
        project.write(".harnessess/evidence/bundle.json", dict(current, id=first["id"]))
        self.assertIn("another review run", project.command(*publish, code=1))
        project.write(".harnessess/evidence/bundle.json", current)
        print(project.command(*publish).strip())
        self.assertNotEqual(archive.read_bytes(), initial)
        self.assertEqual((project.root/"docs/FEATURES.md").read_bytes(), page)

    def test_untrusted_and_incomplete_readback(self):
        self.cli(INIT, self.root)
        dest = self.root/"installed"
        dest.mkdir()
        (dest/"x").write_bytes(b"expected")
        (self.root/"x").write_bytes(b"expected")
        check = [DELIVERY, "installed", "--source", self.root, "--installed", dest]
        self.assertIn("unsafe", self.cli(*check, "--file", "../x", code=1))
        for script in ["print('PASS')", "print('{}')", "raise SystemExit(7)",
                       "print('{\"loaded\":{},\"observed\":\"ok\"}')",
                       "from pathlib import Path; Path('x').write_bytes(b'changed'); print('{}')"]:
            p = self.cli(*check, "--file", "x", "--expect", "ok", "--probe", "python", "-c", script, code=1)
            self.assertNotIn("Runtime: verified", p)


if __name__ == "__main__":
    unittest.main()
