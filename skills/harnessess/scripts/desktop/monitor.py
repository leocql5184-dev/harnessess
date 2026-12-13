"""Answer the native indicator's per-window queries using local Codex metadata."""
import base64
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

from activity import STAGES, chat_file, codex_dir, enabled, resolve_title, status, workflow_marker


class DesktopState:
    def __init__(self, home):
        self.home = home
        self.index_version = None
        self.entries = []

    def lookup(self, title):
        try:
            index = self.home / "session_index.jsonl"
            stamp = index.stat()
            version = (stamp.st_mtime_ns, stamp.st_size)
            if version != self.index_version:
                # A rename appends a fresh record for the same ID.
                with index.open(encoding="utf-8") as source:
                    rows = [json.loads(line) for line in source if line.strip()]
                self.entries = list({row["id"]: row for row in rows}.values())
                self.index_version = version
            chat = resolve_title(title, self.entries)
            if not chat:
                return "unknown", "unknown"
            if not workflow_marker(chat).is_file():
                return "off", "off"
        except (OSError, KeyError, ValueError, TypeError):
            return "unknown", "unknown"
        try:
            stage = status(chat_file(chat, self.home))
        except (OSError, ValueError, sqlite3.Error):
            stage = "unknown"
        return "on", "ready" if stage == "off" else stage


def status_line(lamp, stage):
    detail = "已启用 · 当前步骤未知" if (lamp, stage) == ("on", "unknown") else STAGES[stage]
    color = "#C4A7E7" if (lamp, stage) == ("on", "ready") else {
        "on": "#189763", "off": "#A0A5A9", "unknown": "#7688AD"}[lamp]
    return color.encode("ascii") + b"\t" + base64.b64encode(("harnessess · " + detail).encode()) + b"\n"


def response(resolver, title):
    lamp, stage = resolver.lookup(title)
    return lamp, stage, status_line(lamp, stage)


def inspect_line(title):
    """Expose the actual host protocol without launching a window or changing chats."""
    if not enabled():
        return {"enabled": False, "reply": None}
    lamp, stage, raw = response(DesktopState(codex_dir()), title)
    color, label = raw.rstrip(b"\n").split(b"\t")
    return {"enabled": True, "lamp": lamp, "stage": stage, "reply": raw.decode("ascii"),
            "color": color.decode("ascii"), "text": base64.b64decode(label).decode("utf-8")}


def main(executable):
    if not enabled():
        return 0
    resolver = DesktopState(codex_dir())
    # pythonw has no console. Explicit pipes keep protocol traffic local.
    with subprocess.Popen([executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as host:
        try:
            for line in host.stdout:
                if not enabled():
                    break
                title = base64.b64decode(line.strip()).decode("utf-8")
                host.stdin.write(response(resolver, title)[2])
                host.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass
        finally:
            host.stdin.close()
            if host.poll() is None:
                host.terminate()
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--inspect"]:
        print(json.dumps(inspect_line(sys.stdin.readline().rstrip("\r\n"))))
        sys.exit(0)
    sys.exit(main(Path(sys.argv[1])))
