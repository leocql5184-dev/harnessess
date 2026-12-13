# 架构地图

<!-- harness-status: grounded -->

开发者从 [AGENTS.md](AGENTS.md) 接手任务。安装技能的使用者从 [harnessess](skills/harnessess/SKILL.md) 或 [docs-review](skills/docs-review/SKILL.md) 进入。两者可以独立安装。

| 入口 | 调用链与交付物 |
| --- | --- |
| 工作状态 | `chat_switch.py`、`scope_gate.py` 与 `scope_shell.py` 使用核心 `workflow_activity.py`。桌面监视器只读 SQLite，缺少桌面目录不影响工作流。见[圆点及状态读回](docs/product-specs/desktop-indicator.md)。 |
| 新建、升级 | `scripts/init.py` 读取技能的 `assets/project/`；复制知识库与离线检查器，按已发布版本指纹升级原样文件。 |
| 旧项目重构 | `scripts/restructure.py` 复用初始化模板，盘点已有入口、生成预览、按相同预览应用并核对已有测试套件。 |
| 行为验收 | 产品规格内的 JSON 给出场景、命令和入口。`verify_behavior.py` 执行日常套件、基线对照与变更审查。`check_delivery.py` 调用同一套行为比较验证交付记录。 |
| 文档审查 | `scan_docs.py` 供 CI 和交互式审查使用。完整审查按技能指引使用计划校验、分片准备、闭环校验和合并脚本；`review_checkpoint.py` 保存与恢复审查。 |

本仓库的四个标准 `tools/*.py` 命令使用同一份发布实现。项目扫描器的分发副本由集成测试逐字节核对。三个独立 CI 工作流分别负责知识库就绪、行为和交付、文档扫描与审查工具测试。可复跑命令见[质量记录](docs/QUALITY_SCORE.md)。

依据：[初始化器](skills/harnessess/scripts/init.py)、[重构器](skills/harnessess/scripts/restructure.py)、[技能与 CI 接线](docs/design-docs/wiring.md)。
