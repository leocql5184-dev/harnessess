"""Run the repository's docs-review executable checks."""
from pathlib import Path
import runpy
import sys


if __name__ == "__main__":
    scripts = Path(__file__).resolve().parents[1] / "skills/docs-review/scripts"
    sys.path.insert(0, str(scripts))
    sys.argv[1:1] = ["--root", str(Path(__file__).resolve().parents[1])]
    main = runpy.run_path(str(scripts / "review_gates.py"))["main"]
    # Repository-only evidence view. Generated projects have no Windows dependency.
    if (sys.argv[3:4] == ["run"] and not any(a.startswith("--evidence-dir") for a in sys.argv[4:])):
        from indicator_report import run_with_report
        sys.exit(run_with_report(main, sys.argv[4:]))
    sys.exit(main())
