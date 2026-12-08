"""Run the published scan_docs tool against this repository."""
import sys

sys.dont_write_bytecode = True
from _project_tool import run

if __name__ == "__main__":
    run("scan_docs")
