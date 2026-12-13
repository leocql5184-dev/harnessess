"""Independent plan and implementation reviews for a confirmed delivery."""

import hashlib
import json
import os
import shutil
import stat
import subprocess

from verify_behavior import content, git, inside
from feature_evidence import meaningful


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def legacy_record(root, receipt, data):
    """Allow replay of immutable receipts committed before the review tool was installed."""
    if "reviews" in data or "implementer" in data:
        return False
    name = receipt.relative_to(root).as_posix()
    try:
        revision = git(root, "log", "-1", "--format=%H", "--", name).strip()
        if not revision:
            return False
        prefix = git(root, "rev-parse", "--show-prefix").strip()
        if git(root, "ls-tree", "-r", "--name-only", revision, "--", "tools/delivery_alignment.py",
               "skills/harnessess/assets/project/tools/delivery_alignment.py").strip():
            return False
        return json.loads(git(root, "show", f"{revision}:{prefix}{name}")) == data
    except (OSError, ValueError):
        return False


def implementation_id(root, receipt, base):
    """Hash the final changed files, regardless of whether they have been staged yet."""
    index = subprocess.run(["git", "-C", str(root), "ls-files", "-t", "--stage", "--others",
                            "--exclude-standard", "-z", "--", "."], capture_output=True) if shutil.which("git") else None
    modes = {}
    if index is None or index.returncode:
        names = [p.relative_to(root).as_posix() for p in root.rglob("*")
                 if p.is_file() and not {".harnessess", "__pycache__"} & set(p.relative_to(root).parts)]
        baseline = "no-git"
    else:
        baseline = base or ""
        names = git(root, "diff", "--relative", "--no-renames", "--name-only", "-z", base, "--", ".").split("\0") if base else []
        for entry in index.stdout.decode("utf-8", errors="replace").split("\0"):
            if entry.startswith("? "):
                names.append(entry[2:])
            elif entry:
                meta, path = entry[2:].split("\t", 1)
                modes.setdefault(path, meta.partition(" ")[0])
        if not base:
            names.extend(modes)
    result = hashlib.sha256(encoded(baseline))
    receipt_name = receipt.relative_to(root).as_posix()
    ordered = sorted(set(names + [receipt_name]) - {""})
    values = {}
    regular = []
    for name in ordered:
        path = root / name
        if path.is_symlink():
            value = "link:" + os.readlink(path)
        elif not path.exists():
            value = "deleted"
        elif (name == receipt_name or (name.startswith("docs/exec-plans/changes/") and name.endswith(".json"))):
            record = json.loads(inside(root, name).read_text(encoding="utf-8-sig"))
            # A first implementation review can create the reviews object on a medium delivery.
            if isinstance(record, dict) and "implementer" in record:
                record.setdefault("reviews", {})
            if isinstance(record, dict) and isinstance(record.get("reviews"), dict):
                record["reviews"].pop("implementation", None)
            value = hashlib.sha256(encoded(record)).hexdigest()
        elif path.is_dir():
            value = "submodule:" + git(path, "rev-parse", "HEAD").strip()
            if git(path, "status", "--porcelain").strip():
                raise ValueError(f"commit changes inside submodule before review: {name}")
        else:
            inside(root, name)
            if baseline == "no-git":
                value = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                regular.append(name)
                continue
        values[name] = value
    if regular:
        # Git's quoted stdin paths preserve newlines, quotes and Unicode without an argv size limit.
        escaped = str.maketrans({chr(92): r"\\", '"': r'\"', "\n": r"\n", "\r": r"\r"})
        filenames = "".join('"' + (root / name).as_posix().translate(escaped) + '"\n' for name in regular)
        batch = subprocess.run(["git", "-C", str(root), "hash-object", "--stdin-paths"],
                               input=filenames.encode("utf-8"), capture_output=True)
        hashes = batch.stdout.decode("ascii").splitlines()
        if batch.returncode or len(hashes) != len(regular):
            raise ValueError(batch.stderr.decode("utf-8", errors="replace") or "incomplete Git hash batch")
        for name, digest in zip(regular, hashes):
            executable = modes.get(name) == "100755" if os.name == "nt" else (root / name).stat().st_mode & stat.S_IXUSR
            values[name] = digest + ("+x" if executable else "")
    for name in ordered:
        result.update(encoded([name, values[name]]))
    return result.hexdigest()


def review_size(data):
    """Use the scope assessment, with floors for known risks and new capabilities."""
    if "alignment" in data and type(data["alignment"]) is not bool:
        raise ValueError("alignment must be a boolean")
    if data.get("risks") or data.get("alignment"):
        minimum = "large"
    elif (data.get("type") == "change" and data.get("features")) or "confirmation" in data or (
            isinstance(data.get("reviews"), dict) and "plan" in data["reviews"]):
        # A filed approval cannot disappear from verification by downgrading the receipt.
        minimum = "medium"
    else:
        minimum = "small"
    size = data.get("size", minimum)
    tiers = ("small", "medium", "large")
    if size not in tiers or tiers.index(size) < tiers.index(minimum):
        raise ValueError(f"invalid size: expected small, medium or large; minimum is {minimum}")
    return size


def require_review(data, phase, scope, implementation=None):
    reviews = data.get("reviews", {})
    report = reviews.get(phase) if isinstance(reviews, dict) else None
    if not isinstance(report, dict) or not content(data.get("implementer")):
        raise ValueError(f"pending independent {phase} review: supply implementer and reviewer evidence")
    if not all(meaningful(report.get(key)) for key in ("by", "reference", "observed")):
        raise ValueError(f"{phase} review needs reviewer, original reference and specific observation")
    identities = {data["implementer"].strip().casefold()}
    if phase == "implementation":
        if review_size(data) == "large":
            identities.add(reviews["plan"]["by"].strip().casefold())
        if report.get("implementation") != implementation:
            raise ValueError("implementation review is stale")
    if (report.get("scope") != scope or report.get("verdict") != "pass"
            or report["by"].strip().casefold() in identities):
        raise ValueError(f"{phase} review needs an independent passing verdict for this scope")
    print(f"Reviewed {phase}: {report['by']} | {report['reference']} | {report['observed']}")


def added_catalog_ids(root, base):
    from feature_evidence import CATALOG
    from feature_registry import LEDGER, ledger_rows, read_json
    path = inside(root, CATALOG)
    if not path.is_file():
        return set()
    previous = {}
    if base:
        prefix = git(root, "rev-parse", "--show-prefix").strip()
        if git(root, "ls-tree", "--name-only", base, "--", CATALOG).strip():
            previous = json.loads(git(root, "show", f"{base}:{prefix}{CATALOG}"))
        elif git(root, "ls-tree", "--name-only", base, "--", LEDGER).strip():
            legacy = git(root, "show", f"{base}:{prefix}{LEDGER}")
            if "<!-- harness-features -->" in legacy:
                previous = ledger_rows(legacy)
    return set(read_json(path)) - set(previous)
