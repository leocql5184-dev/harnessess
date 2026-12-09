"""Exercise one published command using an isolated copy of its shipping gate configuration."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def observe(key, workspace):
    package = workspace / "distribution"
    project = workspace / "project"
    project.mkdir()
    config = json.loads(Path(os.environ["HARNESS_GATE_SNAPSHOT"]).read_text(encoding="utf-8"))
    # The product receives its normal config files. The test driver alone handles the snapshot.
    shutil.copytree(ROOT / "skills", package / "skills", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (package / "tools").mkdir()
    for name in ("check_history.py", "workflow-gates.json"):
        shutil.copy2(ROOT / "tools" / name, package / "tools" / name)
    for path in package.rglob("workflow-gates.json"):
        flags = json.loads(path.read_text(encoding="utf-8"))
        if key in flags:
            flags[key] = config[key]
            path.write_text(json.dumps(flags), encoding="utf-8")
    scripts = package / "skills/harnessess/scripts"
    tools = package / "skills/harnessess/assets/project/tools"
    docs = package / "skills/docs-review/scripts"
    args = {
        "project-init": [scripts / "init.py", project],
        "project-restructure": [scripts / "restructure.py", project, "--apply"],
        "knowledge-check": [tools / "check_harness.py", "--root", project],
        "behavior-check": [tools / "verify_behavior.py", "--root", project, "run"],
        "delivery-check": [tools / "check_delivery.py", "--root", project, "ci", "--event-file", workspace / "event.json"],
        "document-scan": [docs / "scan_docs.py", "--repo-root", project, "--ci"],
        "review-handoff": [docs / "review_checkpoint.py", "--repo-root", project, "--store", workspace / "store", "list"],
        "docs-closure": [docs / "validate_closure_audit.py", "--stage", "shard", "--batch-id", "batch-a",
                         "--audit-manifest", workspace / "manifest.json", "--report-file", workspace / "report.json"],
        "history-replay": [package / "tools/check_history.py", "--root", project],
    }[key]
    if key not in {"project-init", "project-restructure"}:
        shutil.copytree(tools.parent, project, dirs_exist_ok=True)
    if key == "behavior-check":
        (project / "tools/harness-suite.json").write_text(json.dumps(dict(stage="planning", commands=[],
                                                                         reason="project brief")), encoding="utf-8")
    if key == "delivery-check":
        (workspace / "event.json").write_text("{}", encoding="utf-8")
    if key == "history-replay":
        subprocess.run(["git", "init", "-q"], cwd=project, check=True)
        subprocess.run(["git", "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
                        "commit", "-q", "--allow-empty", "-m", "baseline"], cwd=project, check=True)
    if key == "docs-closure":
        sys.path.insert(0, str(docs / "tests"))
        from test_validate_closure_audit import ValidateClosureAuditTests
        fixture = ValidateClosureAuditTests()
        fixture.setUp()
        try:
            (workspace / "manifest.json").write_text(json.dumps(fixture.manifest), encoding="utf-8")
            (workspace / "report.json").write_text(json.dumps(fixture.report), encoding="utf-8")
            return command_result(key, args, project)
        finally:
            fixture.tearDown()
    result = command_result(key, args, project)
    if key == "document-scan":
        assert command_result(key, [tools / "scan_docs.py", *args[1:]], project) == result
    return result


def command_result(key, args, project):
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=project, capture_output=True, encoding="utf-8")
    message = "feature disabled: " + key
    if p.returncode and message in p.stdout + p.stderr:
        if key in {"project-init", "project-restructure"} and (project / "AGENTS.md").exists():
            raise AssertionError("disabled command modified the project")
        return message
    if p.returncode:
        raise ValueError(p.stdout + p.stderr)
    if key in {"project-init", "project-restructure"}:
        assert (project / "docs/FEATURES.md").is_file()
        assert "(docs/FEATURES.md)" in (project / "AGENTS.md").read_text(encoding="utf-8")
        return "Project navigation installed"
    if key == "document-scan":
        assert json.loads(p.stdout)["blocking"] == []
        return "Document scan returned zero blockers"
    if key == "review-handoff":
        assert json.loads(p.stdout)["reviews"] == []
        return "Checkpoint list returned no reviews"
    if key == "docs-closure":
        payload = json.loads(p.stdout)
        assert payload["errors"] == [] and payload["findings"] == []
        return "Closure report accepted"
    if key == "behavior-check":
        assert "PLANNING: no automated product evidence | project brief" in p.stdout.splitlines()
        return "Planning stage reported"
    return p.stdout.strip()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="workflow-entry-") as folder:
        print(observe(sys.argv[1], Path(folder).resolve()))
