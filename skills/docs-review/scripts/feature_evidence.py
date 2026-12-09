"""Validate immutable release evidence and render the current public inventory. Read-only."""

import hashlib
import html
import json
import re
import struct
import textwrap
import zlib
from pathlib import Path
from urllib.parse import quote, urlsplit

from feature_registry import KEY, LEDGER, local_file, read_json

CATALOG = "tools/feature-catalog.json"
CURRENT = "tools/current-release.json"
STORE = "docs/evidence/features"
MEDIA = {"screenshot.png", "screenshot.jpg", "recording.gif", "recording.webm", "recording.mp4"}
HASH = re.compile(r"[a-f0-9]{64}")


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def meaningful(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().casefold() not in {
        "todo", "tbd", "pass", "passed", "ok", "success", "true", "false", "通过", "待补充"}


def catalog_rows(root):
    rows = read_json(local_file(root, CATALOG))
    if not isinstance(rows, dict):
        raise ValueError(f"{CATALOG}: expected an object keyed by feature ID")
    for key, row in rows.items():
        if not KEY.fullmatch(key) or not isinstance(row, dict):
            raise ValueError(f"invalid feature registration: {key}")
        if row.get("state") not in {"released", "development", "withdrawing", "retired"} or not meaningful(row.get("name")):
            raise ValueError(f"{key}: expected a name and lifecycle state")
        if row["state"] == "retired":
            continue
        for field in ("probe", "entry", "method", "on", "off"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{key}: missing {field}")
        if (not meaningful(row["method"]) or not meaningful(row["entry"]) or row["on"] == row["off"]
                or any(len(row[k].splitlines()) != 1 for k in ("on", "off"))
                or row.get("surface") not in {"ui", "ui-flow", "cli", "api", "job"}):
            raise ValueError(f"{key}: describe the real entry, method, surface and distinct outcomes")
        paths = row.get("inputs", [])
        if not isinstance(paths, list):
            raise ValueError(f"{key}: inputs must be repository files")
        for path in [row["probe"], *paths]:
            local_file(root, path)
    return rows


def contract_hash(root, row, runner):
    fields = {k: v for k, v in row.items() if k != "state"}
    files = {p: digest(local_file(root, p).read_bytes().replace(b"\r\n", b"\n"))
             for p in [row["probe"], *row.get("inputs", [])]}
    return digest(encode([fields, files, runner]))


def validate_trace(steps):
    if not isinstance(steps, list) or not steps or any(
        not isinstance(step, dict) or not meaningful(step.get("action")) or not meaningful(step.get("result"))
        for step in steps
    ):
        raise ValueError("trace.json needs real actions and observed results")


def preview(key, states):
    """GitHub-renderable terminal/contact sheet constructed from the probe's actual observations."""
    lines = [(key, "#ffffff")]
    for state in ("on", "off"):
        lines.append((f"GATE {state.upper()}", "#9edbb3" if state == "on" else "#f4c78c"))
        for step in states[state]:
            for content, color in [(step["action"], "#9ec9ff"), (step["result"], "#e5eaf1")]:
                for line in re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", content).splitlines():
                    lines.extend((part, color) for part in textwrap.wrap(line, 86) or [""])
    height = 34 + len(lines) * 23
    body = "".join(f'<text x="20" y="{28+i*23}" fill="{color}">{html.escape(line)}</text>\n'
                   for i, (line, color) in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="940" height="{height}" viewBox="0 0 940 {height}">'
            f'<rect width="100%" height="100%" fill="#172330"/><g font-family="monospace" font-size="15">'
            f'{body}</g></svg>\n').encode()


def valid_png(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    pos = 8
    pixels = False
    while pos + 12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or zlib.crc32(data[pos + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
            return False
        if pos == 8 and (tag != b"IHDR" or size != 13 or min(struct.unpack_from(">II", data, pos + 8)) <= 1):
            return False
        pixels |= tag == b"IDAT" and size > 0
        pos = end + 4
        if tag == b"IEND":
            return size == 0 and pixels and pos == len(data)
    return False


def animated_gif(data):
    if len(data) < 14 or data[:6] not in (b"GIF87a", b"GIF89a") or min(struct.unpack_from("<HH", data, 6)) <= 1:
        return False
    def palette_size(flag):
        return 3 * (2 << (flag & 7)) if flag & 128 else 0
    pos = 13 + palette_size(data[10])
    frames = 0
    while pos < len(data):
        block = data[pos]
        pos += 1
        if block == 0x3b:
            return pos == len(data) and frames > 1
        if block == 0x2c and pos + 9 < len(data):
            pos += 10 + palette_size(data[pos + 8])
            frames += 1
        elif block == 0x21:
            pos += 1
        else:
            return False
        while pos < len(data) and data[pos]:
            pos += data[pos] + 1
        pos += 1
    return False


def media_ok(name, data):
    if name.endswith(".png"):
        return valid_png(data)
    if name.endswith(".jpg"):
        return len(data) > 32 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    if name.endswith(".gif"):
        return animated_gif(data)
    if name.endswith(".mp4"):
        return len(data) > 32 and data[4:8] == b"ftyp" and b"mdat" in data
    return len(data) > 32 and data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:256]


def validate_record(root, prefix, key, expected, row, version, target, runner, project, require_current=True):
    if not HASH.fullmatch(str(expected)):
        raise ValueError(f"{key}: invalid evidence digest")
    record = read_json(local_file(root, f"{prefix}/record.json"))
    if not isinstance(record, dict) or digest(encode(record)) != expected:
        raise ValueError(f"{key}: evidence record changed")
    if ((record.get("feature"), record.get("version"), record.get("target")) != (key, version, target)
            or not isinstance(record.get("definition"), dict)
            or require_current and record.get("contract") != contract_hash(project, row, runner)):
        raise ValueError(f"{key}: stale evidence for this version, target or test method")
    definition = record["definition"]
    if (require_current and definition != row or
            not all(meaningful(definition.get(k)) for k in ("name", "entry", "method", "probe")) or
            not all(isinstance(definition.get(k), str) and definition[k] for k in ("on", "off")) or
            definition.get("surface") not in {"ui", "ui-flow", "cli", "api", "job"}):
        raise ValueError(f"{key}: invalid or mismatched captured definition")
    row = definition
    states, files = record.get("states"), record.get("files")
    if not isinstance(states, dict) or not isinstance(files, dict) or "terminal.svg" not in files:
        raise ValueError(f"{key}: incomplete evidence")
    for state in ("on", "off"):
        validate_trace(states.get(state))
    if [s["result"] for s in states["on"]] == [s["result"] for s in states["off"]]:
        raise ValueError(f"{key}: identical visible results in both states")
    if set(files) - MEDIA - {"terminal.svg"}:
        raise ValueError(f"{key}: unknown attachment")
    for name, sha in files.items():
        raw = local_file(root, f"{prefix}/{name}").read_bytes()
        if digest(raw) != sha or (name in MEDIA and not media_ok(name, raw)):
            raise ValueError(f"{key}: invalid or changed artifact {name}")
    if files["terminal.svg"] != digest(preview(key, states)):
        raise ValueError(f"{key}: visual report does not match its observations")
    if row["surface"].startswith("ui") and not (files.keys() & MEDIA):
        raise ValueError(f"{key}: UI evidence requires a screenshot or recording")
    if row["surface"] == "ui-flow" and (len(states["on"]) < 2 or not any(n.startswith("recording.") for n in files)):
        raise ValueError(f"{key}: multi-step UI evidence requires a recording")
    return record


def receipt_fields(receipt):
    if (not isinstance(receipt, dict) or receipt.get("status") != "success"
            or not all(meaningful(receipt.get(k)) for k in ("target", "version", "reference"))
            or not isinstance(receipt.get("features"), dict)):
        raise ValueError("a successful deployment receipt with target, version, reference and features is required")
    link = urlsplit(receipt["reference"])
    if link.scheme != "https" or not link.netloc or re.search(r"[\s<>()[\]]", receipt["reference"]):
        raise ValueError("use the HTTPS URL of the successful deployment or installation record")


def cell(value):
    return html.escape(value).replace("|", "&#124;").replace("\n", " ").replace("[", "&#91;").replace("]", "&#93;")


def current_view(root, rows, flags, runner, receipt, evidence_root=None):
    """Derive membership only from a successful deployment. Invalid rows stop publication."""
    lines = ["# 当前上线功能清单", "", "<!-- harness-current-release -->", ""]
    features = {}
    if receipt is not None:
        receipt_fields(receipt)
        features = receipt["features"]
        lines += [f"发布目标 **{cell(receipt['target'])}** · 版本 **{cell(receipt['version'])}** · "
                  f"[发布记录]({receipt['reference']})", ""]
    released = {key for key, row in rows.items() if row["state"] == "released"}
    serving = released | {key for key, row in rows.items() if row["state"] == "withdrawing"}
    if set(features) - serving or (evidence_root is not None and set(features) != released):
        raise ValueError(f"confirmed deployment and released registrations differ: {sorted(set(features) ^ released)}")
    lines += ["| 当前上线功能和用户入口 | 发布开关 | 验证测试和可视化交付 |", "| --- | --- | --- |"]
    reviews = []
    policy = read_json(local_file(root, "tools/feature-audit.json"))
    from feature_registry import gate_values
    sources = {name: gate_values(local_file(root, name)) for name in policy["sources"]}
    for key, info in sorted(features.items()):
        if not isinstance(info, dict) or not meaningful(info.get("by")) or not meaningful(info.get("observed")):
            raise ValueError(f"{key}: record who inspected the artifact and the actual observed outcome")
        if flags.get(key) is not True:
            raise ValueError(f"{key}: released gate is off")
        row = rows[key]
        sha = info.get("digest")
        prefix = f"{key}/{sha}"
        relative = f"{STORE}/{prefix}"
        record = validate_record(evidence_root or root, prefix if evidence_root else relative, key, sha,
                                 row, receipt["version"], receipt["target"], runner, root, require_current=evidence_root is not None)
        changed = record["contract"] != contract_hash(root, row, runner)
        row = record["definition"]
        destination = relative.removeprefix("docs/")
        attachments = [f"[{'终端实录' if n == 'terminal.svg' else '查看 '+n.split('.')[0]}]({destination}/{n})"
                       for n in sorted(record["files"])]
        links = " · ".join(f"[配置{idx}](../{quote(src)})" for idx, src in enumerate(
            (src for src, values in sources.items() if key in values), 1))
        lines.append(f"| **{cell(row['name'])}** · {cell(row['entry'])} | `{key} = true` · {links} | "
                     f"{cell(row['method'])} 开启预期「{cell(row['on'])}」，关闭预期「{cell(row['off'])}」。[验收脚本](../{quote(row['probe'])}) · {' · '.join(attachments)} |")
        reviews.append(dict(feature=key, entry=row["entry"], method=row["method"], surface=row["surface"],
                            artifacts=[relative + "/" + n for n in record["files"]], observed=info["observed"], by=info["by"],
                            candidate_method_changed=changed))
    if not features:
        lines += ["", "当前发布记录中有 0 项已上线功能。"]
    lines += ["", "登记开发和退役功能、复跑开关两态的方法见[功能登记](../tools/feature-catalog.json)。", ""]
    lines += ["复跑单项时，在项目根执行以下命令，将 ID、版本、目标替换为本项目值。", "",
              "```shell", "python tools/verify_behavior.py capture --feature ID --version VERSION --target TARGET --out .harnessess/evidence", "```", ""]
    return "\n".join(lines), reviews
