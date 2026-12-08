# 从决定到回归测试

## 什么时候追问

立项时核对使用者、范围和成功场景；已有项目先读现行规格、设计决定、代码及测试。在形成草案后、定稿前，用正反例澄清会改变验收或破坏兼容的歧义，提出建议与影响。已有决定直接引用。实现中若必须改变承诺，重新确认该项。已明确的修复直接进入复现。此方法参考 [Matt Pocock 的 grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md)。

## 规格中的长期场景

在 `docs/product-specs/` 的权威规格里记录决定来源和可观察行为，在同一页用语言标记为 `harness-acceptance` 的 Markdown 围栏存放 JSON 数组。每个场景的 ID 在项目中唯一并保持稳定。依据写用户确认的要求或项目已采用的规范条款，正文链接原始材料。取代旧规则时更新原条目、写明原因，并链接相关计划或设计决定。

下面的 JSON 示范一个命令行导入项目的两种行为，使用时替换成实际测试。围栏仅使用 JSON 时作展示，标为 `harness-acceptance` 后检查器才执行其中的命令。

```json
[
  {"id":"retry-once","kind":"change","basis":"导入规格第 2 条：重试复用任务","expect":"同一任务重试只写一份","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_retry"],"old_failure":"expected one import"},
  {"id":"new-task","kind":"preserve","basis":"导入规格第 1 条：新任务独立","expect":"同一文件可在新任务导入","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_new_task"]}
]
```

每次行为变更考虑 change 和 preserve 两面。尚无旧行为的全新入口、只保行为的重构可在规格中说明适用范围。可复现 bug 先用独立的预期值通过真实入口重现，再修复；保留测试并纳入日常 CI。人工场景使用 `id/kind/basis/expect/manual/gap`，在 manual 写可重复的操作和预期，在 gap 写当前局限，并在质量记录附实际观察和日期。

## 运行和交接

在仓库根目录运行。项目采用的运行时、环境变量、依赖安装和服务准备步骤写入质量记录，并配置到项目 CI。

| 命令 | 用途 |
| --- | --- |
| `python tools/verify_behavior.py list` | 检查场景格式、ID 和测试路径，列出依据、权威规格、预期和测试。 |
| `python tools/verify_behavior.py run` | 运行常规套件及各项自动验收，任一命令失败即失败。人工项单列。 |
| `python tools/verify_behavior.py compare --base <提交> <场景ID> ...` | 对本轮变更做基线比较。change 须按 old_failure 的特征失败后转绿；preserve 须两端都绿。 |
| `python tools/verify_behavior.py review --base <提交>` | 审查相对基线的测试、验收场景与 CI 差异；添加 `--strict` 可在发现复核信号时返回 2。 |

在 `tools/harness-suite.json` 中填入项目已有的完整测试入口，例如 `{"stage":"active","commands":[["python","-m","unittest","discover","-s","tests"]],"reason":""}`。选择能实际发现并运行用例的命令。无实现的立项阶段可用 `planning`，留下具体原因及空 commands；输出明确标示尚无运行证据。初始 `pending` 会令行为检查失败。运行命令使用参数数组，shell 管道可放进受版本管理的项目脚本。

compare 会从本地 Git 提交创建临时副本，把当前条目的 test 和可选 fixtures 数组中的测试辅助文件放进基线，然后分别执行同一条目标测试。fixtures 只列测试输入和辅助代码。old_failure 填能区分该故障的一整行实际诊断，Python AssertionError 可只填消息正文。每个命令只验证所选目标，避免其他用例干扰基线结果。依赖安装、找不到测试等错误应当单独修复。需要特殊环境时可在项目原有隔离环境手工执行相同对照并记录输出。没有可复现历史基线时如实记录。

## 独立复核

对跨模块、旧数据、公共接口或取代历史承诺的变更，以及 review 报出的删测、跳过、断言变更等信号，交给独立复核者查看原始需求、旧规格、实际 diff 和执行结果。还要检查快照是否盲目更新、预期值是否复制实现以及断言变弱等需要判断的情况。在已有计划、质量页或 PR 记录具体文件、复核人、依据与处置。缺少独立复核时保留待审状态。日常 CI 的差异报告提供线索；严格模式适合由项目选择设为强制检查。后续 CI 持续运行现行场景，历史对照留在引入变更的那一轮。
