# 当前工作流已激活功能的验收

<!-- harness-status: grounded -->

依据：本聊天确认的范围和下列四项可复跑验收。

这四个，1和2必须解决，3也要解决，4的话，我们可以把上线，改成当前工作流已激活功能清单

[查看四项验收实录](../evidence/workflow-activation.svg)。运行 `python tests/test_workflow_activation.py --visual docs/evidence/workflow-activation.svg` 可重新生成。

```harness-acceptance
[
  {
    "id": "public-claim-coverage",
    "kind": "change",
    "basis": "用户在本聊天要求修复四项核查结果。",
    "expect": "新增公开承诺未关联激活功能时文档 CI 失败；补齐登记后通过。",
    "test": "tests/test_workflow_activation.py",
    "command": [
      "python",
      "tests/test_workflow_activation.py",
      "WorkflowActivationTest.test_public_claim"
    ],
    "old_failure": "legacy gap: public-claim-coverage",
    "entry": {
      "via": "生成项目中的日常检查与验收命令",
      "output_line": "Verified public-claim-coverage"
    }
  },
  {
    "id": "observed-entry",
    "kind": "change",
    "basis": "用户在本聊天要求修复四项核查结果。",
    "expect": "登记 HTTP 下载时测试必须向真实路由发送请求；直接调用正常函数或线路断开都无法证明成功。",
    "test": "tests/test_workflow_activation.py",
    "command": [
      "python",
      "tests/test_workflow_activation.py",
      "WorkflowActivationTest.test_http_entry"
    ],
    "old_failure": "legacy gap: observed-entry",
    "entry": {
      "via": "生成项目中的日常检查与验收命令",
      "output_line": "Verified observed-entry"
    }
  },
  {
    "id": "unmarked-fix",
    "kind": "change",
    "basis": "用户在本聊天要求修复四项核查结果。",
    "expect": "未贴标签的业务修复也必须留下回归依据；纯文档改动不要求修复证明。",
    "test": "tests/test_workflow_activation.py",
    "command": [
      "python",
      "tests/test_workflow_activation.py",
      "WorkflowActivationTest.test_unmarked_fix"
    ],
    "old_failure": "legacy gap: unmarked-fix",
    "entry": {
      "via": "生成项目中的日常检查与验收命令",
      "output_line": "Verified unmarked-fix"
    }
  },
  {
    "id": "workflow-activation",
    "kind": "change",
    "basis": "用户在本聊天要求修复四项核查结果。",
    "expect": "当前清单按工作流开关列出技能和可复跑的验收；有无部署事件均可更新，独立保存已确认部署的历史。",
    "test": "tests/test_workflow_activation.py",
    "command": [
      "python",
      "tests/test_workflow_activation.py",
      "WorkflowActivationTest.test_activation"
    ],
    "old_failure": "legacy gap: workflow-activation",
    "entry": {
      "via": "生成项目中的日常检查与验收命令",
      "output_line": "Verified workflow-activation"
    }
  }
]
```

用户在范围确认卡片提交了以下原话。

确认 26915441d487887f
