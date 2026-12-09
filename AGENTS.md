# harnessess 开发入口

本仓库发布两个独立的技能。新对话先看[架构地图](ARCHITECTURE.md)、[已有行为承诺](docs/product-specs/behavior-verification.md)与[正在进行的计划](docs/exec-plans/active/README.md)。检查某项能力是否真正接通时，从[用户入口与 CI 对照表](docs/design-docs/wiring.md)进入实际命令。

跨模块开发先记基线和可接手的计划。修复应同时留下产品场景、真实失败诊断、登记的测试和当次交付记录。在本仓库根目录运行 `python tools/check_harness.py --ready` 与 `python tools/verify_behavior.py run`；其他检查见[质量记录](docs/QUALITY_SCORE.md)。

<!-- harnessess:navigation -->
## harnessess 项目导航

从本次任务涉及的入口开始阅读。优先遵循用户给定的约束和当前仓库中更具体的协作说明。

| 需要了解的事 | 入口 |
| --- | --- |
| 用户、目标、范围、验收 | [产品原则](docs/PRODUCT_SENSE.md) · [产品规格索引](docs/product-specs/index.md) |
| 当前启用的功能、开关两态和入口实录 | [当前工作流已激活功能清单](docs/FEATURES.md) · [交付与复跑](docs/RELEASES.md) · [12 种验收原件](docs/ACCEPTANCE_EVIDENCE.md) |
| 代码组织、依赖方向、运行入口 | [架构地图](ARCHITECTURE.md) |
| 已采用的设计及其理由 | [设计索引](docs/design-docs/index.md) · [设计指南](docs/DESIGN.md) |
| 界面实现、交互验证 | [前端指南](docs/FRONTEND.md) |
| 复杂任务的进度、决策和验收 | [执行计划说明](docs/PLANS.md) · [技术债](docs/exec-plans/tech-debt-tracker.md) |
| 交接或恢复正在进行的文档审查 | [检查点和恢复方法](docs/PLANS.md#文档审查交接) · `$docs-review resume <名称>` |
| 项目检查命令、证据和差距 | [质量记录](docs/QUALITY_SCORE.md) |
| 需求有歧义、修 bug、保护旧行为、审查测试差异 | [行为验收规范](docs/ACCEPTANCE.md) |
| 运行、诊断、恢复与数据边界 | [可靠性](docs/RELIABILITY.md) · [安全](docs/SECURITY.md) |
| 数据结构和外部资料 | [数据结构](docs/generated/db-schema.md) · [参考资料](docs/references/) |

开始任务时核对规格、实现和当前计划。需求或架构变化时，同步更新对应页面和索引。将复杂任务的进度写进仓库，交接时留下可执行的验收步骤。

当分析与实施的范围容易混淆时，先用一句话复述本轮交付物和授权。“先看看怎么改”进入只读分析；用户随后明确同意实施，就按已讨论的范围推进。仍会影响验收的分歧用 Grill-me 澄清。

接入项目和变更核心行为时，在原产品规格登记用户入口、操作和预期。让现有 CI 从该入口运行并核对用户能观察到的结果。用 `python tools/verify_behavior.py list` 查看入口与证据的对应关系，人工验证的步骤和缺口单列。

在仓库根目录运行 `python tools/check_harness.py --ready`。再运行 `python -X utf8 tools/scan_docs.py --repo-root . --ci` 检查文档回归。项目行为另按质量记录中的命令验证。

行为变更先核对原始需求、现行规格和测试。有不同解释会改变验收时，用正反例追问。涉及数据迁移、公共 API 兼容、权限边界或取代旧承诺时，在动手实现前运行 `python tools/check_delivery.py preview <记录>`，向人展示决定出处、change/preserve 场景与观察方法，留存真实确认并通过 `plan <记录>`。每个 bugfix 关联可复用的实际回归用例，并用 `verify <记录> --base <提交>` 核对修复证据。记录格式和人工项要求见[行为验收规范](docs/ACCEPTANCE.md)。提交前运行 `python tools/verify_behavior.py run` 及 `review --base <提交>`。

## 维护约定

- 设计和产品规格从各自的索引用相对 Markdown 链接指向具体页面，例如 `[规格名称](文件名.md)`。文件名含空格时在括号内用尖括号包住路径。
- 新增设计、规格和生成页，以及模板中有状态标记的页面，在正文单独一行保留 `<!-- harness-status: pending -->`。有来源后改为 `grounded`，在独立的一行以“依据：”开头给出出处。项目确实用不到的示例页可标记为 `not-applicable` 并写明原因。架构地图、产品索引和质量页应记录本项目的真实阶段与证据。
- 软件依赖、数据结构或用户旅程变更时，在同一次变更中核对相关文档。阶段交接或例行巡检时，沿链接复跑关键步骤，核对文档是否仍与实现相符，将实际发现写回对应页面。
<!-- /harnessess:navigation -->
