# Codex 输入框旁的工作流状态

<!-- harness-status: grounded -->

依据：用户要求“实时显示harnessess有没有打开，然后通过鼠标移上去可以看harnessess当前正在干什么（简略）”，并对 Windows 贴边浮层、按对话识别和实际录屏的方案答复“可以啊，就这样吧”。

Windows 桌面上，圆点贴在当前 Codex 输入框的上下文用量图标旁。通过辅助功能定位宿主与图标。切换应用或收起宿主时隐藏。移入显示当前步骤，移出收起，键盘焦点留给输入框。

圆点读取[当前聊天的工作流开关](chat-switch.md)。输入 `/h` 后，「已启用 · 等待下一步」的圆点为淡紫色（#C4A7E7）。其他启用状态仍为绿色（#189763），包括等待确认、命令失败和本轮已完成。输入 `/he` 后变灰，其他聊天独立。聊天身份无法确定时显示蓝灰色。悬停文字读取该聊天工作目录中的阶段记录。阶段不可读或运行信号过期时，已开启的聊天仍亮绿灯，提示当前步骤未知。任务完成后提示等待下一步。

## 2026-12-13 状态读回与系统观察

可以，做吧，真实录屏取消也可以，我希望你能够换一个，比如说读取日志中的值，来证明？

比如说换一个同样可信的，可视化证据

确认 ed6ca52f835261a9

核心工作流不依赖桌面组件，保留原有外观、悬停和分聊天开关。按真实事件更新阶段，自动验收改用命令、状态日志和圆点程序读回的可视化报告，附独立的 Windows 只读实测。取消强制录屏，不动鼠标、不切换用户聊天、不用模拟图。未观察到的窗口、像素或悬停单列，保留历史原件、原命令和定制 CI，同步本机。

[实施与核对方法](../exec-plans/completed/indicator-events.md)。本项替代原先对圆点的强制桌面录屏。常规、指定和全量都要在各自范围内重新取得真实的状态证据。程序返回的颜色和文字只能证明输出内容。对 Windows 可见窗口的独立观察单列，不能用日志推断遮挡、悬停或屏幕呈现。

用户原话（本聊天）：

实时显示harnessess有没有打开，然后通过鼠标移上去可以看harnessess当前正在干什么（简略）

不好看啊，把H去掉吧，纯色，也不要黑色描边

确认 252ee35d4c125cce

悬停提示使用黑底圆角，位于圆点正上方。在显示器边缘内调整横向位置。用户补充“黑色框要在上面，圆形角”。

图标采用纯色实心圆点，所有状态通过填充颜色和悬停文字区分。项目默认关闭，执行技能目录的 `scripts/desktop/indicator.ps1 -Action Enable` 后在当前 Windows 用户下生效，再次登录自动启动。`-Action Status` 查看进程、开关及登录启动状态，`-Action Disable` 会关闭它并撤销登录启动。需要 Windows 10/11、64 位 .NET Framework 和 Python 3.9+ 的 pythonw.exe。该适配读取 Codex 本地聊天索引及工作目录，只读核心状态，不保存对话内容。桌面定位兼容中英文上下文用量标签。

核心入口为 `skills/harnessess/scripts/workflow_activity.py`。每个聊天的 SQLite 保存当前状态和最近 64 条事件（序号、时间、固定来源和阶段、退出码）。不保存命令参数或聊天文本。工作流开关、范围评估、受保护的子进程与人工标记分别记录。状态写入失败不放宽授权，也不改变子进程退出码。阶段记录不等于验收结论，手动完成和成功退出都不能证明所有检查通过。

在仓库根执行 `python tools/review_gates.py run --feature desktop-indicator`，打开 `.harnessess/evidence/indicator.html`。报告从已核验摘要的实录读取开关两态、实际命令与退出值、事件流和监视器回复，逐项核对。验收使用两个临时聊天和真实子进程，故障用例故意返回 7。指定及全量验收执行相同的检查，增量按登记输入判断。用户当前聊天和桌面不参与这些操作。

