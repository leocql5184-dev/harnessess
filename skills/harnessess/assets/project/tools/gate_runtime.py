"""Shared process and Git helpers. Importing this module never runs a project."""
from contextlib import contextmanager
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def run_test(args, root, entries=(), environment=None, capture=None):
    argv = list(args)
    env = os.environ.copy()
    if environment:
        env.update(environment)
    if argv[0] == "python":
        argv[0] = sys.executable
        env["PYTHONIOENCODING"] = "utf-8"
    # Resolve native launchers such as npm.cmd on Windows.
    executable = shutil.which(argv[0]) if not os.path.dirname(argv[0]) else None
    if executable:
        argv[0] = executable
    print(f"RUN {args!r}", flush=True)
    result = subprocess.run(argv, cwd=root, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE if entries or environment or capture is not None else subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    if capture is not None:
        capture.append(dict(argv=list(map(str,argv)),cwd=str(root),exit=result.returncode,
                            stdout=result.stdout,stderr=result.stderr))
        if not entries and result.stderr:
            result.stdout += "\n" + result.stderr
    if entries:
        observed = result.stdout.splitlines()
        if result.stderr:
            result.stdout += "\n" + result.stderr
        if not result.returncode:
            for row in entries:
                entry = row["entry"]
                if entry["output_line"] not in observed:
                    result.returncode = 1
                    result.stdout += f"\n{row['id']}: missing entry output {entry['output_line']!r}\n"
                else:
                    print(f"OBSERVED {row['id']} via {entry['via']}: {entry['output_line']}")
    return result


def candidate_version(root):
    supplied = os.environ.get("HARNESS_EVIDENCE_VERSION") or os.environ.get("GITHUB_SHA")
    if supplied:
        return supplied
    try:
        head = git(root, "rev-parse", "--verify", "HEAD").strip()
        return head + "-working-tree" if git(root, "status", "--porcelain", "--", ".").strip() else head
    except (OSError, ValueError):
        return "working-tree"


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(result.stderr.strip() or "git command failed")
    return result.stdout


def expected_diagnostic(output, message):
    """Match an emitted diagnostic, never an incidental substring in echoed source."""
    for line in output.splitlines():
        clean = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        diagnostic = re.sub(r"^(?:E\s+)?AssertionError:\s*", "", clean)
        if clean == message or diagnostic == message:
            return True
    return False


@contextmanager
def checkout_directory(prefix):
    folder = tempfile.TemporaryDirectory(prefix=prefix)
    try:
        yield Path(folder.name).resolve()
    finally:
        for attempt in range(6):
            try:
                folder.cleanup()
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) not in {5, 32, 145} or attempt == 5:
                    raise
                time.sleep(0.15 * (2 ** attempt))
