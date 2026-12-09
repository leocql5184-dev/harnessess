"""Return the original interview instructions when the workflow enables Grill Me."""
from pathlib import Path
import sys

from feature_registry import require_capability


def main():
    try:
        require_capability("grill-me")
        source = Path(__file__).resolve().parents[1] / "docs/references/matt-pocock/grilling.md"
        print(source.read_text(encoding="utf-8"))
        return 0
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
