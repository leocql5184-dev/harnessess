"""Materialize the published repository layout without replacing existing files."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path


ASSETS = Path(__file__).resolve().parents[1] / "assets"
PREVIOUS = {
    "github-ci.yml": {"21eff09ace1656d087dfe0bd2a7d454b90bca40d6e8e7f0f18274324cfbd2dc9",
                      "409d72ef81542e47550fcacf17b6bcb878012d23a4e040125e91b0d1c763e430"},
    "project/AGENTS.md": {"7a5e6204200f04738b7e1ff6874b7060ac346619335ecc356367d2cf3b2adb46",
                          "6f6462254990d1c72fafe27c0027a5b666afd0669173ac72c751c4bfc4a15e17"},
    "project/docs/ACCEPTANCE.md": {"f22282b8f424383085dab600022db2524055ec42aa0d725146430a9bcb8383af"},
    "project/tools/verify_behavior.py": {"da9394e8a92210f3274d825bdfe621a244429a13fb157ebec2726010a0626599"},
    "project/docs/PLANS.md": {"e3e1c82c23d59c3230ccaaed7223f8bfe68abbd12774e8fdfbd5d45b6bcd48c3"},
    "project/docs/QUALITY_SCORE.md": {"6dd884d8ac082022bd083e142cd6706914a5ee3adb1354f83e6044a91ae056c7"},
}


def initialize(root, github_ci, upgrade=False):
    template = ASSETS / "project"
    sources = [(p, p.relative_to(template)) for p in sorted(template.rglob("*"))
               if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    if not sources:
        raise ValueError(f"missing workflow templates: {template}")
    if github_ci:
        workflows = Path(".github/workflows")
        legacy = workflows / "project-harness.yml"
        destination = legacy if (root / legacy).is_file() else workflows / "harnessess.yml"
        sources.append((ASSETS / "github-ci.yml", destination))

    # Check every destination before creating any files. Refuse redirected template paths.
    for _, relative in sources:
        path = root / relative
        if path.resolve() != path or (os.path.lexists(path) and not path.is_file()):
            raise ValueError(f"unsafe or conflicting destination: {path}")
        for parent in path.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f"expected directory: {parent}")
            if parent == root:
                break

    for source, relative in sources:
        dest = root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        try:
            with dest.open("xb") as out:
                out.write(data)
        except FileExistsError:
            existing = dest.read_bytes().replace(b"\r\n", b"\n")
            prior = PREVIOUS.get(source.relative_to(ASSETS).as_posix(), set())
            if existing == data.replace(b"\r\n", b"\n"):
                status = "keep"
            elif upgrade and hashlib.sha256(existing).hexdigest() in prior:
                with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                    pending = Path(tmp.name)
                try:
                    pending.write_bytes(data)
                    pending.chmod(dest.stat().st_mode)
                    os.replace(pending, dest)
                finally:
                    pending.unlink(missing_ok=True)
                status = "upgrade"
            else:
                status = "keep (compare existing)"
        else:
            status = "create"
        print(f"{status}: {relative.as_posix()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="target project directory")
    parser.add_argument("--github-ci", action="store_true", help="include a GitHub Actions check")
    parser.add_argument("--upgrade", action="store_true", help="also update matching unmodified released templates")
    args = parser.parse_args()
    try:
        initialize(args.root.resolve(), args.github_ci, args.upgrade)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"init: {exc}\n")


if __name__ == "__main__":
    main()
