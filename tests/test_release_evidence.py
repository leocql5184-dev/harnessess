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
        row = dict(name="下载报表", state="released", probe="probe.py", on="download delivered",
                   off="download refused", entry="GET /download", method="请求报表并核对响应内容",
                   surface="api")
        self.save("tools/feature-catalog.json", {"export":row, "future":dict(row, state="development")})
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
        self.assertIn(".svg", published.decode())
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
        visual = self.root / "docs/evidence/features/export" / digest / "terminal.svg"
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
        self.assertFalse((self.root/".harnessess/evidence/bundle.json").exists())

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
        self.assertIn("requires a screenshot", self.capture("ui", "second", code=1))
        probe = self.root / "probe.py"
        with probe.open("a", encoding="utf-8") as f:
            f.write("(out/'screenshot.png').write_bytes(b'not an image')\n")
        self.assertIn("invalid or changed artifact", self.capture("ui", "second", code=1))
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
        self.capture("single", "screenshot")
        selected = self.read("screenshot/bundle.json")["features"]["export"]["digest"]
        self.assertEqual((self.root/"screenshot/export"/selected/"screenshot.png").read_bytes(), screenshot)
        catalog["export"]["surface"] = "ui-flow"
        self.save("tools/feature-catalog.json", catalog)
        self.assertIn("requires a recording", self.capture("flow", "missing-recording", code=1))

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
                self.assertIn("invalid or changed artifact", self.capture("broken-media", "bad", code=1))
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
                self.assertIn("install FFmpeg", self.capture("flow", "candidate", code=1))
                return
            encoder = get_ffmpeg_exe()
        for ext, codec in [("mp4", "libx264"), ("webm", "libvpx-vp9")]:
            video = self.root/("trial."+ext)
            subprocess.run([encoder, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=4:duration=1",
                            "-c:v", codec, "-threads", "1", str(video)], check=True)
            self.capture(ext, "candidate-"+ext)
            selected = self.read("candidate-"+ext+"/bundle.json")["features"]["export"]["digest"]
            self.assertEqual((self.root/("candidate-"+ext)/"export"/selected/("recording."+ext)).read_bytes(), video.read_bytes())
            video.unlink()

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
