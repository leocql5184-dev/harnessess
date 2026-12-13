"""Dispatch Grill Me using the task and turn identified from the conversation."""
import argparse
from pathlib import Path
import sys

from feature_registry import require_capability


def action(event, active):
    if event == "end":
        return "stop"
    if event == "answer":
        return "continue" if active else "skip"
    if event == "interrupt":
        return "restart" if active else "skip"
    return "skip" if event in {"small", "medium"} else "start"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default="requested",
                        choices=("requested", "small", "medium", "large", "many", "major", "answer", "interrupt", "end"),
                        help="Omitting the event explicitly requests the original interview.")
    parser.add_argument("--active", action="store_true", help="Grill Me already started for this task.")
    args = parser.parse_args()
    try:
        require_capability("grill-me")
        decision = action(args.event, args.active)
        if decision not in {"start", "restart"}:
            print(decision)
            return 0
        source = Path(__file__).resolve().parents[1] / "docs/references/matt-pocock/grilling.md"
        print(source.read_text(encoding="utf-8"))
        return 0
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
