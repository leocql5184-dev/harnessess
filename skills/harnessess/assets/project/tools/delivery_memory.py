"""Look up original project decisions and assemble one ordinary delivery receipt."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from bug_regression import DIRECTORIES
from delivery_alignment import review_size, require_review
from feature_registry import local_file, read_json
from release_features import publication_lock, replace
from verify_behavior import catalog, commit, content, git, inside


def arguments(modes):
    memory = modes.add_parser("memory", help="look up original specifications, decisions and regression links")
    query = memory.add_mutually_exclusive_group(required=True)
    for key in ("scenario", "feature", "work-item"):
        query.add_argument("--" + key)
    create = modes.add_parser("create", help="create a delivery from scenario IDs or an existing preview draft")
    create.add_argument("receipt")
    create.add_argument("--draft", help="existing preview draft (repository file or - for stdin)")
    for key in ("work-item", "implementer", "scope-note", "base", "source", "decision"):
        create.add_argument("--" + key)
    create.add_argument("--type", choices=("change", "bugfix"))
    create.add_argument("--size", choices=("small", "medium", "large"))
    for key in ("scenario", "change", "preserve", "feature", "risk", "evidence"):
        create.add_argument("--" + key, action="append", default=[])
    for mode in ("confirm", "plan-review"):
        parser = modes.add_parser(mode)
        parser.add_argument("receipt")
        parser.add_argument("--by", required=True)
        parser.add_argument("--reference", required=True)
        if mode == "confirm":
            parser.add_argument("--source", required=True, help="file:line containing the actual reply")
        else:
            parser.add_argument("--scope", required=True)
            parser.add_argument("--observed", required=True)
            parser.add_argument("--verdict", choices=("pass",), required=True)


def features(root):
    name = "tools/feature-catalog.json"
    return read_json(local_file(root, name)) if (root / name).exists() else {}


def lookup(root, args):
    """No persistent index. Match explicit IDs only, without expanding co-occurrences."""
    cases = catalog(root, check_files=False)
    keys = set()
    if args.scenario and args.scenario in cases:
        keys.add(args.scenario)
    found = bool(keys)
    issues = []
    if args.feature:
        feature = features(root).get(args.feature)
        if feature:
            found = True
            print("FEATURE tools/feature-catalog.json", args.feature, json.dumps(feature, ensure_ascii=False))
        else:
            issues.append("unregistered feature " + args.feature)
    for directory in DIRECTORIES:
        for path in sorted(inside(root, directory).glob("*.json")):
            name = path.relative_to(root).as_posix()
            data = read_json(local_file(root, name))
            changes, kept = data.get("change", []), data.get("preserve", [])
            linked = data.get("features", [])
            if not ((args.scenario and args.scenario in changes + kept)
                    or (args.feature and args.feature in linked)
                    or (args.work_item and args.work_item == data.get("work_item"))):
                continue
            found = True
            print("DELIVERY", name, data["type"], data["work_item"], "base", data.get("base", "unknown"))
            print("  同次交付，不能据此推断依赖 | features", linked, "change", changes, "preserve", kept)
            keys.update([args.scenario] if args.scenario else changes + kept)
            for item in data.get("decisions", []):
                if args.scenario and args.scenario not in item["covers"]:
                    continue
                print("  DECISION", item["decision"], "covers", item["covers"])
                try:
                    source = local_file(root, item["file"]).read_text(encoding="utf-8-sig").splitlines()
                    line = source.index(item["quote"]) + 1
                    print(f"  SOURCE {item['file']}:{line}", item["quote"])
                except (OSError, ValueError, KeyError) as exc:
                    issues.append(f"{name}: STALE source {item.get('file')} ({exc})")
            if not data.get("decisions"):
                print("  未登记决定出处")
            if data.get("confirmation"):
                proof = data["confirmation"]
                print("  CONFIRMATION", proof.get("reference"), proof.get("file"), proof.get("quote"))
                try:
                    lines = local_file(root, proof["file"]).read_text(encoding="utf-8-sig").splitlines()
                    if proof["quote"] not in lines:
                        issues.append(f"{name}: STALE confirmation")
                except (OSError, ValueError, KeyError) as exc:
                    issues.append(f"{name}: STALE confirmation ({exc})")
            if data.get("old_failure"):
                print("  本次回归诊断", json.dumps(data["old_failure"], ensure_ascii=False))
    for key in sorted(keys):
        if key not in cases:
            issues.append("missing current scenario " + key)
            continue
        row = cases[key]
        print("SCENARIO", key, row["page"], json.dumps(row, ensure_ascii=False))
        for file in ([row["test"]] if "test" in row else []) + row.get("fixtures", []):
            if not inside(root, file).is_file():
                issues.append(f"{key}: missing {file}")
    if not found:
        issues.append("no matching project record")
    if issues:
        raise ValueError("\n".join(issues))
    print("仅展示已登记的关联。请结合原规格、功能清单及关联代码核对影响范围。")


def citation_at(root, location):
    file, _, line = location.rpartition(":")
    if not file or not re.fullmatch(r"[1-9]\d*", line):
        raise ValueError("expected a repository source file:line")
    lines = local_file(root, file).read_text(encoding="utf-8-sig").splitlines()
    if int(line) > len(lines) or not content(lines[int(line)-1]):
        raise ValueError(f"missing source line: {location}")
    return dict(file=file, quote=lines[int(line)-1])


def assemble(root, args, cases):
    """Use explicit roles when a historical change is now a preservation case."""
    if not (content(args.work_item) and args.type and args.size):
        raise ValueError("provide --work-item, --type and the assessed --size")
    roles = {"change": args.change.copy(), "preserve": args.preserve.copy()}
    for key in args.scenario:
        roles[cases[key]["kind"]].append(key)
    data = dict(work_item=args.work_item, type=args.type, size=args.size, risks=args.risk,
                features=args.feature, **roles)
    for key in ("implementer", "scope_note"):
        if getattr(args, key):
            data[key] = getattr(args, key)
    ids = roles["change"] + roles["preserve"]
    if args.source or args.decision:
        data["decisions"] = [dict(citation_at(root, args.source or ""),
                                  decision=citation_at(root, args.decision or "")["quote"], covers=ids)]
    from delivery_evidence import SURFACES
    methods = {}
    for pair in args.evidence:
        key, _, method = pair.partition("=")
        if key not in ids or key in methods or method not in SURFACES:
            raise ValueError("use --evidence scenario-id=surface once per selected scenario")
        if cases[key].get("surface", method) != method:
            raise ValueError(f"{key}: evidence method conflicts with specification")
        methods[key] = method
    registry = features(root)
    surfaces = {registry[key]["surface"] for key in args.feature}
    default = next(iter(surfaces)) if len(surfaces) == 1 else None
    evidence = {}
    for key in ids:
        row = cases[key]
        surface = methods.get(key) or row.get("surface") or default
        if (roles["change"] and key in roles["preserve"] and key not in methods
                and (surface not in ("cli", "regression") or "command" not in row)):
            continue
        if surface:
            evidence[key] = dict(surface=surface)
            if "interaction" in row:
                evidence[key]["interaction"] = row["interaction"]
        else:
            print("Evidence method required before verification:", key)
    if evidence:
        data["evidence"] = evidence
    if args.base:
        data["base"] = args.base
    return data


def from_draft(root, args, cases):
    if any(value for key, value in vars(args).items() if key not in {"root", "receipt", "mode", "draft"}):
        raise ValueError("do not override an existing draft")
    draft = json.load(sys.stdin) if args.draft == "-" else read_json(local_file(root, args.draft))
    data = draft["receipt"]
    if not isinstance(data, dict) or "size" not in data or {"confirmation", "reviews"} & data.keys():
        raise ValueError("supply an assessed draft without signatures")
    ids = data.get("change", []) + data.get("preserve", [])
    rows = draft["scenarios"]
    if len(rows) != len(ids) or {row["id"] for row in rows} != set(ids):
        raise ValueError("draft scenario IDs do not match")
    for row in rows:
        key = row["id"]
        for field in ("basis", "expect", "command", "manual", "gap", "entry", "surface"):
            if row.get(field) != cases[key].get(field):
                raise ValueError(f"stale draft: {key}.{field}")
    return data


def write_receipt(root, path, previous, data):
    """Only write the requested record, after validation, without replacing concurrent edits."""
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with publication_lock(root):
        if previous is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(raw)
        else:
            if path.read_bytes() != previous:
                raise ValueError("receipt changed during validation")
            replace(path, raw)
    print("Delivery record:", path.relative_to(root).as_posix())


def run(root, args, check):
    if args.mode == "memory":
        return lookup(root, args)
    name = args.receipt
    if not re.fullmatch(re.escape(DIRECTORIES[0]) + r"/[\w-][\w.-]*\.json", name):
        raise ValueError("expected docs/exec-plans/changes/<name>.json")
    path = inside(root, name)
    previous = None
    if args.mode == "create":
        if path.exists():
            raise ValueError(f"{name} already exists")
        cases = catalog(root, check_files=False)
        data = from_draft(root, args, cases) if args.draft else assemble(root, args, cases)
        if "base" in data and "baseline_gap" in data:
            raise ValueError("specify only one baseline source")
        if not data.get("baseline_gap"):
            base = data.get("base", "HEAD")
            if base != "HEAD" and not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", base):
                raise ValueError("expected a full baseline commit")
            data["base"] = commit(root, base)
            git(root, "merge-base", "--is-ancestor", data["base"], "HEAD")
        check(root, name, "preview", proposal=data)
    else:
        previous = local_file(root, name).read_bytes()
        data = read_json(path)
        if args.mode == "confirm":
            if "confirmation" in data or data.get("reviews") or review_size(data) == "small":
                raise ValueError("expected an unconfirmed medium or large delivery")
            data["confirmation"] = dict(citation_at(root, args.source), by=args.by, reference=args.reference)
            check(root, name, "confirm", proposal=data, approval_line=int(args.source.rpartition(":")[2]))
        else:
            if review_size(data) != "large" or data.get("reviews", {}):
                raise ValueError("expected a large delivery awaiting plan review")
            data["reviews"] = {"plan": {k: getattr(args, k) for k in
                                        ("by", "reference", "observed", "verdict", "scope")}}
            check(root, name, "plan", proposal=data)
    write_receipt(root, path, previous, data)


class LiveReview:
    """Hold this invocation open. No persisted result is a reusable authorization."""

    def __init__(self, root, receipt, data, selected, base, scope):
        from delivery_evidence import working_state
        if not scope or not base or data.get("reviews", {}).get("implementation") is not None:
            raise ValueError("live review requires a confirmed scope, baseline and pending implementation review")
        if any(os.environ.get(k, "").lower() not in ("", "0", "false") for k in ("CI", "GITHUB_ACTIONS")):
            raise ValueError("use ordinary verification in CI")
        if receipt.parent != root / DIRECTORIES[0] or receipt.suffix != ".json":
            raise ValueError("live review requires a current delivery receipt")
        if data.get("acceptance_artifacts") or data.get("manual_evidence") or data.get("baseline_gap"):
            raise ValueError("use ordinary verification for manual or external evidence")
        for key, row in selected.items():
            method = data.get("evidence", {}).get(key, {}).get("surface", row.get("surface"))
            if (not row.get("command") or method not in ("cli", "regression")
                    or row.get("surface", method) != method or
                    row.get("entry", {}).get("command", row["command"])[0] != "python"
                    or row["command"][0] != "python"):
                raise ValueError(f"{key}: use ordinary verification outside local Python CLI scenarios")
        self.root, self.receipt, self.base, self.scope = root, receipt, base, scope
        self.original = receipt.read_bytes()
        if read_json(receipt) != data:
            raise ValueError("delivery changed before testing")
        self.session = inside(root, f".harnessess/deliveries/{receipt.stem}.json")
        self.state = working_state(root)
        # Explicit inputs may be ignored by Git. Bind their bytes as well.
        self.inputs = {name for row in selected.values()
                       for name in [row["test"], row["page"], *row.get("fixtures", [])]}
        self.inputs.update(item["file"] for item in [data["confirmation"], *data["decisions"]])
        self.hashes = self.input_hashes()
        self.environment = dict(os.environ)
        self.python = hashlib.sha256(Path(sys.executable).read_bytes()).digest()

    def input_hashes(self):
        return {key: hashlib.sha256(inside(self.root, key).read_bytes()).digest() for key in self.inputs}

    def collect(self, data, tree, session_bytes):
        from delivery_alignment import implementation_id
        from delivery_evidence import working_state
        print("Waiting for independent implementation review (one JSON line, include Implementation ID)", flush=True)
        line = sys.stdin.readline()
        if not line:
            raise ValueError("review interrupted; rerun verification")
        review = json.loads(line)
        if not isinstance(review, dict) or set(review) != {"implementation", "by", "observed", "reference", "verdict"}:
            raise ValueError("expected implementation, by, observed, reference, verdict")
        review["scope"] = self.scope
        data.setdefault("reviews", {})["implementation"] = review
        require_review(data, "implementation", self.scope, tree)
        if (dict(os.environ) != self.environment or
                hashlib.sha256(Path(sys.executable).read_bytes()).digest() != self.python or
                working_state(self.root) != self.state or self.input_hashes() != self.hashes or
                implementation_id(self.root, self.receipt, self.base) != tree or
                self.session.read_bytes() != session_bytes):
            raise ValueError("verification inputs or evidence changed; rerun verification")
        write_receipt(self.root, self.receipt, self.original, data)
