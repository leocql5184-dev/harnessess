import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_merge_closure_audits as upstream_merge


SCRIPTS = Path(__file__).resolve().parents[1]


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name)
        self.repo = self.temp / "project"
        self.doc("intro.md", "# Project\n")
        self.store = self.temp / "handoffs"

    def doc(self, name, body):
        path = self.repo / "docs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        return path

    def run_tool(self, script, *args, code=0):
        out = subprocess.run([sys.executable, "-B", SCRIPTS / script, "--repo-root", self.repo, *args],
                             capture_output=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(out.returncode, code, out.stdout + out.stderr)
        return json.loads(out.stdout)

    def checkpoint(self, *args, code=0):
        return self.run_tool("review_checkpoint.py", "--store", self.store, "--project-id", "test-project", *args, code=code)

    def files(self):
        names = ["docs/intro.md", "docs/other.md"]
        self.doc("other.md", "# Second decision\n")
        hashes = {p: hashlib.sha256((self.repo / p).read_bytes()).hexdigest() for p in names}
        page = lambda: {"baseline_state": "present", "post_state": "present"}
        plan = {"plan_schema_version": 3, "decision_complete": True, "verdict": "consistent",
                "scanner_manifest": {"schema_version": 5, "scanner_sha256": hashlib.sha256(
                    (SCRIPTS / "scan_docs.py").read_bytes()).hexdigest()},
                "baseline_manifest": hashes, "audit_scope_manifest": {p: page() for p in names},
                "approved_files": [names[0]], "claims": [], "resolution_groups": [],
                "coverage_manifest": {}, "finding_dispositions": [],
                "edit_contracts": [{"edit_id": "edit", "kind": "content_rewrite", "source_files": [names[0]],
                                    "target_files": [names[0]], "group_ids": [], "postconditions": [
                                        {"kind": "path_present", "path": names[0], "reason": "keep current document"}]}]}
        for index, path in enumerate(names):
            plan["claims"].append({"claim_id": f"C{index}", "claim_type": "documentation_fact", "resolution": "resolved",
                                   "risk": "low", "authority": {"kind": "human_resolution", "resolution_id": f"D{index}"},
                                   "scope": {"platforms": ["all"], "environments": ["test"], "subjects": [path],
                                             "lifecycle_axes": [], "effective_date": "2026-12-07"}})
        self.plan = self.temp / "plan.json"
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        self.progress = self.temp / "progress.json"
        self.info = {"stage": "approved", "next": "Run pre-apply and update intro.", "pending": [],
                     "decisions": {f"D{i}": {"by": "Owner", "source": f"issue 8/comment {i}", "quote": f"Decision {i}"}
                                   for i in range(2)},
                     "approval": {"by": "Owner", "source": "issue 8/comment 3", "quote": "Apply this plan.",
                                  "plan_sha256": hashlib.sha256(self.plan.read_bytes()).hexdigest()}}

    def save(self, *extra, code=0):
        self.progress.write_text(json.dumps(self.info), encoding="utf-8")
        return self.checkpoint("save", "review", "--plan", self.plan, "--progress", self.progress, *extra, code=code)

    def test_fresh_process_recovers_exact_plan_and_reopens_only_affected_claim(self):
        self.files()
        self.save()
        self.assertEqual(self.checkpoint("list")["reviews"], ["review"])
        recovered = self.checkpoint("resume", "review")
        self.assertEqual(recovered["action"], "verify-original-approval-before-apply")
        self.assertEqual(Path(recovered["plan_file"]).read_bytes(), self.plan.read_bytes())
        self.assertEqual(recovered["progress"]["decisions"], self.info["decisions"])
        self.doc("other.md", "# Corrected evidence\n")
        result = self.checkpoint("resume", "review", code=1)
        self.assertEqual(result["affected_claims"], {"C1": ["docs/other.md"]})
        self.assertEqual(result["action"], "re-review")
        self.doc("new.md", "# Added scope\n")
        self.assertIn("docs/new.md", self.checkpoint("resume", "review", code=1)["unmapped_changes"])

    def test_independent_failure_survives_transfer_and_cannot_be_skipped(self):
        self.files()
        self.save()
        reports = self.temp / "reports"
        reports.mkdir()
        raw = b'{"deficiency":"Record the production evidence gap"}\n'
        (reports / "shard.json").write_bytes(raw)
        self.info.update(stage="awaiting-correction-approval", next="Ask owner for correction scope",
                         pending=["Record the production evidence gap"])
        self.save("--after", "1", "--artifacts", reports)
        self.plan.unlink()  # the next process has no access to the original chat's plan or report
        (reports / "shard.json").unlink()
        result = self.checkpoint("resume", "review", code=1)
        self.assertEqual(result["action"], "wait-for-human-correction-approval")
        self.assertEqual(Path(result["artifacts"][0]).read_bytes(), raw)
        self.plan.write_bytes(Path(result["plan_file"]).read_bytes())
        self.info["stage"] = "approved"
        self.assertIn("fresh human approval", self.save("--after", "2", code=2)["error"])
        self.info["stage"] = "planning"
        self.assertIn("fresh human approval", self.save("--after", "2", code=2)["error"])
        self.info["stage"] = "approved"
        self.info["approval"].update(source="issue 8/comment 5", quote="Approve fixing docs/intro.md only.",
                                     corrects_revision=2)
        self.save("--after", "2")
        self.assertEqual(self.checkpoint("resume", "review")["revision"], 3)
        self.assertIn("latest revision", self.save("--after", "2", code=2)["error"])

    def test_falsified_saved_material_and_old_approval_are_rejected(self):
        self.files()
        self.info["approval"]["plan_sha256"] = "f" * 64
        self.assertIn("exact v3 plan bytes", self.save(code=2)["error"])
        self.info["approval"]["plan_sha256"] = hashlib.sha256(self.plan.read_bytes()).hexdigest()
        self.save()
        result = self.checkpoint("resume", "review")
        Path(result["plan_file"]).write_text("{}", encoding="utf-8")
        self.assertIn("material changed", self.checkpoint("resume", "review", code=2)["error"])

    def test_second_handoff_retains_original_artifacts_drift_and_human_gate(self):
        self.files()
        self.save()
        artifacts = self.temp / "incoming"
        artifacts.mkdir()
        (artifacts / "independent.json").write_bytes(b'{"outcome":"deficiency"}\n')
        self.info.update(stage="awaiting-correction-approval", pending=["Missing production evidence"],
                         next="Wait for owner")
        self.save("--after", "1", "--artifacts", artifacts)
        self.doc("other.md", "# Evidence was changed elsewhere\n")
        (artifacts / "independent.json").unlink()
        (artifacts / "note.txt").write_text("shift handoff", encoding="utf-8")
        self.info["pending"] = ["Await answer"]
        self.save("--after", "2", "--artifacts", artifacts)
        # A different checkout and a copied store use a shared explicit project identity.
        fresh = self.temp / "second-machine"
        shutil.copytree(self.repo, fresh / "project")
        shutil.copytree(self.store, fresh / "store")
        self.repo, self.store = fresh / "project", fresh / "store"
        result = self.checkpoint("resume", "review", code=1)
        self.assertEqual(result["action"], "wait-for-human-correction-approval")
        self.assertEqual(result["affected_claims"], {"C1": ["docs/other.md"]})
        self.assertIn("Missing production evidence", result["progress"]["pending"])
        self.assertEqual({Path(p).name for p in result["artifacts"]}, {"note.txt", "independent.json"})

    def test_failed_shard_does_not_count_as_synthesis(self):
        self.files()
        raw = self.temp / "reports"
        raw.mkdir()
        (raw / "shard.json").write_text('{"outcome":"deficiency"}', encoding="utf-8")
        self.info.update(stage="complete", next="Archive", synthesis={"manifest": "shard.json", "report": "shard.json"})
        self.assertTrue(self.save("--artifacts", raw, code=2)["error"])
        self.assertEqual(self.checkpoint("list")["reviews"], [])

    def test_resaving_partial_apply_preserves_drift_until_write_is_reconciled(self):
        self.files()
        self.save()
        name = "docs/intro.md"
        reports = self.temp / "reports"
        reports.mkdir()
        (reports / "original.md").write_bytes((self.repo / name).read_bytes())
        self.info.update(stage="applying", changed_files=[name])
        first = self.doc("intro.md", "# First implementation\n")
        before = hashlib.sha256(first.read_bytes()).hexdigest()
        self.save("--after", "1", "--artifacts", reports)
        self.assertEqual(self.checkpoint("resume", "review")["action"], "applying")
        self.doc("intro.md", "# Collaborator revision\n")
        self.assertIn(name, self.checkpoint("resume", "review", code=1)["changed_paths"])
        self.save("--after", "2")
        resumed = subprocess.run([sys.executable, "-X", "utf8", SCRIPTS / "review_checkpoint.py",
                                  "--repo-root", self.repo, "--store", self.store, "--project-id", "test-project",
                                  "resume", "review"], capture_output=True, encoding="utf-8")
        if resumed.returncode == 0:
            self.fail("repeat handoff cleared a collaborator's edit")
        self.assertEqual(resumed.returncode, 1, resumed.stderr)
        self.assertIn(name, json.loads(resumed.stdout)["changed_paths"])
        evidence = self.temp / "writes.json"
        evidence.write_text(json.dumps({name: {"before": before, "after": before}}), encoding="utf-8")
        self.assertIn("hashes", self.save("--after", "3", "--updated-writes", evidence, code=2)["error"])
        reconciled = self.doc("intro.md", "# Reviewed edits from both contributors\n")
        after = hashlib.sha256(reconciled.read_bytes()).hexdigest()
        evidence.write_text(json.dumps({name: {"before": before, "after": after}}), encoding="utf-8")
        self.save("--after", "3", "--updated-writes", evidence)
        self.assertEqual(self.checkpoint("resume", "review")["action"], "applying")
        print("Checkpoint reported collaborator drift until reconciliation")

    def test_completed_bundle_covers_shard_only_files_and_retains_raw_reports(self):
        fixture = upstream_merge.MergeClosureAuditsTests("test_merge_output_accepts_a_fresh_complete_synthesis_report")
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        for clause in fixture.clauses:
            for target in clause["coverage_targets"]:
                if target["path"] == "docs/a.md":
                    target["synthesis_obligation"] = "none"
        fixture.manifest = fixture.prepare(fixture.clauses)
        fixture.manifest_path.write_text(json.dumps(fixture.manifest), encoding="utf-8")
        for batch, path in zip(fixture.manifest["batches"], fixture.report_paths):
            path.write_text(json.dumps(fixture.make_report(fixture.manifest, batch["batch_id"])), encoding="utf-8")
        fixture.make_and_validate_synthesis(extra_examined=["docs/a.md"])
        sys.path.insert(0, str(SCRIPTS))
        try:
            from review_checkpoint import require_synthesis
        finally:
            sys.path.remove(str(SCRIPTS))
        proof = {"synthesis": {"manifest": "merged.json", "report": "synthesis-report.json"}}
        files = {"artifacts/" + p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in fixture.report_paths}
        # The CLI canonicalizes explicit roots, including a Windows runner's short TEMP alias.
        root = fixture.root.resolve()
        args = (root, root, proof, root / "plan.json")
        require_synthesis(*args, files)
        with self.assertRaisesRegex(ValueError, "original validated shard"):
            require_synthesis(*args, {})
        fixture.write("docs/a.md", "different shard-only contents")
        with self.assertRaisesRegex(ValueError, "coverage changed"):
            require_synthesis(*args, files)

    def test_ci_blocks_archived_current_entry_and_accepts_history_and_examples(self):
        self.doc("plans/completed/fix.md", "# Completed\n")
        index = "plans/active/README.md"
        link = "- [Fix](../completed/fix.md)\n"
        self.doc(index, "# Index\n## 当前计划\n" + link)
        result = self.run_tool("scan_docs.py", "--ci", code=1)
        self.assertEqual([f["type"] for f in result["blocking"]], ["archived_plan_listed_as_active"])
        self.doc(index, "# Index\n## 当前计划\n~~~md\n" + link + "~~~\n<!--\n" + link
                 + "-->\n## 历史\n### 当前计划\n" + link + "## Examples\n- [Sample](absent.md)\n")
        self.assertFalse(self.run_tool("scan_docs.py", "--ci")["blocking"])

    def test_ci_keeps_semantic_signals_advisory_and_blocks_an_actual_broken_link(self):
        self.doc("architecture/domain-boundaries.md", "# Domain\n\nThe migration is deployed in production.\n")
        self.assertTrue(self.run_tool("scan_docs.py", code=1)["findings"])
        report = self.run_tool("scan_docs.py", "--ci")
        self.assertTrue(report["advisory"])
        self.doc("intro.md", "# Index\n- [Spec](missing.md)\n")
        self.assertEqual(self.run_tool("scan_docs.py", "--ci", code=1)["blocking"][0]["type"], "broken_internal_link")
        self.doc("missing.md", "# Recovered\n")
        self.assertFalse(self.run_tool("scan_docs.py", "--ci")["blocking"])
        self.assertTrue(self.run_tool("scan_docs.py", "--ci", "--docs-root", "absent", code=2)["errors"])

    def test_plan_layouts_with_shared_filenames_keep_separate_indexes(self):
        for layout in ("plans", "exec-plans"):
            self.doc(f"{layout}/active/export.md", "# Export\n")
            self.doc(f"{layout}/completed/retired.md", "# Retired\n")
            self.doc(f"{layout}/active/README.md", "# Index\n## 当前计划\n- [Export](export.md)\n")
        self.assertFalse(self.run_tool("scan_docs.py", "--ci")["blocking"])
        index = "exec-plans/active/README.md"
        self.doc(index, "# Index\n## 当前计划\n### Releases\n- [Old](../completed/retired.md)\n")
        blocking = self.run_tool("scan_docs.py", "--ci", code=1)["blocking"]
        self.assertEqual({f["type"] for f in blocking}, {"archived_plan_listed_as_active", "active_plan_missing_from_index"})
        finding = next(f for f in blocking if f["type"] == "archived_plan_listed_as_active")
        self.assertEqual(finding["file"], "docs/" + index)
        findings = self.run_tool("scan_docs.py", code=1)["findings"]
        self.assertIn(finding["finding_key"], [f["finding_key"] for f in findings])
        missing = [f["file"] for f in findings if f["type"] == "active_plan_missing_from_index"]
        self.assertEqual(missing, ["docs/" + index])
        (self.repo / "docs" / index).unlink()
        finding, = self.run_tool("scan_docs.py", "--ci", code=1)["blocking"]
        self.assertEqual(finding["type"], "active_plan_index_missing")
        self.assertEqual(finding["evidence"]["expected_index"], "docs/" + index)


if __name__ == "__main__":
    unittest.main()
