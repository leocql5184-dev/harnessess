# 从决定到回归测试

## 修改任务交付什么证据

交付时从用户报告的问题或受影响的操作进入，告诉用户怎样操作、原来看到什么、现在看到什么，并在报告中附上可打开的实测文件。每个改变的场景选择对应的证据形式，只有保护场景的重构也要给实录。

| 实际修改 | 交付证据 |
| --- | --- |
| 静态界面 | 同一场景修改前后的 PNG 或 JPG 截图 |
| 单步结果 | `ui` 加 `interaction: single-step`。可用一张结果截图；需证明变化时在同一场景提交前后对照并登记 `comparison: true` |
| 多步交互 | 覆盖操作和结果的 GIF、WebM 或 MP4 录屏，能解码出不同画面 |
| 命令、接口、后台任务或配置 | 按原输入运行该命令、请求或任务，测试打印实际返回值，交付报告展示执行命令、输出和退出状态 |
| 保持行为的重构 | 受影响场景的回归实录 |
| 纯文档修改 | 运行 `python tools/check_delivery.py ci --base <修改前提交>`，打开生成的文档差异预览 |

在原规格的验收场景可登记 `surface`，在交付 JSON 的 `evidence` 中按场景 ID 选择 `ui`、`ui-flow`、`cli`、`api`、`job` 或仅保护场景适用的 `regression`。例如 `"evidence": {"retry": {"surface": "cli"}}` 会从旧版和当前版执行该场景并保存输出。单一已登记的功能入口可提供默认类型。修改多个入口应分别登记场景。

界面变化做前后对照时为 before 和 after 分别填写 file、sha256 和 observed。文件名采用 `docs/evidence/changes/<交付记录文件名去后缀>/<场景 ID>/before.png` 和 `after.png`，流程录屏使用相应视频扩展名。observed 写明从哪个操作看到了什么结果。旧设备或环境确实不可用时，在该场景填 before_gap，说明缺失原因并实际验证当前版。涉及人工判断时打开原图或完整录屏核对内容。使用测试账号和可公开的输入进行采集。

在实际入口的采集脚本中，保存截图或录屏后打印一整行 `HARNESS-MEDIA <场景 ID> <本次实录的 SHA-256>`。无法自动采集时由独立审读者打开附件，在该场景的 `visual_review` 中填写 by、reference、criterion（场景预期原文）、observed、verdict（pass）及对应 before、after 文件的 SHA-256。内容核对聚焦原问题和操作结果。修改二进制文档时，可在截图或录屏场景的 `documents` 列出所展示文档的仓库相对路径。

本地执行 `check_delivery.py verify <记录>` 后，`check_delivery.py status <记录>` 给出 HTML 报告位置。报告内含截图、录屏或文本实录，可以单独打开和交付。工作树或证据改变后重新验证。GitHub CI 将本次生成的报告作为附件，并在运行摘要中提供链接。定制 CI 运行相同的交付命令，保存 `.harnessess/deliveries/*.html` 为当次构建附件。

## 什么时候追问

先查简报、现行规格、代码和测试。按需要独立验收的改动和影响判断，沿用已有决定。

| 任务 | 如何处理 |
| --- | --- |
| 一起调整登录、注册和找回密码，或单独改变权限边界、迁移数据、改变公共接口兼容性 | 多项改动或单项影响大，启动 Grill Me，即使需求已经清楚 |
| 修一处提示语、调整一个局部样式，或在多个文件做同一处机械替换 | 小改动跳过访谈。仅在缺少关键决定时直接追问 |
| 新增局部筛选、一般跨模块修改或暂时不明的影响 | 中改跳过自动访谈，范围确认一次，交付前独立审实现 |
| 用户明确要求 Grill Me | 不限任务大小，按要求启动 |

