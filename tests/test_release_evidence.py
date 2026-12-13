import hashlib
import json
import os
from pathlib import Path
import struct
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/harnessess"


class ReleaseEvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cli(SKILL / "scripts/init.py", self.root)
        # These scenarios exercise the supported deployment-receipt format, including its upgrade.
        archived = self.root / "docs/DEPLOYED_FEATURES.md"
        if archived.exists():
            (self.root/"docs/FEATURES.md").write_bytes(archived.read_bytes())
            archived.unlink()
            (self.root/"tools/active-evidence.json").unlink()

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=self.root,
                           env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"),
                           capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def save(self, path, obj):
        (self.root / path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def install_download(self):
        driver = self.root / "probe.py"
        (self.root / "api.py").write_text(
            "def download(enabled):\n    return 'download delivered' if enabled else 'download refused'\n", encoding="utf-8")
        driver.write_text("import json,os,sys\nfrom pathlib import Path\nfrom api import download\n"
                          "flags=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())\n"
                          "result=download(flags[sys.argv[1]])\n"
                          "print(result)\n"
                          "out=Path(os.environ['HARNESS_EVIDENCE_DIR'])\n"
                          "(out/'trace.json').write_text(json.dumps([{'action':'GET /download','result':result}]))\n",
                          encoding="utf-8")
        (self.root / "server.py").write_text("from http.server import BaseHTTPRequestHandler, HTTPServer\nimport json, os\nfrom pathlib import Path\nfrom api import download\nclass Handler(BaseHTTPRequestHandler):\n    def do_GET(self):\n        if self.path not in ('/download', '/preview'):\n            self.send_error(404)\n            return\n        flags=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())\n        result=download(flags['export' if self.path == '/download' else 'future'])\n        self.send_response(200 if result == 'download delivered' else 409)\n        self.end_headers()\n        self.wfile.write(result.encode())\nwith HTTPServer(('127.0.0.1',0), Handler) as server:\n    Path(os.environ['HARNESS_PORT_FILE']).write_text(str(server.server_port))\n    server.serve_forever()\n", encoding="utf-8")
        row = dict(name="下载报表", state="released", probe="probe.py", on="download delivered",
                   off="download refused", entry="GET /download", method="请求报表并核对响应内容",
                   surface="api", inputs=["server.py", "api.py"],
                   http=dict(server=["python","server.py"],on=dict(status=200,contains="download delivered"),
                             off=dict(status=409,contains="download refused")))
        self.save("tools/feature-catalog.json", {"export":row, "future":dict(row, state="development", entry="GET /preview")})
        self.save("config/feature-gates.json", {"export":True, "future":False})

    def test_confirmed_release_and_gate_drift(self):
        if not (self.root / "tools/feature-catalog.json").is_file():
            self.fail("published view has no independent release catalog")
        self.install_download()
        view = self.root / "docs/FEATURES.md"
        initial = view.read_bytes()
        cmd = ["tools/verify_behavior.py"]
        self.cli(*cmd, "capture", "--version", "v1", "--target", "production", "--out", "candidate")
        self.assertEqual(view.read_bytes(), initial)
        index = json.loads((self.root / "candidate/bundle.json").read_text(encoding="utf-8"))
        receipt = dict(status="success", version="v1", target="production", reference="https://example.org/deploy/17",
                       features={"export":{"digest":index["features"]["export"]["digest"], "by":"QA",
                                           "observed":"GET /download returned the requested report"}})
        self.save("deploy.json", receipt)
        self.cli(*cmd, "publish", "--deployment", "deploy.json", "--bundle", "candidate")
        published = view.read_bytes()
        self.assertIn("下载报表", published.decode())
        self.assertNotIn("future", published.decode())
        self.assertIn("on-http-exchange.json", published.decode())
        scan = ["tools/scan_docs.py", "--repo-root", ".", "--ci"]
        self.assertEqual(json.loads(self.cli(*scan))["feature_audit"]["status"], "checked")
        self.save("config/feature-gates.json", {"export":False, "future":False})
        self.assertIn("released gate is off", self.cli(*scan, code=1))
        self.cli(*cmd, "publish", "--deployment", "deploy.json", "--bundle", "candidate", code=1)
        self.assertEqual(published, view.read_bytes())
        print("Confirmed release stayed visible when its live gate drifted")

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def capture(self, version, out, code=0):
        return self.cli("tools/verify_behavior.py", "capture", "--version", version, "--target", "production",
                        "--out", out, code=code)

    def event(self, version, selected, previous=None, status="success"):
        payload = {"features":selected}
        if previous is not None:
            payload["previous"] = previous
        self.save("event.json", {"deployment": {"sha":version, "environment":"production",
                  "url":"https://example.org/deployment/42", "payload":{"harnessess":payload}},
                  "deployment_status":{"state":status}})

    def promote(self, out, code=0):
        return self.cli("tools/verify_behavior.py", "publish", "--github-event", "event.json", "--bundle", out, code=code)

    def test_script_first_and_evidence_bound_model_review(self):
        self.install_download()
        version = "d" * 40
        catalog = self.read("tools/feature-catalog.json")
        with (self.root/"api.py").open("a", encoding="utf-8") as product:
            print("def user_message(enabled): return 'Here is the report.' if enabled else 'Report is still generating. Retry later.'", file=product)
        with (self.root/"probe.py").open("a", encoding="utf-8") as probe:
            print("from api import user_message", file=probe)
            print("steps=json.loads((out/'trace.json').read_text()); steps.append({'action':'Read user message',"
                  "'result': user_message(flags[sys.argv[1]])}); (out/'trace.json').write_text(json.dumps(steps))", file=probe)
        rule = {"reason": "Different wording can explain the same refusal",
                "criterion": "Does the refusal explain why the report is unavailable and give a next step?"}
        catalog["export"]["model_check"] = rule
        self.save("tools/feature-catalog.json", catalog)
        output = self.capture(version, "bundle")
        index = self.read("bundle/bundle.json")
        if "model_requests" not in index:
            self.fail("capture omitted model review requests")
        self.assertIn("PENDING", output)
        self.assertEqual(set(index["model_requests"]), {"export"})
        request = index["model_requests"]["export"]
        self.assertEqual(request["criterion"], rule["criterion"])
        selected = dict(index["features"]["export"], by="fixture independent reviewer",
                        observed="The trace shows the download response and refusal")
        self.assertEqual(request["digest"], selected["digest"])
        self.assertIn("on-http-exchange.json", request["artifacts"])
        self.event(version, {"export": selected})
        initial = (self.root/"docs/FEATURES.md").read_bytes()
        self.assertIn("model review", self.promote("bundle", code=1))
        review = dict(model="fixture-judge", verdict="pass", digest=selected["digest"],
                      criterion=rule["criterion"], artifact="on-http-exchange.json",
                      observation="The refusal says the report is still generating and suggests retrying later")
        for override in ({"verdict":"uncertain"}, {"verdict":"fail"}, {"digest":"f"*64},
                         {"artifact":"missing.png"}, {"observation":"ok"}, {"criterion":"Is a button visible?"}):
            self.event(version, {"export":dict(selected, model_review=dict(review, **override))})
            self.assertIn("model review", self.promote("bundle", code=1))
            self.assertEqual(initial, (self.root/"docs/FEATURES.md").read_bytes())
        self.event(version, {"export":dict(selected, model_review=review)})
        for altered in ({}, {"export":dict(request, criterion="Is a download button visible?")},
                        {"export":dict(request, artifacts=["other.png"])}):
            self.save("bundle/bundle.json", dict(index, model_requests=altered))
            self.assertIn("model review request", self.promote("bundle", code=1))
            self.assertEqual(initial, (self.root/"docs/FEATURES.md").read_bytes())
        self.save("bundle/bundle.json", index)
        self.promote("bundle")
        view = (self.root/"docs/FEATURES.md").read_text(encoding="utf-8")
        self.assertIn(rule["criterion"], view)
        self.assertIn(review["observation"], view)
        self.assertIn("capture --feature export", view)
        scan = self.read_audit()
        self.assertEqual(scan["evidence_reviews"][0]["model_review"], review)
        with (self.root/"api.py").open("a", encoding="utf-8") as product:
            print("def download(enabled): return 'download refused'", file=product)
        self.assertIn("export on: expected", self.capture(version, "broken", code=1))
        self.assertFalse((self.root/"broken/bundle.json").exists())
        print("Scripts verified both gates and publication required a matching model assessment")

    def test_script_only_command_legacy_upgrade_and_archived_receipt(self):
        self.install_download()
        version = "b" * 40
        self.assertNotIn("PENDING", self.capture(version, "bundle"))
        index = self.read("bundle/bundle.json")
        self.assertNotIn("model_requests", index)
        selection = dict(index["features"]["export"], by="fixture independent reviewer",
                         observed="The downloaded report matched the request")
        self.event(version, {"export":selection})
        self.promote("bundle")
        page = self.root/"docs/FEATURES.md"
        new = page.read_text(encoding="utf-8")
        command = next(token for token in new.split("`") if token.startswith("python ") and "capture --feature export" in token)
        self.cli(*command.split()[1:])
        self.assertEqual(set(self.read(".harnessess/check-export/bundle.json")["features"]), {"export"})
        self.assertEqual(self.read_audit()["evidence_reviews"][0]["acceptance_mode"], "script")
        old = "\n".join(line.split("<br>脚本验收通过")[0] + " |" if "<br>脚本验收通过" in line else line
                        for line in new.split("\n"))
        self.assertNotEqual(old, new)
        page.write_text(old, encoding="utf-8")
        receipt = (self.root/"tools/current-release.json").read_bytes()
        self.cli(SKILL/"scripts/init.py", self.root, "--upgrade")
        archive = self.root/"docs/DEPLOYED_FEATURES.md"
        self.assertEqual(archive.read_text(encoding="utf-8"), old)
        self.cli("tools/verify_behavior.py", "activate")
        self.assertIn("当前工作流已激活功能清单", page.read_text(encoding="utf-8"))
        self.assertEqual((self.root/"tools/current-release.json").read_bytes(), receipt)
        catalog = self.read("tools/feature-catalog.json")
        catalog["export"]["model_check"] = {"criterion":"Is the reason clear?", "reason":"Wording varies"}
        self.save("tools/feature-catalog.json", catalog)
        report = json.loads(self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci", code=1))["feature_audit"]
        prior = report["deployment_reviews"][0]
        self.assertEqual(prior["acceptance_mode"], "script")
        self.assertTrue(prior["candidate_method_changed"])
        self.assertEqual(archive.read_text(encoding="utf-8"), old)
        self.assertIn("stale evidence", self.promote("bundle", code=1))

    def test_invalid_model_requirement_is_rejected_by_both_scanners(self):
        self.install_download()
        catalog = self.read("tools/feature-catalog.json")
        for rule in (None, {"criterion":"pass"}, {"reason":"todo", "criterion":"Is the explanation accurate?"}):
            catalog["export"]["model_check"] = rule
            self.save("tools/feature-catalog.json", catalog)
            for scanner in ("tools/scan_docs.py", ROOT/"skills/docs-review/scripts/scan_docs.py"):
                self.assertIn("model_check", self.cli(scanner, "--repo-root", ".", "--ci", code=1))
            self.assertIn("model_check", self.capture("invalid", "incomplete", code=1))

    def read_audit(self):
        return json.loads(self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci"))["feature_audit"]

    def test_deployment_failure_withdrawal_rollback_and_tampering(self):
        self.install_download()
        v1, v2 = "a"*40, "b"*40
        self.capture(v1, "first")
        digest = self.read("first/bundle.json")["features"]["export"]["digest"]
        selected = {"export":dict(digest=digest, by="fixture QA", observed="GET /download served the report")}
        page = self.root / "docs/FEATURES.md"
        pointer = self.root / "tools/current-release.json"
        self.event(v1, selected, status="failure")
        self.assertIn("not a confirmed success", self.promote("first", code=1))
        self.assertIsNone(self.read("tools/current-release.json"))
        self.event(v1, selected)
        self.promote("first")
        original = page.read_bytes()
        receipt1 = hashlib.sha256(pointer.read_bytes()).hexdigest()
        self.promote("first")
        self.assertEqual(receipt1, hashlib.sha256(pointer.read_bytes()).hexdigest())

        catalog = self.read("tools/feature-catalog.json")
        catalog["export"]["state"] = "withdrawing"
        self.save("tools/feature-catalog.json", catalog)
        self.capture(v2, "next")
        self.assertEqual(json.loads(self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci"))["feature_audit"]["released"], 1)
        self.event(v2, {})
        self.assertIn("bind previous", self.promote("next", code=1))
        self.assertEqual(original, page.read_bytes())
        self.event(v2, {}, previous=receipt1)
        self.promote("next")
        self.assertNotIn("GET /download", page.read_text(encoding="utf-8"))
        receipt2 = hashlib.sha256(pointer.read_bytes()).hexdigest()

        catalog["export"]["state"] = "released"
        self.save("tools/feature-catalog.json", catalog)
        self.event(v1, selected, previous=receipt2)
        self.promote("first")
        self.assertEqual(original, page.read_bytes())
        visual = self.root / "docs/evidence/features/export" / digest / "on-http-exchange.json"
        visual.write_bytes(b"<svg/>")
        self.assertIn("changed artifact", self.cli("tools/verify_behavior.py", "refresh", code=1))
        self.assertIn("changed artifact", self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci", code=1))
        self.assertEqual(original, page.read_bytes())

    def test_rollback_verifies_the_deployed_revision_after_default_branch_has_changed(self):
        self.install_download()
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                            *map(str, args)], cwd=self.root, text=True).strip()
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "Build release A")
        version = git("rev-parse", "HEAD")
        with tempfile.TemporaryDirectory() as scratch:
            historical = Path(scratch) / "a"
            shutil.copytree(self.root, historical)
            self.capture(version, "release-a")
            selected = self.read("release-a/bundle.json")["features"]["export"]
            self.event(version, {"export":dict(selected, by="fixture QA", observed="GET /download served the report")})
            catalog = self.read("tools/feature-catalog.json")
            catalog["export"]["method"] += "。在新版复核报告字段"
            self.save("tools/feature-catalog.json", catalog)
            self.assertIn("stale evidence", self.promote("release-a", code=1))
            self.cli("tools/verify_behavior.py", "publish", "--github-event", "event.json",
                     "--bundle", "release-a", "--release-root", historical)
            result = json.loads(self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci"))
            self.assertTrue(result["feature_audit"]["evidence_reviews"][0]["candidate_method_changed"])
            self.assertNotIn("新版复核", (self.root/"docs/FEATURES.md").read_text(encoding="utf-8"))

    def test_enabled_configuration_cannot_hide_a_disconnected_entry(self):
        self.install_download()
        self.capture("original", "before")
        (self.root/"api.py").write_text("def download(enabled): return 'download refused'\n", encoding="utf-8")
        self.assertTrue(self.read("config/feature-gates.json")["export"])
        self.assertIn("export on: expected", self.cli("tools/verify_behavior.py", "run", code=1))
        # The latest failure is retained for inspection, but cannot stand in for a candidate.
        failed = self.read(".harnessess/evidence/bundle.json")
        self.assertEqual(failed["review_status"], "failed")
        self.assertNotIn("export", failed["features"])
        self.assertEqual(failed["results"]["export"]["status"], "failed")
        self.assertIn("download refused",failed["results"]["export"]["error"])

    def test_candidate_must_match_the_method_and_ui_medium(self):
        self.install_download()
        self.capture("a"*40, "first")
        selection = self.read("first/bundle.json")["features"]["export"]
        self.event("a"*40, {"export":dict(selection, by="fixture QA", observed="GET /download served the report")})
        catalog = self.read("tools/feature-catalog.json")
        catalog["export"]["method"] += "，并检查内容"
        self.save("tools/feature-catalog.json", catalog)
        self.assertIn("stale evidence", self.promote("first", code=1))
        self.assertIsNone(self.read("tools/current-release.json"))
        catalog["export"]["surface"] = "ui"
        self.save("tools/feature-catalog.json", catalog)
        self.assertIn("requires a recording", self.capture("ui", "second", code=1))
        probe = self.root / "probe.py"
        with probe.open("a", encoding="utf-8") as f:
            f.write("(out/'screenshot.png').write_bytes(b'not an image')\n")
        self.assertIn("undeclared evidence", self.capture("ui", "second", code=1))
        self.assertFalse((self.root/"second/bundle.json").exists())

    def test_screenshot_cannot_replace_a_multistep_recording(self):
        self.install_download()
        catalog = self.read("tools/feature-catalog.json")
        catalog["export"]["surface"] = "ui"
        self.save("tools/feature-catalog.json", catalog)

        def chunk(kind, payload):
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))
        pixels = zlib.compress(b"\x00\xff\x00\x00\x00\xff")
        screenshot = (bytes.fromhex("89504e470d0a1a0a") + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 0, 0, 0, 0))
                      + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))
        (self.root/"trial.png").write_bytes(screenshot)
        with (self.root/"probe.py").open("a", encoding="utf-8") as f:
            print("(out/'screenshot.png').write_bytes(Path('trial.png').read_bytes())", file=f)
        self.assertIn("undeclared evidence", self.capture("single", "screenshot", code=1))
        with (self.root/"probe.py").open("a", encoding="utf-8") as f:
            print("(out/'proof.json').write_text(json.dumps([dict(kind='screenshot',file='screenshot.png',source='fixture',entry='GET /download',action='Open report',observed='Report visible',recorder='fixture')]))",file=f)
        catalog["export"]["interaction"] = "static"
        self.save("tools/feature-catalog.json", catalog)
        self.assertIn("usable dimensions", self.capture("still", "tiny", code=1))
        self.assertFalse((self.root / "tiny/bundle.json").exists())

    def test_media_signatures_alone_do_not_prove_decodable_frames(self):
        self.install_download()
        probe = self.root/"probe.py"
        with probe.open("a", encoding="utf-8") as f:
            print("for p in Path('.').glob('fake.*'): (out/('screenshot.jpg' if p.suffix=='.jpg' else 'recording'+p.suffix)).write_bytes(p.read_bytes())", file=f)
        cases = {".jpg":bytes.fromhex("ffd8ff") + b"x"*64 + bytes.fromhex("ffd9"),
                 ".mp4":bytes(4) + b"ftyp" + b"mdat" + b"x"*64,
                 ".webm":bytes.fromhex("1a45dfa3") + b"webm" + b"x"*64}
        for suffix, fake in cases.items():
            with self.subTest(suffix=suffix):
                fixture = self.root/("fake"+suffix)
                fixture.write_bytes(fake)
                sys.path.insert(0, str(SKILL/"assets/project/tools"))
                from feature_evidence import decode_media
                with self.assertRaises((ValueError, OSError, SyntaxError)):
                    decode_media(fixture)
                self.assertIn("undeclared evidence", self.capture("broken-media", "bad", code=1))
                self.assertFalse((self.root/"bad/bundle.json").exists())
                fixture.unlink()

    def test_delivered_recordings_decode_with_distinct_frames(self):
        self.install_download()
        catalog = self.read("tools/feature-catalog.json")
        catalog["export"]["surface"] = "ui-flow"
        self.save("tools/feature-catalog.json", catalog)
        with (self.root/"probe.py").open("a", encoding="utf-8") as f:
            print("p=next(Path('.').glob('trial.*')); (out/('recording'+p.suffix)).write_bytes(p.read_bytes())", file=f)
            print("(out/'trace.json').write_text(json.dumps([{'action':'Open reports','result':'Reports available'},"
                  "{'action':'Click download','result':result}]))", file=f)
        encoder = shutil.which("ffmpeg")
        if not encoder:
            try:
                from imageio_ffmpeg import get_ffmpeg_exe
            except ImportError:
                (self.root/"trial.mp4").write_bytes(b"video")
                self.assertIn("undeclared evidence", self.capture("flow", "candidate", code=1))
                return
            encoder = get_ffmpeg_exe()
        for ext, codec in [("mp4", "libx264"), ("webm", "libvpx-vp9")]:
            video = self.root/("trial."+ext)
            subprocess.run([encoder, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=4:duration=1",
                            "-c:v", codec, "-threads", "1", str(video)], check=True)
            self.assertIn("undeclared evidence", self.capture(ext, "candidate-"+ext, code=1))
            self.assertFalse((self.root/("candidate-"+ext)/"bundle.json").exists())
            sys.path.insert(0, str(SKILL/"assets/project/tools"))
            from feature_evidence import decode_media
            decode_media(video)
            video.unlink()

    def test_only_twelve_approved_forms_reach_capture_and_docs_review(self):
        import re
        sys.path.insert(0,str(SKILL/"assets/project/tools"))
        self.addCleanup(sys.path.pop,0)
        from evidence_contract import FORMS
        approved = {"recording","screenshot","terminal-session","http-exchange","automation-trace",
                    "product-output","state-readback","event-chain","comparison","performance",
                    "device-sample","live-environment"}
        self.assertEqual(set(FORMS), approved)
        for policy in (ROOT/"docs/ACCEPTANCE_EVIDENCE.md", SKILL/"assets/project/docs/ACCEPTANCE_EVIDENCE.md",
                       ROOT/"skills/docs-review/references/acceptance-evidence.md"):
            ids = re.findall(r"^\| ([a-z-]+) \| \d+\.",policy.read_text(encoding="utf-8"),re.M)
            self.assertEqual(len(ids),12)
            self.assertEqual(set(ids),approved)
            self.assertIn("Computer Use", policy.read_text(encoding="utf-8"))
        # The same collection guidance must reach a project through its shipped initializer.
        deployed = self.root / "docs/ACCEPTANCE_EVIDENCE.md"
        current = deployed.read_text(encoding="utf-8")
        prior = (ROOT/"tests/fixtures/acceptance-evidence-before-computer-use.md").read_text(encoding="utf8")
        deployed.write_text(prior, encoding="utf-8")
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        self.assertEqual(deployed.read_text(encoding="utf-8"), current)
        deployed.write_text(prior + "\nTeam capture rules\n", encoding="utf-8")
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        self.assertEqual(deployed.read_text(encoding="utf-8"), prior + "\nTeam capture rules\n")
        embedded = (ROOT/"skills/docs-review/scripts/evidence_contract.py").read_text(encoding="utf-8")
        self.assertEqual(embedded,(SKILL/"assets/project/tools/evidence_contract.py").read_text(encoding="utf-8"))
        self.install_download()
        with (self.root/"probe.py").open("a",encoding="utf-8") as stream:
            stream.write("(out/'summary.txt').write_text(result)\n"
                         "(out/'proof.json').write_text(json.dumps([dict(kind='summary-image',file='summary.txt',"
                         "entry='GET /download',source='test reporter',action='Draw summary',observed=result)]))\n")
        self.assertIn("unknown acceptance evidence form", self.capture("closed-list","forbidden",code=1))
        self.assertFalse((self.root/"forbidden/bundle.json").exists())

    def test_interactive_candidate_requires_both_real_recordings_and_content_review(self):
        # Exercise artifact transport with captures from the bundled WinForms fixture.
        row = dict(name="Retry save",state="released",entry="Order 42 / Retry save",surface="ui",
                   method="Click Retry save and reopen the stored order",probe="ui.py",
                   on="Saved one row",off="Saved two rows")
        self.save("tools/feature-catalog.json",{"retry":row})
        self.save("config/feature-gates.json",{"retry":True})
        for version in ("before","after"):
            shutil.copyfile(ROOT/"docs/evidence/workflow-activation"/f"desktop-{version}.gif",
                            self.root/f"{version}.gif")
        probe = self.root/"ui.py"
        probe.write_text("import json,os,shutil\nfrom pathlib import Path\n"
            "out=Path(os.environ['HARNESS_EVIDENCE_DIR'])\n"
            "on=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())['retry']\n"
            "result='Saved one row' if on else 'Saved two rows'\nprint(result)\n"
            "(out/'trace.json').write_text(json.dumps([dict(action='Click Retry save and reopen',result=result)]))\n"
            "shutil.copyfile('after.gif' if on else 'before.gif',out/'save.gif')\n"
            "(out/'proof.json').write_text(json.dumps([dict(kind='recording',file='save.gif',source='WinForms acceptance fixture',"
            "entry='Order 42 / Retry save',action='Click and reopen',observed=result,recorder='Window.DrawToBitmap')]))\n")
        self.capture("a"*40,"ui-proof")
        request = self.read("ui-proof/bundle.json")["model_requests"]["retry"]
        self.assertEqual(request["inspect"],["off-capture-save.gif","on-capture-save.gif"])
        self.save("tools/active-evidence.json",{})
        (self.root/"docs/DEPLOYED_FEATURES.md").write_bytes((self.root/"docs/FEATURES.md").read_bytes())
        audit = self.cli("tools/verify_behavior.py","activate",code=1)
        self.assertIn("awaiting evidence or model review",audit)
        self.assertNotIn("验收通过",(self.root/"docs/FEATURES.md").read_text(encoding="utf-8"))

    def test_probe_summary_and_process_ids_cannot_prove_a_cli_effect(self):
        self.install_download()
        row = dict(name="Export CLI",state="released",entry="python client.py export",
                   method="Run the command and open the exported report",surface="cli",
                   probe="probe.py",entry_programs=["client.py"],on="Report delivered",off="Export unavailable")
        self.save("tools/feature-catalog.json", {"export":row})
        self.save("config/feature-gates.json", {"export":True})
        (self.root/"client.py").write_text("import os\nprint('pid',os.getpid(),'Export unavailable')\n")
        (self.root/"probe.py").write_text("import os,json,subprocess,sys\nfrom pathlib import Path\n"
            "subprocess.run([sys.executable,'client.py','export'],capture_output=True,text=True)\n"
            "on=json.loads(Path(os.environ['HARNESS_GATE_SNAPSHOT']).read_text())['export']\n"
            "result='Report delivered' if on else 'Export unavailable'\nprint(result)\n"
            "(Path(os.environ['HARNESS_EVIDENCE_DIR'])/'trace.json').write_text(json.dumps([dict(action='Run export',result=result)]))\n")
        self.assertIn("actual CLI output", self.capture("demo","pid-trial",code=1))
        self.assertFalse((self.root/"pid-trial/bundle.json").exists())

    def test_declared_external_output_waits_for_review_of_both_originals(self):
        self.install_download()
        with (self.root/"probe.py").open("a", encoding="utf-8") as stream:
            stream.write("(out/'download.txt').write_text(result)\n"
                         "(out/'proof.json').write_text(json.dumps([dict(kind='product-output',file='download.txt',"
                         "source='isolated download trial',entry=('GET /download' if sys.argv[1]=='export' else 'GET /preview'),action='Open exported text',"
                         "observed=result,open_with='UTF-8 reader')]))\n")
        self.capture("a"*40, "bundle")
        info = self.read("bundle/bundle.json")
        req = info["model_requests"]["export"]
        self.assertEqual(req["inspect"], ["off-capture-download.txt","on-capture-download.txt"])
        selected = dict(info["features"]["export"], by="fixture owner", observed="Opened the text artifact")
        self.event("a"*40, {"export":selected})
        self.assertIn("model review",self.promote("bundle", code=1))
        sha = selected["digest"]
        folder = self.root/"bundle/export"/sha
        review = dict(verdict="pass",model="fixture reviewer",criterion=req["criterion"],digest=sha,
                      artifact="on-capture-download.txt",observation="The opened download contains the report")
        selected["model_review"] = review
        self.event("a"*40, {"export":selected})
        self.assertIn("each captured original",self.promote("bundle",code=1))
        review["inspected"] = {name:(folder/name).read_text() for name in req["inspect"]}
        self.event("a"*40, {"export":selected})
        self.promote("bundle")

    def test_populated_legacy_table_keeps_original_and_enters_review(self):
        (self.root / "tools/feature-catalog.json").unlink()
        (self.root / "tools/current-release.json").unlink()
        ledger = self.root / "docs/FEATURES.md"
        body = ("# Custom inventory\r\n<!-- harness-features -->\r\n"
                "| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |\r\n"
                "| --- | --- | --- | --- | --- | --- |\r\n"
                "| export | 下载 | released | app.py | delivered | refused |\r\n"
                "<!-- /harness-features -->\r\nCustom project notes.\r\n").encode("utf-8")
        ledger.write_bytes(body)
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        self.assertEqual((self.root/"docs/FEATURES.legacy.md").read_bytes(), body)
        self.assertEqual(self.read("tools/feature-catalog.json")["export"]["name"], "下载")
        self.assertNotIn("app.py", ledger.read_text(encoding="utf-8"))
        self.assertIn("missing entry", self.cli("tools/scan_docs.py", "--repo-root", ".", "--ci", code=1))
        self.cli(SKILL / "scripts/init.py", self.root, "--upgrade")
        self.assertEqual((self.root/"docs/FEATURES.legacy.md").read_bytes(), body)


if __name__ == "__main__":
    unittest.main()
