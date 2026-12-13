"""Compare real command, database and indicator readbacks without user desktop actions."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/harnessess/scripts"
CORE = SCRIPTS / "workflow_activity.py"


class EventTest(unittest.TestCase):
    def setUp(self):
        if not CORE.exists():
            self.fail("workflow event entry missing")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name).resolve()
        self.bare = self.cwd / "scripts"
        self.bare.mkdir()
        for name in ("chat_switch.py", "chat-switch-gates.json", "workflow_activity.py",
                     "scope_gate.py", "scope_shell.py", "shell_scope_probe.py"):
            shutil.copy2(SCRIPTS / name, self.bare / name)
        self.chat = str(uuid.uuid4())
        home = self.cwd / ".codex"
        home.mkdir()
        self.env = dict(os.environ, HOME=str(self.cwd), USERPROFILE=str(self.cwd), PYTHONUTF8="1",
                        CODEX_HOME=str(home), CODEX_THREAD_ID=self.chat)
        transcript = self.cwd / "conversation.jsonl"
        transcript.touch()
        with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id,cwd,rollout_path)")
            db.execute("INSERT INTO threads VALUES (?,?,?)", (self.chat, str(self.cwd), str(transcript)))
        self.day = self.cwd / ".harnessess/runtime" / (self.chat + ".sqlite3")

    def call(self, tool, *args, stdin="", code=0):
        proc = subprocess.run([sys.executable, "-B", self.bare / tool, *args], input=stdin, env=self.env,
                              cwd=self.cwd, capture_output=True, encoding="utf8", timeout=25)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc.stdout.strip()

    def enable(self):
        payload = dict(hook_event_name="UserPromptSubmit", cwd=str(self.cwd), session_id=self.chat,
                       prompt="/h private-prompt-not-logged")
        self.assertIn("user enabled", self.call("chat_switch.py", stdin=json.dumps(payload)))
        scope = self.cwd / ".harnessess/chats" / (self.chat + ".scope.json")
        return json.loads(scope.read_bytes())["token"]

    def test_session(self):
        self.assertFalse((self.bare / "desktop").exists())
        token = self.enable()
        cmd = ["--", sys.executable, "-c", "print('private-command-not-logged'); raise SystemExit(9)"]
        self.call("scope_shell.py", *cmd, code=3)
        self.call("scope_gate.py", "assess", token, "fix", "local", "reversible", "clear", "none")
        self.assertEqual(self.call("scope_shell.py", *cmd, code=9), "private-command-not-logged")
        data = self.call("workflow_activity.py", "events")
        self.assertNotIn("private-", data)
        self.assertNotIn("private-".encode(), self.day.read_bytes())
        events = json.loads(data)
        self.assertEqual([(e["source"],e["stage"],e["code"]) for e in events],
                         [("switch","ready",None), ("scope","plan",None), ("start","implement",None),
                          ("exit","failed",9)])
        print("No desktop installed. Scope denied before approval, local command exit 9.", data)
        from probe_desktop_indicator import exercise
        for enabled in (True, False):
            trace = exercise(enabled)
            self.assertEqual(len(trace), 9)
            self.assertEqual([t["monitor"]["enabled"] for t in trace], [enabled] * 9)
        print("Observed isolated core, command results and indicator state readback")

    def test_automatic_stages_and_bounded_log(self):
        token = self.enable()
        self.call("scope_gate.py", "assess", token, "fix", "local", "reversible", "clear", "none")
        tools = self.cwd / "tools"
        tools.mkdir()
        command = tools / "check_delivery.py"
        command.write_text("print('stage fixture')", encoding="utf-8")
        for action, stage in (("plan", "plan"), ("verify", "verify"), ("plan-review", "review")):
            self.call("scope_shell.py", "--", sys.executable, "-B", command, action)
            log = json.loads(self.call("workflow_activity.py", "events"))
            self.assertEqual((log[-2]["stage"], log[-1]["code"]), (stage, 0))
        sys.path.insert(0, str(self.bare))
        try:
            import workflow_activity as activity
            for _ in range(68):
                activity.transition(self.day, "plan")
            self.assertEqual(len(activity.events(self.day)), 64)
        finally:
            sys.path.pop(0)

    def test_broken_telemetry_cannot_grant_or_block_scope(self):
        token = self.enable()
        self.day.write_bytes(b"corrupt log")
        cmd = ["--", sys.executable, "-c", "raise SystemExit(23)"]
        self.call("scope_shell.py", *cmd, code=3)
        self.call("scope_gate.py", "assess", token, "fix", "local", "reversible", "clear", "none")
        self.call("scope_shell.py", *cmd, code=23)

    def test_no_codex_metadata(self):
        self.env["CODEX_HOME"] = str(self.cwd / "no-index")
        self.enable()
        self.assertEqual(self.call("workflow_activity.py", "status"), "ready")
        self.call("workflow_activity.py", "run", "verify", "--", sys.executable, "-c", "raise SystemExit(7)", code=7)
        self.assertEqual(json.loads(self.call("workflow_activity.py", "events"))[-1]["code"], 7)
        self.env["CODEX_THREAD_ID"] = "invalid"
        self.assertEqual(self.call("workflow_activity.py", "events"), "[]")

    def test_report_rejects_disagreement(self):
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import indicator_report as report
        finally:
            sys.path.pop(0)
        sample = dict(observed=True, width=24, height=24, left=10, top=10,
                      description="harnessess · 当前对话未启用 harnessess", center="#189763")
        self.assertTrue(report.windows_readback(sample)[2])
        self.assertIn("未观察", report.windows_readback({"observed":False, "reason":"hidden"})[0])
        path = self.cwd / "on-terminal-session.json"
        path.write_text('{"commands":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disagree"):
            report.timeline(self.cwd, {"states":{"on":[]}}, "on")
        before = report.OUT
        report.OUT = self.cwd
        self.addCleanup(setattr, report, "OUT", before)
        page = self.cwd / "indicator.html"
        def interrupted():
            raise KeyboardInterrupt()
        page.write_text("<title>圆点验收 · 事件与读回</title>old", encoding="utf-8")
        with self.assertRaises(KeyboardInterrupt):
            report.run_with_report(interrupted, ["--feature", "desktop-indicator"])
        self.assertEqual(page.read_bytes(), report.PENDING)
        page.write_text("<title>圆点验收 · 事件与读回</title>old", encoding="utf-8")
        with self.assertRaises(ValueError):
            report.render()
        self.assertEqual(page.read_bytes(), report.PENDING)
        page.write_text("unrelated", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            report.invalidate()
        self.assertEqual(page.read_text(encoding="utf-8"), "unrelated")


if __name__ == "__main__":
    unittest.main()
