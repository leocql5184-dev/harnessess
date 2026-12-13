"""Exercise the standalone and packaged Grill Me entry points in disposable projects."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"
DISPATCH = SKILL / "assets/project/tools/grill_me.py"
ORIGINAL = SKILL / "assets/project/docs/references/matt-pocock/grilling.md"


class InterviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.original = ORIGINAL.read_text(encoding="utf-8").strip()

    def cli(self, script, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *args], cwd=self.root,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout.strip() if expected == 0 else result.stderr.strip()

    def test_size_and_interruption(self):
        if self.cli(DISPATCH, "--event", "small") == self.original:
            self.fail("small changes still start the full interview")
        for entry in (DISPATCH, ROOT / "tools/grill_me.py"):
            with self.subTest(entry=entry):
                self.assertEqual(self.cli(entry, "--event", "small"), "skip")
                self.assertEqual(self.cli(entry, "--event", "medium"), "skip")
                self.assertEqual(self.cli(entry, "--event", "large"), self.original)
                self.assertEqual(self.cli(entry), self.original)
                for event in ("requested", "many", "major"):
                    self.assertEqual(self.cli(entry, "--event", event), self.original)
                self.assertEqual(self.cli(entry, "--event", "answer", "--active"), "continue")
                for _ in range(2):
                    self.assertEqual(self.cli(entry, "--event", "interrupt", "--active"), self.original)
                self.assertEqual(self.cli(entry, "--event", "end", "--active"), "stop")
                for event in ("interrupt", "answer"):
                    self.assertEqual(self.cli(entry, "--event", event), "skip")
                self.assertIn("invalid choice", self.cli(entry, "--event", "unknown", expected=2))
        print("Grill Me: small skipped, many and major dispatched, answer continued, two interruptions restarted")

    def test_standalone_and_disabled_gate(self):
        project = self.root / "project"
        self.cli(SKILL / "scripts/init.py", project)
        page = project / "docs/ACCEPTANCE.md"
        for source in (SKILL / "SKILL.md", page):
            text = source.read_text(encoding="utf-8")
            for rule in ("小改动跳过", "单项影响大", "插话", "正常回答", "--event interrupt --active"):
                self.assertIn(rule, text)
        entry = project / "tools/grill_me.py"
        self.assertEqual(self.cli(entry, "--event", "small"), "skip")
        self.assertEqual(self.cli(entry, "--event", "interrupt", "--active"), self.original)
        gates = project / "tools/workflow-gates.json"
        local = json.loads(gates.read_bytes())
        local["grill-me"] = False
        gates.write_text(json.dumps(local), encoding="utf8")
        for args in ((), ("--event", "major"), ("--event", "large"), ("--event", "interrupt", "--active")):
            self.assertIn("feature disabled: grill-me", self.cli(entry, *args, expected=1))
        page.write_text("Team interview policy", encoding="utf8")
        self.cli(SKILL / "scripts/init.py", project, "--upgrade")
        self.assertEqual(page.read_text(encoding="utf8"), "Team interview policy")
        self.assertFalse(json.loads(gates.read_bytes())["grill-me"])


if __name__ == "__main__":
    unittest.main()
