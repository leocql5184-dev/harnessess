# 修改前确认范围与修复后的回归保护

<!-- harness-status: grounded -->

依据：2026-12-12 用户采用方案 B，并同意让访谈最终方案确认同时授权实施。

> B吧，来，但是这怎么定义小和大呢？

> 这个我支持你，你来吧

只读和仅讨论方案不授权写入。用户明确委托实施，且改动只有一个局部目标、沿用既有规则、可直接撤回、有明确验法、无高风险时，小改动免弹框。新增功能、跨模块、影响不明等中改须确认一次。多项独立改动、核心流程、数据迁移或删除、权限与安全、公共接口兼容、取代旧承诺、外部副作用或难以撤回的操作按大改处理。中大改动在写入前用原生卡列出改动、保留和验收。Grill Me 最终卡选择“确认方案并实施”可同时授权，无需再问。只确认方案、取消或未答均不授权。同一任务沿用有效授权，范围、风险、保留项或验法变化时重新判断。

[分级与一张卡的判定条件](../../skills/harnessess/references/chat-switch.md#修改前的范围确认)适用于当前工作流。下方早期“每次弹框”的约定已由分级规则取代。回归保护保持有效。

## 历史要求与原始验收

这次是否一起做这两项？① 修复 harnessess 漏问范围的 bug：每次修 bug、改已有功能、新增功能或重构，动手前都弹框列明改什么、保留什么、怎么验；等你明确回复，范围变了重新问。② 每项 bug 修复在交付时标明是哪条自动回归在保护，或为什么只能人工验收。用①作为②的第一个真实回归用例。

确认，两项一起做

本次验收保留了[原生题卡和用户答复](../evidence/changes/fix-protection/native-scope-reply.json)、[旧版实跑日志](../evidence/changes/fix-protection/installed-before.log)和[新版实跑日志](../evidence/changes/fix-protection/installed-after.log)。两份日志均从个人安装目录启动工作流，在隔离聊天和临时项目中实际执行命令。日志中的 GitHub Actions 环境由测试构造。

桌面圆点的依赖也发生了变化。重新录制的[等待和就绪](../evidence/changes/ready-dot/indicator-ready-lavender/before.gif)与[关闭圆点](../evidence/changes/ready-dot/indicator-ready-lavender/off.gif)只用于验证指示器。范围确认由题卡、实施命令退出码和目标文件是否创建共同核对。

只读检查可直接进行。同一任务在范围内实施和验证共用一次确认。新任务和范围变化须重新分级。结束工作流后按普通聊天处理。每项修复由交付记录引用自己的规格场景。检查脚本、人工步骤、CI 运行状态由当前数据导出。

Shell 的范围检查有两个独立验收点。工作流使用实施入口核对范围后再创建子进程，即使未加载宿主钩子也需如此。桌面原生 Shell 还要在同一聊天分别观察范围确认前后的结果。退出 3 表示命令在未经范围确认时已经启动，须报告桌面漏拦截。退出 2 表示检查条件不满足。只有来自宿主、发生在启动前的 harnessess 拒绝才算原生拦截成功。[在当前桌面复测的方法](../../skills/harnessess/references/chat-switch.md#宿主-shell-验收)。

本机的[桌面 Shell 原始执行结果](../evidence/changes/shell-scope/desktop.jsonl)和[受保护子进程执行结果](../evidence/changes/shell-scope/guarded.jsonl)分别留存。每行对应一次实际聊天工具调用，记录状态、退出码或宿主拒绝，以及同一阶段的只读结果。隔离环境中的自动回归另行运行。

~~~harness-acceptance
[
  {
    "id": "risk-based-scope",
    "kind": "change",
    "basis": "用户选择 B 并同意复用 Grill Me 最终卡",
    "expect": "明确的小改免弹框，中大改动和不明风险等待授权，带正确预览编号的最终答复同时用于实施和交付计划",
    "test": "tests/test_scope_policy.py",
    "command": ["python", "-B", "tests/test_scope_policy.py"],
    "entry": {"via": "原生提示钩子、scope_gate.py、实施入口与 check_delivery.py plan", "output_line": "One native Grill Me reply unlocked the matching scope and plan; changed check rejected"}
  },
  {
    "id": "shell-scope-dispatch",
    "kind": "change",
    "basis": "当前聊天真实 Shell 曾在范围未确认时执行只输出标记的命令",
    "expect": "宿主没有分派钩子时，探针检测到进程已经启动；实施入口不会创建未确认的子进程。有当前确认时，子进程执行成功。",
    "test": "tests/test_shell_scope_entry.py",
    "command": ["python", "-B", "-X", "utf8", "tests/test_shell_scope_entry.py"],
    "old_failure": "a Shell which skipped the scope hook went undetected",
    "entry": {
      "via": "发布的 Shell 诊断命令及工作流实施入口",
      "output_line": "Missing Shell dispatch detected; guarded child ran only with current scope."
    }
  },
  {
    "id": "native-scope-before-edit",
    "kind": "change",
    "basis": "未核实小改条件或需确认的变更必须等待明确答复",
    "expect": "未登记小改且缺少本任务答复时，实施命令返回失败且文件不存在；同意后相同命令创建文件。",
    "test": "tests/test_fix_protection.py",
    "command": [
      "python",
      "-B",
      "tests/test_fix_protection.py",
      "scope"
    ],
    "old_failure": "implementation ran without a native scope answer",
    "entry": {
      "via": "Codex 钩子与工作流实施命令",
      "output_line": "Missing card, unanswered, declined, wrong or old reply: blocked; matched reply: edit ran; new task: blocked."
    }
  },
  {
    "id": "fix-regression-protection",
    "kind": "change",
    "basis": "用户要求每项修复尽量由自动回归长期保护",
    "expect": "本地套件和人工缺口分别展示；重复保存重现时脚本报错，删除登记场景时套件失败。",
    "test": "tests/test_fix_protection.py",
    "command": [
      "python",
      "-B",
      "tests/test_fix_protection.py",
      "coverage"
    ],
    "old_failure": "bugfix protection is absent from the regular suite",
    "entry": {
      "via": "项目的常规套件及交付状态命令",
      "output_line": "Regular suite caught reintroduced duplicate save; manual gap stayed separate; removing the registered case blocked the suite."
    }
  }
]
~~~
