# 质量记录

<!-- harness-status: pending -->

按产品领域和架构层记录质量。每个判断写出覆盖范围、最近的证据和剩余差距。可使用“已验证、部分验证、未验证”，或沿用项目原有的评分标准。

| 领域或层 | 当前评价 | 可复现的命令或检查步骤 | 实际结果与日期 | 差距 |
| --- | --- | --- | --- | --- |

知识库结构检查命令为 `python tools/check_harness.py`。交付时另运行 `python tools/check_harness.py --ready`、`python -X utf8 tools/scan_docs.py --repo-root . --ci` 和本页列出的项目验收。需要跟进的缺口记入[技术债](exec-plans/tech-debt-tracker.md)。

按[行为验收规范](ACCEPTANCE.md)配置[项目测试命令](../tools/harness-suite.json)。记录 `verify_behavior.py run`、基线对照和测试差异审查的实际结果。人工验证项记录操作、观察和自动化缺口。
