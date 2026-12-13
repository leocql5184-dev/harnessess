"""Run a changing command only in an identified, enabled chat with current scope consent."""
import os
import sys

import workflow_activity as activity
from shell_scope_probe import current_scope


def main(argv):
    if len(argv) < 2 or argv[0] != "--":
        print("usage: scope_shell.py -- program [arguments ...]", file=sys.stderr)
        return 2
    code, _ = current_scope()
    if code:
        print("harnessess: 范围尚未确认，未启动子进程。" if code == 3 else
              "harnessess: 无法核实聊天或工作流状态，未启动子进程。", file=sys.stderr)
        return code
    chat = os.environ.get("CODEX_THREAD_ID") or os.environ["CODEX_SESSION_ID"]
    path = activity.runtime(chat, os.getcwd())
    try:
        return activity.run_command(path, activity.command_stage(argv[1:]), argv[1:])
    except OSError as exc:
        print(f"harnessess: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
