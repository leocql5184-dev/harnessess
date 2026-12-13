"""Execute the command shipped in each composer skill with an isolated chat profile."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
import uuid

SKILLS = Path(__file__).resolve().parents[1] / "skills"


class MenuSkillsTest(unittest.TestCase):
    def test_explicit_menu_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            chat = str(uuid.uuid4())
            env = dict(os.environ, HOME=temp, USERPROFILE=temp, CODEX_HOME=str(home / ".codex"), CODEX_THREAD_ID=chat)
            marker = home / ".harnessess" / "chats" / (chat + ".enabled")
            for alias in ("h", "he"):
                directory = SKILLS / alias
                skill = directory / "SKILL.md"
                if not skill.is_file():
                    self.fail(f"menu skill is missing: {alias}")
                command, = re.findall(r"`(python -B [^`]+)`", skill.read_text(encoding="utf-8"))
                argv = [arg.replace("<本技能目录>", str(directory)) for arg in shlex.split(command)]
                result = subprocess.run([sys.executable, *argv[1:]], cwd=home, env=env,
                                        capture_output=True, encoding="utf-8", check=True)
                self.assertEqual(marker.is_file(), alias == "h")
                event = dict(hook_event_name="UserPromptSubmit", cwd=temp, session_id=chat, prompt="继续")
                turn = subprocess.run([sys.executable, "-B", SKILLS / "harnessess/scripts/chat_switch.py"],
                                      env=env, input=json.dumps(event), capture_output=True, text=True, check=True)
                self.assertEqual(bool(json.loads(turn.stdout)), alias == "h")
                print(f"{alias}: {result.stdout.strip()}")
            for alias in ("h", "he"):
                prompt = (SKILLS / f"harnessess/assets/prompts/{alias}.md").read_text(encoding="utf-8")
                _, _, body = prompt.split("---", 2)
                event["prompt"] = body.strip()
                subprocess.run([sys.executable, "-B", SKILLS / "harnessess/scripts/chat_switch.py"],
                               env=env, input=json.dumps(event), capture_output=True, text=True, check=True)
                self.assertEqual(marker.is_file(), alias == "h")
        print("Verified menu skill commands and next-turn workflow state")


if __name__ == "__main__":
    unittest.main()
