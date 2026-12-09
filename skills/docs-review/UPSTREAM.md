# 来源

本目录复用 gdl1605 的 codex-teammode-workflow 中完整的 `skills/docs-review/`，上游提交为 `529a0574e2e214aee2bfd48f6511d4f132acfed5`。原代码、参考文档、角色定义和测试适用随附的 MIT 许可证。[固定版本](https://github.com/gdl1605/codex-teammode-workflow/tree/529a0574e2e214aee2bfd48f6511d4f132acfed5/skills/docs-review) · [许可证](LICENSE)

本地扩展包含审查交接和扫描器 CI 模式，并兼容 harnessess 的 exec-plans 布局。分发给项目的扫描器副本和许可证由集成测试与本目录的来源文件逐一核对。升级上游时，对照该提交合并差异，运行原测试及扩展的成对回归样例。[扩展使用说明](references/handoff-and-ci.md)

本地扩展在普通和 CI 扫描、带计划的最终验证中核对 harnessess 上线清单及发布配置。项目提供的探针只由研发验收执行。

当前清单从成功发布回执生成。日常验收产生可看的候选证据，文档审查复核真实入口和交付结果，操作见[发布与证据](../harnessess/assets/project/docs/RELEASES.md)。
