"""Run the published verify_behavior tool against this repository."""
import sys

sys.dont_write_bytecode = True
from _project_tool import run

if __name__ == "__main__":
    run("verify_behavior")
