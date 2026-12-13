"""Run durable acceptance checks and compare selected changes with a Git baseline."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from gate_runtime import candidate_version, checkout_directory, expected_diagnostic, git, run_test


def inside(root, name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("expected a repository-relative file path")
    rel = Path(name)
    if rel.anchor or ".." in rel.parts or any(part.lower() == ".git" for part in rel.parts):
        raise ValueError(f"invalid repository path: {name}")
    path = root / rel
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"redirected or external repository path: {name}")
    return path


def command(args):
    if not isinstance(args, list) or not args or not all(isinstance(s, str) and s for s in args):
        raise ValueError("commands must be non-empty JSON arrays of arguments")
    return tuple(args)


def content(value):
    return isinstance(value, str) and value.strip().lower() not in {"", "todo", "tbd", "待补充", "待填写"}


def blocks(markdown):
    """Only consume top-level fenced harness-acceptance blocks, never nested examples."""
    fence = ""
    lines = []
    capture = False
    for line in markdown.splitlines():
        marker = re.fullmatch(r" {0,3}(\x60{3,}|~{3,})(.*)", line)
        if not fence and marker:
            fence = marker[1]
            capture = marker[2].strip() == "harness-acceptance"
            lines = []
        elif fence and marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
            if capture:
                records = json.loads("\n".join(lines))
                if not isinstance(records, list) or not records:
                    raise ValueError("acceptance block must contain a non-empty JSON list")
                yield from records
            capture = False
        elif fence and capture:
            lines.append(line)
    if capture:
        raise ValueError("unclosed harness-acceptance block")


def catalog(root, check_files=True):
    records = {}
    for page in sorted((root / "docs/product-specs").rglob("*.md")):
        relative = page.relative_to(root).as_posix()
        try:
            for row in blocks(inside(root, relative).read_text(encoding="utf-8-sig")):
                if not isinstance(row, dict) or not all(content(row.get(k)) for k in ("id", "basis", "expect")):
                    raise ValueError("each scenario needs id, basis and expect")
                key = row["id"]
                if key in records or not re.fullmatch(r"[\w.-]+", key):
                    raise ValueError(f"duplicate or invalid scenario id: {key}")
                if row.get("kind") not in ("change", "preserve"):
                    raise ValueError(f"{key}: kind must be change or preserve")
                if "entry" in row:
                    entry = row["entry"]
                    fields = {"via"} if "manual" in row else {"via", "output_line"}
                    allowed = fields if "manual" in row else fields | {"command"}
                    if (not isinstance(entry, dict) or not fields <= set(entry) <= allowed
                            or not content(entry["via"])):
                        raise ValueError(f"{key}: entry needs {', '.join(sorted(fields))}")
                    if "command" in entry:
                        command(entry["command"])
                    if "output_line" in entry:
                        line = entry["output_line"]
                        if not content(line) or line.splitlines() != [line]:
                            raise ValueError(f"{key}: entry.output_line must be one observable output line")
                if "manual" in row:
                    if not content(row["manual"]) or not content(row.get("gap")) or any(
                            k in row for k in ("command", "test", "fixtures", "old_failure")):
                        raise ValueError(f"{key}: manual scenarios need steps and gap, without automation fields")
                else:
                    command(row.get("command"))
                    fixtures = row.get("fixtures", [])
                    if not isinstance(fixtures, list):
                        raise ValueError(f"{key}: fixtures must be a list")
                    for name in [row.get("test"), *fixtures]:
                        if not inside(root, name).is_file() and check_files:
                            raise ValueError(f"{key}: missing test or fixture {name}")
                records[key] = dict(row, page=relative)
        except ValueError as exc:
            raise ValueError(f"{relative}: {exc}") from exc
    return records


def scenario_commands(rows, commands=()):
    # A shared test driver can prove several entry points in one invocation.
    checks = {args: [] for args in commands}
    for row in rows:
        checks.setdefault(command(row["command"]), [])
        if "entry" in row:
            checks.setdefault(command(row["entry"].get("command", row["command"])), []).append(row)
    return checks


def run_scenario(row, root, transcript=None):
    for args, entries in scenario_commands([row]).items():
        result = run_test(args, root, entries, capture=transcript)
        if transcript is not None:
            transcript[-1].update(command=list(args),output=result.stdout)
        if result.returncode:
            break
    return result


def suite(root, records):
    import bug_regression
    fixes = bug_regression.start(root)
    if fixes:
        bug_regression.validate_cases(fixes, records)
    config = json.loads(inside(root, "tools/harness-suite.json").read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(config.get("commands"), list):
        raise ValueError("configure stage and commands in tools/harness-suite.json")
    commands = [command(item) for item in config["commands"]]
    automated = [row for row in records.values() if "command" in row]
    require_entry = config.get("require_entry", False)
    if not isinstance(require_entry, bool):
        raise ValueError("require_entry must be true or false")
    for key, row in records.items():
        if "manual" in row:
            via = f" via {row['entry']['via']}" if "entry" in row else ""
            print(f"MANUAL {key}{via} ({row['page']}): {row['manual']} | gap: {row['gap']}")
    if config.get("stage") == "planning":
        if commands or automated or not content(config.get("reason")):
            raise ValueError("planning requires a reason and no executable checks")
        print("PLANNING: no automated product evidence | " + config["reason"])
        for ids in fixes.values():
            bug_regression.report(root,{"type":"bugfix","change":ids},records)
        return
    if config.get("stage") != "active" or not commands:
        raise ValueError("configure an active project test suite, or declare planning with a reason")
    entry_count = sum("entry" in row for row in automated)
    manual_entries = sum("entry" in row and "manual" in row for row in records.values())
    print(f"Entry coverage: {entry_count} automated, {manual_entries} manual; "
          f"{len(records) - entry_count - manual_entries} scenario(s) without a registered entry")
    if not entry_count and not manual_entries:
        print("ENTRY GAP: no user-facing journey registered")
        if require_entry:
            raise ValueError("register a core user entry in the product spec")
    before = bug_regression.stamp(root) if fixes else None
    failed = []
    passed = set()
    for args, entries in scenario_commands(automated, commands).items():
        result = run_test(args, root, entries)
        print(result.stdout, end="")
        if result.returncode:
            failed.append(args)
        else:
            passed.add(args)
    if failed:
        raise ValueError(f"{len(failed)} command(s) failed: {failed!r}")
    bug_regression.finish(root,fixes,records,passed,before)
    print(f"PASS: project suite and {len(automated)} automated acceptance scenario(s)")


def commit(root, ref):
    return git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()


def prepare_baseline(root, old):
    config = inside(root, "tools/harness-suite.json")
    if not config.is_file():
        return
    settings = json.loads(config.read_text(encoding="utf-8-sig"))
    if not isinstance(settings, dict):
        raise ValueError("tools/harness-suite.json must contain a JSON object")
    setup = settings.get("baseline_setup", [])
    if not isinstance(setup, list):
        raise ValueError("baseline_setup must be a list of commands")
    for item in setup:
        args = command(item)
        result = run_test(args, old)
        if result.returncode:
            raise ValueError(f"baseline setup failed: {args!r}\n{result.stdout}")


def checkout_at(root, sha, checkout):
    """Borrow local Git objects into an isolated checkout with its own index."""
    checkout.mkdir()
    git(checkout, "init", "--quiet", "--object-format=" + ("sha256" if len(sha) == 64 else "sha1"))
    objects = (root / git(root, "rev-parse", "--git-common-dir").strip() / "objects").resolve()
    (checkout / ".git/objects/info/alternates").write_bytes((objects.as_posix() + "\n").encode("utf-8"))
    git(checkout, "checkout", "--quiet", "--detach", sha)
    prefix = git(root, "rev-parse", "--show-prefix").rstrip("\r\n")
    return inside(checkout, prefix) if prefix else checkout


def compare(root, records, ref, ids, observations=None):
    base = commit(root, ref)
    selected = []
    for key in dict.fromkeys(ids):
        row = records.get(key)
        if not row or "command" not in row:
            raise ValueError(f"{key}: select an existing automated scenario")
        if row["kind"] == "change" and not content(row.get("old_failure")):
            raise ValueError(f"{key}: provide the expected old_failure text for a baseline comparison")
        selected.append(row)
    with checkout_directory("harnessess-base-") as directory:
        old = checkout_at(root, base, directory / "baseline")
        prepare_baseline(root, old)
        for row in selected:
            for name in [row["test"], *row.get("fixtures", [])]:
                target = inside(old, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(inside(root, name), target)
        for row in selected:
            key = row["id"]
            phases = observations.setdefault(key, {}) if observations is not None else {}
            before = run_scenario(row, old, phases.setdefault("before", []))
            after = run_scenario(row, root, phases.setdefault("after", []))
            print(f"{key} baseline({base[:10]})={before.returncode} current={after.returncode}")
            expected = before.returncode == 0 if row["kind"] == "preserve" else (
                before.returncode != 0 and expected_diagnostic(before.stdout, row["old_failure"]))
            if not expected or after.returncode:
                raise ValueError(f"{key}: unexpected comparison\nBASELINE\n{before.stdout}\nCURRENT\n{after.stdout}")


TEST_PATH = re.compile(r"(^|/)(__tests__|tests?|specs?|testdata|fixtures)/|"
                       r"(^|/)(test_[^/]+|[^/]+_test\.\w+)$|[.](test|spec)[.]|Test\.(java|kt|cs)$", re.I)
ASSERT = re.compile(r"\b(assert\w*|expect|should\w*|verify\w*|require|check\w*)\b|snapshot", re.I)
SKIP = re.compile(r"\b(skip\w*|xfail|xit|xdescribe|ignore[d]?|disabled|todo)\b", re.I)


def registered_command(row, args=None):
    # Normalize only the script/path argument of an otherwise identical invocation,
    # including pytest's file::test form. Preserve the selected test and its arguments.
    path = row["test"]
    return ["<test>" + arg[len(path):] if arg == path or arg.startswith(path + "::") else arg
            for arg in (row["command"] if args is None else args)]


def entry_contract(row):
    entry = row.get("entry")
    if entry and "command" in row:
        return dict(entry, command=registered_command(row, entry.get("command")))
    return entry


def protection_approval(root, scope, github_repo, approval_file):
    phrase = f"Approve protection change {scope}"
    print(f"Protection scope: {scope}\nConfirmation: {phrase}")
    if github_repo:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", github_repo):
            raise ValueError("invalid GitHub repository")
        pointer = f"docs/exec-plans/protection-approvals/{scope}.json"
        path = inside(root, pointer)
        if not path.is_file():
            print(f"An owner, member or collaborator can post that exact comment on an issue or PR in "
                  f"{github_repo}. Save its numeric issue-comment ID as {{\"comment\": ID}} in {pointer}.")
            return False
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        comment = data.get("comment") if isinstance(data, dict) else None
        if type(comment) is not int or comment <= 0:
            raise ValueError(f"{pointer}: expected a positive issue-comment ID")
        reply = subprocess.run(["gh", "api", f"repos/{github_repo}/issues/comments/{comment}"],
                               capture_output=True, text=True, encoding="utf-8")
        if reply.returncode:
            raise ValueError(f"could not verify GitHub approval comment {comment}")
        source = json.loads(reply.stdout)
        approved = (source.get("user", {}).get("type") == "User"
                    and source.get("author_association") in {"OWNER", "MEMBER", "COLLABORATOR"}
                    and source.get("body", "").strip() == phrase)
        if approved:
            print(f"Confirmed by {source['user']['login']} at {source['html_url']}")
        return approved
    if approval_file:
        path = approval_file.resolve(strict=True)
        if path.is_relative_to(root):
            raise ValueError("the local approval file must come from a trusted location outside the project")
        source = json.loads(path.read_text(encoding="utf-8-sig"))
        if (isinstance(source, dict) and source.get("quote") == phrase
                and content(source.get("by")) and content(source.get("reference"))):
            print(f"Recorded confirmation by {source['by']} at {source['reference']}")
            return True
    print("Supply an external --approval-file with by, reference and the exact quote, "
          "or use --github-repo OWNER/REPO to verify the original GitHub comment.")
    return False


def test_review_signals(root, base, paths, watched, *, withdrawals=None, historical=None, old_fix_ids=()):
    """Use the same test-diff signals for advisory review and the delivery gate."""
    findings = set()
    for name in sorted(set(filter(None, paths))):
        if not TEST_PATH.search(name) and name not in watched:
            continue
        if not (root / name).is_file():
            findings.add(f"Review deleted test or fixture: {name}")
            continue
        diff = git(root, "diff", "--no-ext-diff", "--no-textconv", "--unified=0", base, "--", name)
        if diff and withdrawals is not None and any(
                historical.get(key, {}).get("test") == name for key in old_fix_ids):
            removed = any(line.startswith("-") and not line.startswith("---") and ASSERT.search(line)
                          for line in diff.splitlines())
            current = inside(root, name).read_text(encoding="utf-8", errors="replace")
            if removed and not any(ASSERT.search(line) for line in current.splitlines()
                                   if not line.lstrip().startswith(("#", "//"))):
                withdrawals["last regression assertion " + name] = hashlib.sha256(diff.encode()).hexdigest()
        if not diff:  # untracked files are absent from git diff
            diff = "\n".join("+" + line for line in inside(root, name).read_text(
                encoding="utf-8", errors="replace").splitlines())
        for line in diff.splitlines():
            if line.startswith("-") and not line.startswith("---") and ASSERT.search(line):
                findings.add(f"Review removed or changed assertion: {name}")
            if line.startswith("+") and not line.startswith("+++") and SKIP.search(line):
                findings.add(f"Review possible skip or disabled test: {name}")
    return findings


def review(root, records, args):
    ref = args.base
    base = commit(root, ref)
    prefix = git(root, "rev-parse", "--show-prefix").rstrip("\r\n")
    paths = git(root, "diff", "--relative", "--name-only", "--no-renames", "-z", base, "--", ".").split("\0")
    paths += git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").split("\0")
    historical = dict(records)
    findings = set()
    withdrawals = {}
    from bug_regression import DIRECTORIES, fixes
    old_links=set()
    for directory in DIRECTORIES:
        for path in filter(None,git(root,"ls-tree","-rz","--name-only",base,"--",directory).split("\0")):
            if not path.endswith(".json"): continue
            prior=json.loads(git(root,"show",base+":"+prefix+path))
            if prior.get("type")=="bugfix":
                old_links.update((prior.get("work_item",path),prior.get("base") or "",k) for k in prior.get("change",[]))
    old_fix_ids={key for _,_,key in old_links}
    new_links=set()
    for name,ids in fixes(root).items():
        receipt=json.loads(inside(root,name).read_text(encoding="utf-8-sig"))
        new_links.update((receipt.get("work_item",name),receipt.get("base") or "",key) for key in ids)
    for work,prior_base,key in old_links-new_links:
        withdrawals["bugfix "+key+" ("+work+" @ "+prior_base+")"]=["registered","unlinked"]
    for name in sorted(set(filter(None, paths))):
        if name in {"docs/FEATURES.md", "tools/feature-catalog.json"} and git(root, "ls-tree", "--name-only", base, "--", name).strip():
            from feature_registry import ledger_rows
            old = git(root, "show", base + ":" + prefix + name)
            past = (json.loads(old) if name.endswith(".json") else
                    ledger_rows(old) if "<!-- harness-features -->" in old else {})
            catalog_file = root / "tools/feature-catalog.json"
            if catalog_file.is_file():
                current = json.loads(catalog_file.read_text(encoding="utf-8-sig"))
            elif (root / name).is_file() and name.endswith(".md"):
                body = (root / name).read_text(encoding="utf-8-sig")
                current = ledger_rows(body) if "<!-- harness-features -->" in body else {}
            else:
                current = {}
            for key, prior in past.items():
                now = current.get(key)
                if prior["state"] == "released" and (not now or now["state"] != "released"):
                    findings.add(f"Review withdrawn released feature: {key}")
                if now and any(prior.get(k) != now.get(k) for k in ("gate","scenario_of","depends_on_gates","interactive","mutations","probe","on","off","method","entry","surface","inputs","entry_programs","model_check")):
                    findings.add(f"Review changed gate observations: {key}")
        if name in {"tools/harness-suite.json", "tools/feature-audit.json", "tools/current-release.json"} or name.startswith(".github/workflows/"):
            findings.add(f"Review verification configuration: {name}")
        if name.startswith("docs/product-specs/") and name.endswith(".md"):
            if git(root, "ls-tree", "--name-only", base, "--", name).strip():
                for prior in blocks(git(root, "show", base + ":" + prefix + name)):
                    if not isinstance(prior, dict):
                        raise ValueError(f"{name}: invalid baseline acceptance record")
                    key = prior.get("id")
                    historical[key] = prior
                    now = records.get(key)
                    if now is None or ("test" in prior and "manual" in now):
                        withdrawals["scenario " + key] = [prior, now]
                    elif "test" in prior and "test" in now and registered_command(prior) != registered_command(now):
                        withdrawals["command " + key] = [prior["command"], now["command"]]
                    if now is not None and "entry" in prior and entry_contract(prior) != entry_contract(now):
                        withdrawals["entry " + key] = [prior["entry"], now.get("entry")]
                    if now is None or any(prior.get(k) != now.get(k) for k in
                                          ("kind", "basis", "expect", "test", "command", "manual",
                                           "fixtures", "old_failure", "gap", "entry")):
                        findings.add(f"Review removed or revised acceptance: {key}")
    watched = set()
    for key, prior in historical.items():
        if "test" in prior:
            for name in [prior["test"], *prior.get("fixtures", [])]:
                watched.add(name)
                now = records.get(key, {})
                if "test" not in now:
                    continue  # Already covered by the withdrawn scenario.
                replacements = [now["test"]] if prior["test"] == name else now.get("fixtures", [])
                if name in replacements and inside(root, name).is_file():
                    continue
                # Moving a file with the same Git content preserves the registered
                # evidence. Replacing or unlinking it needs an explicit decision,
                # even if the old file remains in the repository.
                old_blob = git(root, "ls-tree", "-z", base, "--", name).partition("\t")[0].split()
                replacement_blobs = {p: git(root, "hash-object", "--path", name, "--", p).strip()
                                     for p in replacements if inside(root, p).is_file()}
                if not old_blob or old_blob[-1] not in replacement_blobs.values():
                    withdrawals.setdefault("file " + name, {})[key] = [now, replacement_blobs]
    findings.update(test_review_signals(root, base, paths, watched, withdrawals=withdrawals,
                                        historical=historical, old_fix_ids=old_fix_ids))
    for finding in sorted(findings):
        print(f"REVIEW: {finding}")
    print(f"Diff review: {len(findings)} signal(s); verify intent against the spec.")
    if withdrawals:
        for item in sorted(withdrawals):
            print(f"Protection withdrawn: {item}")
        material = json.dumps([base, prefix, withdrawals], sort_keys=True, ensure_ascii=False)
        scope = hashlib.sha256(material.encode("utf-8")).hexdigest()
        if not protection_approval(root, scope, args.github_repo, args.approval_file):
            return 2
    return 2 if findings and args.strict else 0


def check_publication_bundle(folder, require_release):
    """Keep the explicit legacy capture format. Never promote an ordinary daily run."""
    from feature_registry import local_file, read_json
    index = read_json(local_file(folder, "bundle.json"))
    if not isinstance(index, dict):
        raise ValueError("invalid publication bundle")
    if not require_release and "review_format" not in index and "mode" not in index:
        return
    if (index.get("mode") != "release" or index.get("review_format") != 1
            or not index.get("id") or index.get("review_status") not in ("passed", "pending")
            or not isinstance(index.get("features"), dict)
            or set(index["features"]) != set(index.get("selected") or [])):
        raise ValueError("publication requires a fresh release run")
    for name, item in index["features"].items():
        sha = item["digest"]
        record = read_json(local_file(folder, f"{name}/{sha}/record.json"))
        if record.get("review_run", {}).get("id") != index["id"]:
            raise ValueError(f"{name}: original belongs to another review run")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    modes = parser.add_subparsers(dest="mode", required=True)
    replay = modes.add_parser("replay-session", help="read the original command session without executing commands")
    replay.add_argument("file", type=Path)
    run = modes.add_parser("run", help="run the project suite and all active automated scenarios")
    output = run.add_mutually_exclusive_group()
    output.add_argument("--evidence-dir", type=Path)
    output.add_argument("--behavior-only", action="store_true", help="only the suite and behavior scenarios")
    from review_gates import add_gate_commands, dispatch, review_options
    review_options(run)
    add_gate_commands(modes)
    publish = modes.add_parser("publish", help="update current features after a successful deployment")
    origin = publish.add_mutually_exclusive_group(required=True)
    origin.add_argument("--deployment", type=Path)
    origin.add_argument("--github-event", type=Path, help="successful GitHub deployment_status payload")
    publish.add_argument("--bundle", type=Path, required=True)
    publish.add_argument("--require-release", action="store_true", help="only accept this workflow's fresh --release bundle")
    publish.add_argument("--release-root", type=Path, help="clean source checkout of the deployed commit")
    modes.add_parser("refresh", help="rebuild the current view from the verified deployment receipt")
    modes.add_parser("list", help="validate the acceptance catalog and list traceability")
    baseline = modes.add_parser("compare", help="verify named scenarios on old and current implementations")
    baseline.add_argument("--base", required=True)
    baseline.add_argument("ids", nargs="+")
    audit = modes.add_parser("review", help="flag test weakening and changed historical commitments")
    audit.add_argument("--base", required=True)
    audit.add_argument("--strict", action="store_true", help="return 2 when review is required")
    approval = audit.add_mutually_exclusive_group()
    approval.add_argument("--github-repo", help="verify the original human approval in this GitHub repository")
    approval.add_argument("--approval-file", type=Path, help="trusted external decision record for local or non-GitHub CI")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.mode == "run":
            from bug_regression import cache
            cache(root).unlink(missing_ok=True)
        from feature_registry import require_capability
        require_capability("behavior-check")
        if args.mode in {"mutate", "capture", "activate"}:
            return dispatch(root, args)
        if args.mode == "replay-session":
            from evidence_contract import replay
            replay(args.file)
            return 0
        if args.mode in {"publish", "refresh"}:
            import release_features
            if args.mode == "publish":
                check_publication_bundle(args.bundle.resolve(strict=True), args.require_release)
                release_features.publish(root, args.deployment, args.bundle, github_event=args.github_event, release_root=args.release_root)
            else:
                release_features.refresh(root)
            return 0
        records = catalog(root, check_files=args.mode != "review")
        if args.mode == "list":
            for key, row in records.items():
                print(f"{key} [{row['kind']}] {row['basis']} -> {row['page']}: {row['expect']} -> "
                      f"{row.get('test') or 'MANUAL'}")
                entry = row.get("entry")
                if entry:
                    print(f"  ENTRY {entry['via']} -> {entry.get('command') or row.get('command') or row['manual']}")
                    if "output_line" in entry:
                        print(f"  EXPECT {entry['output_line']}")
                else:
                    print("  ENTRY unregistered")
        elif args.mode == "run":
            # Compatibility for existing local commands and custom CI jobs.
            if args.behavior_only and (args.feature or args.full or args.release):
                raise ValueError("choose --behavior-only or a review scope")
            if not args.behavior_only:
                dispatch(root, args)
            suite(root, records)
        elif args.mode == "compare":
            compare(root, records, args.base, args.ids)
        else:
            return review(root, records, args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
