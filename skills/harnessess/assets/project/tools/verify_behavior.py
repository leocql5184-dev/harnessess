"""Run durable acceptance checks and compare selected changes with a Git baseline."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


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


def run_test(args, root):
    argv = list(args)
    env = os.environ.copy()
    if argv[0] == "python":
        argv[0] = sys.executable
        env["PYTHONIOENCODING"] = "utf-8"
    # Resolve native launchers such as npm.cmd on Windows.
    executable = shutil.which(argv[0]) if not os.path.dirname(argv[0]) else None
    if executable:
        argv[0] = executable
    print(f"RUN {args!r}", flush=True)
    return subprocess.run(argv, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")


def suite(root, records):
    config = json.loads(inside(root, "tools/harness-suite.json").read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(config.get("commands"), list):
        raise ValueError("configure stage and commands in tools/harness-suite.json")
    commands = [command(item) for item in config["commands"]]
    automated = [command(row["command"]) for row in records.values() if "command" in row]
    for key, row in records.items():
        if "manual" in row:
            print(f"MANUAL {key} ({row['page']}): {row['manual']} | gap: {row['gap']}")
    if config.get("stage") == "planning":
        if commands or automated or not content(config.get("reason")):
            raise ValueError("planning requires a reason and no executable checks")
        print("PLANNING: no automated product evidence | " + config["reason"])
        return
    if config.get("stage") != "active" or not commands:
        raise ValueError("configure an active project test suite, or declare planning with a reason")
    failed = []
    for args in dict.fromkeys(commands + automated):
        result = run_test(args, root)
        print(result.stdout, end="")
        if result.returncode:
            failed.append(args)
    if failed:
        raise ValueError(f"{len(failed)} command(s) failed: {failed!r}")
    print(f"PASS: project suite and {len(automated)} automated acceptance scenario(s)")


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(result.stderr.strip() or "git command failed")
    return result.stdout


def commit(root, ref):
    return git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()


def expected_diagnostic(output, message):
    """Match an emitted diagnostic, never an incidental substring in echoed source."""
    for line in output.splitlines():
        clean = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        diagnostic = re.sub(r"^(?:E\s+)?AssertionError:\s*", "", clean)
        if clean == message or diagnostic == message:
            return True
    return False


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


def compare(root, records, ref, ids):
    base = commit(root, ref)
    selected = []
    for key in dict.fromkeys(ids):
        row = records.get(key)
        if not row or "command" not in row:
            raise ValueError(f"{key}: select an existing automated scenario")
        if row["kind"] == "change" and not content(row.get("old_failure")):
            raise ValueError(f"{key}: provide the expected old_failure text for a baseline comparison")
        selected.append(row)
    with tempfile.TemporaryDirectory(prefix="harnessess-base-") as directory:
        # A private checkout borrows local objects. No fetch, shared index, or registered worktree.
        checkout = Path(directory).resolve() / "baseline"
        checkout.mkdir()
        git(checkout, "init", "--quiet", "--object-format=" + ("sha256" if len(base) == 64 else "sha1"))
        objects = (root / git(root, "rev-parse", "--git-common-dir").strip() / "objects").resolve()
        (checkout / ".git/objects/info/alternates").write_bytes((objects.as_posix() + "\n").encode("utf-8"))
        git(checkout, "checkout", "--quiet", "--detach", base)
        prefix = git(root, "rev-parse", "--show-prefix").rstrip("\r\n")
        old = inside(checkout, prefix) if prefix else checkout
        prepare_baseline(root, old)
        for row in selected:
            for name in [row["test"], *row.get("fixtures", [])]:
                target = inside(old, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(inside(root, name), target)
        for row in selected:
            args = command(row["command"])
            before = run_test(args, old)
            after = run_test(args, root)
            key = row["id"]
            print(f"{key} baseline({base[:10]})={before.returncode} current={after.returncode}")
            expected = before.returncode == 0 if row["kind"] == "preserve" else (
                before.returncode != 0 and expected_diagnostic(before.stdout, row["old_failure"]))
            if not expected or after.returncode:
                raise ValueError(f"{key}: unexpected comparison\nBASELINE\n{before.stdout}\nCURRENT\n{after.stdout}")


TEST_PATH = re.compile(r"(^|/)(__tests__|tests?|specs?|testdata|fixtures)/|"
                       r"(^|/)(test_[^/]+|[^/]+_test\.\w+)$|[.](test|spec)[.]|Test\.(java|kt|cs)$", re.I)
ASSERT = re.compile(r"\b(assert\w*|expect|should\w*|verify\w*|require|check\w*)\b|snapshot", re.I)
SKIP = re.compile(r"\b(skip\w*|xfail|xit|xdescribe|ignore[d]?|disabled|todo)\b", re.I)


def review(root, records, ref):
    base = commit(root, ref)
    prefix = git(root, "rev-parse", "--show-prefix").rstrip("\r\n")
    paths = git(root, "diff", "--relative", "--name-only", "--no-renames", "-z", base, "--", ".").split("\0")
    paths += git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").split("\0")
    watched = {p for row in records.values() if "test" in row for p in [row["test"], *row.get("fixtures", [])]}
    findings = set()
    for name in sorted(set(filter(None, paths))):
        if name == "tools/harness-suite.json" or name.startswith(".github/workflows/"):
            findings.add(f"Review verification configuration: {name}")
        if name.startswith("docs/product-specs/") and name.endswith(".md"):
            if git(root, "ls-tree", "--name-only", base, "--", name).strip():
                for prior in blocks(git(root, "show", base + ":" + prefix + name)):
                    if not isinstance(prior, dict):
                        raise ValueError(f"{name}: invalid baseline acceptance record")
                    key = prior.get("id")
                    if prior.get("test"):
                        watched.add(prior["test"])
                    now = records.get(key)
                    if now is None or any(prior.get(k) != now.get(k) for k in
                                          ("kind", "basis", "expect", "test", "command", "manual",
                                           "fixtures", "old_failure", "gap")):
                        findings.add(f"Review removed or revised acceptance: {key}")
    for name in sorted(set(filter(None, paths))):
        if not TEST_PATH.search(name) and name not in watched:
            continue
        if not (root / name).is_file():
            findings.add(f"Review deleted test or fixture: {name}")
            continue
        diff = git(root, "diff", "--no-ext-diff", "--no-textconv", "--unified=0", base, "--", name)
        if not diff:  # untracked files are absent from git diff
            diff = "\n".join("+" + line for line in inside(root, name).read_text(
                encoding="utf-8", errors="replace").splitlines())
        for line in diff.splitlines():
            if line.startswith("-") and not line.startswith("---") and ASSERT.search(line):
                findings.add(f"Review removed or changed assertion: {name}")
            if line.startswith("+") and not line.startswith("+++") and SKIP.search(line):
                findings.add(f"Review possible skip or disabled test: {name}")
    for finding in sorted(findings):
        print(f"REVIEW: {finding}")
    print(f"Diff review: {len(findings)} signal(s); verify intent against the spec.")
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("run", help="run the project suite and all active automated scenarios")
    modes.add_parser("list", help="validate the acceptance catalog and list traceability")
    baseline = modes.add_parser("compare", help="verify named scenarios on old and current implementations")
    baseline.add_argument("--base", required=True)
    baseline.add_argument("ids", nargs="+")
    audit = modes.add_parser("review", help="flag test weakening and changed historical commitments")
    audit.add_argument("--base", required=True)
    audit.add_argument("--strict", action="store_true", help="return 2 when review is required")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        records = catalog(root, check_files=args.mode != "review")
        if args.mode == "list":
            for key, row in records.items():
                print(f"{key} [{row['kind']}] {row['basis']} -> {row['page']}: {row['expect']} -> "
                      f"{row.get('test') or 'MANUAL'}")
        elif args.mode == "run":
            suite(root, records)
        elif args.mode == "compare":
            compare(root, records, args.base, args.ids)
        elif review(root, records, args.base) and args.strict:
            return 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
