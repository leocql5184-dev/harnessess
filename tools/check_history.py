"""Replay retrospective receipts on the actual delivered revision with its original tests."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "skills/harnessess/assets/project/tools"))
from check_delivery import check
from verify_behavior import checkout_at, checkout_directory, commit, git, inside

ARCHIVE = "docs/exec-plans/completed/receipts"


def replay(root, name, boundary):
    source = inside(root, name).read_bytes()
    record = json.loads(source)
    date.fromisoformat(record["recorded_on"])
    for key in ("base", "delivered_commit"):
        if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", record[key]):
            raise ValueError(f"{name}: {key} requires a full commit ID")
    delivered = commit(root, record["delivered_commit"])
    if delivered == record["base"]:
        raise ValueError(f"{name}: the delivered version must follow the regression baseline")
    git(root, "merge-base", "--is-ancestor", delivered, boundary)
    with checkout_directory("harnessess-delivery-") as folder:
        project = checkout_at(root, delivered, folder / "delivered")
        receipt = inside(project, name)
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_bytes(source)
        has_evidence_tool = any((project / location).is_file() for location in (
            "tools/delivery_evidence.py", "skills/harnessess/assets/project/tools/delivery_evidence.py"))
        check(project, name, "verify", replay_before_evidence=not has_evidence_tool and "evidence" not in record)
    print(f"Replayed {name} at delivered commit {delivered}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--base", help="replay only archive records added or changed since this commit")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        from feature_registry import require_capability
        require_capability("history-replay", Path(__file__).with_name("workflow-gates.json"))
        boundary = commit(root, args.base or "HEAD")
        directory = inside(root, ARCHIVE)
        names = {p.relative_to(root).as_posix() for p in directory.glob("*.json")}
        if args.base:
            changed = git(root, "diff", "--name-only", "--no-renames", "-z", boundary, "--", ARCHIVE)
            untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ARCHIVE)
            names.intersection_update(changed.split("\0") + untracked.split("\0"))
        for name in sorted(names):
            replay(root, name, boundary)
        print(f"Verified {len(names)} retrospective receipt(s)")
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.exit(1, f"history: {exc}\n")


if __name__ == "__main__":
    main()