在项目根运行 `python -B -X utf8 tools/grill_me.py --event large`。small 和 medium 跳过，旧事件 many、major 仍可启动，点名用 `--event requested` 或省略参数。按 Matt Pocock 的 [grill-me 原版入口](references/matt-pocock/grill-me.md) 执行输出的 [grilling 原版指令](references/matt-pocock/grilling.md)。修改前只允许读文件时，先只读核对 `tools/workflow-gates.json` 中的 `grill-me` 为 true，再读取原版指令。开关关闭或无法核实时停止分派。已委托实施时，在访谈末尾用一张最终方案卡同时收取范围授权。

本任务已启动访谈后，正常回答继续当前轮次。插话后重新触发，包括补充、纠正、临时提问和回答中新增的要求。先回应插话，再用 `--event interrupt --active` 重新加载原版访谈。只读环境重新核对开关并重读原文。保留有效答案，按最新要求重排问题。明确叫停、换任务、完成任务或 `/he` 后清除当前任务的访谈状态。

访谈状态由当前对话提供，脚本不保存聊天记录。小改动、正常回答及结束无需调用命令。测试时可用 `--event small`、`--event answer --active` 和 `--event end` 分别核对 `skip`、`continue`、`stop`。没有已启动的访谈时，单独的 `--event interrupt` 返回 `skip`。

