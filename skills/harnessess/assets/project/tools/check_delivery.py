"""Verify the scope, confirmation and regression evidence of a single delivery."""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # Calling the standalone tool should not add files to the target project.
from verify_behavior import catalog, commit, compare, content, git, inside, run_scenario
from delivery_alignment import added_catalog_ids, implementation_id, legacy_record, require_review, review_size
from delivery_evidence import current_report, documentation_report, evidence_body, historical, prepare_cache, receipt_report, report_path, save_report, working_state


DIRECTORY = "docs/exec-plans/changes"
RISKS = {"data-migration", "data-deletion", "public-api", "permissions", "prior-promise",
         "external", "security", "irreversible"}


def strings(obj, key):
    values = obj.get(key, [])
    if not isinstance(values, list) or not all(content(s) for s in values) or len(set(values)) != len(values):
        raise ValueError(f"{key}: expected a list of distinct names")
    return values


def citation(root, item, receipt):
    if not isinstance(item, dict) or not content(item.get("quote")):
        raise ValueError("supply a source file and its exact quote")
    source = inside(root, item.get("file"))
    if source == receipt or not source.is_file() or item["quote"] not in source.read_text(encoding="utf-8-sig").splitlines():
        raise ValueError(f"source must contain the cited line: {source}")
    return {"file": source.relative_to(root).as_posix(), "quote": item["quote"]}


def protection_signals(root, base, records):
    from verify_behavior import test_review_signals
    paths = git(root, "diff", "--relative", "--no-renames", "--name-only", "-z", base, "--", ".").split("\0")
    paths += git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").split("\0")
    watched = {name for row in records.values() if "test" in row
               for name in [row["test"], *row.get("fixtures", [])]}
    return test_review_signals(root, base, paths, watched)


