"""Choose scenarios, invalidate their previous verdicts, then collect fresh originals."""
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import tempfile
import uuid

from active_features import INDEX, active_mode, active_view
from feature_evidence import (HASH, STORE, accepted_model_review, contract_hash, digest, encode,
                              record_requirement, validate_record)
from evidence_contract import portable
from feature_registry import LEDGER, POLICY, inspect_features, local_file, read_json, states_for
from gate_runtime import candidate_version
from release_features import capture, immutable, publication_lock, replace, writable
from review_storage import report, retire

REFRESH = "active inventory or entry evidence needs refresh: run verify_behavior.py activate"


def signature(root, key, row, flags, runner, target):
    switch = row.get("scenario_of", key)
    # Unless explicitly narrowed, a probe may read the entire supplied gate snapshot.
    if "depends_on_gates" in row:
        flags = {k: flags.get(k) for k in [switch, *row["depends_on_gates"]]}
    engine = {name: digest(Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")) for name in (
        "release_features.py", "scenario_review.py", "entry_observation.py", "gate_runtime.py",
        "gate_mutations.py", "feature_evidence.py", "evidence_contract.py", "feature_registry.py")}
    return digest(encode([key, row, contract_hash(root, row, runner), flags, switch,
                          read_json(local_file(root, POLICY)), target, sys.platform, sys.version, engine]))


def reviewed(root, key, row, runner, previous, pointer):
    """A model judgment is valid only for the original active snapshot of this exact run."""
    if not pointer or not pointer.get("model_review") or pointer["digest"] != previous.get("active"):
        return False
    sha = pointer["digest"]
    record = validate_record(root, f"{STORE}/{key}/{sha}", key, sha, row, "workflow", "active", runner, root)
    return (record.get("review_run", {}).get("id") == previous.get("id") and
            accepted_model_review(key, record_requirement(key, record), pointer, record["files"]))


def reason(root, out, key, row, runner, signature, previous):
    if not previous:
        return "首次采集"
    if previous.get("status") != "passed":
        return "上次未通过或未完成"
    if previous.get("input") != signature:
        return "登记、依赖、配置或执行环境变化"
    try:
        sha = previous["digest"]
        if not HASH.fullmatch(sha):
            return "原件索引无效"
        record = validate_record(out, f"{key}/{sha}", key, sha, row, previous["version"],
                                 previous["target"], runner, root)
        if record["review_run"]["id"] != previous["id"]:
            return "原件来源不匹配"
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        return "上次原件缺失或校验失败"


def refresh_page(root, active, rows, flags, runner):
    replace(writable(root, INDEX), encode(active))
    page, _, gaps = active_view(root, rows, flags, runner)
    replace(writable(root, LEDGER), page.encode())
    return gaps


def as_active(root, key, source, record):
    # The live inventory has its own identity. Only this very run's originals can be bound to it.
    record = dict(record, version="workflow", target="active")
    raw = encode(record)
    sha = digest(raw)
    replace(source / "record.json", raw)
    immutable(source, writable(root, f"{STORE}/{key}/{sha}"))
    return {"digest":sha}


def run(root, out, *, mode, features):
    with publication_lock(root):
        # The caller's read-only probe may have preceded another writer.
        audit, flags, rows, runner = inspect_features(root)
        return locked_run(root, out, audit, flags, rows, runner, mode, features)


