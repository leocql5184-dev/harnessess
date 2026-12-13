"""Allow bounded local edits or a current native confirmation, scoped to one chat."""
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
import tempfile
import uuid

import workflow_activity as activity

ACCEPT = "确认实施"
FINAL = "确认方案并实施"
FORM = "改动：<具体改动>\n保留：<不改变的行为>\n验收：<验证方法>"
TOOL = "request_user_input_async"
REPLY = re.compile(r"<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>", re.S)

FIELDS = (
    {"copy", "style", "fix", "refactor", "feature", "change", "unknown"},
    {"local", "cross", "many", "core", "unknown"},
    {"reversible", "irreversible", "unknown"},
    {"clear", "unclear", "unknown"},
    {"none", "permissions", "data", "api", "promise", "external", "security", "unknown"},
)


def level(fields):
    if len(fields) != len(FIELDS) or any(v not in allowed for v, allowed in zip(fields, FIELDS)):
        raise ValueError("expected kind, reach, reversibility, verification and risk")
    kind, reach, undo, check, risk = fields
    if reach in {"many", "core"} or undo == "irreversible" or risk not in {"none", "unknown"}:
        return "large"
    if (kind in {"copy", "style", "fix", "refactor"} and reach == "local" and
            undo == "reversible" and check == "clear" and risk == "none"):
        return "small"
    return "medium"


def transcript(chat):
    with activity.readonly(activity.codex_dir() / "state_5.sqlite") as db:
        row = db.execute("SELECT rollout_path FROM threads WHERE id=?", (str(uuid.UUID(chat)),)).fetchone()
    if not row or not row[0]:
        raise ValueError("当前聊天的原生提问记录不可用")
    return Path(row[0]).resolve(strict=True)