def check(root, path, mode, base=None, pr_base=None, replay_before_evidence=False, *,
          proposal=None, review_stdin=False, approval_line=None):
    receipt = inside(root, path)
    data = proposal if proposal is not None else json.loads(receipt.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("type") not in ("bugfix", "change") or not content(data.get("work_item")):
        raise ValueError(f"{path}: supply work_item and type (bugfix or change)")
    fix = data["type"] == "bugfix"
    if mode == "verify":
        report_key = receipt_report(root, path)
        report_path(root, report_key).unlink(missing_ok=True)
    features = strings(data, "features")
    if features and mode == "verify":
        from feature_registry import inspect_features
        report, _, entries, _ = inspect_features(root)
        if report["status"] == "skipped":
            print("Feature audit: skipped")
        elif report["status"] != "checked":
            raise ValueError(f"{path}: feature audit {report['status']}: {report['errors']}")
        elif any(key not in entries or entries[key]["state"] == "retired" for key in features):
            raise ValueError(f"{path}: unknown or retired feature in delivery: {features}")
    risks = strings(data, "risks")
    if set(risks) - RISKS:
        raise ValueError(f"{path}: unknown risk, choose from {sorted(RISKS)}")
    changes, kept = strings(data, "change"), strings(data, "preserve")
    if (fix and not changes) or not (changes or kept) or set(changes) & set(kept):
        raise ValueError("link distinct change/preserve scenarios, including a change for a bugfix")
    records = catalog(root, check_files=mode == "verify")
    selected = {}
    for key in changes + kept:
        if key not in records:
            raise ValueError(f"unknown acceptance scenario: {key}")
        selected[key] = dict(records[key], kind="change" if key in changes else "preserve")
    failures = data.get("old_failure", {})
    if not isinstance(failures, dict) or any(k not in changes or "command" not in selected[k] or not content(v)
                                             for k, v in failures.items()):
        raise ValueError("old_failure must map automated change IDs to expected diagnostics")
    for key, message in failures.items():
        selected[key]["old_failure"] = message
    size = review_size(data)
    aligned = size != "small"
    if aligned and "size" not in data and legacy_record(root, receipt, data):
        aligned = False
    if size == "small" and mode != "verify":
        print("Independent reviews: 0 (small)")
    scope = None
    if risks or aligned or (not changes and kept and data.get("decisions")):
        scope = review_scope(root, receipt, data, risks, selected, mode, approval_line)
    if aligned and size == "large" and mode not in ("preview", "confirm"):
        require_review(data, "plan", scope)
    if mode == "verify":
        if "base" in data:
            pinned = data["base"]
            if not isinstance(pinned, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", pinned):
                raise ValueError("base must be a full Git commit ID")
            base = commit(root, pinned)
            git(root, "merge-base", "--is-ancestor", base, "HEAD")
            if pr_base and git(root, "merge-base", pr_base, base).strip() == base:
                # A bug already fixed on the PR target cannot be claimed again using older history.
                base = pr_base
        live = None
        if review_stdin:
            from delivery_memory import LiveReview
            prepare_cache(root)
            live = LiveReview(root, receipt, data, selected, base, scope)
        observations, protection, session_bytes = verify_cases(root, receipt, data, selected, base)
        body = None
        if not replay_before_evidence and not historical(root, receipt, data):
            body = evidence_body(root, receipt, data, selected, observations, base)
            if protection:
                from bug_regression import html_report
                body += "<h2>每项修复的回归保护</h2>" + html_report(protection)
        # A weakened test needs a second pair of eyes, even on an otherwise local edit.
        signals = set()
        if size == "small" and base and not replay_before_evidence:
            signals = protection_signals(root, base, records)
        if size == "small":
            for signal in sorted(signals):
                print("REVIEW: " + signal)
            print(f"Independent reviews: {int(bool(signals))} (small)")
        if aligned or signals:
            tree = implementation_id(root, receipt, base)
            if signals:
                # This is a post-edit check, not a new user confirmation.
                scope = tree[:16]
                print("Scope ID: " + scope)
            print("Implementation ID: " + tree, flush=True)
            if live:
                live.collect(data, tree, session_bytes)
            else:
                require_review(data, "implementation", scope, tree)
        if body is not None:
            save_report(root, report_key, data["work_item"], body)
    labels = ({"bugfix"} if fix else set()) | ({"high-impact"} if risks else set())
    if changes:
        labels.add("behavior-change")
    if features:
        labels.add("feature")
    if aligned:
        labels.add("aligned")
    return data["work_item"].casefold(), labels


def preview_draft(root, draft):
    """Compute the same scope before writing a receipt. Plan still verifies sources on disk."""
    data = draft["receipt"]
    # Only the installed chat gate calls this in-memory adapter. The standalone project's
    # preview/plan/verify commands never import the chat gate or access a chat profile.
    chat = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if chat:
        from scope_gate import level, read_state
        assessed = read_state(chat).get("assessment")
        if assessed and data.get("size") != level(assessed):
            raise ValueError("draft size must match the current assessment; reassess a changed scope")
    rows = draft["scenarios"]
    changes, kept = strings(data, "change"), strings(data, "preserve")
    risks = strings(data, "risks")
    if (not content(data.get("work_item")) or data.get("type") not in ("change", "bugfix")
            or set(risks) - RISKS or set(changes) & set(kept) or not changes + kept):
        raise ValueError("invalid draft scope")
    selected = {}
    for row in rows:
        key = row["id"]
        if key in selected or not content(row.get("expect")) or not content(row.get("basis")):
            raise ValueError("invalid or duplicate draft scenario")
        selected[key] = dict(row, kind="change" if key in changes else "preserve")
    if set(selected) != set(changes + kept):
        raise ValueError("draft scenarios do not match the delivery")
    print("Draft preview only. Plan verifies the recorded sources and the approved scope.")
    return review_scope(root, None, data, risks, selected, "draft")


def review_scope(root, receipt, data, risks, selected, mode, approval_line=None):
    size = review_size(data)
    print({"small": "Independent reviews: 0 (small)",
           "medium": "Independent reviews: 1 (medium, implementation)",
           "large": "Independent reviews: 2 (large, plan and implementation)"}[size])
    decisions = data.get("decisions")
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("development alignment needs source-backed decisions")
    # Bind the human's agreement to behavior and observation, not later implementation diagnostics.
    scenario_fields = ("kind", "basis", "expect", "command", "manual", "gap", "entry", "surface")
    scenarios = {key: {k: row[k] for k in scenario_fields if k in row} for key, row in selected.items()}
    scope = {"work_item": data["work_item"], "type": data["type"], "risks": sorted(risks), "decisions": [],
             "scenarios": scenarios}
    if "size" in data:
        # Keep existing scope IDs stable for receipts from before size was introduced.
        scope["size"] = size
    if data.get("features"):
        scope["features"] = sorted(data["features"])
    if data.get("evidence"):
        if not isinstance(data["evidence"], dict) or any(not isinstance(rule, dict) for rule in data["evidence"].values()):
            raise ValueError("evidence must map scenario IDs to their evidence methods")
        scope["evidence"] = {k: {field: rule[field] for field in ("surface", "documents") if field in rule}
                             for k, rule in data["evidence"].items()}
        print("Evidence methods: " + json.dumps(scope["evidence"], ensure_ascii=False, sort_keys=True))
    covered = set()
    for item in decisions:
        if mode == "draft":
            source = {key: item[key] for key in ("file", "quote")}
            if not all(content(value) for value in source.values()):
                raise ValueError("draft decision needs a source and quote")
        else:
            source = citation(root, item, receipt)
        covers = strings(item, "covers")
        if not content(item.get("decision")) or not covers or set(covers) - selected.keys():
            raise ValueError("each decision must describe the choice and link its scenario IDs")
        scope["decisions"].append(dict(source, decision=item["decision"], covers=sorted(covers)))
        covered.update(covers)
    if covered != selected.keys():
        raise ValueError("every selected scenario must have a decision source")
    if "terms" in data:
        terms = data["terms"]
        if not isinstance(terms, dict) or not terms:
            raise ValueError("terms must map ambiguous names to positive and negative examples")
        scope["terms"] = {}
        for term, examples in terms.items():
            if not content(term) or not isinstance(examples, dict):
                raise ValueError("supply a term and its examples")
            yes, no = examples.get("counts"), examples.get("excluded")
            if not all(content(key) and key in covered for key in (yes, no)) or yes == no:
                raise ValueError(f"{term}: link distinct covered scenarios for counts and excluded")
            scope["terms"][term] = {"counts": yes, "excluded": no}
    if len({row["kind"] for row in selected.values()}) < 2:
        if not content(data.get("scope_note")):
            raise ValueError("scope_note: explain why only change or only preserve applies")
        scope["scope_note"] = data["scope_note"]
    serialized = json.dumps(scope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    stamp = hashlib.sha256(serialized.encode()).hexdigest()[:16]
    print(f"Work: {data['work_item']} | risks: {', '.join(sorted(risks))}")
    for item in scope["decisions"]:
        print(f"Decision: {item['decision']} <- {item['file']} | {item['quote']} -> {', '.join(item['covers'])}")
    for term, pair in scope.get("terms", {}).items():
        print(f"Term {term}: counts = {scenarios[pair['counts']]['expect']} | excluded = {scenarios[pair['excluded']]['expect']}")
    for key, row in scenarios.items():
        method = row.get("command") or row["manual"]
        print(f"{row['kind']} {key}: {row['expect']} | basis: {row['basis']} | observe: {method}")
        if "entry" in row:
            entry = row["entry"]
            print(f"Entry: {entry['via']}")
            if "output_line" in entry:
                print(f"Run: {entry.get('command', method)} | expect output: {entry['output_line']}")
        if "gap" in row:
            print("Manual gap: " + row["gap"])
    if "scope_note" in scope:
        print("Scope: " + scope["scope_note"])
    print("Scope ID: " + stamp)
    if mode in ("preview", "draft"):
        return stamp
    confirmation = data.get("confirmation")
    if not isinstance(confirmation, dict) or not all(content(confirmation.get(k)) for k in ("by", "reference")):
        raise ValueError("missing explicit human confirmation with author and original reference")
    proof = citation(root, confirmation, receipt)
    reply = proof["quote"]
    inline = reply in (f"确认 {stamp}", f"Approve {stamp}")
    # A short affirmative reply can also be archived directly below the scope shown in that exchange.
    plain = reply in ("确认", "同意按清单实施", "可以，按清单实施", "Approved", "确认实施", "确认方案并实施")
    source = inside(root, proof["file"]).read_text(encoding="utf-8-sig").splitlines()
    if approval_line is not None:
        # Identical short replies may belong to different scopes in the same document.
        if not 1 <= approval_line <= len(source) or source[approval_line - 1] != reply:
            raise ValueError("selected confirmation line changed")
        source = source[max(0, approval_line - 2):approval_line]
    paired = any(first == "Scope ID: " + stamp and second == reply for first, second in zip(source, source[1:]))
    if not inline and not (plain and paired):
        raise ValueError("confirmation does not approve the current scope")
    print(f"Confirmed: {confirmation['by']} | {confirmation['reference']}")
    return stamp


def verify_cases(root, receipt, data, selected, base):
    from evidence_contract import portable, require_ui_media, verify_delivery_artifacts
    from release_features import replace, writable
    records = data.get("acceptance_artifacts", {})
    if not isinstance(records, dict) or records.keys() - selected.keys():
        raise ValueError("acceptance_artifacts must refer to scenarios in this delivery")
    rules = data.get('evidence', {})
    if not isinstance(rules, dict) or rules.keys() - selected.keys():
        raise ValueError('evidence must refer to scenarios in this delivery')
    attachments = {}
    sessions = {}
    automated = {}
    prepare_cache(root)
    target = writable(root, ".harnessess/deliveries/" + receipt.stem + ".json")
    target.unlink(missing_ok=True)
    for key, row in selected.items():
        if key in records:
            attachments[key] = verify_delivery_artifacts(root, records[key], data.get("implementer"))
            via = row.get("entry", {}).get("via") or row.get("manual")
            if via and not any(item["entry"] == via for item in attachments[key]):
                raise ValueError(f"{key}: attachment does not match the acceptance entry: {via}")

        rule = rules.get(key, {})
        if not isinstance(rule, dict):
            raise ValueError(f"{key}: invalid evidence rule")
        for field in ("surface","interaction","comparison"):
            if field in row and field in rule and row[field] != rule[field]:
                raise ValueError(f"{key}: evidence conflicts with the registered {field}")
        intent = dict(row, **rule)
        # A dedicated before/after report is independently checked by evidence_body,
        # even when the automated scenario also provides a terminal session.
        dedicated = (key in (data.get("change") or data["preserve"])
                     and rule.get("surface") in ("ui", "ui-flow")
                     and any(field in rule for field in ("before", "after", "visual_review")))
        if (not dedicated or row.get("surface") in ("ui", "ui-flow") or row.get("comparison") is True) and (
                intent.get("surface") in ("ui", "ui-flow") or intent.get("comparison") is True):
            via = row.get("entry", {}).get("via") or row.get("manual")
            items = [a for a in attachments.get(key,[]) if not via or a["entry"] == via]
            require_ui_media(intent,items,key)

        if "manual" in row:
            evidence = data.get("manual_evidence", {})
            if not isinstance(evidence, dict):
                raise ValueError("manual_evidence must map scenario IDs to observations")
            proof = citation(root, evidence.get(key), receipt)
            if key not in attachments:
                raise ValueError(f"{key}: attach a reviewed original in acceptance_artifacts")
            print(f"MANUAL {key}: {row['manual']} | observed: {proof['file']}: {proof['quote']} | gap: {row['gap']}")
        else:
            automated[key] = row
    if data.get("features") and (root/"tools/feature-catalog.json").is_file():
        rows = json.loads((root/"tools/feature-catalog.json").read_text(encoding="utf-8"))
        for feature in data["features"]:
            row = rows.get(feature, {})
            if row.get("surface") in {"ui", "ui-flow"}:
                matching = [[item for item in items if item["entry"] == row["entry"]] for items in attachments.values()]
                relevant = [items for items in matching if items]
                if not relevant:
                    raise ValueError(f"{feature}: attach a real screenshot or recording at the registered UI entry")
                for items in relevant:
                    require_ui_media(row,items,feature)
    if not automated:
        print("MANUAL ONLY: no automated evidence for this delivery")
    elif base:
        compare(root, automated, base, list(automated), observations=sessions)
    else:
        if not content(data.get("baseline_gap")):
            raise ValueError("provide --base for comparison, or baseline_gap when no historical baseline exists")
        print(f"CURRENT ONLY | baseline gap: {data['baseline_gap']}")
        for key, row in automated.items():
            sessions[key] = {"after":[]}
            result = run_scenario(row, root, sessions[key]["after"])
            if result.returncode:
                raise ValueError(f"{key}: current command failed\n{result.stdout}")
    from bug_regression import report, definition
    protection = report(root,data,selected,receipt.relative_to(root).as_posix())
    definitions={key:definition(root,row) for key,row in automated.items() if key in protection}
    session = dict(receipt=receipt.name, source=receipt.relative_to(root).as_posix(), base=base,
                   commands=portable(sessions), artifacts=attachments, bug_regressions=protection,
                   tested_definitions=definitions)
    raw = (json.dumps(session, ensure_ascii=False, indent=2) + "\n").encode()
    replace(target, raw)
    print("Delivery session: " + str(target))
    return sessions, protection, raw


def changed_receipts(root, ref):
    args = ("diff", "--relative", "--name-only", "-z", "--diff-filter=AM", "--no-renames", ref) if ref else (
        "ls-files", "-z")
    names = git(root, *args, "--", DIRECTORY).split("\0")
    names += git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", DIRECTORY).split("\0")
    return sorted({name for name in names if name.endswith(".json")})


def metadata_labels(labels):
    names = {item["name"].lower() for item in labels}
    return (names & {"bugfix", "high-impact", "feature"}) | ({"feature"} if "enhancement" in names else set())


def delivery_range(root, event, base_override):
    pr = event.get("pull_request", {})
    raw_base = base_override or pr.get("base", {}).get("sha") or event.get("before")
    base = commit(root, raw_base) if raw_base and raw_base.strip("0") else None
    if not base and not pr and event.get("after") and event.get("commits"):
        first = commit(root, event["commits"][0]["id"])
        parents = git(root, "rev-list", "--parents", "-n", "1", first).split()[1:]
        return (parents[0] if parents else None), True
    return base, bool(base)


def implementation_changes(root, base):
    """Require a classified, verified delivery for product changes even when nobody labels them."""
    if base:
        paths = git(root, "diff", "--name-only", "-z", "--no-renames", base).split("\0")
    else:
        paths = git(root, "ls-files", "-z").split("\0")
    paths += git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0")
    def product(name):
        path = Path(name)
        if not name or name.startswith(("docs/", ".harnessess/", ".github/ISSUE_TEMPLATE/")):
            return False
        if path.name == "SKILL.md":
            return True
        if name in {"tools/current-release.json", "tools/active-evidence.json", "tools/public-claims.json"}:
            return False
        if path.suffix.lower() in {".md", ".rst", ".txt"} or path.name in {"LICENSE", "NOTICE", ".gitignore", ".gitattributes"}:
            return False
        return not any(part in {"tests", "__tests__", "fixtures", "__pycache__"} for part in path.parts)
    changes = {p for p in paths if product(p)}
    register = "tools/feature-catalog.json"
    if register in changes and base and not git(root, "ls-tree", "--name-only", base, "--", register).strip():
        from feature_registry import LEDGER, ledger_rows
        if git(root, "ls-tree", "--name-only", base, "--", LEDGER).strip():
            prefix = git(root, "rev-parse", "--show-prefix").strip()
            original = git(root, "show", f"{base}:{prefix}{LEDGER}")
            if "<!-- harness-features -->" in original:
                migrated = {key: dict(row, entry="", method="", surface="") for key, row in ledger_rows(original).items()}
                if inside(root, register).is_file() and json.loads(inside(root, register).read_text(encoding="utf-8-sig")) == migrated:
                    changes.remove(register)
    return sorted(changes)


def ci(root, event, linked, required, base_override):
    pr = event.get("pull_request", {})
    requirements = set(required) | metadata_labels(pr.get("labels", []))
    if requirements & {"feature", "high-impact"}:
        requirements.add("aligned")
    base, _ = delivery_range(root, event, base_override)
    if not base and (pr or (required and not event.get("after"))):
        raise ValueError("CI needs a comparison base to find this delivery. Supply --base.")
    if not base and event.get("after") and event.get("commits") == [] and not requirements:
        print("New ref with no delivered commits.")
        return
    if not base and not event.get("after") and not requirements and not linked:
        print("No delivery range supplied. Use verify to replay a specific record.")
        return
    paths = changed_receipts(root, base)
    if base and not paths:
        signals = protection_signals(root, base, catalog(root, check_files=False))
        if signals:
            raise ValueError("test protection changes require a delivery with independent implementation review: "
                             + ", ".join(sorted(signals)))
    deliveries = {path: check(root, path, "verify", base, pr_base=base if pr else None) for path in paths}
    candidates = deliveries.values()
    if pr and requirements:
        # A labeled PR must point to its own record, or close the issue named by the record.
        items = {key.casefold() for key in linked}
        items.add((event["repository"]["full_name"] + "#" + str(pr["number"])).casefold())
        body = (pr.get("body") or "").splitlines()
        candidates = [d for path, d in deliveries.items() if d[0] in items or f"Harness-Delivery: {path}" in body]
    if requirements and not any(requirements <= labels for _, labels in candidates):
        raise ValueError("marked work requires a matching delivery record in this change: " + ", ".join(sorted(requirements)))
    for issue, labels in linked.items():
        if labels & {"feature", "high-impact"}:
            labels = labels | {"aligned"}
        if labels and not any(item == issue.casefold() and labels <= found for item, found in deliveries.values()):
            raise ValueError(f"marked issue {issue} requires a matching delivery record")
    claimed = set()
    for path, (_, labels) in deliveries.items():
        if "aligned" in labels:
            claimed.update(strings(json.loads(inside(root, path).read_text(encoding="utf-8-sig")), "features"))
    missing = added_catalog_ids(root, base) - claimed
    if missing:
        raise ValueError("new catalog features require a matching delivery record: " + ", ".join(sorted(missing)))
    changed = implementation_changes(root, base)
    if changed:
        if not deliveries:
            raise ValueError("business changes require a verified delivery record: " + ", ".join(changed[:5]))
        if not any("behavior-change" in labels or "aligned" in labels for _, labels in candidates):
            raise ValueError("business changes need a changed behavior regression or an independently reviewed preserve-only delivery record")
        titles = git(root, "log", "--format=%s", (base + "..HEAD") if base else "HEAD")
        titles += "\n" + str(pr.get("title") or "")
        if re.search(r"(?im)^\s*(?:fix(?:ed|es)?(?:\b|\()|bugfix\b|修复|修正)", titles):
            if not any("bugfix" in labels for _, labels in candidates):
                raise ValueError("a repair needs a bugfix delivery record with a regression scenario")
    if not changed:
        illustrated = set()
        for path in deliveries:
            record = json.loads(inside(root, path).read_text(encoding="utf-8-sig"))
            for rule in record.get("evidence", {}).values():
                if rule.get("surface") in {"ui", "ui-flow"}:
                    illustrated.update(strings(rule, "documents"))
        documentation_report(root, base, illustrated)
    print(f"Verified {len(paths)} changed delivery record(s)")


def linked_requirements(path):
    """Read gh api graphql --paginate --slurp output, produced with read-only PR metadata."""
    result = {}
    for page in json.loads(path.read_text(encoding="utf-8-sig")):
        refs = page["data"]["repository"]["pullRequest"]["closingIssuesReferences"]
        for issue in refs["nodes"]:
            labels = issue["labels"]
            if len(labels["nodes"]) != labels["totalCount"]:
                raise ValueError(f"could not inspect all labels for issue #{issue['number']}")
            name = issue["repository"]["nameWithOwner"] + "#" + str(issue["number"])
            result[name] = metadata_labels(labels["nodes"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    modes = parser.add_subparsers(dest="mode", required=True)
    import delivery_memory
    delivery_memory.arguments(modes)
    for name in ("preview", "plan", "verify"):
        group = modes.add_parser(name)
        group.add_argument("receipt", help="repository-relative delivery JSON")
        if name == "verify":
            group.add_argument("--base")
            group.add_argument("--review-stdin", action="store_true",
                               help="wait in this process for independent review of a reproducible local CLI run")
    pipeline = modes.add_parser("ci")
    pipeline.add_argument("--event-file", type=Path, default=os.environ.get("GITHUB_EVENT_PATH"))
    pipeline.add_argument("--linked-issues", type=Path)
    pipeline.add_argument("--require", choices=("bugfix", "high-impact", "feature"), action="append", default=[])
    pipeline.add_argument("--base")
    import installation_check
    installation_check.arguments(modes)
    status = modes.add_parser("status", help="report candidate evidence and the confirmed release")
    status.add_argument("--daily", action="store_true", help="show only affected features and review evidence")
    status.add_argument("receipt", nargs="?")
    status.add_argument("--base", help="report all changed receipts since this revision")
    status.add_argument("--event-file", type=Path, default=os.environ.get("GITHUB_EVENT_PATH"))
    status.add_argument("--bundle", type=Path, default=Path(".harnessess/evidence"))
    status.add_argument("--version", default=os.environ.get("HARNESS_EVIDENCE_VERSION") or os.environ.get("GITHUB_SHA"))
    status.add_argument("--target", default=os.environ.get("HARNESS_EVIDENCE_TARGET", "candidate"))
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        from feature_registry import require_capability
        require_capability("delivery-check")
        if args.mode in {"memory", "create", "confirm", "plan-review"}:
            delivery_memory.run(root, args, check)
        elif args.mode == "installed":
            installation_check.check(args)
        elif args.mode == "status":
            from delivery_status import report_status
            state = working_state(root)
            if args.receipt:
                paths = [args.receipt]
            else:
                event = json.loads(args.event_file.read_text(encoding="utf-8-sig")) if args.event_file else {}
                base, has_range = delivery_range(root, event, args.base)
                paths = changed_receipts(root, base) if has_range else []
                documents = current_report(root, "documents:" + (base or ""), state)
                if has_range and documents:
                    print("Documentation evidence: " + str(documents))
            for path in paths:
                artifact = current_report(root, receipt_report(root, path), state)
                print("Modification evidence: " + (str(artifact) if artifact else "awaiting verification"))
            report_status(root, paths, root / args.bundle, args.version, args.target, daily=args.daily)
        elif args.mode == "ci":
            event = json.loads(args.event_file.read_text(encoding="utf-8-sig")) if args.event_file else {}
            linked = linked_requirements(args.linked_issues) if args.linked_issues else {}
            ci(root, event, linked, args.require, args.base)
        else:
            check(root, args.receipt, args.mode, getattr(args, "base", None),
                  review_stdin=getattr(args, "review_stdin", False))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        parser.exit(1, f"delivery: {exc}\n")


if __name__ == "__main__":
    main()
