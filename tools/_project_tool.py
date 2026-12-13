"""Keep contributor commands and the standalone project tools on the same implementation."""
import runpy
import sys
from pathlib import Path


def run(name):
    root = Path(__file__).resolve().parents[1]
    tools = root / "skills/harnessess/assets/project/tools"
    sys.path.insert(0, str(tools))
    if name != "grill_me":
        flag = "--repo-root" if name == "scan_docs" else "--root"
        sys.argv[1:1] = [flag, str(root)]
    runpy.run_path(str(tools / (name + ".py")), run_name="__main__")
