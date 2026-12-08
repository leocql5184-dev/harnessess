# 研发工作流的行为承诺

使用者已确认四项目标：识别变更与需保持的行为、让修复成为长期测试、从决定追溯到验收、审查测试本身。Grill-me 在草案后查证关键决定，既有约定和明确授权直接沿用。涉及旧数据、公共接口或取代旧承诺时用具体场景澄清。仅受影响的决定重新打开。

现有项目采用新版时，初始化器保留定制内容。被用户修改过的旧 CI 作业继续生效；已发布的原样模板可显式升级。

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
