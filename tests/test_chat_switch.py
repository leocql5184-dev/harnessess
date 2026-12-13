"""Exercise UserPromptSubmit through its real stdin/stdout and isolated chat workspaces."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path("skills/harnessess/scripts")


def exercise(folder, enabled):
    package = folder / SCRIPTS
    package.mkdir(parents=True)
    if not (ROOT / SCRIPTS / "chat_switch.py").is_file():
        raise AssertionError("chat switch entry is missing")
    shutil.copy2(ROOT / SCRIPTS / "chat_switch.py", package)
    shutil.copy2(ROOT / SCRIPTS / "scope_gate.py", package)
    shutil.copy2(ROOT / SCRIPTS / "workflow_activity.py", package)
    shutil.copy2(ROOT / SCRIPTS / "menu_switch.py", package)
    assert not (package / "desktop").exists()
    (package / "chat-switch-gates.json").write_text(json.dumps({"chat-switch": enabled}))
    profile = folder / ".harnessess"
    profile.mkdir()
    (profile / "desktop-indicator.json").write_text('{"desktop-indicator":true}')
    env = dict(os.environ, HOME=str(folder), USERPROFILE=str(folder), CODEX_HOME=str(folder / ".codex"))
    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    trace = []

    def send(prompt, expected, thread=first, cwd=folder):
        event = dict(hook_event_name="UserPromptSubmit", cwd=str(cwd), session_id=thread, prompt=prompt)
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(package / "chat_switch.py")],
                           cwd=folder, env=env, input=json.dumps(event), capture_output=True,
                           encoding="utf-8", check=True)
        data = json.loads(p.stdout)
        if expected and enabled:
            context = data["hookSpecificOutput"]["additionalContext"]
            assert expected in context and "harnessess development workflow" in context, data
            if expected == "user enabled":
                assert "Read the installed harnessess SKILL.md and follow it" in context
        else:
            assert data == {}, data
        trace.append(dict(action=prompt, result=p.stdout.strip()))

    send("see https://example.test/h /help /home test/he", "")
    send("开始/h，检查登录", "user enabled")
    send("继续", "user enabled")
    another_folder = folder / "other-workspace"
    another_folder.mkdir()
    send("继续", "user enabled", cwd=another_folder)
    send("继续", "", second)
    send("/h /he", "user ended", cwd=another_folder)
    send("继续", "")
    send("/he /h", "user enabled")
    send("/he", "user ended")
    for alias, expected in (("h", "user enabled"), ("he", "user ended")):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(package / "menu_switch.py"), alias],
                                env=dict(env, CODEX_THREAD_ID=first), cwd=another_folder,
                                capture_output=True, encoding="utf-8")
        if enabled:
            result.check_returncode()
            assert expected in result.stdout
        else:
            assert result.returncode != 0 and "disabled" in result.stderr
        trace.append(dict(action=f"menu {alias}", result=(result.stdout or result.stderr).strip()))
        send("继续", "user enabled" if alias == "h" else "")
        send("继续", "", second)
    if enabled:
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(profile / "runtime" / (first + ".sqlite3"))) as db:
            assert db.execute("SELECT stage FROM lifecycle").fetchone() == ("off",)
    return trace


class ChatSwitchTest(unittest.TestCase):
    def test_both_gate_states(self):
        for enabled in (True, False):
            with tempfile.TemporaryDirectory() as d:
                exercise(Path(d), enabled)
        print("Verified chat switch at the prompt hook")


if __name__ == "__main__":
    if sys.argv[1:] == ["chat-switch"]:
        enabled = json.loads(Path(os.environ["HARNESS_GATE_SNAPSHOT"]).read_text())["chat-switch"]
        with tempfile.TemporaryDirectory() as d:
            trace = exercise(Path(d), enabled)
        (Path(os.environ["HARNESS_EVIDENCE_DIR"]) / "trace.json").write_text(json.dumps(trace), encoding="utf-8")
        print("Chat control responds to /h and /he" if enabled else "Chat control gate suppresses both commands")
    else:
        unittest.main()
