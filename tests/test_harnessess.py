"""Exercise the public commands against disposable repositories."""

import hashlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills" / "harnessess"


class HarnessessTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "测试 project"
        self.run_cli(SKILL / "scripts/init.py", self.root)
        self.checker = self.root / "tools/check_harness.py"

    def run_cli(self, script, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *args],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_structure_and_readiness(self):
        self.run_cli(self.checker)
        failures = self.run_cli(self.checker, "--ready", expected=1)
        self.assertIn("ARCHITECTURE.md", failures)
        for path in self.root.rglob("*"):
            if path.suffix not in (".md", ".txt"):
                continue
            original = path.read_text(encoding="utf-8")
            if "\n<!-- harness-status: pending -->" in original:
                status = "not-applicable" if path.name == "db-schema.md" else "grounded"
                updated = original.replace("<!-- harness-status: pending -->", f"<!-- harness-status: {status} -->")
                path.write_text(updated + "\n依据：本测试项目的立项简报。\n", encoding="utf-8")
        self.run_cli(self.checker, "--ready")
        quality = self.root / "docs/QUALITY_SCORE.md"
        quality.write_text("# 质量\n<!-- harness-status: grounded -->\n", encoding="utf-8")
        self.assertIn("QUALITY_SCORE.md", self.run_cli(self.checker, "--ready", expected=1))
        quality.write_text("# 质量\n<!-- harness-status: grounded -->\n依据：TODO\nTODO\n", encoding="utf-8")
        self.assertIn("QUALITY_SCORE.md", self.run_cli(self.checker, "--ready", expected=1))
        quality.write_text("# 质量\n<!-- harness-status: grounded -->\n依据：已核实的简报\nTODO\n", encoding="utf-8")
        self.assertIn("QUALITY_SCORE.md", self.run_cli(self.checker, "--ready", expected=1))

    def test_original_grill_me_is_reachable_from_skill_and_project(self):
        # Upstream blobs at mattpocock/skills@9169c92; check the actual linked files.
        upstream = {"grill-me.md": "3947ff9c4ad980d14fc07fccbf659d47c114e81d",
                    "grilling.md": "692b3210bcb2cfc964038c543634898fd20fe0ae",
                    "LICENSE.txt": "f1dd2c09108dde1a5f56097cee8461b3ea834499"}
        for page in (SKILL / "SKILL.md", self.root / "docs/ACCEPTANCE.md"):
            links = re.findall(r"\]\(([^)]+/matt-pocock/[^)]+)\)", page.read_text(encoding="utf-8"))
            local = [page.parent / link for link in links if not link.startswith("https://")]
            expected = set(upstream) if page.name == "ACCEPTANCE.md" else {"grill-me.md", "grilling.md"}
            self.assertEqual({path.name for path in local}, expected)
            for path in local:
                data = path.read_bytes()
                blob = f"blob {len(data)}\0".encode() + data
                self.assertEqual(hashlib.sha1(blob).hexdigest(), upstream[path.name], path)

    def test_repeated_init_preserves_files_and_ci_is_optional(self):
        agents = self.root / "AGENTS.md"
        agents.write_bytes(b"# Existing instructions\n")
        ci = self.root / ".github/workflows/harnessess.yml"
        self.assertFalse(ci.exists())
        self.run_cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        self.assertEqual(agents.read_text(encoding="utf-8").splitlines(),
                         ["# Existing instructions", "", "[当前工作流已激活功能清单](docs/FEATURES.md)"])
        self.assertIn("--ready", ci.read_text(encoding="utf-8"))
        ci.write_bytes(b"# Existing job\n")
        self.run_cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        self.assertEqual(ci.read_bytes(), b"# Existing job\n")

    def test_existing_installation_keeps_its_ci_job(self):
        workflows = self.root / ".github/workflows"
        workflows.mkdir(parents=True)
        old_job = workflows / "project-harness.yml"
        old_job.write_bytes(b"# Customized legacy job\n")
        self.run_cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        self.assertEqual(list(workflows.iterdir()), [old_job])
        self.assertEqual(old_job.read_bytes(), b"# Customized legacy job\n")
        print("Initialization preserved the customized CI workflow")

    def test_upgrade_changes_only_released_templates(self):
        ci = self.root / ".github/workflows/harnessess.yml"
        ci.parent.mkdir(parents=True)
        previous = ("name: Project knowledge\non: [push, pull_request, workflow_dispatch]\n"
                    "permissions:\n  contents: read\njobs:\n  knowledge:\n    runs-on: ubuntu-latest\n"
                    "    steps:\n      - uses: actions/checkout@v4\n      - uses: actions/setup-python@v5\n"
                    "        with:\n          python-version: '3.12'\n"
                    "      - run: python tools/check_harness.py --ready\n")
        ci.write_bytes(previous.replace("\n", "\r\n").encode())
        agents = self.root / "AGENTS.md"
        agents.write_bytes(b"Local rules\n")
        self.run_cli(SKILL / "scripts/init.py", self.root, "--github-ci")
        self.assertEqual(ci.read_text(encoding="utf-8"), previous)
        self.run_cli(SKILL / "scripts/init.py", self.root, "--upgrade", "--github-ci")
        self.assertIn("verify_behavior.py run", ci.read_text(encoding="utf-8"))
        self.assertEqual(agents.read_text(encoding="utf-8").splitlines(),
                         ["Local rules", "", "[当前工作流已激活功能清单](docs/FEATURES.md)"])
        self.assertNotIn("upgrade:", self.run_cli(SKILL / "scripts/init.py", self.root, "--upgrade", "--github-ci"))

    def test_conflicting_ancestor_stops_before_writing(self):
        conflict = self.root.parent / "existing"
        conflict.mkdir()
        (conflict / "docs").write_bytes(b"existing")
        self.run_cli(SKILL / "scripts/init.py", conflict, expected=1)
        self.assertEqual(list(conflict.iterdir()), [conflict / "docs"])

    def test_coverage_links_and_examples(self):
        folder = self.root / "docs/design-docs"
        page = folder / "接口 约定.md"
        page.write_text("# 输出\n", encoding="utf-8")
        self.assertIn("index.md", self.run_cli(self.checker, expected=1))
        with (folder / "index.md").open("a", encoding="utf-8") as stream:
            stream.write("\n[输出](<接口 约定.md>)\n~~~md\n[示例](missing)\n~~~\n")
        self.run_cli(self.checker)
        with page.open("a", encoding="utf-8") as stream:
            stream.write("\n[丢失](missing.md)\n")
        self.assertIn("missing.md", self.run_cli(self.checker, expected=1))
        agents = self.root / "AGENTS.md"
        agents.write_text("# 入口\n", encoding="utf-8")
        self.assertIn("unreachable", self.run_cli(self.checker, expected=1))

    def test_plan_handoff_and_archive(self):
        plans = self.root / "docs/exec-plans"
        plan = plans / "active/feature.md"
        plan.write_text("# Feature\n", encoding="utf-8")
        self.assertIn("Decision Log", self.run_cli(self.checker, expected=1))
        plan.write_text("# Feature\n## Progress\n- [ ] Run acceptance\n"
                        "## Decision Log\nUse the existing CLI.\n"
                        "## Surprises & Discoveries\nNo observations yet.\n"
                        "## Outcomes & Retrospective\nAwaiting verification.\n", encoding="utf-8")
        self.run_cli(self.checker)
        done = plan.rename(plans / "completed" / plan.name)
        self.assertIn("unfinished", self.run_cli(self.checker, expected=1))
        done.write_text(done.read_text(encoding="utf-8").replace("[ ]", "[x]"), encoding="utf-8")
        self.run_cli(self.checker)

    def test_generated_input_drift_and_crlf(self):
        source = self.root / "schema.sql"
        source.write_bytes(b"create table events(id int);\r\n")
        marker = self.run_cli(self.checker, "--fingerprint", "schema.sql").strip()
        with (self.root / "docs/generated/db-schema.md").open("a", encoding="utf-8") as page:
            page.write("\n" + marker + "\n")
        source.write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
        self.run_cli(self.checker)
        source.write_bytes(b"create table messages(id int);\n")
        self.assertIn("regenerate from schema.sql", self.run_cli(self.checker, expected=1))


if __name__ == "__main__":
    unittest.main()
