"""Local Codex chat activity. Records contain fixed stage keys, never command arguments."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid


STAGES = {
    "ready": "已启用 · 等待下一步",
    "plan": "正在核对需求与实施计划",
    "implement": "正在实施已确认的改动",
    "verify": "正在运行验收检查",
    "review": "正在复核交付证据",
    "wait": "等你确认 · 工作流已暂停",
    "complete": "本轮任务已完成 · 等待下一步",
    "failed": "上一步执行失败",
    "off": "当前对话未启用 harnessess",
    "unknown": "状态未知",
}


def codex_dir():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def workflow_marker(chat):
    return Path.home() / ".harnessess" / "chats" / (str(uuid.UUID(chat)) + ".enabled")


def chat_file(chat, home=None):
    chat = str(uuid.UUID(chat))
    base = home or codex_dir()
    # Desktop metadata is read-only. Query only the selected chat's workspace.
    with readonly(base / "state_5.sqlite") as db:
        row = db.execute("SELECT cwd FROM threads WHERE id=?", (chat,)).fetchone()
    if not row or not row[0]:
        raise ValueError("chat workspace unavailable")
    workspace = row[0]
    if os.name == "nt" and workspace.startswith("\\\\?\\"):
        workspace = workspace[4:]
        if workspace.startswith("UNC\\"):
            workspace = "\\\\" + workspace[4:]
    root = Path(workspace)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("chat workspace unavailable")
    return root / ".harnessess" / "runtime" / (chat + ".sqlite3")


def readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.3))


def runtime(chat, cwd=None):
    """The workflow operates even if there is no desktop or metadata database."""
    try:
        chat = str(uuid.UUID(chat))
    except (AttributeError, TypeError, ValueError):
        return None
    try:
        return chat_file(chat)
    except (TypeError, AttributeError, ValueError, OSError, sqlite3.Error):
        if cwd and Path(cwd).is_absolute() and Path(cwd).is_dir():
            return Path(cwd) / ".harnessess" / "runtime" / (chat + ".sqlite3")
        return None


def notify(chat, cwd, stage, source):
    try:
        path = runtime(chat, cwd)
        if path:
            transition(path, stage, source=source)
    except (ValueError, OSError, sqlite3.Error):
        # Observation must never change an authorization decision.
        print("harnessess: workflow activity unavailable", file=sys.stderr)


def append_event(db, source, stage, code=None):
    if source not in {"switch", "scope", "mark", "start", "exit", "interrupted"} or stage not in STAGES:
        raise ValueError("unknown workflow event")
    db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, ts REAL, source TEXT, stage TEXT, code INTEGER)")
    db.execute("INSERT INTO events(ts,source,stage,code) VALUES(?,?,?,?)", (time.time(), source, stage, code))
    db.execute("DELETE FROM events WHERE seq <= (SELECT max(seq) - 64 FROM events)")


def events(path):
    if not path or not path.is_file():
        return []
    with readonly(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone():
            return []
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT seq,ts,source,stage,code FROM events ORDER BY seq")]


def transition(path, stage, operation=None, source="mark"):
    path.parent.mkdir(parents=True, exist_ok=True)
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="ascii")
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS lifecycle (id INTEGER PRIMARY KEY, stage TEXT, changed REAL)")
        db.execute("CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, stage TEXT, pulse REAL)")
        now = time.time()
        append_event(db, "start" if operation else source, stage)
        if operation:
            db.execute("INSERT OR IGNORE INTO lifecycle VALUES (1, 'ready', ?)", (now,))
            db.execute("INSERT OR REPLACE INTO operations VALUES (?, ?, ?)", (operation, stage, now))
        else:
            db.execute("DELETE FROM operations")
            db.execute("INSERT OR REPLACE INTO lifecycle VALUES (1, ?, ?)", (stage, now))


def status(path):
    try:
        path.stat()
    except FileNotFoundError:
        return "off"
    with readonly(path) as db:
        op = db.execute("SELECT stage, pulse FROM operations ORDER BY pulse DESC LIMIT 1").fetchone()
        row = db.execute("SELECT stage, changed FROM lifecycle WHERE id=1").fetchone()
    if op:
        return op[0] if op[0] in STAGES and time.time() - op[1] < 20 else "unknown"
    if not row or row[0] not in STAGES:
        return "unknown"
    if row[0] in {"plan", "implement", "review", "verify"} and time.time() - row[1] > 1800:
        return "unknown"
    return row[0]


def pulse(path, token, last=None, code=None):
    with closing(sqlite3.connect(path)) as db, db:
        if last is None:
            db.execute("UPDATE operations SET pulse=? WHERE id=?", (time.time(), token))
        elif db.execute("DELETE FROM operations WHERE id=?", (token,)).rowcount:
            db.execute("UPDATE lifecycle SET stage=?, changed=? WHERE id=1", (last, time.time()))
            append_event(db, "exit" if code is not None else "interrupted", last, code)


def run_command(path, stage, command):
    token = uuid.uuid4().hex
    try:
        child = subprocess.Popen(command)
    except OSError:
        if path:
            try:
                transition(path, "failed", source="interrupted")
            except (OSError, sqlite3.Error):
                pass
        raise
    reported = False
    result = None
    try:
        if path is not None:
            try:
                transition(path, stage, token)
                reported = True
            except (OSError, sqlite3.Error):
                pass
        while True:
            try:
                result = child.wait(timeout=4)
                break
            except subprocess.TimeoutExpired:
                if reported:
                    try:
                        pulse(path, token)
                    except sqlite3.Error:
                        pass
    except BaseException:
        if child.poll() is None:
            child.terminate()
        child.wait()
        raise
    finally:
        if reported:
            try:
                pulse(path, token, "ready" if result == 0 else "failed", result)
            except sqlite3.Error:
                pass
    return result


def command_stage(argv):
    """Identify direct tool invocations without inspecting shell fragments."""
    parts = list(argv)
    if parts and Path(parts[0]).stem.lower().startswith(("python", "pypy", "py")):
        parts.pop(0)
        while parts and parts[0] in ("-B", "-X", "utf8", "-u"):
            parts.pop(0)
    if not parts:
        return "implement"
    tool = Path(parts[0]).name
    action = parts[1] if len(parts) > 1 else ""
    if tool == "check_delivery.py" and action in ("plan", "preview", "create"):
        return "plan"
    if action in ("review", "plan-review") and tool in ("verify_behavior.py", "check_delivery.py"):
        return "review"
    if tool in ("verify_behavior.py", "review_gates.py", "check_harness.py", "check_delivery.py", "scan_docs.py"):
        return "verify"
    return "implement"


def main(report=True):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    mark = actions.add_parser("mark")
    mark.add_argument("stage", choices=["ready", "plan", "implement", "review", "wait", "complete", "off"])
    run = actions.add_parser("run")
    run.add_argument("stage", choices=["plan", "implement", "verify", "review"])
    run.add_argument("command", nargs=argparse.REMAINDER)
    actions.add_parser("status")
    actions.add_parser("events")
    args = parser.parse_args()
    chat = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if getattr(args,"stage",None) in ("implement","complete") and chat and workflow_marker(chat).is_file():
        import scope_gate
        if args.stage == "implement":
            try:
                scope_gate.require(chat,Path.cwd())
            except (OSError,ValueError,KeyError,sqlite3.Error) as exc:
                parser.exit(2, f"harnessess: {exc}\n")
        elif args.action == "mark":
            scope_gate.scope_file(chat).unlink(missing_ok=True)
    path = runtime(chat, Path.cwd()) if chat and report else None
    if args.action == "events":
        print(json.dumps(events(path), separators=(",", ":")))
        return 0
    if args.action == "run":
        cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not cmd:
            parser.error("supply the command to execute")
        return run_command(path, args.stage, cmd)
    if args.action == "status":
        try:
            print(status(path) if path else "unknown")
        except (OSError, sqlite3.Error):
            print("unknown")
    elif path:
        transition(path, args.stage)
    return 0


if __name__ == "__main__":
    sys.exit(main())
