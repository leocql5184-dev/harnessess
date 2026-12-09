"""Track reviewed public promises by paragraph, so new wording needs a fresh decision."""
import hashlib
import json
import re
from pathlib import Path

MANIFEST = "tools/public-claims.json"
ACTIVE_WORDS = re.compile(r"已上线|现已提供|已激活|现在可以|当前支持|现支持|\bis (?:now )?(?:available|enabled|live)\b|\bnow supports\b", re.I)


def paragraphs(text):
    block, start, fence = [], 0, ""
    for number, line in enumerate([*text.splitlines(), ""], 1):
        stripped = line.strip()
        marker = re.match(r"^(`{3,}|~{3,})", stripped)
        if marker:
            if not fence:
                fence = marker[1]
            elif stripped.startswith(fence) and not stripped[len(fence):].strip():
                fence = ""
            stripped = ""
        elif fence:
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            if block:
                value = " ".join(block)
                yield start, hashlib.sha256(value.encode()).hexdigest(), value
                block = []
            if len(heading[1]) > 1 or ACTIVE_WORDS.search(heading[2]):
                yield number, hashlib.sha256(stripped.encode()).hexdigest(), stripped
            continue
        if stripped.startswith("<!--"):
            stripped = ""
        if stripped:
            if not block:
                start = number
            block.append(stripped)
        elif block:
            value = " ".join(block)
            yield start, hashlib.sha256(value.encode()).hexdigest(), value
            block = []


def public_inventory(root, rows):
    from feature_registry import local_file, read_json
    catalog = read_json(local_file(root, MANIFEST))
    if not isinstance(catalog, dict):
        raise ValueError(f"{MANIFEST}: expected reviewed pages")
    paths = {p.relative_to(root).as_posix() for pattern in ("README*", "docs/user-guide/**/*.md",
             "docs/user-guides/**/*.md", "docs/product-specs/**/*.md", "skills/*/SKILL.md") for p in root.glob(pattern)
             if p.is_file() and (p.suffix.lower() in {".md", ".rst", ".txt"} or p.name == "README")}
    guide_paths = {p.relative_to(root).as_posix() for parent in (root, root / "docs") if parent.is_dir()
                   for p in parent.glob("*.md") if re.fullmatch(r"(?:user[-_ ]?guide|usage|getting[-_]started)", p.stem, re.I)}
    paths.update(guide_paths)
    paths.update(catalog)
    errors = []
    for name in sorted(paths):
        reviewed = catalog.get(name, {})
        if not isinstance(reviewed, dict):
            raise ValueError(f"{name}: expected paragraph decisions")
        page = local_file(root, name).read_text(encoding="utf-8-sig")
        if name.startswith("skills/") and name.endswith("/SKILL.md"):
            feature = re.search(r"(?m)^name:\s*([\w-]+)\s*$", page)
            if feature and not any(row["state"] in {"released", "withdrawing"} and (feature[1] == key or feature[1] in row.get("skills", [])) for key, row in rows.items()):
                errors.append(f"{name}: public skill {feature[1]} has no registered feature")
        strict = name in guide_paths or name.startswith(("README", "docs/user-guide", "docs/user-guides")) or (name in catalog and not name.startswith(("docs/product-specs/", "skills/")))
        for line, key, value in paragraphs(page):
            if not strict and not ACTIVE_WORDS.search(value):
                continue
            decision = reviewed.get(key)
            if decision is None:
                errors.append(f"{name}:{line}: unreviewed public claim {key} {value[:100]}")
                continue
            if not isinstance(decision, list) or not all(isinstance(v,str) for v in decision):
                raise ValueError(f"{name}:{line}: expected a list of feature IDs")
            if not decision and ACTIVE_WORDS.search(value):
                errors.append(f"{name}:{line}: activation claim needs a feature ID")
            for ident in decision:
                if ident not in rows or rows[ident]["state"] not in {"released","withdrawing"}:
                    errors.append(f"{name}:{line}: public claim has no active feature: {ident}")
    return errors
