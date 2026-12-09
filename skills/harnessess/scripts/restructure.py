"""Preview or apply an existing project's knowledge-base migration. Python 3.9+."""

import argparse
import hashlib
import json
import os
import posixpath
import re
import stat
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

from init import ASSETS, require_capability, template_files


PRODUCT = "docs/product-specs"
DESIGN = "docs/design-docs"
ACTIVE = "docs/exec-plans/active"
DONE = "docs/exec-plans/completed"
REFS = "docs/references"
DESTINATIONS = (PRODUCT, DESIGN, ACTIVE, DONE, REFS)
PINNED = {"readme", "agents", "claude", "skill", "license", "licence", "changelog",
          "contributing", "security", "code_of_conduct", "codeowners"}
SKIP = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "vendor", "dist",
        "build", "target", "__pycache__", ".tox", ".next", ".cache", ".codex", ".agents"}
NON_CONTENT = {"skills", "templates", "fixtures", "examples", "tests", "__tests__", "site-packages"}
SOURCE = {".py", ".js", ".ts", ".jsx", ".tsx", ".sh", ".ps1", ".cmd", ".yaml", ".yml",
          ".json", ".toml", ".ini", ".cfg", ".xml", ".rst", ".html", ".go", ".rs", ".txt"}
TARGET = re.compile(r'(?P<prefix>\]\(\s*|^\s{0,3}\[[^]\n]+\]:\s*|\b(?:href|src)=["\'])'
                    r'(?P<url><[^>\n]+>|(?:[^()\s"\'<>]|\([^()\n]*\))+)', re.I)
LITERAL = re.compile(r'''(?P<q>["'\x60])(?P<path>[^"'\x60\n]+?)(?P=q)''')
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)")


def git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def inventory(root):
    listing = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", ".")
    if listing is not None:
        names = [os.fsdecode(item) for item in listing.split(b"\0") if item]
    else:
        names = []
        for parent, dirs, files in os.walk(root):
            folder = Path(parent)
            dirs[:] = [d for d in dirs if d not in SKIP and (not d.startswith(".") or d == ".github")
                       and (folder / d).resolve() == folder / d and not (folder / d / ".git").exists()]
            names.extend((folder / f).relative_to(root).as_posix() for f in files)
    return sorted({n for n in names if not (set(PurePosixPath(n).parts) & SKIP)
                   and (root / n).resolve() == root / n and (root / n).is_file()})


def checked(root, name):
    rel = PurePosixPath(name)
    if (not name or rel.is_absolute() or "\\" in name or ":" in name or ".." in rel.parts
            or any(p.casefold() == ".git" for p in rel.parts) or rel.as_posix() != name):
        raise ValueError(f"expected a repository-relative path: {name}")
    path = root / name
    if path != path.resolve() or not path.is_relative_to(root):
        raise ValueError(f"redirected path: {name}")
    return path


def candidate(name):
    p = PurePosixPath(name)
    return (p.suffix.lower() == ".md" and p.stem.lower() not in PINNED
            and not any(part.startswith(".") or part.casefold() in NON_CONTENT for part in p.parts)
            and name not in TEMPLATE_DOC_NAMES and name != "docs/FEATURES.legacy.md"
            and not name.startswith(tuple(d + "/" for d in (*DESTINATIONS, "docs/generated",
                                                               "docs/exec-plans/changes"))))


TEMPLATE_DOC_NAMES = {p.relative_to(ASSETS / "project").as_posix() for p in (ASSETS / "project").rglob("*.md")}


def classify(name, body):
    path = PurePosixPath(name)
    dirs = [x.casefold() for x in path.parts[:-1]]
    base = path.stem.casefold()
    title = re.search(r"^#\s+(.+)$", body, re.M)
    label = base.replace("_", " ") + " " + (title[1].casefold() if title else "")
    if base in {"architecture", "架构", "架构地图"}:
        return "ARCHITECTURE.md"
    if any(d in {"plans", "exec-plans", "计划"} for d in dirs) or re.search(r"执行计划|实施计划|\bexec[ -]?plan\b", label):
        archived = any(d in {"completed", "archive", "archived", "done", "已完成", "归档"} for d in dirs)
        return (DONE if archived else ACTIVE) + "/" + path.name
    if (any(d in {"requirements", "prds", "specs", "需求", "产品规格"} for d in dirs)
            or re.search(r"\b(prd|requirements?|product spec)\b|需求|产品规格", label)):
        return PRODUCT + "/" + path.name
    if (any(d in {"design", "adr", "adrs", "decisions", "设计"} for d in dirs)
            or re.search(r"\b(adr|design|architecture decision)\b|架构决策|技术设计|设计方案", label)):
        return DESIGN + "/" + path.name
    if any(d in {"references", "reference", "参考资料"} for d in dirs):
        return REFS + "/" + path.name
    return None


