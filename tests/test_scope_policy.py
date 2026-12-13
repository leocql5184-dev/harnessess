"""Run policy B against native-style replies in disposable Codex profiles."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid


SKILL = Path(__file__).resolve().parents[1] / "skills/harnessess"
SCRIPTS = SKILL / "scripts"
GATE = SCRIPTS / "scope_gate.py"
FINAL = "确认方案并实施"


class ScopePolicy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.chat = str(uuid.uuid4())
        self.log = self.root / "conversation.jsonl"
        self.log.touch()
        home = self.root / ".codex"
        home.mkdir()
        with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id,cwd,rollout_path)")
            db.execute("INSERT INTO threads VALUES (?,?,?)", (self.chat, str(self.root), str(self.log)))
        self.env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                        CODEX_HOME=str(home), CODEX_THREAD_ID=self.chat, PYTHONUTF8="1")
        self.prompt("/h 修改提示文字")

    def cli(self, *args, event=None, ok=True):
        cmd = [sys.executable, "-B", "-X", "utf8", *map(str, args)]
        result = subprocess.run(cmd, input=json.dumps(event) if event else "", cwd=self.root,
                                env=self.env, capture_output=True, encoding="utf8", timeout=20)
        self.assertEqual(result.returncode == 0, ok, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def hook(self, event, **kw):
        payload = dict(hook_event_name=event, session_id=self.chat, cwd=str(self.root), **kw)
        return json.loads(self.cli(SCRIPTS / "chat_switch.py", event=payload)).get("hookSpecificOutput", {})

    def prompt(self, msg):
        context = self.hook("UserPromptSubmit", prompt=msg)["additionalContext"]
        self.token = re.search("【harnessess 范围 (.*?)】", context)[1]
        return context

    def denied(self, command=None):
        args = dict(tool_name="exec_command", tool_input={"cmd": command}) if command else dict(tool_name="apply_patch")
        return self.hook("PreToolUse", **args).get("permissionDecision") == "deny"

    def assess(self, fields="copy local reversible clear none", ok=True):
        args = ["assess", self.token, *fields.split()]
        return self.cli(GATE, *args, ok=ok).strip()

    def card(self, answer=None, stamp=None, option=FINAL):
        title = f"【harnessess 范围 {self.token}】\n改动：添加筛选\n保留：原列表\n验收：筛选后只见命中项"
        if stamp:
            title += "\nScope ID: " + stamp
        call = uuid.uuid4().hex
        def event(**payload):
            with self.log.open("a", encoding="utf8") as stream:
                print(json.dumps(dict(type="response_item", payload=payload)), file=stream)
        q = dict(title=title, options=[option, "调整范围，先别改"])
        event(type="function_call", name="request_user_input_async", call_id=call,
              arguments=json.dumps(dict(questions=[q])))
        if answer:
            row = dict(questionItemId=json.dumps(["request_user_input_async", call, 0]), question=title, answer=answer)
            text = "<send_user_message_question_reply>" + json.dumps([row]) + "</send_user_message_question_reply>"
            event(type="message", role="user", content=[dict(type="input_text", text=text)])
            self.prompt(text)
        return title

    def test_small_scope(self):
        command = f'python -B "{GATE}" assess {self.token} copy local reversible clear none'
        if self.denied(command):
            self.fail("low-risk classification blocked before the edit")
        self.assertTrue(self.denied(command + "; echo more"))
        self.assertTrue(self.denied(command.replace(str(GATE), "other.py")))
        self.assertTrue(self.denied())
        self.assertEqual(self.assess(), "small")
        self.assertFalse(self.denied())
        self.assertIn("SHELL_STARTED_WITH_SMALL_SCOPE", self.cli(SCRIPTS / "shell_scope_probe.py"))
        self.cli(SCRIPTS / "desktop/activity.py", "mark", "implement")
        self.cli(SCRIPTS / "scope_shell.py", "--", sys.executable, "-c", "open('effect', 'w').close()")
        self.assertTrue((self.root / "effect").exists())
        old = self.token
        self.prompt("现在到哪一步了？")
        self.assertEqual(old, self.token)
        self.assertFalse(self.denied())
        self.prompt("再改权限")
        self.assertTrue(self.denied())
        self.cli(GATE, "assess", old, "copy", "local", "reversible", "clear", "none", ok=False)
        self.assertEqual(self.assess("fix local reversible clear permissions"), "large")
        self.assertTrue(self.denied())
        self.assess(ok=False)
        self.prompt("改一个局部样式")
        self.assertEqual(self.assess("style local reversible clear none"), "small")
        self.cli(SCRIPTS / "desktop/activity.py", "mark", "complete")
        self.assertTrue(self.denied())
        print("Small change ran without a card; permission change blocked; prior scope expired")

    def test_reclassification_and_decline_revoke_small(self):
        self.assertEqual(self.assess(), "small")
        self.assertEqual(self.assess("copy local reversible clear data"), "large")
        self.assertTrue(self.denied())
        self.assess(ok=False)
        self.prompt("修复局部显示")
        self.assertEqual(self.assess(), "small")
        self.card("调整范围，先别改")
        self.assertTrue(self.denied())
        self.assess(ok=False)
        self.prompt("高风险任务")
        self.card("确认实施", option="确认实施")
        self.assertFalse(self.denied())
        self.prompt("现在到哪一步了？另外迁移数据")
        self.assertTrue(self.denied())

    def test_boundaries(self):
        for item, level in [("fix local reversible clear none","small"),
                            ("refactor local reversible clear none","small"),
                            ("feature local reversible clear none","medium"),
                            ("change cross reversible clear none","medium"),
                            ("copy local reversible unclear none","medium"),
                            ("copy local unknown clear none","medium"),
                            ("fix many reversible clear none","large"),
                            ("fix core reversible clear none","large"),
                            ("copy local irreversible clear none","large"),
                            ("style local reversible clear data","large"),
                            ("fix local reversible clear api","large"),
                            ("copy local reversible clear external","large"),
                            ("copy local reversible clear unknown","medium")]:
            with self.subTest(item=item):
                self.prompt("新任务")
                self.assertEqual(self.assess(item), level)
                self.assertEqual(self.denied(), level != "small")
        self.prompt("新任务")
        self.assess("copy local reversible clear bogus", ok=False)
        self.assertTrue(self.denied())

    def test_final_card(self):
        for response in (None, "确认", "同意方案", "调整范围，先别改"):
            self.prompt("确认最终方案")
            self.card(response)
            self.assertTrue(self.denied())
            self.assess(ok=False)
        self.prompt("修改一个筛选条件")
        self.assertEqual(self.assess("feature local reversible clear none"), "medium")
        self.card(FINAL)
        self.assertFalse(self.denied())
        self.cli(SCRIPTS / "desktop/activity.py", "mark", "implement")
        self.cli(SCRIPTS / "chat_switch.py", "new-scope")
        self.assertTrue(self.denied())

    def test_preview_honors_assessment(self):
        row = dict(id="list", expect="One result", basis="Filter list", command=["python", "test.py"])
        data = dict(type="change", work_item="filter", change=["list"], features=["filter"],
                    decisions=[dict(file="request.md", quote="filter", decision="filter", covers=["list"])],
                    scope_note="New filter")
        def preview(size, ok):
            body = dict(data) if size is None else dict(data, size=size)
            payload = json.dumps(dict(receipt=body, scenarios=[row]))
            return self.cli(GATE, "preview", self.token, payload, ok=ok)

        for assessment, expected, other in [("fix core reversible clear none", "large", "medium"),
                                            ("feature local reversible clear none", "medium", "large")]:
            self.prompt("核对当前范围")
            self.assertEqual(self.assess(assessment), expected)
            self.assertIn("size", preview(other, False))
            self.assertIn("size", preview(None, False))
            self.assertIn("Scope ID:", preview(expected, True))
            self.assertTrue(self.denied())

    def test_plan_and_implementation_share_reply(self):
        self.cli(SCRIPTS / "init.py", self.root)
        file = "docs/exec-plans/changes/filter.json"
        source = "brief.md"
        decision = dict(file=source, quote="添加筛选", decision="增加筛选", covers=["filter"])
        case = dict(id="filter", kind="change", basis="用户要求筛选", expect="筛选后只见命中项",
                    test="check.py", command=["python", "check.py"])
        data = dict(type="change", work_item="添加筛选", features=["filter"], change=["filter"],
                    decisions=[decision], scope_note="原列表不变", implementer="Developer")
        payload = json.dumps(dict(receipt=data, scenarios=[case]), ensure_ascii=False, separators=(",", ":"))
        cmd = f"""python -B "{GATE}" preview {self.token} '{payload}'"""
        self.assertFalse(self.denied(cmd))
        self.assertTrue(self.denied(cmd + "; echo more"))
        self.assertTrue(self.denied(cmd.replace("添加筛选", "a' ; bad ; 'a")))
        preview = self.cli(GATE, "preview", self.token, payload)
        stamp = re.search("Scope ID: ([0-9a-f]{16})", preview)[1]
        self.assertFalse((self.root / file).exists())
        self.assertTrue(self.denied())
        self.card(FINAL, "0"*16)
        self.assertTrue(self.denied())
        title = self.card(FINAL, stamp)
        self.assertFalse(self.denied())
        (self.root / file).parent.mkdir(parents=True, exist_ok=True)
        spec = self.root / "docs/product-specs/filter.md"
        spec.write_text("~~~harness-acceptance\n"+json.dumps([case])+"\n~~~\n", encoding="utf8")
        (self.root / source).write_text("添加筛选\n"+title+"\n"+FINAL+"\n", encoding="utf8")
        data.update(confirmation=dict(file=source, quote=FINAL, reference="fixture reply", by="Owner"),
                    reviews=dict(plan=dict(by="Review", reference="plan", scope=stamp, verdict="pass",
                                           observed="Verified result and preserved list")))
        (self.root / file).write_text(json.dumps(data), encoding="utf8")
        args = ("tools/check_delivery.py", "plan", file)
        self.assertIn("Confirmed:", self.cli(*args))
        spec.write_text(spec.read_text(encoding="utf8").replace("check.py","other.py"), encoding="utf8")
        self.assertIn("current scope", self.cli(*args, ok=False))
        print("One native Grill Me reply unlocked the matching scope and plan; changed check rejected")


if __name__ == "__main__":
    unittest.main()
