"""docs-review executable checks. Ordinary scan_docs never imports this dispatcher."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from feature_registry import inspect_features, require_capability
from gate_runtime import candidate_version, run_test


def check_daily_cache(root, cache):
    """Only the disposable CI restore can be quarantined. Local evidence is never moved."""
    import hashlib
    from feature_registry import local_file, read_json
    if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("CI") != "true"
            or os.environ.get("HARNESS_CI_DAILY_CACHE") != "true" or not cache.exists()):
        return
    if cache.resolve() != cache or cache != root / ".harnessess/evidence" or not cache.is_dir():
        raise ValueError("unsafe CI cache")
    try:
        data = read_json(local_file(cache, "bundle.json"))
        if (not isinstance(data, dict) or data.get("review_format") != 1
                or data.get("mode") != "incremental" or data.get("review_status") != "passed"
                or not isinstance(data.get("results"), dict) or data.get("superseded")
                or not all(isinstance(item, dict) for item in data["results"].values())
                or hashlib.sha256(local_file(cache, "index.html").read_bytes()).hexdigest() != data.get("page_sha256")):
            raise ValueError("invalid daily review index")
    except (OSError, ValueError):
        quarantine = Path(tempfile.mkdtemp(dir=cache.parent, prefix="unused-ci-cache-"))
        cache.rename(quarantine / "evidence")
        print("Daily CI cache invalid, running cold")


def verify_feature_gates(root, evidence_dir=None, *, mode="incremental", features=()):
    print("docs-review: checking feature entries", flush=True)
    report, flags, rows, runner = inspect_features(root)
    if report["status"] in {"not-configured", "skipped"}:
        if mode != "incremental":
            raise ValueError("feature review disabled or not configured")
        print("Feature audit: " + report["status"])
        return
    if (root / "tools/feature-catalog.json").is_file():
        from scenario_review import run
        output = evidence_dir or root / ".harnessess/evidence"
        if evidence_dir is None:
            cache = root / ".harnessess"
            if cache.resolve() != cache:
                raise ValueError("redirected evidence cache")
            cache.mkdir(exist_ok=True)
            ignore = cache / ".gitignore"
            if not ignore.exists():
                ignore.write_text("*\n", encoding="utf-8")
        if evidence_dir is None and mode == "incremental":
            check_daily_cache(root, output)
        return run(root, output, mode=mode, features=features)
    if report["errors"]:
        raise ValueError("\n".join(report["errors"]))
    if features or mode in {"full", "release"}:
        raise ValueError("upgrade the legacy ledger to capture scenario originals")
    count = 0
    with tempfile.TemporaryDirectory(prefix="harnessess-gates-") as folder:
        snapshot = Path(folder) / "gates.json"
        for key, row in rows.items():
            if row["state"] == "retired":
                continue
            for state, opposite in (("on", "off"), ("off", "on")):
                snapshot.write_text(json.dumps(dict(flags, **{key: state == "on"})), encoding="utf-8")
                result = run_test([*runner, row["probe"], key], root, environment={
                    "HARNESS_GATE_SNAPSHOT": str(snapshot), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
                lines = result.stdout.splitlines()
                if result.returncode or row[state] not in lines or row[opposite] in lines:
                    raise ValueError(f"{key} {state}: expected {row[state]!r}; observed:\n{result.stdout}\n{result.stderr or ''}")
                count += 1
    print(f"PASS: {count} feature gate observations ({report['released']} released)")


def review_options(run):
    scope = run.add_mutually_exclusive_group()
    scope.add_argument("--feature", action="append", default=[], help="retest every scenario of this feature")
    scope.add_argument("--full", action="store_true", help="retest every non-retired scenario")
    scope.add_argument("--release", action="store_true", help="retest all shipping scenarios")


def add_gate_commands(modes):
    mutate = modes.add_parser("mutate", help="force the registered gate mutation checks in isolated copies")
    mutate.add_argument("--feature", action="append", default=[])
    capture = modes.add_parser("capture", help="record candidate evidence without declaring a release")
    capture.add_argument("--out", type=Path, required=True)
    capture.add_argument("--version", required=True)
    capture.add_argument("--target", required=True)
    capture.add_argument("--feature", action="append", default=[])
    activation = modes.add_parser("activate", help="capture live workflow entries and regenerate the activation inventory")
    activation.add_argument("--model-reviews", type=Path)


def dispatch(root, args):
    """The sole execution path shared by the standalone and compatibility commands."""
    require_capability("document-scan")
    local = root / "tools/workflow-gates.json"
    if local.is_file() and local.resolve() != Path(__file__).with_name("workflow-gates.json").resolve():
        from feature_registry import gate_values, local_file
        config = local_file(root, "tools/workflow-gates.json")
        if "document-scan" in gate_values(config):
            require_capability("document-scan", config)
    if args.mode == "run":
        features = getattr(args, "feature", [])
        mode = ("selected" if features else "full" if getattr(args, "full", False)
                else "release" if getattr(args, "release", False) else "incremental")
        verify_feature_gates(root, args.evidence_dir, mode=mode, features=features)
    elif args.mode == "history-preview":
        from review_storage import inventory
        print(json.dumps(inventory(root), ensure_ascii=False, indent=2))
    elif args.mode == "mutate":
        from gate_mutations import verify_mutations
        report, flags, rows, runner = inspect_features(root, publication=False)
        if report["status"] != "checked":
            raise ValueError(f"cannot test gate mutations: {report}")
        verify_mutations(root, flags, rows, runner, selection=args.feature)
    elif args.mode == "capture":
        from release_features import capture
        selection = args.feature
        if selection:
            from feature_evidence import catalog_rows
            rows = catalog_rows(root)
            unknown = set(selection) - rows.keys()
            if unknown:
                raise ValueError("unknown or retired capture selection")
            selection = [k for k,r in rows.items() if k in selection or r.get("scenario_of") in selection]
        capture(root, args.out, args.version, args.target, selection)
    elif args.mode == "activate":
        from release_features import activate
        activate(root, args.model_reviews)
    else:
        raise ValueError(f"unknown gate review command: {args.mode}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", "--repo-root", type=Path, default=Path.cwd())
    modes = parser.add_subparsers(dest="mode", required=True)
    run = modes.add_parser("run", help="review registered entries and changed gate mutations")
    run.add_argument("--evidence-dir", type=Path)
    review_options(run)
    modes.add_parser("history-preview", help="read-only inventory of historical references")
    add_gate_commands(modes)
    args = parser.parse_args()
    try:
        return dispatch(args.root.resolve(), args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