class Changes:
    """Keep the preview in memory. Only commit() mutates project files."""
    def __init__(self, root):
        self.root = root
        self.before = {}
        self.after = {}
        self.modes = {}

    def read(self, name):
        if name not in self.before:
            path = checked(self.root, name)
            self.before[name] = path.read_bytes() if path.exists() else None
        return self.after.get(name, self.before[name])

    def put(self, name, data):
        self.read(name)
        if data != self.before[name]:
            self.after[name] = data
        else:
            self.after.pop(name, None)

    def append(self, name, text):
        data = self.read(name)
        end = b"\r\n" if b"\r\n" in data else b"\n"
        separator = end if data.endswith(b"\n") else end * 2
        self.put(name, data + separator + text.rstrip().encode().replace(b"\n", end) + end)

    def digest(self):
        def sha(data):
            return hashlib.sha256(data).hexdigest() if data is not None else None
        rows = [(n, sha(self.before[n]), sha(self.after[n])) for n in sorted(self.after)]
        return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

    def commit(self):
        touched = []
        dirs = set()
        def write(name, data, mode=None, create=False):
            path = checked(self.root, name)
            if data is None:
                path.unlink()
                return
            folder = path.parent
            while not folder.exists():
                dirs.add(folder)
                folder = folder.parent
            path.parent.mkdir(parents=True, exist_ok=True)
            if create:
                with path.open("xb") as f:
                    try:
                        f.write(data)
                        f.flush()
                        if mode is not None:
                            path.chmod(mode)
                    except BaseException:
                        f.close()
                        path.unlink()
                        raise
                return
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                tmp = Path(f.name)
            try:
                tmp.write_bytes(data)
                if mode is not None:
                    tmp.chmod(mode)
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        try:
            # Install destinations and rewritten references before retiring old paths.
            for name in sorted(self.after, key=lambda n: self.after[n] is None):
                path = checked(self.root, name)
                data = path.read_bytes() if path.exists() else None
                if data != self.before[name]:
                    raise ValueError(f"changed during migration: {name}")
                mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
                write(name, self.after[name], self.modes.get(name, mode), create=data is None)
                touched.append((name, mode))
        except BaseException:
            conflicts = []
            for name, mode in reversed(touched):
                path = checked(self.root, name)
                if (path.read_bytes() if path.is_file() else None) != self.after[name]:
                    conflicts.append(name)
                    continue
                write(name, self.before[name], mode, create=self.after[name] is None)
            for directory in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
                if directory.is_dir() and not any(directory.iterdir()):
                    directory.rmdir()
            if conflicts:
                raise ValueError("concurrent edits preserved during rollback: " + ", ".join(conflicts))
            raise
        # Git does not store empty directories. Match a fresh checkout while keeping
        # any local assets, ignored files or compatibility indexes in the old tree.
        parents = {p for n, data in self.after.items() if data is None
                   for p in (self.root / n).parents if p != self.root and p.is_relative_to(self.root)}
        removed = []
        for folder in sorted(parents, key=lambda p: (-len(p.parts), p.as_posix())):
            try:
                if folder.resolve() == folder and folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
                    removed.append(folder.relative_to(self.root).as_posix())
            except OSError:
                continue  # A concurrent writer or an open directory handle may keep it in use.
        return removed