这两份文件随项目离线分发，保留上游原文。[固定上游版本](https://github.com/mattpocock/skills/tree/9169c92c5e536f285f006f878095963b4afc675e/skills/productivity) · [MIT 许可](references/matt-pocock/LICENSE.txt)

## 规格中的长期场景

容易把“分析方案”理解成“立即实施”时，先复述本轮要交付什么、获准做什么，再按已明确的范围行动。用户只要求预览时交付只读结果；后续明确委托实施时，按改动等级核对授权。日常澄清只问影响验收或授权的未决问题。

在 `docs/product-specs/` 的权威规格里记录决定来源和可观察行为，在同一页用语言标记为 `harness-acceptance` 的 Markdown 围栏存放 JSON 数组。每个场景的 ID 在项目中唯一并保持稳定。依据写用户确认的要求或项目已采用的规范条款，正文链接原始材料。取代旧规则时更新原条目、写明原因，并链接相关计划或设计决定。

下面的 JSON 示范一个命令行导入项目的两种行为，使用时替换成实际测试。围栏仅使用 JSON 时作展示，标为 `harness-acceptance` 后检查器才执行其中的命令。

```json
[
  {"id":"retry-once","kind":"change","basis":"导入规格第 2 条：重试复用任务","expect":"同一任务重试只写一份","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_retry"],"old_failure":"expected one import"},
  {"id":"new-task","kind":"preserve","basis":"导入规格第 1 条：新任务独立","expect":"同一文件可在新任务导入","test":"tests/test_import.py","command":["python","tests/test_import.py","ImportTest.test_new_task"]}
]
```

业务实现发生变化时，即使提交标题和 PR 没有 bug 标签，CI 也会查找经过验证的交付记录。涉及行为的改动关联 change 回归。纯保行为重构可提交经独立审查的 preserve-only 记录。每次行为变更考虑 change 和 preserve 两面。尚无旧行为的全新入口、只保行为的重构可在规格中说明适用范围。可复现 bug 先用独立的预期值通过真实入口重现，再修复；保留测试并纳入日常 CI。人工场景使用 `id/kind/basis/expect/manual/gap`，在 manual 写可重复的操作和预期，在 gap 写当前局限，并在质量记录附实际观察和日期。

## 运行和交接

### 登记核心功能的用户入口

若现有场景的 `command` 已通过正式入口操作并断言结果，`entry` 只需填写 `via` 和 `output_line`，运行器会复用原命令。

在同一场景增加 `entry`。例如某个报表项目的导出场景原有函数回归测试，真实用户还要能从命令行导出一行已知数据：

```json
{
  "id": "export-example", "kind": "preserve",
  "basis": "报表规格要求支持从命令行导出", "expect": "导出示例订单，首行是 order-17,42",
  "test": "tests/test_export.py", "command": ["python", "tests/test_export.py"],
  "entry": {
    "via": "用户在项目根目录执行 reports export",
    "command": ["python", "-m", "reports", "export", "--sample"],
    "output_line": "order-17,42"
  }
}
```

为每条关键用户旅程选实际调用点，直接操作 CLI、公开 API、界面或库的公共接口。遇到 HTTP、界面或文件结果，可复用项目的端到端测试驱动；在核对状态码和响应内容、页面状态或文件内容后才向标准输出打印预定的一行。入口命令须成功退出，输出必须包含完全一致的独立行。采用可重复的测试数据和隔离环境。若原 `command` 已走真实入口，两处可以登记相同命令，日常验收只执行一次。用于历史对照的新测试驱动或样例列入 `test` 或 `fixtures`；真实产品实现从被验证版本读取。

只能人工验收时，在已有 `manual/gap` 场景中写 `"entry":{"via":"报表页面 → 导出按钮"}`，记录操作与实际观察。运行报告分别计数自动和人工入口。新模板启用 `"require_entry":true`，进入 active 的项目至少登记一条核心旅程。已有定制套件保留原配置，暂未登记时报告 `ENTRY GAP`；升级时补入核心旅程并启用该设置。立项阶段仍可记录 planning。巡检时按关键功能逐项核对；入口数量本身不代表覆盖了全部功能。

在仓库根目录运行。项目采用的运行时、环境变量、依赖安装和服务准备步骤写入质量记录，并配置到项目 CI。

| 命令 | 用途 |
| --- | --- |
| `python tools/verify_behavior.py list` | 列出权威规格、依据、预期、用户入口、验证命令和预期输出，标明未登记入口的场景。 |
| `python tools/verify_behavior.py run --behavior-only` | 运行常规套件及行为验收。人工项单列。 |
| `python tools/review_gates.py run` | docs-review 验证常驻入口、开关两态及按需变异。旧版 verify_behavior.py run 已含此步骤。 |
| `python tools/verify_behavior.py compare --base <提交> <场景ID> ...` | 对本轮变更做基线比较。change 须按 old_failure 的特征失败后转绿；preserve 须两端都绿。 |
| `python tools/verify_behavior.py review --base <提交>` | 撤销已登记保护时要求按本次范围确认；其他测试变化给出复核提示。添加 `--strict` 可阻断所有复核信号。 |

在 `tools/harness-suite.json` 中填入项目已有的完整测试入口，例如 `{"stage":"active","require_entry":true,"commands":[["python","-m","unittest","discover","-s","tests"]],"reason":""}`。选择能实际发现并运行用例的命令。无实现的立项阶段可用 `planning`，留下具体原因及空 commands；输出明确标示尚无运行证据。初始 `pending` 会令行为检查失败。运行命令使用参数数组，shell 管道可放进受版本管理的项目脚本。

compare 会从本地 Git 提交创建临时副本，把当前条目的 test 和可选 fixtures 数组中的测试辅助文件放进基线，然后分别执行同一条目标测试。fixtures 只列测试输入和辅助代码。old_failure 填能区分该故障的一整行实际诊断，Python AssertionError 可只填消息正文。每个命令只验证所选目标，避免其他用例干扰基线结果。依赖安装、找不到测试等错误应当单独修复。需要特殊环境时可在项目原有隔离环境手工执行相同对照并记录输出。没有可复现历史基线时如实记录。

## 独立复核

如果依赖装在工作树内（例如 Node 项目的 node_modules），在 `tools/harness-suite.json` 里配置 `"baseline_setup":[["npm","ci"]]` 或本项目的等效命令。检查器会在临时检出的旧版运行这些命令，再放入目标测试；当前版本沿用项目 CI 的环境。准备失败会报告环境错误。

准备实施前先按下方交付流程识别高影响工作。完成后再核对代码和测试。

对跨模块、旧数据、公共接口或取代历史承诺的变更，以及 review 报出的删测、跳过、断言变更等信号，交给独立复核者查看原始需求、旧规格、实际 diff 和执行结果。还要检查快照是否盲目更新、预期值是否复制实现以及断言变弱等需要判断的情况。在已有计划、质量页或 PR 记录具体文件、复核人、依据与处置。缺少独立复核时保留待审状态。日常 CI 的差异报告提供线索；严格模式适合由项目选择设为强制检查。后续 CI 持续运行现行场景，历史对照留在引入变更的那一轮。

## 从原文查项目记忆

在项目根运行 `python tools/check_delivery.py memory --scenario retry-once`。也可用 `--feature <功能ID>` 或 `--work-item <工作项原名>`。脚本直接读取当前规格、功能登记、交付和历史补录。结果列出来源文件、原话行号、明确覆盖的场景和回归命令。同次交付仅是线索。来源失效、场景缺失或没有匹配时会报错。无记录不能证明没有依赖。继续阅读相关完整规格、功能清单、架构与实现，按影响范围扩大检查。

## 自动建立一份交付记录

把下面的文件名、行号、身份和编号换成实际来源。命令按工作项分阶段执行。新建命令在开工时读取 Git HEAD，也可通过 `--base` 明确指定已经记录的完整基线。现有同名文件会保留。类型不明确时传入 `--evidence 场景ID=cli` 等实际证据类型。短答复所在行必须紧跟对应范围编号。

```text
python tools/check_delivery.py create docs/exec-plans/changes/retry.json --work-item retry --type bugfix --size medium --implementer Builder --scenario retry-once --scenario new-task --evidence retry-once=cli --evidence new-task=cli --source docs/product-specs/import.md:12 --decision docs/product-specs/import.md:14
python tools/check_delivery.py confirm docs/exec-plans/changes/retry.json --source docs/product-specs/import.md:17 --by Owner --reference "原始卡片位置"
python tools/check_delivery.py plan docs/exec-plans/changes/retry.json
```

有已评估的范围草案时，直接用 `create <记录> --draft <仓库相对路径>` 或 `--draft -` 从标准输入读取原 preview 草案（receipt、scenarios）。继承原分级、风险、基线、决定和证据方式，核对现行规格与原文。不得从历史任务继承授权或评审。没有草案时，按已有分级填一次 size，可重复传入 `--risk`、`--feature`、`--scenario`。场景默认沿用规格的 change/preserve，临时改变角色用 `--change` 或 `--preserve`。证据方式取自场景或唯一的功能入口类型，不明确时按下文补齐后重新预览。单条决定覆盖本次所有场景，多条决定分别对应不同场景时使用原草案。`--source` 和 `--decision` 分别定位需求原话和已确定的决定。

小改沿用原规则。中大改用 confirm 绑定实际答复和出处。大改在 plan 前另执行 `plan-review <记录> --scope <范围编号> --by <独立评审人> --reference <评审出处> --observed <实际观察> --verdict pass`。只能录入真实通过的评审。未通过或需要修订时保留待审，禁止代签。

## 同一轮等待实现评审

中大改可在 **只依赖项目文件和当前运行时、可复现的本地 Python 命令** 上用 `python tools/check_delivery.py verify <记录> --review-stdin`。明确登记 cli 或 regression 类型。实测后保持进程运行，把实际结果、实现编号和代码交给独立评审者。通过后从标准输入提交一行原始 JSON，填写 implementation（本轮实现编号）、by、reference、observed、verdict。脚本核对编号、身份、会话原件和工作区，自动关联范围并保存评审及原报告。中断、失败或内容变化时重新验证。不从磁盘复用上次成功结果。隔离环境、Git 忽略的依赖、外部服务、人工或界面证据使用常规流程。原 verify 输出和 CI 实测保持不变。

## 每次 bugfix 的交付记录

在 `docs/exec-plans/changes/` 新建一个以工作项命名的 JSON 文件，例如 `retry.json`。长期场景留在产品规格，此处仅引用 ID。一条已有的测试可以保护多次修复。

```json
{
  "work_item": "owner/repo#17",
  "type": "bugfix",
  "evidence": {"retry-once": {"surface": "cli"}},
  "change": ["retry-once"],
  "preserve": ["new-task"]
}
```

开工时用 `git rev-parse HEAD` 记下有缺陷的版本，将完整提交号加入记录的 `base`。它使一次修复分多次推送时仍能重放最初的故障。运行 `python tools/check_delivery.py verify docs/exec-plans/changes/retry.json --base <修复前提交>`。通常采用记录所固定的基线；PR 中若该提交已经属于目标分支历史，就按目标分支当前基线验证，避免把已合并的修复再次算成本次修复。每个自动 change 须在旧版出现指定诊断、修复版通过，每个自动 preserve 须两端通过。复用旧场景时可在本次记录用 `"old_failure":{"retry-once":"expected one import"}` 指定本次故障。只有一个全新版本可用时，填具体 `baseline_gap`，结果单列为 CURRENT ONLY。

人工场景在规格中写 `manual` 与 `gap`，在本次记录添加实际观察，例如 `"manual_evidence":{"large-label":{"file":"docs/QUALITY_SCORE.md","quote":"2026-12-07 真机 A，字号 200%，所有按钮名完整显示。"}}`。quote 必须与文件中的一整行相符。交付时列出步骤、观察和仍需依赖的环境。人工项不计入自动回归覆盖。

## 高影响工作的开工确认

数据迁移、公共 API 兼容变化、权限边界变化、取代旧承诺分别写为 `data-migration`、`public-api`、`permissions`、`prior-promise`。数据删除、安全、对外操作、难以撤销分别用 `data-deletion`、`security`、`external`、`irreversible`。行为增强可使用 `"type":"change"`，同时是修复时继续用 `bugfix`。在同一记录增补如下字段。引用仓库文档的一整行原文；来源是对话或 issue 时，在仓库保留必要摘录与原始出处。

```json
{
  "risks": ["public-api"],
  "decisions": [{
    "decision": "重试复用任务，显式新建导入仍会创建任务。",
    "file": "docs/product-specs/import.md",
    "quote": "同一个任务重试只写一份；用户显式新建的任务独立导入。",
    "covers": ["retry-once", "new-task"]
  }]
}
```

1. 范围卡确认前尚不能写入项目时，使用个人技能的 `scripts/scope_gate.py preview` 在内存预览同一份草案。已有材料时，填好产品规格中的实际例子与观察方法，运行 `python tools/check_delivery.py preview <记录路径>`，测试文件可以稍后实现。只适用 change 或 preserve 时，在 `scope_note` 解释原因。
2. 给决策人看一张简短的清单。列出来源、具体改变、需保护的结果和验证方法，附预览编号。原生卡答复“确认实施”或 Grill Me 的“确认方案并实施”可以直接复用。其他已支持的答复包括“确认”或“同意按清单实施”，这时把展示过的 `Scope ID: <编号>` 和实际答复按相邻两行摘录。也支持直接回复 `确认 <编号>` 或 `Approve <编号>`。对方可以纠正其中一项，更新规格、重出清单后再确认。避免向用户展示原始 JSON。
3. 把实际答复原文摘录到独立的来源文档；在记录里填 `confirmation` 对象，包含 `by`、`reference`（原对话、会议记录或 issue 评论位置）、`file` 和 `quote`（确认原文）。有同范围的已确认记录即可复用。运行 `python tools/check_delivery.py plan <记录路径>`，通过后开始实现。在交付时用 `verify` 复核。验收预期、方法、决定或保护边界变化会使旧编号失效。原始出处供人复核，脚本检查引文和范围一致性。

## CI 如何识别本次工作

### 新功能和重要行为变更

同一任务只分级一次。预览和正式记录的 `size` 沿用范围分级结果，也用于 Grill Me。评审次数按完整实施任务计算，用户确认和自动测试不占次数。仅规划时止于计划阶段。

| size | 场景 | 独立评审要求 |
| --- | --- | --- |
| small | 单一局部、保留原规则、可撤回且验证明确的文案、样式、修复或等价重构 | 0 轮。自检和回归照常，纯 preserve 的业务交付仍遵守 CI 的独立保护要求 |
| medium | 新增普通功能、改变一般规则、跨模块或影响尚不明确 | 1 轮。确认后 plan 核对来源与覆盖，交付时只审实现 |
| large | 多项独立目标、核心流程或任一高影响风险 | 2 轮。确认后先审计划，实现后另请一位独立评审者审实际改动 |

交付工具从已声明信息检查最低等级。登记功能的 change 至少为 medium，带既有功能 ID 的局部 bugfix 仍可为 small。非空 risks 或 `alignment: true` 强制 large。缺少 size 的旧记录沿用原范围摘要，普通功能默认 medium，未标风险的普通修复仍走原回归路径。已评估的聊天草案须填写相同的 size。带用户确认或计划评审的记录不能降为 small 跳过核对。新记录声明 size，不能把未知影响填为 small。工具不能从改动行数推断业务风险。

小改有 Git 基线时，verify 发现删测、断言删除或变更、疑似跳过测试等信号，将额外要求一次独立实现评审。用本次输出的 Scope ID 和 Implementation ID 记录观察，不重复要求用户授权。只改测试且没有交付记录时，CI 同样拦截这些信号。无基线也要人工检查保护是否减弱。用户点名增加评审时按要求执行。既有撤销保护审批仍有效。

在新功能的交付记录使用 `type: change` 并登记涉及的 features；重要变化填写 risks，其他需要同等审查的工作用 `alignment: true`。从适用规格和用户原话列出每一项决定的 file、逐行原文 quote、decision 和 covers。来源页面保留实际说话人、对话或评论位置。会改变验收的歧义要给出一个“算”和一个“不算”的具体例子。运行 preview，把改变、保护、检查命令或人工观察和范围编号给用户看；真实确认写入上节的 confirmation。

中大改记录都填 implementer。仅大改必填 reviews.plan。评审者使用独立的全新上下文，只读核对用户原话、纠正与计划，检查是否有遗漏、越界以及验收能否发现做偏的结果。大改计划记录如下。

遇到会改变验收结果的术语，在记录中填写例如 `"terms":{"重复":{"counts":"retry-once","excluded":"new-task"}}`。两侧分别引用已覆盖且相异的具体场景，preview 会展示实际预期。术语判断改变后重新确认该范围。

```json
{
  "implementer": "实际开发者",
  "reviews": {
    "plan": {
      "by": "实际计划评审者",
      "reference": "可追查的原始评审位置",
      "scope": "preview 输出的 Scope ID",
      "verdict": "pass",
      "observed": "具体说明正反例、需求出处和验收之间的关系"
    }
  }
}
```

对照原始消息确认来源与语义。脚本核对逐行引文、覆盖、范围、评审记录和身份字段，真实作者由原始记录核实。有疑问写明问题并保留待审。计划检查 `python tools/check_delivery.py plan <记录>` 通过后，按本次授权行动。仅规划到此结束。

实施时运行适用的基线对照、回归和套件。用 `python tools/check_delivery.py verify <记录> --base <开发基线>` 核对测试并取得 Implementation ID。在 reviews.implementation 中使用上例结构并增加 implementation 字段记录该编号，重新运行 verify。实现评审者对照原要求、范围、实际差异和测试证据。开发者不能担任评审者，大改两轮必须由不同的独立评审者进行，不能换名代签。保留原始意见出处。只复审原问题、修复及直接影响，改过实现需引用新编号。

日常交付用 `python tools/check_delivery.py status <记录> --daily` 核对本次实测。本机交付用 `installed` 分别验证安装内容与实际运行状态。正式发布在生成候选之后运行 `python tools/check_delivery.py status <记录> --bundle .harnessess/evidence --version <候选版本> --target <发布目标>`，对照当前页与成功发布回执。确认发布时间、下线及恢复的方法见[当前发布与证据](RELEASES.md)。CI 用基线比对新登记的功能 ID，遗漏收据也要处理；重要语义变化由工作项声明。明确的小修复继续使用原有修复收据。

- push 与 PR 会检查本次新增或更新的交付记录。日常完整测试继续运行所有现行自动场景。已合并的旧修复只在显式重放时再做历史对照。
- PR 或它会关闭的 issue 使用 `bugfix`、`high-impact` 标签。每个带标签的关联 issue 均须有对应记录，`work_item` 写成 `owner/repo#编号`。带标签的 PR 可引用自身或它会关闭的 issue，也可在 PR 正文独立一行写 `Harness-Delivery: docs/exec-plans/changes/retry.json`。缺失或错配会令检查失败。只有 issue 标签变化时，在 PR 上重新运行作业以读取新值。
- 非 GitHub CI 或本地运行 `python tools/check_delivery.py ci --base <提交> --require bugfix`，高影响工作可同时指定 `--require high-impact`。GitHub 作业用只读元数据识别标签；行为检查本身使用本地 Git、Python 与项目测试。要求合并前必须通过时，把相应作业设为仓库的必需状态检查。

## 确认撤销已有保护

撤销或替换已登记的用户入口及其观察条件也进入本节的范围确认。测试文件等价迁移时可保留原保护。涉及高影响工作的范围预览会展示入口及预期输出。

默认的差异审查会列出被删除的验收 ID、从自动降为人工的场景、被撤掉或替换的测试与夹具，以及改用其他命令的已登记场景。每个关联场景继续用相同命令运行同一内容、仅调整文件路径时可以直接通过。普通断言改写等线索保留在审查输出。

需要有意撤销时，先把列出的变更、原因和替代保障给有决策权的人核对。命令会输出本次 Git 基线与撤销范围对应的编号。GitHub 项目在本仓库的 issue 或 PR 里，由 owner、member 或 collaborator 的个人账号单独发布完整的 `Approve protection change <编号>` 评论。在 `docs/exec-plans/protection-approvals/<编号>.json` 写入 `{"comment": 12345}`，数字取自评论链接的 `#issuecomment-12345`。CI 会通过只读 API 读取原评论，核对身份类型、仓库关系和原文。更新文件后重跑检查。使用 `review --base <提交> --github-repo OWNER/REPO` 可以在本地重演。

其他平台可由受信任的 CI 或人工验收者提供仓库外的 JSON 文件，含 `by`、`reference` 和逐字确认的 `quote`，用 `review --base <提交> --approval-file <外部文件>` 检查。此方式由提供方负责核实人的身份和原始出处。基线或撤销范围变化后重新核对编号。其余测试和交付检查仍须通过。

交付前按[12 种真实验收证据](ACCEPTANCE_EVIDENCE.md)核对本次操作、反馈和最终结果。单步结果可用截图或前后对照；顺序和多步反馈需要连续录屏。

## 修复如何受到持续保护

只读和仅讨论方案不授权写入。用户明确委托实施，且改动只有一个局部目标、沿用既有规则、可直接撤回、有明确验法、无高风险时，小改动免弹框。新增功能、跨模块、影响不明等中改须确认一次。多项独立改动、核心流程、数据迁移或删除、权限与安全、公共接口兼容、取代旧承诺、外部副作用或难以撤回的操作按大改处理。中大改动在写入前用原生卡列出改动、保留和验收。Grill Me 最终卡选择“确认方案并实施”可同时授权，无需再问。只确认方案、取消或未答均不授权。同一任务沿用有效授权，范围、风险、保留项或验法变化时重新判断。

每项 bug 修复在交付记录的 `change` 列出规格场景。优先复用或新写能重现原故障的脚本，保存在项目的持久测试目录，登记实际命令。能自动检查的部分与需要人工观察的部分拆开。人工项写明步骤、实际观察和仍不能自动判断的原因。

`verify_behavior.py run` 从交付记录读取场景，常规套件逐一执行。删除仍被修复记录引用的场景会使套件失败。`check_delivery.py verify` 生成带前后证据的报告。`check_delivery.py status` 可随时查看本次各项修复对应的测试、命令及状态。只跑过本机的报告显示「本地套件已通过，CI 待核实」。只有 GitHub Actions 对应提交实际运行套件时才显示 CI 工作流和运行编号。其他 CI 需另附实际日志。
