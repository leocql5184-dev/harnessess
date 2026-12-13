"""Human-readable observations from this delivery's regression runs and interface captures."""

import base64
import difflib
import hashlib
import html
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from feature_evidence import decode_media, digest, meaningful
from feature_registry import local_file, read_json
from verify_behavior import git, inside


CACHE = ".harnessess/deliveries"
SURFACES = {"ui", "ui-flow", "cli", "api", "job", "regression"}
MEDIA = {"ui": {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webm": "video/webm", ".mp4":"video/mp4", ".gif":"image/gif"},
         "ui-flow": {".gif": "image/gif", ".mp4": "video/mp4", ".webm": "video/webm"}}


def report_path(root, name):
    key = hashlib.sha256(name.encode()).hexdigest()[:20]
    return inside(root, f"{CACHE}/{key}.html")


def working_state(root):
    """Bind reports to the revision, local edits and untracked deliverables."""
    state = hashlib.sha256()
    try:
        head = git(root, "rev-parse", "--verify", "HEAD").strip()
        state.update(head.encode())
        patch = subprocess.run(["git", "-C", str(root), "diff", "--relative", "--binary", "--no-ext-diff",
                                "--no-textconv", "--no-renames", head, "--", ".", ":(exclude).harnessess"],
                               check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        state.update(patch.stdout)
        names = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").split("\0")
    except (OSError, ValueError):
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    for name in sorted(set(names) - {""}):
        if {".git", ".harnessess", "__pycache__"} & set(Path(name).parts):
            continue
        path = root / name
        state.update(name.encode() + b"\0")
        if path.is_symlink():
            state.update(os.readlink(path).encode())
        elif path.is_file():
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    state.update(block)
    return state.hexdigest()


def current_report(root, name, state):
    artifact = report_path(root, name)
    stamp = inside(root, artifact.relative_to(root).with_suffix(".state").as_posix())
    if artifact.is_file() and stamp.is_file():
        expected = state + " " + digest(artifact.read_bytes())
        if stamp.read_text(encoding="utf-8") == expected:
            return artifact


def prepare_cache(root):
    inside(root, CACHE).mkdir(parents=True, exist_ok=True)
    ignore = inside(root, CACHE + "/.gitignore")
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")


def save_report(root, name, title, body):
    prepare_cache(root)
    target = report_path(root, name)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    page = ('<!doctype html><html lang="zh"><meta charset="utf-8"><title>' + html.escape(title)
            + '</title><style>body{font:16px/1.5 system-ui;margin:2em auto;padding:0 1em;max-width:70em}'
            'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f3f5;padding:1em}'
            'img,video{max-width:100%;max-height:72vh}</style><h1>' + html.escape(title)
            + '</h1><p>' + now + '</p>' + body + '</html>')
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as temp:
        pending = Path(temp.name)
    try:
        raw = page.encode("utf-8")
        pending.write_bytes(raw)
        os.replace(pending, target)
        stamp = inside(root, target.relative_to(root).with_suffix(".state").as_posix())
        pending.write_text(working_state(root) + " " + digest(raw), encoding="utf-8")
        os.replace(pending, stamp)
    finally:
        pending.unlink(missing_ok=True)
    print("Delivery evidence: " + str(target))
    return target


def receipt_report(root, path):
    # Independent reviews are appended after the work and its evidence have been inspected.
    data = read_json(local_file(root, path))
    data.pop("reviews", None)
    return path + "#" + digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())


def historical(root, receipt, data):
    """Only an unchanged receipt actually recorded before this verifier existed can be replayed."""
    if "evidence" in data:
        return False
    name = receipt.relative_to(root).as_posix()
    try:
        revision = git(root, "log", "-1", "--format=%H", "--", name).strip()
        if not revision or git(root, "ls-tree", "-r", "--name-only", revision, "--",
                               "tools/delivery_evidence.py", "skills/harnessess/assets/project/tools/delivery_evidence.py").strip():
            return False
        prefix = git(root, "rev-parse", "--show-prefix").strip()
        return json.loads(git(root, "show", f"{revision}:{prefix}{name}")) == data
    except (OSError, ValueError):
        return False


def visual(root, receipt, key, phase, surface, attachment):
    if not isinstance(attachment, dict) or not meaningful(attachment.get("observed")):
        raise ValueError(f"{key}: {phase} needs an attachment and a specific observed result")
    path = local_file(root, attachment.get("file"))
    folder = inside(root, f"docs/evidence/changes/{receipt.stem}/{key}")
    mime = MEDIA[surface].get(path.suffix)
    if path.parent != folder or path.stem != phase or not mime:
        raise ValueError(f"{key}: expected {phase} {surface} media in {folder.relative_to(root)}")
    raw = path.read_bytes()
    if digest(raw) != attachment.get("sha256"):
        raise ValueError(f"{key}: {phase} attachment digest changed")
    decode_media(path)
    url = "data:" + mime + ";base64," + base64.b64encode(raw).decode("ascii")
    media = f'<video controls src="{url}"></video>' if mime.startswith("video") else f'<img alt="{phase}" src="{url}">'
    return html.escape(attachment["observed"]) + "<br>" + media


def check_visual_origin(key, phase, attachment, runs, rule, row, data):
    review = rule.get("visual_review")
    if (not isinstance(review, dict) or not meaningful(review.get("by")) or not meaningful(data.get("implementer"))
            or review["by"].strip().casefold() == data["implementer"].strip().casefold() or not meaningful(review.get("reference"))
            or review.get("criterion") != row["expect"] or review.get("verdict") != "pass"
            or review.get(phase) != attachment["sha256"] or not meaningful(review.get("observed"))):
        raise ValueError(f"{key}: {phase} needs matching capture output or visual review of this artifact")
    return html.escape(f'{review["by"]} · {review["reference"]} · {review["observed"]}')


def evidence_body(root, receipt, data, selected, observations, base):
    from evidence_contract import screenshot_suffices
    keys = data.get("change") or data["preserve"]
    rules = data.get("evidence", {})
    if not isinstance(rules, dict) or set(rules) - set(selected):
        raise ValueError("evidence must describe selected scenarios")
    registered = set()
    if data.get("features") and (root / "tools/feature-catalog.json").is_file():
        catalog = read_json(local_file(root, "tools/feature-catalog.json"))
        registered = {catalog[k]["surface"] for k in data["features"] if k in catalog}
    # An existing feature's known entry can supply the medium for old automation.
    inferred = next(iter(registered)) if len(registered) == 1 else None
    surfaces = set()
    parts = ["<p>基线 " + html.escape(base or "不可用") + "</p>"]
    for key in dict.fromkeys([*keys, *rules]):
        row = selected[key]
        rule = rules.get(key, {})
        declared = row.get("surface")
        if not isinstance(rule, dict):
            raise ValueError(f"{key}: invalid evidence declaration")
        if row.get("interaction") and rule.get("interaction",row["interaction"]) != row["interaction"]:
            raise ValueError(f"{key}: evidence conflicts with the scenario interaction")
        interaction = rule.get("interaction", row.get("interaction"))
        surface = rule.get("surface", declared or inferred)
        if surface not in SURFACES or (declared and declared != surface):
            raise ValueError(f"{key}: declare work-specific evidence matching the scenario surface")
        if surface == "regression" and row["kind"] != "preserve":
            raise ValueError(f"{key}: a changed behavior needs evidence from its actual entry")
        if surface in {"api","job"}:
            raw = data.get("acceptance_artifacts", {}).get(key, [])
            allowed = {"http-exchange","state-readback","event-chain","product-output","automation-trace"}
            if not any(item["kind"] in allowed for item in raw):
                raise ValueError(f"{key}: attach original {surface} evidence of the operation and final result")
        surfaces.add(surface)
        gap = rule.get("before_gap") or data.get("baseline_gap")
        parts.extend(("<h2>" + html.escape(key) + "</h2>", "<p>" + html.escape(row["expect"]) + "</p>"))
        if gap:
            if not meaningful(gap):
                raise ValueError(f"{key}: explain the unavailable baseline")
            parts.append("<p>旧版证据缺口：" + html.escape(gap) + "</p>")
        # Older receipts bind each reviewed image to the public entry in acceptance_artifacts.
        # verify_cases has already enforced the media type, phases and independent review.
        if (surface in MEDIA and not any(field in rule for field in ("before", "after", "visual_review"))
                and key in data.get("acceptance_artifacts", {})):
            via = row.get("entry", {}).get("via") or row.get("manual")
            for item in data["acceptance_artifacts"][key]:
                if item["kind"] not in {"screenshot", "recording"} or (via and item["entry"] != via):
                    continue
                path = local_file(root, item["file"])
                raw = path.read_bytes()
                if digest(raw) != item["sha256"]:
                    raise ValueError(f"{key}: reviewed attachment changed")
                # The recording requirement is checked separately. A flow can also
                # include independently reviewed screenshots of the final state.
                mime = MEDIA["ui"][path.suffix.lower()]
                url = "data:" + mime + ";base64," + base64.b64encode(raw).decode("ascii")
                title = "修改前" if item.get("phase") == "before" else "修改后"
                parts.append(f"<h3>{title}</h3>" + html.escape(item["review"]["observed"]))
                parts.append(f'<video controls src="{url}"></video>' if mime.startswith("video") else
                             f'<img alt="{title}" src="{url}">')
            continue
        for phase, title in (("before", "修改前"), ("after", "修改后")):
            runs = observations.get(key, {}).get(phase, [])
            if surface in MEDIA:
                attachment = rule.get(phase)
                if phase == "before" and not attachment and surface == "ui" and interaction == "single-step" and rule.get("comparison", row.get("comparison")) is not True:
                    continue
                if (phase == "before" and not attachment and (gap or row["kind"] == "preserve")
                        and not rule.get("comparison", row.get("comparison"))):
                    continue
                if (surface == "ui" and not screenshot_suffices(dict(surface=surface, interaction=interaction)) and attachment
                        and Path(attachment.get("file","")).suffix.lower() not in MEDIA["ui-flow"]):
                    raise ValueError(f"{key}: interactive UI requires a recording of the real operation")
                parts.append(f"<h3>{title}</h3>" + visual(root, receipt, key, phase, surface, attachment))
                parts.append("<p>" + check_visual_origin(key, phase, attachment, runs, rule, row, data) + "</p>")
                if (phase == "after" and row["kind"] == "change" and rule.get("before")
                        and rule["before"]["sha256"] == attachment["sha256"]):
                    raise ValueError(f"{key}: identical before and after media for a changed result")
            elif runs:
                parts.append(f"<h3>{title}</h3>")
                for run in runs:
                    command = json.dumps(run["command"], ensure_ascii=False)
                    parts.append("<pre>" + html.escape(command + f"\nexit {run['exit']}\n" + run["output"]) + "</pre>")
                if surface != "regression" and not any(meaningful(run["output"]) for run in runs):
                    raise ValueError(f"{key}: capture actual input and output for the {surface} entry")
            elif phase == "after" and key in data.get("manual_evidence", {}):
                proof = data["manual_evidence"][key]
                parts.append(f"<h3>{title}</h3><pre>" + html.escape(row["manual"] + "\n" + proof["quote"]) + "</pre>")
            elif phase != "before" or not (gap or row["kind"] == "preserve"):
                raise ValueError(f"{key}: missing {phase} observation or documented baseline gap")
    if not registered.intersection(MEDIA) <= surfaces:
        raise ValueError("missing visual evidence for the affected feature surface")
    return "".join(parts)


def documentation_report(root, base, illustrated=()):
    """Render actual text changes, including untracked and deleted documents, on docs-only deliveries."""
    report_path(root, "documents:" + (base or "")).unlink(missing_ok=True)
    tracked = git(root, "diff", "--relative", "--name-only", "--no-renames", "-z", base, "--", ".") if base else git(root, "ls-files", "-z")
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    prefix = git(root, "rev-parse", "--show-prefix").strip()
    body = []
    for name in sorted(set((tracked + untracked).split("\0")) - {""}):
        if name.startswith((".harnessess/", "docs/exec-plans/changes/", "docs/evidence/")):
            continue
        if name in illustrated:
            continue
        path = inside(root, name)
        if path.is_dir():
            continue
        previous = []
        if base and git(root, "ls-tree", "--name-only", base, "--", name).strip():
            previous = git(root, "show", f"{base}:{prefix}{name}").splitlines(keepends=True)
        try:
            current = path.read_text(encoding="utf-8-sig").splitlines(keepends=True) if path.is_file() else []
            if any("\0" in line for line in previous + current):
                raise ValueError("binary content")
        except (UnicodeError, ValueError) as exc:
            raise ValueError(f"{name}: link this binary document to visual evidence via documents") from exc
        patch = "".join(difflib.unified_diff(previous, current, "before/" + name, "after/" + name))
        if patch:
            body.append("<pre>" + html.escape(patch) + "</pre>")
    if body:
        return save_report(root, "documents:" + (base or ""), "文档修改对照", "".join(body))