def write_state(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(json.dumps(value).encode())
    pending = Path(tmp.name)
    try:
        os.replace(pending,path)
    finally:
        pending.unlink(missing_ok=True)


def scope_file(chat):
    return activity.workflow_marker(chat).with_suffix(".scope.json")


def begin(chat, cwd):
    try:
        offset = transcript(chat).stat().st_size
    except (OSError, ValueError, sqlite3.Error):
        offset = 0
    state = dict(token=uuid.uuid4().hex[:16], root=str(Path(cwd).resolve()), offset=offset)
    write_state(scope_file(chat),state)
    return state


def read_state(chat):
    try:
        return json.loads(scope_file(chat).read_text(encoding="utf8"))
    except FileNotFoundError:
        return {}


def guidance(state):
    return (" 只读不弹框。明确受托的单一局部、可撤销、验法清晰且无风险的小改动，"
            f"按 SKILL.md 运行已安装的 scope_gate.py assess {state['token']}，仅 small 免弹框。"
            "中大改动、风险或不确定时使用 request_user_input_async 等待确认。"
            "委托实施时，Grill Me 最后一张卡合并实施授权，选项用“确认方案并实施”。只讨论方案不授权。"
            "有交付预览时在末行追加 Scope ID: <预览编号>。\n"
            f"【harnessess 范围 {state['token']}】\n{FORM}\n"
            f"普通卡选项用“{ACCEPT}”。均提供“调整范围，先别改”。范围变化先运行 chat_switch.py new-scope。")


def replies(text):
    match = REPLY.fullmatch(text.strip()) if isinstance(text,str) else None
    try:
        rows = json.loads(match[1]) if match else []
        return rows if isinstance(rows,list) else []
    except ValueError:
        return []


def card_decision(chat, state):
    """None = no card, False = a card is pending, invalid or declined."""
    header="【harnessess 范围 "+state["token"]+"】"
    pattern=re.compile(re.escape(header)+r"\n改动：([^\n]+)\n保留：([^\n]+)\n验收：([^\n]+)"
                       r"(?:\nScope ID: ([0-9a-f]{16}))?")
    latest=None
    decision=None
    with transcript(chat).open("rb") as stream:
        if stream.seek(0, os.SEEK_END) < state["offset"]:
            raise ValueError("chat transcript changed")
        stream.seek(state["offset"])
        for line in stream:
            if b'"response_item"' not in line or (b'function_call' not in line and b'"user"' not in line):
                continue
            try:
                event=json.loads(line)
                if event.get("type")!="response_item":
                    continue
                p=event["payload"]
                if p.get("type")=="function_call" and p.get("name")==TOOL:
                    questions=json.loads(p["arguments"])["questions"]
                    for i,q in enumerate(questions):
                        title=q.get("title","")
                        if title.startswith(header):
                            latest=None
                            decision=False
                            m=pattern.fullmatch(title)
                            if not m or any(not t.strip() or "<" in t for t in m.groups()[:3]):
                                continue
                            if state.get("preview") and state["preview"] != m[4]:
                                continue
                            options = q.get("options", [])
                            if not isinstance(options, list):
                                continue
                            answers = (FINAL,) if FINAL in options else (ACCEPT, "确认", "同意按此范围实施")
                            if answers[0] in options:
                                latest=([TOOL,p["call_id"],i],title,answers)
                elif latest and p.get("type")=="message" and p.get("role")=="user":
                    for block in p.get("content",[]):
                        for r in replies(block.get("text")) if block.get("type")=="input_text" else []:
                            if latest and json.loads(r["questionItemId"])==latest[0] and r["question"]==latest[1]:
                                decision=r["answer"] in latest[2]
                                latest=None   # The first human answer closes this card.
                                break
            except (ValueError,KeyError,TypeError,AttributeError):
                continue
    return decision


def authorization(chat, cwd):
    state = read_state(chat)
    if not state or not Path(cwd).resolve().is_relative_to(Path(state["root"])):
        return None
    decision = card_decision(chat, state)
    if read_state(chat) != state:
        return None
    if decision is True:
        return "confirmed"
    if decision is None and not state.get("preview") and state.get("assessment"):
        if level(state["assessment"]) == "small":
            return "small"
    return None


def approved(chat, cwd):
    return authorization(chat, cwd) is not None


def require(chat,cwd):
    if not chat or not activity.workflow_marker(chat).exists():
        return
    if not json.loads(Path(__file__).with_name("chat-switch-gates.json").read_text(encoding="utf8"))["chat-switch"]:
        return
    if not approved(chat,cwd):
        raise ValueError("范围尚未确认：先核对小改条件，其他情况须通过原生范围卡。")


def event_context(chat,prompt,cwd,start=False):
    state=read_state(chat)
    # A card reply continues the pending request. Ordinary requests get a fresh nonce.
    followup=re.fullmatch(r"(?:请)?(?:继续|继续吧|继续执行|(?:现在|目前)?(?:进度(?:怎么样|如何)|到哪一步了)|还要多久|做到哪了|这个词是什么意思|这个词什么意思)[？?。！! ]*",prompt.strip())
    if not state or not (replies(prompt) or followup and not start):
        state=begin(chat,cwd)
    elif replies(prompt):
        # Only a verified scope answer can clear a pending authorization hint.
        try:
            if authorization(chat, cwd) == "confirmed":
                activity.notify(chat, cwd, "plan", "scope")
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            pass
    return guidance(state)


SHELL_TOOLS = {"bash","exec_command","shell","shell_command","powershell"}


def read_only(command):
    """Recognize a few literal inspections before consent; never execute or try to parse general shell."""
    if not isinstance(command,str) or not command.strip():
        return False
    # Only an installed, fixed entry with a single literal data argument. No project imports.
    draft = re.fullmatch(r"""(?:python(?:3)?|py) -B (?:-X utf8 )?("[\w. /\\:-]+"|'[\w. /\\:-]+'|[\w./\\:-]+) """
                         r"""preview [a-f0-9]{16} '(\{[^'‘’‚‛\r\n]+\})'""", command)
    if draft:
        return Path(draft[1].strip("'\u0022")).resolve() == Path(__file__).resolve()
    if re.search(r"[;&|`$(){}<>!@%\r\n#*?]",command):
        return False
    try:
        args=[part.strip("'\u0022") for part in shlex.split(command,posix=False)]
    except ValueError:
        return False
    if not args:
        return False
    name=args[0].lower()
    simple=lambda s: bool(re.fullmatch(r"[\w. /\\\-:]+",s)) and not s.startswith("-") and "::" not in s
    if name in {"get-location","pwd"}:
        return len(args)==1
    if name in {"get-content","get-childitem","cat","ls","rg"}:
        flags={"-literalpath","-path","-raw","-name","-force","-totalcount","-tail","--files","-n","--","-l"}
        return all(simple(a) or a.lower() in flags for a in args[1:])
    if name=="git":
        return tuple(args[1:]) in {("status",),("status","--short"),("diff","--stat"),("rev-parse","HEAD")}
    # Permit only the installed workflow's own non-implementation lifecycle commands.
    if name in {"python","python3","py"}:
        rest=list(args[1:])
        while rest[:1]==["-B"] or rest[:2]==["-X","utf8"]:
            del rest[:1 if rest[0]=="-B" else 2]
        if len(rest)==2 and rest[1] in {"h","he"}:
            return Path(rest[0]).resolve()==Path(__file__).with_name("menu_switch.py").resolve()
        if len(rest)==2 and rest[1]=="new-scope":
            return Path(rest[0]).resolve()==Path(__file__).with_name("chat_switch.py").resolve()
        if len(rest)==8 and rest[1]=="assess" and re.fullmatch("[a-f0-9]{16}",rest[2]):
            return (Path(rest[0]).resolve()==Path(__file__).resolve() and
                    all(v in allowed for v,allowed in zip(rest[3:],FIELDS)))
        if len(rest)==3 and rest[1]=="mark" and rest[2] in {"wait","plan","ready","review","complete","off"}:
            script = Path(activity.__file__).resolve()
            return Path(rest[0]).resolve() in {script, script.parent / "desktop" / "activity.py"}
    return False


def configure_scope(chat, cwd, args):
    if not activity.workflow_marker(chat).is_file() or not json.loads(
            Path(__file__).with_name("chat-switch-gates.json").read_text(encoding="utf8"))["chat-switch"]:
        raise ValueError("workflow inactive")
    state = read_state(chat)
    if (len(args)<2 or not state or args[1]!=state["token"] or
            Path(cwd).resolve()!=Path(state["root"])):
        raise ValueError("scope expired or wrong workspace")
    if card_decision(chat, state) is not None:
        raise ValueError("scope already has a confirmation card")
    update = state.copy()
    if args[0]=="assess":
        result = level(args[2:])
        prior = state.get("assessment")
        if state.get("preview") or (prior and prior != args[2:] and
                                   (level(prior) != "small" or result == "small")):
            raise ValueError("scope changed: request a new scope")
        update["assessment"] = args[2:]
    elif args[0]=="preview" and len(args)==3:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"assets/project/tools"))
        from check_delivery import preview_draft
        update["preview"] = preview_draft(Path(cwd).resolve(), json.loads(args[2]))
        result = "confirmation required"
    else:
        raise ValueError("expected assess or preview")
    if read_state(chat)!=state or not activity.workflow_marker(chat).is_file():
        raise ValueError("scope changed during assessment")
    write_state(scope_file(chat), update)
    activity.notify(chat, cwd, "plan" if result == "small" else "wait", "scope")
    return result


def hook(event):
    chat=event["session_id"]
    if not activity.workflow_marker(chat).exists():
        return {}
    if str(event.get("tool_name","")).lower().split(".")[-1] in SHELL_TOOLS:
        args=event.get("tool_input",{})
        if isinstance(args,dict) and read_only(args.get("command",args.get("cmd"))):
            return {}
    try:
        require(chat,event["cwd"])
        return {}
    except (OSError,KeyError,ValueError,sqlite3.Error) as e:
        return {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
                "permissionDecisionReason":"harnessess 范围未获确认，暂不写入。"+str(e)}}


if __name__ == "__main__":
    try:
        chat = os.environ.get("CODEX_THREAD_ID") or os.environ["CODEX_SESSION_ID"]
        print(configure_scope(chat, Path.cwd(), sys.argv[1:]))
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        sys.exit(f"harnessess: {exc}")
