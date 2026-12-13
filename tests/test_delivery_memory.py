"""Exercise the actual installed delivery CLI against a small Git project."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "skills/harnessess/scripts/init.py"
TOOL = "tools/check_delivery.py"
FILE = "docs/exec-plans/changes/download.json"
SESSION = ".harnessess/deliveries/download.json"
REVIEW = dict(by="Implementation reviewer", reference="Original review 2",
              observed="Checked the original download response and both exit codes", verdict="pass")


class DeliveryMemoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.env = dict(os.environ, PYTHONUTF8="1", CI="false", GITHUB_ACTIONS="false")
        self.run_cli(sys.executable, "-B", str(INIT), str(self.root))
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.email=fixture@example.invalid", "-c", "user.name=Tester", "commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.row = dict(id="download", kind="change", basis="Owner requested local export",
                        expect="Download is available", command=["python", "-B", "probe.py"],
                        surface="cli", test="probe.py", old_failure="download unavailable")
        self.write("probe.py", "from pathlib import Path\n"
                   "assert Path('ready.txt').exists(), 'download unavailable'\nprint('Download is available')\n")
        self.write("ready.txt", "v1")
        self.write("brief.md", "Allow downloads.\nEnable local export.\n")
        self.write("docs/product-specs/report.md", "~~~harness-acceptance\n" + json.dumps([self.row]) + "\n~~~\n")

    def write(self, name, value):
        (self.root / name).write_text(value, encoding="utf-8")

    def read(self, name=FILE):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def git(self, *args):
        return self.run_cli("git", *args)

    def run_cli(self, *args, ok=True, stdin=""):
        result = subprocess.run(args, cwd=self.root, env=self.env, input=stdin, capture_output=True, encoding="utf-8")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, out)
        return out

    def cli(self, *args, **kwargs):
        return self.run_cli(sys.executable, "-B", TOOL, *args, **kwargs)

    def create(self, size="large"):
        result = self.cli("create", FILE, "--work-item", "Local download", "--type", "change", "--size", size,
                          "--scenario", "download", "--source", "brief.md:1", "--decision", "brief.md:2",
                          "--implementer", "Builder", "--scope-note", "First release")
        return re.search(r"Scope ID: (\w+)", result)[1]

    def confirm(self, scope, **kwargs):
        self.write("answer.md", "确认 " + scope + "\n")
        return self.cli("confirm", FILE, "--source", "answer.md:1",
                        "--by", "Project owner", "--reference", "Original answer", **kwargs)

    def plan(self):
        scope = self.create()
        self.confirm(scope)
        self.cli("plan-review", FILE, "--scope", scope, "--by", "Plan reviewer", "--reference", "Original review 1",
                 "--observed", "Checked scope and command against original answer", "--verdict", "pass")
        self.cli("plan", FILE)
        return scope

    def test_workflow(self):
        if "memory" not in self.cli("--help"):
            self.fail("delivery memory entry missing")
        scope = self.plan()
        data = self.read()
        self.assertEqual(data["base"], self.base)
        self.assertEqual(data["change"], ["download"])
        self.assertEqual(data["evidence"], {"download": {"surface": "cli"}})
        self.assertEqual(data["reviews"]["plan"]["scope"], scope)
        query = self.cli("memory", "--scenario", "download")
        for word in ("Allow downloads.", "brief.md:1", "Enable local export.", "docs/product-specs/report.md", FILE):
            self.assertIn(word, query)
        self.assertEqual(self.read(), data)
        out = self.review()
        self.assertEqual(out.count("RUN ("), 2, out)
        self.assertIn("Delivery evidence:", out)
        self.assertIn("baseline(", out)
        result = self.read()["reviews"]["implementation"]
        self.assertEqual(result["scope"], scope)
        self.assertIn("Implementation ID: " + result["implementation"], out)
        sessions = self.read(SESSION)["commands"]["download"]
        self.assertEqual([sessions[p][0]["exit"] for p in ("before","after")], [1,0])
        self.assertIn("download unavailable", sessions["before"][0]["output"])
        self.assertEqual(self.cli("verify", FILE).count("RUN ("), 2)
        print("Observed source references, generated receipt and review-bound verification")

    def test_source_and_independence(self):
        scope = self.create()
        before = self.read()
        self.assertIn("already exists", self.cli("create", FILE, ok=False))
        self.assertEqual(before, self.read())
        self.confirm("0000000000000000", ok=False)
        self.assertEqual(before, self.read())
        self.confirm(scope)
        self.cli("plan-review", FILE, "--scope", scope, "--by", "builder", "--reference", "Original review 1",
                 "--observed", "Read the source", "--verdict", "pass", ok=False)
        self.assertNotIn("reviews", self.read())
        self.write("brief.md", "Decision changed.\n")
        self.assertIn("source", self.cli("plan", FILE, ok=False))
        self.assertIn("STALE", self.cli("memory", "--scenario", "download", ok=False))
        self.cli("memory", "--scenario", "nonexistent", ok=False)

    def test_short_answer_bound_to_selected_line(self):
        scope = self.create("medium")
        self.write("answer.md", f"Scope ID: {scope}\n确认\nScope ID: 0000000000000000\n确认\n")
        for line, ok in ((4, False), (2, True)):
            self.cli("confirm", FILE, "--source", f"answer.md:{line}", "--by", "Owner",
                     "--reference", "Selected reply", ok=ok)
            self.assertEqual("confirmation" in self.read(), ok)
        self.cli("plan", FILE)

    def test_mixed_preserve_command(self):
        kept = dict(self.row, id="existing", kind="preserve")
        self.write("docs/product-specs/existing.md", "~~~harness-acceptance\n" + json.dumps([kept]) + "\n~~~\n")
        self.cli("create", FILE, "--work-item", "mixed", "--type", "change", "--size", "small",
                 "--scenario", "download", "--scenario", "existing")
        self.assertEqual(self.read()["evidence"]["existing"]["surface"], "cli")
        self.assertEqual(self.read()["preserve"], ["existing"])

    def test_custom_cli_not_paired_with_new_helper(self):
        helper = self.root / "tools/delivery_memory.py"
        helper.rename(self.root / "outside-template.py")
        self.write(TOOL, "# Project-owned delivery tool\n")
        self.run_cli(sys.executable, "-B", str(INIT), str(self.root), "--upgrade")
        self.assertFalse(helper.exists())
        self.assertEqual((self.root / TOOL).read_text(encoding="utf-8"), "# Project-owned delivery tool\n")

    def test_review_cannot_reuse_changed_inputs(self):
        self.plan()
        for file in ("ready.txt", SESSION):
            self.review(file)
            self.assertNotIn("implementation", self.read()["reviews"])
            self.write("ready.txt", "v1")

    def review(self, file=None, override=None):
        proc = subprocess.Popen([sys.executable, "-B", TOOL, "verify", FILE, "--review-stdin"],
                                cwd=self.root, env=self.env, text=True, encoding="utf-8", stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        with proc:
            output = []
            for line in proc.stdout:
                output.append(line)
                if "Implementation ID:" in line:
                    break
            self.assertIn("Implementation ID:", "".join(output))
            if file:
                self.write(file, "changed")
            msg = dict(REVIEW, implementation=output[-1].split()[-1])
            msg.update(override or {})
            response = proc.communicate(json.dumps(msg) + "\n", timeout=30)[0]
            if not file and not override:
                self.assertEqual(proc.returncode, 0, response)
                return "".join(output) + response
            self.assertNotEqual(proc.returncode, 0, response)
            self.assertNotIn("Delivery evidence:", response)
            self.assertNotIn("implementation", self.read()["reviews"])

    def test_missing_or_duplicate_reviewer(self):
        self.plan()
        for reply in ("", "{}"):
            self.cli("verify", FILE, "--review-stdin", stdin=reply, ok=False)
            self.assertNotIn("implementation", self.read()["reviews"])
        for change in ({"by": "Plan reviewer"}, {"by": "Builder"}, {"verdict": "fail"}, {"implementation": "old"}):
            self.review(override=change)
        self.assertIn("pending independent implementation review", self.cli("verify", FILE, ok=False))

    def test_preview_draft_and_feature_history(self):
        receipt = dict(work_item="A draft", type="bugfix", change=["download"], preserve=[],
                       features=["reports"], size="large", risks=["prior-promise"],
                       implementer="Builder", scope_note="One change",
                       decisions=[dict(file="brief.md", quote="Allow downloads.",
                                       decision="Enable local export.", covers=["download"])])
        draft = dict(receipt=receipt, scenarios=[dict(self.row, expect="Old scope")])
        self.cli("create", FILE, "--draft", "-", stdin=json.dumps(draft), ok=False)
        draft["scenarios"] = [self.row]
        receipt["confirmation"] = {"by": "previous"}
        self.cli("create", FILE, "--draft", "-", stdin=json.dumps(draft), ok=False)
        del receipt["confirmation"]
        self.assertFalse((self.root / FILE).exists())
        self.cli("create", FILE, "--draft", "-", stdin=json.dumps(draft))
        self.assertEqual(self.read(), dict(receipt, base=self.base))
        self.write("tools/feature-catalog.json", json.dumps({"reports": {"name": "Report download"}}))
        self.assertIn("Report download", self.cli("memory", "--feature", "reports"))
        self.assertIn("brief.md:1", self.cli("memory", "--work-item", "A draft"))
        old = self.root / "docs/exec-plans/completed/receipts/first.json"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text(json.dumps(dict(receipt, work_item="Historical download")), encoding="utf-8")
        self.assertIn("Historical download", self.cli("memory", "--scenario", "download"))
        self.cli("create", "../invalid.json", "--draft", "-", stdin=json.dumps(draft), ok=False)

    def test_small_medium_and_ci(self):
        self.cli("create", FILE, "--type", "bugfix", "--work-item", "fix",
                 "--size", "small", "--scenario", "download", "--evidence", "download=ui", ok=False)
        self.cli("create", FILE, "--type", "bugfix", "--work-item", "fix",
                 "--size", "small", "--scenario", "download")
        self.cli("plan", FILE)
        self.assertNotIn("confirmation", self.read())
        self.assertNotIn("reviews", self.read())
        (self.root / FILE).rename(self.root / "docs/exec-plans/changes/first.json")
        scope = self.create(size="medium")
        self.confirm(scope)
        self.cli("plan", FILE)
        self.env["CI"] = "true"
        self.assertIn("ordinary verification", self.cli("verify", FILE, "--review-stdin", ok=False))
        self.env["CI"] = "false"
        self.review()
        self.assertNotIn("plan", self.read()["reviews"])
        self.env["CI"] = "true"
        self.assertEqual(self.cli("verify", FILE).count("RUN ("), 2)


if __name__ == "__main__":
    unittest.main()
