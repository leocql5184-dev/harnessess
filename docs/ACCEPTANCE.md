# 行为验收

开发 harnessess 与使用它生成的项目遵循[同一份行为验收规范](../skills/harnessess/assets/project/docs/ACCEPTANCE.md)。本仓库的具体承诺、场景编号与命令在[产品规格](product-specs/behavior-verification.md)中；运行方法见[质量记录](QUALITY_SCORE.md)。

本库为每条带旧版失败诊断的变更场景登记交付记录。新工作写在 `docs/exec-plans/changes/`。已交付版本中确实遗漏的记录在 `docs/exec-plans/completed/receipts/` 据实补录，指明原开发基线和已交付提交，单独重演。当前修复由当前记录验证。

交付前按[12 种真实验收证据](ACCEPTANCE_EVIDENCE.md)核对本次操作、反馈和最终结果。单步结果可用截图或前后对照；顺序和多步反馈需要连续录屏。

## 修复如何受到持续保护

按[范围分级规则](../skills/harnessess/references/chat-switch.md#分级规则)决定是否弹框。验收时要同时验证小改可以直接执行、风险升高会停止写入，以及 Grill Me 最终答复能否在同一范围内复用于实施和交付。弹框豁免不改变回归测试要求。

每项 bug 修复在交付记录的 `change` 列出规格场景。优先复用或新写能重现原故障的脚本，保存在项目的持久测试目录，登记实际命令。能自动检查的部分与需要人工观察的部分拆开。人工项写明步骤、实际观察和仍不能自动判断的原因。

`verify_behavior.py run` 从交付记录读取场景，常规套件逐一执行。删除仍被修复记录引用的场景会使套件失败。`check_delivery.py verify` 生成带前后证据的报告。`check_delivery.py status` 可随时查看本次各项修复对应的测试、命令及状态。只跑过本机的报告显示「本地套件已通过，CI 待核实」。只有 GitHub Actions 对应提交实际运行套件时才显示 CI 工作流和运行编号。其他 CI 需另附实际日志。
