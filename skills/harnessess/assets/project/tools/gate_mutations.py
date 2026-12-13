"""Run the registered gate probe on pristine and deliberately faulty private copies."""
import json
import os
from pathlib import Path
import re
import shutil

from feature_evidence import CATALOG, contract_hash, digest, encode
from feature_registry import KEY, POLICY, local_file
from gate_runtime import checkout_directory, expected_diagnostic, git, run_test


def plan(root, key, row):
    spec = row["mutations"]
    if not isinstance(spec, dict) or set(spec) != {"file", "find", "cases"}:
        raise ValueError(f"{key}: mutations need file, find and cases")
    target, find, cases = spec["file"], spec["find"], spec["cases"]
    files = set(row.get("inputs", [])) | set(row.get("entry_programs", []))
    if (not isinstance(target, str) or target not in files
            or local_file(root, target).samefile(local_file(root, row["probe"]))):
        raise ValueError(f"{key}: mutate a declared product file, never the probe")
    source = local_file(root, target).read_text(encoding="utf-8")
    if not isinstance(find, str) or not find.strip() or source.count(find) != 1:
        raise ValueError(f"{key}: mutation target must match exactly once in {target}")
    if not isinstance(cases, dict) or not cases:
        raise ValueError(f"{key}: missing mutation cases")
    for name, case in cases.items():
        if (not KEY.fullmatch(name) or not isinstance(case, dict)
                or set(case) != {"replace", "state", "diagnostic"}
                or case["state"] not in ("on", "off")
                or not isinstance(case["replace"], str) or case["replace"] == find
                or not isinstance(case["diagnostic"], str) or not case["diagnostic"].strip()
                or case["diagnostic"].splitlines() != [case["diagnostic"]]):
            raise ValueError(f"{key}: invalid mutation case {name}")
    return files | {row["probe"]}, source


def ci_unchanged(root, key, row, runner, files):
    """Fresh Actions runners compare the relevant inputs with the push or PR base."""
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        base = event.get("pull_request", {}).get("base", {}).get("sha") or event.get("before")
        if not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{40,64}", base) or not base.strip("0"):
            return False
        prefix = git(root, "rev-parse", "--show-prefix").rstrip("\r\n")
        def previous(path):
            return json.loads(git(root, "show", f"{base}:{prefix}{path}").lstrip("\ufeff"))
        if previous(CATALOG).get(key) != row or previous(POLICY).get("runner", ["python"]) != runner:
            return False
        return not git(root, "diff", "--name-only", base, "--", *sorted(files)).strip()
    except (KeyError, ValueError, OSError, AttributeError):
        return False


def exercise(root, key, row, runner, flags, files, source, log=None):
    spec = row["mutations"]

    def trial(state, name, case=None):
        with checkout_directory("mutation-") as folder:
            product = folder / "product"
            for path in files:
                original = local_file(root, path)
                dest = product / original.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, dest)
            if case:
                altered = source.replace(spec["find"], case["replace"], 1)
                (product / spec["file"]).write_bytes(altered.encode("utf-8"))
            snapshot = folder / "gates.json"
            snapshot.write_bytes(encode(dict(flags, **{key: state == "on"})))
            out = folder / "evidence"
            out.mkdir()
            result = run_test([*runner, row["probe"], key], product, capture=log, environment={
                "HARNESS_GATE_SNAPSHOT": str(snapshot), "HARNESS_EVIDENCE_DIR": str(out),
                "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONOPTIMIZE": "0"})
            label = f"{key} {name} ({state})"
            if case is None:
                other = "off" if state == "on" else "on"
                lines = result.stdout.splitlines()
                if result.returncode or row[state] not in lines or row[other] in lines:
                    raise ValueError(f"{label}: clean probe failed\n{result.stdout}\n{result.stderr}")
                return
            if result.returncode == 0:
                raise ValueError(f"{label}: mutation survived, the probe missed this fault")
            diagnostic = (result.stderr.strip() or result.stdout.strip()).splitlines()[-1:]
            if result.returncode != 1 or not diagnostic or not expected_diagnostic(diagnostic[0], case["diagnostic"]):
                raise ValueError(f"{label}: unexpected failure, mutation not verified\n{result.stdout}\n{result.stderr}")
            print(f"DETECTED {label}: {case['diagnostic']}")

    for state in ("on", "off"):
        trial(state, "control")
    for name, case in spec["cases"].items():
        trial(case["state"], name, case)


def verify_mutations(root, flags, rows, runner, *, selection=(), automatic=False, log=None):
    from release_features import replace, writable
    registered = {k for k, row in rows.items() if row["state"] != "retired" and "mutations" in row}
    keys = set(selection) or registered
    if not keys or keys - registered:
        raise ValueError("no active mutation registration: " + ", ".join(sorted(keys - registered)))
    for key in sorted(keys):
        row = rows[key]
        files, source = plan(root, key, row)
        cache = writable(root, f".harnessess/mutation-{key}.sha256")
        signature = digest(encode([contract_hash(root, row, runner), flags[key]]))
        ci = os.environ.get("GITHUB_ACTIONS") == "true"
        if automatic and (ci_unchanged(root, key, row, runner, files) if ci else
                          cache.is_file() and cache.read_bytes() == signature.encode()):
            print(f"SKIP mutations {key}: unchanged inputs")
            continue
        exercise(root, key, row, runner, flags, files, source, log)
        if automatic and not ci:
            replace(cache, signature.encode())
        print(f"PASS mutations {key}: {len(row['mutations']['cases'])} detected")
