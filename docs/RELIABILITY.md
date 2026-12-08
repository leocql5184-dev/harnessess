# 可靠性与恢复

<!-- harness-status: grounded -->

发布前在 Windows 和 Linux 跑回归。重构预览变化、接入命令失败和知识页尚待核实时，按诊断定位具体输入，修复后重跑相同入口。迁移写入被中断时会尝试回滚，行为对照在隔离的 Git 副本中运行。恢复文档审查时核对证据是否已被其他协作者修改。

依据：[迁移与回滚测试](../tests/test_restructure.py)、[检查点回归](../skills/docs-review/scripts/tests/test_extensions.py)、[验收命令](QUALITY_SCORE.md)。
