"""Render the working configuration independently of deployment events."""
from pathlib import Path

from feature_evidence import STORE, cell, entry_description, contract_hash, model_requirement, record_requirement, accepted_model_review, validate_record
from feature_registry import local_file, read_json

INDEX = "tools/active-evidence.json"
DEPLOYED = "docs/DEPLOYED_FEATURES.md"


def active_mode(root):
    return (root / INDEX).is_file() or (root / DEPLOYED).is_file()


def archived_sources(receipt, page):
    """Older receipts store the deployment's gate-source links only in its original page."""
    import re
    from urllib.parse import unquote
    saved = (receipt or {}).get("gate_sources")
    if saved is not None:
        if not isinstance(saved, dict) or set(saved) != set(receipt["features"]):
            raise ValueError("invalid deployment gate sources")
        for paths in saved.values():
            if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                raise ValueError("invalid deployment gate source paths")
        return saved
    result = {}
    for line in page.splitlines():
        match = re.search(r"\| `([a-z][a-z0-9._-]*) = true` · ([^|]+) \|", line)
        if match:
            result[match[1]] = [unquote(path) for path in re.findall(r"\[配置\d+\]\(\.\./([^()]+)\)", match[2])]
    return result


def active_view(root, rows, flags, runner):
    evidence = read_json(local_file(root, INDEX))
    if not isinstance(evidence, dict):
        raise ValueError(f"{INDEX}: expected evidence keyed by feature")
    lines = ["# 当前工作流已激活功能清单", "", "<!-- harness-active-features -->", "",
             "按当前仓库的功能配置生成。运行 `python tools/verify_behavior.py activate` 更新入口实录与清单。", "",
             "| 已激活功能与用户入口 | 功能开关 | 验证与交付 |", "| --- | --- | --- |"]
    reviews, gaps = [], []
    policy = read_json(local_file(root, "tools/feature-audit.json"))
    sources = {src: read_json(local_file(root,src)) for src in policy["sources"]}
    for key, row in sorted(rows.items()):
        if (row.get("gate", True) and not flags.get(row.get("scenario_of", key))) or row["state"] not in {"released","withdrawing"}:
            continue
        config = " · ".join(f"[配置](../{src})" for src, values in sources.items() if row.get("scenario_of", key) in values)
        cmd = f"python tools/review_gates.py run --feature {row.get('scenario_of', key)}"
        attachments, judgment, observed = [], None, ""
        info = evidence.get(key)
        rule = model_requirement(key, row)
        if info is not None:
            if not isinstance(info, dict) or not isinstance(info.get("digest"), str):
                raise ValueError(f"{key}: invalid active evidence reference")
            sha = info["digest"]
            prefix = f"{STORE}/{key}/{sha}"
            record = validate_record(root, prefix, key, sha, row, "workflow", "active", runner, root, require_current=False)
            if record.get("evidence_version") == 2 and record["contract"] == contract_hash(root, row, runner) and record["definition"] == row:
                rule = record_requirement(key, record)
                attachments = [f"{prefix}/{name}" for name in sorted(record["files"])]
                observed = record["states"]["on"][-1]["result"]
                if rule and info.get("model_review"):
                    judgment = accepted_model_review(key, rule, info, record["files"])
        if not attachments or (rule and not judgment):
            gaps.append(key)
        status = "入口实录待更新" if not attachments else "等待模型补验" if rule and not judgment else "验收通过"
        links = " · ".join(f"[{Path(a).name}]({a.removeprefix('docs/')})" for a in attachments)
        method = entry_description(row)
        config = f"`{row.get('scenario_of', key)} = true` · {config}" if row.get("gate", True) else "常驻"
        evidence_text = f"{status} · {links}" if links else status
        if judgment:
            evidence_text += f" · {cell(judgment['criterion'])} · {cell(judgment['observation'])}"
        lines.append(f"| **{cell(row['name'])}** · {cell(row['entry'])} | {config} | "
                     f"{method}[脚本](../{row['probe']}) · {evidence_text}<br>复跑 `{cmd}` |")
        reviews.append(dict(feature=key,entry=row["entry"],method=row["method"],surface=row["surface"],
                            artifacts=attachments,observed=observed,by="自动入口验收",acceptance_mode="script-plus-model" if rule else "script",
                            model_check=rule,model_review=judgment,candidate_method_changed=not bool(attachments)))
    if not reviews:
        lines += ["", "当前没有已激活的功能。"]
    lines += ["", "[功能登记](../tools/feature-catalog.json) · [最近一次确认的部署](DEPLOYED_FEATURES.md)", ""]
    return "\n".join(lines), reviews, gaps
