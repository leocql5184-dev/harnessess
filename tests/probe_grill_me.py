"""Exercise every dispatch path against a private copy of the product configuration."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path("skills/harnessess/assets/project")
ORIGINAL = PROJECT / "docs/references/matt-pocock/grilling.md"
DISABLED = "feature disabled: grill-me"


def observe(folder, enabled):
    for name in (PROJECT / "tools/grill_me.py", PROJECT / "tools/feature_registry.py", ORIGINAL):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, folder / name)
    tools = folder / PROJECT / "tools"
    (tools / "workflow-gates.json").write_text(json.dumps({"grill-me": enabled}), encoding="utf-8")
    original = (ROOT / ORIGINAL).read_text(encoding="utf-8").strip()
    steps = []
    for event, expected in (
        ("default", original), ("large", original), ("requested", original),
        ("many", original), ("major", original), ("interrupt", original),
        ("small", "skip"), ("medium", "skip"), ("answer", "continue"), ("end", "stop"),
    ):
        args = [] if event == "default" else ["--event", event]
        if event in {"answer", "interrupt", "end"}:
            args.append("--active")
        result = subprocess.run([sys.executable, "-B", str(tools / "grill_me.py"), *args],
                                cwd=folder, capture_output=True, encoding="utf-8")
        actual = result.returncode, result.stdout.strip(), result.stderr.strip()
        if enabled and actual == (1, "", DISABLED):
            raise SystemExit(f"grill-me: {event} blocked while enabled")
        if not enabled and actual == (0, original, ""):
            raise SystemExit(f"grill-me: {event} dispatched while disabled")
        if actual != ((0, expected, "") if enabled else (1, "", DISABLED)):
            raise SystemExit(f"grill-me: unexpected {event} result: {str(actual)[:200]}")
        observed = "Original interview dispatched" if expected == original else expected
        steps.append(dict(action="grill_me.py " + " ".join(args), result=observed if enabled else DISABLED))
    return steps


if __name__ == "__main__":
    enabled = json.loads(Path(os.environ["HARNESS_GATE_SNAPSHOT"]).read_text(encoding="utf-8"))["grill-me"]
    with tempfile.TemporaryDirectory() as tmp:
        steps = observe(Path(tmp), enabled)
    (Path(os.environ["HARNESS_EVIDENCE_DIR"]) / "trace.json").write_text(json.dumps(steps), encoding="utf-8")
    print(steps[0]["result"])