def directory_navigation(names, moves):
    """Directory links must resolve in a fresh checkout, where empty directories vanish."""
    groups = {}
    for old, new in moves.items():
        for parent in PurePosixPath(old).parents:
            if parent.as_posix() != ".":
                groups.setdefault(parent.as_posix(), []).append(new)
    remaining = {parent.as_posix() for n in names if n not in moves for parent in PurePosixPath(n).parents}
    redirects = {}
    collections = {}
    for folder, pages in groups.items():
        if folder in remaining:
            continue
        targets = set()
        for page in pages:
            section = next((s for s in DESTINATIONS if page.startswith(s + "/")), None)
            target = {PRODUCT: PRODUCT + "/index.md", DESIGN: DESIGN + "/index.md", ACTIVE: ACTIVE + "/README.md",
                      REFS: REFS + "/index.md", DONE: DONE + "/"}.get(section, page)
            targets.add(target)
        if len(targets) == 1:
            redirects[folder] = targets.pop()
        else:
            redirects[folder] = folder + "/README.md"
            collections[folder] = pages
    return redirects, collections


def markdown(data, source, dest, moves, directories=None, used=None):
    text = data.decode("utf-8")
    def link(match):
        raw = match["url"]
        url = raw.strip("<>")
        parsed = urlsplit(url)
        if not parsed.path or parsed.scheme or parsed.netloc or url.startswith("//"):
            return match[0]
        path = unquote(parsed.path)
        rooted = path.startswith("/")
        old = posixpath.normpath(path.lstrip("/") if rooted else posixpath.join(posixpath.dirname(source), path))
        target = moves.get(old, old)
        if directories and old in directories:
            target = directories[old]
            if used is not None:
                used.add(old)
        if old == target and (rooted or posixpath.dirname(source) == posixpath.dirname(dest)):
            return match[0]
        rel = "/" + target if rooted else posixpath.relpath(target, posixpath.dirname(dest) or ".")
        rel = quote(rel, safe="/-._~")
        if (target.endswith("/") or (path.endswith("/") and target == old)) and not rel.endswith("/"):
            rel += "/"
        rel += url[len(parsed.path):]
        return match["prefix"] + ("<" + rel + ">" if raw.startswith("<") else rel)
    lines = []
    fence = ""
    for line in text.splitlines(keepends=True):
        marker = FENCE.match(line)
        if marker and not fence:
            fence = marker[1]
        elif marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
        elif not fence:
            # An inline-code example can contain literal Markdown syntax.
            pieces = re.split(r"(\x60+[^\x60\n]*\x60+)", line)
            line = "".join(TARGET.sub(link, piece) if i % 2 == 0 else piece for i, piece in enumerate(pieces))
        lines.append(line)
    return "".join(lines).encode("utf-8")


def detected_suite(root, names):
    commands = []
    if "package.json" in names:
        package = json.loads((root / "package.json").read_text(encoding="utf-8-sig"))
        test = package.get("scripts", {}).get("test", "")
        if test and "no test specified" not in test.lower():
            manager = package.get("packageManager", "").split("@")[0]
            if manager not in {"npm", "pnpm", "yarn", "bun"}:
                manager = next((m for f, m in [("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"),
                                                ("bun.lock", "bun"), ("bun.lockb", "bun")] if f in names), "npm")
            commands.append([manager, "test"])
    if "go.mod" in names:
        commands.append(["go", "test", "./..."])
    if "Cargo.toml" in names:
        commands.append(["cargo", "test"])
    if "pytest.ini" in names or ("pyproject.toml" in names and
            "[tool.pytest" in (root / "pyproject.toml").read_text(encoding="utf-8-sig")):
        commands.append(["python", "-m", "pytest"])
    elif any(re.fullmatch(r"tests/test_[^/]+\.py", name) and re.search(
            rb"^(?:import unittest|from unittest import)\b", (root / name).read_bytes(), re.M) for name in names):
        commands.append(["python", "-m", "unittest", "discover", "-s", "tests"])
    return commands


