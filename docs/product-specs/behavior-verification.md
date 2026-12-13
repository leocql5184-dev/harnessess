# 研发工作流的行为承诺

<!-- harness-status: grounded -->
<!-- released-feature: document-scan -->
<!-- released-feature: behavior-check -->

依据：[用户可调用的研发工作流](../../skills/harnessess/SKILL.md)、[入口与 CI 接线](../design-docs/wiring.md)和下列按场景运行的回归测试。

## 日常验收、本机安装与发布

用户原话（2026-12-13）

按你说的改吧，feature.md留不留？

确认 43418fd40190ca79

保留 [FEATURES.md](../FEATURES.md) 作为当前激活功能、用户入口、实测原件的主入口。日常研发与普通 CI 运行增量验收、行为与回归检查。安装后核对实际目录的内容，运行证据单独核实，明确区分待重载和未核实。项目显式启用正式发布后，只有发布范围完整复验且收到匹配的成功回执，才能更新部署记录。保留旧命令、历史原件和定制 CI。

## 既有行为承诺

使用者已确认四项目标：识别变更与需保持的行为、让修复成为长期测试、从决定追溯到验收、审查测试本身。既有约定和明确授权直接沿用。

2026-12-12，用户在本轮对话中提出并确认开关验收的分工。

可以的，我认为开关是否控制功能这一块就已经可以全部都给docreview了，然后我们之前那四个是不是就只剩下change和preserve了？还有关于开关什么时候需要加，你来吧

确认 f6eb4bb5ffe547ad

研发侧判断开关需求并保留 change 与 preserve。docs-review 独立负责功能入口、开关双态和按需变异测试。普通扫描只读，常驻功能可不设开关。保留原开关、旧命令兼容和定制 CI。 交接与验收步骤见[执行记录](../exec-plans/completed/docs-review-gates.md)。

2026-12-13 [交付记录与项目记忆](../exec-plans/completed/delivery-memory.md)

对，那么也别这么搞了，刚刚你给我提的那些建议，除了我提出的，你都给我改了吧，那两个不改就行

尤其是脚本管理项目记忆，我觉得是可以的

确认 c73683cf03eb0868

按场景和功能查询现有规格、历史决定与回归关系，保留原文和出处。自动生成交付记录，关联已有分级、基线、验收、真实授权和独立评审。同轮仅补评审且输入及证据未变才允许复用，CI 独立验证。保持 docs、FEATURES、默认输出、定制 CI 和原始证据，更新模板与本机。

2026-12-13 [按场景验收的决定与验证计划](../exec-plans/completed/scenario-evidence.md)

我的意思就是，全量和指定验收，都需要全量可视化验证，增量验收，则需要增量可视化验证，然后我觉得，验证的结果，应该至多存一个，如果相同功能第二次验证前，必须清理第一次的证据可以的吧？

确认 ee91c777a57edcca

增量只实测受影响场景，指定及全量在范围内全部重新采集真实原件，先失效再替换，失败或中断不得沿用成功。只自动清理本机制管理且可安全替换的旧结果。已有历史仅预览，保留正式发布引用、扫描只读、定制 CI 和兼容入口。同步模板与本机安装。

