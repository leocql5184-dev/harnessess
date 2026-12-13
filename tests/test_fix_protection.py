"""Public CLI tests in disposable chats/projects, never a live approval or real user file."""
import json
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/"skills/harnessess"
SCRIPTS=SKILL/"scripts"


class FixProtection(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.p=Path(t.name).resolve()
        self.chat=str(uuid.uuid4())
        self.env=dict(os.environ,HOME=str(self.p),USERPROFILE=str(self.p),CODEX_HOME=str(self.p/".codex"),
                      CODEX_THREAD_ID=self.chat,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
        for k in ("GITHUB_ACTIONS","GITHUB_WORKFLOW_REF","GITHUB_RUN_ID","GITHUB_SHA"):
            self.env.pop(k,None)

    def cli(self,*args,data=None):
        return subprocess.run([sys.executable,"-B","-X","utf8",*map(str,args)],cwd=self.p,env=self.env,
                              input=json.dumps(data) if data else None,capture_output=True,encoding="utf8")

    def test_scope(self):
        if not (SCRIPTS/"chat_switch.py").is_file():
            self.fail("implementation ran without a native scope answer")
        db=self.p/".codex/state_5.sqlite"; db.parent.mkdir()
        transcript=self.p/"chat.jsonl"; transcript.touch()
        with closing(sqlite3.connect(db)) as c, c:
            c.execute("create table threads(id,cwd,rollout_path)")
            c.execute("insert into threads values(?,?,?)",(self.chat,str(self.p),str(transcript)))
        def event(kind,**kw):
            p=self.cli(SCRIPTS/"chat_switch.py",data=dict(hook_event_name=kind,session_id=self.chat,cwd=str(self.p),**kw))
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout).get("hookSpecificOutput",{})
        def prompt(text):return event("UserPromptSubmit",prompt=text).get("additionalContext","")
        def patch():return event("PreToolUse",tool_name="apply_patch").get("permissionDecision")
        def shell(cmd):return event("PreToolUse",tool_name="Bash",tool_input={"command":cmd}).get("permissionDecision")
        def enter(stage="mark"):
            args=["implement"] if stage=="mark" else ["implement","--",sys.executable,"-c","open('effect','w').close()"]
            return self.cli(SCRIPTS/"desktop/activity.py",stage,*args)
        def append(**payload):
            with transcript.open("a",encoding="utf8") as f:
                f.write(json.dumps(dict(type="response_item",payload=payload))+"\n")
        def native(context,call,answer=None):
            title=context[context.index("【harnessess 范围 "):].split("】")[0]+"】\n改动：修复重复保存\n保留：合法重复订单\n验收：核对实际行数"
            q=dict(title=title,options=["确认实施","调整范围，先别改"])
            append(type="function_call",name="request_user_input_async",call_id=call,arguments=json.dumps({"questions":[q]}))
            def reply(choice,role="user",cid=call):
                msg=dict(questionItemId=json.dumps(["request_user_input_async",cid,0]),question=title,answer=choice)
                text="<send_user_message_question_reply>\n"+json.dumps([msg])+"\n</send_user_message_question_reply>"
                append(type="message",role=role,content=[dict(type="input_text",text=text)])
            if answer:reply(answer)
            return reply
        context=prompt("/h 修 bug")
        denied=enter("run")
        print("run implement before reply: exit",denied.returncode,"file exists:",(self.p/"effect").exists(),denied.stderr.strip(),flush=True)
        if denied.returncode==0:self.fail("implementation ran without a native scope answer")
        self.assertFalse((self.p/"effect").exists())
        self.assertEqual(patch(),"deny")
        self.assertIsNone(shell("git status --short"))
        self.assertEqual(shell("Set-Content effect yes"),"deny")
        self.assertEqual(shell("Get-Content README.md > effect"),"deny")
        reply=native(context,"call_first")
        reply("确认实施","assistant"); reply("确认实施",cid="unrelated")
        self.assertNotEqual(enter().returncode,0)
        reply("调整范围，先别改");self.assertEqual(patch(),"deny")
        reply("确认实施"); self.assertEqual(patch(),"deny")
        new=prompt("调整验收范围");self.assertNotEqual(new,context)
        reply("确认实施");self.assertEqual(patch(),"deny")
        stale=native(new,"call_superseded")
        current=native(new,"call_second")
        stale("确认实施"); self.assertEqual(patch(),"deny")
        current("确认实施")
        self.assertIsNone(patch());self.assertEqual(enter("run").returncode,0)
        self.assertTrue((self.p/"effect").exists())
        self.assertEqual(prompt("还要多久？"),new);self.assertIsNone(patch())
        print("run implement after reply: exit 0; file exists:",(self.p/"effect").exists(),flush=True)
        self.assertIsNone(shell("Set-Content effect yes"))
        first=self.chat; self.chat=str(uuid.uuid4())
        other=prompt("/h"); self.assertNotEqual(other,new); self.assertEqual(patch(),"deny"); self.chat=first
        prompt("新增一个按钮");self.assertEqual(patch(),"deny")
        prompt("/he");self.assertIsNone(patch())
        print("Missing card, unanswered, declined, wrong or old reply: blocked; matched reply: edit ran; new task: blocked.")

    def test_coverage(self):
        t=self.p/"tools"
        self.assertEqual(self.cli(SCRIPTS/"init.py",self.p,"--github-ci").returncode,0)
        script=self.p/"save_test.py"; script.write_text("from app import saved\nassert saved()==1, 'duplicate save'\nprint('one row')")
        app=self.p/"app.py";app.write_text("def saved(): return 1\n")
        spec=self.p/"docs/product-specs/save.md"
        robot=dict(id="save-once",kind="change",basis="retry saves twice",expect="one row",test=script.name,
                   command=["python",script.name],old_failure="duplicate save")
        manual=dict(id="appearance",kind="change",basis="label alignment",expect="label fits",
                    manual="Inspect the label on the physical terminal",gap="No physical terminal in CI")
        def specs(rows):spec.write_text("~~~harness-acceptance\n"+json.dumps(rows)+"\n~~~",encoding="utf8")
        specs([robot,manual]); receipts=self.p/"docs/exec-plans/changes";receipts.mkdir(exist_ok=True)
        receipt=receipts/"save.json";receipt.write_text(json.dumps(dict(type="bugfix",work_item="save twice",change=["save-once"],evidence={"save-once":{"surface":"cli"}})))
        (receipts/"appearance.json").write_text(json.dumps(dict(type="bugfix",work_item="label",change=["appearance"])))
        (t/"harness-suite.json").write_text(json.dumps(dict(stage="active",commands=[["python",script.name]],require_entry=False)))
        def suite():
            r=self.cli(t/"verify_behavior.py","run");return r.returncode,r.stdout+r.stderr
        code,out=suite()
        self.assertEqual(code,0,out)
        if "BUGFIX save-once" not in out:self.fail("bugfix protection is absent from the regular suite")
        self.assertIn("本地套件已通过",out);self.assertIn("仅人工验收",out);self.assertIn(manual["gap"],out)
        cache=self.p/".harnessess/regression/last-run.json"
        self.assertEqual(json.loads(cache.read_text(encoding="utf8"))["scenarios"]["docs/exec-plans/changes/save.json"]["save-once"]["status"],"local")
        status=self.cli(t/"check_delivery.py","status","docs/exec-plans/changes/save.json")
        self.assertIn("本地套件已通过",status.stdout,status.stderr)
        def git(*args):
            return subprocess.check_output(["git","-C",str(self.p),*args],text=True).strip()
        def commit(message):
            git("add",".");git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-qm",message)
        git("init","-q");git("config","core.autocrlf","false")
        app.write_text("def saved(): return 2\n"); commit("duplicate save")
        broken=git("rev-parse","HEAD")
        data=json.loads(receipt.read_text()); data["base"]=broken; receipt.write_text(json.dumps(data))
        app.write_text("def saved(): return 1\n")
        (receipts/"independent.json").write_text(json.dumps(dict(type="bugfix",work_item="different case without a baseline",change=["save-once"])))
        commit("fix duplicate save")
        sha=git("rev-parse","HEAD")
        wf=next((self.p/".github/workflows").glob("*.yml")).name
        self.env.update(GITHUB_ACTIONS="true",GITHUB_RUN_ID="17",GITHUB_SHA=sha,GITHUB_WORKFLOW_REF=f"fixture/repo/.github/workflows/{wf}@refs/heads/main")
        code,out=suite();self.assertEqual(code,0,out);self.assertIn("已接入自动回归",out)
        self.assertIn("旧版故障回放待核实",out)
        verification=self.cli(t/"check_delivery.py","verify","docs/exec-plans/changes/save.json","--base",broken)
        self.assertEqual(verification.returncode,0,verification.stderr+verification.stdout)
        code,out=suite();self.assertEqual(code,0,out);self.assertIn("已接入自动回归",out)
        app.write_text("def saved(): return 2\n")
        code,out=suite();self.assertNotEqual(code,0);self.assertIn("duplicate save",out);self.assertFalse(cache.exists())
        print("Reintroduced bug: exit",code,next(line for line in out.splitlines() if line.startswith("AssertionError:")),flush=True)
        app.write_text("def saved(): return 1\n")
        specs([manual]);code,out=suite();self.assertNotEqual(code,0);self.assertIn("保护缺失",out)
        print("Unlinked scenario: exit",code,next(line for line in out.splitlines() if "保护缺失" in line),flush=True)
        (t/"harness-suite.json").write_text(json.dumps(dict(stage="planning",reason="planning",commands=[])))
        code,out=suite();self.assertNotEqual(code,0);self.assertIn("保护缺失",out)
        specs([robot,manual]); receipt.unlink()  # A different fix still references this very same test.
        review=self.cli(t/"verify_behavior.py","review","--base",sha)
        self.assertNotEqual(review.returncode,0); self.assertIn("Protection withdrawn: bugfix save-once",review.stdout)
        print("Regular suite caught reintroduced duplicate save; manual gap stayed separate; removing the registered case blocked the suite.")


if __name__=="__main__":
    if len(sys.argv)==2 and sys.argv[1] in ("scope","coverage"):
        sys.argv[1]="FixProtection.test_"+sys.argv[1]
    unittest.main()