def document_plan(root, names, decisions):
    overrides = decisions.get("moves", {})
    keep = decisions.get("keep", [])
    if not isinstance(overrides, dict) or not isinstance(keep, list) or set(overrides) & set(keep):
        raise ValueError("supply separate moves and keep entries")
    candidates = {n for n in names if candidate(n)}
    # A saved mapping can be rerun once the source has already reached its destination.
    overrides = {old: new for old, new in overrides.items()
                 if checked(root, old).exists() or not checked(root, new).is_file()}
    unknown = (set(overrides) | set(keep)) - candidates
    if unknown:
        raise ValueError("outside the movable documentation inventory: " + ", ".join(sorted(unknown)))
    existing_names = {n.casefold(): n for n in names}
    moves = {}
    review = {}
    for name in sorted(candidates - set(keep)):
        data = (root / name).read_bytes()
        try:
            body = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            if name in overrides:
                raise ValueError(f"convert the selected document to UTF-8 first: {name}")
            review[name] = "check text encoding"
            continue
        dest = overrides.get(name) or classify(name, body)
        if not dest:
            review[name] = "read the document to classify or keep in place"
            continue
        target = checked(root, dest)
        if any(p.exists() and not p.is_dir() for p in target.parents if p.is_relative_to(root)):
            raise ValueError(f"a destination directory is occupied by a file: {dest}")
        if dest != "ARCHITECTURE.md" and not (dest.startswith(tuple(d + "/" for d in DESTINATIONS))
                                               and dest.endswith(".md")):
            raise ValueError(f"unsupported document destination: {dest}")
        if dest in TEMPLATE_DOC_NAMES and dest != "ARCHITECTURE.md":
            if name in overrides:
                raise ValueError(f"reserved template destination: {dest}")
            review[name] = f"merge or select a separate page: {dest}"
            continue
        # Apply only unambiguous one-to-one moves; let the skill reconcile competing sources.
        if existing_names.get(dest.casefold(), dest) != dest or target.exists() and not (dest == "ARCHITECTURE.md" and
                target.read_bytes().splitlines() == (ASSETS / "project" / dest).read_bytes().splitlines()):
            if name in overrides:
                raise ValueError(f"destination already exists: {dest}")
            review[name] = f"existing destination: {dest}"
        else:
            moves[name] = dest
    groups = {}
    for old, new in moves.items():
        groups.setdefault(new.casefold(), []).append(old)
    for group in groups.values():
        if len(group) > 1:
            if set(group) & set(overrides):
                raise ValueError("ambiguous destination for: " + ", ".join(group))
            for old in group:
                review[old] = f"multiple documents map to {moves.pop(old)}"
    return moves, review


def add_index(changes, index, name):
    data = changes.read(index).decode("utf-8-sig")
    rel = posixpath.relpath(name, posixpath.dirname(index))
    if any(unquote(m["url"].strip("<>").split("#")[0]) == rel
           for line in data.splitlines() for m in TARGET.finditer(line)):
        return
    label = re.sub(r"[\[\]\r\n]", " ", PurePosixPath(name).stem)
    entry = f"- [{label}]({quote(rel)})"
    if index == ACTIVE + "/README.md":
        # Add under the live heading even if a custom index ends with a historical section.
        text = changes.read(index).decode("utf-8")
        heading = re.search(r"^## (当前计划|Active plans|Current plans)[ \t]*\r?$", text, re.M | re.I)
        if heading:
            nl = "\r\n" if "\r\n" in text else "\n"
            offset = heading.end() - int(heading[0].endswith("\r"))
            changes.put(index, (text[:offset] + nl + nl + entry + text[offset:]).encode())
            return
        entry = "## 当前计划\n\n" + entry
    changes.append(index, entry)


def integrate_document(changes, dest, source):
    for section in (PRODUCT, DESIGN):
        if dest.startswith(section + "/"):
            add_index(changes, section + "/index.md", dest)
            if b"<!-- harness-status:" not in changes.read(dest):
                changes.append(dest, "<!-- harness-status: pending -->")
            return
    if dest.startswith(REFS + "/"):
        index = REFS + "/index.md"
        if changes.read(index) is None:
            changes.put(index, "# 参考资料\n".encode())
        add_index(changes, index, dest)
    if not dest.startswith((ACTIVE + "/", DONE + "/")):
        return
    if dest.startswith(ACTIVE + "/"):
        add_index(changes, ACTIVE + "/README.md", dest)
    archived = dest.startswith(DONE + "/")
    # Record only the observable migration. Product milestones remain the author's evidence.
    sections = {
        "Progress": "- [x] 已从原归档位置迁入。" if archived else "- [ ] 按原计划核对执行进度。",
        "Surprises & Discoveries": "迁移时保留原稿中的观察记录。",
        "Decision Log": f"原记录位置为 {source}。",
        "Outcomes & Retrospective": "原有验收结果见本文原稿。"}
    headings = set(re.findall(r"^## ([^\r\n]+)", changes.read(dest).decode("utf-8-sig"), re.M))
    for title, body in sections.items():
        if title not in headings:
            changes.append(dest, "## " + title + "\n\n" + body)


