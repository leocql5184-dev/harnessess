"""Read back selected installed files. Only an explicit command can attest a running instance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from feature_registry import local_file


def arguments(modes):
    cmd = modes.add_parser("installed", help="check disk contents and optional live runtime evidence")
    cmd.add_argument("--source", required=True, type=Path)
    cmd.add_argument("--installed", required=True, type=Path)
    cmd.add_argument("--file", action="append", required=True, help="relative path, repeat for all shipped inputs")
    cmd.add_argument("--expect", help="exact observed value required from the runtime")
    cmd.add_argument("--probe", nargs=argparse.REMAINDER, help="explicit trusted command run in the installed directory")


def fingerprint(folder, names):
    return {name: hashlib.sha256(local_file(folder, name).read_bytes()).hexdigest() for name in names}


def check(args):
    source = args.source.resolve(strict=True)
    dest = args.installed.resolve(strict=True)
    if dest == source:
        raise ValueError("choose distinct source and installed directories")
    if args.probe is not None and (not args.probe or not (args.expect or "").strip()):
        raise ValueError("a runtime probe requires a command and --expect")
    expected = fingerprint(source, args.file)
    found = fingerprint(dest, args.file)
    for name, sha in found.items():
        print(f"Installed: {dest/name} | sha256={sha}")
        if sha != expected[name]:
            raise ValueError(f"installed file differs: {name} | expected={expected[name]}")
        if (dest/name).samefile(source/name):
            raise ValueError(f"source and installed file are the same: {name}")
    print(f"Installation verified: {len(expected)} files")
    if not args.probe:
        print("Runtime: unverified (no live probe)")
        if args.expect is not None:
            raise ValueError("--expect requires --probe")
        return
    argv = list(args.probe)
    if argv[0] == "python":
        argv[0] = sys.executable
    try:
        result = subprocess.run(argv, cwd=dest, stdin=subprocess.DEVNULL, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Runtime: unverified (probe timed out)") from exc
    print(f"Runtime probe exit: {result.returncode}")
    if result.returncode:
        raise ValueError("Runtime: unverified (probe failed)")
    if expected != fingerprint(dest, args.file) or expected != fingerprint(source, args.file):
        raise ValueError("files changed during runtime verification")
    try:
        data = json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError("Runtime: unverified (expected JSON readback)") from exc
    loaded = data.get("loaded") if isinstance(data, dict) else None
    if (not isinstance(loaded, dict) or loaded.keys() != expected.keys()
            or any(not isinstance(s, str) or not re.fullmatch("[0-9a-f]{64}", s) for s in loaded.values())
            or not isinstance(data.get("observed"), str)):
        raise ValueError("Runtime: unverified (incomplete loaded hashes or observation)")
    print("Runtime readback: " + json.dumps(dict(loaded=loaded, observed=data["observed"]), ensure_ascii=False))
    if loaded != expected:
        raise ValueError("Runtime: reload required (loaded version differs)")
    if data["observed"] != args.expect:
        raise ValueError("Runtime: functional check failed")
    print("Runtime: verified")
