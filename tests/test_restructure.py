import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SKILL = Path(__file__).resolve().parents[1] / "skills/harnessess"
SCRIPT = SKILL / "scripts/restructure.py"


class RestructureTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name).resolve()
        self.root = self.temp / "旧 project"
        self.root.mkdir()
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def run_cmd(self, *argv, code=0):
        p = subprocess.run(argv, cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout if not code else p.stderr

    def migrate(self, *flags, code=0):
        if not SCRIPT.is_file():
            self.fail("harnessess has no existing-project restructure command")
        out = self.run_cmd(sys.executable, "-B", SCRIPT, self.root, *flags, code=code)
        return json.loads(out) if not code else out

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}

    def test_one_project_migrates_and_keeps_running(self):
        self.run_cmd("git", "init", "-q")
        custom = "# Team rules\r\n\r\nUse the existing release process.\r\n"
        self.write("AGENTS.md", custom)
        self.write("README.md", "# Backend\n[Login](<notes/Login PRD.md#contract>)\n"
                   "[design]: notes/design.md \"Design\"\n")
        self.write("notes/Login PRD.md", "# Login requirements\n\nKeep the account contract.\n"
                   "![Model](../images/model.png)\n[Implementation](../src/app.py#login)\n"
                   "[Choice](design.md)\n")
        self.write("notes/design.md", "# Design\n\nKeep the old identifier.\n")
        self.write("plans/completed/rollout.md", "# Rollout\n\nFinished in release 2.\n")
        self.write("docs/plans/active/import.md", "# Import plan\n\nOwner: data team.\n")
        self.write("images/model.png", "image fixture")
        self.write("config/login.json", '{"login":true}')
        self.write("src/app.py", "import json\nfrom pathlib import Path\n"
                   "def login(config=Path('config/login.json')):\n"
                   "    return 'ok' if json.loads(config.read_text())['login'] else 'closed'\n"
                   "def public_id(): return 'notes/Login PRD.md'\n")
        login = dict(id="login", kind="preserve", basis="Login contract", expect="Login returns ok",
                     test="tests/test_docs.py", command=["python", "-m", "unittest", "discover", "-s", "tests"],
                     entry=dict(via="src.app.login()", command=["python", "-c", "from src.app import login; print(login())"],
                                output_line="ok"))
        self.write("docs/product-specs/api.md", "# Login API\n\nPublic callers can use src.app.login().\n\n"
                   "~~~harness-acceptance\n" + json.dumps([login]) + "\n~~~\n")
        self.write("tests/test_docs.py", "from pathlib import Path\nimport unittest\n\nclass TestDocs(unittest.TestCase):\n"
                   "    def test_contract(self):\n        self.assertIn('account contract', "
                   "Path('notes/Login PRD.md').read_text(encoding='utf-8'))\n")
        self.write(".github/workflows/deploy.yml", "name: deploy\n")
        self.write(".gitignore", "ignored/\n")
        self.write("ignored/design.md", "# Design\n")
        before = self.snapshot()
        self.run_cmd(sys.executable, "-m", "unittest", "discover", "-s", "tests")
        plan = self.migrate()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(plan["ci"], "github")
        self.assertEqual(plan["moves"]["notes/Login PRD.md"], "docs/product-specs/Login PRD.md")
        self.assertEqual(plan["moves"]["docs/plans/active/import.md"], "docs/exec-plans/active/import.md")
        self.assertIn("classify", self.migrate("--apply", code=1))
        self.assertEqual(self.snapshot(), before)
        decisions = {"path_literals": {"tests/test_docs.py": [dict(site, action="move")
            for site in plan["path_literals"]["tests/test_docs.py"]],
            "src/app.py": [dict(site, action="keep") for site in plan["path_literals"]["src/app.py"]]}}
        mapping = self.temp / "map.json"
        mapping.write_text(json.dumps({"path_literals": plan["path_literals"]}))
        self.assertIn("invalid path literal disposition", self.migrate("--map", mapping, "--apply", code=1))
        self.assertEqual(self.snapshot(), before)
        mapping.write_text(json.dumps(decisions))
        preview = self.migrate("--map", mapping)
        self.migrate("--map", mapping, "--apply", "--expect", preview["preview"])
        self.assertFalse((self.root / "notes/Login PRD.md").exists())
        for stable in ("src/app.py", ".github/workflows/deploy.yml", "ignored/design.md", "images/model.png"):
            self.assertEqual(before[stable], self.snapshot()[stable])
        self.assertTrue((self.root / "AGENTS.md").read_bytes().startswith(custom.encode()))
        home = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/product-specs/Login%20PRD.md#contract", home)
        self.assertIn('[design]: docs/design-docs/design.md "Design"', home)
        doc = (self.root / "docs/product-specs/Login PRD.md").read_text(encoding="utf-8")
        self.assertIn("../../images/model.png", doc)
        self.assertIn("../../src/app.py#login", doc)
        self.assertIn("../design-docs/design.md", doc)
        self.assertIn("scan_docs.py", (self.root / ".github/workflows/harnessess.yml").read_text(encoding="utf-8"))
        self.assertEqual(preview["feature_inventory"], "pending")
        self.assertIn("inventory pending", self.run_cmd(sys.executable, "tools/verify_behavior.py", "run", code=1))
        audit_file = self.root / "tools/feature-audit.json"
        audit = json.loads(audit_file.read_text(encoding="utf-8"))
        import hashlib
        navigation = " ".join(line.strip() for line in home.splitlines() if line.strip() and not line.startswith("#"))
        self.write("tools/public-claims.json", json.dumps({"README.md":{hashlib.sha256(navigation.encode()).hexdigest():["login"]}}))
        self.write("tools/feature-audit.json", json.dumps(dict(audit, inventory="reviewed", sources=["config/login.json"])))
        self.write("tools/feature-catalog.json", json.dumps({"login": dict(name="Login",state="released",
                   probe="tests/login_probe.py",on="ok",off="closed",entry="src.app.login",surface="api",
                   method="Call login with release configuration and inspect its return value")}))
        self.write("tests/login_probe.py", "import os, sys, json\nfrom pathlib import Path\nsys.path.insert(0, str(Path.cwd()))\n"
                   "from src.app import login\nr=login(Path(os.environ['HARNESS_GATE_SNAPSHOT']))\nprint(r)\n"
                   "(Path(os.environ['HARNESS_EVIDENCE_DIR'])/'trace.json').write_text(json.dumps("
                   "[{'action':'Call login', 'result':'Response: '+r}]))\n")
        out = self.temp / "observed"
        self.run_cmd(sys.executable, "tools/verify_behavior.py", "activate")
        self.run_cmd(sys.executable,"tools/verify_behavior.py","capture","--out",out,"--version","v1","--target","test")
        idx = json.loads((out / "bundle.json").read_text(encoding="utf-8"))
        self.write("deploy.json",json.dumps(dict(version="v1",target="test",status="success",
                   reference="https://example.org/test-deploy/1",features={"login":dict(
                   idx["features"]["login"],by="fixture reviewer",observed="Login returned the existing account result")})))
        self.run_cmd(sys.executable,"tools/verify_behavior.py","publish","--deployment","deploy.json","--bundle",out)
        for name, args in [("check_harness", []), ("scan_docs", ["--repo-root", ".", "--ci"]),
                           ("verify_behavior", ["run"]), ("check_delivery", ["ci"])]:
            if name == "check_delivery":
                self.run_cmd("git", "add", ".")
                self.run_cmd("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                             "commit", "-qm", "Adopt project knowledge")
                args.extend(["--base", "HEAD"])
            self.run_cmd(sys.executable, "tools/" + name + ".py", *args)
        after = self.snapshot()
        self.assertEqual(self.migrate("--apply")["files"], [])
        self.assertEqual(self.snapshot(), after)
        print("Migrated project passed its public login check and repeated without changes")

    def test_classification_conflicts_and_stale_preview(self):
        self.write("old/requirements/login.md", "# Login\nFirst requirement.\n")
        self.write("other/requirements/login.md", "# Login\nSecond requirement.\n")
        self.write("notes/T1.md", "# Ticket T1\nBusiness evidence.\n")
        plan = self.migrate()
        self.assertEqual(plan["moves"], {})
        self.assertEqual(len(plan["review"]), 3)
        mapping = self.temp / "decisions.json"
        mapping.write_text(json.dumps({"moves": {"old/requirements/login.md": "docs/product-specs/old-login.md",
            "other/requirements/login.md": "docs/product-specs/new-login.md",
            "notes/T1.md": "docs/design-docs/session.md"}}))
        flags = ["--map", mapping]
        plan = self.migrate(*flags)
        self.write("notes/T1.md", "# Ticket T1\nNew user edit.\n")
        before = self.snapshot()
        self.assertIn("preview changed", self.migrate(*flags, "--apply", "--expect", plan["preview"], code=1))
        self.assertEqual(self.snapshot(), before)
        self.migrate(*flags, "--apply")
        self.assertIn("New user edit.", (self.root / "docs/design-docs/session.md").read_text())
        self.assertEqual(self.migrate(*flags, "--apply")["files"], [])

    def test_custom_ci_and_disabled_github_are_preserved(self):
        self.write(".gitlab-ci.yml", "test:\n  script: make test\n")
        self.assertEqual(self.migrate("--apply")["ci"], "native")
        self.assertFalse((self.root / ".github").exists())
        custom = self.write(".github/workflows/harnessess.yml", "# Custom workflow\n")
        original = custom.read_bytes()
        plan = self.migrate("--apply", "--ci", "github")
        self.assertIn(".github/workflows/harnessess.yml", plan["compare_existing"])
        self.assertEqual(custom.read_bytes(), original)

    def test_directory_navigation_survives_fresh_checkout(self):
        self.write("AGENTS.md", "# Team\n[All specs](requirements/)\n[Handbook](handbook/)\n")
        self.write("requirements/export.md", "# Requirements\nExport all rows.\n")
        self.write("handbook/design.md", "# Design\nUse a stable row key.\n")
        self.write("handbook/PRD.md", "# PRD\nPreserve ordering.\n")
        self.run_cmd("git", "init", "-q")
        self.migrate("--apply")
        self.assertFalse((self.root / "requirements").exists())
        self.run_cmd("git", "add", ".")
        self.run_cmd("git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                     "commit", "-qm", "Migrated docs")
        fresh = self.temp / "fresh"
        archive = self.temp / "checkout.zip"
        self.run_cmd("git", "archive", "--format=zip", "-o", archive, "HEAD")
        with zipfile.ZipFile(archive) as committed:
            committed.extractall(fresh)
        self.assertFalse((fresh / "requirements").is_dir())
        agents = (fresh / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("[All specs](docs/product-specs/index.md)", agents)
        self.assertIn("[Handbook](handbook/README.md)", agents)
        collection = (fresh / "handbook/README.md").read_text(encoding="utf-8")
        self.assertIn("../docs/design-docs/design.md", collection)
        self.assertIn("../docs/product-specs/PRD.md", collection)
        self.run_cmd(sys.executable, fresh / "tools/check_harness.py")

    def test_occupied_or_external_destination_cannot_destroy_data(self):
        self.write("PRD.md", "# PRD\n")
        self.write("docs/product-specs/existing.md", "Local draft\n")
        before = self.snapshot()
        mapping = self.temp / "map.json"
        for dest in ("docs/product-specs/existing.md", "../outside.md", "src/app.py"):
            mapping.write_text(json.dumps({"moves": {"PRD.md": dest}}))
            self.migrate("--map", mapping, "--apply", code=1)
            self.assertEqual(self.snapshot(), before)

    def test_write_failure_rolls_back_uncommitted_inputs(self):
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        spec = importlib.util.spec_from_file_location("restructure_trial", SCRIPT)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.write("notes/design.md", "# Design\nMy unsaved-to-Git edits.\n")
        self.write("README.md", "[old](notes/design.md)\n")
        before = self.snapshot()
        changes, _ = tool.build(self.root, {}, "local")
        original = os.replace
        def interrupted(src, dst):
            if Path(dst) == self.root / "README.md":
                raise OSError("simulated write failure")
            return original(src, dst)
        with patch.object(tool.os, "replace", side_effect=interrupted), self.assertRaisesRegex(OSError, "simulated"):
            changes.commit()
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
