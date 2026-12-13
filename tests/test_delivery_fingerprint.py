"""Prove that batching keeps Git's per-file filters, names and mode semantics."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/harnessess/assets/project/tools"))
from delivery_alignment import encoded, implementation_id


class FingerprintTest(unittest.TestCase):
    def test_nested_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder).resolve()
            root = repo / "sub project"
            root.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args], encoding="utf-8").strip()

            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            git("config", "core.autocrlf", "false")
            name = "空 白.txt"
            (root / name).write_bytes(b"first\r\n")
            (root / ".gitattributes").write_text("*.txt text eol=lf\n")
            git("add", ".")
            git("-c", "user.name=QA", "-c", "user.email=qa@example.test", "commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            git("update-index", "--chmod=+x", name)
            (root / name).write_bytes(b"second\r\n")
            names = [name, "-untracked.txt"]
            if os.name != "nt":
                names.append('line\n"quote".txt')
            for n in names[1:]:
                (root / n).write_bytes(b"content\r\n")
            receipt = root / "receipt.json"
            receipt.write_text('{"reviews":{"implementation":{"verdict":"pass"}}}')
            expected = hashlib.sha256(encoded(base))
            for n in sorted(names + [receipt.name]):
                if n == receipt.name:
                    value = hashlib.sha256(encoded({"reviews": {}})).hexdigest()
                else:
                    value = git("hash-object", "--path", n, "--", n)
                    flag = git("ls-files", "--stage", "--", n).startswith("100755 ") if os.name == "nt" else os.access(root / n, os.X_OK)
                    value += "+x" if flag else ""
                expected.update(encoded([n, value]))
            self.assertEqual(implementation_id(root, receipt, base), expected.hexdigest())


if __name__ == "__main__":
    unittest.main()
