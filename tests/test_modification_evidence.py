"""Exercise the modification gate through a newly initialized project's public CLI."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
import shutil


ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "docs/exec-plans/changes/retry.json"


class ModificationEvidenceTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "skills/harnessess/assets/project/tools"))
        try:
            from verify_behavior import checkout_directory
        except ImportError:
            checkout_directory = tempfile.TemporaryDirectory
        finally:
            sys.path.pop(0)
        directory = checkout_directory(prefix="evidence-")
        self.project = Path(directory.__enter__())
        self.addCleanup(directory.__exit__, None, None, None)
        self.call(sys.executable, ROOT / "skills/harnessess/scripts/init.py", ".")
        self.call("git", "init", "-q")
        (self.project / "app.py").write_text("def retry(): return 2\n")
        self.call("git", "add", ".")
        self.call("git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline")
        self.base = self.call("git", "rev-parse", "HEAD").stdout.strip()
        self.spec = dict(id="retry", kind="change", basis="retry should save once", expect="Saved one row",
                         test="check.py", command=["python", "check.py"], old_failure="duplicate row")
        self.data = dict(type="bugfix", work_item="Retry saves twice", implementer="Fixture developer", change=["retry"], base=self.base)

    def call(self, *args, check=True):
        result = subprocess.run(args, cwd=self.project, capture_output=True, encoding="utf-8", errors="replace",
                                env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
        if check:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result

    def tool(self, *args, check=True):
        return self.call(sys.executable, "-B", "tools/check_delivery.py", *args, check=check)

    def prepare_repair(self):
        (self.project / "docs/product-specs/retry.md").write_text(
            "~~~harness-acceptance\n" + json.dumps([self.spec]) + "\n~~~\n", encoding="utf-8")
        (self.project / "check.py").write_text(
            "from app import retry\ncount=retry()\nprint('retry -> rows',count)\nassert count == 1, 'duplicate row'\n")
        (self.project / "app.py").write_text("def retry(): return 1\n")
        self.save()

    def save(self):
        file = self.project / RECEIPT
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(self.data), encoding="utf-8")

    def report(self):
        result = self.tool("status", RECEIPT)
        line = next(line for line in result.stdout.splitlines() if line.startswith("Modification evidence: "))
        return Path(line.removeprefix("Modification evidence: ")).read_text(encoding="utf-8")

    def attachment(self, phase, suffix, colors):
        path = self.project / "docs/evidence/changes/retry/retry" / (phase + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        original = ROOT/"docs/evidence/workflow-activation"/("desktop-"+phase+suffix)
        if suffix == ".gif" and len(colors) == 1:
            with Image.open(original) as recording:
                recording.seek(0)
                recording.save(path, save_all=False)
        else:
            shutil.copyfile(original,path)
        return dict(file=path.relative_to(self.project).as_posix(),
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(), observed=phase + " retry result")

    def test_evidence_by_surface(self):
        self.prepare_repair()
        missing = self.tool("verify", RECEIPT, check=False)
        if missing.returncode == 0:
            self.fail("repair passed without work-specific evidence")
        print("verify without evidence ->", missing.returncode, missing.stderr.strip())
        for surface in ("cli",):
            self.data["evidence"] = {"retry": {"surface": surface}}
            self.save()
            self.tool("verify", RECEIPT)
            report = self.report()
            self.assertIn("retry -&gt; rows 2", report)
            self.assertIn("retry -&gt; rows 1", report)
            self.assertIn("check.py", report)
        for surface in ("api","job"):
            self.data["evidence"]["retry"] = {"surface":surface}
            self.save()
            self.assertIn("original", self.tool("verify",RECEIPT,check=False).stderr)
        rule = self.data["evidence"]["retry"] = {"surface": "ui","interaction":"static"}
        rule["before"] = self.attachment("before", ".png", ["pink"])
        rule["visual_review"] = dict(by="Fixture visual QA", reference="Fixture inspection", verdict="pass",
                                     criterion=self.spec["expect"], before=rule["before"]["sha256"],
                                     observed="Retry saves two rows before the repair and one afterward.")
        self.save()
        self.assertIn("after", self.tool("verify", RECEIPT, check=False).stderr)
        rule["after"] = self.attachment("after", ".png", ["green"])
        self.save()
        self.assertIn("visual review", self.tool("verify", RECEIPT, check=False).stderr)
        rule["visual_review"]["after"] = rule["after"]["sha256"]
        self.save()
        self.tool("verify", RECEIPT)
        self.assertEqual(self.report().count("data:image/png;"), 2)
        rule["interaction"] = "single-step"
        baseline = rule.pop("before")
        self.save()
        self.tool("verify", RECEIPT)
        self.assertEqual(self.report().count("data:image/png;"), 1)
        rule["comparison"] = True
        self.save()
        self.assertIn("before", self.tool("verify", RECEIPT, check=False).stderr)
        rule["before"] = baseline
        rule.pop("comparison")
        rule["interaction"] = "static"
        original = rule["after"].copy()
        rule["after"]["file"] = rule["before"]["file"]
        self.save()
        self.assertNotEqual(self.tool("verify", RECEIPT, check=False).returncode, 0)
        rule["after"] = original
        rule["surface"] = "ui-flow"
        self.save()
        self.assertNotEqual(self.tool("verify", RECEIPT, check=False).returncode, 0)
        del rule["before"]
        rule["after"] = self.attachment("after", ".gif", ["green"])
        self.save()
        self.assertIn("before", self.tool("verify", RECEIPT, check=False).stderr)
        rule["before_gap"] = "Original device image was lost; current flow was recorded"
        self.save()
        single_frame = self.tool("verify", RECEIPT, check=False)
        self.assertIn("distinct", single_frame.stderr)
        print("verify single-frame recording ->", single_frame.returncode, single_frame.stderr.strip())
        rule["after"] = self.attachment("after", ".gif", ["white", "green"])
        rule["visual_review"]["after"] = rule["after"]["sha256"]
        self.save()
        self.tool("verify", RECEIPT)
        self.assertIn("Original device image was lost", self.report())
        self.assertIn("data:image/gif;", self.report())
        print("status after multi-frame recording -> embedded GIF opened; historical device gap shown")
        (self.project / rule["after"]["file"]).write_bytes(b"edited")
        self.assertIn("digest", self.tool("verify", RECEIPT, check=False).stderr)
        print("Verified actual before/after output, screenshots, multi-frame recording and baseline gap")

    def test_delivery_and_ci(self):
        page = self.project / "guide.md"
        page.write_text("# New setup instructions\n")
        result = self.tool("ci", "--base", self.base)
        if "Delivery evidence: " not in result.stdout:
            self.fail("delivery omitted evidence for the modification")
        file = Path(next(line.split(": ", 1)[1] for line in result.stdout.splitlines()
                         if line.startswith("Delivery evidence: ")))
        self.assertIn("+# New setup instructions", file.read_text(encoding="utf-8"))
        print("ci on guide.md -> HTML diff contained '+# New setup instructions'")
        self.assertIn(str(file), self.tool("status", "--base", self.base).stdout)
        page.write_text("# Revised setup instructions\n")
        self.assertNotIn(str(file), self.tool("status", "--base", self.base).stdout)
        page.unlink()
        (self.project / ".gitignore").write_text("local-only.tmp\n")
        result = self.tool("ci", "--base", self.base)
        file = Path(next(line.split(": ", 1)[1] for line in result.stdout.splitlines()
                         if line.startswith("Delivery evidence: ")))
        self.assertIn("+local-only.tmp", file.read_text(encoding="utf-8"))
        self.prepare_repair()
        self.assertNotEqual(self.tool("ci", "--base", self.base, check=False).returncode, 0)
        self.data["evidence"] = {"retry": {"surface": "cli"}}
        self.save()
        self.tool("ci", "--base", self.base)
        self.assertIn("retry -&gt; rows 1", self.report())
        (self.project / "app.py").write_text("def retry(): return 2\n")
        self.assertIn("awaiting verification", self.tool("status", RECEIPT).stdout)
        print("status on retry -> recorded 'retry -> rows 2' before and 'retry -> rows 1' after")
        print("Delivery and CI exposed the actual document patch and the verified repair transcript")


if __name__ == "__main__":
    unittest.main()
