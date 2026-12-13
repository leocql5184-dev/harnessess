# 聊天中的工作流开关

<!-- harness-status: grounded -->

依据：用户在本聊天提出以下要求。

然后我想加一个功能，就是/h，只要出现/h就代表启用harnessess，出现/he，就结束

不是启用本聊天，是启用harnessess工作流

独立，新对话要再输入 /h

确认 acbc13499a1c8abc

用户要求在输入框的斜杠菜单中开启和结束工作流。Windows Codex 桌面端在窗口启动时读取提示。[旧窗口](../evidence/changes/chat-menu/menu-before.png)未显示两项。通过“文件 → 新建窗口”打开同一段聊天后，实际输入 [`/h`](../evidence/changes/chat-menu/native-menu-h.png) 或 [`/he`](../evidence/changes/chat-menu/native-menu-he.png) 可以看到对应选项。点选后草稿变为 `/prompts:h` 或 `/prompts:he`，还可以追加任务，发送后才切换开关。[菜单函数回放](../evidence/changes/chat-menu/desktop-prompt-replay.json)单独验证提交时的文本展开。两项同名技能也共用该聊天开关。

`/h` 启动研发工作流，Codex 按 harnessess 技能处理同条消息中的任务及后续任务。`/he` 结束研发工作流，聊天继续。同一条消息里的完整指令按出现顺序解析，最后一条生效。开关随当前聊天跨轮次保留。另一段聊天、普通路径以及 `/help` 保持原有行为。配置和使用步骤见[技能说明](../../skills/harnessess/references/chat-switch.md)。交付指纹应与 Git 逐文件计算一致，开启或关闭聊天开关均不改变此约束。

[原生菜单操作录屏](../evidence/changes/chat-menu/chat-switch-menu/after.gif)展示两次筛选、点选及草稿变化。为保留当前聊天的工作流状态，现场未发送结束指令。下一轮状态由隔离聊天的提示钩子回归测试单独核对。

~~~harness-acceptance
[
  {
    "id":"chat-switch-prompt", "kind":"change", "basis":"用户要求通过聊天消息启停工作流。",
    "expect":"启动后 Codex 收到执行 harnessess 技能的要求；/he 结束工作流，新对话需要重新启动。",
    "test":"tests/test_chat_switch.py", "command":["python","-B","tests/test_chat_switch.py"],
    "old_failure":"chat switch entry is missing",
    "entry":{"via":"Codex UserPromptSubmit 的标准输入和输出","output_line":"Verified chat switch at the prompt hook"}
  },
  {
    "id":"chat-switch-menu","kind":"change","basis":"用户要求把两个开关加入 Codex 输入框的菜单。",
    "expect":"发送斜杠菜单提示或选用对应技能后，当前聊天开启或结束持续工作流，下一轮能读回对应状态。",
    "test":"tests/test_menu_skills.py","command":["python","-B","tests/test_menu_skills.py"],
    "old_failure":"menu skill is missing: h",
    "entry":{"via":"当前 Codex 聊天输入框的 /h 和 /he 候选菜单","output_line":"Verified menu skill commands and next-turn workflow state"}
  }
]
~~~
