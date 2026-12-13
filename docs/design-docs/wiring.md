# 可执行入口及其调用方

<!-- harness-status: grounded -->

| 使用时机 | 用户或服务入口 | 被调用实现与检查 |
| --- | --- | --- |
| 初始化、升级、旧项目重构 | [harnessess 技能](../../skills/harnessess/SKILL.md) | [init](../../skills/harnessess/scripts/init.py) 和 [restructure](../../skills/harnessess/scripts/restructure.py)；后者调用前者的模板选择逻辑。 |
| 知识库就绪 | [项目知识库 CI](../../.github/workflows/harnessess.yml) | 根目录 [check_harness](../../tools/check_harness.py)，检查本仓库。 |
| 日常回归与修复交付 | [研发 CI](../../.github/workflows/test.yml) | 根目录 [verify_behavior](../../tools/verify_behavior.py) 和 [check_delivery](../../tools/check_delivery.py)，包括确认、历史对照、测试撤销检查及 PR 关联 issue 查询。 |
| 新功能与重要行为变更 | 根入口 → 规格、交付记录 → preview、plan、verify | 中大改先确认决定与验收范围。中改独立审实现，大改由两位不同的独立评审者分别审计划和实现。行为套件生成候选后，CI 的 status 展示本次涉及的功能、证据和当前发布版本。 |
| 文档扫描 | [文档 CI](../../.github/workflows/docs-review.yml) | 根目录 [scan_docs](../../tools/scan_docs.py)；同一工作流执行 docs-review 测试套件。 |
| 补录历史证据 | 研发 CI 和本地 [check_history](../../tools/check_history.py) | 加载原交付提交的规格、代码和测试，在隔离检出中重演旧红新绿；本次工作仍由当次交付记录验证。 |
| 完整文档审查 | [显式调用 docs-review](../../skills/docs-review/SKILL.md) | [扫描](../../skills/docs-review/scripts/scan_docs.py)、[计划及阶段校验](../../skills/docs-review/scripts/validate_docs_review.py)、[分片准备](../../skills/docs-review/scripts/prepare_closure_audit.py)、[独立报告校验](../../skills/docs-review/scripts/validate_closure_audit.py)和[报告合并](../../skills/docs-review/scripts/merge_closure_audits.py)。 |
| 恢复审查 | [交接说明](../../skills/docs-review/references/handoff-and-ci.md) | [检查点](../../skills/docs-review/scripts/review_checkpoint.py) 的 save、list、resume，配合原始审批和证据。 |

发布目录保存下游可独立使用的实现；本仓库的标准命令转入同一份实现。完整人工审查按使用者指令触发。测试程序通过 unittest 发现或通过产品规格里的命令执行。

依据：[架构地图](../../ARCHITECTURE.md)、[接线回归测试](../../tests/test_project_wiring.py)。

当前工作流已激活功能清单由根 [AGENTS.md](../../AGENTS.md) 导航到[功能表](../FEATURES.md)。[docs-review 独立入口](../../skills/docs-review/scripts/review_gates.py)负责开关控制、变异及常驻入口验证。项目模板包含同版实现。普通扫描器只读，普通 CI 分别执行增量实测和行为回归，正式发布的专用标签启用发布范围全量实测。本机交付从 check_delivery.py installed 分开核对文件及运行证据。日常、指定、完整验收和[历史预览](../RELEASES.md#按场景实测)共用场景登记。

当前清单根据开关和实际入口实录生成。成功部署另记入[部署记录](../DEPLOYED_FEATURES.md)。文档审查核查公开承诺与入口证据，操作见[发布与证据](../RELEASES.md)。
