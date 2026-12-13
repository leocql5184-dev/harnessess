---
name: h
description: 从 Codex 输入框开启当前聊天的 harnessess 研发工作流，后续各轮持续生效。
---

用户在输入框选择本入口时，在当前项目目录执行 `python -B -X utf8 "<本技能目录>/../harnessess/scripts/menu_switch.py" h`，将占位符换成本技能的实际绝对目录。同一条消息选了多个开关时，以用户最后一个指令为准。

命令成功后，读取同级 `harnessess/SKILL.md`，按其要求处理随附的任务。用户只发送开关时，简短确认工作流已开启。命令失败时说明实际输出。
