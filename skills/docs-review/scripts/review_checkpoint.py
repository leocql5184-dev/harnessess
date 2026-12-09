"""Persist and resume an upstream v3 review outside the reviewed repository."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from scan_docs import DocsReviewError, SCANNER_SHA256, collect_markdown_files, resolve_roots
from validate_closure_audit import ClosureAuditError, select_dispatch, validate_report
from validate_docs_review import validate


WAIT = "awaiting-correction-approval"
STAGES = {"planning", "awaiting-plan-approval", "approved", "applying", "closure-review", WAIT, "complete"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def safe(root, name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("expected a relative path")
    rel = Path(name)
    if rel.anchor or ".." in rel.parts or any(p.casefold() == ".git" for p in rel.parts):
        raise ValueError(f"invalid repository or artifact path: {name}")
    path = root / rel
    if path.resolve() != path:
        raise ValueError(f"redirected path: {name}")
    return path


def file_hash(root, name):
    path = safe(root, name)
    return sha(path.read_bytes()) if path.is_file() else None


def project_store(args):
    root = args.repo_root.resolve(strict=True)
    identity = args.project_id
    if not identity:
        try:
            def git(*argv):
                return subprocess.check_output(["git", "-C", str(root), *argv], stderr=subprocess.DEVNULL).decode().strip()
            identity = git("config", "--get", "remote.origin.url") + "|" + git("rev-parse", "--show-prefix")
        except (OSError, subprocess.CalledProcessError):
            identity = str(root)
    store = args.store.expanduser().resolve()
    if store.is_relative_to(root):
        raise ValueError("choose a checkpoint store outside the reviewed repository")
    # 128 bits identifies a local project while leaving space for report paths on Windows.
    return root, safe(store, sha(identity.encode())[:32])


def last(folder):
    versions = sorted(p for p in folder.glob("*") if re.fullmatch(r"[0-9]{8}", p.name) and p.is_dir())
    return versions[-1] if versions else None


def load(folder):
    path = folder / "checkpoint.json"
    data = json.loads(path.read_bytes())
    expected = data.pop("checksum")
    if sha(encode(data)) != expected or data["revision"] != int(folder.name) or data["version"] != 1:
        raise ValueError("checkpoint metadata damaged or in the wrong revision")
    for name, digest in data["files"].items():
        if file_hash(folder.resolve(), name) != digest:
            raise ValueError(f"checkpoint material changed: {name}")
    return data


def check_progress(progress, plan, plan_hash):
    stage = progress["stage"]
    if stage not in STAGES or not isinstance(progress["next"], str) or not progress["next"].strip():
        raise ValueError("specify a known stage and a concrete next action")
    pending = progress["pending"]
    if not isinstance(pending, list) or not all(isinstance(s, str) and s.strip() for s in pending):
        raise ValueError("pending must list the open questions or actions")
    if stage == WAIT and not pending:
        raise ValueError("preserve the actual independent-review findings awaiting human approval")
    def citation(proof):
        return isinstance(proof, dict) and all(isinstance(proof.get(k), str) and proof[k].strip()
                                               for k in ("by", "source", "quote"))
    decisions = progress.get("decisions", {})
    if not isinstance(decisions, dict) or not all(citation(v) for v in decisions.values()):
        raise ValueError("each recorded human decision needs by, source and the actual quote")
    for claim in plan.get("claims", []):
        authority = claim.get("authority", {})
        if authority.get("kind") == "human_resolution" and authority.get("resolution_id") not in decisions:
            raise ValueError(f"missing human source for {claim['claim_id']}")
    if stage not in {"planning", "awaiting-plan-approval"}:
        approval = progress.get("approval")
        if not citation(approval) or approval.get("plan_sha256") != plan_hash:
            raise ValueError("record the actual approval bound to these exact v3 plan bytes")


def upstream_gate(root, docs, scope, plan_file, phase, changed_files=()):
    result = validate(argparse.Namespace(repo_root=str(root), docs_root=docs, scope=scope,
                                         phase=phase, plan_file=str(plan_file), changed_file=list(changed_files)))
    return result["findings"]


def require_synthesis(root, artifacts, progress, plan_file, files):
    closure = progress.get("synthesis", {})
    manifest = json.loads(safe(artifacts, closure.get("manifest")).read_bytes())
    raw = json.loads(safe(artifacts, closure.get("report")).read_bytes())
    audit, batch, role, clauses = select_dispatch(manifest, "synthesis", None)
    plan_bytes = plan_file.read_bytes()
    plan = json.loads(plan_bytes)
    if not clauses or any(c.get("review_plan_sha256") != sha(plan_bytes) for c in clauses):
        raise ValueError("synthesis belongs to a different plan or predates plan-bound handoff")
    retained = {value for name, value in files.items() if name.startswith("artifacts/")}
    reports = manifest["validated_shard_reports"]
    if not reports or any(ref["sha256"] not in retained for ref in reports):
        raise ValueError("include the original validated shard report bytes in the handoff artifacts")
    shard_clauses = [c for batch_data in manifest["batches"] for c in batch_data["dispatch"]["verification_clauses"]]
    expected = {name for name, entry in plan["audit_scope_manifest"].items() if entry["post_state"] == "present"}
    observed = {t["path"] for c in shard_clauses for t in c["coverage_targets"]}
    if observed != expected:
        raise ValueError("completed shard coverage does not match this plan")
    for clause in shard_clauses + clauses:
        for target in clause.get("coverage_targets", []):
            if file_hash(root, target["path"]) != target["sha256"]:
                raise ValueError(f"synthesis coverage changed: {target['path']}")
    result = validate_report(clauses, raw, audit, "synthesis", batch, role)
    if result["errors"] or result["findings"]:
        raise ValueError("original independent synthesis gate has not passed")


def inputs(root, docs, scope, plan):
    _, docs_path, scoped_path, _ = resolve_roots(str(root), docs, scope)
    inventory = {p.relative_to(root).as_posix() for p in collect_markdown_files(scoped_path, docs_path)}
    watched = inventory | set(plan.get("baseline_manifest", {})) | set(plan.get("approved_files", []))
    watched.update(plan.get("audit_scope_manifest", {}))
    return {name: file_hash(root, name) for name in sorted(watched)}, inventory


def save(args, root, folder):
    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes)
    progress = json.loads(args.progress.read_bytes())
    if plan.get("plan_schema_version") != 3:
        raise ValueError("use the original schema-v3 plan")
    stage = progress["stage"]
    check_progress(progress, plan, sha(plan_bytes))
    prior = last(folder)
    number = int(prior.name) if prior else 0
    if args.after != number or number >= 99999999:
        raise ValueError(f"latest revision is {number}; resume before saving with --after")
    if prior:
        previous = load(prior)
        old = previous["progress"]
        if old["stage"] == stage == WAIT:
            if previous["files"]["plan.json"] != sha(plan_bytes) or progress.get("approval") != old["approval"]:
                raise ValueError("preserve the stopped plan and approval until a correction scope is approved")
            progress["pending"] = list(dict.fromkeys(old["pending"] + progress["pending"]))
        if old["stage"] == WAIT and stage != WAIT:
            approval = progress.get("approval", {})
            if (stage != "approved" or approval.get("corrects_revision") != number
                    or approval.get("source") == old["approval"]["source"] and approval.get("quote") == old["approval"]["quote"]):
                raise ValueError("independent findings still require fresh human approval for this exact correction plan")
    root_docs = args.docs_root
    current, inventory = inputs(root, root_docs, args.scope, plan)
    hashes = dict(current)
    hashes.update(plan.get("baseline_manifest", {}))
    audit_scope = plan.get("audit_scope_manifest", {})
    if audit_scope:
        inventory = {path for path, entry in audit_scope.items() if entry["baseline_state"] == "present"}
    same_plan = prior and previous["files"]["plan.json"] == sha(plan_bytes)
    recorded_writes = set()
    if same_plan:
        if (root_docs, args.scope) != (previous["docs_root"], previous["scope"]):
            raise ValueError("the same saved plan cannot be rebound to a different scope")
        hashes = dict(previous["inputs"])
        inventory = set(previous["inventory"])
        recorded_writes.update(previous.get("recorded_writes", old.get("changed_files", [])))
    writes = progress.get("changed_files", [])
    if not isinstance(writes, list) or not set(writes) <= set(plan.get("approved_files", [])):
        raise ValueError("changed_files must be actual writes from the approved file list")
    can_record = stage in {"applying", "closure-review", WAIT, "complete"} and not (prior and old["stage"] == WAIT)
    updates = json.loads(args.updated_writes.read_bytes()) if args.updated_writes else {}
    if not isinstance(updates, dict) or (updates and not can_record) or not set(updates) <= recorded_writes.intersection(writes):
        raise ValueError("updated writes must refer to previously recorded, approved files being edited")
    for name, evidence in updates.items():
        if evidence != {"before": hashes[name], "after": current.get(name)}:
            raise ValueError(f"updated write does not match the saved and current file hashes: {name}")
    if can_record:
        for name in set(writes).difference(recorded_writes).union(updates):
            hashes[name] = current.get(name)
            if hashes[name] is None:
                inventory.discard(name)
            else:
                inventory.add(name)
        recorded_writes.update(writes)
    if stage in {"approved", "complete"}:
        phase = "pre-apply" if stage == "approved" else "post-apply"
        findings = upstream_gate(root, root_docs, args.scope, args.plan, phase, writes if stage == "complete" else ())
        if findings:
            raise ValueError(f"original {phase} gate failed: " + ", ".join(f["type"] for f in findings))
    folder.mkdir(parents=True, exist_ok=True)
    revision = number + 1
    dest = folder / f"{revision:08d}"
    staged = Path(tempfile.mkdtemp(dir=folder))
    try:
        (staged / "plan.json").write_bytes(plan_bytes)
        files = {"plan.json": sha(plan_bytes)}
        if prior:
            for name, digest in previous["files"].items():
                if name.startswith("artifacts/"):
                    target = staged / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(prior / name, target)
                    files[name] = digest
        if args.artifacts:
            source = args.artifacts.resolve(strict=True)
            if not source.is_dir() or staged.is_relative_to(source):
                raise ValueError("choose a dedicated artifact directory")
            for path in sorted(source.rglob("*")):
                rel = path.relative_to(source).as_posix()
                if safe(source, rel).is_file():
                    target = staged / "artifacts" / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() and sha(path.read_bytes()) != files["artifacts/" + rel]:
                        raise ValueError(f"preserve original artifact {rel}; use a new relative path for a later round")
                    shutil.copyfile(path, target)
                    files["artifacts/" + rel] = sha(target.read_bytes())
        if stage in {WAIT, "closure-review", "complete", "applying"} and len(files) == 1:
            raise ValueError("include original review reports or progress artifacts for this stage")
        if stage == "complete":
            require_synthesis(root, staged / "artifacts", progress, staged / "plan.json", files)
        data = {"version": 1, "revision": revision, "docs_root": root_docs, "scope": args.scope,
                "progress": progress, "files": files, "inputs": hashes, "inventory": sorted(inventory),
                "recorded_writes": sorted(recorded_writes),
                "scanner_sha256": previous["scanner_sha256"] if same_plan else SCANNER_SHA256}
        data["checksum"] = sha(encode(data))
        (staged / "checkpoint.json").write_bytes(encode(data))
        os.rename(staged, dest)  # Concurrent writers cannot replace a nonempty published revision.
    finally:
        if staged.exists():
            shutil.rmtree(staged)
    return {"checkpoint": str(dest), "revision": revision, "stage": stage}


def resume(root, folder):
    directory = last(folder)
    if directory is None:
        raise ValueError("no saved review with this name")
    data = load(directory)
    plan_file = directory / "plan.json"
    plan = json.loads(plan_file.read_bytes())
    progress = data["progress"]
    from feature_registry import inspect_features
    feature_audit, _, _, _ = inspect_features(root)
    check_errors = list(feature_audit["errors"])
    drift = set()
    for name, prior in data["inputs"].items():
        try:
            if file_hash(root, name) != prior or (prior is None and safe(root, name).exists()):
                drift.add(name)
        except (OSError, ValueError, RuntimeError) as exc:
            drift.add(name)
            check_errors.append(str(exc))
    try:
        _, docs, scope, _ = resolve_roots(str(root), data["docs_root"], data["scope"])
        inventory = {p.relative_to(root).as_posix() for p in collect_markdown_files(scope, docs)}
        drift.update(inventory ^ set(data["inventory"]))
    except (DocsReviewError, OSError, RuntimeError, ValueError) as exc:
        check_errors.append(str(exc))
    by_claim = {}
    for claim in plan.get("claims", []):
        by_claim[claim["claim_id"]] = set(claim.get("scope", {}).get("subjects", []))
    group_claims = {}
    for group in plan.get("resolution_groups", []):
        group_claims[group["group_id"]] = group["claim_id"]
        refs = by_claim.setdefault(group["claim_id"], set())
        refs.update(group.get("target_docs", []))
        refs.update(ref["path"] for ref in group.get("basis", {}).get("references", []))
    for edit in plan.get("edit_contracts", []):
        for group_id in edit.get("group_ids", []):
            if group_id in group_claims:
                deps = by_claim[group_claims[group_id]]
                deps.update(edit.get("source_files", []))
                deps.update(edit.get("target_files", []))
    for name, page in plan.get("coverage_manifest", {}).items():
        for claim in page.get("semantic_claims", []) + page.get("removed_claims", []):
            by_claim.setdefault(claim["claim_id"], set()).add(name)
    stage = progress["stage"]
    findings = []
    if stage == "approved" and not check_errors:
        try:
            findings = upstream_gate(root, data["docs_root"], data["scope"], plan_file, "pre-apply")
        except (DocsReviewError, OSError, RuntimeError, ValueError) as exc:
            check_errors.append(str(exc))
    outdated = data["scanner_sha256"] != SCANNER_SHA256
    action = stage
    if stage == WAIT:
        action = "wait-for-human-correction-approval"
    elif drift or findings or outdated or check_errors:
        action = "re-review"
    elif stage == "approved":
        action = "verify-original-approval-before-apply"
    elif stage == "complete":
        try:
            require_synthesis(root, directory / "artifacts", progress, plan_file, data["files"])
        except (ClosureAuditError, OSError, ValueError, KeyError) as exc:
            check_errors.append(str(exc))
            action = "re-review"
    return {"action": action, "feature_audit": feature_audit, "recorded_stage": stage, "revision": data["revision"], "progress": progress,
            "approved_files": plan.get("approved_files", []), "plan_file": str(plan_file),
            "artifacts": [str(directory / n) for n in data["files"] if n.startswith("artifacts/")],
            "changed_paths": sorted(drift), "affected_claims": {k: sorted(v & drift) for k, v in by_claim.items() if v & drift},
            "unmapped_changes": sorted(drift.difference(*by_claim.values())), "scanner_changed": outdated,
            "pre_apply_findings": findings, "input_errors": check_errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--store", type=Path, default=Path.home() / ".docs-review")
    parser.add_argument("--project-id", help="explicit shared project key for different clones without a common origin")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("list")
    modes.add_parser("resume").add_argument("review")
    write = modes.add_parser("save")
    write.add_argument("review")
    write.add_argument("--plan", required=True, type=Path)
    write.add_argument("--progress", required=True, type=Path)
    write.add_argument("--docs-root", default="docs")
    write.add_argument("--scope")
    write.add_argument("--after", default=0, type=int)
    write.add_argument("--artifacts", type=Path)
    write.add_argument("--updated-writes", type=Path, help="JSON path-to-{before,after} hashes for intentional repeated writes")
    args = parser.parse_args()
    try:
        from feature_registry import require_capability
        require_capability("review-handoff")
        root, store = project_store(args)
        if args.mode == "list":
            result = {"reviews": sorted(p.name[7:] for p in store.glob("review-*") if last(p))}
        else:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.review):
                raise ValueError("use a short alphanumeric review name (hyphen and underscore allowed)")
            folder = safe(store, "review-" + args.review)
            result = save(args, root, folder) if args.mode == "save" else resume(root, folder)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(result.get("action") == "re-review" or result.get("action") == "wait-for-human-correction-approval")
    except (ClosureAuditError, DocsReviewError, OSError, ValueError, KeyError, RuntimeError, TypeError, AttributeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
