# 让工具仓库按自身工作流交付

用户要求遍历仓库查漏接，并让 harnessess 自身遵循同一套研发规范。起点为 `d29aee812e159ebc4f6671266698511ccab30b32`，工作树干净。规格和收据分别位于 `docs/product-specs/` 和 `docs/exec-plans/changes/`。

## Progress

- [x] 记录基线，在仓库根运行模板的就绪检查，得到 39 个问题。只读迁移预览显示零个业务文件需要搬迁。
- [ ] 从技能、命令行、本地验收及 GitHub 工作流追踪每个生产入口，核对按需工具和测试入口。
- [ ] 接通根导航、知识库、验收、可复现的修复记录与 CI，复核上一轮遗漏。
- [ ] 运行旧版与本版对照、完整回归和独立复核，归档结果。

## Surprises & Discoveries

发布给其他项目的模板包含就绪检查，工具仓库自己的 CI 却绕过了该项检查。上一轮 `verify-user-entry` 有真实回归证据，交付记录目录里缺少对应记录。

## Decision Log

保留两个可独立安装的技能及现有合并检查。按需使用的人工审查和确认仍由原入口触发。历史证据用实际提交重放，补录日期与原开发日期分别记录。

## Outcomes & Retrospective

接手者下一步先检查根目录公开命令和 CI 接线，并用测试让断开入口的基线失败。用 `python -B -X utf8 skills/harnessess/assets/project/tools/check_harness.py --root . --ready` 重现结构缺口。
