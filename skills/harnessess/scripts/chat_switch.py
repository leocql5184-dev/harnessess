"""Handle a Codex UserPromptSubmit event. Never store prompt text."""
import json
import os
from pathlib import Path
import re
import shlex
import sys
import uuid

import workflow_activity as activity
import scope_gate


COMMAND = re.compile(r"(?<![A-Za-z0-9_./\\:-])/(he|h)(?![A-Za-z0-9_./\\-])")
ON = "The user enabled the harnessess development workflow. Read the installed harnessess SKILL.md and follow it for the user's task, including its required implementation, regression and delivery steps. If /h is the entire message, acknowledge that the workflow is ready."
OFF = "The user ended the harnessess development workflow. Stop applying that workflow and handle any remaining user request normally."
SETTINGS = Path(__file__).with_name("chat-switch-gates.json")


def handle(event):
    if event.get("hook_event_name") != "UserPromptSubmit":
        return
    if not json.loads(SETTINGS.read_text(encoding="utf-8"))["chat-switch"]:
        return
    thread = str(uuid.UUID(event["session_id"]))
    marker = activity.workflow_marker(thread)
    prompt = event["prompt"]
    matches = [] if scope_gate.replies(prompt) else COMMAND.findall(prompt)
    if matches:
        start = matches[-1] == "h"
        if start:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
            scope_gate.scope_file(thread).unlink(missing_ok=True)
        activity.notify(thread, event["cwd"], "ready" if start else "off", "switch")
        return ON + scope_gate.event_context(thread,prompt,event["cwd"],True) if start else OFF
    if marker.is_file():
        return ON + scope_gate.event_context(thread,prompt,event["cwd"])


def configure(path, remove=False):
    """Merge just our own handler into the user's configuration."""
    prior = path.read_bytes() if path.exists() else b""
    config = json.loads(prior.decode("utf-8-sig")) if prior else {}
    events = config.setdefault("hooks", {})
    groups = events.get("UserPromptSubmit", [])
    script = str(Path(__file__).resolve())
    if os.name == "nt":
        # Single-quoted literal argument in the Windows PowerShell command.
        command = "python -B -X utf8 '" + script.replace("'", "''") + "'"
    else:
        command = shlex.join([sys.executable, "-B", "-X", "utf8", script])
    group = {"hooks": [{"type": "command", "command": command}]}
    edit_groups=events.get("PreToolUse",[])
    edit_group={"matcher":r"^(apply_patch|Edit|Write|Bash|exec_command|shell|shell_command|powershell)$","hooks":group["hooks"]}
    if (group in groups)==(not remove) and (edit_group in edit_groups)==(not remove):
        return
    if remove:
        if group in groups: groups.remove(group)
        if edit_group in edit_groups: edit_groups.remove(edit_group)
    else:
        if group not in groups: groups.append(group)
        if edit_group not in edit_groups: edit_groups.append(edit_group)
    events["UserPromptSubmit"] = groups
    events["PreToolUse"] = edit_groups
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write((json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode())
    pending = Path(tmp.name)
    try:
        if (path.read_bytes() if path.exists() else b"") != prior:
            raise ValueError("hooks.json changed during setup; retry")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] in (["install"], ["uninstall"]):
        configure(activity.codex_dir() / "hooks.json", sys.argv[1] == "uninstall")
    elif sys.argv[1:] == ["new-scope"]:
        chat=os.environ.get("CODEX_THREAD_ID") or os.environ["CODEX_SESSION_ID"]
        if not activity.workflow_marker(chat).is_file():
            raise SystemExit("harnessess is not enabled")
        print(scope_gate.guidance(scope_gate.begin(chat,Path.cwd())))
    else:
        event=json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        if event.get("hook_event_name")=="PreToolUse":
            print(json.dumps(scope_gate.hook(event) if json.loads(SETTINGS.read_text(encoding="utf8"))["chat-switch"] else {}))
            raise SystemExit
        message = handle(event)
        output = {"hookEventName": "UserPromptSubmit", "additionalContext": message}
        print(json.dumps({"hookSpecificOutput": output} if message else {}))
