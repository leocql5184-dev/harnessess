"""Exercise one published command using an isolated copy of its shipping gate configuration."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def observe(key, workspace):
    package = workspace / "distribution"
    project = workspace / "p"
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
    for name in ("docs", "tools"):
        if key not in {"project-init", "project-restructure"}:
            shutil.copytree(tools.parent / name, project / name)
    if key not in {"project-init", "project-restructure"}:
        for name in ("AGENTS.md", "ARCHITECTURE.md"):
            shutil.copy2(tools.parent / name, project / name)
        shutil.copytree(tools.parent / "config", project / "config")
    steps = []

    def call(script, *args, select=None, code=0):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *args], cwd=project,
                           capture_output=True, encoding="utf-8")
        message = "feature disabled: " + key
        raw = (p.stdout + p.stderr).strip()
        label = Path(script).relative_to(package).as_posix() if key == "document-scan" else Path(script).name
        pretty = " ".join([label, *map(str, args)]).replace(str(workspace), "<trial>")
        if p.returncode and message in raw:
            steps.append(dict(action=pretty, result=message))
            raise Disabled(message)
        if p.returncode != code:
            raise ValueError(raw)
        result = select(p.stdout) if select else raw
        steps.append(dict(action=pretty, result=str(result).replace(str(workspace), "<trial>")))
        return p.stdout

    def save(name, data):
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Trial", "-c", "user.email=trial@example.invalid",
                                        *args], cwd=project, encoding="utf-8").strip()

    try:
        if key == "project-init":
            call(scripts / "init.py", project, select=lambda t: next(l for l in t.splitlines() if "docs/FEATURES.md" in l))
            entry = (project / "AGENTS.md").read_text(encoding="utf-8")
            assert "(docs/FEATURES.md)" in entry
            steps.append(dict(action="Open AGENTS.md → docs/FEATURES.md",
                              result=(project / "docs/FEATURES.md").read_text(encoding="utf-8").splitlines()[0]))
            agents = project / "AGENTS.md"
            agents.write_text(entry + "\nKeep the operations runbook.\n", encoding="utf-8")
            call(scripts / "init.py", project, "--upgrade", select=lambda t: next(l for l in t.splitlines() if "AGENTS.md" in l))
            updated = agents.read_text(encoding="utf-8")
            assert "(docs/FEATURES.md)" in updated and "Keep the operations runbook." in updated
            steps.append(dict(action="Open upgraded AGENTS.md and read the team rule", result=updated.splitlines()[-1]))
            outcome = "Project navigation installed"
        elif key == "project-restructure":
            save("notes/Login PRD.md", "# Login requirements\nKeep existing accounts.\n")
            args = [scripts / "restructure.py", project]
            result = json.loads(call(*args, select=lambda t: json.dumps(json.loads(t)["moves"])))
            new = result["moves"]["notes/Login PRD.md"]
            call(*args, "--apply", "--expect", result["preview"], select=lambda t: f"applied={json.loads(t)['applied']}")
            assert "Keep existing accounts." in (project / new).read_text(encoding="utf-8")
            steps.append(dict(action="Open " + new, result="Keep existing accounts."))
            outcome = "Existing specification migrated and readable"
        elif key == "knowledge-check":
            cmd = [tools / "check_harness.py", "--root", project]
            base = call(*cmd)
            assert "0 issue(s)" in base
            agents = project / "AGENTS.md"
            agents.write_text(agents.read_text(encoding="utf-8").replace("(docs/FEATURES.md)", "(missing.md)"),encoding="utf-8")
            call(*cmd, code=1)
            assert "docs/FEATURES.md" in steps[-1]["result"]
            outcome = "Broken feature navigation rejected"
        elif key == "document-scan":
            if not config[key]:
                for program in (docs / "scan_docs.py", tools / "scan_docs.py"):
                    try:
                        call(program, "--repo-root", project, "--ci")
                    except Disabled:
                        continue
                    raise ValueError(f"still active: {program}")
                for program in (docs / "review_gates.py", tools / "review_gates.py"):
                    try:
                        call(program, "--root", project, "run")
                    except Disabled:
                        continue
                    raise ValueError(f"still active: {program}")
                raise Disabled("feature disabled: " + key)
            p = save("docs/exec-plans/active/README.md", "# Index\n## 当前计划\n- [Old](../completed/old.md)\n")
            save("docs/exec-plans/completed/old.md", "# Old\n")
            for scanner in (docs / "scan_docs.py", tools / "scan_docs.py"):
                out = call(scanner, "--repo-root", project, "--ci", code=1, select=lambda t:
                           ", ".join(r["type"] for r in json.loads(t)["blocking"]))
                assert "archived_plan_listed_as_active" in out
            p.write_text("# Index\n## 已归档\n- [Old](../completed/old.md)\n", encoding="utf-8")
            call(docs / "scan_docs.py", "--repo-root", project, "--ci", select=lambda t: json.loads(t)["summary"])
            for reviewer in (docs / "review_gates.py", tools / "review_gates.py"):
                result = call(reviewer, "--root", project, "run")
                assert "docs-review: checking feature entries" in result and "0 feature gate observations" in result
            save("config/feature-gates.json", {"export":True})
            for scanner in (docs / "scan_docs.py", tools / "scan_docs.py"):
                out = call(scanner, "--repo-root", project, "--ci", code=1, select=lambda t:
                           "; ".join(json.loads(t)["feature_audit"]["errors"]))
                assert "export: missing ledger entry" in out
            outcome = "Archived plan caught and corrected"
        elif key == "review-handoff":
            common = [docs / "review_checkpoint.py", "--repo-root", project, "--store", workspace / "store"]
            plan = save("plan.json", {"plan_schema_version":3})
            data = dict(stage="planning", next="Verify the export contract", pending=["Owner to confirm scope"])
            progress = save("progress.json", data)
            call(*common, "save", "export", "--plan", plan, "--progress", progress,
                 select=lambda t: "Saved export • revision " + str(json.loads(t)["revision"]))
            plan.unlink()
            assert json.loads(call(*common, "list"))["reviews"] == ["export"]
            out = json.loads(call(*common, "resume", "export", select=lambda t: json.dumps(json.loads(t)["progress"])))
            assert out["progress"] == data
            outcome = "Next action and owner decision recovered"
        elif key == "docs-closure":
            if not config[key]:
                call(docs / "merge_closure_audits.py", "--audit-manifest", "trial.json")
            sys.path.insert(0, str(docs / "tests"))
            from test_merge_closure_audits import MergeClosureAuditsTests
            fixture = MergeClosureAuditsTests()
            fixture.setUp()
            try:
                args = ["--audit-manifest", fixture.manifest_path]
                for file in fixture.report_paths:
                    args += ["--report-file", file]
                out = json.loads(call(docs / "merge_closure_audits.py", *args, select=lambda t:
                                 "Validated shard reports: " + str(len(json.loads(t)["validated_shard_reports"])) +
                                 "; verdict: " + json.loads(t)["verdict"] +
                                 "; assigned role: " + Path(json.loads(t)["synthesis_dispatch"]["role_file"]).name))
                assert len(out["validated_shard_reports"]) == len(fixture.report_paths) and out["synthesis_dispatch"]
                steps[-1]["action"] = "merge_closure_audits.py --audit-manifest manifest.json --report-file <each shard>"
                outcome = "Shard reports merged for synthesis"
            finally:
                fixture.tearDown()
        else:
            git("init", "-q")
            acceptance = dict(id="value",kind="change",basis="export contract",expect="export returns 1",
                              test="test_value.py",command=["python","test_value.py"],old_failure="incorrect value",
                              entry=dict(via="from app import value", output_line="Export returned 1"))
            save("docs/product-specs/value.md", "~~~harness-acceptance\n"+json.dumps([acceptance])+"\n~~~\n")
            save("test_value.py","from app import value\nassert value == 1, 'incorrect value'\nprint('Export returned 1')\n")
            save("app.py","value = 0\n")
            git("add",".")
            git("commit","-qm","old implementation")
            base = git("rev-parse","HEAD")
            save("app.py","value = 1\n")
            git("add","app.py")
            git("commit","-qm","deliver export")
            fixed = git("rev-parse","HEAD")
            record = dict(type="bugfix", change=["value"], base=base, work_item="Export value fix",
                          evidence={"value":{"surface":"cli"}})
            if key == "behavior-check":
                out = call(tools / "verify_behavior.py", "--root", project, "compare", "--base", base, "value")
                save("export.py", "import json,os\nfrom pathlib import Path\nfrom app import value\n"
                     "flags=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())\n"
                     "print(value if flags['export'] else 'Export unavailable')\n")
                probe = ("import json,os,subprocess,sys\nfrom pathlib import Path\n"
                         "result=subprocess.run([sys.executable,'export.py'],capture_output=True,text=True,check=True).stdout.strip()\n"
                         "print(result)\nout=Path(os.environ['HARNESS_EVIDENCE_DIR'])\n"
                         "(out/'trace.json').write_text(json.dumps([{'action':'Run export.py', 'result':'Result: '+result}]))\n")
                save("probe.py", probe)
                save("tools/feature-catalog.json", {"export":dict(name="Export", state="released", probe="probe.py",
                     entry="python export.py", method="Execute export.py with both gate configurations",
                     surface="cli", inputs=["app.py"],entry_programs=["export.py"],on="1", off="Export unavailable")})
                save("config/feature-gates.json", {"export":True})
                bundle = workspace / "observed"
                call(tools / "verify_behavior.py", "--root", project, "capture", "--version", fixed, "--target", "trial", "--out", bundle,
                     select=lambda t: next(line for line in t.splitlines() if "2 feature gate observations" in line))
                idx = json.loads((bundle/"bundle.json").read_text(encoding="utf-8"))
                save("trial-deploy.json", dict(version=fixed, target="trial", status="success",
                     reference="https://example.invalid/test-deployment", features={"export":dict(idx["features"]["export"],
                     by="synthetic trial", observed="The trial export returned 1")}))
                call(tools / "verify_behavior.py", "--root", project, "publish", "--deployment", "trial-deploy.json", "--bundle", bundle,
                     select=lambda t: next(line for line in t.splitlines() if line.startswith("Published")))
                assert "export = true" in (project/"docs/DEPLOYED_FEATURES.md").read_text(encoding="utf-8")
            elif key == "delivery-check":
                name = "docs/exec-plans/changes/export.json"
                save(name,record)
                out = call(tools / "check_delivery.py", "--root", project, "verify", name)
                status = call(tools / "check_delivery.py", "--root", project, "status", name)
                report = next(line.split(": ", 1)[1] for line in status.splitlines()
                              if line.startswith("Modification evidence: "))
                proof = Path(report).read_text(encoding="utf-8")
                assert "incorrect value" in proof and "Export returned 1" in proof
                aligned = dict(record, type="change", alignment=True, scope_note="New public export capability")
                save(name, aligned)
                call(tools / "check_delivery.py", "--root", project, "plan", name, code=1)
                assert "source-backed decisions" in steps[-1]["result"]
                save("brief.md", "The public export returns 1.\n")
                aligned["decisions"] = [dict(file="brief.md", quote="The public export returns 1.",
                                             decision="Return the export value", covers=["value"])]
                save(name, aligned)
                preview = call(tools / "check_delivery.py", "--root", project, "preview", name)
                assert "Scope ID:" in preview and "observe:" in preview
                inventory = call(tools / "check_delivery.py", "--root", project, "status", name)
                assert "no successful publication recorded" in inventory
            else:
                name = "docs/exec-plans/completed/receipts/export.json"
                save(name,dict(record,delivered_commit=fixed,recorded_on="2026-12-09"))
                out = call(package / "tools/check_history.py", "--root", project)
                assert "Verified 1 retrospective receipt(s)" in out
            assert "current=0" in out and ")=1" in out
            outcome = {"history-replay":"Delivered fix replayed", "delivery-check":"Fix receipt verified",
                       "behavior-check":"Broken baseline and working export verified"}[key]
    except Disabled as exc:
        outcome = str(exc)
        if key in {"project-init", "project-restructure"}:
            assert not (project / "AGENTS.md").exists()
    if os.environ.get("HARNESS_EVIDENCE_DIR"):
        (Path(os.environ["HARNESS_EVIDENCE_DIR"]) / "trace.json").write_text(
            json.dumps(steps, ensure_ascii=False), encoding="utf-8")
    return outcome


class Disabled(Exception):
    pass


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "skills/harnessess/assets/project/tools"))
    from verify_behavior import checkout_directory
    with checkout_directory("hw-") as workspace:
        print(observe(sys.argv[1], workspace))
