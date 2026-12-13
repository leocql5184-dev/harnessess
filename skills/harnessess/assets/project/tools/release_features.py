"""Capture observed user journeys and publish a confirmed release from immutable evidence."""

from contextlib import contextmanager
import os
import json
import sys
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

from feature_evidence import (CATALOG, CURRENT, STORE, contract_hash, current_view, digest,
                              encode, model_request, receipt_fields, validate_record, validate_trace)
from evidence_contract import import_proof
from feature_registry import LEDGER, inspect_features, local_file, published_claims, read_json, states_for


def writable(root, relative):
    path = root / relative
    if path.resolve() != path or not path.is_relative_to(root) or ".git" in path.relative_to(root).parts:
        raise ValueError(f"unsafe output: {relative}")
    return path


@contextmanager
def publication_lock(root):
    # The kernel releases the lock if a publisher is interrupted. Keep the inode stable.
    cache = writable(root, ".harnessess")
    cache.mkdir(exist_ok=True)
    ignore = writable(root, ".harnessess/.gitignore")
    if not ignore.exists():
        replace(ignore, b"*\n")
    with writable(root, ".harnessess/publication.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def replace(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(data)
        except BaseException:
            stream.close()
            pending.unlink(missing_ok=True)
            raise
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def immutable(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "record"
        shutil.copytree(source, staged)
        try:
            staged.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
        # Identical concurrent captures can share the same immutable content.
        if {p.name:p.read_bytes() for p in destination.iterdir()} != {p.name:p.read_bytes() for p in source.iterdir()}:
            raise ValueError(f"immutable evidence collision: {destination}")


def prior_model_review(root, key, record, sha, runner):
    """Trust only reviewed originals still verifiable through a formal repository receipt."""
    from active_features import INDEX
    from feature_evidence import accepted_model_review, meaningful, record_requirement
    for index, active in ((INDEX, True), (CURRENT, False)):
        if not (root / index).is_file():
            continue
        try:
            pointer = read_json(local_file(root, index)) or {}
            if not isinstance(pointer, dict):
                continue
            identity = (record["version"], record["target"])
            if active and identity != ("workflow", "active"):
                continue
            if not active:
                receipt_fields(pointer)
                if identity != (pointer["version"], pointer["target"]):
                    continue
            item = (pointer if active else pointer["features"]).get(key, {})
            if not isinstance(item,dict) or item.get("digest") != sha or not item.get("model_review"):
                continue
            if not active and not all(meaningful(item.get(k)) for k in ("by","observed")):
                continue
            validate_record(root, f"{STORE}/{key}/{sha}", key, sha, record["definition"],
                            record["version"], record["target"], runner, root)
            return accepted_model_review(key, record_requirement(key, record), item, record["files"])
        except (ValueError, OSError):
            continue
    return None


def check_artifacts(root, runner, key, record, directory):
    from gate_runtime import run_test
    row = record["definition"]
    assertion = local_file(root, row["artifact_assertion"])
    checks = {}
    for state in states_for(row):
        files = {i["file"]:record["files"][i["file"]] for i in record["evidence"]
                 if i["origin"] == "external" and i["state"] == state}
        result = run_test([*runner, str(assertion), key, state, str(directory)], root)
        if not files or result.returncode or json.loads(result.stdout) != dict(observed=row[state], files=files):
            raise ValueError(f"{key}: artifact assertion failed for {state}: {result.stdout} {result.stderr or ''}")
        checks[state] = dict(observed=row[state], files=files)
    return checks


def capture(root, out, version, target, selection=(), verify_current=False, *, session=None, log=None):
    from gate_runtime import run_test
    report, flags, rows, runner = inspect_features(root, publication=verify_current)
    if report["status"] != "checked":
        raise ValueError(f"feature evidence requires checked inventory: {report}")
    if not (root / CATALOG).is_file():
        raise ValueError("upgrade the legacy ledger before capturing release evidence")
    keys = list(selection) or [key for key, row in rows.items() if row["state"] != "retired"]
    if any(key not in rows or rows[key]["state"] == "retired" for key in keys):
        raise ValueError("unknown or retired capture selection")
    if not version.strip() or not target.strip():
        raise ValueError("capture needs a build version and target")
    index = {"version":version, "target":target, "features":{}}
    requests = {}
    reused = {}
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()
    for key in keys:
        row = rows[key]
        with tempfile.TemporaryDirectory(prefix="feature-observations-") as tmp:
            base = Path(tmp).resolve(strict=True)
            artifact = base / "record"
            artifact.mkdir()
            switch = row.get("scenario_of", key)
            states = {}
            evidence = []
            http_results = []
            entry = row["entry"]
            needs_http = (row.get("http") is not None or
                          re.search(r"\b(?:GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|TRACE|CONNECT)\s+(?:/|https?://)", entry, re.I)
                          or row["surface"] == "api" and re.search(r"\bhttps?://|\bHTTP\b", entry, re.I))
            if row["surface"] == "cli" and not row.get("entry_programs") and re.search(r"\b(?:python\d*|node|bash|pwsh)\s+|[\w./-]+\.(?:py|js|sh|ps1)\b", entry, re.I):
                raise ValueError(f"{key}: declare entry_programs for this CLI command")
            for state in states_for(row):
                other = "off" if state == "on" else "on"
                work = base / state
                work.mkdir()
                snapshot = base / "gates.json"
                snapshot.write_bytes(encode(dict(flags, **{switch:state=="on"}) if row.get("gate", True) else flags))
                environment = {"HARNESS_GATE_SNAPSHOT":str(snapshot), "HARNESS_EVIDENCE_DIR":str(work),
                               "PYTHONUTF8":"1", "PYTHONIOENCODING":"utf-8"}
                environment.update(HARNESS_SCENARIO=key, HARNESS_CAPTURE_DIR=str(base),
                                   HARNESS_CAPTURE_ID=session["id"] if session else base.name)
                argv = [*runner, row["probe"], switch]
                programs = row.get("entry_programs", [])
                boundary_file = base / (state + "-processes.json")
                function = entry if (row["surface"] == "api" and not needs_http and runner == ["python"]
                                     and re.fullmatch(r"[\w.]+\.\w+", entry)) else ""
                if programs or function:
                    if not isinstance(programs, list) or runner != ["python"]:
                        raise ValueError("entry_programs requires a Python probe and a list of product commands")
                    argv = [sys.executable, "-B", str(Path(__file__).with_name("entry_observation.py")),
                            row["probe"], switch, json.dumps(programs), str(boundary_file), function]
                result = run_test(argv, root, environment=environment, capture=log)
                lines = result.stdout.splitlines()
                if result.returncode or row[state] not in lines or row.get(other) in lines:
                    raise ValueError(f"{key} {state}: expected {row[state]!r}; observed:\n{result.stdout}\n{result.stderr or ''}")
                states[state] = read_json(local_file(work, "trace.json"))
                validate_trace(states[state])
                observed = []
                def retain(kind, data):
                    file = f"{state}-{kind}.json"
                    (artifact / file).write_bytes(encode(dict(data, entry=entry, state=state)))
                    evidence.append(dict(file=file, kind=kind, state=state, entry=entry, origin="harness"))
                if programs or function:
                    boundary = read_json(local_file(base, boundary_file.name))
                    observed.extend(boundary["steps"])
                    if programs:
                        retain("terminal-session", {"commands":boundary["commands"]})
                    if function:
                        retain("state-readback", {"calls":boundary["calls"]})
                if needs_http:
                    from entry_observation import http_observation
                    response, exchange = http_observation(root, row, state, environment)
                    http_results.append(response["result"])
                    observed.append(response)
                    retain("http-exchange", exchange)
                if row["surface"] == "ui":
                    observed = [dict(step, role="readback") for step in observed]
                states[state].extend(observed)
                evidence.extend(import_proof(work, state, artifact, entry))
            if len(http_results) == 2 and http_results[0] == http_results[1]:
                raise ValueError(f"{key}: identical HTTP responses in both gate states")
            record = dict(evidence_version=2, evidence=evidence, feature=key, version=version, target=target,
                          definition=row, contract=contract_hash(root,row,runner), states=states,
                          files={p.name:digest(p.read_bytes()) for p in artifact.iterdir()})
            if "artifact_assertion" in row:
                record["artifact_checks"] = check_artifacts(root, runner, key, record, artifact)
            if session:
                for item in evidence:
                    if (item["kind"] in {"screenshot", "recording"} and
                            session["id"] not in item.get("source", "")):
                        raise ValueError(f"{key}: fresh media must identify this HARNESS_CAPTURE_ID in source")
                record["review_run"] = session
            raw = encode(record)
            (artifact / "record.json").write_bytes(raw)
            sha = digest(raw)
            validate_record(base, "record", key, sha, row, version, target, runner, root)
            immutable(artifact, writable(out, f"{key}/{sha}"))
            index["features"][key] = {"digest":sha}
            request = model_request(key, record, sha)
            if request:
                review = prior_model_review(root, key, record, sha, runner)
                if review:
                    reused[key] = review
                else:
                    requests[key] = request
    if requests:
        index["model_requests"] = requests
    if reused:
        index["reused_model_reviews"] = reused
    replace(writable(out, "bundle.json"), encode(index))
    if session:
        return index
    print(f"PASS: {sum(len(states_for(rows[k])) for k in keys)} feature gate observations; candidate evidence: {out / 'bundle.json'}")
    for key in requests:
        print(f"PENDING: {key} model review; criterion and evidence are in bundle.json")
    return index


def event_receipt(path):
    event = read_json(path)
    dep, status = event["deployment"], event["deployment_status"]
    attestation = dep["payload"]["harnessess"]
    if status["state"] != "success" or status.get("environment", dep["environment"]) != dep["environment"]:
        raise ValueError("deployment is not a confirmed success for this environment")
    if not re.fullmatch(r"[0-9a-f]{40,64}", dep["sha"]):
        raise ValueError("deployment has no immutable source revision")
    receipt = dict(status="success", target=dep["environment"], version=dep["sha"],
                   reference=status.get("log_url") or dep["url"], features=attestation["features"])
    if "previous" in attestation:
        receipt["previous"] = attestation["previous"]
    return receipt


def publish(root, deployment, bundle, github_event=None, release_root=None):
    report, flags, rows, runner = inspect_features(root, publication=False)
    if report["status"] != "checked":
        raise ValueError(f"cannot publish: {report}")
    receipt = event_receipt(github_event) if github_event else read_json(deployment)
    receipt_fields(receipt)
    bundle = bundle.resolve(strict=True)
    index = read_json(local_file(bundle, "bundle.json"))
    if isinstance(index, dict) and index.get("review_status", "passed") not in {"passed", "pending"}:
        raise ValueError("latest scenario review is incomplete or failed")
    if not isinstance(index, dict) or (index.get("version"), index.get("target")) != (receipt["version"],receipt["target"]):
        raise ValueError("candidate and deployment version/target differ")
    release = release_root.resolve(strict=True) if release_root else root
    if release_root:
        revision = subprocess.check_output(["git", "-C", str(release), "rev-parse", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(release), "status", "--porcelain"], text=True)
        if revision != receipt["version"] or dirty:
            raise ValueError("release source must be a clean checkout of the deployed revision")
    release_report, release_flags, release_rows, release_runner = inspect_features(release, publication=False)
    if release_report["status"] != "checked":
        raise ValueError(f"invalid deployment source: {release_report}")
    requests = index.get("model_requests", {})
    reused = index.get("reused_model_reviews", {})
    if (not isinstance(requests, dict) or not isinstance(reused, dict)
            or reused.keys() - receipt["features"].keys() or reused.keys() & requests.keys()):
        raise ValueError("invalid reused model reviews")
    if not isinstance(requests, dict) or not isinstance(index.get("features"), dict) or requests.keys() - index["features"].keys():
        raise ValueError("invalid model review request index")
    for key, info in receipt["features"].items():
        if index.get("features", {}).get(key) != {"digest":info["digest"]}:
            raise ValueError(f"{key}: deployment review did not select this captured artifact")
        sha = info["digest"]
        record = read_json(local_file(bundle, f"{key}/{sha}/record.json"))
        if "artifact_assertion" in release_rows[key]:
            # Validate the candidate against the deployed registration before selecting any executable.
            validate_record(bundle, f"{key}/{sha}", key, sha, release_rows[key],
                            receipt["version"], receipt["target"], release_runner, release)
            if check_artifacts(release,release_runner,key,record,bundle/key/sha) != record.get("artifact_checks"):
                raise ValueError(f"{key}: published original failed its registered assertion")
        expected_request = model_request(key, record, sha)
        if key in reused:
            review = prior_model_review(root, key, record, sha, release_runner)
            if not expected_request or not review or review != reused[key]:
                raise ValueError(f"{key}: model review is not backed by a matching formal receipt")
            info.setdefault("model_review", review)
            continue
        if requests.get(key) != expected_request or (key in requests and expected_request is None):
            raise ValueError(f"{key}: model review request differs from the captured criterion or artifacts")
    current_view(release, release_rows, release_flags, release_runner, receipt, evidence_root=bundle)
    from active_features import active_mode, DEPLOYED
    for name, line, key in ([] if active_mode(root) else published_claims(root)):
        if key not in receipt["features"]:
            raise ValueError(f"{name}:{line}: {key} has no confirmed deployment")
    destination = writable(root, CURRENT)
    if active_mode(root):
        config = read_json(local_file(release, "tools/feature-audit.json"))
        snapshots = {src: read_json(local_file(release, src)) for src in config["sources"]}
        receipt["gate_sources"] = {key: [src for src, values in snapshots.items() if release_rows[key].get("scenario_of", key) in values]
                                   for key in receipt["features"]}
    page = writable(root, DEPLOYED if active_mode(root) else LEDGER)
    with publication_lock(root):
        previous = read_json(local_file(root, CURRENT))
        if receipt != previous and receipt.get("previous") != (digest(encode(previous)) if previous else None):
            raise ValueError("release changed: bind previous to the current receipt digest")
        for key, info in receipt["features"].items():
            prefix = f"{key}/{info['digest']}"
            # Only copy validated files; ignore all other probe or external bundle output.
            record = read_json(local_file(bundle, prefix + "/record.json"))
            with tempfile.TemporaryDirectory() as temp:
                staging = Path(temp)
                for name in [*record["files"], "record.json"]:
                    shutil.copyfile(local_file(bundle, f"{prefix}/{name}"), staging / name)
                immutable(staging, writable(root, f"{STORE}/{prefix}"))
        # Revalidate the saved bytes before switching the published inventory.
        view, _ = current_view(root, rows, flags, runner, receipt, historical=active_mode(root),
                               archive_sources=receipt.get("gate_sources") if active_mode(root) else None)
        old = page.read_bytes()
        replace(page, view.encode())
        try:
            replace(destination, encode(receipt))
        except BaseException:
            replace(page, old)
            raise
    print(f"Current receipt digest: {digest(encode(receipt))}")
    print(f"Published {len(receipt['features'])} current features for {receipt['target']} / {receipt['version']}")


def refresh(root):
    report, flags, rows, runner = inspect_features(root, publication=False)
    if report["status"] != "checked":
        raise ValueError(f"cannot refresh: {report}")
    with publication_lock(root):
        from active_features import active_mode, active_view
        if active_mode(root):
            view, _, _ = active_view(root, rows, flags, runner)
            replace(writable(root, LEDGER), view.encode())
            return
        receipt = read_json(local_file(root, CURRENT))
        view, _ = current_view(root, rows, flags, runner, receipt)
        replace(writable(root, LEDGER), view.encode())

def activate(root, judgments=None):
    from active_features import INDEX, active_view
    from feature_evidence import accepted_model_review, record_requirement
    report, flags, rows, runner = inspect_features(root, publication=False)
    if report["status"] != "checked":
        raise ValueError(f"cannot update active inventory: {report}")
    keys = sorted(key for key, row in rows.items() if (not row.get("gate", True) or flags.get(row.get("scenario_of", key))) and row["state"] in {"released", "withdrawing"})
    supplied = read_json(judgments) if judgments else {}
    if not isinstance(supplied, dict) or supplied.keys() - set(keys):
        raise ValueError("model judgments must belong to currently active features")
    with publication_lock(root), tempfile.TemporaryDirectory() as temp:
        bundle = Path(temp).resolve()
        prior = read_json(local_file(root, INDEX))
        pending = [] if supplied else keys
        captured = capture(root, bundle, "workflow", "active", pending) if pending else {"features":{}}
        info = ({key: prior[key] for key in keys if key in prior} if supplied else captured["features"])
        for key, review in supplied.items():
            sha = prior.get(key, {}).get("digest")
            prefix = f"{STORE}/{key}/{sha}"
            record = validate_record(root, prefix, key, sha, rows[key], "workflow", "active", runner, root)
            item = dict(digest=sha, model_review=review)
            accepted_model_review(key, record_requirement(key, record), item, record["files"])
            info[key] = item
        for key in pending:
            item = info[key]
            sha = item["digest"]
            record = read_json(local_file(bundle, f"{key}/{sha}/record.json"))
            rule = record_requirement(key, record)
            if key in captured.get("reused_model_reviews", {}):
                item["model_review"] = captured["reused_model_reviews"][key]
            if "model_review" in item:
                accepted_model_review(key, rule, item, record["files"])
            immutable(bundle / key / sha, writable(root, f"{STORE}/{key}/{sha}"))
        # Keep the pair consistent even if rendering or the final write fails.
        index = local_file(root, INDEX)
        old = index.read_bytes()
        replace(index, encode(info))
        try:
            view, _, gaps = active_view(root, rows, flags, runner)
            replace(writable(root, LEDGER), view.encode())
        except BaseException:
            replace(index, old)
            raise
    if gaps:
        raise ValueError("awaiting evidence or model review: " + ", ".join(gaps))
    print(f"Verified {len(keys)} active workflow features")
    return {key: info[key]["digest"] for key in pending}
