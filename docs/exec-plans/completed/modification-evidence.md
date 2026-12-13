# 修改任务可打开的交付证据

从[产品规格](../../product-specs/modification-evidence.md)与[本次交付记录](../changes/modification-evidence.json)核对范围。主要入口为目标项目的 check_delivery.py verify、ci 和 status。

## Progress

- [x] 2026-12-09 已复跑缺少回归的修复检查，以 preview 展示修改范围，用户确认 608678631785302b。
- [x] 独立评审者核对原话、规格和范围编号，plan 通过。
- [x] 目标项目的 verify、ci 和 status 已生成实测报告。个人安装包已用新项目复验，包含相同的规则及 CI 附件上传步骤。
- [x] 独立实现评审已复查无功能 ID 的修复、过期报告、二进制文档和视觉附件来源。最终树编号与签署见本次交付记录。

## Surprises & Discoveries

旧版能拒绝缺少回归场景的修复，有实际测试结果即可通过，交付者无需附可打开的本次实录。

## Decision Log

按实际入口选用截图、流程录屏、终端或差异记录。开发结束提交证据，现有的新功能双态检查继续执行。

## Outcomes & Retrospective

在旧提交 978db64 上，两项新增场景均复现缺少交付证据的问题。当前树上两项均通过，原有修复回归与开关双态检查在新旧两端均通过。实际检查了缺图、单帧录屏、附件换图、无法取得旧设备画面、无标签文档变更，以及改回错误结果后报告过期的情况。修正了复核中发现的报告复用与二进制文档问题。十项已激活工作流功能均已运行开关两态。

从仓库根目录运行 `python tools/check_delivery.py status docs/exec-plans/changes/modification-evidence.json` 可查本次报告位置。将当前代码或附件改动后，需重新运行 verify 才取得对应实录。
