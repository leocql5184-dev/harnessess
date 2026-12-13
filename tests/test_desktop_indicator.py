"""Run real workflow entry points with disposable Codex metadata and workspaces."""
import json
import base64
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

DESKTOP = Path(__file__).resolve().parents[1] / "skills/harnessess/scripts/desktop"
sys.path.insert(0, str(DESKTOP))
if not (DESKTOP / "activity.py").is_file():
    raise RuntimeError("desktop activity entry is missing")
import activity
from monitor import DesktopState


class IndicatorTest(unittest.TestCase):
    def test_ready_color(self):
        import monitor
        if not hasattr(monitor,"status_line"):
            self.fail("ready dot does not have its own color")
        for lamp,stage,expected in ([("on",k,"#C4A7E7" if k=="ready" else "#189763")
                                     for k in activity.STAGES if k!="off"]
                                    +[("off","off","#A0A5A9"),("unknown","unknown","#7688AD")]):
            color,label=monitor.status_line(lamp,stage).strip().split(b"\t")
            self.assertEqual(color.decode(),expected,(lamp,stage))
            detail="已启用 · 当前步骤未知" if (lamp,stage)==("on","unknown") else activity.STAGES[stage]
            self.assertEqual(base64.b64decode(label).decode(),"harnessess · "+detail)
        print("Only enabled/ready uses #C4A7E7; other states and tooltips preserved")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        profile = patch.object(Path, "home", return_value=self.root)
        profile.start()
        self.addCleanup(profile.stop)
        self.home = self.root / ".codex"
        self.home.mkdir()
        self.a, self.b = str(uuid.uuid4()), str(uuid.uuid4())
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads (id TEXT, cwd TEXT)")
            for chat in [self.a, self.b]:
                cwd = str(self.root)
                if os.name == "nt":
                    cwd = "\\\\?\\" + cwd
                db.execute("INSERT INTO threads VALUES (?,?)", (chat, cwd))
        self.index([(self.a, "A"), (self.b, "B")])
        self.state = DesktopState(self.home)
        self.gate = self.root / ".harnessess/desktop-indicator.json"
        self.gate.parent.mkdir()
        self.gate.write_text('{"desktop-indicator":true}')
        self.env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                        CODEX_HOME=str(self.home), CODEX_THREAD_ID=self.a)

    def index(self, records):
        (self.home / "session_index.jsonl").write_text(
            "".join(json.dumps({"id": chat, "thread_name": title})+"\n" for chat, title in records),
            encoding="utf-8")

    def call(self, *args):
        return subprocess.run([sys.executable, "-B", DESKTOP / "activity.py", *args],
                              env=self.env, capture_output=True, text=True)

    def prompt(self, message):
        event = dict(hook_event_name="UserPromptSubmit", session_id=self.a,
                     cwd=str(self.root), prompt=message)
        result = subprocess.run([sys.executable, "-B", DESKTOP.parent / "chat_switch.py"],
                                input=json.dumps(event), env=self.env, capture_output=True,
                                text=True, check=True)
        return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_real_command_and_two_chats(self):
        self.assertEqual(self.state.lookup("A"), ("off", "off"))
        self.prompt("/h")
        self.assertEqual(self.call("mark", "ready").returncode, 0)
        cmd = [sys.executable, "-B", DESKTOP / "activity.py", "run", "verify", "--", sys.executable,
               "-c", "import sys; sys.stdin.readline()"]
        with subprocess.Popen(cmd, env=self.env, stdin=subprocess.PIPE) as process:
            try:
                deadline = time.monotonic() + 5
                while self.state.lookup("A") != ("on", "verify") and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertEqual(self.state.lookup("A"), ("on", "verify"))
                self.assertEqual(self.state.lookup("B"), ("off", "off"))
                self.assertEqual(self.state.lookup("A"), ("on", "verify"))
            finally:
                process.stdin.write(b"\n"); process.stdin.flush()
            self.assertEqual(process.wait(timeout=5), 0)
        self.assertEqual(self.state.lookup("A"), ("on", "ready"))
        self.assertEqual(self.call("mark", "wait").returncode, 0)
        self.assertEqual(self.state.lookup("A"), ("on", "wait"))
        self.assertEqual(self.call("run", "verify", "--", sys.executable, "-c", "raise SystemExit(7)").returncode, 7)
        self.assertEqual(self.state.lookup("A"), ("on", "failed"))
        self.assertEqual(self.call("mark", "complete").returncode, 0)
        self.assertEqual(self.state.lookup("A"), ("on", "complete"))
        self.assertEqual(self.call("mark", "off").returncode, 0)
        self.prompt("/he")
        self.assertEqual(self.state.lookup("A"), ("off", "off"))
        print("Verified per-chat workflow activity")

    def test_gate_and_unknown(self):
        self.gate.write_text('{"desktop-indicator":false}')
        self.assertEqual(self.call("run", "verify", "--", sys.executable, "-c", "raise SystemExit(4)").returncode, 4)
        self.assertEqual(self.state.lookup("A"), ("off", "off"))
        self.index([(self.a, "A"), (self.b, "A")])
        self.assertEqual(self.state.lookup("A"), ("unknown", "unknown"))
        self.assertEqual(self.state.lookup("missing"), ("unknown", "unknown"))
        self.index([(self.a, "A"), (self.b, "renamed")])
        self.assertIn("user enabled", self.prompt("/h"))
        self.gate.write_text('{"desktop-indicator":true}')
        self.call("mark", "ready").check_returncode()
        path = activity.chat_file(self.a, self.home)
        activity.transition(path, "verify", "dead")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE operations SET pulse=0")
        self.assertEqual(self.state.lookup("A"), ("on", "unknown"))
        activity.transition(path, "wait")
        activity.pulse(path, "dead", "ready")
        self.assertEqual(self.state.lookup("A"), ("on", "wait"))
        path.write_bytes(b"damaged")
        self.assertEqual(self.state.lookup("A"), ("on", "unknown"))

    def test_light_follows_chat_switch(self):
        self.assertIn("user enabled", self.prompt("/h"))
        self.call("mark", "complete").check_returncode()
        self.assertEqual(self.state.lookup("A"), ("on", "complete"),
                         "completing a task must keep the workflow light green")
        self.assertIn("user enabled", self.prompt("继续"))
        self.assertEqual(self.state.lookup("A"), ("on", "complete"))
        self.assertEqual(self.state.lookup("B"), ("off", "off"))
        path = activity.chat_file(self.a, self.home)
        activity.transition(path, "ready")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE lifecycle SET changed=0")
        self.assertEqual(self.state.lookup("A"), ("on", "ready"))
        path.unlink()
        self.assertEqual(self.state.lookup("A"), ("on", "ready"))
        self.assertIn("user ended", self.prompt("/he"))
        self.call("mark", "implement").check_returncode()
        self.call("mark", "ready").check_returncode()
        self.assertEqual(self.state.lookup("A"), ("off", "off"))
        print("Verified green after completion and idle until workflow exit")


if __name__ == "__main__":
    unittest.main()
