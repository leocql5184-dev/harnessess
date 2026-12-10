# 验收介质和临时产物清理

用户原话

对了哈，我还希望，就是一直开发的话，每一次都录视频什么的太麻烦了，所以，能截图截图，涉及到多步再录视频，然后我想要docreview能清理这些测试结果和过程产物，因为这些不值得沉淀，特别是这一类需要大模型的，你觉得ok吗？

~~~harness-acceptance
[
  {
    "id": "evidence-retention-media",
    "kind": "change",
    "basis": "本聊天确认前的范围草案",
    "expect": "截图足以证明单步结果时接受真实截图或前后对照；顺序或跨步骤反馈属于验收条件时要求连续录屏。命令与后台继续用脚本断言和原始输出。",
    "test": "tests/test_evidence_retention.py",
    "command": [
      "python",
      "-B",
      "tests/test_evidence_retention.py",
      "media"
    ],
    "old_failure": "single-step screenshot policy is missing"
  },
  {
    "id": "evidence-retention-cleanup",
    "kind": "change",
    "basis": "本聊天确认前的范围草案",
    "expect": "docs-review 可用脚本预览和清理。只移除工作流明确登记、对应任务已结束、没有引用的临时文件。首次验证仅用隔离项目，不批量删除现有仓库历史文件。",
    "test": "tests/test_evidence_retention.py",
    "command": [
      "python",
      "-B",
      "tests/test_evidence_retention.py",
      "cleanup"
    ],
    "old_failure": "registered work allocation is missing"
  },
  {
    "id": "evidence-retention-model",
    "kind": "change",
    "basis": "本聊天确认前的范围草案",
    "expect": "日常扫描由脚本完成，版本、判据和原始证据均相同时复用已复核结论；任何一项改变则重新验收。模型草稿可清，正式结论和对应原件保留。",
    "test": "tests/test_evidence_retention.py",
    "command": [
      "python",
      "-B",
      "tests/test_evidence_retention.py",
      "model"
    ],
    "old_failure": "review reuse at capture is missing"
  },
  {
    "id": "evidence-retention-protection",
    "kind": "preserve",
    "basis": "本聊天确认前的范围草案",
    "expect": "保护正式交付、当前功能清单引用的证据、未关闭问题的证据、测试脚本与夹具、用户文件及活动任务；无法确定归属或引用时跳过，不删除。",
    "test": "tests/test_evidence_retention.py",
    "command": [
      "python",
      "-B",
      "tests/test_evidence_retention.py",
      "protection"
    ]
  }
]
~~~

<!-- harness-status: grounded -->

依据：本聊天的范围确认。

确认 1647376ccfd80541

[查看四项验收的真实命令、输出和退出码](../evidence/evidence-retention/terminal-session.json)。
