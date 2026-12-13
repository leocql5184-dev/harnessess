"""Black-box regressions for the four gaps found during the workflow audit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"


class WorkflowActivationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.call(sys.executable, "-B", SKILL / "scripts/init.py", self.root)

    def call(self, *args, ok=True):
        result = subprocess.run(args, cwd=self.root, capture_output=True, encoding="utf-8", errors="replace")
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result

    def tool(self, file, *args, ok=True):
        return self.call(sys.executable, "-B", "-X", "utf8", "tools/"+file+".py", *args, ok=ok)

    def save(self, filename, value):
        (self.root / filename).parent.mkdir(parents=True, exist_ok=True)
        (self.root / filename).write_text(json.dumps(value), encoding="utf-8")

    def test_public_claim(self):
        page = self.root / "README.md"
        page.write_text("每日摘要已上线，所有用户均可在首页订阅。\n", encoding="utf-8")
        def scan():
            return self.tool("scan_docs","--repo-root",".","--ci",ok=False)
        result = scan()
        if result.returncode == 0:
            self.fail("legacy gap: public-claim-coverage")
        self.assertIn("README.md",result.stdout)
        page.write_text("## 已上线：每日摘要\n", encoding="utf-8")
        self.assertNotEqual(scan().returncode, 0)
        page.write_text("# Guide\n",encoding="utf-8")
        self.assertEqual(scan().returncode,0)
        from test_release_evidence import ReleaseEvidenceTest
        product = ReleaseEvidenceTest()
        product.root = self.root
        product.install_download()
        page.write_text("报表下载已上线。\n", encoding="utf-8")
        import hashlib
        digest = hashlib.sha256("报表下载已上线。".encode()).hexdigest()
        self.save("tools/public-claims.json", {"README.md":{digest:["export"]}})
        self.tool("verify_behavior", "activate")
        self.assertEqual(scan().returncode, 0)
        page.write_text("报表下载已上线。\n\n订阅每日摘要。\n", encoding="utf-8")
        self.assertNotEqual(scan().returncode, 0)
        print(f"未登记的 README 承诺 → 文档 CI {result.returncode}")
        print("关联 export 并运行 activate → 文档 CI 0")
        print("在同一页追加另一项承诺 → 文档 CI", scan().returncode)
        print("Verified public-claim-coverage")

    def test_http_entry(self):
        from test_release_evidence import ReleaseEvidenceTest
        sample = ReleaseEvidenceTest()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        sample.install_download()
        catalog = sample.read("tools/feature-catalog.json")
        good = catalog["export"].copy()
        catalog["export"].pop("http", None)
        sample.save("tools/feature-catalog.json",catalog)
        p = subprocess.run([sys.executable,"-B","-X","utf8","tools/verify_behavior.py","capture","--version","v",
                            "--target","local","--out","candidate"],cwd=sample.root,capture_output=True,encoding="utf-8")
        if p.returncode == 0:
            self.fail("legacy gap: observed-entry")
        self.assertIn("HTTP",p.stderr)
        catalog["export"]["entry"] = "HTTP GET /download"
        sample.save("tools/feature-catalog.json", catalog)
        self.assertIn("HTTP", sample.capture("v", "prefixed", code=1))
        sample.save("tools/feature-catalog.json", {"export":good, "future":catalog["future"]})
        sample.capture("v", "working")
        bundle = sample.read("working/bundle.json")
        sha = bundle["features"]["export"]["digest"]
        trace = sample.read(f"working/export/{sha}/record.json")["states"]
        self.assertIn("HTTP 200 download delivered", trace["on"][-1]["result"])
        self.assertIn("HTTP 409 download refused", trace["off"][-1]["result"])
        for incorrect in ("GET /wrong", "POST /download"):
            sample.save("tools/feature-catalog.json", {"export":dict(good, entry=incorrect), "future":catalog["future"]})
            self.assertIn(incorrect, sample.capture("v", "invalid", code=1))
        print("内部函数成功，缺 HTTP 实测配置 → capture", p.returncode)
        for state in ("on","off"):
            step = trace[state][-1]
            print(f"gate {state} | {step['action']} → {step['result']}")
        print("错误路径、错误方法均被验收拒绝")
        print("Verified observed-entry")

    def test_summary_evidence(self):
        from test_release_evidence import ReleaseEvidenceTest
        product = ReleaseEvidenceTest()
        product.root = self.root
        product.install_download()
        script = self.root / "probe.py"
        with script.open("a", encoding="utf-8") as stream:
            stream.write("(out/'summary.svg').write_text('<svg><text>Verified</text></svg>')\n")
        result = self.tool("verify_behavior","capture","--version","demo","--target","trial","--out","summary",ok=False)
        if not result.returncode:
            self.fail("legacy gap: a text summary passed as delivery evidence")
        self.assertIn("undeclared evidence", result.stderr)
        self.assertFalse((self.root / "summary/bundle.json").exists())
        script.write_text(script.read_text(encoding="utf-8").split("(out/'summary.svg')")[0], encoding="utf-8")
        self.tool("verify_behavior","capture","--version","demo","--target","trial","--out","real")
        item = product.read("real/bundle.json")["features"]["export"]["digest"]
        for state, status, body in (("on",200,"download delivered"),("off",409,"download refused")):
            filename = state + "-http-exchange.json"
            path = self.root / "real/export" / item / filename
            exchange = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((exchange["method"],exchange["path"],exchange["status"],exchange["body_text"]),
                             ("GET","/download",status,body))
            if hasattr(self, "evidence_folder"):
                (self.evidence_folder/filename).write_bytes(path.read_bytes())
        print("Verified original acceptance evidence")

    def test_unmarked_fix(self):
        def git(*args):
            return self.call("git","-c","user.name=QA","-c","user.email=qa@example.invalid",*args).stdout.strip()
        git("init","-q")
        code=self.root/"sum.py"
        code.write_text("def total(items): return sum(items)+1\n")
        git("add","."); git("commit","-qm","baseline")
        base=git("rev-parse","HEAD")
        (self.root/"README.md").write_text("# Notes\n")
        git("add",".");git("commit","-qm","notes")
        self.tool("check_delivery","ci","--base",base)
        code.write_text("def total(items): return sum(items)\n")
        git("add",".");git("commit","-qm","Adjust total")
        p=self.tool("check_delivery","ci","--base",base,ok=False)
        if p.returncode == 0:
            self.fail("legacy gap: unmarked-fix")
        self.assertIn("delivery record",p.stderr)
        spec = {"id":"other", "kind":"preserve", "basis":"existing contract","expect":"other is OK",
                "test":"test_other.py","command":["python","test_other.py"],"entry":{"via":"Run other","output_line":"Other OK"}}
        (self.root/"docs/product-specs/other.md").write_text("~~~harness-acceptance\n"+json.dumps([spec])+"\n~~~\n", encoding="utf-8")
        (self.root/"test_other.py").write_text("print('Other OK')\n", encoding="utf-8")
        self.save("docs/exec-plans/changes/other.json", {"type":"change","work_item":"unrelated","preserve":["other"],
                                                         "evidence":{"other":{"surface":"cli"}}})
        unrelated = self.tool("check_delivery","ci","--base",base,ok=False)
        self.assertNotEqual(unrelated.returncode, 0)
        self.assertIn("preserve-only", unrelated.stderr)
        print("仅有文档变化 → 交付 CI 0")
        print("无标签提交 Adjust total，未附修复记录 →", p.stderr.strip())
        print("附无关的 preserve-only 记录 → 交付 CI", unrelated.returncode)
        print("Verified unmarked-fix")

    def test_pure_refactor_previews_before_confirmation(self):
        (self.root/"value.py").write_text("def value(): return 42\n", encoding="utf-8")
        (self.root/"test_value.py").write_text("from value import value\nassert value() == 42\nprint('Value is 42')\n", encoding="utf-8")
        fact = "The public value remains 42."
        spec = {"id":"stable-value", "kind":"preserve", "basis":fact, "expect":fact,
                "test":"test_value.py", "command":["python","test_value.py"],
                "entry":{"via":"Import value", "output_line":"Value is 42"}}
        source = "docs/product-specs/value.md"
        (self.root/source).write_text(fact+"\n~~~harness-acceptance\n"+json.dumps([spec])+"\n~~~\n", encoding="utf-8")
        path = "docs/exec-plans/changes/value.json"
        record = {"type":"change","work_item":"Refactor computation","preserve":["stable-value"],
                  "scope_note":"Only the internal implementation changes.", "decisions":[
                      {"file":source,"quote":fact,"decision":"Keep the public result", "covers":["stable-value"]}]}
        self.save(path, record)
        result = self.tool("check_delivery","preview",path)
        stamp = next(line.split()[-1] for line in result.stdout.splitlines() if line.startswith("Scope ID: "))
        missing = self.tool("check_delivery","plan",path,ok=False)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("missing explicit human confirmation", missing.stderr)
        approval = "Approve "+stamp
        with (self.root/source).open("a",encoding="utf-8") as stream:
            stream.write(approval+"\n")
        record["confirmation"] = {"file":source,"quote":approval,"by":"fixture owner","reference":"fixture decision"}
        self.save(path,record)
        self.tool("check_delivery","plan",path)

    def test_activation(self):
        verify="verify_behavior"
        page=self.root/"docs/FEATURES.md"
        if "当前工作流已激活功能清单" not in page.read_text(encoding="utf-8"):
            self.fail("legacy gap: workflow-activation")
        archive=self.root/"docs/DEPLOYED_FEATURES.md"
        previous=archive.read_bytes()
        snapshots = []
        def readback(action):
            if hasattr(self, "evidence_folder"):
                snapshots.append(dict(action=action, active=page.read_text(encoding="utf-8"),
                                      deployment=archive.read_text(encoding="utf-8")))
        readback("Before activation")
        self.tool(verify,"activate")
        self.assertEqual(archive.read_bytes(),previous)
        from test_release_evidence import ReleaseEvidenceTest
        product = ReleaseEvidenceTest()
        product.root = self.root
        product.install_download()
        self.tool(verify, "activate")
        active = page.read_text(encoding="utf-8")
        readback("After activating export")
        self.assertIn("export = true", active)
        self.assertIn("on-http-exchange.json", active)
        self.assertNotIn("future = true", active)
        self.assertEqual(archive.read_bytes(), previous)
        product.capture("a"*40, "bundle")
        digest = product.read("bundle/bundle.json")["features"]["export"]["digest"]
        product.event("a"*40, {"export":{"digest":digest,"by":"fixture reviewer","observed":"GET /download served the requested report"}})
        product.promote("bundle")
        self.assertEqual(page.read_text(encoding="utf-8"), active)
        previous = archive.read_bytes()
        readback("After publishing the fixture deployment")
        self.assertIn(b"export = true", previous)
        self.save("config/feature-gates.json", {"export":False, "future":False})
        failed = self.tool("scan_docs", "--repo-root", ".", "--ci", ok=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("released gate is off", failed.stdout)
        catalog = product.read("tools/feature-catalog.json")
        catalog["export"]["state"] = "retired"
        self.save("tools/feature-catalog.json", catalog)
        self.save("config/feature-gates.json", {"future":False})
        self.tool(verify, "activate")
        self.tool("scan_docs", "--repo-root", ".", "--ci")
        readback("After retiring export")
        if snapshots:
            (self.evidence_folder/"activation-readbacks.json").write_text(
                json.dumps(snapshots, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.assertNotIn("export = true", page.read_text(encoding="utf-8"))
        self.assertEqual(archive.read_bytes(), previous)
        print("activate → export = true，附 on-http-exchange.json；未启用的 future 没有进入表格")
        print("意外关掉 export → 文档 CI", failed.returncode)
        print("退役后重新生成 → export 已移除，部署记录字节比对一致")
        print("Verified workflow-activation")


def capture_sessions(destination):
    """Retain actual argv, streams and exit for programs executed in each isolated trial."""
    destination.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(SKILL / "assets/project/tools"))
    from evidence_contract import portable
    original = subprocess.run
    for case in ("test_public_claim", "test_http_entry", "test_unmarked_fix", "test_activation", "test_summary_evidence"):
        records = []
        def observed_run(*args, **kwargs):
            result = original(*args, **kwargs)
            if kwargs.get("capture_output"):
                records.append(dict(argv=list(map(str, result.args)), cwd=str(kwargs.get("cwd", ".")),
                                    exit=result.returncode, stdout=result.stdout, stderr=result.stderr))
            return result
        subprocess.run = observed_run
        try:
            test = WorkflowActivationTest(case)
            test.evidence_folder = destination
            result = unittest.TextTestRunner(verbosity=1).run(test)
            if not result.wasSuccessful():
                raise SystemExit(1)
        finally:
            subprocess.run = original
        (destination / (case + ".json")).write_text(json.dumps(portable(records), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--evidence":
        capture_sessions(Path(sys.argv[2]))
    else:
        unittest.main()