2026-12-12，用户确认在项目模板中加入可复用的[开关变异测试](../RELEASES.md#重要开关的变异测试)。首项接入 Grill Me。常开、常关及仅大改可绕过关闭状态的故障都应触发对应诊断。普通双态验收与开关选用规则保留。变异检查只在相关输入变化后自动执行，也支持手动点测。

本次对话中用户选择的实施范围如下。

按推荐范围，加入通用检查并接入 Grill Me

用户在同一对话的交付记录确认卡上签认了这个范围。

确认 7097b8d92bb232ce

2026-12-12，用户对 Grill Me 的触发条件作出调整。

> 我希望就是较多较大改动的时候触发，小的就不触发了，然后触发后插话要重新触发

用户点名、多项改动或单项影响大时启动，小改动跳过。已启动的任务遇到插话时重新分派原版访谈，沿用有效答复。正常回答继续当前访谈。叫停、换任务、完成或关闭工作流后结束。已委托实施时用访谈最终卡合并范围授权。模型根据当前任务的上下文识别规模、访谈是否已启动以及回答和插话的区别。脚本按这些输入分派，不保存用户消息。

2026-12-12，用户要求独立评审与 Grill Me 沿用同一分级，并在重选时明确“所有大改都必须由两位不同的独立评审者分别审”。小改不强制独立评审，中改只审实现，大改分别审计划和实现。中大改的范围确认保留。发现测试保护减弱时至少独立审实现。下方早期的计划核对要求按本次分级执行。

使用者选择 Matt Pocock 的原版 Grill Me。技能入口和项目内的验收说明均指向随包分发的原文。每轮的问题与推荐答案按原版格式呈现在聊天中，用户确认已达成共识后再按方案行动。[访谈入口与上游版本](../../skills/harnessess/assets/project/docs/ACCEPTANCE.md#什么时候追问)

现有项目采用新版时，初始化器保留定制内容。被用户修改过的旧 CI 作业继续生效；已发布的原样模板可显式升级。

已标记的修复必须把本次工作项关联到一个能复现该故障的场景。用户希望修复后重复运行检查时无需调用 AI。高影响变更开工前由人核对决定出处、实际改变、已有承诺以及验证方法。已确认的范围改变后应重新确认。低影响且清楚的修复继续直接验证。

每个生成项目都应能独立扫描知识库，手动审查与 CI 对两种计划目录中的同一项文档回归使用同一个发现编号。新对话从项目导航查找并恢复检查点。撤销已登记的保护需要人对具体范围作出确认，等价搬迁继续通过。

以下通过真实命令验证。对照输入、旧版失败原因、人工项和运行结果的解释见[项目用行为验收规范](../../skills/harnessess/assets/project/docs/ACCEPTANCE.md)。

用户选定了三项改进。关键功能要从使用者的入口追溯到预期和证据，并在正常 CI 中跑该入口。容易混淆分析与执行时先用一句话复述本轮交付物和操作范围，明确的委托沿原流程推进。典型对话是先要求“只看看怎么改”，交付只读建议，再按“可以，按这个方案改”实施已讨论的范围。

### 新功能与重要变更的原始要求

以下三行摘自 2026-12-09 用户在比较普通开发流程和 harnessess 后的实施委托。具体范围以对应的交付清单与实际确认记录为准。

```text
可以的，按照你说的，我之前加的功能，都不要少，师兄有的我们没有的，做的更好的增量，你要加进去，并且保证按照我们的harnessess规范进行这次修改，
|   | 要把关键决定的出处、对应的验收条件和检查方法列出来，由你确认。脚本检查覆盖关系，再由独立评审者核对计划有没有理解偏。 |
然后还有，关于上线功能清单，这个的更新，我觉得应该整理到工作流中，你之前是怎么整理的，为什么刚刚过程中你说它没有同步更新？
```

```harness-acceptance
[
  {
    "id": "delivery-modes",
    "kind": "change",
    "basis": "用户要求按项目启用正式发布，增强本机安装验证并保留功能清单",
    "expect": "普通 CI 增量验收，正式发布显式启用且重测发布范围，本机安装核对能区分文件与运行状态，保留激活清单",
    "test": "tests/test_delivery_modes.py",
    "command": [
      "python",
      "tests/test_delivery_modes.py",
      "DeliveryModesTest.test_delivery_modes"
    ],
    "old_failure": "ordinary CI still forces release verification",
    "entry": {
      "via": "项目 CI、初始化器与本机安装检查命令",
      "output_line": "Verified daily CI, optional release and installed runtime evidence"
    }
  },
  {
    "id": "delivery-memory",
    "kind": "change",
    "basis": "交付自动化以既有文档和可核实的真实记录为源，不替人决定或确认",
    "expect": "查到带出处的原文并生成交付记录，拒绝失效关联；同轮复用受限，旧命令和证据仍可用",
    "test": "tests/test_delivery_memory.py",
    "command": [
      "python",
      "-B",
      "tests/test_delivery_memory.py",
      "DeliveryMemoryTest.test_workflow"
    ],
    "old_failure": "delivery memory entry missing",
    "entry": {
      "via": "项目内 check_delivery.py 项目记忆和交付记录命令",
      "output_line": "Observed source references, generated receipt and review-bound verification"
    }
  },
  {
    "id": "scenario-evidence",
    "kind": "change",
    "basis": "用户要求全量和指定验收全部实测，增量按受影响场景采集，每个场景只留最新结果",
    "expect": "同一实际项目验证增量、指定、全量的调用和原件，失败不能沿用成功，历史清理只预览",
    "test": "tests/test_scenario_evidence.py",
    "command": [
      "python",
      "-B",
      "tests/test_scenario_evidence.py",
      "ScenarioEvidenceTest.test_modes"
    ],
    "old_failure": "scenario evidence entry missing",
    "entry": {
      "via": "项目内 review_gates.py run 与历史清理预览",
      "output_line": "Observed fresh targeted and full runs, incremental selection and failed replacement"
    }
  },
  {
    "id": "docs-review-gates",
    "kind": "change",
    "basis": "用户确认开关控制关系交给 docs-review，开关变异测试随之迁移",
    "expect": "普通扫描只读，行为阶段可单独执行，开关审查覆盖常驻和双态入口、按需变异、未检出故障拦截及旧命令兼容",
    "test": "tests/test_docs_gate_review.py",
    "command": [
      "python",
      "-B",
      "tests/test_docs_gate_review.py",
      "DocsGateReviewTest.test_ownership"
    ],
    "old_failure": "docs-review gate entry missing",
    "entry": {
      "via": "项目内 review_gates.py、scan_docs.py、verify_behavior.py",
      "output_line": "Docs review verified gates once and kept ordinary scanning read-only"
    }
  },
  {
    "id": "gate-mutation-scheduling",
    "kind": "change",
    "basis": "用户确认重要开关变异测试随项目模板提供，按输入变化执行，允许手动点测",
    "expect": "普通双态验收继续运行，变异测试可按功能强制复跑，未改输入时自动跳过",
    "test": "tests/test_gate_mutations.py",
    "command": ["python", "-B", "tests/test_gate_mutations.py", "GateMutationTest.test_manual_and_incremental"],
    "old_failure": "registered gate mutations were not exercised",
    "entry": {"via": "目标项目 verify_behavior.py run 和 mutate --feature", "output_line": "Gate mutations reran for changed inputs and preserved both ordinary observations"}
  },
  {
    "id": "grill-me-interruption",
    "kind": "change",
    "basis": "2026-12-12 用户指定多项或重大改动启动 Grill Me，小改动跳过，触发后插话重启",
    "expect": "小改动跳过，多项或重大改动和主动点名返回原版访谈，正常回答继续，已启动的访谈每次插话重新分派",
    "test": "tests/test_grill_me.py",
    "command": ["python", "-B", "tests/test_grill_me.py"],
    "entry": {"via": "tools/grill_me.py 的任务类型和当前访谈状态", "output_line": "Grill Me: small skipped, many and major dispatched, answer continued, two interruptions restarted"}
  },
  {
    "id": "medium-implementation-review",
    "kind": "change",
    "basis": "中改只在交付前独立审实现",
    "expect": "普通新功能保留用户确认，省略计划评审，拒绝开发者自审、范围降级或旧实现结论",
    "test": "tests/test_alignment.py",
    "command": ["python", "tests/test_alignment.py", "AlignmentTest.test_medium_delivery"],
    "entry": {"via": "目标项目 check_delivery.py 的 plan、verify 和 ci", "output_line": "Medium feature required only an independent implementation review"}
  },
  {
    "id": "small-review-protection",
    "kind": "change",
    "basis": "小改保留回归，测试保护减弱时仍需独立复核",
    "expect": "局部修复无需独立审，不能降低已知风险，删除测试须补一次实现审",
    "test": "tests/test_behavior.py",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_review_tiers_and_test_protection"],
    "entry": {"via": "目标项目 check_delivery.py verify", "output_line": "Small changes kept regression checks and test removal required independent review"}
  },
  {
    "id": "aligned-development",
    "kind": "change",
    "basis": "用户要求新功能与重要行为变更先确认有来源的决定、验收和方法，再独立核对计划与实现",
    "expect": "新功能缺少决定来源、验收映射、同范围人类确认或独立复核时被拒；批准及复核完整可通过，范围或实现改变后旧复核失效",
    "test": "tests/test_alignment.py",
    "command": ["python", "tests/test_alignment.py", "AlignmentTest.test_development_gates"],
    "old_failure": "feature plan passed without alignment evidence",
    "entry": {"via": "目标项目 check_delivery.py preview、plan、verify 与 ci", "output_line": "Development required confirmed criteria and independent reviews"}
  },
  {
    "id": "delivery-release-status",
    "kind": "change",
    "basis": "用户要求在工作流中整理上线清单的更新",
    "expect": "交付报告列出涉及的功能、候选证据与已确认发布目标和版本；候选仍待发布，成功回执更新后可核实其状态",
    "test": "tests/test_alignment.py",
    "command": ["python", "tests/test_alignment.py", "AlignmentTest.test_delivery_release_status"],
    "old_failure": "delivery report omitted release inventory status",
    "entry": {"via": "目标项目交付检查、候选和发布命令", "output_line": "Delivery distinguished candidate evidence from confirmed publication"}
  },
  {
    "id": "replay-archived-delivery",
    "kind": "change",
    "basis": "历史补录必须能证明原交付版本满足承诺",
    "expect": "旧实现与实际交付提交按原始测试对照，后来才修好的工作树无法替旧版本通过验收",
    "test": "tests/test_project_wiring.py",
    "command": ["python", "tests/test_project_wiring.py", "WiringTest.test_history_replays_original_delivery"],
    "entry": {"via": "研发 CI → tools/check_history.py", "output_line": "Archived evidence passed only on the actual delivered commit"},
    "old_failure": "historical receipt verification was disconnected"
  },
  {
    "id": "selfhost-readiness",
    "kind": "change",
    "basis": "本仓库贡献者与 CI 从标准入口检查就绪",
    "expect": "仓库根目录就绪、错误工作目录和缺页反例",
    "test": "tests/test_project_wiring.py",
    "command": [
      "python",
      "tests/test_project_wiring.py",
      "WiringTest.test_repository_readiness_entry"
    ],
    "entry": {
      "via": "python tools/check_harness.py --ready",
      "output_line": "Contributor readiness passed through the CI entry"
    },
    "old_failure": "contributor readiness entry is disconnected"
  },
  {
    "id": "receipt-coverage",
    "kind": "change",
    "basis": "已登记修复必须关联可重放的交付记录",
    "expect": "没有记录的已登记回归在日常套件失败",
    "test": "tests/test_project_wiring.py",
    "command": [
      "python",
      "tests/test_project_wiring.py",
      "WiringTest.test_registered_regressions_have_delivery_records"
    ],
    "entry": {
      "via": "项目回归套件 → 交付记录检查",
      "output_line": "Registered regressions link to delivery history"
    },
    "old_failure": "registered regression has no delivery record"
  },
  {
    "id": "adopt-additional-suite",
    "kind": "change",
    "basis": "接通已有项目显式补充的测试命令",
    "expect": "保留原配置，重复接入无写入，两个命令都执行",
    "test": "tests/test_project_wiring.py",
    "command": [
      "python",
      "tests/test_project_wiring.py",
      "WiringTest.test_active_suite_accepts_an_additional_command"
    ],
    "entry": {
      "via": "restructure.py --map → verify_behavior.py run",
      "output_line": "Both registered commands ran through the generated suite"
    },
    "old_failure": "active suite ignored the added command"
  },
  {
    "id": "adopt-mixed-stacks",
    "kind": "change",
    "basis": "检查多技术栈仓库是否有测试未接入",
    "expect": "初次盘点列出根目录内各个已支持的技术栈",
    "test": "tests/test_project_wiring.py",
    "command": [
      "python",
      "tests/test_project_wiring.py",
      "WiringTest.test_mixed_stack_detection"
    ],
    "entry": {
      "via": "restructure.py 只读预览",
      "output_line": "The migration preview included all four project test stacks"
    },
    "old_failure": "only the first test stack was connected"
  },
  {
    "id": "upgrade-managed-navigation",
    "kind": "change",
    "basis": "定制项目也应收到新版工作流的导航",
    "expect": "重构和显式升级均刷新已发布的区块，保留定制内容",
    "test": "tests/test_project_wiring.py",
    "fixtures": [
      "tests/fixtures/published-agents-e6889bb.md"
    ],
    "command": [
      "python",
      "tests/test_project_wiring.py",
      "WiringTest.test_managed_navigation_upgrade"
    ],
    "entry": {
      "via": "restructure.py --apply 或 init.py --upgrade",
      "output_line": "Published navigation upgraded and custom instructions survived"
    },
    "old_failure": "published navigation block did not upgrade"
  },
  {
    "id": "verify-user-entry",
    "kind": "change",
    "basis": "使用者要求将关键功能的真实入口接入已有验收和 CI",
    "expect": "生成项目的 CI 能拦住未接通的导出命令、错误内容和仅打印到标准错误的结果，接通后读到约定的导出行",
    "test": "tests/test_workflow_integration.py",
    "command": ["python", "tests/test_workflow_integration.py", "WorkflowIntegrationTest.test_ci_exercises_registered_export_entry"],
    "entry": {
      "via": "生成项目的 CI → tools/verify_behavior.py run → 示例项目的导出命令",
      "command": ["python", "tests/test_workflow_integration.py", "WorkflowIntegrationTest.test_ci_exercises_registered_export_entry"],
      "output_line": "Verified export through the generated CI command"
    },
    "old_failure": "disconnected export passed entry verification"
  },
  {
    "id": "project-docs-ci",
    "entry": {"via": "生成项目 CI → tools/scan_docs.py --ci", "output_line": "CI detected the archived plan and cleared the corrected index"},
    "kind": "change",
    "basis": "使用者要求每个项目继承纯脚本文档检查并识别 OpenAI 式计划目录",
    "expect": "只安装主技能生成的新项目命中归档误列，手动审查和 CI 报出同一条发现，正确归档通过",
    "test": "tests/test_workflow_integration.py",
    "old_failure": "generated project omitted documentation scanner",
    "command": ["python", "tests/test_workflow_integration.py", "WorkflowIntegrationTest.test_generated_project_runs_the_same_document_checks"]
  },
  {
    "id": "confirm-withdrawn-protection",
    "entry": {"via": "PR 检查 → verify_behavior.py review", "output_line": "Review required confirmation for the withdrawn protection"},
    "kind": "change",
    "basis": "使用者要求撤销已有保护时有人确认，普通测试重构仍能通过",
    "expect": "等价搬迁通过，删除验收和用例时即使剩余套件通过也会阻断，确认绑定当前范围",
    "test": "tests/test_workflow_integration.py",
    "old_failure": "withdrawn acceptance passed without confirmation",
    "command": ["python", "tests/test_workflow_integration.py", "WorkflowIntegrationTest.test_registered_withdrawal_requires_current_confirmation"]
  },
  {
    "id": "discover-review-handoff",
    "entry": {"via": "AGENTS.md → 审查检查点 list 和 resume", "output_line": "Recovered pending owner decision and next action from the checkpoint"},
    "kind": "change",
    "basis": "使用者要求换人或换对话仍能从项目入口接手",
    "expect": "从生成项目的导航定位检查点命令，新进程能列出并恢复同一轮审查的下一步与待决项",
    "test": "tests/test_workflow_integration.py",
    "old_failure": "project entry omitted the review handoff",
    "command": ["python", "tests/test_workflow_integration.py", "WorkflowIntegrationTest.test_project_entry_leads_to_a_resumable_review"]
  },
  {
    "id": "partial-review-handoff",
    "entry": {"via": "review_checkpoint.py save 和 resume", "output_line": "Checkpoint reported collaborator drift until reconciliation"},
    "kind": "change",
    "basis": "下一位接手者必须看到其他人对审查证据的更改",
    "expect": "重复保存中途进度仍会报告证据差异，核对原文件和本轮实际写入后才能更新基线",
    "test": "skills/docs-review/scripts/tests/test_extensions.py",
    "old_failure": "repeat handoff cleared a collaborator's edit",
    "command": ["python", "skills/docs-review/scripts/tests/test_extensions.py", "ExtensionTests.test_resaving_partial_apply_preserves_drift_until_write_is_reconciled"]
  },
  {
    "id": "restructure-existing-project",
    "entry": {"via": "restructure.py 预览和应用 → 生成项目的验收命令", "output_line": "Migrated project passed its public login check and repeated without changes"},
    "kind": "change",
    "basis": "用户希望说“用 harnessess 重构”即可整理现有仓库的知识，并接入之后的开发",
    "expect": "迁移旧需求、设计与执行计划，保持代码和定制规则，修好路径，运行原测试并可重复接入",
    "test": "tests/test_restructure.py",
    "old_failure": "harnessess has no existing-project restructure command",
    "command": ["python", "tests/test_restructure.py", "RestructureTest.test_one_project_migrates_and_keeps_running"]
  },
  {
    "id": "behavior-compare",
    "entry": {"via": "verify_behavior.py compare", "output_line": "Comparison caught the lost job on the public verification command"},
    "kind": "change",
    "basis": "本次研发工作流需求要求同时验证改变的行为和必须保留的行为",
    "expect": "同一套目标测试识别预期的基线失败、当前通过、误报的失败原因和旧行为受损",
    "test": "tests/test_behavior.py",
    "old_failure": "initializer did not supply the behavior comparison command",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_expected_failure_preserve_and_no_worktree_mutation"]
  },
  {
    "id": "bugfix-receipt",
    "entry": {"via": "check_delivery.py ci 和 verify", "output_line": "Delivery rejected missing or unrelated bug evidence"},
    "kind": "change",
    "basis": "修复过的 bug 要沉淀为自动检查，已标记修复必须有关联回归证据",
    "expect": "完整套件已通过时，缺少该修复的记录仍会失败；复用真实回归后可通过，错误诊断或缺少测试会失败",
    "test": "tests/test_behavior.py",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_delivery_requires_real_old_and_current_results_for_linked_bug"],
    "old_failure": "bugfix with no linked regression passed delivery"
  },
  {
    "id": "confirmed-scope",
    "entry": {"via": "check_delivery.py preview 和 plan", "output_line": "Planning rejected confirmation after the protected scope changed"},
    "kind": "change",
    "basis": "人和 AI 在高代价实现前对齐，验收变化可追溯到人的决定",
    "expect": "只在有来源的确认与本次范围一致时准许开工，保护场景被改写后原确认失效",
    "test": "tests/test_behavior.py",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_high_impact_scope_requires_human_source_and_reconfirmation_on_changes"],
    "old_failure": "initializer did not supply the delivery check"
  },
  {
    "id": "release-feature-gates",
    "entry": {"via": "项目初始化 → 根导航、文档审查及行为测试", "output_line": "Release documentation and the real off path were both enforced"},
    "kind": "change",
    "basis": "用户要求新开发与重构登记上线功能，运行自动开关核对",
    "expect": "上线配置关闭、漏登记和真实入口未接开关都会被相应检查拦截；根导航可找到清单",
    "test": "tests/test_feature_registry.py",
    "old_failure": "initializer omitted the shipped feature ledger",
    "command": ["python", "tests/test_feature_registry.py", "FeatureRegistryTest.test_release_is_checked_by_docs_and_real_entry"]
  },
  {
    "id": "current-release-evidence",
    "kind": "change",
    "basis": "用户确认当前清单只收录已发布功能，能打开真实入口证据，开关故障不得隐去条目",
    "expect": "候选生成后主表保持原样；发布成功后登记功能及证据；开关关闭会报错且保留已发布项",
    "test": "tests/test_release_evidence.py",
    "old_failure": "published view has no independent release catalog",
    "command": [
      "python",
      "tests/test_release_evidence.py",
      "ReleaseEvidenceTest.test_confirmed_release_and_gate_drift"
    ],
    "entry": {
      "via": "项目 capture、publish 与文档 CI",
      "output_line": "Confirmed release stayed visible when its live gate drifted"
    }
  },
  {
    "id": "script-first-acceptance",
    "kind": "change",
    "basis": "上线清单优先记录可复跑脚本，仅将无法稳定断言的判断交给模型",
    "expect": "纯脚本条目可复跑；模型补验须基于同一份实录，待审或证据不匹配时拒绝发布",
    "test": "tests/test_release_evidence.py",
    "old_failure": "capture omitted model review requests",
    "command": [
      "python",
      "tests/test_release_evidence.py",
      "ReleaseEvidenceTest.test_script_first_and_evidence_bound_model_review"
    ],
    "entry": {
      "via": "verify_behavior.py capture、publish 及 scan_docs.py",
      "output_line": "Scripts verified both gates and publication required a matching model assessment"
    }
  },
  {
    "id": "preserve-custom-ci",
    "entry": {"via": "scripts/init.py --github-ci", "output_line": "Initialization preserved the customized CI workflow"},
    "kind": "preserve",
    "basis": "已有 harnessess 更名兼容约定：保留项目定制的旧 CI 作业",
    "expect": "重复初始化已有项目时保留旧作业的内容和数量",
    "test": "tests/test_harnessess.py",
    "command": ["python", "tests/test_harnessess.py", "HarnessessTest.test_existing_installation_keeps_its_ci_job"]
  }
]
```

测试弱化信号是复核入口。对删除、替代和人工项变更，结合原规格核对范围。自动扫描的结果与独立审阅结论分别记录。