def choose_ci(root, names, policy):
    prefix = git(root, "rev-parse", "--show-prefix")
    if prefix and prefix.strip():
        if policy == "github":
            raise ValueError("integrate the containing repository's workflow at its Git root")
        return "parent"
    if policy != "auto":
        return policy
    if any(n.startswith(".github/workflows/") for n in names):
        return "github"
    if any(n in names for n in (".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", ".circleci/config.yml")):
        return "native"
    remote = git(root, "remote", "get-url", "origin") or b""
    return "github" if re.search(rb"(?:@|://|/)github\.com[:/]", remote, re.I) else "local"


def build(root, decisions, policy):
    names = inventory(root)
    moves, review = document_plan(root, names, decisions)
    directories, collections = directory_navigation(names, moves)
    used_directories = set()
    ci = choose_ci(root, names, policy)
    changes = Changes(root)
    compare = []
    for rel, status, data, existing in template_files(root, ci == "github", True, existing_project=bool(names)):
        name = rel.as_posix()
        if status in {"create", "upgrade"}:
            if name == "AGENTS.md" and existing and data.startswith(existing) and b"<!-- harnessess:navigation -->" in existing:
                compare.append(name)
            if name == "docs/plans/active/README.md" and moves:
                data = markdown(data, name, name, moves)
            changes.put(name, data)
        elif status.startswith("keep ("):
            compare.append(name)
    # Merge the standard navigation into a pre-existing collaboration contract once.
    entry = changes.read("AGENTS.md")
    template = (ASSETS / "project/AGENTS.md").read_text(encoding="utf-8")
    if entry.decode("utf-8-sig").splitlines() != template.splitlines() and b"<!-- harnessess:navigation -->" not in entry:
        original = (root / "AGENTS.md").read_bytes() if (root / "AGENTS.md").is_file() else None
        if original and entry.startswith(original) and entry[len(original):].strip() == "[当前工作流已激活功能清单](docs/FEATURES.md)".encode():
            changes.put("AGENTS.md", original)
        changes.append("AGENTS.md", "<!-- harnessess:navigation -->\n## harnessess 项目导航\n\n"
                       + template.split("\n", 1)[1].strip() + "\n<!-- /harnessess:navigation -->")

    references = {}
    literals = {}
    selected = decisions.get("path_literals", {})
    if not isinstance(selected, dict) or not all(isinstance(v, list) for v in selected.values()):
        raise ValueError("path_literals must map files to reviewed locations from the preview")
    choices = {}
    for name, entries in selected.items():
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("action") not in {"keep", "move"}:
                raise ValueError(f"invalid path literal disposition: {name}")
            key = (name, entry.get("line"), entry.get("column"), entry.get("path"))
            if key in choices:
                raise ValueError(f"duplicate path literal disposition: {name}")
            choices[key] = entry["action"]
    seen = set()
    old_names = re.compile("|".join(re.escape(n) for n in sorted(moves, key=len, reverse=True))) if moves else None
    for name in names:
        path = root / name
        suffix = path.suffix.lower()
        if suffix != ".md" and suffix not in SOURCE and path.name not in {"Makefile", "Dockerfile", "Jenkinsfile"}:
            continue
        if not moves:
            break
        data = changes.after[name] if name in changes.after else path.read_bytes()
        dest = moves.get(name, name)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            if any(n.encode() in data for n in moves):
                references[name] = ["inspect non-UTF-8 reference"]
            continue
        if suffix == ".md":
            updated = markdown(data, name, dest, moves, directories, used_directories)
        else:
            # A path-shaped string may be an external identifier. Change only the
            # exact occurrences the agent identified as file consumers in the preview.
            lines = text.splitlines(keepends=True)
            for number, line in enumerate(lines, 1):
                if not old_names.search(line):
                    continue
                def literal(m):
                    raw = m["path"]
                    prefix = "./" if raw.startswith("./") else ""
                    key = raw[len(prefix):]
                    if key not in moves:
                        return m[0]
                    location = {"line": number, "column": m.start("path") + 1, "path": raw}
                    literals.setdefault(name, []).append(location)
                    site = (name, number, location["column"], raw)
                    seen.add(site)
                    if choices.get(site) != "move":
                        return m[0]
                    return m["q"] + prefix + moves[key] + m["q"]
                lines[number - 1] = LITERAL.sub(literal, line)
            updated = "".join(lines).encode()
        if (dest != name or updated != data) and name not in changes.before:
            changes.before[name] = data
        if dest != name:
            changes.modes[dest] = stat.S_IMODE(path.stat().st_mode)
            changes.put(name, None)
        if dest != name or updated != data:
            changes.put(dest, updated)
        hits = [i for i, line in enumerate(updated.decode("utf-8").splitlines(), 1) if old_names.search(line)]
        if hits:
            references[dest] = hits
    if moves and choices.keys() - seen:
        raise ValueError("reviewed path literal changed; preview again")
    for source, dest in moves.items():
        integrate_document(changes, dest, source)
    for folder in sorted(used_directories & collections.keys()):
        index = directories[folder]
        if changes.read(index) is None:
            changes.put(index, "# 文档索引\n".encode())
        for dest in sorted(collections[folder]):
            add_index(changes, index, dest)
    for name in names:
        if name.endswith(".md"):
            for section in (PRODUCT, DESIGN, ACTIVE):
                index = section + ("/README.md" if section == ACTIVE else "/index.md")
                if name.startswith(section + "/") and name != index and not (section == ACTIVE and PurePosixPath(name).name.lower() == "readme.md"):
                    add_index(changes, index, name)

    policy_path = "tools/feature-audit.json"
    suite_path = "tools/harness-suite.json"
    config = json.loads(changes.read(suite_path).decode("utf-8-sig"))
    if config.get("stage") == "pending" or "commands" in decisions:
        commands = decisions["commands"] if "commands" in decisions else detected_suite(root, names)
        existing = config.get("commands", [])
        for group in (existing, commands):
            if not isinstance(group, list) or any(not isinstance(cmd, list) or not cmd or
                    not all(isinstance(arg, str) and arg for arg in cmd) for cmd in group):
                raise ValueError("commands must be arrays of executable arguments")
        combined = list(existing)
        for cmd in commands:
            if cmd not in combined:
                combined.append(cmd)
        if commands and (combined != existing or config.get("stage") != "active"):
            if config.get("stage") != "active":
                config.update(stage="active", reason="")
            config["commands"] = combined
            changes.put(suite_path, (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode())
    return changes, {"moves": moves, "directory_links": {k: directories[k] for k in sorted(used_directories)},
                     "review": review, "path_literals": literals, "references_to_check": references,
                     "unclassified_literals": len(seen - choices.keys()),
                     "compare_existing": compare, "ci": ci, "suite": config,
                     "feature_inventory": json.loads(changes.read(policy_path)).get("inventory"),
                     "files": sorted(changes.after), "preview": changes.digest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--apply", action="store_true", help="apply the previewed migration")
    parser.add_argument("--expect", help="require the same preview hash before writing")
    parser.add_argument("--map", type=Path, help="JSON with optional moves, keep, commands and path_literals")
    parser.add_argument("--ci", choices=["auto", "github", "native", "local"], default="auto")
    args = parser.parse_args()
    try:
        require_capability("project-restructure")
        root = args.root.resolve(strict=True)
        decisions = json.loads(args.map.read_text(encoding="utf-8-sig")) if args.map else {}
        if not isinstance(decisions, dict) or set(decisions) - {"moves", "keep", "commands", "path_literals"}:
            raise ValueError("expected a migration map with moves, keep, commands or path_literals")
        changes, report = build(root, decisions, args.ci)
        if args.expect and args.expect != report["preview"]:
            raise ValueError("preview changed; inspect a fresh preview before applying")
        if args.apply and report["unclassified_literals"]:
            raise ValueError("classify each path_literals occurrence in --map as move or keep before applying")
        if args.apply and changes.after:
            lock = root / ".harnessess-restructure.lock"
            with lock.open("xb"):
                pass
            try:
                report["removed_empty_directories"] = changes.commit()
            finally:
                lock.unlink()
        print(json.dumps(dict(report, applied=args.apply), ensure_ascii=False, indent=2))
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        parser.exit(1, f"restructure: {exc}\n")


if __name__ == "__main__":
    main()
