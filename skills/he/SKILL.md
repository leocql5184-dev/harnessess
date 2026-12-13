---
name: he
description: 从 Codex 输入框结束当前聊天的 harnessess 研发工作流，继续普通聊天。
---

用户在输入框选择本入口时，在当前项目目录执行 `python -B -X utf8 "<本技能目录>/../harnessess/scripts/menu_switch.py" he`，将占位符换成本技能的实际绝对目录。同一条消息选了多个开关时，以用户最后一个指令为准。

命令成功后，结束当前聊天的 harnessess 工作流，按普通聊天处理剩余请求。用户只发送开关时，简短确认工作流已结束。命令失败时说明实际输出。
