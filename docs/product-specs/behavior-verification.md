# 研发工作流的行为承诺

<!-- harness-status: grounded -->
<!-- released-feature: document-scan -->
<!-- released-feature: behavior-check -->

依据：[用户可调用的研发工作流](../../skills/harnessess/SKILL.md)、[入口与 CI 接线](../design-docs/wiring.md)和下列按场景运行的回归测试。

使用者已确认四项目标：识别变更与需保持的行为、让修复成为长期测试、从决定追溯到验收、审查测试本身。Grill-me 在草案后查证关键决定，既有约定和明确授权直接沿用。涉及旧数据、公共接口或取代旧承诺时用具体场景澄清。仅受影响的决定重新打开。

使用者选择 Matt Pocock 的原版 Grill Me。技能入口和项目内的验收说明均指向随包分发的原文。每轮的问题与推荐答案按原版格式呈现在聊天中，用户确认已达成共识后再按方案行动。[访谈入口与上游版本](../../skills/harnessess/assets/project/docs/ACCEPTANCE.md#什么时候追问)

现有项目采用新版时，初始化器保留定制内容。被用户修改过的旧 CI 作业继续生效；已发布的原样模板可显式升级。

已标记的修复必须把本次工作项关联到一个能复现该故障的场景。用户希望修复后重复运行检查时无需调用 AI。高影响变更开工前由人核对决定出处、实际改变、已有承诺以及验证方法。已确认的范围改变后应重新确认。低影响且清楚的修复继续直接验证。

每个生成项目都应能独立扫描知识库，手动审查与 CI 对两种计划目录中的同一项文档回归使用同一个发现编号。新对话从项目导航查找并恢复检查点。撤销已登记的保护需要人对具体范围作出确认，等价搬迁继续通过。

以下通过真实命令验证。对照输入、旧版失败原因、人工项和运行结果的解释见[项目用行为验收规范](../../skills/harnessess/assets/project/docs/ACCEPTANCE.md)。

用户选定了三项改进。关键功能要从使用者的入口追溯到预期和证据，并在正常 CI 中跑该入口。容易混淆分析与执行时先用一句话复述本轮交付物和操作范围，明确的委托沿原流程推进。典型对话是先要求“只看看怎么改”，交付只读建议，再按“可以，按这个方案改”实施已讨论的范围。

```harness-acceptance
[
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
