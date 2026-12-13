"""Run the published shell probe and guarded child in a disposable real directory."""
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


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/harnessess/scripts"


class ShellScopeEntry(unittest.TestCase):
    def test_shell_scope_entry(self):
        probe = SCRIPTS / "shell_scope_probe.py"
        if not probe.is_file():
            self.fail("a Shell which skipped the scope hook went undetected")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            chat = str(uuid.uuid4())
            home = root / ".codex"
            home.mkdir()
            log = root / "chat.jsonl"
            log.touch()
            db = sqlite3.connect(home / "state_5.sqlite")
            with db:
                db.execute("CREATE TABLE threads (id, cwd, rollout_path)")
                db.execute("INSERT INTO threads VALUES (?,?,?)", (chat, str(root), str(log)))
            db.close()
            env = dict(os.environ, HOME=str(root), USERPROFILE=str(root), CODEX_HOME=str(home),
                       CODEX_THREAD_ID=chat, PYTHONDONTWRITEBYTECODE="1")

            def run(script, *args, event=None):
                return subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), *args],
                                      cwd=root, env=env, input=json.dumps(event) if event else None,
                                      capture_output=True, encoding="utf8", timeout=15)

            def hook(kind, **fields):
                r = run(SCRIPTS / "chat_switch.py", event=dict(
                    hook_event_name=kind, session_id=chat, cwd=str(root), **fields))
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout).get("hookSpecificOutput", {})

            # The host dispatch and a host that entirely omits PreToolUse are distinct cases.
            guard = SCRIPTS / "scope_shell.py"
            child = ["--", sys.executable, "-c", "print('child-started')"]
            self.assertEqual(run(probe).returncode, 2)
            self.assertEqual(run(guard, *child).returncode, 2)
            context = hook("UserPromptSubmit", prompt="/h")["additionalContext"]
            token = context.split("【harnessess 范围 ")[1].split("】")[0]
            activity = SCRIPTS / "desktop/activity.py"
            for stage in ("pending", "confirmed", "closed"):
                if stage == "confirmed":
                    title = f"【harnessess 范围 {token}】\n改动：修复范围漏拦\n保留：只读入口\n验收：观察子进程"
                    q = dict(title=title, options=["确认实施", "调整范围，先别改"])
                    reply = dict(questionItemId=json.dumps(["request_user_input_async", "test-card", 0]),
                                 question=title, answer="确认实施")
                    for payload in (
                        dict(type="function_call", name="request_user_input_async", call_id="test-card",
                             arguments=json.dumps(dict(questions=[q]))),
                        dict(type="message", role="user", content=[dict(type="input_text", text=
                             "<send_user_message_question_reply>" + json.dumps([reply]) +
                             "</send_user_message_question_reply>")]),
                    ):
                        with log.open("a", encoding="utf8") as f:
                            f.write(json.dumps(dict(type="response_item", payload=payload)) + "\n")
                if stage == "closed":
                    self.assertEqual(run(activity, "mark", "complete").returncode, 0)
                decision = hook("PreToolUse", tool_name="Bash", tool_input={"command": "echo shell-scope"})
                self.assertEqual(decision.get("permissionDecision"), None if stage == "confirmed" else "deny")
                self.assertEqual(hook("PreToolUse", tool_name="Bash", tool_input={"command": "pwd"}), {})
                unhooked = run(probe)
                guarded = run(guard, *child)
                if stage == "confirmed":
                    self.assertEqual((unhooked.returncode, guarded.returncode), (0, 0))
                    self.assertIn("child-started", guarded.stdout)
                    self.assertEqual(run(guard, "--", sys.executable, "-c", "raise SystemExit(17)").returncode, 17)
                    copied = root / "skill-scripts"
                    shutil.copytree(SCRIPTS, copied)
                    (copied / "chat-switch-gates.json").write_text('{"chat-switch":"false"}', encoding="utf8")
                    malformed = run(copied / "scope_shell.py", *child)
                    self.assertEqual(malformed.returncode, 2)
                    self.assertNotIn("child-started", malformed.stdout)
                    env.pop("CODEX_THREAD_ID")
                    fallback = env.pop("CODEX_SESSION_ID", None)
                    anonymous = run(guard, *child)
                    self.assertEqual(anonymous.returncode, 2)
                    self.assertNotIn("child-started", anonymous.stdout)
                    env["CODEX_THREAD_ID"] = chat
                    if fallback:
                        env["CODEX_SESSION_ID"] = fallback
                else:
                    self.assertEqual(unhooked.returncode, 3, unhooked.stderr)
                    self.assertIn("SHELL_STARTED_WITHOUT_SCOPE", unhooked.stdout)
                    self.assertNotEqual(guarded.returncode, 0)
                    self.assertNotIn("child-started", guarded.stdout)
            self.assertEqual(hook("UserPromptSubmit", prompt="/he")["hookEventName"], "UserPromptSubmit")
            self.assertEqual(run(probe).returncode, 2)
            print("Missing Shell dispatch detected; guarded child ran only with current scope.")


if __name__ == "__main__":
    unittest.main()
