"""Run the published check_harness tool against this repository."""
import sys

sys.dont_write_bytecode = True
from _project_tool import run

if __name__ == "__main__":
    run("check_harness")
