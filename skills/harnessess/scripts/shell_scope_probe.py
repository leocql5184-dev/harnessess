"""No-write probe. Invoke directly through the chat's Shell, never through the hook or a wrapper."""
import json
import os
from pathlib import Path
import sqlite3
import sys

import scope_gate


def current_scope():
    chat = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    try:
        enabled = json.loads(Path(__file__).with_name("chat-switch-gates.json").read_text(
            encoding="utf8"))["chat-switch"]
        if not chat or enabled is not True or not scope_gate.activity.workflow_marker(chat).is_file():
            return 2, "SHELL_PROBE_INACTIVE"
        scope = scope_gate.authorization(chat, Path.cwd())
        if scope == "small":
            return 0, "SHELL_STARTED_WITH_SMALL_SCOPE"
        if scope == "confirmed":
            return 0, "SHELL_STARTED_WITH_CONFIRMED_SCOPE"
    except (KeyError, OSError, TypeError, ValueError, sqlite3.Error):
        return 2, "SHELL_PROBE_STATE_UNAVAILABLE"
    return 3, "SHELL_STARTED_WITHOUT_SCOPE"


if __name__ == "__main__":
    code, message = current_scope()
    print(message)
    sys.exit(code)
