# 研发工作流的行为承诺

使用者已确认四项目标：识别变更与需保持的行为、让修复成为长期测试、从决定追溯到验收、审查测试本身。Grill-me 在草案后查证关键决定，既有约定和明确授权直接沿用。涉及旧数据、公共接口或取代旧承诺时用具体场景澄清。仅受影响的决定重新打开。

现有项目采用新版时，初始化器保留定制内容。被用户修改过的旧 CI 作业继续生效；已发布的原样模板可显式升级。

已标记的修复必须把本次工作项关联到一个能复现该故障的场景。用户希望修复后重复运行检查时无需调用 AI。高影响变更开工前由人核对决定出处、实际改变、已有承诺以及验证方法。已确认的范围改变后应重新确认。低影响且清楚的修复继续直接验证。

以下通过真实命令验证。对照输入、旧版失败原因、人工项和运行结果的解释见[项目用行为验收规范](../../skills/harnessess/assets/project/docs/ACCEPTANCE.md)。

```harness-acceptance
[
  {
    "id": "behavior-compare",
    "kind": "change",
    "basis": "本次研发工作流需求要求同时验证改变的行为和必须保留的行为",
    "expect": "同一套目标测试识别预期的基线失败、当前通过、误报的失败原因和旧行为受损",
    "test": "tests/test_behavior.py",
    "old_failure": "initializer did not supply the behavior comparison command",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_expected_failure_preserve_and_no_worktree_mutation"]
  },
  {
    "id": "bugfix-receipt",
    "kind": "change",
    "basis": "修复过的 bug 要沉淀为自动检查，已标记修复必须有关联回归证据",
    "expect": "完整套件已通过时，缺少该修复的记录仍会失败；复用真实回归后可通过，错误诊断或缺少测试会失败",
    "test": "tests/test_behavior.py",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_delivery_requires_real_old_and_current_results_for_linked_bug"],
    "old_failure": "bugfix with no linked regression passed delivery"
  },
  {
    "id": "confirmed-scope",
    "kind": "change",
    "basis": "人和 AI 在高代价实现前对齐，验收变化可追溯到人的决定",
    "expect": "只在有来源的确认与本次范围一致时准许开工，保护场景被改写后原确认失效",
    "test": "tests/test_behavior.py",
    "command": ["python", "tests/test_behavior.py", "BehaviorTest.test_high_impact_scope_requires_human_source_and_reconfirmation_on_changes"],
    "old_failure": "initializer did not supply the delivery check"
  },
  {
    "id": "preserve-custom-ci",
    "kind": "preserve",
    "basis": "已有 harnessess 更名兼容约定：保留项目定制的旧 CI 作业",
    "expect": "重复初始化已有项目时保留旧作业的内容和数量",
    "test": "tests/test_harnessess.py",
    "command": ["python", "tests/test_harnessess.py", "HarnessessTest.test_existing_installation_keeps_its_ci_job"]
  }
]
```

测试弱化信号是复核入口。对删除、替代和人工项变更，结合原规格核对范围。自动扫描的结果与独立审阅结论分别记录。
