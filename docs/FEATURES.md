# 当前上线功能清单

<!-- harness-current-release -->

发布目标 **GitHub main 技能包** · 版本 **d7beb4e3201be33cd07cf15fa663547f410fc118** · [发布记录](https://github.com/leocql5184-dev/harnessess/commit/d7beb4e3201be33cd07cf15fa663547f410fc118)

| 当前上线功能和用户入口 | 发布开关 | 验证测试和可视化交付 |
| --- | --- | --- |
| **行为验收、基线对照及保护审查** · verify_behavior.py compare、capture、publish → 当前发布页 | `behavior-check = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) | 比较两个 Git 版本的导出结果，然后采集双态证据，用演练回执发布到测试项目的清单。 开启预期「Broken baseline and working export verified」，关闭预期「feature disabled: behavior-check」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/behavior-check/88a4f82bf1f6f4dedb4b9c7d40c5695448630fdc10d781ad35fdf121a695d1b7/terminal.svg) |
| **变更交付及修复证据验证** · check_delivery.py verify 核验当次修复收据 | `delivery-check = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) | 为实际修复创建关联收据，重放历史失败并核对修复后的输出。 开启预期「Fix receipt verified」，关闭预期「feature disabled: delivery-check」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/delivery-check/05a600f1019b20f7d3710bbe66ebdb8716accf8d6ce5fb3f73f92071c69bca2d/terminal.svg) |
| **分片及合并文档审查报告** · merge_closure_audits.py 合并分片报告 | `docs-closure = true` · [配置1](../skills/docs-review/scripts/workflow-gates.json) | 准备真实分片输入，合并两份报告并核对综合审查分派。 开启预期「Shard reports merged for synthesis」，关闭预期「feature disabled: docs-closure」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/docs-closure/e6351017fa56e3da7d59ed25b51191312dec411a67566438346ec11272ca49d6/terminal.svg) |
| **文档审查、上线对账与文档 CI** · 独立和内置 scan_docs.py --ci | `document-scan = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) · [配置2](../skills/docs-review/scripts/workflow-gates.json) | 将归档计划列为在做并纠正，再开启未登记的导出开关，核对两个扫描器的诊断。 开启预期「Archived plan caught and corrected」，关闭预期「feature disabled: document-scan」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/document-scan/ab31aaae68d848a4bf80743305896637bb415246d5bfd9d4f201fe06d63fa57d/terminal.svg) |
| **重放历史交付收据** · check_history.py 重放历史修复 | `history-replay = true` · [配置1](../tools/workflow-gates.json) | 在旧版和实际交付修复版本重演同一条断言，核对非空回放记录。 开启预期「Delivered fix replayed」，关闭预期「feature disabled: history-replay」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/history-replay/bbce61dc976d6338e87987681dfc5df99ed4315a0eb5c23ce6580efb9169a7bd/terminal.svg) |
| **知识库结构与内容就绪检查** · check_harness.py 检查项目根导航 | `knowledge-check = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) | 先检查完整项目，再移除上线清单直链并核对失败诊断。 开启预期「Broken feature navigation rejected」，关闭预期「feature disabled: knowledge-check」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/knowledge-check/1d4c4c377d57fe156991a5b2cb08cc610b5d4470f7b9503cf5d4d5a2eda132d3/terminal.svg) |
| **初始化及升级项目知识库** · init.py → AGENTS.md → 当前上线清单 | `project-init = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) | 初始化空项目，从根导航打开清单，再升级并读取保留的团队规则。 开启预期「Project navigation installed」，关闭预期「feature disabled: project-init」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/project-init/1674c66156b9ce9a190743382c80afe20c1109233977ec7c6122086b0d942bb1/terminal.svg) |
| **预览和重构已有项目** · restructure.py 预览、按摘要应用、打开迁入的规格 | `project-restructure = true` · [配置1](../skills/harnessess/assets/project/tools/workflow-gates.json) | 给旧项目放入登录需求，核对预览目的地并读取迁移后的原文。 开启预期「Existing specification migrated and readable」，关闭预期「feature disabled: project-restructure」。[验收脚本](../tests/probe_workflow.py) · [终端实录](evidence/features/project-restructure/1a256767e0e31ec516a5a12530c366482f4b562e2756c088b5685aa377ac1233/terminal.svg) |
| **保存、列出及恢复审查检查点** · review_checkpoint.py save → list → resume | `review-handoff = true` · [配置1](../skills/docs-review/scripts/workflow-gates.json) | 保存待办，移除原计划，在新进程恢复同一条下一步和待确认项。 开启预期「Next action and owner decision recovered」，关闭预期「feature disabled: review-handoff」。[验收脚本](../tests/probe_workflow.py) · [查看 recording](evidence/features/review-handoff/2d6f50fa1ae65f343eaccbd66d0f3cb39f37c440c3c7ee6da3bbb8e1905b2b6a/recording.gif) · [终端实录](evidence/features/review-handoff/2d6f50fa1ae65f343eaccbd66d0f3cb39f37c440c3c7ee6da3bbb8e1905b2b6a/terminal.svg) |

登记开发和退役功能、复跑开关两态的方法见[功能登记](../tools/feature-catalog.json)。

复跑单项时，在项目根执行以下命令，将 ID、版本、目标替换为本项目值。

```shell
python tools/verify_behavior.py capture --feature ID --version VERSION --target TARGET --out .harnessess/evidence
```
