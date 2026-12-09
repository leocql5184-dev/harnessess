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
        self.save("docs/exec-plans/changes/other.json", {"type":"change","work_item":"unrelated","preserve":["other"]})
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
        self.tool(verify,"activate")
        self.assertEqual(archive.read_bytes(),previous)
        from test_release_evidence import ReleaseEvidenceTest
        product = ReleaseEvidenceTest()
        product.root = self.root
        product.install_download()
        self.tool(verify, "activate")
        active = page.read_text(encoding="utf-8")
        self.assertIn("export = true", active)
        self.assertIn("terminal.svg", active)
        self.assertNotIn("future = true", active)
        self.assertEqual(archive.read_bytes(), previous)
        product.capture("a"*40, "bundle")
        digest = product.read("bundle/bundle.json")["features"]["export"]["digest"]
        product.event("a"*40, {"export":{"digest":digest,"by":"fixture reviewer","observed":"GET /download served the requested report"}})
        product.promote("bundle")
        self.assertEqual(page.read_text(encoding="utf-8"), active)
        previous = archive.read_bytes()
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
        self.assertNotIn("export = true", page.read_text(encoding="utf-8"))
        self.assertEqual(archive.read_bytes(), previous)
        print("activate → export = true，附 terminal.svg；未启用的 future 没有进入表格")
        print("意外关掉 export → 文档 CI", failed.returncode)
        print("退役后重新生成 → export 已移除，部署记录字节比对一致")
        print("Verified workflow-activation")


def render_evidence(destination):
    """Render only after all four public-entry regressions have passed in child processes."""
    from html import escape
    import textwrap
    cases = [("公开承诺是否登记", "test_public_claim"), ("HTTP 请求是否抵达真实路由", "test_http_entry"),
             ("无标签业务修复是否被拦截", "test_unmarked_fix"), ("激活清单与部署记录是否独立", "test_activation")]
    lines = []
    for title, case in cases:
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, "WorkflowActivationTest."+case],
                                capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise SystemExit(result.stderr + result.stdout)
        lines.append((title, "#8be2b5", 21))
        for line in result.stdout.splitlines():
            for fragment in textwrap.wrap(line, 95):
                lines.append((fragment, "#e0e8f1", 16))
        lines.append(("", "", 16))
    height = 84 + len(lines)*30
    content = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="{height}" viewBox="0 0 1080 {height}">',
               '<rect width="100%" height="100%" fill="#132132"/>',
               '<g font-family="Segoe UI, Microsoft YaHei, Noto Sans CJK SC, sans-serif">',
               '<text x="32" y="41" fill="white" font-size="25">harnessess · 四项工作流回归实录</text>']
    for y, (line,color,size) in enumerate(lines):
        if line:
            content.append(f'<text x="32" y="{88+y*30}" font-size="{size}" fill="{color}">{escape(line)}</text>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(content+["</g></svg>", ""]), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--visual":
        render_evidence(Path(sys.argv[2]))
    else:
        unittest.main()
