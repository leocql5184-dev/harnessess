"""Apply an explicitly selected composer skill to the current Codex chat."""
import argparse
import os
from pathlib import Path
import sys

from chat_switch import handle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("h", "he"))
    command = parser.parse_args().command
    chat = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if not chat:
        parser.exit(1, "Open this skill in a Codex chat.\n")
    result = handle(dict(hook_event_name="UserPromptSubmit", session_id=chat,
                         cwd=str(Path.cwd()), prompt="/" + command))
    if result is None:
        parser.exit(1, "The harnessess chat switch is disabled.\n")
    print(result)


if __name__ == "__main__":
    sys.exit(main())
