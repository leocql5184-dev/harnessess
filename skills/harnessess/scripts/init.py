"""Materialize the published repository layout without replacing existing files."""

import argparse
import os
from pathlib import Path


ASSETS = Path(__file__).resolve().parents[1] / "assets"


def initialize(root, github_ci):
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
            status = "keep" if dest.read_bytes() == data else "keep (compare existing)"
        else:
            status = "create"
        print(f"{status}: {relative.as_posix()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="target project directory")
    parser.add_argument("--github-ci", action="store_true", help="include a GitHub Actions check")
    args = parser.parse_args()
    try:
        initialize(args.root.resolve(), args.github_ci)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"init: {exc}\n")


if __name__ == "__main__":
    main()