在 Windows 上可另执行 `python tools/indicator_report.py --windows`，读取已安装的指示器窗口、系统辅助功能说明与一个屏幕像素。窗口不存在、不能确认进程身份或读数不足时如实记录，不能据此宣称画面通过。此项不会启动指示器或移动指针。旧录屏保留为历史证据。

用户在原生范围卡确认只更改就绪圆点。「本轮任务已完成 · 等待下一步」是不同的状态，仍显示绿色。黑底提示框、圆角、悬停位置与文案均保留。

~~~harness-acceptance
[
  {
    "id": "indicator-events",
    "kind": "change",
    "basis": "通过真实运行状态和命令回执证明功能，桌面只负责读取和展示",
    "expect": "移除桌面组件后仍可切换工作流和核对授权，真实子进程返回码、会话隔离、状态及圆点输出相符，日志不含聊天正文",
    "test": "tests/test_indicator_events.py",
    "command": [
      "python",
      "-B",
      "tests/test_indicator_events.py",
      "EventTest.test_session"
    ],
    "old_failure": "workflow event entry missing",
    "entry": {
      "via": "workflow_activity.py 与桌面 monitor.py 的真实命令和状态读回",
      "output_line": "Observed isolated core, command results and indicator state readback"
    }
  },
  {
    "id":"indicator-ready-lavender", "kind":"change", "basis":"用户确认只更改截图中已启用、等待下一步的圆点。",
    "expect":"就绪为 #C4A7E7，其他每个阶段的颜色与提示文字保持原值。",
    "old_failure":"RuntimeError: desktop activity entry is missing","test":"tests/test_desktop_indicator.py","command":["python","-B","tests/test_desktop_indicator.py","IndicatorTest.test_ready_color"],
    "entry":{"via":"Windows 桌面启动 indicator.ps1，在当前 Codex 输入框旁悬停圆点","output_line":"Only enabled/ready uses #C4A7E7; other states and tooltips preserved"}
  },
  {
    "id": "desktop-chat-activity",
    "kind": "change",
    "basis": "已确认的 Windows 状态圆点方案。",
    "expect": "真实子进程启动后显示运行阶段，结束后清除。另一聊天独立读回。",
    "test": "tests/test_desktop_indicator.py",
    "old_failure": "RuntimeError: desktop activity entry is missing",
    "command": ["python", "-B", "tests/test_desktop_indicator.py"],
    "entry": {"via": "从技能的状态入口运行实际命令并读取两个聊天的状态", "output_line": "Verified per-chat workflow activity"}
  },
  {
    "id": "indicator-latch-green",
    "kind": "change",
    "basis": "用户报告工作流只有在改动时才亮绿灯，要求整个聊天持续启用。",
    "expect": "工作和本轮已完成为绿色，结束后恢复灰色，聊天开关独立于当前步骤。",
    "test": "tests/test_desktop_indicator.py",
    "old_failure": "RuntimeError: desktop activity entry is missing",
    "command": ["python", "-B", "tests/test_desktop_indicator.py", "IndicatorTest.test_light_follows_chat_switch"],
    "entry": {"via": "Windows 桌面启动 indicator.ps1，在当前 Codex 输入框旁悬停圆点", "output_line": "Verified green after completion and idle until workflow exit"}
  }
]
~~~

[修复前的完成状态](../evidence/changes/indicator-latch/indicator-latch-green/before.gif) · [修复后的启停和跨轮绿灯](../evidence/changes/indicator-latch/indicator-latch-green/after.gif) · [关闭桌面组件](../evidence/changes/indicator-latch/indicator-latch-green/off.gif)。

本次就绪配色可对照[修改前截图](../evidence/changes/ready-dot/indicator-ready-lavender/before.png)、[修改后截图](../evidence/changes/ready-dot/indicator-ready-lavender/after.png)和[实测像素](../evidence/changes/ready-dot/indicator-ready-lavender/after-pixels.json)。旧截图的圆心是白色；此前一次旧版录屏中的同一状态曾呈绿色。新的验收要求明确指定淡紫色。
