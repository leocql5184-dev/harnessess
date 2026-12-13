"""Read candidate evidence and the confirmed release for a delivery report."""

from pathlib import Path

from feature_evidence import CURRENT, STORE, contract_hash, validate_record
from feature_registry import inspect_features, local_file, read_json
from verify_behavior import candidate_version


def daily_report(root, paths, bundle, target, flags, rows, runner):
    from scenario_review import reason, signature
    print("Inventory: docs/FEATURES.md")
    if not (bundle / "bundle.json").is_file():
        print("Review: awaiting evidence")
        return
    index = read_json(local_file(bundle, "bundle.json"))
    results = index.get("results", {})
    for path in paths:
        receipt = read_json(local_file(root, path))
        for key in receipt.get("features", []):
            if key not in rows:
                raise ValueError(f"unknown feature in delivery status: {key}")
            for name, row in rows.items():
                if row.get("scenario_of", name) != key or row["state"] == "retired":
                    continue
                result = results.get(name)
                why = reason(root, bundle, name, row, runner,
                             signature(root, name, row, flags, runner, target), result)
                if why or index.get("review_status") != "passed":
                    print(f"{name}: awaiting evidence | {why or index.get('review_status')}")
                else:
                    freshness = "tested" if result["id"] == index.get("id") else "unchanged, previous evidence"
                    print(f"{name}: {freshness} | {bundle/name/result['digest']/'record.json'}")


def report_status(root, paths, bundle, version, target, *, daily=False):
    from verify_behavior import catalog
    from bug_regression import report
    cases=None
    for path in paths:
        receipt=read_json(local_file(root,path))
        if receipt.get("type")=="bugfix":
            if cases is None:
                cases=catalog(root,check_files=False)
            report(root,receipt,cases,Path(path).as_posix())
    audit, flags, rows, runner = inspect_features(root)
    if audit["errors"]:
        raise ValueError("invalid release inventory: " + ", ".join(audit["errors"]))
    if daily:
        if audit["status"] != "checked":
            print("Feature audit: " + audit["status"])
            return
        return daily_report(root, paths, bundle.resolve(), target, flags, rows, runner)
    if audit["status"] != "checked" or not (root / CURRENT).exists():
        print("Release inventory: " + audit["status"] + " | no verified release snapshot")
        return
    current = read_json(local_file(root, CURRENT)) or {}
    print("Current release: " + (f"{current['target']} @ {current['version']} | {current['reference']}"
                                 if current else "no successful publication recorded"))
    print("Inventory: docs/FEATURES.md")
    if (root / "docs/DEPLOYED_FEATURES.md").is_file():
        print("Deployment archive: docs/DEPLOYED_FEATURES.md")
    if not paths:
        print("No delivery records selected.")
        return
    version = version or candidate_version(root)
    bundle = bundle.resolve()
    index = read_json(local_file(bundle, "bundle.json")) if (bundle / "bundle.json").is_file() else {}
    for path in paths:
        receipt = read_json(local_file(root, path))
        features = receipt.get("features", [])
        print(f"Delivery: {receipt['work_item']} | {path} | features: {', '.join(features) or 'none'}")
        for key in features:
            if key not in rows:
                raise ValueError(f"unknown feature in delivery status: {key}")
            deployed = current.get("features", {}).get(key, {})
            same_release = (current.get("version"), current.get("target")) == (version, target)
            if same_release:
                if deployed:
                    print(f"{key}: published | {target} @ {version} | {STORE}/{key}/{deployed['digest']}/record.json")
                else:
                    print(f"{key}: not in confirmed release | {target} @ {version} | {current['reference']}")
                continue
            if index.get("review_status", "passed") not in {"passed", "pending"}:
                print(f"{key}: latest review {index['review_status']}, no accepted candidate")
                continue
            if (version, target) != (index.get("version"), index.get("target")) or key not in index.get("features", {}):
                print(f"{key}: awaiting evidence | requested {target} @ {version}")
                continue
            sha = index["features"][key]["digest"]
            prefix = f"{key}/{sha}"
            captured = validate_record(bundle, prefix, key, sha, rows[key], version, target, runner, root,
                                       require_current=False)
            if captured.get("contract") != contract_hash(root, rows[key], runner) or captured["definition"] != rows[key]:
                print(f"{key}: awaiting evidence | candidate used an older definition or test method")
                continue
            state = {"development":"in development", "retired":"retired",
                     "withdrawing":"awaiting withdrawal", "released":"awaiting publication"}[rows[key]["state"]]
            print(f"{key}: {state} | {target} @ {version} | {bundle / prefix / 'record.json'}")
