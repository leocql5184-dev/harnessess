"""Render the verified terminal artifacts for the most recent dot review, without drawing a dot."""
from datetime import datetime, timezone, timedelta
from html import escape
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".harnessess/evidence"
KEY = "desktop-indicator"
SCRIPTS = ROOT / "skills/harnessess/scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "skills/docs-review/scripts"))
sys.path.insert(0, str(SCRIPTS))
from feature_evidence import validate_record
from feature_registry import local_file, read_json
from release_features import replace, writable
from workflow_activity import STAGES

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f4f6f9;color:#192e3d;font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
main{margin:auto;max-width:1140px;padding:32px 3%}h1{font-size:30px;margin:.2em 0}
h2{font-size:20px;margin:0 0 10px}p{margin:.35em 0 1em}section{background:white;border:1px solid #dce4ea;border-radius:14px;padding:22px;margin:22px 0}
small,footer{color:#536779}strong{color:#145e56}a{color:#135887;margin-right:18px}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap}
th,td{border-bottom:1px solid #e6ebef;padding:10px 8px;text-align:left}th{background:#eef3f7}code,pre{font-family:Consolas,monospace}
pre{background:#f1f5f9;padding:12px;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}
.warn{color:#92400e}.error{color:#9a1c1c}footer{overflow-wrap:anywhere}
"""
SOURCES = {"switch": "工作流开关", "scope": "范围评估", "start": "进程启动", "exit": "进程退出",
           "mark": "手动标记", "interrupted": "中断"}


def observe():
    if os.name != "nt":
        return dict(observed=False, reason="当前系统没有 Windows 桌面")
    try:
        result = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File",
                                 str(SCRIPTS / "desktop/observe.ps1")],
                                capture_output=True, encoding="utf-8", timeout=20, check=True)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return dict(observed=False, reason="Windows 观察未完成 · " + type(exc).__name__)


def windows_readback(sample):
    if not sample.get("observed"):
        return "未观察到窗口", sample["reason"], False
    labels = {"harnessess · " + text: stage for stage, text in STAGES.items()}
    labels["harnessess · 已启用 · 当前步骤未知"] = "unknown-step"
    stage = labels.get(sample["description"])
    color = sample["center"]
    bounds = f'窗口 {sample["width"]} × {sample["height"]}，左上角 ({sample["left"]}, {sample["top"]})'
    if not stage or not color:
        return "部分观察", f"{bounds}。文字或像素不可读，未核实两者是否一致。", False
    expected = {"ready":"#C4A7E7", "off":"#A0A5A9", "unknown":"#7688AD"}.get(stage, "#189763")
    return ("文字与圆心像素一致" if color == expected else "圆心像素不符",
            f'{sample["description"]}。{bounds}。实测 {color}，预期 {expected}。', color != expected)


def original(data):
    return escape(json.dumps(data, ensure_ascii=False, indent=2))


def timeline(folder, record, side):
    raw = read_json(local_file(folder, side + "-terminal-session.json"))["commands"]
    replies = [json.loads(c["stdout"]) for c in raw if c["argv"][-1] == "--inspect" and not c["exit"]]
    logs = [json.loads(c["stdout"]) for c in raw if c["argv"][-1] == "events" and not c["exit"]]
    steps = [s for s in record["states"][side] if "monitor" in s]
    events = [s["event"] for s in steps if s["event"]]
    if not events or replies != [s["monitor"] for s in steps] or logs != [events]:
        raise ValueError("terminal readbacks and event trace disagree")
    lines = []
    for step in steps:
        event, reply = step["event"], step["monitor"]
        when = "另一个会话"
        if event:
            when = datetime.fromtimestamp(event["ts"], timezone(timedelta(hours=8))).strftime("%H:%M:%S.%f")[:-3]
        code = event["code"] if event else None
        cells = [when, step["action"], SOURCES[event["source"]] if event else "会话隔离",
                 event["stage"] if event else "—", str(code) if code is not None else "—",
                 reply.get("color", "—"), reply.get("text", "监视器关闭，无显示回复")]
        lines.append("<tr>" + "".join("<td>" + escape(v) + "</td>" for v in cells) + "</tr>")
    return ('<div class="scroll"><table><thead><tr><th>时间 UTC+8</th><th>操作</th><th>来源</th>'
            '<th>核心状态</th><th>退出码</th><th>协议颜色</th><th>监视器返回文字</th></tr></thead>'
            '<tbody>' + "".join(lines) + '</tbody></table></div>')


PENDING = ('<!doctype html><meta charset="utf-8"><title>圆点验收</title>'
           '本轮未完成或原件不可用，请查看<a href="index.html">验收原件</a>。').encode()


def invalidate():
    target = writable(OUT, "indicator.html")
    if not target.exists():
        return None
    previous = target.read_bytes()
    if previous == PENDING:
        return None
    if "<title>圆点验收 · 事件与读回</title>".encode() not in previous[:260]:
        raise ValueError("refusing to replace an unrelated indicator.html")
    replace(target, PENDING)
    return previous


def run_with_report(run, options):
    selected = [a.split("=", 1)[1] for a in options if a.startswith("--feature=")]
    selected.extend(b for a, b in zip(options, options[1:]) if a == "--feature")
    if "--release" in options or (selected and KEY not in selected) or "--help" in options:
        return run()
    previous = invalidate()
    result = run()
    if result or not (OUT / "bundle.json").is_file():
        return result
    bundle = read_json(local_file(OUT, "bundle.json"))
    if KEY in bundle.get("selected", []):
        if bundle["results"][KEY].get("id") != bundle.get("id"):
            raise ValueError("missing fresh indicator evidence")
        render()
    elif previous:
        # An incremental run can leave this scenario untouched. Retain its actual observation.
        info = bundle["results"].get(KEY, {})
        if info.get("status") == "passed" and info.get("digest") and info["digest"].encode() in previous:
            replace(writable(OUT, "indicator.html"), previous)
    return result


def render(windows=False):
    invalidate()
    bundle = read_json(local_file(OUT, "bundle.json"))
    info = bundle["results"][KEY]
    if info["status"] != "passed":
        raise ValueError("indicator verification has not passed")
    row = read_json(local_file(ROOT, "tools/feature-catalog.json"))[KEY]
    prefix = KEY + "/" + info["digest"]
    record = validate_record(OUT, prefix, KEY, info["digest"], row, info["version"], info["target"], ["python"], ROOT)
    if record["review_run"]["id"] != info["id"]:
        raise ValueError("indicator evidence belongs to a different review")
    tables = [timeline(OUT / prefix, record, side) for side in ("on", "off")]
    sample = observe() if windows else dict(observed=False, reason="本次仅检查程序状态，未查询桌面")
    result, detail, failed = windows_readback(sample)
    started = escape(record["review_run"]["started"])
    styles = "error" if failed else "warn" if not sample["observed"] else ""
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>圆点验收 · 事件与读回</title>
<style>{STYLE}</style><main><small>HARNESSess　/　Windows 工作流</small><h1>圆点状态验收</h1>
<p>程序实测开始于 {started}。下方分别列出真实桌面观察与两个隔离聊天的命令结果。</p>
<section><h2>Windows 现场观察　<strong class="{styles}">{escape(result)}</strong></h2>
<p>{escape(detail)}</p><p>只读一次系统窗口和圆心像素。未移动鼠标，未实测悬停、切换真实聊天、边缘形状或其他位置的遮挡。</p>
<details><summary>查看 Windows 原始返回值</summary><pre>{original(sample)}</pre></details></section>
<section><h2>监视器开启　<strong>核对通过</strong></h2>
<p>程序在隔离环境真实运行。每一行都与监视器输出及状态库交叉核对。颜色是协议原文，只有上方的系统读数来自屏幕。</p>
{tables[0]}<p>退出码 7 来自专门的故障测试。手动标记只证明状态更新，不代表任务通过。</p>
<a href="{prefix}/on-terminal-session.json">打开开启状态的真实命令与返回值</a></section>
<section><h2>监视器关闭　<strong>核对通过</strong></h2>
<p>沿用同样的输入。核心仍可记录运行和失败，关闭的监视器不返回显示内容。</p>
{tables[1]}<p><a href="{prefix}/off-terminal-session.json">打开关闭状态的真实命令与返回值</a></p></section>
<footer><a href="{prefix}/record.json">本轮原始记录</a><a href="index.html">所有功能的本轮验收范围</a>
<p>记录 SHA-256　{info["digest"]}</p></footer></main></html>"""
    if read_json(local_file(OUT, "bundle.json"))["results"][KEY] != info:
        raise ValueError("another indicator review started")
    output = writable(OUT, "indicator.html")
    replace(output, page.encode("utf-8"))
    print("Indicator report:", output)
    if windows:
        print(json.dumps(sample, ensure_ascii=False))
    if failed:
        raise ValueError(detail)
    return sample


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", action="store_true", help="also read the visible Windows indicator, without interaction")
    args = parser.parse_args()
    try:
        observed = render(args.windows)
        if args.windows and windows_readback(observed)[0] in ("部分观察", "未观察到窗口"):
            sys.exit("Incomplete live observation: window, accessible description or center pixel missing.")
    except (OSError, TypeError, ValueError, KeyError) as exc:
        sys.exit("Indicator report: " + str(exc))
