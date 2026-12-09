# 上线功能清单

每个可以独立交付的功能占一行。按 ID 查询当前承诺、真实开关和验收入口。

<!-- harness-features -->
| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |
| --- | --- | --- | --- | --- | --- |
| project-init | 初始化及升级项目知识库 | released | tests/probe_workflow.py | Project navigation installed | feature disabled: project-init |
| project-restructure | 预览和重构已有项目 | released | tests/probe_workflow.py | Project navigation installed | feature disabled: project-restructure |
| knowledge-check | 知识库结构与内容就绪检查 | released | tests/probe_workflow.py | Harness structure: 0 issue(s) | feature disabled: knowledge-check |
| behavior-check | 行为验收、基线对照及保护审查 | released | tests/probe_workflow.py | Planning stage reported | feature disabled: behavior-check |
| delivery-check | 变更交付及修复证据验证 | released | tests/probe_workflow.py | No delivery range supplied. Use verify to replay a specific record. | feature disabled: delivery-check |
| document-scan | 文档审查、上线对账与文档 CI | released | tests/probe_workflow.py | Document scan returned zero blockers | feature disabled: document-scan |
| docs-closure | 分片及合并文档审查报告 | released | tests/probe_workflow.py | Closure report accepted | feature disabled: docs-closure |
| review-handoff | 保存、列出及恢复审查检查点 | released | tests/probe_workflow.py | Checkpoint list returned no reviews | feature disabled: review-handoff |
| history-replay | 重放历史交付收据 | released | tests/probe_workflow.py | Verified 0 retrospective receipt(s) | feature disabled: history-replay |
<!-- /harness-features -->

本表按用户可以独立调用的能力登记。布尔值取自[发布配置来源](../tools/feature-audit.json)。共用文档扫描器的两个发行包必须给出一致的开关值。独立运行的验收脚本在临时目录中调用实际命令；发布配置不会被测试改写。

新增、暂停、下线以及双态测试契约见[项目模板中的填写说明](../skills/harnessess/assets/project/docs/FEATURES.md)。交付前运行 `python tools/verify_behavior.py run`，审查时运行 `python tools/scan_docs.py --repo-root . --ci`。
