"""Exercise the installed project CLI in a disposable project. No real project is cleaned."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"
SCAN = "tools/scan_docs.py"
VERIFY = "tools/verify_behavior.py"


class RetentionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name).resolve()
        self.call(SKILL / "scripts/init.py", self.p)

    def call(self, *args, check=True):
        r = subprocess.run([sys.executable, "-B", *map(str,args)], cwd=self.p,
                           env=dict(os.environ, PYTHONUTF8="1"), capture_output=True, encoding="utf8")
        if check:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def write(self, path, data):
        (self.p/path).write_text(json.dumps(data),encoding="utf8")

    def read(self,path):
        return json.loads((self.p/path).read_text(encoding="utf8"))

    def ui(self):
        self.row = dict(name="Badge", state="released", surface="ui", interaction="single-step",
                        probe="probe.py", on="Badge is green", off="Badge is grey", entry="Toggle badge", method="Observe the changed badge color")
        self.write("tools/feature-catalog.json",{"badge":self.row})
        self.write("config/feature-gates.json",{"badge":True})
        (self.p/"probe.py").write_text("""import json, os
from pathlib import Path
from PIL import Image
p=Path(os.environ['HARNESS_EVIDENCE_DIR'])
on=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())['badge']
result='Badge is green' if on else 'Badge is grey'
Image.new('RGB',(42,36),(12,180,50) if on else (87,87,87)).save(p/'badge.png')
(p/'trace.json').write_text(json.dumps([dict(action='Observe badge',result=result)]))
(p/'proof.json').write_text(json.dumps([dict(kind='screenshot',file='badge.png',source='isolated test fixture',recorder='fixture raster capture',entry='Toggle badge',action='Observe badge color',observed=result)]))
print(result)
""",encoding="utf8")

    def capture(self, version="workflow", check=True):
        self.write("tools/feature-catalog.json",{"badge":self.row})
        return self.call(VERIFY,"capture","--feature","badge","--version",version,"--target","active","--out","bundle",check=check)

    def test_media(self):
        self.ui()
        r = self.capture(check=False)
        if r.returncode:
            self.fail("single-step screenshot policy is missing")
        self.assertIn("badge",self.read("bundle/bundle.json")["features"])
        probe=self.p/"probe.py"; orig=probe.read_text()
        probe.write_text(orig.replace("dict(action='Observe badge',result=result)", "dict(action='Open settings',result='Settings open'),dict(action='Confirm badge',result=result)"))
        self.assertIn("multiple user actions",self.capture(check=False).stderr)
        self.row["interaction"]="static"
        self.assertIn("multiple user actions",self.capture(check=False).stderr)
        probe.write_text(orig)
        for surface, interaction in (("ui","multi-step"),("ui-flow","single-step"),("ui","unknown")):
            self.row.update(surface=surface,interaction=interaction)
            result=self.capture(check=False)
            self.assertNotEqual(result.returncode,0)
            self.assertIn("requires a recording",result.stderr)
        self.check_delivery_media()
        print("single-step screenshots accepted; multi-step and unspecified journeys rejected without recording")

    def check_delivery_media(self):
        """Run the public receipt verifier against temporary, independently digest-bound image fixtures."""
        import hashlib
        from PIL import Image
        for phase,color in [("before","grey"),("after","green")]:
            Image.new("RGB",(20,20),color).save(self.p/(phase+".png"))
        scenario=dict(id="badge-result",kind="change",basis="Toggle the public control",expect="Green badge",
                      test="badge_test.py",command=["python","badge_test.py"],entry=dict(via="Toggle badge",output_line="Green badge"),
                      surface="ui",interaction="single-step")
        (self.p/"badge_test.py").write_text("print('Green badge')",encoding="utf8")
        def artifact(phase):
            name=phase+".png"
            sha=hashlib.sha256((self.p/name).read_bytes()).hexdigest()
            return dict(kind="screenshot",file=name,entry="Toggle badge",source="isolated receipt fixture",phase=phase,
                        recorder="fixture raster",action="Toggle badge",observed=phase+" badge appearance",sha256=sha,
                        review=dict(by="Fixture QA",digest=sha,observed=phase+" badge appearance matches fixture"))
        before,after=artifact("before"),artifact("after")
        j=dict(type="change",work_item="Verify badge",change=["badge-result"],implementer="Fixture developer",
               acceptance_artifacts={"badge-result":[after]},baseline_gap="New temporary fixture has no prior version")
        def verify():
            self.write("docs/exec-plans/changes/badge.json",j)
            (self.p/"docs/product-specs/receipt.md").write_text("~~~harness-acceptance\n"+json.dumps([scenario])+"\n~~~\n",encoding="utf8")
            return self.call("tools/check_delivery.py","verify","docs/exec-plans/changes/badge.json",check=False)
        (self.p/"docs/exec-plans/changes").mkdir(parents=True,exist_ok=True)
        run=verify()
        self.assertEqual(run.returncode,0,run.stderr)
        scenario["comparison"]=True
        self.assertIn("distinct before and after",verify().stderr)
        j["acceptance_artifacts"]["badge-result"]=[before,after]
        run=verify()
        self.assertEqual(run.returncode,0,run.stderr)
        j["acceptance_artifacts"]["badge-result"]=[dict(before,entry="Another feature"),after]
        self.assertNotEqual(verify().returncode,0)
        j["acceptance_artifacts"]["badge-result"]=[dict(after,phase="before",file="copy.png"),after]
        (self.p/"copy.png").write_bytes((self.p/"after.png").read_bytes())
        self.assertIn("distinct before and after",verify().stderr)
        j["acceptance_artifacts"]["badge-result"]=[before,after]
        scenario.pop("comparison")
        scenario["interaction"]="multi-step"
        self.assertIn("requires a recording",verify().stderr)
        j["evidence"]={"badge-result":{"interaction":"single-step"}}
        self.assertIn("conflicts with the registered",verify().stderr)
        # Legacy attachments may combine a flow recording with a still image.
        j.pop("evidence")
        scenario["surface"]="ui-flow"
        frame_a, frame_b = (Image.open(self.p/name) for name in ("before.png","after.png"))
        with frame_a, frame_b:
            frame_a.save(self.p/"flow.gif", save_all=True, append_images=[frame_b], duration=200)
            frame_b.convert("RGB").save(self.p/"still.jpeg")
        def media(name,kind):
            sha=hashlib.sha256((self.p/name).read_bytes()).hexdigest()
            return dict(after,file=name,kind=kind,sha256=sha,review=dict(after["review"],digest=sha))
        still=media("still.jpeg","screenshot")
        j["acceptance_artifacts"]["badge-result"]=[still]
        self.assertIn("requires a recording",verify().stderr)
        j["acceptance_artifacts"]["badge-result"]=[media("flow.gif","recording"),before,still]
        run=verify()
        self.assertEqual(run.returncode,0,run.stderr)
        latest=next(line.partition(": ")[2] for line in run.stdout.splitlines() if line.startswith("Delivery evidence: "))
        report=Path(latest).read_text(encoding="utf8")
        for mime in ("image/gif","image/png","image/jpeg"):
            self.assertIn("data:"+mime+";",report)



    def scan(self,*args,standalone=False,check=True):
        program=ROOT/"skills/docs-review/scripts/scan_docs.py" if standalone else SCAN
        return self.call(program,"--repo-root",self.p,*args,check=check)

    def allocate(self,task,kind="log",standalone=False):
        result=self.scan("--allocate-work",task,kind,standalone=standalone,check=False)
        if result.returncode:
            self.fail("registered work allocation is missing")
        p=self.p/json.loads(result.stdout)["file"]
        p.write_text("test operation output",encoding="utf8")
        return p

    def test_cleanup(self):
        f=self.allocate("fixed","model-draft",standalone=True)
        self.scan("--finish-work","fixed")
        preview=json.loads(self.scan("--cleanup","preview").stdout)["files"]
        self.assertEqual([r["status"] for r in preview],["eligible"])
        self.assertTrue(f.exists())
        gates=self.read("tools/workflow-gates.json")
        self.write("tools/workflow-gates.json",dict(gates,**{"document-scan":False}))
        self.assertNotEqual(self.scan("--cleanup","apply",standalone=True,check=False).returncode,0)
        self.assertTrue(f.exists())
        self.write("tools/workflow-gates.json",gates)
        cleaned=json.loads(self.scan("--cleanup","apply",standalone=True).stdout)["files"]
        self.assertEqual([r["status"] for r in cleaned],["removed"])
        self.assertFalse(f.exists())
        self.assertEqual(json.loads(self.scan("--cleanup","apply").stdout)["files"],[])
        print("preview retained the sealed model draft; apply removed exactly one owned file; repeat removed none")

    def test_protection(self):
        note=self.p/"user.log"
        note.write_text("user fixture")
        if not (self.p/"tools/evidence_work.py").exists():
            self.scan("--cleanup","apply",check=False)
            self.assertTrue(note.exists())
            print("existing user file retained")
            return
        active=self.allocate("ongoing")
        linked=self.allocate("done","frame")
        changed=self.allocate("done")
        final=self.allocate("done","test-result")
        held=self.allocate("done","model-draft")
        archived=self.allocate("done","recording")
        self.scan("--finish-work","done")
        self.scan("--cleanup","preview")
        entity=linked.as_uri().replace(linked.name, f"%26%23{ord(linked.name[0])}%3B"+linked.name[1:])
        (self.p/"docs/FEATURES.md").write_text(f"[proof]({entity})")
        (self.p/"docs/exec-plans/active/open-issue.md").write_text(f"Reproduce with {held.name}")
        with zipfile.ZipFile(self.p/"docs/exec-plans/active/investigation.zip","w",zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("case.md",f"Reproduce with {archived.name}")
        (self.p/"receipt.json").write_text(json.dumps({"original":str(final)}),encoding="utf-16")
        changed.write_text("replaced output")
        (active.parent/"unregistered.log").write_text("not owned by the workflow")
        result=json.loads(self.scan("--cleanup","apply").stdout)["files"]
        self.assertCountEqual([r["status"] for r in result],["active","unverified",*(["referenced"]*4)])
        self.assertTrue(all(p.is_file() for p in (note,active,linked,changed,final,held,archived,active.parent/"unregistered.log")))
        another=self.allocate("finished")
        self.scan("--finish-work","finished")
        (self.p/"docs/exec-plans/active/opaque.zip").write_bytes(b"unreadable archive")
        self.assertNotIn("removed",[r["status"] for r in json.loads(self.scan("--cleanup","apply").stdout)["files"]])
        self.assertTrue(another.is_file())
        self.assertNotEqual(self.scan("--allocate-work","../escape","log",check=False).returncode,0)
        print("kept active, modified, referenced, unregistered and user files, including references added after preview")

    def test_model(self):
        self.ui()
        publisher=self.p/"tools/release_features.py"
        if not publisher.is_file() or "prior_model_review" not in publisher.read_text(encoding="utf8"):
            self.fail("review reuse at capture is missing")
        r=self.call(VERIFY,"activate",check=False)
        self.assertIn("awaiting evidence or model review",r.stderr)
        self.capture()
        req=self.read("bundle/bundle.json")["model_requests"]["badge"]
        review=dict(verdict="pass",digest=req["digest"],criterion=req["criterion"],model="fixture visual reviewer",
                    artifact=req["inspect"][0],observation="Grey off, green on",
                    inspected={n:"Badge area is grey" if n.startswith("off") else "Badge area is green" for n in req["inspect"]})
        self.write("review.json",{"badge":review})
        self.call(VERIFY,"activate","--model-reviews","review.json")
        self.capture()
        index=self.read("bundle/bundle.json")
        self.assertNotIn("badge",index.get("model_requests",{}))
        self.assertEqual(index["reused_model_reviews"]["badge"],review)
        self.capture("another-build")
        self.assertIn("badge",self.read("bundle/bundle.json")["model_requests"])
        self.row["model_check"]=dict(reason="Color needs human interpretation",criterion="Confirm new badge specification")
        self.capture()
        self.assertIn("badge",self.read("bundle/bundle.json")["model_requests"])
        self.row.pop("model_check")
        saved=self.read("tools/active-evidence.json")
        self.write("tools/active-evidence.json",{})
        self.write("tools/current-release.json",dict(status="failed",target="other",version="wrong",features=saved))
        from importlib.util import spec_from_file_location, module_from_spec
        sys.path.insert(0,str(self.p/"tools"))
        self.addCleanup(sys.path.pop,0)
        spec=spec_from_file_location("retention_publisher",publisher)
        lib=module_from_spec(spec); spec.loader.exec_module(lib)
        oldrecord=self.read("docs/evidence/features/badge/"+req["digest"]+"/record.json")
        self.assertIsNone(lib.prior_model_review(self.p,"badge",oldrecord,req["digest"],["python"]))
        self.write("tools/current-release.json",None)
        failed=json.loads(json.dumps(saved))
        failed["badge"]["model_review"]["verdict"]="fail"
        self.write("tools/active-evidence.json",failed)
        self.capture()
        self.assertIn("badge",self.read("bundle/bundle.json")["model_requests"])
        self.write("tools/active-evidence.json",saved)
        probe=self.p/"probe.py"
        original=probe.read_text()
        probe.write_text(original.replace("42,36","43,36"))
        self.capture()
        self.assertIn("badge",self.read("bundle/bundle.json")["model_requests"])
        probe.write_text(original)
        self.row["artifact_assertion"]="check_color.py"
        (self.p/"check_color.py").write_text("""import sys, hashlib, json
from PIL import Image
from pathlib import Path
state=sys.argv[2]
p=Path(sys.argv[3])/(state+'-capture-badge.png')
with Image.open(p) as im:
    assert im.getpixel((10,10))==((12,180,50) if state=='on' else (87,87,87))
print(json.dumps(dict(observed='Badge is green' if state=='on' else 'Badge is grey',files={p.name:hashlib.sha256(p.read_bytes()).hexdigest()})))
""")
        self.capture()
        self.assertNotIn("model_requests",self.read("bundle/bundle.json"))
        probe.write_text(original.replace("12,180,50","210,0,0"))
        self.assertIn("artifact assertion failed",self.capture(check=False).stderr)
        print("identical formal review reused; changes and failed reviews reopened; pixel assertion verified originals without a model")


if __name__ == "__main__":
    if len(sys.argv)==2 and sys.argv[1] in ("cleanup","model","media","protection"):
        sys.argv[1]="RetentionTest.test_"+sys.argv[1]
    unittest.main()