def locked_run(root, out, audit, flags, rows, runner, mode, features):
    version = candidate_version(root)
    target = os.environ.get("HARNESS_EVIDENCE_TARGET") or "candidate"
    ci = os.environ.get("CI", "").lower() in {"true", "1"}
    live = not ci and active_mode(root)
    available = {k:r for k,r in rows.items() if r["state"] != "retired"}
    parents = {r.get("scenario_of", k) for k,r in available.items()}
    if not audit["errors"] and set(features) - parents:
        raise ValueError("unknown or retired feature: " + ", ".join(sorted(set(features)-parents)))
    errors = [error for error in audit["errors"] if error != REFRESH or not live]
    if out.is_symlink() or out.absolute() != out.resolve():
        raise ValueError("redirected evidence output")
    out = out.resolve()
    if out == root or out.is_relative_to(root / STORE) or out.is_relative_to(root / ".git"):
        raise ValueError("unsafe evidence output")
    out.mkdir(parents=True, exist_ok=True)
    index = writable(out, "bundle.json")
    old = read_json(index) if index.is_file() else {}
    if not isinstance(old, dict):
        raise ValueError("invalid candidate index")
    if old and not old.get("review_format") and not {"features", "target", "version"}.issubset(old):
        raise ValueError("refusing to overwrite an unrelated bundle.json")
    page = writable(out, "index.html")
    if page.exists() and (old.get("review_format") != 1 or old.get("page_sha256") != digest(page.read_bytes())):
        raise ValueError("refusing to replace an unrelated or edited index.html")
    results = old.get("results", {}) if old.get("review_format") == 1 else {}
    if errors:
        failure = "\n".join(errors)
        # Preserve the historical originals but withdraw the previous candidate immediately.
        for item in results.values():
            item["status"] = "blocked"
        rejected = dict(review_format=1, mode=mode, review_status="blocked", version=version,
                        target=target, started=datetime.now(timezone.utc).isoformat(),
                        selected=[], skipped=sorted(results), results=results,
                        features={}, error=portable(failure))
        replace(index, encode(rejected))
        report(out, rejected)
        raise ValueError(failure)
    active = read_json(local_file(root, INDEX)) if live else {}
    selected, reasons, inputs = [], {}, {}
    deferred = []
    for key, row in available.items():
        if features and row.get("scenario_of", key) not in features:
            continue
        if mode == "release" and row["state"] == "development":
            continue
        inputs[key] = signature(root, key, row, flags, runner, target)
        why = {"selected":"指定功能全部场景", "full":"全量重测", "release":"发布前重测"}.get(mode)
        if not why:
            prior = results.get(key, {})
            if prior.get("status") == "pending" and prior.get("input") == inputs[key] and reviewed(
                    root, key, row, runner, prior, active.get(key)):
                prior["status"] = "passed"
            # An unprovisioned interactive development fixture is not a daily test.
            # Explicit full/selected runs must still try it and fail closed without a live session.
            if (row["state"] == "development" and row.get("interactive") is True and
                    (not prior or prior.get("input") == inputs[key] and prior.get("status") == "blocked")):
                deferred.append(key)
                continue
            why = reason(root, out, key, row, runner, inputs[key], results.get(key))
            if not why and key in audit.get("pending_evidence", []):
                why = "激活原件需要补验"
        if why:
            selected.append(key)
            reasons[key] = why
        elif "mutations" in row:
            print(f"SKIP mutations {key}: unchanged inputs")
    session = dict(id=uuid.uuid4().hex, started=datetime.now(timezone.utc).isoformat())
    bundle = dict(review_format=1, version=version, target=target, mode=mode, **session,
                  review_status="running", results=results, selected=selected,
                  skipped=sorted(set(available)-set(selected)), deferred=deferred, features={})
    if deferred:
        print("NOT RUN: interactive development scenarios require a live session: "+", ".join(deferred))
    # Persist cleanup hints through a hard kill. Never use caller-provided paths.
    previous = [(row[0],row[1],row[2],row[3]) for row in old.get("superseded", [])
                if isinstance(row,list) and len(row)==4 and type(row[0]) is bool
                and all(isinstance(v, str) for v in row[1:])]
    for key in set(results) - set(available) | set(selected):
        prior = results.pop(key, {})
        for field in ("digest", "active"):
            if prior.get(field):
                previous.append((field == "active", key, prior[field], prior.get("id")))
    for key in selected:
        results[key] = dict(**session, version=version, target=target, status="running",
                            input=inputs[key], reason=reasons[key], commands=[])
    if live:
        active = {k:v for k,v in active.items() if k not in selected and k in available
                  and rows[k]["state"] in {"released", "withdrawing"}}
    bundle["superseded"] = previous
    # A kill at any later point leaves a non-publishable manifest, never the prior pass.
    if old.get("page_sha256"):
        bundle["page_sha256"] = old["page_sha256"]
    replace(index, encode(bundle))
    report(out, bundle)
    completed = 0
    errors = []
    try:
        if live and (selected or REFRESH in audit["errors"]):
            refresh_page(root, active, rows, flags, runner)
        for key in selected:
            info, row = results[key], rows[key]
            try:
                if "mutations" in row:
                    from gate_mutations import verify_mutations
                    verify_mutations(root, flags, rows, runner, selection=[key],
                                     automatic=mode == "incremental", log=info["commands"])
                with tempfile.TemporaryDirectory(prefix="scenario-capture-") as tmp:
                    tmp = Path(tmp).resolve()
                    sample = capture(root, tmp, version, target, [key], session=session, log=info["commands"])
                    check, now_flags, now_rows, now_runner = inspect_features(root, publication=False)
                    if (check["status"] != "checked" or now_rows.get(key) != row
                            or signature(root, key, row, now_flags, now_runner, target) != inputs[key]):
                        raise ValueError("inputs changed during capture")
                    item = sample["features"][key]
                    sha = item["digest"]
                    source = tmp / key / sha
                    record = read_json(local_file(source, "record.json"))
                    request = sample.get("model_requests", {}).get(key)
                    immutable(source, writable(out, f"{key}/{sha}"))
                    info.update(digest=sha, status="pending" if request else "passed")
                    if live and row["state"] in {"released", "withdrawing"}:
                        active[key] = as_active(root, key, source, record)
                        info["active"] = active[key]["digest"]
                    bundle["features"][key] = item
                    if request:
                        bundle.setdefault("model_requests", {})[key] = request
                        print(f"PENDING: {key} model review")
                    completed += len(states_for(row))
            except (ValueError, RuntimeError, OSError) as exc:
                blocked = "Live desktop capture required" in str(exc)
                info.update(status="blocked" if blocked else "failed", error=portable(str(exc)))
                errors.append(f"{key}: {exc}")
            info["commands"] = portable(info["commands"])
            replace(index, encode(bundle))
        if live and (selected or REFRESH in audit["errors"]):
            refresh_page(root, active, rows, flags, runner)
        if errors:
            raise ValueError("\n".join(errors))
        bundle["review_status"] = "pending" if bundle.get("model_requests") else "passed"
    except BaseException as exc:
        aborted = not isinstance(exc, Exception)
        blocked = any(results[key]["status"]=="blocked" for key in selected)
        failed = any(results[key]["status"]=="failed" for key in selected)
        status = "blocked" if blocked and not failed else "failed"
        bundle.update(review_status="interrupted" if aborted else status, error=portable(str(exc)))
        for key in selected:
            if results[key]["status"] == "running":
                results[key]["status"] = "interrupted" if aborted else "blocked"
        raise
    finally:
        bundle.pop("superseded", None)
        replace(index, encode(bundle))
        report(out, bundle)
        print(f"Evidence: {out / 'index.html'}", flush=True)
        retire(root, out, previous)
    print(f"{bundle['review_status'].upper()}: {completed} feature gate observations; "
          f"{len(selected)} scenarios captured, {len(bundle['skipped'])} not rerun")
    return bundle
