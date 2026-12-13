"""Legacy desktop activity command. The workflow owns the state and authorization."""
import json
from pathlib import Path
import sys

# Packaged beside the Windows monitor, or in the parent scripts directory.
if not Path(__file__).with_name("workflow_activity.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workflow_activity as core
from workflow_activity import (STAGES, chat_file, codex_dir, events, pulse, readonly,
                               run_command, status, transition, workflow_marker)


DEFAULT_GATE = Path(__file__).with_name("workflow-gates.json")


def enabled():
    settings = Path.home() / ".harnessess" / "desktop-indicator.json"
    try:
        gate = settings if settings.exists() else DEFAULT_GATE
        return json.loads(gate.read_text(encoding="utf-8-sig"))["desktop-indicator"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def resolve_title(title, entries):
    ids = {item["id"] for item in entries if item.get("thread_name") == title and item.get("id")}
    return ids.pop() if title and len(ids) == 1 else None


def main():
    # A disabled indicator still allows a command to execute with its real exit code.
    return core.main(report=enabled() or sys.argv[1:2] != ["status"])


if __name__ == "__main__":
    sys.exit(main())
