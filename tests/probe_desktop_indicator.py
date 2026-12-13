"""Run actual commands against disposable chats and compare the monitor protocol with SQLite."""
import base64
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from test_desktop_indicator import DESKTOP, IndicatorTest

ROOT = DESKTOP.parents[3]
SCRIPTS = DESKTOP.parent
CORE = SCRIPTS / "workflow_activity.py"
LABELS = {"ready": "已启用 · 等待下一步", "verify": "正在运行验收检查",
          "wait": "等你确认 · 工作流已暂停", "failed": "上一步执行失败",
          "complete": "本轮任务已完成 · 等待下一步", "off": "当前对话未启用 harnessess"}


def exercise(active):
    trial = IndicatorTest()
    trial.setUp()
    trace = []
    try:
        trial.env["PYTHONUTF8"] = "1"
        trial.gate.write_text(json.dumps({"desktop-indicator": active}), encoding="utf-8")
        # The scope checker needs a real, initially empty transcript for this disposable chat.
        history = trial.root / "history.jsonl"
        history.touch()
        with closing(sqlite3.connect(trial.home / "state_5.sqlite")) as db, db:
            db.execute("ALTER TABLE threads ADD COLUMN rollout_path TEXT")
            db.execute("UPDATE threads SET rollout_path=?", (str(history),))
        state = trial.root / ".harnessess/runtime" / (trial.a + ".sqlite3")

        def call(tool, *args, stdin="", code=0):
            proc = subprocess.run([sys.executable, "-B", str(tool), *args], cwd=trial.root, env=trial.env,
                                  input=stdin, capture_output=True, encoding="utf-8")
            if proc.returncode != code:
                raise ValueError(f"{tool.name}: expected exit {code}, got {proc.returncode}: {proc.stderr}")
            return proc.stdout.strip()

        def sample(action, stage, source, code=None, title="A"):
            actual = json.loads(call(DESKTOP / "monitor.py", "--inspect", stdin=title + "\n"))
            event = None
            if title == "A":
                with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    event = dict(db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 1").fetchone())
                if (event["stage"], event["source"], event["code"]) != (stage, source, code):
                    raise ValueError(f"wrong runtime event for {action}: {event}")
                if call(CORE, "status") != stage:
                    raise ValueError(f"unexpected core state for {action}")
            if active:
                color = {"ready": "#C4A7E7", "off": "#A0A5A9"}.get(stage, "#189763")
                text = "harnessess · " + LABELS[stage]
                wire = color + "\t" + base64.b64encode(text.encode()).decode() + "\n"
                expected = dict(enabled=True, stage=stage, lamp="off" if stage == "off" else "on",
                                reply=wire, color=color, text=text)
            else:
                expected = dict(enabled=False, reply=None)
            if actual != expected:
                raise ValueError(f"monitor mismatch: {action}: {actual}")
            row = dict(action=action, event=event, monitor=actual,
                       result=f"{stage} | {source} | exit={code} | " +
                       (actual["color"] + " " + actual["text"] if active else "desktop disabled"))
            trace.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)

        trial.prompt("/h")
        sample("A · /h", "ready", "switch")
        sample("B · 另一聊天仍关闭", "off", "isolated", title="B")
        token = json.loads((trial.root / ".harnessess/chats" / (trial.a + ".scope.json")).read_bytes())["token"]
        call(SCRIPTS / "scope_gate.py", "assess", token, "feature", "cross", "reversible", "clear", "none")
        sample("A · 范围需要确认", "wait", "scope")
        for code in (0, 7):
            cmd = [sys.executable, "-B", str(CORE), "run", "verify", "--", sys.executable,
                   "-c", f"import sys; sys.stdin.readline(); sys.exit({code})"]
            with subprocess.Popen(cmd, env=trial.env, cwd=trial.root, stdin=subprocess.PIPE) as child:
                try:
                    deadline = time.monotonic() + 12
                    while call(CORE, "status") != "verify":
                        if child.poll() is not None or time.monotonic() >= deadline:
                            raise ValueError("verification never entered running state")
                        time.sleep(.05)
                    sample("A · 故障用例运行中" if code else "A · 验收子进程运行中", "verify", "start")
                finally:
                    child.communicate(b"\n", timeout=10)
                if child.returncode != code:
                    raise ValueError(f"child exit {child.returncode}, expected {code}")
            sample("A · 故意让子进程返回 7" if code else "A · 验收子进程正常退出",
                   "failed" if code else "ready", "exit", child.returncode)
        call(DESKTOP / "activity.py", "mark", "complete")
        sample("A · 兼容命令手动标记完成", "complete", "mark")
        trial.prompt("/he")
        sample("A · /he", "off", "switch")
        if json.loads(call(CORE, "events")) != [s["event"] for s in trace if s["event"]]:
            raise ValueError("complete event log differs from independent database observations")
        return trace
    finally:
        trial.doCleanups()


def main(key):
    row = json.loads((ROOT / "tools/feature-catalog.json").read_text(encoding="utf-8"))[key]
    active = json.loads(Path(os.environ["HARNESS_GATE_SNAPSHOT"]).read_text(encoding="utf-8"))[key]
    trace = exercise(active)
    work = Path(os.environ["HARNESS_EVIDENCE_DIR"])
    (work / "trace.json").write_text(json.dumps(trace, ensure_ascii=False), encoding="utf-8")
    print(row["on" if active else "off"])


if __name__ == "__main__":
    main(sys.argv[1])
